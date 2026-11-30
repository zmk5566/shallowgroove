import("stdfaust.lib");
declare name "OPN Glass Formant Cloud";

freq = hslider("freq",220,20,20000,1);
gain = hslider("gain",0.45,0,1,0.001);
gate = button("gate");

formant = hslider("Formant",0.42,0,1,0.001) : si.smoo;
shimmer = hslider("Shimmer",0.38,0,1,0.001) : si.smoo;
air = hslider("Air",0.28,0,1,0.001) : si.smoo;

// Micro-tuned +15 cents to harmonize organically with the real Hulusi
f = freq * 1.0087;
env = en.adsre(0.65, 1.4, 0.78, 2.2, gate);

// Slow organic pitch drift (two independent sub-Hz LFOs for wide stereo bloom)
dL = 1.0 + 0.0022 * os.osc(0.11);
dR = 1.0 - 0.0024 * os.osc(0.14);

// Warm rich harmonic bed + octave glass harmonic
coreL = 0.52 * os.triangle(f * dL) + 0.28 * os.sawtooth(f * 1.003 * dL) + 0.22 * shimmer * os.osc(f * 2.0 * dL);
coreR = 0.52 * os.triangle(f * dR) + 0.28 * os.sawtooth(f * 0.997 * dR) + 0.22 * shimmer * os.osc(f * 2.0 * dR);

// Dual parallel vocal/glass formant resonators (OPN / Arca choral shimmer)
f1 = 360.0 + 820.0 * formant + 95.0 * os.osc(0.08);
f2 = 1050.0 + 1650.0 * (0.35 + 0.65 * shimmer) + 140.0 * os.osc(0.13);

formL = 0.58 * (coreL : fi.resonbp(f1, 2.4, 1)) + 0.42 * (coreL : fi.resonbp(f2, 3.2, 1));
formR = 0.58 * (coreR : fi.resonbp(f1 * 1.05, 2.4, 1)) + 0.42 * (coreR : fi.resonbp(f2 * 0.96, 3.2, 1));

// Subtle breathy pink-air halo matching the Hulusi's reed turbulence
breathL = (no.pink_noise : fi.resonbp(f2, 2.6, 1)) * air * 0.24;
breathR = (no.pink_noise : fi.resonbp(f2 * 1.08, 2.6, 1)) * air * 0.24;

outL = ma.tanh((formL + breathL + 0.22 * (coreL : fi.lowpass(2, 620))) * 1.15) * env * gain * 0.42;
outR = ma.tanh((formR + breathR + 0.22 * (coreR : fi.lowpass(2, 650))) * 1.15) * env * gain * 0.42;

process = outL, outR;
