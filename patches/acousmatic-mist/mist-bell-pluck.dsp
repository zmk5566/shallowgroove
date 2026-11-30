import("stdfaust.lib");
declare name "Glass Harmonic Pluck";

freq = hslider("freq",440,20,20000,1);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

shimmer = hslider("Shimmer",0.55,0,1,0.001) : si.smoo;
decay = hslider("Decay",1.2,0.15,3.5,0.01) : si.smoo;

// Micro-tuned +15 cents to sparkle cleanly over B major / G# minor Hulusi
f = freq * 1.0087;

// Crystalline glass-harp / kalimba modal partials (1.0, 2.002, 2.756, 4.01)
e1 = en.ar(0.002, decay, gate);
e2 = en.ar(0.001, decay * 0.55, gate);
e3 = en.ar(0.0008, decay * 0.28, gate);
tick = (no.noise : fi.bandpass(2, 3200, 8800)) * en.ar(0.0004, 0.008, gate) * 0.16;

pL = 0.62 * os.osc(f * 0.9994) * e1 + 0.24 * os.osc(f * 2.001) * e2 + 0.16 * shimmer * os.osc(f * 2.756) * e3 + tick;
pR = 0.62 * os.osc(f * 1.0006) * e1 + 0.24 * os.osc(f * 1.999) * e2 + 0.16 * shimmer * os.osc(f * 2.761) * e3 + tick * 0.8;

// Gentle pitch-dependent stereo spread
outL = ma.tanh(pL * 1.15) * gain * 0.44;
outR = ma.tanh(pR * 1.15) * gain * 0.44;
process = outL, outR;
