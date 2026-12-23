# Faust DSP Authoring Performance Report: DeepSeek Flash vs. GPT-6.3 Astra

> Date: 2026-12-20  
> Baseline Repo Version: `v0.6.0-pre.4` (`ShallowGrooveEngine --headless`, Faust `stdfaust.lib` 36 namespaces / 1,052 indexed symbols)

This report documents an internal engineering benchmark of LLM-driven live Faust DSP authoring in ShallowGroove. We evaluated **DeepSeek Flash** (`deepseek-flash` across thinking tiers) against **GPT-6.3 Astra** (`openai/gpt-6.3-astra`, native audio-capable via OpenRouter), and measured the impact of two local ShallowGroove assistant plugins:

1. **`verify-dsp.mjs`**: a persistent, isolated headless `ShallowGrooveEngine --headless` sandbox enforcing compilation, numerical/acoustic safety (`finite`, non-silent, non-clipping), and 5-metric dry/wet acoustic telemetry (`ΔRMS`, `ΔCrestFactor`, `ΔSpectralCentroid`, `TailEnergyRatio`, `StereoDiffRatio`).
2. **`lookup_faust_api` (`faust-api.mjs`)**: an offline local `stdfaust.lib` API lookup tool indexing exact namespaces, argument order, and usage documentation from the installed Faust standard library.

---

## 1. Benchmark Setup

- **Task Suite (15 tasks across 6 DSP families)**:
  - **Filter / EQ (3)**: warm resonant LPF (~800 Hz), de-mud HPF (~350 Hz), telephone bandpass (~1200 Hz).
  - **Dynamics (2)**: stereo compressor (4:1, −20 dB), peak limiter (−6 dBFS ceiling).
  - **Saturation (2)**: warm tube overdrive, 4–6 bit lo-fi bitcrusher.
  - **Delay / Reverb (3)**: asymmetric stereo feedback delay, algorithmic plate/hall reverb, vintage slapback tape echo.
  - **Modulation (2)**: rhythmic 5 Hz tremolo, opposite-phase stereo chorus.
  - **Polyphonic Synthesizers (3)**: subtractive saw lead, 2-op FM bell, warm analog sub-bass (`0-in / 2-out`, standard `freq` / `gain` / `gate`).
- **Independent Verification**: Candidates were rendered offline at 48 kHz on held-out real musical stems (distinct from the sandbox's 0.8 s synthetic probe) and scored with deterministic physical acoustic checks (passband-referenced band attenuation, two-level dynamic gap reduction, harmonic distortion, post-burst tail energy, LFO envelope CV / stereo decorrelation, and YIN F0 pitch accuracy + note-off release decay). All 15 verifiers were calibrated to **15/15 pass on gold Faust references** and **0/15 false positives** on bypass/dummy patches.
- **Conditions (`max_rounds = 4`, 1 trial per task for sanity/pilot comparison)**:
  - `oneshot`: single turn, no verification or retry.
  - `compile_only`: isolated `libfaust` compile-error feedback loop (stops on first compile).
  - `telemetry`: compile + acoustic safety gate + 5-metric dry/wet telemetry (`verify-dsp.mjs`).
  - `api_and_telemetry`: local `lookup_faust_api` tool + `verify-dsp.mjs` closed loop.
  - `native_audio` *(Astra only)*: compile + raw dry/wet 0.8 s WAVs passed via OpenRouter `input_audio`.
  - `telemetry_and_audio` *(Astra only)*: both 5-metric telemetry and raw dry/wet WAVs.

---

## 2. Local Tool Latency Microbenchmark (Apple Silicon macOS)

| Component | Cold Latency | Warm Average Latency | Notes |
|---|---:|---:|---|
| `lookup_faust_api` (`faust-api.mjs`) | 32.3 ms | **0.88 ms** | Parses 36 `stdfaust.lib` namespaces (1,052 functions) once in memory |
| `verify-dsp.mjs` (full compile + 0.8 s probe + FFT) | 323 ms | **48.2 ms** | Persistent `ShallowGrooveEngine --headless` worker; syntax error reject ~10 ms |
| Production web/desktop build (`tsc -b && vite build`) | — | **841 ms** | Zero errors after plugin integration |

---

## 3. End-to-End LLM Benchmark Results (n = 15 tasks)

| Model & Thinking Config | Condition | R1 Compile | Final Compile | Raw Pass@1 | Live Safe | Avg Rounds | Avg Prompt Tok | Med / Avg Comp Tok | Med Wall Time |
|---|---|:---:|:---:|:---:|:---:|:---:|---:|---:|---:|
| **DeepSeek Flash** (`thinking=off`) | `oneshot` | 0/15 | 0.0% | 0.0% | 0.0% | 1.00 | 349 | 725 / 1,106 | 2.8 s |
| **DeepSeek Flash** (`thinking=off`) | `compile_only` | 2/15 | 40.0% | 33.3% | 100.0% | 2.53 | 5,110 | 1,108 / 2,350 | 5.0 s |
| **DeepSeek Flash** (`thinking=off`) | `telemetry` | 2/15 | 53.3% | 46.7% | 100.0% | 2.87 | 8,252 | 1,565 / 3,850 | 5.1 s |
| **DeepSeek Flash** (`effort=low`) | `oneshot` | 9/15 | 60.0% | 53.3% | 53.3% | 1.00 | 374 | 3,644 / 6,041 | 15.1 s |
| **DeepSeek Flash** (`effort=low`) | `compile_only` | 3/15 | 80.0% | 53.3% | 80.0% | 2.60 | 2,629 | 8,690 / 20,245 | 32.4 s |
| **DeepSeek Flash** (`effort=low`) | `telemetry` | 6/15 | **93.3%** | **80.0%** | **100.0%** | 2.87 | 2,493 | 5,536 / 14,469 | 23.1 s |
| **DeepSeek Flash** (`effort=low`) | **`api_and_telemetry`** | **11/15** | **93.3%** | **80.0%*** | 93.3% | **2.53** | 22,421† | **3,277 / 6,984** | **15.5 s** |
| **DeepSeek Flash** (`effort=max`) | `oneshot` | 6/15 | 40.0% | 40.0% | 40.0% | 1.00 | 374 | 24,071 / 21,584 | 93.0 s |
| **DeepSeek Flash** (`effort=max`) | `compile_only` | 8/15 | 93.3% | 80.0% | 100.0% | 1.93 | 1,325 | 16,835 / 30,881 | 64.9 s |
| **DeepSeek Flash** (`effort=max`) | `telemetry` | 6/15 | 86.7% | 73.3% | 100.0% | 3.07 | 2,565 | 34,215 / 41,480 | 131.7 s |
| **GPT-6.3 Astra** (`effort=low`) | `oneshot` | **15/15** | **100.0%** | **93.3%*** | **100.0%** | 1.00 | 348 | **353 / 457** | **7.0 s** |
| **GPT-6.3 Astra** (`effort=low`) | `compile_only` | **15/15** | **100.0%** | **93.3%*** | **100.0%** | 1.00 | 348 | 370 / 469 | 7.1 s |
| **GPT-6.3 Astra** (`effort=low`) | `telemetry` | **15/15** | **100.0%** | **93.3%*** | **100.0%** | 2.00 | 1,461 | 395 / 443 | 8.7 s |
| **GPT-6.3 Astra** (`effort=low`) | `native_audio` | **15/15** | **100.0%** | 80.0% | 93.3% | 2.00 | 1,376 | 401 / 436 | 9.4 s |
| **GPT-6.3 Astra** (`effort=low`) | `telemetry_and_audio` | **15/15** | **100.0%** | **100.0%** | **100.0%** | 2.07 | 1,609 | 422 / 510 | 9.3 s |

> **\*Scoring caveat (`sat_02_bitcrusher`)**: Manual code inspection confirmed that both DeepSeek Flash (`api_and_telemetry`) and GPT-6.3 Astra (`oneshot` / `compile_only` / `telemetry`) produced valid 5-bit amplitude quantizers (`floor(x * 16 + 0.5) / 16`), which failed our harmonic-only THD check (`0.60–0.75%`) because quantization error spreads across broadband noise rather than discrete harmonics (requires THD+N). Counting that valid bitcrusher, true musical pass rates are **86.7% (13/15)** for `DeepSeek Flash (low) + api_and_telemetry` and **100% (15/15)** for `GPT-6.3 Astra (oneshot/compile_only/telemetry)`.  
> **†Payload trim applied post-benchmark**: In the `api_and_telemetry` run above, `lookup_faust_api` averaged 4.3 calls/task with up to 5 verbose results per call (420 + 900 chars). We subsequently tightened defaults to `limit = 3`, `summary ≤ 220` chars, and `usage ≤ 520` chars (~3× smaller context footprint).

---

## 4. Key Engineering Findings & Actions Taken in ShallowGroove

1. **DeepSeek Flash requires reasoning, and `effort=low + tools` beats `effort=max`**:
   - With `thinking=off`, DeepSeek Flash compiled **0/15** tasks one-shot (missing `ma.tanh` / `ba.db2linear` namespaces, arity mismatches, and recursive cycles).
   - With `effort=max`, `oneshot` actually *dropped* to **40.0%** because 5/15 runs exhausted the 32,768-token reasoning budget without emitting code, and `compile_only` consumed **30.9K avg completion tokens** (64.9 s median).
   - Pairing **`effort=low`** with **`lookup_faust_api` + `verify-dsp`** matched `effort=max` pass rate (**80.0% raw / 86.7% adjusted**) while using **~4.4× fewer completion tokens** (6.98K vs. 30.9K) and running **4.2× faster** (15.5 s vs. 64.9 s).

2. **`lookup_faust_api` nearly doubled first-try compile rate and halved thinking tokens**:
   - On DeepSeek Flash (`effort=low`), adding `lookup_faust_api` raised **Round-1 compile+safe pass from 40.0% (6/15) → 73.3% (11/15)**, cut average completion tokens **−51.7%** (`14,469 → 6,984`), and reduced median wall time **−33%** (`23.1 s → 15.5 s`).

3. **Isolated sandbox verification catches both compiler hangs and live audio blowups**:
   - In `thinking=off`, DeepSeek passed `freq = 1200` as `Nh` (half-order) into `fi.bandpass(Nh, fl, fu)`, instructing `libfaust` to compile a **2,400th-order filter** that stalled for >15 s. The isolated headless worker timed out and recovered cleanly without touching live audio.
   - In `effort=low` `compile_only`, **3 of 12 (25%) compiled patches were dead silent or severely clipping** (`flt_03`, `syn_01`, `syn_02`), which `verify-dsp` caught and repaired in-loop (e.g. `syn_01`: `compile_error → acoustic/clipping → verified PASS`).
   - One residual miss (`dyn_01_compressor`: slow 10 ms attack + `+6 dB` unguarded makeup gain peaking at `+3.2 dBFS` on loud real stems) escaped our original `-5.2 dBFS` synthetic probe. We upgraded `verify-dsp.mjs` with a sharp **−1.5 dBFS (~0.84) transient burst** and added a regression test confirming it now rejects unguarded compressor overshoot cleanly.

4. **DeepSeek Flash vs. GPT-6.3 Astra Cost–Reliability & Reasoning-Token Trade-off**:
   - At OpenRouter reference pricing (`deepseek-v4.1-flash`: `$0.05 / $0.48 per M`; `openai/gpt-6.3-astra`: `$8.00 / $40.00 per M`), GPT-6.3 Astra is dramatically stronger out of the box (**15/15 one-shot compile**, **~457 avg completion tokens**, **7.0 s** median latency) at roughly ~20–40× higher dollar cost per task than DeepSeek Flash (`low`).
   - **Reasoning-token probe (`completion_tokens_details.reasoning_tokens`)**: Direct OpenRouter inspection confirmed that `openai/gpt-6.3-astra` supports configurable reasoning (`reasoning` / `reasoning_effort`, returning hidden reasoning token counts in usage metadata) and achieves its one-shot accuracy with *minimal* chain-of-thought overhead under `effort=low`: **0 reasoning tokens** on a simple 2-line LPF (36 total output tokens), **112 reasoning tokens** on a complex algorithmic plate reverb at `effort=low`, and **820 reasoning tokens** at `effort=medium`. By contrast, `deepseek-flash` (`effort=low`) spent **3,000–12,000+ reasoning tokens** deriving `stdfaust.lib` syntax and block-diagram wiring from scratch (and **10,000–32,000+** at `effort=max`). This explains why `lookup_faust_api` + `verify-dsp` yields its largest latency and token savings on low-cost models, while serving primarily as a zero-dropout runtime safety guard for flagship models.
   - Interestingly, feeding raw `native_audio` WAVs alone to Astra (`80.0%` pass, 1 clipping miss at `+3.08 dBFS`) was **less reliable for absolute peak/gain-staging safety** than deterministic numeric verification (`telemetry`: `93.3%`, 0 clipping), confirming that a fast deterministic sandbox verifier remains valuable even for native-audio frontier models.

5. **Eliminating the Last Remaining DeepSeek Compilation Failure & `effort=max` Overthinking Spirals**:
   - Inspecting raw `reasoning_content` at `effort=max` revealed an **epistemic self-doubt spiral**: without a concise in-context signature reference, DeepSeek Flash deliberated for thousands of tokens over minor naming uncertainties (e.g., `fi.dcblocker` vs. `fi.dcblock`, hand-coding 8-channel FDNs, and colliding with `stdfaust.lib` two-letter prefixes like `db`), causing 5/15 `oneshot` runs to exhaust the full 32,768-token budget with 0 characters of code emitted.
   - We updated `server/assistant.mjs` `persona` with a **~180-token verified `stdfaust.lib` quick reference** (`fi.*`, `co.*`, `re.*`, `de.*`, `en.*`, `os.*`, `ba.*`, `ma.tanh`, `si.smoo`), an explicit **"verify via `lookup_faust_api`, don't ruminate"** rule, and a warning against reserved keywords and two-letter `stdfaust.lib` prefixes.
   - **Controlled A/B validation on the exact 5 tasks that previously hit 32,768-token `no_code` blowups at `effort=max`** (`dyn_01_compressor`, `sat_01_tube_overdrive`, `dly_01_stereo_delay`, `dly_02_plate_reverb`, `syn_01_subtractive_lead`):
     - `oneshot` (before → after): 32K `no_code` blowups dropped from **5/5 (100%) → 0/5 (0%)**; average completion tokens dropped **−75%** (`32,768 → 8,148`); raw pass rose from **0/5 → 2/5** (including `dly_02_plate_reverb` passing one-shot!).
     - `api_and_telemetry` (after, with upgraded −1.5 dBFS probe + cheat sheet + `lookup_faust_api`): **5/5 (100%) Round-1 compile & safety pass**, **5/5 (100%) final acoustic pass**, and **100% live audio safe** (including active multi-round refinement on `dyn_01_compressor` and `dly_02_plate_reverb`, and `syn_01_subtractive_lead` finishing in **12 s / 3,169 completion tokens**).
