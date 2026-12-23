import("stdfaust.lib");
declare name "Daisy-Chain Vocal Tract";

freq = hslider("freq", 220, 20, 20000, 0.01);
gain = hslider("gain", 0.65, 0, 1, 0.001);
gate = button("gate");

// Snap to the controls on key-down, then dezipper automation within the note.
strike = gate > gate';
glide(t) = si.smooth(ba.tau2pole(t)*(1-strike));
jaw    = hslider("Open",     0.64, 0, 1, 0.001);
tongue = hslider("Front",    0.36, 0, 1, 0.001);
tract  = hslider("Tract",    1.00, 0.65, 1.65, 0.001) : glide(0.010);
nasal  = hslider("Nasal",    0.15, 0, 1, 0.001) : glide(0.006);
chain  = hslider("Chain",    0.32, 0, 1, 0.001) : glide(0.007);
glot   = hslider("Glottis",  0.42, 0, 1, 0.001) : glide(0.006);
bite   = hslider("Bite",     0.25, 0, 1, 0.001) : glide(0.003);
rate   = hslider("StepRate[unit:Hz]", 11.33, 0.5, 24, 0.01) : glide(0.004);
depth  = hslider("StepDepth", 0.0, 0, 1, 0.001) : glide(0.004);
jitter = hslider("Jitter",   0.12, 0, 1, 0.001) : glide(0.009);
tune   = hslider("Tune",     0.247, -1.5, 0.5, 0.001) : glide(0.008);
vib    = hslider("Vib",      0.32, 0, 1, 0.001) : glide(0.010);

unit(x) = max(0.0, min(1.0, x));
hz(x) = min(0.41*ma.SR, max(20.0, x));
blend(a,b,t) = a + t*(b-a);
sat(x) = x/sqrt(1.0+x*x);
age = ba.countup(int(ma.SR),strike)/ma.SR;

// Seven sixteenths against four beats. At full depth sing a i u e o a i,
// snapping the second i shut faster than the first. Depth 0 is manual.
stepNo = int(os.hs_phasor(7,rate/7.0,strike));
stepJaw = (1.0,0.0,0.0,0.45,0.45,1.0,0.0) : ba.selectn(7,stepNo);
stepFront = (0,1,0,1,0,0,1) : ba.selectn(7,stepNo);
slew = 0.010 - 0.008*depth*(stepNo == 6);
o = blend(jaw,stepJaw,depth) : glide(slew) : unit;
f = blend(tongue,stepFront,depth) : glide(slew) : unit;

// Bilinear formant atlas. Rows Open = 0, .45, 1. Columns Front = 0, .6, 1.
// The closed central position rounds /i/ toward /y/ by lowering F2 and F3.
row(l,m,r) = l + (m-l)*min(1,f/0.6) + (r-m)*max(0,(f-0.6)/0.4);
atlas(top,mid,bot) = (top + (mid-top)*min(1,o/0.45)
                     + (bot-mid)*max(0,(o-0.45)/0.55))/max(0.65,tract);
//             /u/  /y/  /i/        /o/  /ə/  /e/        /a/  /ä/  /æ/
f1 = atlas(row(325, 310, 350), row(450, 505, 400), row(800, 850, 710));
f2 = atlas(row(700,1500,2000), row(800,1480,1700), row(1150,1500,1850));
f3 = atlas(row(2530,2130,2800),row(2830,2510,2600),row(2900,2720,2580));
f4 = atlas(row(3500,3270,3600),row(3800,3550,3200),row(3900,3700,3510));
f5 = atlas(row(4950,4350,4950),row(4950,4550,3580),row(4950,4670,4500));

// A single two-cycle clock keeps alternate weak closures locked to the fry.
// Tape flutter grows into slow capstan sag and jitter from one cycle to the next.
fry = unit((glot-0.52)/0.48);
breath = unit(1-glot/0.52);
clock = os.hs_phasor(1,hz(freq),strike);
slip = no.noise : ba.sAndH(strike | (clock < clock'));
drift = 0.008*os.osc(6.1) + 0.003*os.osc(31.7) + 0.013*slip
      + jitter*jitter*(0.089*os.osc(1.63) - 0.14*max(0,os.osc(0.73)));
tuned = freq * pow(2.0, tune / 12.0);
// Expressive singing/ZUN vibrato bloom + fluid upward pitch scoop on entry
vibBloom = unit((age - 0.055) / 0.14);
singVib = vib * (0.014 * vibBloom * os.osc(5.65) - 0.022 * exp(-age / 0.026));
throat = os.osc(hz(0.493*tuned + 0.73));
pitch = hz(tuned*(1 + singVib + jitter*drift + 0.17*fry*fry*throat));
pair = os.hs_phasor(2,pitch*0.5,strike);
p = ma.decimal(pair);
openTime = 0.48 + 0.08*breath - 0.17*fry;
closing = 0.15 - 0.07*fry;
up = unit(p/openTime);
down = unit((p-openTime)/closing);
// LF-like flow derivative with a sharp negative closure and a return leak.
leak = exp(max(0,p-openTime-closing)/(-0.009 - 0.023*breath));
lf = 0.88*sin(ma.PI*up) - 4.1*down*down*leak;
soft = 0.56*sin(2*ma.PI*p) + 0.13*sin(4*ma.PI*p);
folds = blend(lf,soft,0.86*breath)*(1-0.83*fry*(pair>=1));
air = no.noise : fi.highpass(1,hz(630)) : fi.lowpass(2,hz(8100));
aspiration = (0.018 + 0.31*breath)*(0.16 + 0.84*up*(1-down))*air;
source = (folds + aspiration)*gate : fi.highpass(1,hz(52));

// Normalized state-variable bandpasses tolerate audio-rate tuning. At the
// top of Chain each has a one-sample, soft-limited regeneration path.
choke = unit((chain-0.64)/0.36);
res(fc,bw,limit) = (+ : fi.svf.bp(c,q) : /(q)) ~ feedback
with {
    c = hz(fc);
    q = max(1.8,min(18,c/bw));
    feedback(x) = gate*1.62*choke*limit*sat(x/limit);
};

// Each link reads the actual preceding resonator. The signed waveform bends
// the next pole, its rectified pressure pulls it down and pinches off airflow.
link(fc,bw,drive,limit,prev) = excitation : res(fc*warp,bw,limit)
with {
    edge = sat(drive*prev);
    pressure = abs(edge) : si.smooth(ba.tau2pole(0.0025));
    warp = 1 + chain*(0.055+0.35*chain)*(edge-0.63*pressure);
    feed = edge*(0.43+pressure) + 0.45*(edge-edge');
    excitation = source*(1-0.88*choke*pressure) + chain*gate*feed;
};
r1 = source : res(f1,85,0.32);
r2 = r1 : link(f2,116, 4.0,0.24);
r3 = r2 : link(f3,155, 6.5,0.19);
r4 = r3 : link(f4,195, 9.0,0.15);
r5 = r4 : link(f5,235,12.0,0.11);

// Keep the nasal cavity independent of oral length. Subtract the band at
// its zero before mixing the low nasal pole back into the common channel.
odd = r1 + 0.68*r3 + 0.33*r5;
even = 1.12*r2 + 0.47*r4;
oral = odd + even;
notched = oral : fi.svf.notch(hz(950+350*f),3.1);
nose = source : fi.svf.bp(hz(270),3.6) : /(3.6);
vowel = blend(oral,0.74*notched + 0.87*nose,nasal);

// Aspirated stop followed by a hiss that tracks the teeth and glottal flow.
burst = unit(1-age/(0.008+0.008*bite));
teeth = no.noise : fi.highpass(2,hz(3200+1600*f)) : fi.lowpass(2,hz(10400));
hiss = (0.055+0.24*(1-o)*f)*(0.4+0.6*up*(1-down));
consonant = bite*(0.83*air*burst*burst + teeth*(hiss+0.33*burst));
center = gate*(vowel + (0.08 + 0.14*breath)*sin(2*ma.PI*p) + 0.068*folds + consonant);
side = 0.17*(odd-even)*(1-0.67*nasal);
haas = int(0.00063*ma.SR);
level = en.asr(0.007, 1.0, 0.045, gate)*gain*0.64;
out(x) = level*ma.tanh(1.52*x);
right = 0.85*center + 0.15*(center@haas)*(age>=0.00063) - side;
process = out(center+side), out(right);
