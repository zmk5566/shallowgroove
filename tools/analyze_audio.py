#!/usr/bin/env python3
"""
Visual + numeric audio report for rendered ShallowGroove mixes.

Usage: python3 tools/analyze_audio.py in.wav [--bpm 96 --beats-per-bar 3] [--out report.png]

Produces a PNG (waveform L/R, log-frequency spectrogram, chromagram, per-bar
loudness / onset density / spectral centroid, stereo width) and prints a JSON
summary so mixes can be judged by eye and by numbers, not only "it plays".
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import librosa
import librosa.display
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf

PITCH = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-9)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("wav")
    ap.add_argument("--bpm", type=float, default=0.0)
    ap.add_argument("--beats-per-bar", type=int, default=4)
    ap.add_argument("--out", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--bar-times", default="", help="comma-separated bar start seconds (for tempo changes)")
    a = ap.parse_args()

    data, sr = sf.read(a.wav, always_2d=True)
    L, R = data[:, 0], data[:, 1] if data.shape[1] > 1 else data[:, 0]
    mono = 0.5 * (L + R)
    side = 0.5 * (L - R)
    dur = len(mono) / sr

    y = librosa.resample(mono, orig_sr=sr, target_sr=22050) if sr != 22050 else mono
    asr = 22050
    hop = 512
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
    S_db = librosa.amplitude_to_db(S, ref=np.max)
    chroma = librosa.feature.chroma_stft(S=S**2, sr=asr, hop_length=hop)
    onset = librosa.onset.onset_strength(y=y, sr=asr, hop_length=hop)
    centroid = librosa.feature.spectral_centroid(S=S, sr=asr)[0]
    rms = librosa.feature.rms(S=S)[0]
    times = librosa.frames_to_time(np.arange(S.shape[1]), sr=asr, hop_length=hop)
    onsets = librosa.onset.onset_detect(onset_envelope=onset, sr=asr, hop_length=hop, units="time")

    # Bars
    if a.bar_times:
        bars = np.array([float(x) for x in a.bar_times.split(",")])
    elif a.bpm > 0:
        bar_sec = 60.0 / a.bpm * a.beats_per_bar
        bars = np.arange(0, dur + bar_sec, bar_sec)
    else:
        bar_sec = 4.0
        bars = np.arange(0, dur + bar_sec, bar_sec)
    per_bar = []
    for i in range(len(bars) - 1):
        s0, s1 = int(bars[i] * sr), int(min(bars[i + 1], dur) * sr)
        if s1 <= s0:
            continue
        seg = mono[s0:s1]
        sseg = side[s0:s1]
        m = (times >= bars[i]) & (times < bars[i + 1])
        per_bar.append({
            "bar": i + 1,
            "rms_db": round(db(float(np.sqrt(np.mean(seg**2)))), 1),
            "peak_db": round(db(float(np.max(np.abs(seg)))), 1),
            "onsets": int(np.sum((onsets >= bars[i]) & (onsets < bars[i + 1]))),
            "centroid_hz": int(np.mean(centroid[m])) if m.any() else 0,
            "width": round(float(np.sqrt(np.mean(sseg**2)) / max(np.sqrt(np.mean(seg**2)), 1e-9)), 2),
        })

    chroma_mean = chroma.mean(axis=1)
    order = np.argsort(chroma_mean)[::-1]
    corr = float(np.corrcoef(L, R)[0, 1]) if np.std(L) > 0 and np.std(R) > 0 else 1.0
    # Band energy balance
    freqs = librosa.fft_frequencies(sr=asr, n_fft=2048)
    power = (S**2).mean(axis=1)
    bands = {"sub<60": (0, 60), "low60-250": (60, 250), "lowmid250-1k": (250, 1000), "mid1k-4k": (1000, 4000), "high4k-11k": (4000, 11025)}
    tot = power.sum() + 1e-12
    band_pct = {k: round(float(power[(freqs >= lo) & (freqs < hi)].sum() / tot * 100), 1) for k, (lo, hi) in bands.items()}

    summary = {
        "file": a.wav,
        "seconds": round(dur, 2),
        "peak_dbfs": round(db(float(np.max(np.abs(data)))), 2),
        "rms_dbfs": round(db(float(np.sqrt(np.mean(mono**2)))), 2),
        "crest_db": round(db(float(np.max(np.abs(mono)))) - db(float(np.sqrt(np.mean(mono**2)))), 1),
        "lr_correlation": round(corr, 3),
        "side_to_mid": round(float(np.sqrt(np.mean(side**2)) / max(np.sqrt(np.mean(mono**2)), 1e-9)), 3),
        "onsets_per_sec": round(len(onsets) / max(dur, 1e-9), 2),
        "centroid_hz_mean": int(np.mean(centroid)),
        "band_energy_pct": band_pct,
        "chroma_top": [f"{PITCH[i]}:{chroma_mean[i]:.2f}" for i in order[:7]],
        "per_bar": per_bar,
    }

    out = Path(a.out) if a.out else Path(a.wav).with_suffix(".png")
    fig = plt.figure(figsize=(18, 13))
    gs = fig.add_gridspec(5, 1, height_ratios=[1.0, 2.4, 1.1, 1.1, 1.0], hspace=0.35)

    ax0 = fig.add_subplot(gs[0])
    t = np.arange(len(L)) / sr
    step = max(1, len(L) // 20000)
    ax0.plot(t[::step], L[::step], lw=0.4, color="#2a6", alpha=0.8, label="L")
    ax0.plot(t[::step], -np.abs(R[::step]), lw=0.4, color="#c53", alpha=0.6, label="R (mirrored)")
    ax0.set_xlim(0, dur); ax0.set_ylim(-1, 1); ax0.set_ylabel("wave")
    ax0.legend(loc="upper right", fontsize=7)
    ax0.set_title(a.title or Path(a.wav).name)

    ax1 = fig.add_subplot(gs[1], sharex=ax0)
    librosa.display.specshow(S_db, sr=asr, hop_length=hop, x_axis="time", y_axis="log", ax=ax1, cmap="magma", vmin=-80, vmax=0)
    ax1.set_ylabel("Hz (log)")
    ax1.set_xlabel("")

    ax2 = fig.add_subplot(gs[2], sharex=ax0)
    librosa.display.specshow(chroma, sr=asr, hop_length=hop, x_axis="time", y_axis="chroma", ax=ax2, cmap="viridis")
    ax2.set_xlabel("")

    ax3 = fig.add_subplot(gs[3], sharex=ax0)
    ax3.plot(times, librosa.amplitude_to_db(rms + 1e-9), color="#357", lw=0.8, label="RMS dB")
    ax3b = ax3.twinx()
    ax3b.plot(times, onset / (onset.max() + 1e-9), color="#e94", lw=0.5, alpha=0.7, label="onset")
    ax3.set_ylabel("RMS dB"); ax3.set_ylim(-70, 0)

    ax4 = fig.add_subplot(gs[4], sharex=ax0)
    ax4.plot(times, centroid, color="#93c", lw=0.7)
    ax4.set_ylabel("centroid Hz"); ax4.set_xlabel("seconds")

    for ax in (ax0, ax1, ax2, ax3, ax4):
        for i, b in enumerate(bars):
            if b <= dur:
                ax.axvline(b, color="w" if ax is ax1 else "#999", lw=0.4, alpha=0.5)
                if ax is ax0 and (i % 2 == 0):
                    ax.text(b, 0.92, str(i + 1), fontsize=6, color="#444")

    fig.savefig(out, dpi=90, bbox_inches="tight")
    print(json.dumps(summary, ensure_ascii=False))
    print("PNG:", out)


if __name__ == "__main__":
    main()
