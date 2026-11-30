import("stdfaust.lib");
declare name "Acousmatic Glass Drone";

freq = hslider("freq",220,20,20000,0.01);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

cutoff = hslider("Cutoff[unit:Hz]",1650,240,7200,1) : si.smoo;
shimmer = hslider("Shimmer",0.42,0,1,0.01) : si.smoo;
detune = hslider("Detune[unit:Hz]",0.9,0,3.5,0.05) : si.smoo;
breath = hslider("Breath",0.22,0,1,0.01) : si.smoo;
attack = hslider("Attack[unit:s]",0.28,0.01,1.5,0.01);
release = hslider("Release[unit:s]",0.48,0.05,1.2,0.01);

// Slow psychoacoustic breathing LFOs for organic harmonic drift
lfoL = 0.5 + 0.5 * os.osc(0.11);
lfoR = 0.5 + 0.5 * os.osc(0.14);

// Binaural beating: L = freq - detune, R = freq + detune (±0.9 Hz => 1.8 Hz stereo beat)
fL = max(30, freq - detune);
fR = max(30, freq + detune);

// Glass & hollow bamboo modal partials (1.0, 2.0, 2.756 glass rim, 3.98, 5.04)
glassCore(f, mod) =
    0.58 * os.osc(f)
  + 0.22 * os.osc(min(14000, f * 2.0))
  + shimmer * (0.16 * mod * os.osc(min(15000, f * 2.756))
             + 0.10 * (1.0 - 0.4 * mod) * os.osc(min(16000, f * 3.98))
             + 0.06 * mod * os.osc(min(16500, f * 5.04)));

// Whispered bamboo-air halo tracked to pitch
airLow = max(160, min(2800, freq * 1.4));
airHigh = max(airLow + 220, min(6800, freq * 3.8));
airL = no.noise : fi.bandpass(2, airLow, airHigh) * (0.14 * breath * (0.65 + 0.35 * lfoL));
airR = no.noise : fi.bandpass(2, airLow * 1.04, min(7200, airHigh * 1.04)) * (0.14 * breath * (0.65 + 0.35 * lfoR));

env = en.adsr(attack, 0.45, 0.84, release, gate);

chan(sig, c) =
    sig
  : fi.highpass(2, 46)
  : fi.lowpass(2, max(220, min(9000, c)))
  : *(0.42 * gain)
  : ma.tanh
  : *(env);

left  = chan(glassCore(fL, lfoL) + airL, cutoff * (0.92 + 0.16 * lfoL));
right = chan(glassCore(fR, lfoR) + airR, cutoff * (0.92 + 0.16 * lfoR));

process = left, right;
