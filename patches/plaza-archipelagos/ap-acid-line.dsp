import("stdfaust.lib");
declare name "Acid Line";
// 303-flavoured line: saw into a resonant low-pass with accent-scaled envelope.

freq = hslider("freq",55,20,20000,0.01);
gain = hslider("gain",0.6,0,1,0.001);
gate = button("gate");

cutoff = hslider("Cutoff[unit:Hz]",500,80,4000,1) : si.smoo;
reso = hslider("Resonance",0.78,0,0.95,0.001) : si.smoo;
envmod = hslider("EnvMod",0.6,0,1,0.001) : si.smoo;
drive = hslider("Drive",0.4,0,1,0.001) : si.smoo;

f = freq * 1.0128;
aenv = en.adsr(0.002, 0.18, 0.55, 0.05, gate);
fenv = en.ar(0.001, 0.12 + 0.12 * gain, gate);
cut = min(9000, cutoff * (1 + envmod * 6 * fenv * (0.5 + gain)));
filt = os.sawtooth(f) : fi.resonlp(cut, 0.7 + reso * 13, 1);
sig = ma.tanh(filt * (1 + drive * 4)) * aenv * gain * 0.62;
process = sig <: _, _;
