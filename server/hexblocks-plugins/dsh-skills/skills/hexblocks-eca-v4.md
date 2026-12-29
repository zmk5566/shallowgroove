# HexBlocks ECA v4 Authoring Reference

Use this specification whenever authoring, validating (`hex_validate_eca`), proposing (`studio_propose_rules`), or deploying (`hex_deploy_eca`) Hub-resident Event-Condition-Action programs.

## Workflow Discipline
1. Always call `hex_inspect_topology` first to get exact 8-char hex `uid`s, declared channel IDs, and `[min, max]` ranges. Never invent generic names like `"imu"` or `"led"` in `ref.id` or `action.target`.
2. Call `hex_validate_eca` before deploying or proposing; fix any errors or out-of-range warnings.
3. For standalone/offline reactive behavior (<10 ms latency), deploy ECA v4 rules to the Hub. For immediate tests or cross-app physical cues, use `hex_trigger_actuator`.

## Full ECA v4 JSON Schema
```json
{
  "version": 4,
  "variables": [0.0],
  "virtual_channels": [
    {
      "vc_id": 0,
      "op": "ADD|SUB|MUL|DIV|ABS|NEG|MIN|MAX|MAP|CLAMP|DIFF",
      "a": { "type": 0, "id": "A1B2C3D4", "ch": 41 },
      "b": { "type": 1, "value": 0.0 },
      "c_const": 1.0
    }
  ],
  "rules": [
    {
      "hold_ms": 0,
      "cooldown_ms": 500,
      "logic": "AND",
      "conditions": [
        { "ref": { "type": 0, "id": "A1B2C3D4", "ch": 41 }, "op": "LT", "threshold": 0.3 }
      ],
      "actions": [
        {
          "target": "DEADBEEF",
          "cmd": "LED_SOLID",
          "mode": "WHILE_TRUE",
          "delay_ms": 0,
          "duration_ms": 0,
          "update_interval_ms": 50,
          "params": [
            { "type": 1, "value": 255 },
            { "type": 1, "value": 180 },
            { "type": 1, "value": 80 }
          ]
        }
      ]
    }
  ]
}
```

## Limits
- `variables`: up to 8 floats (`var_id` 0..7)
- `virtual_channels`: up to 8 (`vc_id` 0..7)
- `rules`: up to 32 rules; each rule has 1..4 `conditions` and 1..4 `actions`; each action has 0..4 `params`
- Compiled bytecode max size: 4096 bytes

## Reference Types (`ref.type`)
- `0` (`SLOT`): physical sensor channel — `id` = 8-hex module UID, `ch` = channel ID
- `1` (`CONST`): constant float — `value` = number
- `2` (`VC`): virtual channel — `id` = `vc_id` (0..7), `ch` = 0
- `3` (`VAR`): workspace variable — `id` = `var_id` (0..7), `ch` = 0

## Condition Operators
`GT`, `LT`, `GTE`, `LTE`, `EQ`, `NEQ`

## Virtual Channel Ops
- Binary: `ADD`, `SUB`, `MUL`, `DIV`, `MIN`, `MAX`
- Unary: `ABS`, `NEG`, `DIFF` (rate-of-change `a - prev(a)`)
- Range: `MAP` (linear map `a` from `[b.value, c_const]` to `[0, 1]`), `CLAMP` (clamp `a` to `[b.value, c_const]`)

## Cooperative Timing Semantics (v4)
- `hold_ms`: condition must stay continuously true before episode starts. **MUST be `0` for transient event channels (`SHAKE=16`, `STEP=17`, `FREEFALL=18`, `HR_HIGH=27`, `HR_SPIKE=28`)!** Use action `delay_ms` to delay response instead.
- `cooldown_ms`: minimum time between false→true episodes.
- `mode`:
  - `TRIGGER`: fires once per rising edge; delayed triggers survive transient event expiry.
  - `WHILE_TRUE`: active only while condition holds, automatically stops when false.
  - `STREAM`: refreshes dynamic sensor/VC/VAR action params every `update_interval_ms` (20..800 ms) while true.

## Action Commands & Exact Param Counts
- **LED** (target = LED UID): `LED_OFF` (0), `LED_SOLID` (3: R, G, B 0..255), `LED_RAMP` (0 or 3), `LED_BREATHE` (0 or 3), `LED_BLINK` (0 or 3), `LED_RAINBOW` (0), `LED_STOP` (0)
- **Vibration** (target = Vib UID): `VIBRATE` (1: intensity 0..100), `VIBRATE_PULSE` (4: intensity, on_ms, off_ms, count), `VIBRATE_RAMP` (2: from%, to%), `VIBRATE_STOP` (0)
- **Audio** (target = Audio UID): `AUDIO_SET_TONE` (2: freq_hz 0..5000, amp 0..255), `AUDIO_STOP` (0)
- **Motor** (target = Motor/MotorHub UID): `MOTOR_SET` (4: motor 1|2, mode 0=stop|1=fwd|2=rev, speed 0..255, duration_ms)
- **Synthesizer** (target = Luckfox Synth UID): `SYNTH_SET_PARAMETER` (3: token_lo, token_hi, value), `SYNTH_PANIC` (0), `SYNTH_NOTE_ON` (4: engine, noteId, midi, velocity), `SYNTH_NOTE_OFF` (2: engine, noteId), `SYNTH_ENGINE_PANIC` (1: engine), `SYNTH_ENGINE_PARAMETER` (4: engine, token_lo, token_hi, value)
- **Variables** (target = integer `var_id` 0..7): `VAR_SET` (1: value), `VAR_INC` (1: delta), `VAR_RESET` (0), `VAR_TOGGLE` (0)
