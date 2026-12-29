import { execFileSync, spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import WebSocket from 'ws';
export class HexblocksDaemonClient {
    opts;
    baseUrl;
    token;
    ws = null;
    child = null;
    closed = false;
    reconnectTimer = null;
    reconnectDelayMs = 800;
    lastSnapshot = null;
    connected = false;
    constructor(opts = {}) {
        this.opts = opts;
        this.baseUrl = (opts.daemonUrl || process.env.HEXBLOCKS_DAEMON_URL || 'http://127.0.0.1:8768').replace(/\/+$/, '');
        this.token = opts.daemonToken ?? process.env.HEXBLOCKS_DAEMON_TOKEN ?? '';
    }
    get url() { return this.baseUrl; }
    get isConnected() { return this.connected; }
    get cachedSnapshot() { return this.lastSnapshot; }
    async start() {
        this.closed = false;
        const reachable = await this.probeHealth();
        if (!reachable && this.opts.autoSpawn) {
            await this.spawnDaemon();
        }
        this.openEventStream();
    }
    async close() {
        this.closed = true;
        this.connected = false;
        if (this.reconnectTimer) {
            clearTimeout(this.reconnectTimer);
            this.reconnectTimer = null;
        }
        if (this.ws) {
            try {
                this.ws.close();
            }
            catch { /* ignore */ }
            this.ws = null;
        }
        if (this.child) {
            const proc = this.child;
            this.child = null;
            await new Promise(resolveClose => {
                if (proc.exitCode !== null || proc.signalCode !== null)
                    return resolveClose();
                const timer = setTimeout(() => {
                    try {
                        proc.kill('SIGKILL');
                    }
                    catch { /* ignore */ }
                    resolveClose();
                }, 3000);
                timer.unref();
                proc.once('exit', () => { clearTimeout(timer); resolveClose(); });
                try {
                    proc.kill('SIGTERM');
                }
                catch {
                    clearTimeout(timer);
                    resolveClose();
                }
            });
        }
    }
    async probeHealth() {
        try {
            const resp = await fetch(`${this.baseUrl}/api/health`, { signal: AbortSignal.timeout(2500) });
            if (!resp.ok)
                return null;
            return await resp.json();
        }
        catch {
            return null;
        }
    }
    async getHealth() {
        const resp = await fetch(`${this.baseUrl}/api/health`, { signal: AbortSignal.timeout(4000) });
        if (!resp.ok)
            throw new Error(`HexBlocks daemon /api/health failed (${resp.status})`);
        return await resp.json();
    }
    async getSnapshot(windowMs = 5000) {
        const resp = await fetch(`${this.baseUrl}/api/snapshot?window_ms=${Math.trunc(windowMs)}`, {
            signal: AbortSignal.timeout(5000),
        });
        if (!resp.ok)
            throw new Error(`HexBlocks daemon /api/snapshot failed (${resp.status})`);
        const snap = await resp.json();
        this.lastSnapshot = snap;
        return snap;
    }
    async control(action, params = {}) {
        const headers = { 'Content-Type': 'application/json' };
        if (this.token)
            headers.Authorization = `Bearer ${this.token}`;
        const resp = await fetch(`${this.baseUrl}/api/control`, {
            method: 'POST',
            headers,
            body: JSON.stringify({ ...params, action }),
            signal: AbortSignal.timeout(20000),
        });
        const data = await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}` }));
        if (!resp.ok || !data.ok) {
            throw new Error(data.error || `Daemon control '${action}' failed (${resp.status})`);
        }
        return (data.result ?? {});
    }
    resolveBridgeScript() {
        const candidates = [
            this.opts.bridgeDir ? resolve(this.opts.bridgeDir, 'serial_bridge.py') : null,
            process.env.HEXBLOCKS_BRIDGE_DIR ? resolve(process.env.HEXBLOCKS_BRIDGE_DIR, 'serial_bridge.py') : null,
            resolve(process.cwd(), 'frontend/bridge/serial_bridge.py'),
            resolve(import.meta.dirname, '../../../frontend/bridge/serial_bridge.py'),
        ].filter((p) => Boolean(p));
        const hit = candidates.find(p => existsSync(p));
        if (!hit) {
            throw new Error(`Could not locate HexBlocks serial_bridge.py (searched: ${candidates.join(', ')})`);
        }
        return hit;
    }
    resolvePython(bridgeScript) {
        if (this.opts.pythonPath)
            return this.opts.pythonPath;
        if (process.env.HEXBLOCKS_PYTHON)
            return process.env.HEXBLOCKS_PYTHON;
        const win = process.platform === 'win32';
        const venvRel = win ? 'Scripts/python.exe' : 'bin/python';
        const bridgeDir = resolve(bridgeScript, '..');
        const candidates = [
            resolve(bridgeDir, '.venv', venvRel),
            resolve(bridgeDir, '../../.venv', venvRel),
            win ? 'python' : 'python3',
            ...(win ? [] : ['/opt/anaconda3/bin/python3', '/opt/homebrew/bin/python3', '/usr/local/bin/python3', '/usr/bin/python3']),
        ];
        const seen = new Set();
        for (const candidate of candidates) {
            if (!candidate || seen.has(candidate))
                continue;
            seen.add(candidate);
            if (candidate.includes('/') && !existsSync(candidate))
                continue;
            try {
                execFileSync(candidate, ['-c', 'import websockets, aiohttp, serial'], { stdio: 'ignore', timeout: 3000 });
                return candidate;
            }
            catch {
                // Try next candidate
            }
        }
        return win ? 'python' : 'python3';
    }
    async spawnDaemon() {
        const script = this.resolveBridgeScript();
        const python = this.resolvePython(script);
        const args = [script, '--daemon', '--daemon-port', '0', '--no-legacy-ws'];
        if (this.opts.simDemo)
            args.push('--sim', '--sim-demo');
        else if (this.opts.sim)
            args.push('--sim');
        else
            args.push('--idle');
        if (this.token)
            args.push('--daemon-token', this.token);
        if (this.opts.scopes?.length)
            args.push('--daemon-scopes', this.opts.scopes.join(','));
        const child = spawn(python, args, {
            stdio: ['ignore', 'pipe', 'pipe'],
            env: { ...process.env, PYTHONUNBUFFERED: '1', PYTHONUTF8: '1' },
        });
        this.child = child;
        const ready = await new Promise((resolveReady, rejectReady) => {
            let stdoutBuf = '';
            let stderrTail = '';
            const timer = setTimeout(() => rejectReady(new Error(`HexBlocks daemon spawn timed out: ${stderrTail}`)), 15000);
            const cleanup = () => clearTimeout(timer);
            child.stderr?.on('data', chunk => {
                stderrTail = (stderrTail + chunk.toString()).slice(-2000);
            });
            child.stdout?.on('data', chunk => {
                stdoutBuf += chunk.toString();
                let idx;
                while ((idx = stdoutBuf.indexOf('\n')) >= 0) {
                    const line = stdoutBuf.slice(0, idx).trim();
                    stdoutBuf = stdoutBuf.slice(idx + 1);
                    if (line.startsWith('HEXBLOCKS_READY ')) {
                        try {
                            const info = JSON.parse(line.slice('HEXBLOCKS_READY '.length));
                            cleanup();
                            resolveReady(info);
                            return;
                        }
                        catch (err) {
                            cleanup();
                            rejectReady(err);
                            return;
                        }
                    }
                }
            });
            child.once('error', err => { cleanup(); rejectReady(err); });
            child.once('exit', code => { cleanup(); rejectReady(new Error(`HexBlocks daemon exited (${code}): ${stderrTail}`)); });
        });
        this.baseUrl = `http://127.0.0.1:${ready.port}`;
    }
    openEventStream() {
        if (this.closed)
            return;
        const wsUrl = this.baseUrl.replace(/^http/i, 'ws') + '/api/events';
        const ws = new WebSocket(wsUrl);
        this.ws = ws;
        ws.on('open', () => {
            this.connected = true;
            this.reconnectDelayMs = 800;
            this.opts.onConnected?.({ url: this.baseUrl, mode: this.lastSnapshot?.mode ?? 'unknown' });
        });
        ws.on('message', raw => {
            try {
                const msg = JSON.parse(raw.toString());
                if (msg.type === 'snapshot') {
                    const snap = msg;
                    this.lastSnapshot = snap;
                    this.opts.onSnapshot?.(snap);
                }
                else if (msg.type === 'event' && msg.event && typeof msg.event === 'object') {
                    this.opts.onEvent?.(msg.event);
                }
                else {
                    this.opts.onEvent?.(msg);
                }
            }
            catch {
                // Ignore malformed frame
            }
        });
        ws.on('close', () => {
            const wasConnected = this.connected;
            this.connected = false;
            if (this.ws === ws)
                this.ws = null;
            if (wasConnected)
                this.opts.onDisconnected?.('closed');
            if (!this.closed) {
                const delay = this.reconnectDelayMs;
                this.reconnectDelayMs = Math.min(8000, Math.round(delay * 1.5));
                this.reconnectTimer = setTimeout(() => {
                    this.reconnectTimer = null;
                    this.openEventStream();
                }, delay);
                this.reconnectTimer.unref();
            }
        });
        ws.on('error', () => {
            try {
                ws.close();
            }
            catch { /* ignore */ }
        });
    }
}
//# sourceMappingURL=daemon-client.js.map