import("stdfaust.lib");
declare name "ADHD Micro Glitch";

freq = hslider("freq", 440, 20, 20000, 0.01);
gain = hslider("gain", 0.65, 0, 1, 0.001);
gate = button("gate");
strike = gate > gate';
knob = si.smooth(ba.tau2pole(0.003)*(1-strike));
bite = hslider("Bite", 0.68, 0, 1, 0.001) : knob;
bend = hslider("Bend", 0.45, 0, 1, 0.001) : knob;
spread = hslider("Spread", 0.85, 0, 1, 0.001) : knob;

hz(x) = min(0.41*ma.SR,max(25.0,x));
unit(x) = min(1.0,max(0.0,x));
t = ba.countup(int(0.25*ma.SR),strike)/ma.SR;
env(len) = u*u with { u = unit(1-t/len); };
tone(x) = os.hs_oscsin(hz(x),strike);
vel = unit(gain);
keyNum = int(ba.hz2midikey(max(8.0,freq))+0.5);
pc = keyNum%12;
flip = 1-2*(keyNum%2);
root = min(freq,4200);
impact = env(0.0022+0.0018*vel);
grain = no.noise : fi.highpass(2,hz(3900)) : fi.lowpass(2,hz(12500));

// C..D#  Two cavities and a much shorter knock at the end of the stick.
// The stick flexes down through the unbent pitch in the first 5 ms.
woodHz = (530+1.53*root)*(1+bend*(0.53*env(0.0048)-0.06));
wood = 0.81*tone(woodHz)*env(0.019+0.014*vel)
     + 0.47*tone(2.61*woodHz)*env(0.009)
     + (0.28+0.72*bite)*tone(4.37*woodHz)*impact;

// E..G  Two comparator outputs through an XOR, then a broken clock.
// The raw metal rings beyond the latched, aliased leading edge.
pin = 1360+2.73*root;
a = tone(pin*(1+0.38*bend*impact));
b = tone(pin*(1.417+0.91*bend));
bits = 2*((a>0)!=(b>0))-1;
clock = os.hs_phasor(1,hz(14700-9800*bend),strike);
held = bits : ba.sAndH(strike | (clock<clock'));
metal = (0.34*a + 0.22*b + 0.64*a*b)*env(0.016+0.012*vel)
      + (0.17+0.47*bite)*held*env(0.006+0.005*bend);

// G#..B  Two close oscillators peel apart during a rapid up/down chirp.
// Alternate the direction of travel on neighbouring keys.
carrier = 2230+1.25*root;
sweep = flip*bend*(0.88*env(0.012)-0.30*env(0.032));
whistle = carrier*(1+sweep) + 170*bend*tone(113+0.21*root);
chirp = (0.53*tone(whistle) + 0.36*tone(whistle+28+310*bend*env(0.019)))
      * env(0.022+0.021*vel);

sound = (pc<4)*wood + ((pc>=4)&(pc<8))*metal + (pc>=8)*chirp;
dry = ma.tanh((1.15+1.36*bite)*(sound+1.32*bite*grain*impact))*unit(t/0.00014);

// Throw one short chip to the opposite side and a softer chip back.
// Mask both taps until they belong to this note, even on a stolen voice.
chip = dry*env(0.009);
tap(dt) = (chip@int(dt*ma.SR))*(t>=dt);
back = (0.20+0.31*bend)*tap(0.0073);
last = 0.28*bend*tap(0.0161);
pan = flip*spread*0.75;
send(dir) = ((1+dir*pan)*(dry+last) + (1-dir*pan)*back)
          : fi.highpass(3,hz(360)) : *(gate*vel*0.26);
process = send(1), send(-1);
