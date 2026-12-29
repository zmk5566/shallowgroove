export const CH = {
    AX: 0, AY: 1, AZ: 2, GX: 3, GY: 4, GZ: 5,
    ACC_MAG: 6, GYRO_MAG: 7, PITCH: 8, ROLL: 9,
    AX_LPF: 10, AY_LPF: 11, AZ_LPF: 12, ACC_MAG_LPF: 13, JERK: 14,
    SHAKE: 16, STEP: 17, FREEFALL: 18,
    BPM: 24, SPO2: 25, BPM_AVG: 26, HR_HIGH: 27, HR_SPIKE: 28,
    CELSIUS: 32, HUMIDITY: 33, HEAT_INDEX: 34,
    KNOB: 40, LIGHT: 41, SYNTH_READY: 42, TOUCH_READY: 43, TOUCH_FIRST: 48,
};
export const REF = { SLOT: 0, CONST: 1, VC: 2, VAR: 3 };
export const VC_OP = {
    ADD: 0, SUB: 1, MUL: 2, DIV: 3, ABS: 4, NEG: 5,
    MIN: 6, MAX: 7, MAP: 8, CLAMP: 9, DIFF: 10,
};
export const COND_OP = { GT: 0, LT: 1, GTE: 2, LTE: 3, EQ: 4, NEQ: 5 };
export const LOGIC = { AND: 0, OR: 1 };
export const ACTION_MODE = { TRIGGER: 0, WHILE_TRUE: 1, STREAM: 2 };
export const ACT = {
    LED_OFF: 0, LED_SOLID: 1, LED_RAMP: 2, LED_BREATHE: 3,
    LED_BLINK: 4, LED_RAINBOW: 5, LED_STOP: 6,
    VIBRATE: 16, VIBRATE_PULSE: 17, VIBRATE_RAMP: 18, VIBRATE_STOP: 19,
    VAR_SET: 32, VAR_INC: 33, VAR_RESET: 34, VAR_TOGGLE: 35,
    AUDIO_SET_TONE: 48, AUDIO_STOP: 49,
    SYNTH_SET_PARAMETER: 50, SYNTH_PANIC: 51,
    SYNTH_NOTE_ON: 52, SYNTH_NOTE_OFF: 53,
    SYNTH_ENGINE_PANIC: 54, SYNTH_ENGINE_PARAMETER: 55,
    MOTOR_SET: 64,
};
const LIMITS = {
    vars: 8,
    vcs: 8,
    rules: 32,
    conditions: 4,
    actions: 4,
    params: 4,
    maxBytes: 4096,
};
const TRANSIENT_CHANNELS = new Set([
    CH.SHAKE, CH.STEP, CH.FREEFALL, CH.HR_HIGH, CH.HR_SPIKE,
]);
const VAR_COMMANDS = new Set([
    ACT.VAR_SET, ACT.VAR_INC, ACT.VAR_RESET, ACT.VAR_TOGGLE,
]);
const ACT_PARAM_COUNTS = {
    [ACT.LED_OFF]: [0],
    [ACT.LED_SOLID]: [3],
    [ACT.LED_RAMP]: [0, 3],
    [ACT.LED_BREATHE]: [0, 3],
    [ACT.LED_BLINK]: [0, 3],
    [ACT.LED_RAINBOW]: [0],
    [ACT.LED_STOP]: [0],
    [ACT.VIBRATE]: [1],
    [ACT.VIBRATE_PULSE]: [4],
    [ACT.VIBRATE_RAMP]: [2],
    [ACT.VIBRATE_STOP]: [0],
    [ACT.VAR_SET]: [1],
    [ACT.VAR_INC]: [1],
    [ACT.VAR_RESET]: [0],
    [ACT.VAR_TOGGLE]: [0],
    [ACT.AUDIO_SET_TONE]: [2],
    [ACT.AUDIO_STOP]: [0],
    [ACT.SYNTH_SET_PARAMETER]: [3],
    [ACT.SYNTH_PANIC]: [0],
    [ACT.SYNTH_NOTE_ON]: [4],
    [ACT.SYNTH_NOTE_OFF]: [2],
    [ACT.SYNTH_ENGINE_PANIC]: [1],
    [ACT.SYNTH_ENGINE_PARAMETER]: [4],
    [ACT.MOTOR_SET]: [4],
};
const UID_HEX_RE = /^[0-9A-Fa-f]{8}$/;
function invertMap(map) {
    const out = {};
    for (const [k, v] of Object.entries(map))
        out[v] = k;
    return out;
}
const CH_NAME = invertMap(CH);
const VC_OP_NAME = invertMap(VC_OP);
const COND_OP_NAME = invertMap(COND_OP);
const LOGIC_NAME = invertMap(LOGIC);
const ACT_NAME = invertMap(ACT);
const ACTION_MODE_NAME = invertMap(ACTION_MODE);
function resolveEnum(value, byName, byId) {
    if (typeof value === 'number' && Number.isInteger(value)) {
        return value in byId ? value : null;
    }
    if (typeof value === 'string') {
        const key = value.trim().toUpperCase();
        if (key in byName)
            return byName[key];
        if (/^\d+$/.test(key)) {
            const n = Number(key);
            return n in byId ? n : null;
        }
    }
    return null;
}
function boundedInt(value, min, max, fallback) {
    const n = Number(value);
    if (!Number.isFinite(n))
        return fallback;
    return Math.min(max, Math.max(min, Math.trunc(n)));
}
function refIdToU32(id) {
    if (id == null || typeof id === 'boolean')
        return 0;
    if (typeof id === 'number')
        return id >>> 0;
    const s = String(id).trim().replace(/^0x/i, '');
    const n = Number.parseInt(s, 16);
    return Number.isNaN(n) ? 0 : (n >>> 0);
}
function uidToHex(n) {
    return (n >>> 0).toString(16).padStart(8, '0').toUpperCase();
}
class ByteWriter {
    buf = [];
    u8(v) { this.buf.push(v & 0xFF); }
    u16be(v) { this.u8((v >> 8) & 0xFF); this.u8(v & 0xFF); }
    u32le(v) {
        this.u8(v & 0xFF);
        this.u8((v >>> 8) & 0xFF);
        this.u8((v >>> 16) & 0xFF);
        this.u8((v >>> 24) & 0xFF);
    }
    f32le(v) {
        const ab = new ArrayBuffer(4);
        new Float32Array(ab)[0] = v;
        for (const b of new Uint8Array(ab))
            this.u8(b);
    }
    toUint8Array() { return new Uint8Array(this.buf); }
}
class ByteReader {
    bytes;
    idx = 0;
    constructor(bytes) {
        this.bytes = bytes;
    }
    remaining() { return this.bytes.length - this.idx; }
    ensure(n) {
        if (this.remaining() < n) {
            throw new Error(`decodeBytecode: truncated at byte ${this.idx} (need ${n})`);
        }
    }
    u8() { this.ensure(1); return this.bytes[this.idx++]; }
    u16be() { const hi = this.u8(); const lo = this.u8(); return (hi << 8) | lo; }
    u32le() {
        const a = this.u8(), b = this.u8(), c = this.u8(), d = this.u8();
        return (a | (b << 8) | (c << 16) | (d << 24)) >>> 0;
    }
    f32le() {
        const ab = new ArrayBuffer(4);
        const u = new Uint8Array(ab);
        for (let i = 0; i < 4; i++)
            u[i] = this.u8();
        return new Float32Array(ab)[0];
    }
}
export function encodeProgram(program) {
    const w = new ByteWriter();
    w.u8(0x57);
    w.u8(0x42);
    w.u8(4); // "WB" v4
    const vars = program.variables ?? [];
    if (vars.length > LIMITS.vars)
        throw new RangeError(`variables: got ${vars.length}, max ${LIMITS.vars}`);
    w.u8(vars.length);
    for (const v of vars)
        w.f32le(Number.isFinite(v) ? v : 0);
    const vcs = program.virtual_channels ?? [];
    if (vcs.length > LIMITS.vcs)
        throw new RangeError(`virtual_channels: got ${vcs.length}, max ${LIMITS.vcs}`);
    for (const vc of vcs) {
        if (boundedInt(vc.vc_id, 0, 255, 0) >= LIMITS.vcs) {
            throw new RangeError(`virtual channel id ${vc.vc_id}: expected 0..${LIMITS.vcs - 1}`);
        }
    }
    w.u8(vcs.length);
    for (const vc of vcs) {
        const op = resolveEnum(vc.op, VC_OP, VC_OP_NAME);
        if (op === null)
            throw new Error(`Invalid virtual channel op: ${String(vc.op)}`);
        const a = vc.a ?? {};
        const b = vc.b ?? {};
        w.u8(boundedInt(vc.vc_id, 0, LIMITS.vcs - 1, 0));
        w.u8(op);
        w.u8(boundedInt(a.type, 0, 3, REF.SLOT));
        w.u32le(refIdToU32(a.id ?? a.uid));
        w.u8(boundedInt(a.ch, 0, 255, 0));
        w.u8(boundedInt(b.type, 0, 3, REF.CONST));
        w.u32le(refIdToU32(b.id ?? b.uid));
        w.u8(boundedInt(b.ch, 0, 255, 0));
        w.f32le(typeof b.value === 'number' && Number.isFinite(b.value) ? b.value : 0);
        w.f32le(typeof vc.c_const === 'number' && Number.isFinite(vc.c_const) ? vc.c_const : 0);
    }
    const rules = program.rules ?? [];
    if (rules.length > LIMITS.rules)
        throw new RangeError(`rules: got ${rules.length}, max ${LIMITS.rules}`);
    w.u8(rules.length);
    for (const rule of rules) {
        const conds = rule.conditions ?? [];
        const acts = rule.actions ?? [];
        if (conds.length > LIMITS.conditions)
            throw new RangeError(`rule conditions: got ${conds.length}, max ${LIMITS.conditions}`);
        if (acts.length > LIMITS.actions)
            throw new RangeError(`rule actions: got ${acts.length}, max ${LIMITS.actions}`);
        const logic = resolveEnum(rule.logic ?? 'AND', LOGIC, LOGIC_NAME);
        if (logic === null)
            throw new Error(`Invalid rule logic: ${String(rule.logic)}`);
        const legacyHold = Math.max(0, ...conds.map(c => Number(c.hold_ms) || 0));
        const legacyCool = Math.max(0, ...conds.map(c => Number(c.cooldown_ms) || 0));
        const holdMs = boundedInt(rule.hold_ms ?? legacyHold, 0, 0xFFFFFFFF, 0);
        const cooldownMs = boundedInt(rule.cooldown_ms ?? legacyCool, 0, 0xFFFFFFFF, 0);
        if (holdMs > 0 && conds.some(c => (c.ref?.type ?? REF.SLOT) === REF.SLOT && TRANSIENT_CHANNELS.has(Number(c.ref?.ch)))) {
            throw new RangeError('rule hold_ms must be 0 for transient event channels');
        }
        w.u8(conds.length);
        w.u8(logic);
        w.u8(acts.length);
        w.u32le(holdMs);
        w.u32le(cooldownMs);
        for (const c of conds) {
            const op = resolveEnum(c.op, COND_OP, COND_OP_NAME);
            if (op === null)
                throw new Error(`Invalid condition op: ${String(c.op)}`);
            const ref = c.ref ?? {};
            w.u8(boundedInt(ref.type, 0, 3, REF.SLOT));
            w.u32le(refIdToU32(ref.id ?? ref.uid));
            w.u8(boundedInt(ref.ch, 0, 255, 0));
            w.u8(op);
            w.f32le(Number.isFinite(c.threshold) ? c.threshold : 0);
        }
        for (const a of acts) {
            const cmd = resolveEnum(a.cmd, ACT, ACT_NAME);
            if (cmd === null)
                throw new Error(`Invalid action cmd: ${String(a.cmd)}`);
            const mode = resolveEnum(a.mode ?? 'TRIGGER', ACTION_MODE, ACTION_MODE_NAME);
            if (mode === null)
                throw new Error(`Invalid action mode: ${String(a.mode)}`);
            const params = a.params ?? [];
            if (params.length > LIMITS.params)
                throw new RangeError(`action params: got ${params.length}, max ${LIMITS.params}`);
            w.u32le(refIdToU32(a.target ?? a.uid ?? a.slot));
            w.u8(cmd);
            w.u8(mode);
            w.u8(params.length);
            w.u32le(boundedInt(a.delay_ms, 0, 0x7FFFFFFF, 0));
            w.u32le(boundedInt(a.duration_ms, 0, 0x7FFFFFFF, 0));
            w.u16be(boundedInt(a.update_interval_ms, 20, 800, 50));
            for (const p of params) {
                const ref = typeof p === 'number' ? { type: REF.CONST, value: p } : (p ?? {});
                w.u8(boundedInt(ref.type, 0, 3, REF.CONST));
                w.u32le(refIdToU32(ref.id ?? ref.uid));
                w.u8(boundedInt(ref.ch, 0, 255, 0));
                w.f32le(typeof ref.value === 'number' && Number.isFinite(ref.value) ? ref.value : 0);
            }
        }
    }
    let chk = 0;
    for (const b of w.buf)
        chk = (chk + b) & 0xFF;
    w.u8(chk);
    const out = w.toUint8Array();
    if (out.length > LIMITS.maxBytes) {
        throw new RangeError(`program is ${out.length} bytes; persistent limit is ${LIMITS.maxBytes}`);
    }
    return out;
}
export function programToBase64(program) {
    return Buffer.from(encodeProgram(program)).toString('base64');
}
export function decodeBytecode(input) {
    const bytes = typeof input === 'string' ? new Uint8Array(Buffer.from(input, 'base64')) : input;
    if (bytes.length < 6)
        throw new Error('decodeBytecode: too short');
    if (bytes[0] !== 0x57 || bytes[1] !== 0x42)
        throw new Error('decodeBytecode: bad magic');
    const version = bytes[2];
    if (version !== 4)
        throw new Error(`decodeBytecode: unsupported version ${version}`);
    let chk = 0;
    for (let i = 0; i < bytes.length - 1; i++)
        chk = (chk + bytes[i]) & 0xFF;
    if (chk !== bytes[bytes.length - 1])
        throw new Error('decodeBytecode: checksum mismatch');
    const r = new ByteReader(bytes.subarray(0, bytes.length - 1));
    r.idx = 3;
    const refId = (rt, n) => (rt === REF.SLOT ? uidToHex(n) : (n & 0xFF));
    const numVars = r.u8();
    if (numVars > LIMITS.vars)
        throw new Error(`decodeBytecode: too many variables ${numVars}`);
    const variables = [];
    for (let i = 0; i < numVars; i++)
        variables.push(r.f32le());
    const numVCs = r.u8();
    if (numVCs > LIMITS.vcs)
        throw new Error(`decodeBytecode: too many VCs ${numVCs}`);
    const virtual_channels = [];
    for (let i = 0; i < numVCs; i++) {
        const vc_id = r.u8();
        const op = r.u8();
        const aType = r.u8(), aId = r.u32le(), aCh = r.u8();
        const bType = r.u8(), bId = r.u32le(), bCh = r.u8();
        const bVal = r.f32le();
        const cConst = r.f32le();
        virtual_channels.push({
            vc_id,
            op: VC_OP_NAME[op] ?? op,
            a: { type: aType, id: refId(aType, aId), ch: aCh },
            b: { type: bType, id: refId(bType, bId), ch: bCh, value: bVal },
            c_const: cConst,
        });
    }
    const numRules = r.u8();
    if (numRules > LIMITS.rules)
        throw new Error(`decodeBytecode: too many rules ${numRules}`);
    const rules = [];
    for (let i = 0; i < numRules; i++) {
        const numCond = r.u8(), logic = r.u8(), numAct = r.u8();
        if (numCond > LIMITS.conditions || numAct > LIMITS.actions) {
            throw new Error(`decodeBytecode: invalid condition/action count ${numCond}/${numAct}`);
        }
        const hold_ms = r.u32le(), cooldown_ms = r.u32le();
        const conditions = [];
        for (let c = 0; c < numCond; c++) {
            const rt = r.u8(), rid = r.u32le(), rch = r.u8(), op = r.u8(), threshold = r.f32le();
            conditions.push({
                ref: { type: rt, id: refId(rt, rid), ch: rch },
                op: COND_OP_NAME[op] ?? op,
                threshold,
            });
        }
        const actions = [];
        for (let a = 0; a < numAct; a++) {
            const targetU32 = r.u32le(), cmd = r.u8(), mode = r.u8(), numParams = r.u8();
            if (mode > ACTION_MODE.STREAM)
                throw new Error(`decodeBytecode: invalid mode ${mode}`);
            if (numParams > LIMITS.params)
                throw new Error(`decodeBytecode: too many params ${numParams}`);
            const delay_ms = r.u32le(), duration_ms = r.u32le(), update_interval_ms = r.u16be();
            const params = [];
            for (let p = 0; p < numParams; p++) {
                const pt = r.u8(), pid = r.u32le(), pch = r.u8(), pval = r.f32le();
                params.push({ type: pt, id: refId(pt, pid), ch: pch, value: pval });
            }
            actions.push({
                target: VAR_COMMANDS.has(cmd) ? (targetU32 & 0xFF) : uidToHex(targetU32),
                cmd: ACT_NAME[cmd] ?? cmd,
                mode: ACTION_MODE_NAME[mode] ?? mode,
                delay_ms,
                duration_ms,
                update_interval_ms,
                params,
            });
        }
        rules.push({
            conditions,
            logic: LOGIC_NAME[logic] ?? logic,
            hold_ms,
            cooldown_ms,
            actions,
        });
    }
    if (r.remaining() !== 0) {
        throw new Error(`decodeBytecode: trailing bytes ${r.remaining()}`);
    }
    return { version, variables, virtual_channels, rules };
}
export function describeProgram(program, modules) {
    const byUid = new Map();
    for (const m of modules ?? [])
        byUid.set(m.uid.toUpperCase(), m);
    const fmtNum = (n) => typeof n === 'number' && Number.isFinite(n) ? String(Number.parseFloat(n.toPrecision(7))) : String(n ?? 0);
    const modLabel = (id) => {
        const u = String(id ?? '').toUpperCase();
        const m = byUid.get(u);
        return m ? (m.name || m.id || u) : u;
    };
    const fmtRef = (ref) => {
        if (typeof ref === 'number')
            return fmtNum(ref);
        if (!ref)
            return '?';
        const rt = ref.type ?? REF.SLOT;
        if (rt === REF.SLOT) {
            const ch = ref.ch ?? 0;
            return `${modLabel(ref.id ?? ref.uid)}.${CH_NAME[ch] ?? `ch${ch}`}`;
        }
        if (rt === REF.CONST)
            return fmtNum(ref.value);
        if (rt === REF.VC)
            return `vc${ref.id ?? 0}`;
        return `var${ref.id ?? 0}`;
    };
    const lines = [];
    (program.variables ?? []).forEach((v, i) => lines.push(`var${i} = ${fmtNum(v)}`));
    (program.virtual_channels ?? []).forEach(vc => {
        lines.push(`vc${vc.vc_id} = ${String(vc.op)}(${fmtRef(vc.a)}, ${fmtRef(vc.b)})`);
    });
    (program.rules ?? []).forEach((rule, idx) => {
        const logic = String(rule.logic ?? 'AND');
        const conds = (rule.conditions ?? []).map(c => `${fmtRef(c.ref)} ${String(c.op)} ${fmtNum(c.threshold)}`);
        const timing = [
            rule.hold_ms ? `hold=${rule.hold_ms}ms` : '',
            rule.cooldown_ms ? `cooldown=${rule.cooldown_ms}ms` : '',
        ].filter(Boolean).join(', ');
        lines.push(`Rule ${idx + 1}: WHEN ${conds.join(` ${logic} `)}${timing ? ` (${timing})` : ''}`);
        for (const a of rule.actions ?? []) {
            const cmd = String(a.cmd);
            const target = cmd.startsWith('VAR_') ? `var${a.target}` : modLabel(a.target);
            const params = (a.params ?? []).map(p => fmtRef(p)).join(', ');
            lines.push(`  -> ${target}.${cmd}(${params}) [${String(a.mode ?? 'TRIGGER')}]`);
        }
    });
    return lines;
}
export function validateProgram(program, liveModules) {
    const errors = [];
    const warnings = [];
    if (!program || typeof program !== 'object' || Array.isArray(program)) {
        return { valid: false, errors: ['ECA program must be a JSON object'], warnings: [], bytecode_base64: null, byte_length: 0, decoded: null, summary_lines: [] };
    }
    const prog = program;
    const modsByUid = new Map();
    for (const m of liveModules ?? [])
        modsByUid.set(m.uid.toUpperCase(), m);
    if (prog.version !== undefined && prog.version !== 3 && prog.version !== 4) {
        errors.push(`Unsupported ECA version ${String(prog.version)}; expected 4`);
    }
    const variables = prog.variables ?? [];
    if (!Array.isArray(variables) || variables.length > LIMITS.vars) {
        errors.push(`variables must be an array of at most ${LIMITS.vars} numbers`);
    }
    const vcs = prog.virtual_channels ?? [];
    if (!Array.isArray(vcs) || vcs.length > LIMITS.vcs) {
        errors.push(`virtual_channels must be an array of at most ${LIMITS.vcs} entries`);
    }
    const rules = prog.rules;
    if (!Array.isArray(rules) || rules.length > LIMITS.rules) {
        errors.push(`rules must be an array of at most ${LIMITS.rules} rules`);
    }
    const definedVcs = new Set();
    const checkRef = (ref, loc) => {
        if (!ref || typeof ref !== 'object') {
            errors.push(`${loc}: reference must be an object`);
            return {};
        }
        const r = ref;
        const rt = r.type ?? REF.SLOT;
        if (!Number.isInteger(rt) || rt < 0 || rt > 3) {
            errors.push(`${loc}: invalid ref.type ${String(rt)}`);
            return {};
        }
        if (rt === REF.SLOT) {
            const rawId = r.id ?? r.uid;
            if (typeof rawId !== 'string' || !UID_HEX_RE.test(rawId.trim())) {
                errors.push(`${loc}: SLOT ref.id must be an 8-char hex UID, got ${String(rawId)}`);
                return { rt };
            }
            const uid = rawId.trim().toUpperCase();
            const ch = r.ch;
            if (typeof ch !== 'number' || !Number.isInteger(ch) || ch < 0 || ch > 255) {
                errors.push(`${loc}: invalid channel id ${String(ch)}`);
                return { rt, uid };
            }
            if (modsByUid.size > 0) {
                const mod = modsByUid.get(uid);
                if (!mod) {
                    errors.push(`${loc}: module UID ${uid} is not connected`);
                }
                else if (mod.descriptor?.channels?.length) {
                    const ids = new Set(mod.descriptor.channels.map(c => c.id));
                    if (!ids.has(ch)) {
                        errors.push(`${loc}: module ${uid} does not expose channel ${ch} (available: ${[...ids].join(', ')})`);
                    }
                }
            }
            return { rt, uid, ch };
        }
        if (rt === REF.VC) {
            if (typeof r.id !== 'number' || !Number.isInteger(r.id) || r.id < 0 || r.id >= LIMITS.vcs) {
                errors.push(`${loc}: VC ref.id must be 0..${LIMITS.vcs - 1}`);
            }
            else if (!definedVcs.has(r.id)) {
                warnings.push(`${loc}: references vc${r.id} not declared in virtual_channels`);
            }
        }
        else if (rt === REF.VAR) {
            if (typeof r.id !== 'number' || !Number.isInteger(r.id) || r.id < 0 || r.id >= LIMITS.vars) {
                errors.push(`${loc}: VAR ref.id must be 0..${LIMITS.vars - 1}`);
            }
            else if (Array.isArray(variables) && r.id >= variables.length) {
                warnings.push(`${loc}: references var${r.id} beyond variables length ${variables.length}`);
            }
        }
        return { rt };
    };
    if (Array.isArray(vcs)) {
        vcs.forEach((vc, idx) => {
            if (!vc || typeof vc !== 'object') {
                errors.push(`virtual_channels[${idx}] must be an object`);
                return;
            }
            if (Number.isInteger(vc.vc_id) && vc.vc_id >= 0 && vc.vc_id < LIMITS.vcs)
                definedVcs.add(vc.vc_id);
            else
                errors.push(`virtual_channels[${idx}].vc_id must be 0..${LIMITS.vcs - 1}`);
            if (resolveEnum(vc.op, VC_OP, VC_OP_NAME) === null) {
                errors.push(`virtual_channels[${idx}].op invalid: ${String(vc.op)}`);
            }
            checkRef(vc.a, `virtual_channels[${idx}].a`);
            if (vc.b !== undefined)
                checkRef(vc.b, `virtual_channels[${idx}].b`);
        });
    }
    if (Array.isArray(rules)) {
        rules.forEach((rule, rIdx) => {
            if (!rule || typeof rule !== 'object') {
                errors.push(`rules[${rIdx}] must be an object`);
                return;
            }
            if (!Array.isArray(rule.conditions) || rule.conditions.length === 0 || rule.conditions.length > LIMITS.conditions) {
                errors.push(`rules[${rIdx}].conditions must have 1..${LIMITS.conditions} items`);
            }
            if (!Array.isArray(rule.actions) || rule.actions.length === 0 || rule.actions.length > LIMITS.actions) {
                errors.push(`rules[${rIdx}].actions must have 1..${LIMITS.actions} items`);
            }
            if (resolveEnum(rule.logic ?? 'AND', LOGIC, LOGIC_NAME) === null) {
                errors.push(`rules[${rIdx}].logic invalid: ${String(rule.logic)}`);
            }
            const holdMs = boundedInt(rule.hold_ms, 0, 0xFFFFFFFF, 0);
            for (const [cIdx, cond] of (rule.conditions ?? []).entries()) {
                const info = checkRef(cond?.ref, `rules[${rIdx}].conditions[${cIdx}].ref`);
                if (resolveEnum(cond?.op, COND_OP, COND_OP_NAME) === null) {
                    errors.push(`rules[${rIdx}].conditions[${cIdx}].op invalid: ${String(cond?.op)}`);
                }
                if (typeof cond?.threshold !== 'number' || !Number.isFinite(cond.threshold)) {
                    errors.push(`rules[${rIdx}].conditions[${cIdx}].threshold must be a finite number`);
                }
                if (info.rt === REF.SLOT && info.ch !== undefined) {
                    if (holdMs > 0 && TRANSIENT_CHANNELS.has(info.ch)) {
                        errors.push(`rules[${rIdx}]: hold_ms must be 0 for transient channel ${info.ch}`);
                    }
                    if (info.uid && typeof cond?.threshold === 'number') {
                        const chMeta = modsByUid.get(info.uid)?.descriptor?.channels?.find(c => c.id === info.ch);
                        if (chMeta && chMeta.min !== undefined && chMeta.max !== undefined) {
                            if (cond.threshold < chMeta.min || cond.threshold > chMeta.max) {
                                warnings.push(`rules[${rIdx}].conditions[${cIdx}]: threshold ${cond.threshold} outside [${chMeta.min}, ${chMeta.max}]`);
                            }
                        }
                    }
                }
            }
            for (const [aIdx, act] of (rule.actions ?? []).entries()) {
                const cmdId = resolveEnum(act?.cmd, ACT, ACT_NAME);
                if (cmdId === null) {
                    errors.push(`rules[${rIdx}].actions[${aIdx}].cmd invalid: ${String(act?.cmd)}`);
                    continue;
                }
                if (resolveEnum(act?.mode ?? 'TRIGGER', ACTION_MODE, ACTION_MODE_NAME) === null) {
                    errors.push(`rules[${rIdx}].actions[${aIdx}].mode invalid: ${String(act?.mode)}`);
                }
                const params = act.params ?? [];
                const expected = ACT_PARAM_COUNTS[cmdId];
                if (!Array.isArray(params) || params.length > LIMITS.params) {
                    errors.push(`rules[${rIdx}].actions[${aIdx}].params invalid`);
                }
                else if (expected && !expected.includes(params.length)) {
                    errors.push(`rules[${rIdx}].actions[${aIdx}]: ${ACT_NAME[cmdId]} expects ${expected.join('/')} params, got ${params.length}`);
                }
                else {
                    for (const [pIdx, p] of params.entries()) {
                        if (typeof p === 'object' && p !== null) {
                            checkRef(p, `rules[${rIdx}].actions[${aIdx}].params[${pIdx}]`);
                        }
                    }
                }
                const targetRaw = act.target ?? act.uid;
                if (VAR_COMMANDS.has(cmdId)) {
                    if (typeof targetRaw !== 'number' || !Number.isInteger(targetRaw) || targetRaw < 0 || targetRaw >= LIMITS.vars) {
                        errors.push(`rules[${rIdx}].actions[${aIdx}].target must be var_id 0..${LIMITS.vars - 1}`);
                    }
                }
                else if (typeof targetRaw !== 'string' || !UID_HEX_RE.test(targetRaw.trim())) {
                    errors.push(`rules[${rIdx}].actions[${aIdx}].target must be an 8-char hex UID`);
                }
                else if (modsByUid.size > 0 && !modsByUid.has(targetRaw.trim().toUpperCase())) {
                    errors.push(`rules[${rIdx}].actions[${aIdx}]: target module UID ${targetRaw.toUpperCase()} is not connected`);
                }
            }
        });
    }
    if (errors.length > 0) {
        return { valid: false, errors, warnings, bytecode_base64: null, byte_length: 0, decoded: null, summary_lines: [] };
    }
    try {
        const bytes = encodeProgram(prog);
        const decoded = decodeBytecode(bytes);
        return {
            valid: true,
            errors: [],
            warnings,
            bytecode_base64: Buffer.from(bytes).toString('base64'),
            byte_length: bytes.length,
            decoded,
            summary_lines: describeProgram(decoded, liveModules),
        };
    }
    catch (err) {
        return {
            valid: false,
            errors: [err instanceof Error ? err.message : String(err)],
            warnings,
            bytecode_base64: null,
            byte_length: 0,
            decoded: null,
            summary_lines: [],
        };
    }
}
//# sourceMappingURL=eca.js.map