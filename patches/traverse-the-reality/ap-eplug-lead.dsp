import("stdfaust.lib");
declare name "CyHulu E-Plug Lead";
// The instrument the live electronic Hulusi plug will play. "Breath" is the
// control the CyHulu pressure sensor maps to: it opens level, filter and air.

freq = hslider("freq",660,20,20000,0.01);
gain = hslider("gain",0.7,0,1,0.001);
gate = button("gate");

breath = hslider("Breath",0.75,0,1,0.001) : si.smoo;
detune = hslider("Detune",0.35,0,1,0.001) : si.smoo;
tone = hslider("Tone",0.55,0,1,0.001) : si.smoo;

vib = 1 + 0.004 * os.osc(5.4) * en.ar(0.25, 2.0, gate);
f = freq * 1.0128 * vib;
d = 0.002 + 0.008 * detune;
env = en.adsr(0.012, 0.15, 0.85, 0.12, gate);
lev = (0.15 + 0.85 * breath) * env;
cut = 300 + (900 + 6000 * tone) * breath * env;

sL = (os.sawtooth(f * (1 - d)) + 0.7 * os.pulsetrain(f, 0.32)) : fi.resonlp(cut, 2.2, 1);
sR = (os.sawtooth(f * (1 + d)) + 0.7 * os.pulsetrain(f * 1.001, 0.36)) : fi.resonlp(cut * 1.03, 2.2, 1);
air = (no.pink_noise : fi.resonbp(min(6000, f * 2), 2, 1)) * breath * 0.08;

process = ma.tanh((sL * 0.5 + air) * 1.3) * lev * gain * 1.1,
          ma.tanh((sR * 0.5 + air) * 1.3) * lev * gain * 1.1;
