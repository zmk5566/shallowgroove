#!/usr/bin/env python3
"""
Transcribe the real Hulusi recording (tmp-resource/261130_001_Tr1.WAV) into
note-level MIDI-like data with pYIN, grouped into phrases.

Each phrase keeps its exact source time range, so a composition can place the
real audio phrase on the timeline AND drive a MIDI "answer" from the very notes
that were just played (true call -> listen -> respond).

Output: tools/hulusi_transcription.json
"""
from __future__ import annotations

import json
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import medfilt

ROOT = Path(__file__).resolve().parent.parent
WAV = ROOT.parent / "tmp-resource" / "261130_001_Tr1.WAV"
OUT = Path(__file__).resolve().parent / "hulusi_transcription.json"
SR = 22050
HOP = 256  # ~11.6 ms


def main() -> None:
    data, sr = sf.read(str(WAV), always_2d=True)
    mono = data.mean(axis=1)
    y = librosa.resample(mono, orig_sr=sr, target_sr=SR)
    f0, voiced, prob = librosa.pyin(y, fmin=180, fmax=1400, sr=SR, frame_length=2048, hop_length=HOP)
    rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0]
    t = librosa.frames_to_time(np.arange(len(f0)), sr=SR, hop_length=HOP)
    midi = np.where(voiced & (rms > 0.012), librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), np.nan)
    # Smooth pitch track (keep NaN gaps)
    filled = np.where(np.isnan(midi), 0, midi)
    sm = medfilt(filled, 5)
    sm = np.where(np.isnan(midi), np.nan, sm)

    notes = []
    cur = None
    for i in range(len(sm)):
        m = sm[i]
        if np.isnan(m):
            if cur:
                notes.append(cur); cur = None
            continue
        if cur is None:
            cur = {"i0": i, "i1": i, "vals": [m]}
            continue
        ref = float(np.median(cur["vals"][-8:]))
        if abs(m - ref) > 0.6:
            # require the new pitch to persist ~35 ms before splitting
            look = sm[i:i + 3]
            if np.all(~np.isnan(look)) and np.all(np.abs(look - ref) > 0.6):
                notes.append(cur); cur = {"i0": i, "i1": i, "vals": [m]}
                continue
        cur["i1"] = i; cur["vals"].append(m)
    if cur:
        notes.append(cur)

    out_notes = []
    for nt in notes:
        t0, t1 = float(t[nt["i0"]]), float(t[nt["i1"]] + HOP / SR)
        if t1 - t0 < 0.07:
            continue
        mv = float(np.median(nt["vals"]))
        out_notes.append({
            "t0": round(t0, 3), "t1": round(t1, 3), "dur": round(t1 - t0, 3),
            "midi": int(round(mv)), "cents": int(round((mv - round(mv)) * 100)),
            "rms": round(float(np.mean(rms[nt["i0"]:nt["i1"] + 1])), 4),
        })

    # Merge tiny gaps between same-pitch notes
    merged = []
    for nt in out_notes:
        if merged and nt["midi"] == merged[-1]["midi"] and nt["t0"] - merged[-1]["t1"] < 0.05:
            merged[-1]["t1"] = nt["t1"]; merged[-1]["dur"] = round(merged[-1]["t1"] - merged[-1]["t0"], 3)
        else:
            merged.append(nt)

    # Phrases: split on gaps > 0.28 s
    phrases = []
    for nt in merged:
        if not phrases or nt["t0"] - phrases[-1]["notes"][-1]["t1"] > 0.28:
            phrases.append({"notes": [nt]})
        else:
            phrases[-1]["notes"].append(nt)
    out_phr = []
    for k, p in enumerate(phrases):
        ns = p["notes"]
        t0, t1 = ns[0]["t0"], ns[-1]["t1"]
        if t1 - t0 < 0.35:
            continue
        rel = [{**n, "t0": round(n["t0"] - t0, 3), "t1": round(n["t1"] - t0, 3)} for n in ns]
        out_phr.append({
            "id": f"ph{len(out_phr) + 1:02d}", "src_t0": t0, "src_t1": t1, "dur": round(t1 - t0, 3),
            "n_notes": len(ns), "pitches": sorted({n["midi"] for n in ns}),
            "peak_rms": max(n["rms"] for n in ns), "notes": rel,
        })

    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    hist = {}
    for n in merged:
        hist[names[n["midi"] % 12]] = hist.get(names[n["midi"] % 12], 0) + n["dur"]
    OUT.write_text(json.dumps({"source": str(WAV), "pitch_class_seconds": {k: round(v, 2) for k, v in sorted(hist.items(), key=lambda x: -x[1])},
                               "median_cents": int(np.median([n["cents"] for n in merged])), "phrases": out_phr}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(merged)} notes, {len(out_phr)} phrases -> {OUT.name}")
    print("pitch-class seconds:", {k: round(v, 1) for k, v in sorted(hist.items(), key=lambda x: -x[1])})
    print("median cents:", int(np.median([n['cents'] for n in merged])))
    for p in out_phr:
        seq = " ".join(f"{names[n['midi'] % 12]}{n['midi'] // 12 - 1}({n['dur']:.2f})" for n in p["notes"])
        print(f"{p['id']} {p['src_t0']:7.2f}-{p['src_t1']:7.2f}s {p['dur']:5.2f}s rms{p['peak_rms']:.3f}: {seq}")


if __name__ == "__main__":
    main()
