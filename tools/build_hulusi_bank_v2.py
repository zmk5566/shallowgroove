#!/usr/bin/env python3
"""
Build a note-level, rearranged, acousmatic Hulusi sample bank from the 192kHz
studio recording `tmp-resource/261130_001_Tr1.WAV`.

All original pitches belong to B major pentatonic / G# minor (B, C#, D#, F#, G#, A#)
with natural +15 cents tuning. Zero pitch-shifting distortion is applied to
dry phrases; the octave-down ghost layers use lossless 2x slow-down from 192kHz.

Output: tools/hulusi_bank_v2.json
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
BPM = 76.0
BEAT_SEC = 60.0 / BPM
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WAV = ROOT.parent / "tmp-resource" / "261130_001_Tr1.WAV"
OUT_PATH = Path(__file__).resolve().parent / "hulusi_bank_v2.json"


def hpf_and_resample(seg: np.ndarray, sr: int, target_sr: int = TARGET_SR, hpf_hz: float = 95.0) -> np.ndarray:
    sos = butter(4, hpf_hz, btype="highpass", fs=sr, output="sos")
    y = sosfiltfilt(sos, seg.astype(np.float64))
    if sr != target_sr:
        ratio = Fraction(target_sr, sr).limit_denominator(1024)
        y = resample_poly(y, ratio.numerator, ratio.denominator)
    y = y - np.mean(y)
    return y


def apply_fade(y: np.ndarray, sr: int, fade_in: float, fade_out: float, exp_in: bool = False) -> np.ndarray:
    n = len(y)
    fi = min(int(round(fade_in * sr)), n // 2)
    fo = min(int(round(fade_out * sr)), n // 2)
    out = y.copy()
    if fi > 0:
        t = np.linspace(0.0, 1.0, fi)
        win = (t ** 2.2) if exp_in else (0.5 - 0.5 * np.cos(np.pi * t))
        out[:fi] *= win
    if fo > 0:
        t = np.linspace(0.0, 1.0, fo)
        win = 0.5 + 0.5 * np.cos(np.pi * t)
        out[-fo:] *= win
    return out


def normalize(y: np.ndarray, target_peak: float = 0.78) -> np.ndarray:
    pk = float(np.max(np.abs(y))) if len(y) else 0.0
    if pk > 1e-6:
        y = y * (target_peak / pk)
    return np.clip(y, -0.98, 0.98)


def pack_asset(name: str, y: np.ndarray, sr: int = TARGET_SR) -> dict[str, object]:
    pcm_i16 = np.round(np.clip(y, -1.0, 1.0) * 32767.0).astype("<i2")
    return {
        "name": name,
        "sampleRate": sr,
        "channels": 1,
        "frames": int(len(pcm_i16)),
        "pcm": base64.b64encode(pcm_i16.tobytes()).decode("ascii"),
    }


def extract_raw(data: np.ndarray, sr: int, t0: float, t1: float, margin: float = 0.08) -> tuple[np.ndarray, int, int]:
    p0 = max(0, int(round((t0 - margin) * sr)))
    p1 = min(len(data), int(round((t1 + margin) * sr)))
    s0 = int(round(t0 * sr)) - p0
    slen = int(round((t1 - t0) * sr))
    return data[p0:p1], s0, slen


def make_clean_slice(data: np.ndarray, sr: int, t0: float, t1: float, fi: float = 0.03, fo: float = 0.07, peak: float = 0.76) -> np.ndarray:
    raw, s0, slen = extract_raw(data, sr, t0, t1)
    y_full = hpf_and_resample(raw, sr, TARGET_SR)
    scale = TARGET_SR / sr
    i0 = int(round(s0 * scale))
    ilen = int(round(slen * scale))
    y = y_full[i0 : i0 + ilen]
    y = apply_fade(y, TARGET_SR, fi, fo)
    return normalize(y, peak)


def make_reversed_swell(data: np.ndarray, sr: int, t0: float, t1: float, target_dur: float, peak: float = 0.62) -> np.ndarray:
    y = make_clean_slice(data, sr, t0, t1, fi=0.04, fo=0.04, peak=1.0)
    y = y[::-1]
    target_n = int(round(target_dur * TARGET_SR))
    if len(y) > target_n:
        y = y[-target_n:]
    y = apply_fade(y, TARGET_SR, fade_in=target_dur * 0.65, fade_out=0.04, exp_in=True)
    return normalize(y, peak)


def make_octave_down_ghost(data: np.ndarray, sr: int, t0: float, t1: float, peak: float = 0.68) -> np.ndarray:
    """Lossless 0.5x speed (exact octave down) from 192kHz source -> silky baritone reed."""
    raw, s0, slen = extract_raw(data, sr, t0, t1)
    # Resample 192kHz -> 48kHz, then interpret 48kHz samples as 24kHz (exact 2x slower, -12 semitones!)
    y48 = hpf_and_resample(raw, sr, TARGET_SR * 2, hpf_hz=120.0)
    scale = (TARGET_SR * 2) / sr
    i0 = int(round(s0 * scale))
    ilen = int(round(slen * scale))
    y_ghost = y48[i0 : i0 + ilen]
    # Gentle low-pass at 3.2kHz for velvet cinema warmth
    sos_lp = butter(2, 3200.0, btype="lowpass", fs=TARGET_SR, output="sos")
    y_ghost = sosfiltfilt(sos_lp, y_ghost)
    y_ghost = apply_fade(y_ghost, TARGET_SR, fade_in=0.14, fade_out=0.28)
    return normalize(y_ghost, peak)


def make_micro_chop_phrase(data: np.ndarray, sr: int, bpm: float = BPM) -> np.ndarray:
    """Alva Noto / Arca rhythmic 16th-note micro-chopped Hulusi phrase locked to 76 BPM (2 bars)."""
    sixteenth = (60.0 / bpm) / 4.0
    total_len = int(round(8.0 * (60.0 / bpm) * TARGET_SR))
    out = np.zeros(total_len, dtype=np.float64)

    # Curated short clean attacks in B major / G# minor
    grains = {
        "ds": make_clean_slice(data, sr, 3.60, 3.82, fi=0.006, fo=0.025, peak=0.9),
        "cs": make_clean_slice(data, sr, 34.70, 34.92, fi=0.006, fo=0.025, peak=0.85),
        "b4": make_clean_slice(data, sr, 23.30, 23.52, fi=0.006, fo=0.025, peak=0.9),
        "fs": make_clean_slice(data, sr, 46.65, 46.88, fi=0.006, fo=0.025, peak=0.95),
        "gs": make_clean_slice(data, sr, 120.10, 120.32, fi=0.006, fo=0.025, peak=0.95),
    }

    # Syncopated 32-step (2-bar) micro-chop pattern (step_idx, grain_key, length_in_16ths, gain, reverse)
    pattern = [
        (0, "ds", 0.75, 0.72, False),
        (3, "cs", 0.55, 0.52, False),
        (6, "b4", 0.85, 0.80, False),
        (7, "b4", 0.45, 0.45, True),
        (10, "fs", 0.70, 0.78, False),
        (14, "ds", 0.60, 0.55, True),
        (16, "b4", 0.80, 0.84, False),
        (18, "cs", 0.50, 0.56, False),
        (19, "ds", 0.50, 0.64, False),
        (22, "fs", 0.75, 0.82, False),
        (24, "gs", 0.90, 0.90, False),
        (26, "fs", 0.55, 0.62, False),
        (27, "ds", 0.55, 0.54, False),
        (29, "cs", 0.65, 0.48, True),
        (30, "b4", 0.85, 0.68, False),
    ]
    for step, key, dur_steps, amp, rev in pattern:
        g = grains[key].copy()
        if rev:
            g = g[::-1]
        n_want = min(len(g), int(round(dur_steps * sixteenth * TARGET_SR)))
        g = apply_fade(g[:n_want], TARGET_SR, 0.004, 0.018)
        pos = int(round(step * sixteenth * TARGET_SR))
        end = min(total_len, pos + len(g))
        out[pos:end] += g[: end - pos] * amp

    return normalize(out, 0.72)


def main() -> None:
    data, sr = sf.read(str(DEFAULT_WAV))
    if data.ndim > 1:
        data = data.mean(axis=1)

    bank: dict[str, dict[str, object]] = {
        # Pure sustained tones (original B major / G# minor tuning)
        "hulusi_tone_dsharp": pack_asset(
            "Hulusi Tone D#5.wav",
            make_clean_slice(data, sr, 3.45, 5.90, fi=0.06, fo=0.14, peak=0.72),
        ),
        "hulusi_tone_dsharp_long": pack_asset(
            "Hulusi Sustain D#5.wav",
            make_clean_slice(data, sr, 11.80, 15.25, fi=0.06, fo=0.16, peak=0.74),
        ),
        "hulusi_tone_csharp": pack_asset(
            "Hulusi Soft C#5.wav",
            make_clean_slice(data, sr, 34.65, 35.50, fi=0.03, fo=0.08, peak=0.68),
        ),
        # Short expressive call-and-response cells
        "hulusi_cell_sigh": pack_asset(
            "Hulusi Sigh D#-C#.wav",
            make_clean_slice(data, sr, 19.85, 20.55, fi=0.02, fo=0.06, peak=0.72),
        ),
        "hulusi_cell_resolve": pack_asset(
            "Hulusi Resolve D#-C#-B.wav",
            make_clean_slice(data, sr, 22.90, 23.75, fi=0.02, fo=0.07, peak=0.76),
        ),
        "hulusi_cell_arpeggio": pack_asset(
            "Hulusi Triad B-D#-F#.wav",
            make_clean_slice(data, sr, 46.00, 47.45, fi=0.025, fo=0.09, peak=0.78),
        ),
        "hulusi_cell_lift": pack_asset(
            "Hulusi Lift D#-F#.wav",
            make_clean_slice(data, sr, 97.15, 98.60, fi=0.025, fo=0.09, peak=0.76),
        ),
        "hulusi_cell_tender_res": pack_asset(
            "Hulusi Tender A#-B.wav",
            make_clean_slice(data, sr, 127.85, 129.80, fi=0.04, fo=0.14, peak=0.72),
        ),
        # Climactic melodic phrases
        "hulusi_climax_gsharp": pack_asset(
            "Hulusi Climax F#-G#-D#.wav",
            make_clean_slice(data, sr, 119.50, 121.40, fi=0.025, fo=0.10, peak=0.80),
        ),
        "hulusi_phrase_luminous": pack_asset(
            "Hulusi Luminous Phrase.wav",
            make_clean_slice(data, sr, 52.45, 54.65, fi=0.03, fo=0.12, peak=0.78),
        ),
        # Acousmatic / OPN / Arca resampled derivatives (lossless from 192kHz!)
        "hulusi_rev_swell": pack_asset(
            "Hulusi Reverse Breath Swell.wav",
            make_reversed_swell(data, sr, 11.80, 15.25, target_dur=2.0 * BEAT_SEC, peak=0.64),
        ),
        "hulusi_ghost_oct_down": pack_asset(
            "Hulusi Octave-Down Ghost.wav",
            make_octave_down_ghost(data, sr, 46.00, 47.45, peak=0.70),
        ),
        "hulusi_ghost_sigh_down": pack_asset(
            "Hulusi Octave-Down Sigh.wav",
            make_octave_down_ghost(data, sr, 22.90, 23.75, peak=0.68),
        ),
        "hulusi_micro_chop_76": pack_asset(
            "Hulusi Micro-Chop 76BPM.wav",
            make_micro_chop_phrase(data, sr, BPM),
        ),
    }

    OUT_PATH.write_text(json.dumps(bank, ensure_ascii=False), encoding="utf-8")
    total_kb = OUT_PATH.stat().st_size / 1024.0
    print(f"Wrote {len(bank)} curated B-major/G#m Hulusi assets to {OUT_PATH.name} ({total_kb:.1f} KB)")
    for k, v in bank.items():
        print(f"  {k:26s}: {v['frames']/TARGET_SR:.2f}s ({v['name']})")


if __name__ == "__main__":
    main()
