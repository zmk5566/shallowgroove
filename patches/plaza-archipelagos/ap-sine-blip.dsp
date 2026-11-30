import("stdfaust.lib");
declare name "Alva Sine Blip";
// Pointillist sine "listening dots": the machine registering each note the
// real Hulusi plays. Pitch-dependent pan scatters notes across the field.

freq = hslider("freq",880,20,20000,0.01);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

decay = hslider("Decay",0.07,0.005,0.8,0.001) : si.smoo;
click = hslider("Click",0.25,0,1,0.001) : si.smoo;

// +22 cents: median tuning of the real Hulusi recording (pYIN transcription)
f = freq * 1.0128;
env = en.ar(0.0006, decay, gate);
tick = (no.noise : fi.highpass(2, 6000)) * en.ar(0.0002, 0.0015, gate) * click;
tone = os.osc(f) * env + 0.16 * os.osc(f * 3.0) * env * env * env;

p = 0.5 + 0.42 * sin(f * 0.7311);
sig = (tone * 0.92 + tick * 0.6) * gain;
process = sig * sqrt(1 - p) * 1.25, sig * sqrt(p) * 1.25;
