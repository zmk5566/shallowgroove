/**
 * Pure TypeScript ECA v4 bytecode encoder, decoder, and live-hardware validator.
 *
 * Byte-for-byte compatible with `frontend/js/eca-encoder.js`,
 * `frontend/js/eca-decoder.js`, and `frontend/bridge/eca_validator.py`.
 */
import type { HexEcaProgram, HexEcaValidationResult, HexModule } from './types.js';
export declare const CH: {
    readonly AX: 0;
    readonly AY: 1;
    readonly AZ: 2;
    readonly GX: 3;
    readonly GY: 4;
    readonly GZ: 5;
    readonly ACC_MAG: 6;
    readonly GYRO_MAG: 7;
    readonly PITCH: 8;
    readonly ROLL: 9;
    readonly AX_LPF: 10;
    readonly AY_LPF: 11;
    readonly AZ_LPF: 12;
    readonly ACC_MAG_LPF: 13;
    readonly JERK: 14;
    readonly SHAKE: 16;
    readonly STEP: 17;
    readonly FREEFALL: 18;
    readonly BPM: 24;
    readonly SPO2: 25;
    readonly BPM_AVG: 26;
    readonly HR_HIGH: 27;
    readonly HR_SPIKE: 28;
    readonly CELSIUS: 32;
    readonly HUMIDITY: 33;
    readonly HEAT_INDEX: 34;
    readonly KNOB: 40;
    readonly LIGHT: 41;
    readonly SYNTH_READY: 42;
    readonly TOUCH_READY: 43;
    readonly TOUCH_FIRST: 48;
};
export declare const REF: {
    readonly SLOT: 0;
    readonly CONST: 1;
    readonly VC: 2;
    readonly VAR: 3;
};
export declare const VC_OP: {
    readonly ADD: 0;
    readonly SUB: 1;
    readonly MUL: 2;
    readonly DIV: 3;
    readonly ABS: 4;
    readonly NEG: 5;
    readonly MIN: 6;
    readonly MAX: 7;
    readonly MAP: 8;
    readonly CLAMP: 9;
    readonly DIFF: 10;
};
export declare const COND_OP: {
    readonly GT: 0;
    readonly LT: 1;
    readonly GTE: 2;
    readonly LTE: 3;
    readonly EQ: 4;
    readonly NEQ: 5;
};
export declare const LOGIC: {
    readonly AND: 0;
    readonly OR: 1;
};
export declare const ACTION_MODE: {
    readonly TRIGGER: 0;
    readonly WHILE_TRUE: 1;
    readonly STREAM: 2;
};
export declare const ACT: {
    readonly LED_OFF: 0;
    readonly LED_SOLID: 1;
    readonly LED_RAMP: 2;
    readonly LED_BREATHE: 3;
    readonly LED_BLINK: 4;
    readonly LED_RAINBOW: 5;
    readonly LED_STOP: 6;
    readonly VIBRATE: 16;
    readonly VIBRATE_PULSE: 17;
    readonly VIBRATE_RAMP: 18;
    readonly VIBRATE_STOP: 19;
    readonly VAR_SET: 32;
    readonly VAR_INC: 33;
    readonly VAR_RESET: 34;
    readonly VAR_TOGGLE: 35;
    readonly AUDIO_SET_TONE: 48;
    readonly AUDIO_STOP: 49;
    readonly SYNTH_SET_PARAMETER: 50;
    readonly SYNTH_PANIC: 51;
    readonly SYNTH_NOTE_ON: 52;
    readonly SYNTH_NOTE_OFF: 53;
    readonly SYNTH_ENGINE_PANIC: 54;
    readonly SYNTH_ENGINE_PARAMETER: 55;
    readonly MOTOR_SET: 64;
};
export declare function encodeProgram(program: HexEcaProgram): Uint8Array;
export declare function programToBase64(program: HexEcaProgram): string;
export declare function decodeBytecode(input: Uint8Array | string): HexEcaProgram;
export declare function describeProgram(program: HexEcaProgram, modules?: HexModule[]): string[];
export declare function validateProgram(program: unknown, liveModules?: HexModule[]): HexEcaValidationResult;
//# sourceMappingURL=eca.d.ts.map