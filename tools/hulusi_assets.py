#!/usr/bin/env python3
"""
Generate reusable 24kHz 16-bit mono PCM AudioAsset slices from the raw Hulusi recording
for ShallowGroove-native projects.

Output: tools/hulusi_assets_cache.json
Format per entry (matches ShallowGroove-native AudioAsset):
  { "name": str, "sampleRate": 24000, "channels": 1, "frames": int, "pcm": base64_str }
"""

from __future__ import annotations

import base64
import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfiltfilt

TARGET_SR = 24000
HPF_HZ = 80.0
FADE_IN_SEC = 0.045
FADE_OUT_SEC = 0.085
TARGET_PEAK = 0.84  # ~ -1.5 dBFS
MARGIN_SEC = 0.12

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WAV = ROOT.parent / "tmp-resource" / "261130_001_Tr1.WAV"
DEFAULT_OUT = Path(__file__).resolve().parent / "hulusi_assets_cache.json"

# 6 curated, unclipped, click-free musical Hulusi slices covering breathy intro,
# expressive phrases, punchy motif, lower-register melody, warm sustain, and deep closing drone.
SLICES: list[tuple[str, str, float, float]] = [
    ("hulusi_breath_intro", "Hulusi Breath Intro.wav", 3.0, 6.2),
    ("hulusi_phrase_a", "Hulusi Phrase A.wav", 11.0, 15.8),
    ("hulusi_motif_short", "Hulusi Motif Short.wav", 25.0, 28.2),
    ("hulusi_melody_b", "Hulusi Melody B.wav", 29.5, 35.5),
    ("hulusi_sustain_warm", "Hulusi Sustain Warm.wav", 52.2, 58.6),
    ("hulusi_drone_deep", "Hulusi Drone Deep.wav", 186.5, 194.0),
]


def process_slice(
    data: np.ndarray,
    sr: int,
    t0: float,
    t1: float,
    name: str,
) -> dict[str, object]:
    total_frames = len(data)
    pad_start = max(0, int(round((t0 - MARGIN_SEC) * sr)))
    pad_end = min(total_frames, int(round((t1 + MARGIN_SEC) * sr)))
    raw = data[pad_start:pad_end].astype(np.float64, copy=True)

    # Zero-phase 4th-order 80Hz high-pass filter to remove breath rumble & DC
    sos = butter(4, HPF_HZ, btype="highpass", fs=sr, output="sos")
    filtered = sosfiltfilt(sos, raw)

    # Trim filter margin
    trim_start = max(0, int(round(t0 * sr)) - pad_start)
    trim_len = int(round((t1 - t0) * sr))
    trimmed = filtered[trim_start : trim_start + trim_len]

    # Polyphase resample to 24kHz
    if sr != TARGET_SR:
        ratio = Fraction(TARGET_SR, sr).limit_denominator(1024)
        resampled = resample_poly(trimmed, ratio.numerator, ratio.denominator)
    else:
        resampled = trimmed

    # Remove residual DC offset
    resampled = resampled - np.mean(resampled)

    # Raised-cosine fade-in & fade-out for click-free boundaries
    n = len(resampled)
    fade_in = min(int(round(FADE_IN_SEC * TARGET_SR)), n // 4)
    fade_out = min(int(round(FADE_OUT_SEC * TARGET_SR)), n // 4)
    if fade_in > 0:
        win_in = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, fade_in, endpoint=False)))
        resampled[:fade_in] *= win_in
    if fade_out > 0:
        win_out = 0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, fade_out, endpoint=True)))
        resampled[-fade_out:] *= win_out

    # Peak normalize to TARGET_PEAK
    peak = float(np.max(np.abs(resampled)))
    if peak > 1e-9:
        resampled = resampled * (TARGET_PEAK / peak)

    # Convert to little-endian signed 16-bit PCM
    clipped = np.clip(np.round(resampled * 32767.0), -32768, 32767).astype("<i2")
    pcm_b64 = base64.b64encode(clipped.tobytes()).decode("ascii")

    return {
        "name": name,
        "sampleRate": TARGET_SR,
        "channels": 1,
        "frames": int(len(clipped)),
        "pcm": pcm_b64,
    }


def build_cache(wav_path: Path = DEFAULT_WAV, out_path: Path = DEFAULT_OUT) -> dict[str, dict[str, object]]:
    data, sr = sf.read(str(wav_path), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)

    assets: dict[str, dict[str, object]] = {}
    for key, label, t0, t1 in SLICES:
        asset = process_slice(data, sr, t0, t1, label)
        assets[key] = asset
        dur = asset["frames"] / asset["sampleRate"]
        print(f"  {key:20s} -> {asset['frames']:6d} frames ({dur:.2f}s), b64={len(asset['pcm']):7d} chars")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(assets, indent=2), encoding="utf-8")
    print(f"Wrote {len(assets)} assets to {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")
    return assets


def load_cache(cache_path: Path = DEFAULT_OUT) -> dict[str, dict[str, object]]:
    if not cache_path.exists():
        return build_cache(out_path=cache_path)
    return json.loads(cache_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    build_cache()
