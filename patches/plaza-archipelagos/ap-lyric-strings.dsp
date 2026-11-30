import("stdfaust.lib");
declare name "Lyric Strings";
// Girl/Boy-style lyrical string ensemble: three detuned saws per side, slow
// attack, independent vibrato, gentle body resonance.

freq = hslider("freq",220,20,20000,0.01);
gain = hslider("gain",0.5,0,1,0.001);
gate = button("gate");

tone = hslider("Tone",0.45,0,1,0.001) : si.smoo;

f = freq * 1.0128;
env = en.adsr(0.35, 0.6, 0.85, 1.1, gate);
vL = 1 + 0.0025 * os.osc(4.9);
vR = 1 + 0.0025 * os.osc(5.3);
ens(g, a, b, c) = (os.sawtooth(g * a) + os.sawtooth(g * b) + os.sawtooth(g * c)) / 3;
cut = 900 + 3600 * tone;
shape(x) = x : fi.lowpass(2, cut) : fi.highpass(1, 120) <: _, (fi.resonbp(620, 1.6, 1) : *(0.25)) :> _;

process = shape(ens(f * vL, 0.996, 1.0, 1.004)) * env * gain * 0.42,
          shape(ens(f * vR, 0.998, 1.003, 0.9965)) * env * gain * 0.42;
