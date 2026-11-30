import("stdfaust.lib");
declare name "Acousmatic FX & Risers";

freq = hslider("freq",130,20,20000,1);
gain = hslider("gain",0.6,0,1,0.001);
gate = button("gate");

air = hslider("Air",0.62,0,1,0.001) : si.smoo;
shimmer = hslider("Shimmer",0.58,0,1,0.001) : si.smoo;

// Sound-design transition & micro-cue router by MIDI note frequency:
// Note 36 (<70Hz)    -> Sub-drop impact (deep cinematic 62Hz -> 31Hz boom)
// Note 40 (70-92Hz)  -> Breath-whoosh air riser (rising bandpass noise swell)
// Note 44 (92-120Hz) -> Metallic glass shimmer ping (ethereal harmonic ring)
// Note 48 (120-155Hz)-> Alva Noto data-static flutter burst (micro-glitch cue)
// Note 52 (>=155Hz)  -> Downward air exhale / dissolution sweep
isSubDrop = freq < 70;
isRiser   = (freq >= 70) & (freq < 92);
isPing    = (freq >= 92) & (freq < 120);
isGlitch  = (freq >= 120) & (freq < 155);
isExhale  = freq >= 155;

// 1. Cinematic Sub-Drop Impact
subEnv = en.ar(0.004, 1.45, gate);
subPitch = 32.0 + 44.0 * en.ar(0.002, 0.55, gate);
subDrop = os.osc(subPitch) * subEnv * 0.92 * isSubDrop;

// 2. Rising Air-Whoosh Swell (1.4s smooth inhale)
riserEnv = en.adsre(1.25, 0.25, 0.0, 0.18, gate);
riserFreq = 260.0 + 3600.0 * riserEnv;
riserL = (no.pink_noise : fi.resonbp(riserFreq, 3.0, 1)) * riserEnv * (0.55 + 0.45 * air) * isRiser;
riserR = (no.pink_noise : fi.resonbp(riserFreq * 1.12, 3.0, 1)) * riserEnv * (0.55 + 0.45 * air) * isRiser;

// 3. Ethereal Metallic Glass Shimmer Ping (B5 / F#6 / D#6 tuned +15c!)
pingEnv = en.ar(0.008, 1.85, gate);
pBase = 987.77 * 1.0087; // B5 +15c
pingL = (0.52 * os.osc(pBase) + 0.30 * os.osc(pBase * 1.498) + 0.18 * os.osc(pBase * 2.502)) * pingEnv * (0.45 + 0.55 * shimmer) * isPing;
pingR = (0.52 * os.osc(pBase * 1.002) + 0.30 * os.osc(pBase * 1.501) + 0.18 * os.osc(pBase * 2.497)) * pingEnv * (0.45 + 0.55 * shimmer) * isPing;

// 4. Data-Static Micro-Glitch Flutter (Alva Noto texture cue)
glEnv = en.ar(0.002, 0.22, gate);
glMod = 0.5 + 0.5 * os.square(28.0);
glL = (no.noise : fi.bandpass(2, 2400, 7200)) * glEnv * glMod * 0.48 * isGlitch;
glR = (no.noise : fi.bandpass(2, 3100, 8600)) * glEnv * (1.0 - glMod * 0.6) * 0.48 * isGlitch;

// 5. Downward Air Exhale Sweep (dissolution cue)
exEnv = en.ar(0.04, 1.80, gate);
exFreq = 320.0 + 2800.0 * exEnv;
exL = (no.pink_noise : fi.resonbp(exFreq, 2.5, 1)) * exEnv * 0.62 * isExhale;
exR = (no.pink_noise : fi.resonbp(exFreq * 0.92, 2.5, 1)) * exEnv * 0.62 * isExhale;

outL = ma.tanh((subDrop + riserL + pingL + glL + exL) * 1.2) * gain * 0.58;
outR = ma.tanh((subDrop + riserR + pingR + glR + exR) * 1.2) * gain * 0.58;
process = outL, outR;
