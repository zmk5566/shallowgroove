import { Service, type Context } from '@deepseek-ai/cordis';
import { HexblocksDaemonClient } from './daemon-client.js';
import { type HexActuatorCommand, type HexDaemonHealth, type HexEcaProgram, type HexEcaSnapshot, type HexEcaValidationResult, type HexModule, type HexOscTarget, type HexScope, type HexSensorReading, type HexSnapshot, type HexTriggerFiredEvent, type HexTriggerRule, type HexblocksServiceConfig } from './types.js';
declare module '@deepseek-ai/cordis' {
    interface Context {
        hexblocks: HexblocksService;
    }
    interface Events {
        'hexblocks/connected'(info: {
            url: string;
            mode: string;
        }): void;
        'hexblocks/disconnected'(reason: string): void;
        'hexblocks/module-attached'(module: HexModule): void;
        'hexblocks/module-detached'(uid: string): void;
        'hexblocks/topology-changed'(snapshot: HexSnapshot): void;
        'hexblocks/eca-changed'(eca: HexEcaSnapshot): void;
        'hexblocks/trigger-fired'(event: HexTriggerFiredEvent): void;
    }
}
export declare class HexblocksService extends Service<HexblocksServiceConfig> {
    readonly client: HexblocksDaemonClient;
    readonly configuredScopes: ReadonlySet<HexScope>;
    private readonly triggers;
    private knownModuleUids;
    constructor(ctx: Context, config?: HexblocksServiceConfig);
    [Service.init](): Promise<void>;
    private stop;
    get daemonUrl(): string;
    get isConnected(): boolean;
    hasScope(scope: HexScope): boolean;
    isSimMode(): boolean;
    getHealth(): Promise<HexDaemonHealth>;
    getSnapshot(windowMs?: number): Promise<HexSnapshot>;
    readSensors(options?: {
        uid?: string;
        channelIds?: number[];
        windowMs?: number;
    }): Promise<HexSensorReading[]>;
    triggerActuator(command: HexActuatorCommand): Promise<Record<string, unknown>>;
    stopAllActuators(): Promise<{
        stopped: Array<{
            uid: string;
            cmd: number;
        }>;
    }>;
    validateEcaLocal(program: unknown, liveModules?: HexModule[]): HexEcaValidationResult;
    validateEca(program: HexEcaProgram, options?: {
        checkLive?: boolean;
    }): Promise<HexEcaValidationResult>;
    deployEca(program: HexEcaProgram, options?: {
        checkLive?: boolean;
    }): Promise<Record<string, unknown>>;
    controlEca(op: 'run' | 'stop' | 'clear' | 'erase_nvs'): Promise<Record<string, unknown>>;
    refreshTopology(): Promise<Record<string, unknown>>;
    listSerialPorts(): Promise<{
        ports: Array<Record<string, unknown>>;
    }>;
    scanBle(durationSec?: number): Promise<{
        devices: Array<Record<string, unknown>>;
    }>;
    connectSource(kind: 'ble' | 'serial', address?: string, label?: string): Promise<Record<string, unknown>>;
    disconnectSource(sourceId: string): Promise<Record<string, unknown>>;
    configureOsc(op: 'add' | 'update' | 'remove' | 'auto_populate', payload: {
        id?: string;
        target?: Partial<HexOscTarget>;
    }): Promise<Record<string, unknown>>;
    simCommand(command: string): Promise<Record<string, unknown>>;
    watchTrigger(rule: HexTriggerRule, handler: (event: HexTriggerFiredEvent) => void): () => void;
    private assertScope;
    private handleDaemonEvent;
    private evaluateTriggers;
}
//# sourceMappingURL=service.d.ts.map