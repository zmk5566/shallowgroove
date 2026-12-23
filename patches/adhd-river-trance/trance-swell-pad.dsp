import("stdfaust.lib");
declare name "Touhou Swell Pad";

// Expressive Touhou/ZUN x low-fi analog string-brass pad & dramatic build-up engine:
// - Lush 4-voice detuned saw/tri ensemble + octave shimmer (+24.7c locked via Tune)
// - Sweeping resonant low-pass (Cutoff 180..11500 Hz) for real emotional BUILD-UPs
// - Swell morphs slow lush strings <-> punchy soaring ZUN brass/arp attacks
// - Pump provides rhythmic sidechain-like trance breathing around the drums
// - Rise adds ascending filtered air/noise tension during build-ups
freq = hslider("freq", 220, 8, 20000, 0.01);
gain = hslider("gain", 0.65, 0, 1, 0.001);
gate = button("gate");
strike = gate > gate';
knob = si.smooth(ba.tau2pole(0.012)*(1-strike));

cutoff   = hslider("Cutoff[unit:Hz]", 1800, 180, 11500, 1) : si.smoo;
reso     = hslider("Reso",     0.28, 0, 0.85, 0.001) : knob;
swell    = hslider("Swell",    0.55, 0, 1, 0.001) : knob;
pump     = hslider("Pump",     0.0,  0, 1, 0.001) : knob;
pumpRate = hslider("PumpRate[unit:Hz]", 2.9, 0.5, 12.0, 0.01) : knob;
rise     = hslider("Rise",     0.0,  0, 1, 0.001) : knob;
tune     = hslider("Tune",     0.247, -0.5, 0.5, 0.001) : knob;

unit(x) = max(0, min(1, x));
hz(x) = max(20, min(0.41 * ma.SR, x));
vel = unit(gain);
f = hz(freq * pow(2.0, tune / 12.0));

// Attack/release morph: Swell=0 -> punchy soaring ZUN synth-brass; Swell=1 -> lush emotional string swell
att = 0.014 + 0.42 * swell * swell;
rel = 0.14 + 0.85 * swell;
env = en.adsre(att, 0.45, 0.84, rel, gate);

// Subtle warm tape pitch drift so pad feels alive and slightly low-fi
wobL = 1.0 + 0.0018 * os.osc(0.47) + 0.0009 * os.osc(5.2);
wobR = 1.0 - 0.0019 * os.osc(0.53) - 0.0008 * os.osc(4.9);

// 4-voice lush analog string/brass ensemble + shimmering upper octave
saw(x) = os.polyblep_saw(hz(x));
tri(x) = os.triangle(hz(x));
ensL = 0.36 * saw(f * 0.995 * wobL) + 0.32 * saw(f * 1.006 * wobL)
     + 0.24 * tri(f * wobL) + 0.18 * (0.3 + 0.7 * rise) * saw(f * 2.002 * wobL);
ensR = 0.36 * saw(f * 1.005 * wobR) + 0.32 * saw(f * 0.994 * wobR)
     + 0.24 * tri(f * wobR) + 0.18 * (0.3 + 0.7 * rise) * saw(f * 1.998 * wobR);

// Filtered tension riser noise (tracks Cutoff & Rise!)
air = no.pink_noise : fi.svf.bp(hz(min(9000, cutoff * 1.15 + 350)), 2.2 + 2.5 * reso);
airSig = air * rise * rise * 0.55;

// Rhythmic trance breathing pump (smooth inverted ramp, never clicks!)
pumpPh = os.hs_phasor(1, pumpRate, strike);
duck = 1.0 - pump * 0.62 * (1.0 - pumpPh) * (1.0 - pumpPh);

// Resonant SVF low-pass with gentle velocity/envelope opening
q = 0.72 + 3.4 * reso * reso;
cutL = hz(cutoff * (0.78 + 0.45 * vel * env));
cutR = hz(cutoff * 1.05 * (0.78 + 0.45 * vel * env));

filtL = (ensL + airSig) : fi.highpass(2, hz(95)) : fi.svf.lp(cutL, q);
filtR = (ensR + airSig * 0.92) : fi.highpass(2, hz(95)) : fi.svf.lp(cutR, q);

level = 0.28 * vel * env * duck;
process = level * ma.tanh(1.25 * filtL), level * ma.tanh(1.25 * filtR);
