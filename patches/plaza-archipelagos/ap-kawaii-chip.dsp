import("stdfaust.lib");
declare name "Kawaii Chip Bell";
// ACG / Kawaii character voice: sparkling music-box chime + 25% pulse chiptune
// with playful vibrato. Tuned +22c (* 1.0128) to lock with real Hulusi.
// High-passed cleanly so it floats in the bright upper register without mud.

freq = hslider("freq",880,20,20000,0.01);
gain = hslider("gain",0.6,0,1,0.001);
gate = button("gate");

sparkle = hslider("Sparkle",0.65,0,1,0.001) : si.smoo;

f0 = freq * 1.0128;
vib = 1.0 + 0.0045 * os.osc(6.2);
f = f0 * vib;

env = en.adsr(0.002, 0.13, 0.28, 0.18, gate);
bell_env = en.adsr(0.001, 0.22, 0.0, 0.24, gate);

// 25% pulse (classic kawaii chiptune) + glassy music-box FM chime
chip = os.pulsetrain(f, 0.25) * 0.34;
chime = (os.osc(f) + 0.42 * os.osc(f * 2.0) + 0.22 * sparkle * os.osc(f * 3.0 + os.osc(f * 6.0) * f * 0.4)) * bell_env * 0.62;
raw = chip * env + chime;

shaped = raw : fi.highpass(2, 460) : fi.lowpass(2, 11500);
out = shaped * gain * 0.92;
process = out, out @ int(ma.SR * 0.0027) * 0.94;
