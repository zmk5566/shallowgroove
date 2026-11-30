import("stdfaust.lib");
declare name "Breath Controller Lead";
freq = hslider("freq",440,20,20000,1);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");
breath = hslider("Breath",0.62,0,1,0.001) : si.smoo;
cut = hslider("Cutoff[unit:Hz]",2300,480,5400,1) : si.smoo;
grit = hslider("Grit",0.24,0,1,0.001) : si.smoo;
f = freq*1.008*(1+0.0011*os.osc(0.82)+0.0021*breath*os.osc(4.8));
jet = (no.noise : fi.highpass(2,600) : fi.lowpass(2,4800))*(0.09+0.28*breath);
pressure = os.osc(f)+0.31*os.osc(2*f)+jet;
// Nonlinear reed pressure excites a lossy, pitch-length air column.
bore = (ma.tanh(pressure*(0.8+grit)) : (+ : de.fdelay(2048,min(2046,ma.SR/max(36,f)))) ~ (fi.lowpass(1,4800) : *(0.46)));
throat = bore : fi.resonbp(690+breath*810,2.3,1);
voice = (0.39*bore+0.27*throat+0.17*jet) : fi.resonlp(cut,0.78,1) : fi.highpass(2,170);
process = voice*gain*(0.23+0.71*breath)*en.adsr(0.035,0.18,0.84,0.13,gate) <: _,_;
