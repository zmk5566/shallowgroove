export type HexScope = 'read' | 'actuate' | 'program' | 'admin';
export declare const ALL_HEX_SCOPES: readonly HexScope[];
export interface HexChannelDescriptor {
    id: number;
    label: string;
    min?: number;
    max?: number;
    kind?: string;
    unit?: string;
    context?: string;
    midiPitch?: number;
    derived?: boolean;
    immediate?: boolean;
}
export interface HexSensorSummary {
    channel_id: number;
    current: number;
    min: number;
    max: number;
    avg: number;
    sample_count: number;
    last_at: number;
    age_ms: number;
}
export interface HexModuleDescriptor {
    name?: string;
    nm?: string;
    type?: string;
    cat?: string;
    color?: string;
    version?: string;
    ver?: string;
    caps?: Array<Record<string, unknown>>;
    channels?: HexChannelDescriptor[];
    [key: string]: unknown;
}
export interface HexModule {
    uid: string;
    id: string;
    name: string;
    type: string;
    slot?: number | null;
    face?: number;
    color?: string;
    parent_uid?: string | null;
    parent_is_hub?: boolean | null;
    parent_remote?: boolean;
    parent_face?: number;
    source_id?: string;
    source_kind?: string;
    active_link?: string;
    transport_mode?: string;
    topology_state?: string;
    descriptor?: HexModuleDescriptor | null;
    sensors?: Record<string, HexSensorSummary>;
    channels?: Record<string, number>;
    actuator?: Record<string, unknown>;
}
export interface HexSource {
    id: string;
    kind: string;
    label: string;
    address?: string;
    connected: boolean;
    moduleCount: number;
    uids?: string[];
}
export interface HexTransportStatus {
    connected: boolean;
    kind: string;
    label: string;
}
export interface HexEcaRef {
    type?: number;
    id?: string | number;
    uid?: string;
    ch?: number;
    value?: number;
}
export interface HexEcaVirtualChannel {
    vc_id: number;
    op: string | number;
    a: HexEcaRef;
    b?: HexEcaRef;
    c_const?: number;
}
export interface HexEcaCondition {
    ref: HexEcaRef;
    op: string | number;
    threshold: number;
    hold_ms?: number;
    cooldown_ms?: number;
}
export interface HexEcaAction {
    target: string | number;
    uid?: string;
    slot?: number;
    cmd: string | number;
    mode?: string | number;
    delay_ms?: number;
    duration_ms?: number;
    update_interval_ms?: number;
    params?: Array<HexEcaRef | number>;
}
export interface HexEcaRule {
    conditions: HexEcaCondition[];
    logic?: string | number;
    hold_ms?: number;
    cooldown_ms?: number;
    actions: HexEcaAction[];
}
export interface HexEcaProgram {
    version?: number;
    variables?: number[];
    virtual_channels?: HexEcaVirtualChannel[];
    rules: HexEcaRule[];
}
export interface HexEcaValidationResult {
    valid: boolean;
    errors: string[];
    warnings: string[];
    bytecode_base64: string | null;
    byte_length: number;
    decoded: HexEcaProgram | null;
    summary_lines: string[];
}
export interface HexEcaSnapshot {
    status: {
        running?: boolean;
        has_program?: boolean;
        num_rules?: number;
        num_vcs?: number;
        raw_len?: number;
        nvs_stored?: boolean;
    } | null;
    bytecode_base64: string | null;
    rules: HexEcaProgram | null;
    summary_lines: string[];
}
export interface HexOscTarget {
    id: string;
    host: string;
    port: number;
    enabled?: boolean;
    sensors_filter?: string[];
    actuators_enabled?: boolean;
    rate_limit_hz?: number;
    mappings?: Array<Record<string, unknown>>;
}
export interface HexSnapshot {
    type: 'snapshot';
    version: number;
    mode: string;
    scopes: HexScope[];
    port: number;
    ingressUrl: string;
    eventsUrl: string;
    transport: HexTransportStatus;
    sources: HexSource[];
    modules: HexModule[];
    actuators: Record<string, Record<string, unknown>>;
    eca: HexEcaSnapshot;
    osc: HexOscTarget[];
    timestamp: number;
}
export interface HexDaemonHealth {
    ok: boolean;
    version: number;
    mode: string;
    port: number;
    scopes: HexScope[];
    authRequired: boolean;
    sourceCount: number;
    moduleCount: number;
    subscriberCount: number;
}
export interface HexActuatorCommand {
    uid: string;
    cmd: string | number;
    params?: number[];
}
export interface HexSensorReading {
    uid: string;
    moduleId: string;
    moduleName: string;
    channelId: number;
    label: string;
    unit?: string;
    kind?: string;
    min?: number;
    max?: number;
    current: number;
    windowMin: number;
    windowMax: number;
    windowAvg: number;
    sampleCount: number;
    ageMs: number;
}
export interface HexTriggerRule {
    id: string;
    uid: string;
    channelId: number;
    op: 'GT' | 'LT' | 'GTE' | 'LTE';
    threshold: number;
    cooldownMs?: number;
    edgeOnly?: boolean;
}
export interface HexTriggerFiredEvent {
    ruleId: string;
    uid: string;
    channelId: number;
    value: number;
    threshold: number;
    op: HexTriggerRule['op'];
    at: number;
}
export interface HexblocksServiceConfig {
    daemonUrl?: string;
    daemonToken?: string;
    autoSpawn?: boolean;
    pythonPath?: string;
    bridgeDir?: string;
    sim?: boolean;
    simDemo?: boolean;
    scopes?: HexScope[];
    maxActuatorDurationMs?: number;
}
//# sourceMappingURL=types.d.ts.map