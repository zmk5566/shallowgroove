import("stdfaust.lib");
declare name "FM Echo Ghost";
// Note-Echo copies of the MIDI reply: glassy 3.5:1 FM, darker and scattered.

freq = hslider("freq",440,20,20000,0.01);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

tone = hslider("Tone",0.45,0,1,0.001) : si.smoo;
index = hslider("Index",1.6,0,6,0.01) : si.smoo;

f = freq * 1.0128;
env = en.adsr(0.002, 0.18, 0.25, 0.12, gate);
ienv = en.ar(0.0008, 0.09, gate);
mod = os.osc(f * 3.5) * f * index * (0.25 + 0.75 * ienv);
car = os.osc(f + mod) * env;
cut = 900 + 7000 * tone;
s = car : fi.lowpass(2, cut) : fi.highpass(1, 250);

p = 0.5 + 0.45 * sin(f * 1.913);
out = s * gain * 0.8;
process = out * sqrt(1 - p) * 1.3, out * sqrt(p) * 1.3;
