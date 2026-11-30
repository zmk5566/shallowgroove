declare name "Granular Cloud";
import("stdfaust.lib");

grainMs   = hslider("GrainSize[unit:ms]", 120, 20, 450, 5) : si.smoo;
density   = hslider("Density", 0.65, 0.1, 1.0, 0.01) : si.smoo;
pitchSemi = hslider("Pitch[unit:st]", 0, -12, 12, 0.5) : si.smoo;
feedback  = hslider("Feedback", 0.35, 0, 0.82, 0.01) : si.smoo;
spread    = hslider("Spread", 0.5, 0, 1, 0.01) : si.smoo;
mixTarget = hslider("Mix", 0.35, 0, 1, 0.01);
mix       = select2(mixTarget >= 1, mixTarget : si.smoo, 1);

maxDel    = 131072;
grainSec  = max(0.02, grainMs * 0.001);
grainSamp = grainSec * ma.SR;
ratio     = pow(2.0, pitchSemi / 12.0);
// Grain trigger rate scales with Density and inverse GrainSize
gRate     = max(0.5, (0.6 + density * 1.4) / grainSec);
basePh    = os.phasor(1.0, gRate);

hann(p)   = 0.5 * (1.0 - cos(2.0 * ma.PI * p));

// Single pitch-shifting grain tap reading from a shared delay line
grainTap(k, sideOffset, x) = x : de.fdelay(maxDel, d) * hann(ph) * 0.45
with {
  ph      = ma.frac(basePh + k * 0.25 + sideOffset * 0.11);
  // Base tap offset staggers each grain in time; spread widens L/R tap offsets
  baseOff = (0.12 + k * 0.24 + sideOffset * spread * 0.19) * grainSamp;
  // Pitch shift sweeps read pointer across the grain window
  shift   = select2(ratio >= 1.0, ph * grainSamp * (1.0 - ratio), (1.0 - ph) * grainSamp * (ratio - 1.0));
  d       = max(1.0, min(maxDel - 4.0, baseOff + shift));
};

// 4-voice overlapping granular cloud per channel with warm feedback
cloud(sideOffset) = (+ <: par(k, 4, grainTap(k, sideOffset)) :> fi.highpass(1, 80) : fi.lowpass(1, 9500) : *(0.95) : ma.tanh) ~ *(feedback * 0.88);

wet(l, r) = (l : cloud(0.0)), (r : cloud(1.0));
blend(l, r, wl, wr) = l * (1.0 - mix) + wl * mix, r * (1.0 - mix) + wr * mix;

process = _,_ <: _,_, wet : blend;
