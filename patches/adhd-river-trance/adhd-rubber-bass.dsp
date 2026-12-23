import("stdfaust.lib");
declare name "ADHD Rubber Bass";

freq = hslider("freq", 55, 8, 20000, 0.01);
gain = hslider("gain", 0.65, 0, 1, 0.001);
gate = button("gate");
strike = gate > gate';
knob = si.smooth(ba.tau2pole(0.004)*(1-strike));
scoop = hslider("Scoop", 0.48, 0, 1, 0.001) : knob;
growl = hslider("Growl", 0.36, 0, 1, 0.001) : knob;
punch = hslider("Punch", 0.72, 0, 1, 0.001) : knob;
tune = hslider("Tune", 0.247, -0.5, 0.5, 0.001) : knob;

unit(x) = max(0, min(1, x));
hz(x) = max(8, min(0.40*ma.SR, x));
vel = unit(gain);
t = ba.countup(int(ma.SR),strike)/ma.SR;
fall(d) = unit(1-t/d);

// Start flat, spring just above the note, then land dead on Tune.
// The bend is in semitones and ends after 15 to 35 ms.
u = fall(0.015+0.020*scoop);
bend = scoop*(0.72+0.28*vel)*u*(3.2-5.2*u);
pitch = hz(freq*pow(2,(tune+bend)/12.0));
p = os.hs_phasor(1,pitch,strike);
sine = os.hs_oscsin(pitch,strike);
tri = 1-4*abs(ma.decimal(p+0.25)-0.5);
saw = 1-2*p + os.polyblep(pitch/ma.SR,p);

// Give the beater a head start. Keep the fundamental centred, with
// a small triangle shoulder, outside the resonant and clipping stages.
core = (0.72*sine+0.28*tri)*unit(t/0.005);
accent = fall(0.044+0.067*(1-punch));
cut = hz(93 + pitch*(1.8+2.6*growl)
       + (280+3610*growl)*(0.28+0.72*vel)*accent*accent);
q = 0.72+3.8*growl*growl;
reed = (0.71*saw + 0.29*tri) : fi.svf.lp(cut,q);
drive = (1.5+9*growl*growl)*(0.76+0.53*vel);
grit = ma.tanh(drive*(reed+0.14*growl*reed*reed));
bite = grit : fi.highpass(3,hz(165)) : fi.lowpass(2,hz(4200+2200*growl));
side = bite : fi.svf.bp(hz(740+0.41*cut),1.2) : *(0.21);

// Shorter and harder strikes also close the filter and damper faster.
loose = 1-punch;
hold = 0.87*loose*loose;
decay = fall(0.066+0.17*loose);
pluck = hold + (1-hold)*decay*(2-decay);
key = en.asr(0.0009,1,0.008+0.082*loose*loose,gate);
level = 0.47*vel*key*pluck;
channel(k) = level*(0.79*core + (0.065+0.42*growl)*(bite+k*side));
process = channel(-1), channel(1);
