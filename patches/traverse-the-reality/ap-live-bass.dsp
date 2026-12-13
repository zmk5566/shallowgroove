import("stdfaust.lib");
declare name "CyHulu Pure Deep Bass";
// Pure, deep, pitch-shifted sub/round bass for live CyHulu E-Plug (B major / G# minor, +22c).
// Breath hslider is automatically driven by live CyHulu OSC breath pressure.

freq = hslider("freq",55,20,20000,0.01);
gain = hslider("gain",0.84,0,1,0.001);
gate = button("gate");

breath = hslider("Breath",0.70,0,1,0.001) : si.smoo;
tone = hslider("Tone",0.30,0,1,0.001) : si.smoo;
subOct = hslider("SubOct",0.72,0,1,0.001) : si.smoo;
warmth = hslider("Warmth",0.18,0,1,0.001) : si.smoo;

// +22 cents micro-tuning locked cleanly to Part II (G# minor / B major)
f = max(32, min(420, freq * 1.0128));

// Clean groovy pluck + round sustain envelope (zero click, tight release)
aEnv = en.adsr(0.004, 0.22, 0.86, 0.11, gate);
pEnv = en.adsr(0.003, 0.14, 0.14, 0.08, gate);

// Pure deep bass core: fundamental sine + gentle warm triangle (zero harsh saw buzz)
pureFund = (1.0 - 0.34 * tone) * os.osc(f) + (0.34 * tone) * os.triangle(f);

// Pitch-shifted -1 octave pure sine sub layer:
// Smoothly glides in above 66 Hz (sub >= 33 Hz) so high Hulusi notes stay just as chest-deep without sub-30 Hz mud
subWeight = max(0.0, min(1.0, (f - 66.0) / 24.0));
subPure = os.osc(f * 0.5) * subOct * subWeight * 0.78;

// Gentle low-pass keeps tone ultra-pure, round, and groovy (Breath opens subtle low-mid warmth)
bodyCut = min(640, max(120, 140 + (165 + 240 * tone) * (0.35 + 0.65 * breath) + 170 * tone * pEnv));
core = (pureFund + subPure) : fi.lowpass(2, bodyCut) : fi.dcblocker;

// Tiny smooth saturation so pure sub pitch reads clearly on stage PAs and laptops alike
k = 1.0 + warmth * 2.0;
shaped = ma.tanh(core * k) / ma.tanh(k);

dyn = 0.36 + 0.64 * breath;
sig = shaped * aEnv * dyn * gain * 0.98;
process = sig, sig;
