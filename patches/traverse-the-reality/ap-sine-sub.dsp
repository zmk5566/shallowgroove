import("stdfaust.lib");
declare name "Sine Sub";

freq = hslider("freq",55,20,20000,0.01);
gain = hslider("gain",0.6,0,1,0.001);
gate = button("gate");

drive = hslider("Drive",0.35,0,1,0.001) : si.smoo;

f = freq * 1.0128;
env = en.adsr(0.008, 0.25, 0.85, 0.25, gate);
s = os.osc(f) * env;
k = 1 + drive * 2.5;
sig = ma.tanh(s * k) / ma.tanh(k) * gain * 0.9;
process = sig <: _, _;
