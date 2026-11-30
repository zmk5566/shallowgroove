import("stdfaust.lib");
declare name "FM Reply Voice";
// The MIDI respondent: a cold two-operator FM voice with hard digital onset
// and a Crush control (sample-rate + bit reduction). It never tries to imitate
// bamboo; it is deliberately the "data" side of the conversation.

freq = hslider("freq",440,20,20000,0.01);
gain = hslider("gain",0.6,0,1,0.001);
gate = button("gate");

index = hslider("Index",2.4,0,8,0.01) : si.smoo;
ratio = hslider("Ratio",2,0.5,7,0.5);
crush = hslider("Crush",0.2,0,1,0.001) : si.smoo;

f = freq * 1.0128;
env = en.adsr(0.0015, 0.09, 0.72, 0.07, gate);
ienv = en.adsr(0.0008, 0.14, 0.32, 0.05, gate);
mod = os.osc(f * ratio) * f * index * (0.35 + 0.65 * ienv) * (0.55 + 0.45 * gain);
car = os.osc(f + mod) * env;

srr = 3000 + (1 - crush) * (1 - crush) * 42000;
bits = 3 + (1 - crush) * 13;
q = pow(2, bits);
lofi(x) = x : ba.downSample(srr) : *(q) : floor : /(q);
voice = car * (1 - crush) + lofi(car) * crush;
shaped = voice : fi.highpass(1, 180) : fi.lowpass(2, 9500);

out = shaped * gain * 0.85;
process = out, out @ int(ma.SR * 0.0031) * 0.92;
