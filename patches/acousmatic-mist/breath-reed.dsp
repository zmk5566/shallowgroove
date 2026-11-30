import("stdfaust.lib");
declare name "Breath Reed Companion";

freq = hslider("freq",440,20,20000,0.01);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

breath = hslider("Breath",0.45,0,1,0.01) : si.smoo;
cutoff = hslider("Cutoff[unit:Hz]",2200,320,6800,1) : si.smoo;
vibrato = hslider("Vibrato",0.28,0,1,0.01) : si.smoo;
attack = hslider("Attack[unit:s]",0.065,0.008,0.45,0.002);
release = hslider("Release[unit:s]",0.26,0.03,0.9,0.01);

vel = 0.20 + 0.80 * gain;
env = en.adsr(attack, 0.22, 0.82, release, gate);
// Delayed natural vibrato bloom
vibEnv = en.ar(0.28, 3.0, gate);
vib = 1.0 + 0.0065 * vibrato * vibEnv * os.osc(4.75);
p = max(40, min(12000, freq * vib));

// Warm Hulusi-inspired bamboo free-reed: strong fundamental + gentle odd/even partials
reedAmt = max(0.08, 1.0 - 0.72 * breath);
reedCore = 0.68 * os.osc(p)
         + 0.16 * os.osc(min(15000, p * 2.0))
         + 0.14 * os.osc(min(16000, p * 3.0))
         + 0.05 * os.osc(min(16500, p * 5.0));

// Sculptural whispered breath-noise turbulence
airLo = max(320, min(2200, p * 1.15));
airHi = max(airLo + 500, min(5800, p * 4.2));
windL = no.noise : fi.bandpass(2, airLo, airHi);
windR = no.noise : fi.bandpass(2, airLo * 1.06, min(6400, airHi * 1.06));

// Soft woody formants via parallel lowpass warmth
toneL = (reedCore * reedAmt + windL * (0.42 * breath))
      : fi.highpass(2, 65)
      : fi.lowpass(2, max(280, min(8000, cutoff)))
      : *(0.48 * vel)
      : ma.tanh
      : *(env);

toneR = (reedCore * reedAmt * 0.96 + windR * (0.42 * breath))
      : fi.highpass(2, 65)
      : fi.lowpass(2, max(280, min(8000, cutoff * 1.05)))
      : *(0.48 * vel)
      : ma.tanh
      : *(env);

process = toneL, toneR;
