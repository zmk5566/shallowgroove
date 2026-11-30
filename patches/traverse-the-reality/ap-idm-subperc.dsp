import("stdfaust.lib");
declare name "IDM Micro Perc";
// Aphex Twin / Tracker "Second Drummer": circuit-bent metallic clicks,
// resonant wood-ticks, and short filtered glitch bursts with hard L/R ping-pong.
// High-passed at 320 Hz so it adds razor-sharp upper-mid density with zero mud.

freq = hslider("freq",440,20,20000,0.01);
gain = hslider("gain",0.65,0,1,0.001);
gate = button("gate");

bite = hslider("Bite",0.65,0,1,0.001) : si.smoo;

f = max(240, min(6000, freq * 1.5));
env = en.ar(0.0003, 0.018 + 0.042 * gain, gate);
mEnv = en.ar(0.0002, 0.012 + 0.020 * bite, gate);

// Inharmonic FM wood/metal click + filtered glitch grain
fmPing = os.osc(f + os.osc(f * 2.73) * f * (1.1 + 2.4 * bite) * mEnv) * env;
grainLo = min(10000, max(1200, f * 2.2));
grainHi = min(16000, grainLo * 2.0);
grain = (no.noise : fi.bandpass(2, grainLo, grainHi)) * en.ar(0.0002, 0.016 + 0.03 * gain, gate) * 0.65;

sig = (fmPing * 0.85 + grain * bite) : fi.highpass(2, 320);

// Tracker ping-pong L/R placement derived from pitch
odd = int(freq) % 2;
gL = 0.28 + 0.72 * odd;
gR = 1.00 - 0.72 * odd;

L = ma.tanh(sig * gL * gain * 1.35);
R = ma.tanh((sig @ int(ma.SR * 0.0013)) * gR * gain * 1.35);
process = L, R;
