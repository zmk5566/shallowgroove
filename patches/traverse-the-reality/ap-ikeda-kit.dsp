import("stdfaust.lib");
declare name "Ikeda Waltz Kit";
// 嘭恰恰 rendered as data: 36 sine "boom", 42/44 high sine ticks ("cha"),
// 38 square data beep, 46 noise snap, 37 gated glitch burst.

freq = hslider("freq",65,20,20000,0.01);
gain = hslider("gain",0.6,0,1,0.001);
gate = button("gate");

air = hslider("Air",0.6,0,1,0.001) : si.smoo;
boomAmt = hslider("Boom",0.7,0,1,0.001) : si.smoo;

isBoom   = freq < 68;
isGlitch = (freq >= 68) & (freq < 71.5);
isBeep   = (freq >= 71.5) & (freq < 80);
isTick   = (freq >= 88) & (freq < 96);
isTick2  = (freq >= 100) & (freq < 108);
isSnap   = (freq >= 112) & (freq < 122);

kp = 42 + 95 * en.ar(0.0005, 0.03, gate);
boom = (os.osc(kp) * en.ar(0.001, 0.12 + 0.16 * boomAmt, gate)
      + (no.noise : fi.bandpass(2, 2000, 5000)) * en.ar(0.0002, 0.001, gate) * 0.3) * (0.5 + 0.5 * boomAmt) * isBoom;
tick = (1.7 * os.osc(9600) * en.ar(0.0002, 0.007, gate)
      + (no.noise : fi.highpass(2, 7500)) * en.ar(0.0001, 0.0016, gate) * 1.3) * (0.4 + 0.6 * air) * isTick;
tick2 = os.osc(12500) * en.ar(0.0002, 0.009, gate) * 1.5 * (0.4 + 0.6 * air) * isTick2;
beep = (os.square(1250) : fi.lowpass(2, 6000)) * en.ar(0.0005, 0.012, gate) * 0.35 * isBeep;
snap = (no.noise : fi.bandpass(2, 2800, 6500)) * en.ar(0.0005, 0.022, gate) * 0.7 * isSnap;
glitch = (no.noise : fi.bandpass(2, 1500, 9000)) * os.lf_squarewavepos(38) * en.ar(0.001, 0.07, gate) * 0.55 * isGlitch;

L = boom + beep + tick * 0.35 + tick2 + snap * 0.9 + glitch * 0.7;
R = boom + beep + tick + tick2 * 0.35 + snap * 0.5 + glitch;
process = ma.tanh(L * gain * 1.1), ma.tanh(R * gain * 1.1);
