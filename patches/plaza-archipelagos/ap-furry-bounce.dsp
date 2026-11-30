import("stdfaust.lib");
declare name "Furry Bounce Pluck";
// Furry / Street-Bounce character voice: warm rubbery resonant pluck with a
// tiny playful pitch-boing on attack. Tuned +22c (* 1.0128) to real Hulusi.
// Occupies the warm bouncy 180-2200 Hz pocket.

freq = hslider("freq",330,20,20000,0.01);
gain = hslider("gain",0.6,0,1,0.001);
gate = button("gate");

bounce = hslider("Bounce",0.6,0,1,0.001) : si.smoo;

f0 = freq * 1.0128;
boing_env = en.adsr(0.001, 0.045, 0.0, 0.03, gate);
f = f0 * (1.0 + 0.032 * bounce * boing_env);

amp_env = en.adsr(0.002, 0.16, 0.18, 0.11, gate);
filt_env = en.adsr(0.001, 0.085, 0.12, 0.08, gate);

src = os.triangle(f) * 0.68 + os.osc(f * 2.0) * 0.22 + os.sawtooth(f) * 0.16;
cut = min(6500, max(240, f0 * (1.4 + (3.6 + 2.5 * bounce) * filt_env)));
q = 1.6 + 2.2 * bounce;
filt = src : fi.resonlp(cut, q, 1.0) : fi.highpass(1, 150);

out = filt * amp_env * gain * 1.05;
process = out, out @ int(ma.SR * 0.0038) * 0.93;
