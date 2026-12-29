import type { Context } from '@deepseek-ai/cordis';
import type { HexScope } from '@hexblocks/dsh-service';
import '@hexblocks/dsh-service';
export declare const name = "hexblocks-tools";
export declare const inject: readonly ["tools", "hexblocks"];
export interface HexblocksToolsConfig {
    scopes?: HexScope[];
}
export declare function apply(ctx: Context, config?: HexblocksToolsConfig): void;
//# sourceMappingURL=index.d.ts.map