import("stdfaust.lib");
declare name "Felt Electric Piano";

freq = hslider("freq",261.63,20,20000,0.01);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

cutoff = hslider("Cutoff[unit:Hz]",1850,350,6800,1) : si.smoo;
warmth = hslider("Warmth",0.55,0,1,0.01) : si.smoo;
tine = hslider("Tine",0.34,0,1,0.01) : si.smoo;
felt = hslider("Felt",0.38,0,1,0.01) : si.smoo;
release = hslider("Release[unit:s]",0.42,0.05,1.2,0.01);

// Warm fundamental + Rhodes bell-tine transient + soft felt hammer thump
vel = 0.25 + 0.75 * gain;
ampEnv = en.adsr(0.006, 0.95, 0.32, release, gate);
tineEnv = en.ar(0.002, 0.19, gate);
feltEnv = en.ar(0.001, 0.022, gate);

// Subtle stereo pitch warmth (0.6 Hz offset)
bodyL = 0.72 * os.osc(freq) + 0.20 * warmth * os.osc(min(14000, freq * 2.0)) + 0.08 * warmth * os.osc(min(15000, freq * 3.0));
bodyR = 0.72 * os.osc(freq + 0.35) + 0.20 * warmth * os.osc(min(14000, (freq + 0.35) * 2.0)) + 0.08 * warmth * os.osc(min(15000, (freq + 0.35) * 3.0));

// Soft Rhodes tine bell partial (4th & 7th harmonic, decaying quickly)
bell = tine * tineEnv * vel * (0.28 * os.osc(min(15000, freq * 4.0)) + 0.11 * os.osc(min(16000, freq * 7.0)));

// Tactile muted felt-hammer transient
hammer = felt * feltEnv * (no.noise : fi.bandpass(2, 160, 1100)) * 0.45;

// Gentle vintage stereo tremolo (2.6 Hz)
tremL = 0.92 + 0.08 * os.osc(2.6);
tremR = 0.92 - 0.08 * os.osc(2.6);

// Dynamic warm room-tone lowpass
dynCut = max(280, min(8500, cutoff * (0.55 + 0.65 * tineEnv * vel)));

shape(x, trem) =
    x
  : fi.highpass(2, 38)
  : fi.lowpass(2, dynCut)
  : *(0.46 * vel * trem)
  : ma.tanh
  : *(ampEnv);

left  = shape(bodyL + bell + hammer, tremL);
right = shape(bodyR + bell * 0.92 + hammer * 0.85, tremR);

process = left, right;
