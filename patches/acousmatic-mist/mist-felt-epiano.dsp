import("stdfaust.lib");
declare name "Sakamoto Felt Upright";

freq = hslider("freq",220,20,20000,1);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

felt = hslider("Felt",0.68,0,1,0.001) : si.smoo;
tone = hslider("Tone",0.48,0,1,0.001) : si.smoo;
release = hslider("Release",1.6,0.2,4.5,0.01) : si.smoo;

// Micro-tuned +15 cents to lock organically with the real B-major/G#m Hulusi
f = freq * 1.0087;

// String amplitude envelope: intimate upright sustain with gradual natural decay
strEnv = en.adsre(0.012, 2.2, 0.18, release, gate);
// Dampened felt hammer thud (warm low-mid mechanical contact, never harsh)
hamEnv = en.ar(0.002, 0.022, gate);
hammer = (no.noise : fi.bandpass(2, 140, 520)) * hamEnv * (0.14 + 0.24 * felt) * (0.5 + 0.5 * gain);

// Unison string pair with realistic piano warmth (soft fundamental + 2nd + attenuated 3rd)
s1 = 0.62 * os.osc(f * 0.9991) + 0.26 * os.osc(f * 2.0005) + 0.10 * os.osc(f * 3.0012);
s2 = 0.62 * os.osc(f * 1.0009) + 0.24 * os.osc(f * 1.9994) + 0.08 * os.osc(f * 3.0038);

// Velocity + Tone + Felt dark low-pass shaping
cutoff = min(9000, max(260, f * (1.8 + 4.8 * tone * (0.4 + 0.7 * gain)) * (1.18 - 0.55 * felt)));
bodyL = (s1 * strEnv + hammer * 0.85) : fi.lowpass(2, cutoff);
bodyR = (s2 * strEnv + hammer * 1.00) : fi.lowpass(2, cutoff * 1.04);

// Subtle wooden soundboard cabinet resonance (280Hz & 740Hz)
wood(x) = x + 0.14 * (x : fi.resonbp(285, 2.2, 1)) + 0.08 * (x : fi.resonbp(740, 2.8, 1));

// Gentle pitch-based stereo image (low notes slightly left, high notes slightly right)
panPos = min(0.72, max(0.28, 0.28 + 0.44 * ((f - 110) / 880)));
outL = ma.tanh(wood(bodyL) * 1.25) * gain * 0.54 * (1.15 - 0.45 * panPos);
outR = ma.tanh(wood(bodyR) * 1.25) * gain * 0.54 * (0.70 + 0.45 * panPos);

process = outL, outR;
