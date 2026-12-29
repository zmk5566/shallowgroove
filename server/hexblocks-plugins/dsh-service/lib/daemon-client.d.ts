import type { HexDaemonHealth, HexScope, HexSnapshot } from './types.js';
export interface DaemonClientOptions {
    daemonUrl?: string;
    daemonToken?: string;
    autoSpawn?: boolean;
    pythonPath?: string;
    bridgeDir?: string;
    sim?: boolean;
    simDemo?: boolean;
    scopes?: HexScope[];
    onEvent?: (event: Record<string, unknown>) => void;
    onSnapshot?: (snapshot: HexSnapshot) => void;
    onConnected?: (info: {
        url: string;
        mode: string;
    }) => void;
    onDisconnected?: (reason: string) => void;
}
export declare class HexblocksDaemonClient {
    private readonly opts;
    private baseUrl;
    private token;
    private ws;
    private child;
    private closed;
    private reconnectTimer;
    private reconnectDelayMs;
    private lastSnapshot;
    private connected;
    constructor(opts?: DaemonClientOptions);
    get url(): string;
    get isConnected(): boolean;
    get cachedSnapshot(): HexSnapshot | null;
    start(): Promise<void>;
    close(): Promise<void>;
    probeHealth(): Promise<HexDaemonHealth | null>;
    getHealth(): Promise<HexDaemonHealth>;
    getSnapshot(windowMs?: number): Promise<HexSnapshot>;
    control<T = Record<string, unknown>>(action: string, params?: Record<string, unknown>): Promise<T>;
    private resolveBridgeScript;
    private resolvePython;
    private spawnDaemon;
    private openEventStream;
}
//# sourceMappingURL=daemon-client.d.ts.map