#!/usr/bin/env python3
"""
Stitch Part I (AcousmaticMist.wav) + Part II (PlazaArchipelagos.wav) into a single
seamless ~4m45s–5m continuous master WAV for unified listening & evaluation.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
RENDERS = ROOT / "build" / "renders"
P1 = RENDERS / "AcousmaticMist.wav"
P2 = RENDERS / "PlazaArchipelagos.wav"
OUT = RENDERS / "TraverseTheReality_Full5min.wav"


def main() -> None:
    y1, sr1 = sf.read(str(P1), always_2d=True)
    y2, sr2 = sf.read(str(P2), always_2d=True)
    assert sr1 == sr2, f"Sample rate mismatch: {sr1} vs {sr2}"
    sr = sr1

    # Trim trailing near-silence of Part I after 101.5s and crossfade 3.5s into Part II
    # (Part I Bar 31-32 naturally dissolves around 97-101s, melting right into Part II Bar 1 solo Hulusi!)
    p1_cut = min(len(y1), int(101.5 * sr))
    y1 = y1[:p1_cut].copy()

    # Gentle loudness alignment: lift Part I by +1.5 dB so its mist & felt piano meet Part II's solo smoothly
    y1 *= 10 ** (1.5 / 20.0)

    xfade_sec = 3.2
    xf = int(xfade_sec * sr)
    fade_out = np.cos(np.linspace(0, np.pi / 2, xf))[:, None]
    fade_in = np.sin(np.linspace(0, np.pi / 2, xf))[:, None]

    # Part II starts cleanly at 0.0s with solo Hulusi; keep its attack untouched while Part I mist tails under it
    head = y1[:-xf]
    bridge = y1[-xf:] * fade_out + y2[:xf] * np.clip(fade_in * 1.15, 0.0, 1.0)
    # Actually preserve Part II's exact bar-1 onset without fading it down: just tail Part I underneath!
    bridge = y1[-xf:] * fade_out + y2[:xf]
    tail = y2[xf:]

    full = np.vstack([head, bridge, tail])

    # Gentle master headroom normalize to -1.5 dBFS peak (preserving full natural dynamics)
    peak = float(np.max(np.abs(full)))
    target_peak = 10 ** (-1.5 / 20.0)
    if peak > 0:
        full *= target_peak / peak

    sf.write(str(OUT), full, sr, subtype="PCM_24")
    dur = len(full) / sr
    print(f"Wrote {OUT.name}: {dur:.2f}s ({int(dur//60)}m {dur%60:04.1f}s), sr={sr}, peak={20*np.log10(np.max(np.abs(full))):.2f} dBFS")


if __name__ == "__main__":
    main()
