import("stdfaust.lib");
declare name "Tape Room Bed";
// Texture layer: decorrelated tape hiss, sparse vinyl/tape crackle and a dark
// room tone. Triggered by one long note; Hiss/Crackle are automated.

freq = hslider("freq",60,20,20000,0.01);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

hiss = hslider("Hiss",0.4,0,1,0.001) : si.smoo;
crackle = hslider("Crackle",0.3,0,1,0.001) : si.smoo;

env = en.adsr(1.2, 0.5, 0.9, 2.0, gate);
n1 = no.noises(4, 0);
n2 = no.noises(4, 1);
n3 = no.noises(4, 2);
n4 = no.noises(4, 3);

hissL = n1 : fi.highpass(2, 1800) : fi.lowpass(2, 11000);
hissR = n2 : fi.highpass(2, 1800) : fi.lowpass(2, 11000);
thr = 0.9993 - 0.0010 * crackle;
crL = ((n3 > thr) * n4) : fi.resonbp(3200, 1.5, 1) : *(6);
crR = ((n4 > thr) * n3) : fi.resonbp(2500, 1.5, 1) : *(6);
roomL = n1 : fi.lowpass(2, 380);
roomR = n2 : fi.lowpass(2, 420);

L = (hissL * hiss * 0.30 + crL * crackle + roomL * 0.35) * env * gain;
R = (hissR * hiss * 0.30 + crR * crackle + roomR * 0.35) * env * gain;
process = L, R;
