import("stdfaust.lib");
declare name "Drill Machine Kit";
// Electronic drum machine for the Aphex-style drill section.
// 35 Cinematic Boom (transition "咚") | 36 808 kick | 38 909 snare | 39 clap
// 40 808 cowbell/rim | 42 closed hat | 46 open hat | >=48 pitched snare

freq = hslider("freq",65,20,20000,0.01);
gain = hslider("gain",0.7,0,1,0.001);
gate = button("gate");

tune = hslider("Tune",0.5,0,1,0.001) : si.smoo;
decay = hslider("Decay",0.5,0,1,0.001) : si.smoo;
drive = hslider("Drive",0.35,0,1,0.001) : si.smoo;

isBoom  = freq < 63.5;
isKick  = (freq >= 63.5) & (freq < 67.5);
isSnare = (freq >= 71.5) & (freq < 75.5);
isClap  = (freq >= 75.5) & (freq < 80);
isCow   = (freq >= 80) & (freq < 85);
isHat   = (freq >= 88) & (freq < 96);
isOpen  = (freq >= 112) & (freq < 122);
isPitch = freq >= 128;

// 35: Cinematic Transition Boom ("咚"): deep 88->36Hz sub dive + warm mallet thump
bEnv = en.ar(0.003, 0.44 + 0.25 * decay, gate);
bPitch = 36 + 52 * en.ar(0.001, 0.085, gate);
bMallet = (no.noise : fi.bandpass(2, 160, 480)) * en.ar(0.001, 0.025, gate) * 0.55;
boom = ma.tanh((os.osc(bPitch) * bEnv * 1.15 + bMallet) * (1.35 + drive * 2.2)) * isBoom;

// 808 kick
kEnv = en.ar(0.0008, 0.12 + 0.4 * decay, gate);
kPitch = (44 + 12 * tune) + 140 * en.ar(0.0004, 0.045, gate);
kick = os.osc(kPitch) * kEnv + (no.noise : fi.bandpass(2, 1500, 4000)) * en.ar(0.0002, 0.0015, gate) * 0.35;

// 909-style snare
st = 0.9 + 0.2 * tune;
body = (os.osc(185 * st) + 0.6 * os.osc(330 * st)) * en.ar(0.0005, 0.06, gate) * 0.55;
snare = body + (no.noise : fi.bandpass(2, 1800, 9000)) * en.ar(0.0005, 0.09 + 0.12 * decay, gate) * 0.75;

// Clap: three short bursts and a tail
burst(d) = en.ar(0.0003, 0.008, gate @ d);
clapEnv = burst(0) + burst(int(ma.SR * 0.011)) + burst(int(ma.SR * 0.022))
        + en.ar(0.0003, 0.12 + 0.1 * decay, gate @ int(ma.SR * 0.03)) * 0.7;
clap = (no.noise : fi.bandpass(2, 900, 2600)) * clapEnv * 0.8;

// 808 cowbell / rim
cow = (os.square(540) + os.square(800)) : fi.bandpass(2, 600, 2600) : *(en.ar(0.0005, 0.06, gate) * 0.35);

// 808 metallic hats (six square partials)
metal = (os.square(205.3) + os.square(304.4) + os.square(369.6) + os.square(522.7) + os.square(540) + os.square(800)) / 6
      : fi.bandpass(2, 7000, 12000) : fi.highpass(2, 7000);
hat = metal * en.ar(0.0003, 0.03 + 0.03 * decay, gate) * 2.2;
open = metal * en.ar(0.0005, 0.22 + 0.25 * decay, gate) * 1.8;

// Pitched snare for rolls
pitched = os.osc(freq) * en.ar(0.0004, 0.05, gate) * 0.7
        + (no.noise : fi.bandpass(2, freq * 4, min(15000, freq * 20))) * en.ar(0.0004, 0.045 + 0.05 * decay, gate) * 0.6;

k = ma.tanh(kick * (1 + drive * 3)) * isKick + boom;
L = k + snare * isSnare * 1.7 + clap * isClap * 1.9 + cow * isCow * 1.2 + hat * isHat * 1.5 + open * isOpen * 1.6 + pitched * isPitch * 1.7;
R = k + snare * isSnare * 1.9 + clap * isClap * 1.7 + cow * isCow * 1.6 + hat * isHat * 2.3 + open * isOpen * 1.9 + pitched * isPitch * 1.5;
process = ma.tanh(L * gain * 1.2), ma.tanh(R * gain * 1.2);
