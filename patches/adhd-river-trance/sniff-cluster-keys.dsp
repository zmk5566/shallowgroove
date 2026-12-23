import("stdfaust.lib");
declare name "SNiFF Cluster Keys";

// Warm Vintage Suitcase Rhodes / Nord Stage Mk1 Electric Piano (chill, velvety,
// pedal-sustaining with natural clamped-free tine dewdrop, woody felt-hammer thump,
// subtle tape warmth & stereo suitcase autopan) that morphs cleanly into tight stabs
// (medium Snap) or blown-out Deerhoof diode-fuzz chords (high Fuzz).
// Micro-tuned +24.7c to lock By This River's harmonic universe.
freq = hslider("freq", 440, 8, 20000, 0.01);
gain = hslider("gain", 0.65, 0, 1, 0.001);
gate = button("gate");
strike = gate > gate';
knob = si.smooth(ba.tau2pole(0.006) * (1 - strike));

snap  = hslider("Snap",  0.24, 0, 1, 0.001) : knob;
glass = hslider("Glass", 0.68, 0, 1, 0.001) : knob;
fuzz  = hslider("Fuzz",  0.06, 0, 1, 0.001) : knob;
tune  = hslider("Tune",  0.247, -0.5, 0.5, 0.001) : knob;

unit(x) = max(0, min(1, x));
hz(x) = max(8, min(0.41 * ma.SR, x));
vel = unit(gain);
chill = (1 - snap) * (1 - fuzz);
t = ba.countup(int(8 * ma.SR), strike) / ma.SR;

// Physical Rhodes pitch behavior: tiny hammer strike flex + whisper of overcast tape warmth
wow = chill * (0.0015 * os.osc(0.37) + 0.00065 * os.osc(0.89));
flex = 1.0 + 0.0024 * vel * exp(-t / 0.018);
f = hz(freq * pow(2.0, tune / 12.0) * flex * (1.0 + wow));
tone(x) = os.hs_oscsin(hz(x), strike) * unit((0.41 * ma.SR - x) / (0.07 * ma.SR));

// Register-scaled Suitcase Rhodes envelopes: tactile felt attack & lush pedal sustain when Snap is low
hiScale = unit((f - 160.0) / 920.0);
attTime = 0.0015 + 0.0048 * (1 - snap) * (1 - snap);
decTime = 0.16 + (3.30 - 1.10 * hiScale) * (1 - snap);
relTime = 0.022 + (1.85 - 0.50 * hiScale) * (1 - snap) * (1 - snap);
susLvl  = 0.14 + 0.56 * (1 - snap);
key = en.adsre(attTime, decTime, susLvl, relTime, gate);

// Natural electromagnetic pickup harmonic bloom + clamped-free steel tine dewdrop (~6.27x f)
tineEnv = exp(-t / (0.024 + 0.062 * (1 - snap) * (1 - 0.30 * hiScale)));
barkEnv = exp(-t / (0.095 + 0.24 * (1 - snap))) * (1.0 - 0.32 * exp(-t / 0.011));
harm2Env = exp(-t / (0.75 + 1.40 * (1 - snap)));
harm3Env = exp(-t / (0.28 + 0.65 * (1 - snap)));

// Velvet fundamental + warm asymmetric pickup 2nd/3rd harmonics (zero harsh high-ratio FM!)
det = 0.00045 + 0.00055 * chill;
barkAmt = (0.08 + 0.34 * vel * vel) * barkEnv;
fundL = tone(f * (1 - det));
fundR = tone(f * (1 + det));

coreL = 0.84 * fundL
      + (0.14 + 0.20 * vel * harm2Env + barkAmt * 0.45) * tone(2.0002 * f * (1 - det))
      + (0.04 + 0.10 * vel * harm3Env + barkAmt * 0.30) * tone(3.0006 * f)
      + 0.025 * vel * barkEnv * tone(4.001 * f);
coreR = 0.84 * fundR
      + (0.14 + 0.20 * vel * harm2Env + barkAmt * 0.45) * tone(2.0002 * f * (1 + det))
      + (0.04 + 0.10 * vel * harm3Env + barkAmt * 0.30) * tone(2.9994 * f)
      + 0.025 * vel * barkEnv * tone(3.999 * f);

// Soft, organic Rhodes steel-tine flexural overtone (6.267x f) + warm 2nd-octave bell breath
tineGain = glass * (0.08 + 0.26 * vel * vel) * tineEnv * unit((3600.0 - f) / 3100.0);
tineBell = tineGain * (0.68 * tone(6.267 * f) + 0.32 * tone(3.996 * f))
         : fi.svf.lp(hz(1600 + 3800 * glass), 0.72);

// Warm neoprene/felt hammer thump in low-mids (woody & cozy, never papery/plasticky)
feltThump = (
    (no.noise : fi.svf.bp(hz(210 + 0.35 * f), 1.4)) * exp(-t / 0.015) * 0.15
  + (no.noise : fi.svf.bp(hz(760 + 0.45 * f), 1.6)) * exp(-t / 0.007) * 0.065
) * (0.30 + 0.70 * vel);

// Warm wooden harp-box body resonance around 235 Hz when clean
woodBodyL = (coreL : fi.svf.bp(hz(235.0), 1.3)) * 0.17 * (1 - fuzz);
woodBodyR = (coreR : fi.svf.bp(hz(235.0), 1.3)) * 0.17 * (1 - fuzz);

// Iconic vintage Suitcase stereo autopan vibrato (slow, hypnotic & silky when chill!)
tremRate = 2.5 + 1.7 * snap;
tremDepth = 0.23 * chill + 0.07 * (1 - fuzz) * snap;
lfo = os.osc(tremRate);
tremL = 1.0 + tremDepth * lfo;
tremR = 1.0 - tremDepth * lfo;

// Prophet harmonic body blended ONLY with Fuzz for Deerhoof grit
prophet = (os.polyblep_saw(hz(f * 0.9985)) + os.polyblep_saw(hz(f * 1.0015))) * 0.24
        : fi.svf.lp(hz(650 + 2400 * glass + 2200 * fuzz), 0.9);

rawL = (coreL + woodBodyL + tineBell + feltThump) * tremL + fuzz * prophet * 0.95;
rawR = (coreR + woodBodyR + tineBell * 0.92 + feltThump) * tremR + fuzz * prophet * 0.95;

// Warm asymmetric tube-preamp glow when clean; biased diode explosion at Fuzz > 0.6
bias = 0.11 * (1 - fuzz) + 0.55 * fuzz;
drive = 1.32 + 13.5 * fuzz * fuzz;
speaker = hz(1650 + 4400 * glass + 1800 * snap - 2200 * fuzz + 1600 * vel * tineEnv);
pan = 0.24 * (unit((freq - 120) / 860) - 0.5);
comp = 1.0 / (1.0 + 0.85 * fuzz);
level = 0.28 * vel * key * comp;

shape(x, k) = level * (1 + k * pan) * (
    (ma.tanh(drive * x + bias) - ma.tanh(bias))
    : fi.highpass(1, hz(58))
    : fi.svf.lp(speaker, 0.72)
);

process = shape(rawL, -1), shape(rawR, 1);
