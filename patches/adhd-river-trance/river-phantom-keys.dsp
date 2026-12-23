import("stdfaust.lib");
declare name "River Phantom Keys";

freq = hslider("freq", 440, 8, 20000, 0.01);
gain = hslider("gain", 0.65, 0, 1, 0.001);
gate = button("gate");
strike = gate > gate';
knob = si.smooth(ba.tau2pole(0.008)*(1-strike));
ghost = hslider("Ghost", 0.35, 0, 1, 0.001) : knob;
release = hslider("Release[unit:s]", 2.4, 0.05, 4.5, 0.001) : knob;
drift = hslider("Drift", 0.25, 0, 1, 0.001) : knob;
tine = hslider("Tine", 0.45, 0, 1, 0.001) : knob;

unit(x) = max(0, min(1, x));
hz(x) = max(8, min(0.40*ma.SR, x));
vel = unit(gain);
t = ba.countup(int(9*ma.SR), strike)/ma.SR;
fall(d) = unit(1-t/d);
partial(x) = os.hs_oscsin(hz(x),strike)*unit((0.40*ma.SR-x)/(0.08*ma.SR));

// The direct tine stays at the centre of the two wandering tape returns.
wow = 0.0041*os.osc(0.53) + 0.0014*os.osc(5.87) + 0.00051*os.osc(11.13);
sag = 0.009*unit(t/2.7)*(0.65+0.35*os.osc(0.16));
f = freq * 1.01437 * (1 + drift*(wow-drift*sag));
spread = 0.00055 + 0.0074*ghost*ghost;
bloom = fall(0.32)*fall(0.32);
dry = (0.54+0.26*bloom)*partial(f)
    + (0.061+0.26*vel*fall(0.62))*partial(2.0007*f)
    + (0.055+0.14*vel*bloom)*partial(3.003*f)*fall(1.46);

// Short felt contact, then the two tine modes die away at different rates.
felt = no.noise : fi.svf.bp(hz(370+0.32*f),1.3) : fi.lowpass(2,hz(1770));
knock = partial(132+0.065*f+95*fall(0.017));
contact = (0.66+0.78*tine)*(felt+0.18*knock)*fall(0.036)*fall(0.036);
bell = tine*(0.19+0.81*vel)*(0.47*partial(4.017*f)*fall(0.46)*fall(0.46)
     + 0.33*partial(6.78*f)*fall(0.083));
board = dry + bell + contact;
wood = board : fi.svf.bp(hz(286),2.1) : *(0.11);
air = no.noise : fi.highpass(2,hz(1350)) : fi.lowpass(2,hz(4800));

// A thin octave and the soundboard swell back into the gap after the knock.
rise = unit(t/0.23);
returnMix = ghost*(0.41+0.59*rise);
hollow = 0.38*partial(1.997*f) + 0.23*partial(3.012*f)
       + 0.046*air*(0.66+0.34*os.osc(3.4));
memory = (hollow+wood) : fi.highpass(2,hz(210)) : fi.lowpass(2,hz(3380));
cut = hz(510 + 1.8*f + 4450*tine*vel*fall(0.25) + 490*(1-ghost));
close = (board+wood) : fi.svf.lp(cut,0.71);
pan = 0.21*(unit((freq-78)/825)-0.5);

// A finite damper tail covers wood, airborne noise and both tape returns.
damper = en.asr(0.0028,1,max(0.05,release),gate);
level = 0.32*vel*damper*(0.20+0.80*damper)/(1+0.58*t);
channel(k) = level*(1+k*pan)*ma.tanh(1.28*mix)
with {
    copy = partial(f*(1+k*spread)) : fi.lowpass(2,hz(2980));
    mix = (1-0.77*ghost)*close + returnMix*memory
        + (0.075+0.41*returnMix)*copy + 0.07*k*wood;
};
process = channel(-1), channel(1);
