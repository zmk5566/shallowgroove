import("stdfaust.lib");
declare name "Drukqs Break Kit";
// Aphex Twin (Drukqs / PlayerPro tracker) drill-'n'-bass break engine:
// - 36-37: ultra-tight dry IDM punch kick
// - 38-41: dry snapping rim / break snare
// - 42-47: metallic micro-hats with velocity-scaled decay
// - >=48 : Pitch-Retriggered Snare Rush (per-hit pitch + velocity-to-filter/decay)

freq = hslider("freq",220,20,20000,0.01);
gain = hslider("gain",0.7,0,1,0.001);
gate = button("gate");

crisp = hslider("Crisp",0.72,0,1,0.001) : si.smoo;

isKick  = freq < 71.5;
isRim   = (freq >= 71.5) & (freq < 88.0);
isHat   = (freq >= 88.0) & (freq < 126.0);
isRush  = freq >= 126.0;

// Tight dry IDM kick (short tail so it never blurs rapid 32nd breaks)
kEnv = en.ar(0.0005, 0.085 + 0.05 * gain, gate);
kPitch = 48 + 165 * en.ar(0.0003, 0.028, gate);
kick = ma.tanh((os.osc(kPitch) * kEnv * 1.1 + (no.noise : fi.bandpass(2, 2200, 5500)) * en.ar(0.0002, 0.004, gate) * 0.45) * 1.4) * isKick;

// Dry snapping rim / break snare
rBody = (os.osc(215) + 0.55 * os.osc(380)) * en.ar(0.0004, 0.038, gate);
rWire = (no.noise : fi.bandpass(2, 1600, 8500)) * en.ar(0.0004, 0.055 + 0.05 * gain, gate) * 0.85;
rim = ((rBody + rWire) : fi.highpass(1, 140)) * isRim;

// Metallic micro-hats (velocity controls decay & brightness)
metal = (os.square(211.7) + os.square(318.2) + os.square(401.5) + os.square(543.1) + os.square(689.3)) / 5
      : fi.bandpass(2, 6200, 13500);
hat = metal * en.ar(0.0003, 0.018 + 0.075 * gain, gate) * 2.1 * isHat;

// Pitch-Retriggered Snare Rush (MIDI pitch directly tunes snare shell + wire bandpass!)
rushDec = 0.024 + 0.048 * gain;
shell = (os.osc(freq) * 0.65 + os.osc(freq * 1.618) * 0.35) * en.ar(0.0003, rushDec * 0.75, gate);
wireLo = min(9000, max(600, freq * (2.2 + 2.4 * gain)));
wireHi = min(15500, wireLo * (2.1 + 1.1 * crisp));
wire = (no.noise : fi.bandpass(2, wireLo, wireHi)) * en.ar(0.0003, rushDec * (1.1 + 0.5 * crisp), gate) * (0.65 + 0.55 * gain);
rush = ((shell + wire) : fi.highpass(2, 130)) * 1.35 * isRush;

// Stereo tracker scatter: alternating pitch parity nudges L/R image cleanly
panFlip = (int(freq * 0.5) % 2);
pL = 0.72 + 0.28 * panFlip;
pR = 1.00 - 0.28 * panFlip;

monoDry = kick + rim * 1.25;
scat = hat + rush;
L = ma.tanh((monoDry + scat * pL) * gain * 1.28);
R = ma.tanh((monoDry + (scat @ int(ma.SR * 0.0018)) * pR) * gain * 1.28);
process = L, R;
