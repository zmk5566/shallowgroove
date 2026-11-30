import("stdfaust.lib");
declare name "Warm Sub-Resonance Anchor";

freq = hslider("freq",65,20,20000,1);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

cutoff = hslider("Cutoff[unit:Hz]",220,70,1800,1) : si.smoo;
warmth = hslider("Warmth",0.42,0,1,0.001) : si.smoo;

// Micro-tuned +15 cents to anchor G#1 / E1 / B1 / C#2 / F#1 cleanly
f = freq * 1.0087;
env = en.adsre(0.14, 0.85, 0.78, 0.95, gate);

// Pure centered sub fundamental + softly folded warm upper body
sub = os.osc(f);
body = (os.triangle(f * 1.0018) + os.triangle(f * 0.9982)) * 0.5;
rich = sin((1.2 + warmth * 2.2) * body) : fi.resonlp(cutoff, 0.85, 1);

sig = ma.tanh((0.72 * sub + 0.36 * rich) * 1.28) * env * gain * 0.56;
process = sig <: _,_;
