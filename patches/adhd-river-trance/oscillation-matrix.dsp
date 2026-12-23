import("stdfaust.lib");
declare name "Yao Oscillation Matrix";

freq = hslider("freq", 196, 8, 20000, 0.01);
gain = hslider("gain", 0.65, 0, 1, 0.001);
gate = button("gate");
strike = gate > gate';
knob = si.smooth(ba.tau2pole(0.012)*(1-strike));
state = hslider("State", 0.55, 0, 1, 0.001) : knob;
beat = hslider("Beat", 0.50, 0, 1, 0.001) : knob;
burst = hslider("Burst", 0.72, 0, 1, 0.001) : knob;
motion = hslider("Motion", 0.65, 0, 1, 0.001) : knob;
sub = hslider("Sub", 0.45, 0, 1, 0.001) : knob;

unit(x) = max(0, min(1, x));
hz(x) = max(8, min(0.40*ma.SR, x));
uni(r) = 0.5 + 0.5*os.osc(r);
fourth(x) = x*x*x*x;

// Six knots in recording order. Interpolate rates, never reset the phases.
pos = 5*unit(state);
curve(a,b,c,d,e,f) = a + (b-a)*unit(pos) + (c-b)*unit(pos-1)
                   + (d-c)*unit(pos-2) + (e-d)*unit(pos-3) + (f-e)*unit(pos-4);
slow = curve(0.0445, 0.1753, 0.0247, 0.1394, 0.30125, 0.144);
am = curve(1.448, 1.580, 1.345, 3.485, 0.6025, 1.583);
fm = curve(1.448, 1.580, 6.651, 6.971, 0.30125, 1.580);
dev = curve(7.0, 5.1, 5.7, 4.5, 6.2, 7.0);
// In state 4 the 15.967 Hz train takes the foreground over the 6.971 Hz FM.
rate = curve(10.131, 8.596, 6.651, 15.967, 9.640, 7.196);
other = curve(8.685, 10.176, 9.315, 6.971, 3.615, 4.894);
weight = curve(0.20, 0.22, 0.34, 0.42, 0.55, 0.23);

// Beat at noon restores each measured interval. The extremes are in Hz,
// so the beat period stays physical as the MIDI line changes register.
interval(mid) = 0.6 + (mid-0.6)*unit(2*beat) + (6.2-mid)*unit(2*beat-1);
sep = interval(curve(1.44, 3.11, 2.69, 3.41, 4.89, 1.57));
shift = motion*(dev*os.osc(fm) + 1.75*os.osc(other));
pitch = hz(freq+shift);
a = os.osc(pitch);
b = os.osc(hz(pitch-sep));
src = ma.tanh(1.52*(a + 0.72*b + 0.50*os.osc(hz(2*pitch)) + 0.28*os.osc(hz(3*pitch))));

// The pressure pair runs through the silences between consonants. Move
// both phases together by key so a chord won't stack identical sub attacks.
base = curve(64.50, 64.00, 64.72, 64.48, 64.48, 64.50);
gap = interval(curve(1.44, 3.11, 2.69, 3.34, 3.61, 1.57));
phase = freq*0.061;
pressure = sub*weight*(os.oscp(base,phase) + 0.75*os.oscp(base-gap,phase));

// Geometric centre and bandwidth give the two moving vowel bands.
band(lo,hi) = src : fi.svf.bp(hz(center),q) : /(q)
with {
    center = sqrt(lo*hi);
    q = min(4.0,max(0.7,center/(hi-lo)));
};
sweep = 0.5 + 0.5*motion*os.osc(slow);
v1 = band(300+100*sweep,500+290*sweep);
v2 = band(800+610*sweep,1220+1050*sweep);
chop = fourth(uni(rate));
pulse = 1-burst + burst*chop*(0.45+0.55*uni(am));
cut = hz(900+5900*(1-burst+burst*chop));
air = no.noise : fi.highpass(3,hz(2200)) : fi.lowpass(2,hz(3200+6000*sweep));
spit = 0.48*air*burst*chop*(0.3+0.7*uni(am+0.023));

// Strict gate after every filter, including sub and air. No free-running bus.
level = 0.30*unit(gain)*gate*unit(ba.countup(int(ma.SR),strike)/(0.0018*ma.SR));
channel(k) = level*ma.tanh(1.32*mix)
with {
    vowels = (0.87+0.22*k)*v1 + (0.81-0.24*k)*v2;
    voice = (0.58*src + vowels + k*0.085*(a-b)) : fi.svf.lp(cut,0.75);
    mix = (pressure + pulse*voice + (1+0.24*k)*spit) : fi.highpass(2,hz(27));
};
process = channel(-1), channel(1);
