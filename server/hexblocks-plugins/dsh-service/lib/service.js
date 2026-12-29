import { Service } from '@deepseek-ai/cordis';
import { HexblocksDaemonClient } from './daemon-client.js';
import { validateProgram } from './eca.js';
import { ALL_HEX_SCOPES, } from './types.js';
export class HexblocksService extends Service {
    client;
    configuredScopes;
    triggers = new Map();
    knownModuleUids = new Set();
    constructor(ctx, config = {}) {
        super(ctx, 'hexblocks');
        const scopes = (config.scopes?.length ? config.scopes : ALL_HEX_SCOPES)
            .filter((s) => ALL_HEX_SCOPES.includes(s));
        this.configuredScopes = new Set(scopes.length ? scopes : ['read']);
        this.client = new HexblocksDaemonClient({
            daemonUrl: config.daemonUrl,
            daemonToken: config.daemonToken,
            autoSpawn: config.autoSpawn,
            pythonPath: config.pythonPath,
            bridgeDir: config.bridgeDir,
            sim: config.sim,
            simDemo: config.simDemo,
            scopes: [...this.configuredScopes],
            onConnected: info => {
                this.ctx.emit('hexblocks/connected', info);
            },
            onDisconnected: reason => {
                this.ctx.emit('hexblocks/disconnected', reason);
            },
            onSnapshot: snap => {
                this.knownModuleUids = new Set(snap.modules.map(m => m.uid.toUpperCase()));
                this.ctx.emit('hexblocks/topology-changed', snap);
            },
            onEvent: ev => {
                this.handleDaemonEvent(ev);
            },
        });
    }
    async [Service.init]() {
        this.ctx.effect(() => () => this.stop());
        await this.client.start();
    }
    async stop() {
        this.triggers.clear();
        await this.client.close();
    }
    get daemonUrl() { return this.client.url; }
    get isConnected() { return this.client.isConnected; }
    hasScope(scope) {
        return this.configuredScopes.has(scope);
    }
    isSimMode() {
        return this.client.cachedSnapshot?.mode === 'sim';
    }
    async getHealth() {
        return this.client.getHealth();
    }
    async getSnapshot(windowMs = 5000) {
        return this.client.getSnapshot(windowMs);
    }
    async readSensors(options = {}) {
        const snap = await this.getSnapshot(options.windowMs ?? 5000);
        const uidFilter = options.uid?.trim().toUpperCase();
        const chFilter = options.channelIds?.length ? new Set(options.channelIds) : null;
        const readings = [];
        for (const mod of snap.modules) {
            if (uidFilter && mod.uid.toUpperCase() !== uidFilter)
                continue;
            const chMetaById = new Map((mod.descriptor?.channels ?? []).map(c => [c.id, c]));
            for (const summary of Object.values(mod.sensors ?? {})) {
                if (chFilter && !chFilter.has(summary.channel_id))
                    continue;
                const meta = chMetaById.get(summary.channel_id);
                readings.push({
                    uid: mod.uid,
                    moduleId: mod.id,
                    moduleName: mod.name,
                    channelId: summary.channel_id,
                    label: meta?.label ?? `ch${summary.channel_id}`,
                    unit: meta?.unit,
                    kind: meta?.kind,
                    min: meta?.min,
                    max: meta?.max,
                    current: summary.current,
                    windowMin: summary.min,
                    windowMax: summary.max,
                    windowAvg: Number(summary.avg.toFixed(4)),
                    sampleCount: summary.sample_count,
                    ageMs: summary.age_ms,
                });
            }
        }
        return readings;
    }
    async triggerActuator(command) {
        this.assertScope('actuate');
        return this.client.control('actuator_trigger', {
            uid: command.uid.trim().toUpperCase(),
            cmd: command.cmd,
            params: command.params ?? [],
        });
    }
    async stopAllActuators() {
        this.assertScope('actuate');
        return this.client.control('actuator_stop_all');
    }
    validateEcaLocal(program, liveModules) {
        return validateProgram(program, liveModules ?? this.client.cachedSnapshot?.modules);
    }
    async validateEca(program, options = {}) {
        const snap = options.checkLive === false ? undefined : await this.getSnapshot().catch(() => this.client.cachedSnapshot ?? undefined);
        return validateProgram(program, options.checkLive === false ? undefined : snap?.modules);
    }
    async deployEca(program, options = {}) {
        this.assertScope('program');
        const report = await this.validateEca(program, options);
        if (!report.valid || !report.bytecode_base64) {
            throw new Error(`ECA validation failed: ${report.errors.join('; ')}`);
        }
        return this.client.control('eca_deploy', {
            program,
            bytecode_base64: report.bytecode_base64,
            check_live: options.checkLive !== false,
        });
    }
    async controlEca(op) {
        this.assertScope('program');
        const actionMap = {
            run: 'eca_run',
            stop: 'eca_stop',
            clear: 'eca_clear',
            erase_nvs: 'eca_erase_nvs',
        };
        return this.client.control(actionMap[op]);
    }
    async refreshTopology() {
        return this.client.control('refresh_topology');
    }
    async listSerialPorts() {
        return this.client.control('list_serial_ports');
    }
    async scanBle(durationSec = 4) {
        this.assertScope('admin');
        return this.client.control('ble_scan', { duration: durationSec });
    }
    async connectSource(kind, address = '', label = '') {
        this.assertScope('admin');
        return this.client.control('source_connect', { kind, address, label });
    }
    async disconnectSource(sourceId) {
        this.assertScope('admin');
        return this.client.control('source_disconnect', { source_id: sourceId });
    }
    async configureOsc(op, payload) {
        this.assertScope('admin');
        const actionMap = {
            add: 'osc_add',
            update: 'osc_update',
            remove: 'osc_remove',
            auto_populate: 'osc_auto_populate',
        };
        return this.client.control(actionMap[op], payload);
    }
    async simCommand(command) {
        this.assertScope('admin');
        return this.client.control('sim_command', { command });
    }
    watchTrigger(rule, handler) {
        const normalized = { ...rule, uid: rule.uid.trim().toUpperCase() };
        this.triggers.set(normalized.id, {
            rule: normalized,
            handler,
            wasTrue: false,
            lastFiredAt: 0,
        });
        return () => {
            this.triggers.delete(normalized.id);
        };
    }
    assertScope(scope) {
        if (!this.configuredScopes.has(scope)) {
            throw new Error(`HexBlocks service scope '${scope}' is disabled (enabled: ${[...this.configuredScopes].join(', ')})`);
        }
    }
    handleDaemonEvent(ev) {
        const type = String(ev.type ?? '');
        const uid = typeof ev.uid === 'string' ? ev.uid.toUpperCase() : '';
        if (type === 'hello' && uid && !this.knownModuleUids.has(uid)) {
            this.knownModuleUids.add(uid);
            this.ctx.emit('hexblocks/module-attached', {
                uid,
                id: String(ev.id ?? uid),
                name: String(ev.id ?? uid),
                type: String(ev.sensor ?? ''),
            });
        }
        else if (type === 'unplug' && uid) {
            this.knownModuleUids.delete(uid);
            this.ctx.emit('hexblocks/module-detached', uid);
        }
        else if (type === 'sensor' && uid && typeof ev.channel_id === 'number' && typeof ev.value === 'number') {
            this.evaluateTriggers(uid, ev.channel_id, ev.value);
        }
        else if (type === 'eca_status' || type === 'eca_bytecode') {
            void this.getSnapshot().then(snap => this.ctx.emit('hexblocks/eca-changed', snap.eca)).catch(() => { });
        }
    }
    evaluateTriggers(uid, channelId, value) {
        const now = Date.now();
        for (const reg of this.triggers.values()) {
            const { rule } = reg;
            if (rule.uid !== uid || rule.channelId !== channelId)
                continue;
            const cond = rule.op === 'GT' ? value > rule.threshold :
                rule.op === 'LT' ? value < rule.threshold :
                    rule.op === 'GTE' ? value >= rule.threshold :
                        value <= rule.threshold;
            const edgeOk = rule.edgeOnly === false ? cond : (cond && !reg.wasTrue);
            reg.wasTrue = cond;
            const cooldown = rule.cooldownMs ?? 500;
            if (edgeOk && now - reg.lastFiredAt >= cooldown) {
                reg.lastFiredAt = now;
                const fired = {
                    ruleId: rule.id,
                    uid,
                    channelId,
                    value,
                    threshold: rule.threshold,
                    op: rule.op,
                    at: now,
                };
                try {
                    reg.handler(fired);
                }
                catch { /* isolate subscriber failure */ }
                this.ctx.emit('hexblocks/trigger-fired', fired);
            }
        }
    }
}
//# sourceMappingURL=service.js.map