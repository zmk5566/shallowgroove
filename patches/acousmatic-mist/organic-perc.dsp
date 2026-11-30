import("stdfaust.lib");
declare name "Organic Yunnan Percussion";

freq = hslider("freq",440,20,20000,0.01);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

tone = hslider("Tone",0.48,0,1,0.01) : si.smoo;
decay = hslider("Decay[unit:s]",0.24,0.04,0.85,0.01);
bamboo = hslider("Bamboo",0.65,0,1,0.01) : si.smoo;
air = hslider("Air",0.35,0,1,0.01) : si.smoo;

vel = 0.22 + 0.78 * gain;
// Master safety gate so panic always silences immediately
safeGate = en.adsr(0.001, 0.01, 1.0, 0.025, gate);

// Zone selectors based on MIDI note frequency:
// note 36 (65.4Hz): low skin hand-drum
// note 38 (73.4Hz): open skin slap
// note 42 (92.5Hz): hollow bamboo clack
// note 46 (116.5Hz): soft seed-pod shaker
// note >= 55 (>=196Hz): pitched water-drop marimba / woodblock harmonic
isLowDrum = (freq < 70.0);
isSlap    = (freq >= 70.0) * (freq < 84.0);
isBamboo  = (freq >= 84.0) * (freq < 105.0);
isShaker  = (freq >= 105.0) * (freq < 165.0);
isWood    = (freq >= 165.0);

// 1. Warm skin hand-drum (pitch sweep 96 -> 52 Hz)
skinPitchEnv = en.ar(0.001, 0.048, gate);
skinEnv = en.ar(0.002, decay * 0.95, gate);
skinBody = os.osc(52.0 + 44.0 * skinPitchEnv) * skinEnv * 0.85
         + (no.noise : fi.bandpass(2, 140, 620)) * en.ar(0.001, 0.024, gate) * 0.30;

// 2. Open hand-drum rim slap
slapEnv = en.ar(0.001, decay * 0.45, gate);
slapBody = os.osc(162.0 + 58.0 * en.ar(0.001, 0.022, gate)) * slapEnv * 0.55
         + (no.noise : fi.bandpass(2, 420, 2200 + 1600 * tone)) * en.ar(0.001, 0.045, gate) * 0.50;

// 3. Hollow bamboo clack (two modal resonances excited by woody impulse)
bamImp = (no.noise : fi.bandpass(2, 450, 3800)) * en.ar(0.0008, 0.012, gate);
bamEnv = en.ar(0.001, decay * 0.36, gate);
bamBody = (os.osc(585.0) * 0.55 + os.osc(1140.0) * 0.32 * bamboo + os.osc(1780.0) * 0.14 * tone) * bamEnv
        + bamImp * 0.75;

// 4. Soft Yunnan seed-pod shaker
shkEnv = en.ar(0.012, decay * 0.42, gate);
shkBody = (no.noise : fi.bandpass(2, 2600, 5600 + 2600 * tone)) * shkEnv * (0.45 + 0.45 * air);

// 5. Pitched water-drop marimba / woodblock harmonic (tracks MIDI freq!)
woodEnv = en.ar(0.002, decay * 1.15, gate);
woodOverEnv = en.ar(0.001, decay * 0.28, gate);
woodMallet = (no.noise : fi.bandpass(2, 800, 3200)) * en.ar(0.0008, 0.009, gate) * 0.28;
woodBody = (os.osc(freq) * 0.72 * woodEnv
          + os.osc(min(15000, freq * 3.92)) * 0.24 * (0.4 + 0.6 * tone) * woodOverEnv
          + os.osc(min(16000, freq * 2.0)) * 0.10 * bamboo * woodOverEnv
          + woodMallet);

// Subtle stereo placement per voice
sigL = (isLowDrum * skinBody * 0.96
      + isSlap    * slapBody * 1.05
      + isBamboo  * bamBody  * 0.80
      + isShaker  * shkBody  * 0.72
      + isWood    * woodBody * 0.90) : fi.highpass(2, 36) : fi.lowpass(2, 2400 + 6200 * tone);

sigR = (isLowDrum * skinBody * 0.96
      + isSlap    * slapBody * 0.82
      + isBamboo  * bamBody  * 1.08
      + isShaker  * shkBody  * 1.12
      + isWood    * woodBody * 1.04) : fi.highpass(2, 36) : fi.lowpass(2, 2400 + 6200 * tone);

left  = ma.tanh(sigL * 0.62 * vel) * safeGate;
right = ma.tanh(sigR * 0.62 * vel) * safeGate;

process = left, right;
