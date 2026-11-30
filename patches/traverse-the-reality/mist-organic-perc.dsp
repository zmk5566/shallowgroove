import("stdfaust.lib");
declare name "Alva Noto Micro-Pulse";

freq = hslider("freq",65,20,20000,1);
gain = hslider("gain",0.6,0,1,0.001);
gate = button("gate");

clickAmt = hslider("Click",0.55,0,1,0.001) : si.smoo;
airAmt = hslider("Air",0.45,0,1,0.001) : si.smoo;
bamboo = hslider("Bamboo",0.5,0,1,0.001) : si.smoo;

// MIDI note routing by frequency bands:
// 36 (65.4Hz)  -> Sub-pulse sine kick (Alva Noto clean 48Hz thump + micro-click)
// 38 (73.4Hz)  -> Precision sine-click rim (3.1kHz + 5.8kHz micro-impulse)
// 42 (92.5Hz)  -> Static vinyl grain (8.4kHz ultra-short tick)
// 46 (116.5Hz) -> Breathy air-burst shimmer (2.4kHz resonant noise)
// >=48 (130Hz+) -> Tuned G#m/B modal hollow wood tap (+15c)
isKick = freq < 70;
isRim  = (freq >= 70) & (freq < 84);
isHat  = (freq >= 84) & (freq < 105);
isAir  = (freq >= 105) & (freq < 126);
isWood = freq >= 126;

// 1. Sub-pulse sine kick (pure Alva Noto sub-architecture)
kPitch = 49.0 + 98.0 * en.ar(0.0005, 0.024, gate);
kEnv = en.ar(0.0015, 0.24, gate);
kClick = (no.noise : fi.bandpass(2, 1800, 4200)) * en.ar(0.0004, 0.004, gate) * (0.12 + 0.22 * clickAmt);
kickSig = (os.osc(kPitch) * kEnv * 0.85 + kClick) * isKick;

// 2. Precision sine-click rim (micro-glitch impulse)
rEnv = en.ar(0.0004, 0.011, gate);
rStatic = (no.noise : fi.highpass(2, 4200)) * en.ar(0.0003, 0.007, gate) * 0.28;
rimSig = ((0.65 * os.osc(3120) + 0.35 * os.osc(5840)) * rEnv + rStatic) * (0.45 + 0.55 * clickAmt) * isRim;

// 3. Static grain hat (tiny rhythmic dust)
hEnv = en.ar(0.0005, 0.022, gate);
hatSig = (no.noise : fi.bandpass(2, 6800, 11200)) * hEnv * (0.28 + 0.38 * airAmt) * isHat;

// 4. Air-burst breath shimmer
aEnv = en.ar(0.008, 0.14, gate);
airSig = (no.noise : fi.resonbp(2350, 3.2, 1)) * aEnv * (0.30 + 0.45 * airAmt) * isAir;

// 5. Tuned modal hollow wood tap (+15c locked to G#2/B2)
wF = freq * 1.0087 * 1.5;
wEnv = en.ar(0.001, 0.13, gate);
woodSig = (0.65 * os.osc(wF) + 0.35 * os.osc(wF * 2.756) * en.ar(0.001, 0.045, gate)) * wEnv * (0.45 + 0.55 * bamboo) * isWood;

// Stereo micro-placement so percussion feels wide & architectural
sigL = (kickSig + rimSig * 0.72 + hatSig * 1.15 + airSig * 0.80 + woodSig * 1.10) * gain * 0.62;
sigR = (kickSig + rimSig * 1.15 + hatSig * 0.72 + airSig * 1.12 + woodSig * 0.78) * gain * 0.62;

process = ma.tanh(sigL), ma.tanh(sigR);
