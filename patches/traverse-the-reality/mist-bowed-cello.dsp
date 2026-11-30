import("stdfaust.lib");
declare name "Bowed Cello Swell";

freq = hslider("freq",130,20,20000,1);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

warmth = hslider("Warmth",0.52,0,1,0.001) : si.smoo;
vibrato = hslider("Vibrato",0.28,0,1,0.001) : si.smoo;
air = hslider("Air",0.30,0,1,0.001) : si.smoo;

// Micro-tuned +15 cents to harmonize with Hulusi & Felt Upright
vib = 1.0 + 0.0045 * vibrato * os.osc(4.8) * en.ar(0.55, 4.0, gate);
f = freq * 1.0087 * vib;

env = en.adsre(0.42, 0.9, 0.82, 1.35, gate);

// Bowed string saw/triangle hybrid with rosin bow-hair friction noise
raw = 0.58 * os.sawtooth(f) + 0.42 * os.triangle(f * 1.0015);
rosin = (no.pink_noise : fi.bandpass(2, 950, 3200)) * (0.04 + 0.10 * air) * env;

// Cello wooden body formants (210Hz air cavity, 480Hz main wood, 1150Hz bridge warmth)
cut = 420.0 + 1750.0 * warmth;
filtered = (raw + rosin) : fi.lowpass(2, cut);
body = 0.45 * filtered
     + 0.28 * (filtered : fi.resonbp(215, 2.2, 1))
     + 0.22 * (filtered : fi.resonbp(490, 2.6, 1))
     + 0.14 * (filtered : fi.resonbp(1180, 3.0, 1));

// Subtle stereo body width
outL = ma.tanh(body * 1.32) * env * gain * 0.56;
outR = ma.tanh((body * 0.92 + (filtered : fi.resonbp(530, 2.8, 1)) * 0.18) * 1.32) * env * gain * 0.56;
process = outL, outR;
