import("stdfaust.lib");
declare name "Deerhoof Drukqs Kit";

freq = hslider("freq", 73.416, 20, 20000, 0.01);
gain = hslider("gain", 0.70, 0, 1, 0.001);
gate = button("gate");
strike = gate > gate';
knob = si.smooth(ba.tau2pole(0.004)*(1-strike));
tight = hslider("Tight", 0.78, 0, 1, 0.001) : knob;
crack = hslider("Crack", 0.72, 0, 1, 0.001) : knob;
crush = hslider("Crush", 0.22, 0, 1, 0.001) : knob;

hz(x) = min(0.41*ma.SR,max(20.0,x));
unit(x) = min(1.0,max(0.0,x));
sq(x) = x*x;
t = ba.countup(int(0.5*ma.SR),strike)/ma.SR;
// A finite two-slope decay. The gate can choke even the longest cymbal.
fall(age,len) = sq(unit(1-age/len));
loose = 1-tight;
vel = unit(gain);
keyNum = int(ba.hz2midikey(max(8,freq))+0.5);
kickKey = freq < 71.5;
snareKey = (freq >= 71.5) & (freq < 85);
tomKey = (freq >= 85) & (freq < 113.5);
hatKey = (freq >= 113.5) & (freq < 143);
rushKey = freq >= 143;

// 36/37. A short skin pitch drop, then just the air inside the drum.
highKick = freq >= 67.3;
kickPitch = 49 + 9*highKick + (46+24*highKick)*fall(t,0.025);
head = os.hs_oscsin(hz(kickPitch),strike);
stick = no.noise : fi.highpass(2,hz(1750)) : fi.lowpass(2,hz(6200));
beater = (0.38+0.35*highKick)*stick*fall(t,0.0048);
kick = 1.28*head*fall(t,0.065+0.033*loose+0.012*vel) + beater;

// 50+. A short gate picks out one transposed hit. Holding the key plays
// five strokes spaced 4, 3, 2, 1 ticks apart (one tick = 1/128 at 170).
tick = 60.0/(170*32);
clock = t/tick;
roll = rushKey*((clock>=4)+(clock>=7)+(clock>=9)+(clock>=10));
offset = (0,4,7,9,10) : ba.selectn(5,roll);
hitAge = max(0,t-offset*tick);
hit = strike | (roll > roll');
ratio = (1.0,1.1892,0.8909,1.4983,1.0595) : ba.selectn(5,roll);
accent = (1.0,0.61,0.85,0.52,0.92) : ba.selectn(5,roll);

// 38/39/40 share a four-mode shell. Rim raises the head and adds a
// stick-on-hoop partial. Trash slackens the head and lets the wires flap.
rim = snareKey & (freq>=75.6) & (freq<80.05);
trash = snareKey & (freq>=80.05);
tune = 1 + 0.24*rim - 0.13*trash;
fund = snareKey*255*tune + tomKey*freq + rushKey*freq*ratio;
mode(x) = os.hs_oscsin(hz(x),hit);
// 41..45 use the played pitch as the membrane fundamental. The upper
// modes sweep down independently as the tension under the stick relaxes.
skin = fund*(1+0.19*tomKey*fall(hitAge,0.012));
m1 = mode(fund);
m2 = mode(skin*(388.0/255 + 0.071*tomKey));
m3 = mode(skin*(578.0/255 - 0.128*tomKey));
m4 = mode(skin*(884.0/255 - 0.549*tomKey));
snap = crack*(0.33+0.67*vel);
shell = (0.62*m1 + 0.32*m2) + (0.52+snap)*(0.18*m3 + 0.085*m4);
snareLen = 0.045 + 0.026*loose + 0.009*vel;
rollLen = (0.017+0.021*vel+0.008*loose)*(1-0.12*roll);
bodyLen = ba.if(rushKey,rollLen,snareLen*(1-0.18*rim+0.32*trash));
body = shell*fall(hitAge,bodyLen);
wireLo = hz(3500 - 950*trash + rushKey*(min(6500,1200+5*fund)-3500));
wireHi = hz(9500 + rushKey*min(5500,3*fund));
steel = no.noise : fi.highpass(3,wireLo) : fi.lowpass(2,wireHi);
wire = steel*(0.31+0.98*snap+0.45*trash)*fall(hitAge,bodyLen*(0.72+0.31*trash));
hoop = (0.4+snap)*(0.47*stick + rim*0.69*mode(1940))*fall(hitAge,0.006+0.004*rim);
snare = (body+wire+hoop)*accent;

// A struck wooden shell underneath the two ringing tom heads.
tomLen = 0.075+0.079*loose+0.021*vel;
tom = (0.97*m1 + 0.44*m2)*fall(t,tomLen)
    + (0.33*m3 + 0.21*m4)*fall(t,0.55*tomLen)
    + (0.45+0.6*snap)*stick*fall(t,0.008);

// 46/47 closed, 48 half open, 49 choked china. The edge tears away
// from the wash on impact. Detuned ring products keep the hiss metallic.
shortHat = (freq>=120) & (freq<127);
openHat = (freq>=127) & (freq<134.6);
china = hatKey & (freq>=134.6);
metal(x) = os.hs_oscsin(hz(x*freq),strike);
shards = metal(53.17)*metal(12.41) + 0.66*metal(72.63)*metal(19.77);
wash = (no.noise + 0.64*shards) : fi.highpass(2,hz(6450-1600*openHat-3300*china))
                              : fi.lowpass(2,hz(14800));
bell = china*(0.42*metal(13.3) + 0.29*metal(28.71) + 0.33*steel);
closedLen = 0.021+0.009*loose+0.005*vel-0.006*shortHat;
hatLen = closedLen + openHat*(0.036+0.031*loose) + china*(0.062+0.082*loose);
hat = (0.77*wash+bell)*fall(t,hatLen) + 0.29*shards*fall(t,0.003);

// Leave the kick in the middle. Each MIDI semitone or ratchet stroke
// reverses the throw. The wire image is narrower than the cymbal image.
flip = 1-2*((keyNum+roll)%2);
mono = kickKey*kick + (snareKey+rushKey)*snare + tomKey*tom + hatKey*hat;
side = flip*(rushKey*0.57*snare + hatKey*0.32*hat + tomKey*0.14*tom + snareKey*0.11*wire);

// Print a parallel sample-and-hold through the preamp. Apply velocity
// after saturation to preserve the dynamic distance between ghosts and hits.
phase = os.hs_phasor(1,hz(15400-10200*crush),hit);
latch = hit | (phase < phase');
// On 38, velocity 32 to 114 spans about 14 dB at the transient peak.
touch = vel*(1-(0.25+0.16*snareKey)*(1-vel));
level = gate*unit(hitAge/0.00023)*touch*0.78;
printHit(x) = level*ma.tanh((1.23+1.85*crush)*(x+0.53*crush*(held-x)))
with { held = x : ba.sAndH(latch); };
process = printHit(mono+side), printHit(mono-side);
