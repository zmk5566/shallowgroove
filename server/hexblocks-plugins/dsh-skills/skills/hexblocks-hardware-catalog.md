# HexBlocks Hardware Kit Catalog & Module Reference

Use this catalog when recommending modules for a physical prototype or interpreting connected module descriptors.

## Standard Kit Modules
- **`imu`** (MPU-6050) — Motion, tilt, orientation, taps, shakes, free-fall, step count.
  - Channels: `AX:0, AY:1, AZ:2, GX:3, GY:4, GZ:5, ACC_MAG:6, GYRO_MAG:7, PITCH:8, ROLL:9, AX_LPF:10..ACC_MAG_LPF:13, JERK:14, SHAKE:16, STEP:17, FREEFALL:18`.
- **`light`** (GL5528 LDR) — Ambient brightness normalized `0..1`. Channel: `LIGHT:41`.
- **`knob`** (WH148 B100K pot) — Continuous rotary control `0..1`. Channel: `KNOB:40`.
- **`touch_key12` / `touch_raw36` (HEX25)** (MPR121 capacitive touch) — Held key levels (`0=up, 1=down`) on channels `48..71`, health `TOUCH_READY:43`.
  - When bridged via Hexblocks Connect, HEX25 also provides derived channels `240` (outer ring 12-step position `0..1`), `241` (outer ring touching `0|1`), and `242` (spiral MIDI pitch `60..83`).
- **`led`** (NeoPixel x8 RGB ring) — Actuator for visual feedback (solid, breathe, blink, ramp, rainbow).
- **`vibration`** (DRV2605L + ERM) — Haptic actuator for eyes-free tactile pulses, ramps, and sustained buzz.
- **`audio`** (MAX98357A I2S + 8Ω speaker) — Tone/simple synth actuator for audible cues and theremin prototypes.
- **`motor` / `motor_hub`** (DRV8410 dual motor) — Two independent bidirectional DC motors (M1/M2). On `motor_hub`, onboard M1/M2 are exposed as a built-in dual motor without consuming a CAN slot.
- **`synthesizer`** (Luckfox Faust Synth Block) — Exposes live DSP parameter keys and ranges via its descriptor (`SYNTH_SET_PARAMETER` with 32-bit FNV-1a token halves).
- **`temp` / `hr` / `loralog`** — Environmental (`CELSIUS:32, HUMIDITY:33, HEAT_INDEX:34`), biometric (`BPM:24, SPO2:25, HR_HIGH:27, HR_SPIKE:28`), and LoRa batch telemetry logger modules.

## Semantic Continuity Principle
- Every physical module carries a stable 8-hex UID (`uid`). Moving a module between Hub faces or stacking it onto another module preserves its UID, so ECA rules and software mappings stay intact automatically.
- Always distinguish **what the kit supports** (this catalog) from **what is currently attached** (`hex_inspect_topology`).
