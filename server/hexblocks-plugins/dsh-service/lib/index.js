import Schema from '@deepseek-ai/schemastery';
import { HexblocksService } from './service.js';
export const name = 'hexblocks-service';
export const Config = Schema.object({
    daemonUrl: Schema.string().default('http://127.0.0.1:8768').description('Loopback URL of the HexBlocks hardware daemon.'),
    daemonToken: Schema.string().default('').description('Optional bearer token for POST /api/control.'),
    autoSpawn: Schema.boolean().default(false).description('Spawn local serial_bridge.py --daemon when daemonUrl is unreachable.'),
    pythonPath: Schema.string().default('').description('Python executable used when autoSpawn is enabled (empty = auto-detect).'),
    bridgeDir: Schema.string().description('Path to HexBlocks frontend/bridge directory when autoSpawn is enabled.'),
    sim: Schema.boolean().default(false).description('Start auto-spawned daemon in simulator mode.'),
    simDemo: Schema.boolean().default(false).description('Auto-load demo modules in auto-spawned simulator mode.'),
    scopes: Schema.array(Schema.union(['read', 'actuate', 'program', 'admin']))
        .default(['read', 'actuate', 'program', 'admin'])
        .description('Enabled control capability scopes.'),
    maxActuatorDurationMs: Schema.number().default(5000).description('Safety lease cap for timed actuators (ms).'),
});
Object.assign(HexblocksService, { Config });
export default HexblocksService;
export { HexblocksService } from './service.js';
export { HexblocksDaemonClient } from './daemon-client.js';
export * from './eca.js';
export * from './types.js';
//# sourceMappingURL=index.js.map