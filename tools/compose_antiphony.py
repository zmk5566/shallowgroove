#!/usr/bin/env python3
"""
Piece II (v7): `PlazaArchipelagos` — 《穿行与众乐 · Antiphony & Plaza Musicking》
3/4 Plaza Waltz × Alva Noto / Ryoji Ikeda × Aphex Twin × Cross-Style Plaza Musicking

Narrative & AV Arc (122 bars, 3/4, ~3m 05s):
  A   (Bars 1-4,   120 BPM, B Major)   : Pure Solo Monologue + lush reversed-breath transition
  B1  (Bars 5-12,  120 BPM, B Major)   : 1:1 / 2:2 Home Face-to-Face Duet (`duet-home`)
  B2  (Bars 13-20, 120 BPM, B Major)   : 4:4 Manga Split-Screen (`manga-home`: KL Apt <-> HK Sai Kung)
  C   (Bars 21-32, 120 BPM, B Major)   : 3-Wave Choral Ensemble (1-3 / 1-5 locked on real Hulusi notes)
  D   (Bars 33-36, 120->136 BPM)       : Great Wormhole Transition (`咚×3 · 咚×6 · siuuuuu~` + reverb boom)
  E   (Bars 37-52, 136 BPM, B MINOR!)  : Cyber Space (`cyber-ocean`, `storm-ocean`, `manga-cyber`, `globe`)
  F   (Bars 53-58, 136->122 BPM, B Maj): Modal Return — Real Hulusi rejoins E-Plug (`big-river`)
  VI  (Bars 59-114, 122 BPM, B Major)  : Plaza Musicking — Character Relay (yunnan / acg kawaii / cyber /
                                         furry / qipao) -> Layered Build -> Full Multi-Shader Tutti (`orbit-360`)
  VII (Bars 115-122, 122->110 BPM)     : Final Real Hulusi Breath -> Non-MIDI continuous sine-FM "wuuuuu" coda
"""
from __future__ import annotations

import base64
import json
from fractions import Fraction
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfiltfilt

ROOT = Path(__file__).resolve().parent.parent
WAV = ROOT.parent / "tmp-resource" / "261130_001_Tr1.WAV"
WAV_002 = ROOT.parent / "tmp-resource" / "261130_002_Tr1.WAV"
WAV_005 = ROOT.parent / "tmp-resource" / "261130_005_Tr1.WAV"
TRANS = ROOT / "tools" / "hulusi_transcription.json"
TRANS_MINOR = ROOT / "tools" / "hulusi_minor_transcription.json"
OUT_PROJECT = ROOT / "demo-projects" / "PlazaArchipelagos.json"
OUT_RACK = ROOT / "demo-projects" / "racks" / "PlazaArchipelagos.json"
OUT_DESC = ROOT / "track-descriptions" / "PlazaArchipelagos.json"

PPQN = 480
BEATS_PER_BAR = 3
BAR = PPQN * BEATS_PER_BAR  # 1440 ticks
BPM = 120.0
SEC_PER_BEAT = 60.0 / BPM
SEC_PER_BAR = SEC_PER_BEAT * BEATS_PER_BAR
TEMPO_US = int(round(60_000_000 / BPM))
TOTAL_BARS = 114
END_TICK = TOTAL_BARS * BAR
SIXTEENTH = SEC_PER_BEAT / 4
ASSET_SR = 24000

S16, S32, S64 = PPQN // 4, PPQN // 8, PPQN // 16

B_MAJOR = [11, 1, 3, 4, 6, 8, 10]  # B C# D# E F# G# A#
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}

# Natural Modal Shift: B Major (B C# D# E F# G# A#) -> B Natural Minor (B C# D E F# G A)
# Preserves B, C#, E, F# cleanly — ZERO harsh b2 (C) clashes!
MINOR_SHIFT = {
    3: -1,   # D# -> D  (major 3rd -> minor 3rd)
    8: -1,   # G# -> G  (major 6th -> minor 6th)
    10: -1,  # A# -> A  (leading tone -> minor 7th)
}


def remap_b_minor(midi_note: int) -> int:
    return midi_note + MINOR_SHIFT.get(midi_note % 12, 0)


def nm(x: str) -> int:
    pc, o = (x[:2], x[2:]) if len(x) > 2 and x[1] == "#" else (x[:1], x[1:])
    return (int(o) + 1) * 12 + NOTE[pc]


def sec_to_tick(s: float) -> int:
    return int(round(s / SEC_PER_BEAT * PPQN))


def bar_time(bar_1based: float, beat_1based: float = 1.0) -> float:
    return (bar_1based - 1) * SEC_PER_BAR + (beat_1based - 1) * SEC_PER_BEAT


def tk(bar: float, beat: float = 1.0, sub16: float = 0.0) -> int:
    return int(round((bar - 1) * BAR + (beat - 1) * PPQN + sub16 * S16))


def diatonic(m: int, steps: int) -> int:
    pc = m % 12
    if pc not in B_MAJOR:
        return m
    target = B_MAJOR[(B_MAJOR.index(pc) + steps) % 7]
    out = m - pc + target
    while steps < 0 and out >= m:
        out -= 12
    while steps > 0 and out <= m:
        out += 12
    return out


class Midi:
    def __init__(self, channel: int):
        self.ch = channel - 1
        self.raw: list[tuple[int, int, int, int, int]] = []

    def note_s(self, t: float, dur: float, pitch: int, vel: int) -> None:
        s = max(0, min(END_TICK - 1, sec_to_tick(t)))
        e = max(s + 8, min(END_TICK, sec_to_tick(t + dur)))
        self.raw.append((s, 1, 0x90 | self.ch, int(pitch), max(1, min(127, int(vel)))))
        self.raw.append((e, 0, 0x80 | self.ch, int(pitch), 0))

    def note_t(self, tick: int, dur_ticks: int, pitch: int, vel: int) -> None:
        s = max(0, min(END_TICK - 1, int(round(tick))))
        e = max(s + 8, min(END_TICK, int(round(tick + dur_ticks))))
        self.raw.append((s, 1, 0x90 | self.ch, int(pitch), max(1, min(127, int(vel)))))
        self.raw.append((e, 0, 0x80 | self.ch, int(pitch), 0))

    def build(self) -> list[dict]:
        self.raw.sort(key=lambda x: (x[0], x[1], x[3]))
        return [{"tick": t, "order": i, "status": st, "data": [a, b]} for i, (t, _, st, a, b) in enumerate(self.raw)]


def pack_pcm(name: str, y: np.ndarray, sr: int = ASSET_SR) -> dict:
    pcm = np.round(np.clip(y, -1.0, 1.0) * 32767).astype("<i2")
    return {
        "name": name,
        "sampleRate": sr,
        "channels": 1,
        "frames": int(len(pcm)),
        "pcm": base64.b64encode(pcm.tobytes()).decode("ascii"),
    }


def make_siuuuuu_dive(dur_sec: float = 2.45, sr: int = ASSET_SR) -> dict:
    """
    Option A: High-to-low Doppler wormhole dive ("siuuuuu~") into Cyber Space!
    Combines:
      1) Exponential downward whistling sine (4400 Hz -> 145 Hz) with subtle Doppler flutter
      2) Time-varying high-Q resonant pink-noise wind rush sweeping 6800 Hz -> 220 Hz
      3) Soft airy tail ending cleanly so a 0.22s silence gap precedes Bar 33's drop!
    """
    n = int(round(dur_sec * sr))
    t = np.linspace(0.0, dur_sec, n, endpoint=False)
    u = t / dur_sec  # 0..1

    # 1. High-to-low whistling sine dive (4400 -> 145 Hz)
    f_whistle = 145.0 + 4255.0 * np.exp(-3.4 * u)
    f_whistle *= 1.0 + 0.018 * np.sin(2 * np.pi * (9.0 - 6.0 * u) * t)
    ph1 = 2 * np.pi * np.cumsum(f_whistle) / sr
    ph2 = 2 * np.pi * np.cumsum(f_whistle * 0.502) / sr
    whistle = (0.58 * np.sin(ph1) + 0.34 * np.sin(ph2)) * (0.35 + 0.65 * np.sin(np.pi * u) ** 0.7)

    # 2. Sweeping resonant wind rush (multi-band time-varying crossfade 6800 -> 220 Hz)
    rng = np.random.default_rng(3132)
    noise = rng.standard_normal(n)
    bands = [6200.0, 3600.0, 2000.0, 1050.0, 520.0, 240.0]
    wind = np.zeros(n)
    for idx, fc in enumerate(bands):
        lo = max(80.0, fc * 0.72)
        hi = min(sr * 0.45, fc * 1.35)
        sos = butter(2, [lo, hi], btype="bandpass", fs=sr, output="sos")
        b_sig = sosfiltfilt(sos, noise)
        b_sig /= max(float(np.max(np.abs(b_sig))), 1e-6)
        center_u = idx / (len(bands) - 1)
        weight = np.exp(-((u - center_u) / 0.22) ** 2)
        wind += b_sig * weight

    # Combine whistle + sweeping wind with smooth attack & crisp dive-out fade
    sig = 0.54 * whistle + 0.62 * wind
    env = np.ones(n)
    fi = int(0.14 * sr)
    fo = int(0.32 * sr)
    env[:fi] = np.linspace(0.0, 1.0, fi) ** 1.5
    env[-fo:] = 0.5 + 0.5 * np.cos(np.pi * np.linspace(0, 1, fo))
    sig = np.tanh(sig * 1.25) * env
    sig /= max(float(np.max(np.abs(sig))), 1e-6)
    return pack_pcm("Siuuuuu Cyber Dive.wav", sig * 0.80, sr)


def make_wuuuuu_coda(dur_sec: float = 6.2, sr: int = ASSET_SR) -> dict:
    """Non-MIDI, atonal, continuous sine-FM 'wuuuuu' breathing coda."""
    n = int(round(dur_sec * sr))
    t = np.linspace(0.0, dur_sec, n, endpoint=False)
    u = t / dur_sec

    base_f = 312.0 * np.exp(-1.15 * u) + 88.0 * np.sin(np.pi * u) ** 1.6 + 22.0 * np.sin(2 * np.pi * 0.42 * t)
    lfo_phase = 2 * np.pi * (2.4 * t - 0.77 * (t ** 2) / dur_sec)
    wuu = 0.5 + 0.5 * np.sin(lfo_phase)

    inst_f = base_f * (1.0 + 0.045 * np.sin(lfo_phase))
    phase = 2 * np.pi * np.cumsum(inst_f) / sr
    mod_phase = 2 * np.pi * np.cumsum(inst_f * 1.495) / sr

    fm_idx = 0.35 + 1.15 * wuu * np.sin(np.pi * u)
    sig = 0.68 * np.sin(phase + fm_idx * np.sin(mod_phase))
    sig += 0.24 * np.sin(phase * 0.5) * (0.4 + 0.6 * wuu)
    sig += 0.14 * np.sin(phase * 2.012) * wuu * (1.0 - u)

    rng = np.random.default_rng(77)
    air = rng.standard_normal(n)
    sos = butter(2, [450.0, 2200.0], btype="bandpass", fs=sr, output="sos")
    air = sosfiltfilt(sos, air)
    air /= max(float(np.max(np.abs(air))), 1e-6)
    sig += 0.055 * air * (0.3 + 0.7 * wuu)

    env = np.ones(n)
    fi = int(0.85 * sr)
    fo = int(1.85 * sr)
    env[:fi] = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0, 1, fi))
    env[-fo:] = 0.5 + 0.5 * np.cos(np.pi * np.linspace(0, 1, fo))
    sig = np.tanh(sig * 1.15) * env * (0.68 + 0.32 * wuu)
    sig /= max(float(np.max(np.abs(sig))), 1e-6)
    return pack_pcm("Wuuuuu Sine Coda.wav", sig * 0.72, sr)


def slice_phrases(phrases: list[dict], pre: float = 0.06, post: float = 0.28) -> dict[str, dict]:
    data, sr = sf.read(str(WAV), always_2d=True)
    mono = data.mean(axis=1)
    sos = butter(4, 90.0, btype="highpass", fs=sr, output="sos")
    cuts = {}
    for ph in phrases:
        a = max(0, int((ph["src_t0"] - pre - 0.05) * sr))
        b = min(len(mono), int((ph["src_t1"] + post + 0.05) * sr))
        seg = sosfiltfilt(sos, mono[a:b])
        seg = seg[int(0.05 * sr): len(seg) - int(0.05 * sr)]
        r = Fraction(ASSET_SR, sr).limit_denominator(1024)
        y = resample_poly(seg, r.numerator, r.denominator)
        y -= y.mean()
        fi, fo = int(0.012 * ASSET_SR), int(0.14 * ASSET_SR)
        y[:fi] *= np.linspace(0, 1, fi) ** 2
        y[-fo:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo))
        cuts[ph["id"]] = y
    peak = max(float(np.max(np.abs(y))) for y in cuts.values())
    g = 0.82 / peak
    assets = {f"hulusi_{pid}": pack_pcm(f"Hulusi {pid}.wav", y * g) for pid, y in cuts.items()}
    # Smooth reversed breath inhale swell from ph02 (used to make Transition 1 & Bar 20 lush, not dry!)
    rev_src = cuts["ph02"][: int(1.35 * ASSET_SR)][::-1].copy()
    rn = len(rev_src)
    rev_env = (np.linspace(0.0, 1.0, rn) ** 2.4)
    fo_r = int(0.06 * ASSET_SR)
    rev_env[-fo_r:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo_r))
    rev_src = rev_src * rev_env
    rev_src /= max(float(np.max(np.abs(rev_src))), 1e-6)
    assets["rev_inhale"] = pack_pcm("Hulusi Reverse Inhale.wav", rev_src * 0.58)
    assets["siuuuuu_dive"] = make_siuuuuu_dive(dur_sec=2.45, sr=ASSET_SR)
    assets["wuuuuu_coda"] = make_wuuuuu_coda(dur_sec=6.2, sr=ASSET_SR)
    return assets


def slice_minor_phrases(minor_phrases: list[dict], wav_map: dict[str, Path], pre: float = 0.04, post: float = 0.14) -> dict[str, dict]:
    """Slice real G# Minor Hulusi phrases from 261130_002 & 261130_005 with the exact same clean filtering & gain."""
    loaded: dict[str, tuple[np.ndarray, int, np.ndarray]] = {}
    cuts: dict[str, np.ndarray] = {}
    for ph in minor_phrases:
        fn = ph["src_file"]
        if fn not in loaded:
            data, sr = sf.read(str(wav_map[fn]), always_2d=True)
            mono = data.mean(axis=1)
            sos = butter(4, 90.0, btype="highpass", fs=sr, output="sos")
            loaded[fn] = (mono, sr, sos)
        mono, sr, sos = loaded[fn]
        a = max(0, int((ph["src_t0"] - pre - 0.05) * sr))
        b = min(len(mono), int((ph["src_t1"] + post + 0.05) * sr))
        seg = sosfiltfilt(sos, mono[a:b])
        seg = seg[int(0.05 * sr): len(seg) - int(0.05 * sr)]
        r = Fraction(ASSET_SR, sr).limit_denominator(1024)
        y = resample_poly(seg, r.numerator, r.denominator)
        y -= y.mean()
        fi, fo = int(0.010 * ASSET_SR), int(0.06 * ASSET_SR)
        if len(y) > fi + fo:
            y[:fi] *= np.linspace(0, 1, fi) ** 2
            y[-fo:] *= 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fo))
        cuts[ph["id"]] = y
    peak = max(float(np.max(np.abs(y))) for y in cuts.values())
    g = 0.80 / peak
    return {f"hulusi_{pid}": pack_pcm(f"Hulusi {pid}.wav", y * g) for pid, y in cuts.items()}


def quantized(ph: dict) -> list[tuple[float, float, int, int]]:
    out: list[list] = []
    last = -1
    for n in ph["notes"]:
        q = max(last + 1, int(round(n["t0"] / SIXTEENTH)))
        d = max(1, int(round(n["dur"] / SIXTEENTH)))
        vel = int(np.interp(n["rms"], [0.02, 0.16], [62, 112]))
        out.append([q, d, n["midi"], vel])
        last = q
    for i in range(len(out) - 1):
        out[i][1] = max(1, min(out[i][1], out[i + 1][0] - out[i][0]))
    return [(q * SIXTEENTH, d * SIXTEENTH * 0.92, m, v) for q, d, m, v in out]


def qticks(ph: dict, speed: float = 1.0, grid: int = S16) -> list[tuple[int, int, int, int]]:
    out, last = [], -grid
    for n in ph["notes"]:
        raw = n["t0"] / SEC_PER_BEAT * PPQN / speed
        q = max(last + grid, int(round(raw / grid)) * grid)
        d = max(grid, int(round(n["dur"] / SEC_PER_BEAT * PPQN / speed / grid)) * grid)
        out.append([q, d, n["midi"], int(np.interp(n["rms"], [0.02, 0.16], [70, 114]))])
        last = q
    for i in range(len(out) - 1):
        out[i][1] = max(grid, min(out[i][1], out[i + 1][0] - out[i][0]))
    return [tuple(x) for x in out]


def build() -> None:
    T = json.loads(TRANS.read_text(encoding="utf-8"))
    P = {p["id"]: p for p in T["phrases"]}
    TM = json.loads(TRANS_MINOR.read_text(encoding="utf-8"))
    PM = {p["id"]: p for lst in TM.values() for p in lst}
    use = ["ph02", "ph04", "ph35", "ph12", "ph13", "ph22", "ph36", "ph30", "ph24", "ph10"]
    use_minor = ["t002_p06", "t002_p08", "t002_p10", "t005_p03", "t005_p05", "t005_p06"]
    assets = slice_phrases([P[k] for k in use])
    assets.update(slice_minor_phrases(
        [PM[k] for k in use_minor],
        {"261130_002_Tr1.WAV": WAV_002, "261130_005_Tr1.WAV": WAV_005},
    ))
    PRE = 0.06

    sine, fm, echo, kit, sub, tape = Midi(1), Midi(2), Midi(3), Midi(10), Midi(4), Midi(5)
    drums, acid, plug, strings = Midi(11), Midi(7), Midi(8), Midi(9)
    kawaii, furry, drukqs, idm = Midi(12), Midi(13), Midi(14), Midi(15)
    clips: list[dict] = []

    def call(pid: str, t: float, cid: str | None = None) -> dict:
        ph = P[pid]
        a = assets[f"hulusi_{pid}"]
        clips.append({
            "id": cid or f"call-{pid}",
            "name": f"Hulusi {pid}",
            "startTick": max(0, sec_to_tick(t - PRE)),
            "assetId": f"hulusi_{pid}",
            "offset": 0,
            "duration": a["frames"] / ASSET_SR,
        })
        return ph

    def call_tick(pid: str, tick: int, cid: str) -> dict:
        ph = P[pid]
        a = assets[f"hulusi_{pid}"]
        clips.append({
            "id": cid,
            "name": f"Hulusi {pid}",
            "startTick": max(0, int(tick)),
            "assetId": f"hulusi_{pid}",
            "offset": 0,
            "duration": a["frames"] / ASSET_SR,
        })
        return ph

    def listen(ph: dict, t: float, level: float = 1.0, octave: int = 12) -> None:
        """Single subtle sine dot on each real note onset (no periodic metronome clicks!)."""
        for n in ph["notes"]:
            base = t + n["t0"] + 0.045
            v = int(np.interp(n["rms"], [0.02, 0.16], [34, 62]) * level)
            sine.note_s(base, 0.05, n["midi"] + octave, v)

    def reply(ph: dict, t: float, span_bars: int, voice: Midi = None, transpose: int = 0, vel_scale: float = 1.0,
              echoes: tuple = ((3, 0.55, 12), (6, 0.32, 0)), glitch: bool = True) -> None:
        voice = voice or fm
        span = span_bars * SEC_PER_BAR
        if glitch:
            kit.note_s(t - SIXTEENTH, 0.06, 37, 70)
        for on, d, m, v in quantized(ph):
            if on >= span - 0.05:
                break
            d = min(d, span - on - 0.03)
            voice.note_s(t + on, d, m + transpose, int(v * vel_scale))
            for steps, g, tr in echoes:
                et = on + steps * SIXTEENTH
                if et < span + 2 * SEC_PER_BEAT:
                    echo.note_s(t + et, min(d, 0.2), m + transpose + tr, int(v * vel_scale * g))

    # =====================================================================
    # A (Bars 1-4) · Pure Solo Monologue + lush reversed-breath transition into Bar 5!
    # B (Bars 5-20) · Power-Expanding Dialogue (1->1, 1->1, 2->2, 4->4)
    # C (Bars 21-32) · Extended 12-Bar Choral Ensemble (3 soaring 1-3 / 1-5 choir waves!)
    # =====================================================================
    tape.note_t(0, END_TICK - 20, 60, 86)
    sub.note_s(bar_time(1), SEC_PER_BAR * 3.8, 35, 10)
    call("ph02", bar_time(1, 2))
    # Lush Transition 1 (Bar 4 -> Bar 5): reversed Hulusi inhale + warm string swell so Bar 5 never enters dry!
    rev_a = assets["rev_inhale"]
    clips.append({"id": "trans-inhale-1", "name": "Reverse Breath Swell", "startTick": tk(4, 1, 2),
                  "assetId": "rev_inhale", "offset": 0, "duration": rev_a["frames"] / ASSET_SR})
    for idx_s, x in enumerate(["B4", "D#5", "F#5"]):
        strings.note_t(tk(4, 1), BAR + 120, nm(x), 36 + idx_s * 3)

    for pid, bar, span in [("ph04", 5, 1), ("ph35", 7, 1), ("ph12", 9, 2), ("ph13", 13, 4)]:
        t = bar_time(bar)
        listen(call(pid, t), t, 0.42)
        reply(P[pid], bar_time(bar + span), span)

    # Smooth breath inhale into Act C Choral Ensemble (Bar 20 -> Bar 21)
    clips.append({"id": "trans-inhale-2", "name": "Reverse Breath into Choir", "startTick": tk(20, 1, 2),
                  "assetId": "rev_inhale", "offset": 0, "duration": rev_a["frames"] / ASSET_SR})

    # Act C (Bars 21-32): 3-Wave Tight 1-3 & 1-5 Choral Ensemble (ph22 -> ph36 -> soaring ph30!)
    for idx_ph, (pid, bar) in enumerate((("ph22", 21), ("ph36", 25), ("ph30", 29))):
        t = bar_time(bar)
        ph = call(pid, t)
        for n in ph["notes"]:
            on = n["t0"]
            if on >= 4 * SEC_PER_BAR - 0.08:
                break
            d = min(n["dur"], 4 * SEC_PER_BAR - on - 0.04)
            m = n["midi"]
            v = int(np.interp(n["rms"], [0.02, 0.16], [68, 108]))
            # 1-3 choral harmony (diatonic 3rd below, locked directly on note onset!)
            fm.note_s(t + on, d, diatonic(m, -2), int(v * (0.86 if idx_ph < 2 else 0.94)))
            # 1-5 choral harmony (diatonic 5th below!)
            echo.note_s(t + on, d, diatonic(m, -4), int(v * (0.68 if idx_ph < 2 else 0.78)))
            # Wave 2 & 3: upper 3rd crystalline choir voice
            if idx_ph >= 1:
                sine.note_s(t + on, d, diatonic(m, +2), int(v * (0.44 if idx_ph == 1 else 0.56)))
            # Wave 3 (Bars 29-32): Electronic Plug joins the choir in unison/3rd for maximum bloom!
            if idx_ph == 2:
                plug.note_s(t + on, d, diatonic(m, -2), int(v * 0.62))
    # Warm high string halo lifting Wave 3 of the choir (Bars 29-32)
    for bar_s, voicing in [(29, ["B4", "D#5", "F#5"]), (31, ["F#4", "B4", "C#5"])]:
        for idx_s, x in enumerate(voicing):
            strings.note_t(tk(bar_s) + idx_s * 12, BAR * 1.9, nm(x), 46)

    roots_abc = {
        5: 35, 7: 32, 9: 28, 11: 30, 13: 35, 15: 32, 17: 28, 19: 30,
        21: 35, 23: 32, 25: 28, 27: 30, 29: 35, 31: 30,
    }
    for bar in range(5, 33):
        b0 = bar_time(bar)
        level = 0 if bar < 9 else (1 if bar < 13 else (2 if bar < 21 else 3))
        kit.note_s(b0, 0.08, 36, (70, 84, 96, 104)[level])
        kit.note_s(b0 + SEC_PER_BEAT, 0.05, 42, (54, 64, 74, 80)[level])
        kit.note_s(b0 + 2 * SEC_PER_BEAT, 0.05, 44, (48, 58, 70, 76)[level])
        if level >= 1:
            for step, v in ((3, 30), (7, 34), (11, 40)):
                kit.note_s(b0 + step * SIXTEENTH, 0.03, 44, v + 4 * level)
        if level >= 2:
            for step, v in ((5, 30), (10, 32)):
                kit.note_s(b0 + step * SIXTEENTH, 0.03, 42, v + 4 * level)
            if bar % 2 == 0:
                kit.note_s(b0 + 11 * SIXTEENTH, 0.04, 38, 58)
        if level >= 3:
            kit.note_s(b0 + 1 * SIXTEENTH, 0.03, 42, 36)
            kit.note_s(b0 + 9 * SIXTEENTH, 0.03, 44, 40)
            if bar % 2 == 1:
                kit.note_s(b0 + SEC_PER_BEAT, 0.05, 46, 66)
        r = roots_abc.get(bar) or roots_abc.get(bar - 1)
        if r:
            sub.note_s(b0, 0.24, r, (40, 48, 56, 62)[level])

    # =====================================================================
    # D · GREAT WORMHOLE TRANSITION (Bars 33-36, shifted +4 bars after 12-bar Choir!):
    #     Bar 33: 咚 · 咚 · 咚 (3 cavernous cinematic booms + per-beat montage!)
    #     Bar 34: 咚咚咚咚咚咚 (6 accelerating 8th booms + rapid montage!)
    #     Bar 35-36: siuuuuu~ (high-to-low Doppler dive + 0.22s silence gap!)
    # =====================================================================
    for beat_idx, vel in [(1, 108), (2, 114), (3, 120)]:
        drums.note_t(tk(33, beat_idx), 160, 35, vel)
        kit.note_t(tk(33, beat_idx), 32, 37, 48 + beat_idx * 8)

    for k in range(6):
        drums.note_t(tk(34, 1, k * 2), 110, 35, 96 + k * 5)
        if k >= 3:
            drums.note_t(tk(34, 1, k * 2), 45, 38, 55 + k * 8)

    siu = assets["siuuuuu_dive"]
    clips.append({
        "id": "trans-siuuuuu",
        "name": "Siuuuuu Cyber Dive",
        "startTick": tk(35, 1),
        "assetId": "siuuuuu_dive",
        "offset": 0,
        "duration": siu["frames"] / ASSET_SR,
    })

    # =====================================================================
    # E · CYBER SPACE · AUTHENTIC G# NATURAL MINOR (Bars 37-52 · 136 BPM)
    # Style: Alva Noto/Ikeda dry precision × Aphex Twin 3/4 IDM/Acid/Drill
    #        × Real Hulusi G#m melodies (261130_002 & 261130_005) -> Hybrid Climax!
    # =====================================================================
    G_SHARP_MINOR_PCS = {8, 10, 11, 1, 3, 4, 6}  # G# A# B C# D# E F#
    MINOR_CHORDS = [
        (["B3", "D#4", "F#4"],  44),  # G#m7  (G#2)
        (["B3", "E4", "G#4"],   40),  # Emaj7 (E2)
        (["B3", "C#4", "G#4"],  37),  # C#m7  (C#2)
        (["A#3", "C#4", "F#4"], 39),  # D#m7  (D#2)
    ]

    def snap_gshm_midi(m: int) -> int:
        if m % 12 in G_SHARP_MINOR_PCS:
            return m
        return m - 1 if (m - 1) % 12 in G_SHARP_MINOR_PCS else m + 1

    def mchord(bar: int):
        return MINOR_CHORDS[((bar - 37) // 2) % 4]

    # Keep the exact sculpted airy 3/4 IDM/Drill kit (dry near-field, geometric rolls on 40/44/46/48/52)
    for bar in range(37, 53):
        b0 = tk(bar)
        rel = bar - 37
        if bar == 37:
            drums.note_t(b0, 180, 35, 118)
        if bar == 44 or bar == 52:
            drums.note_t(b0, 60, 36, 108)
            drums.note_t(b0 + 2 * S16, 20, 42, 56)
            ft = float(tk(bar, 3))
            fg = float(PPQN * 0.24)
            for k in range(9):
                drums.note_t(int(round(ft)), 20, 50 + k * 2, 58 + k * 6)
                ft += fg
                fg = max(float(S64), fg * 0.78)
            continue

        kicks = [0, 7] if rel % 4 in (0, 2) else ([0, 6, 10] if rel % 4 == 1 else [0, 8])
        for st in kicks:
            drums.note_t(b0 + st * S16, 60, 36, 106 if st == 0 else 84)
        drums.note_t(b0 + 4 * S16, 40, 38, 96)
        drums.note_t(b0 + 8 * S16, 36, 39 if rel % 2 == 0 else 40, 86)
        for st in (0, 2, 4, 7, 8, 10):
            drums.note_t(b0 + st * S16, 22, 42, 74 if st % 4 == 0 else 46)
        if rel % 2 == 1:
            drums.note_t(b0 + 10 * S16, 70, 46, 58)
        if bar in (40, 48):
            for k in range(6):
                drums.note_t(tk(bar, 3) + k * S32, 18, 52 + k * 2, 64 + k * 7)
        elif bar == 46:
            for k in range(4):
                drums.note_t(tk(bar, 2, 2) + k * S64, 14, 38, 92 - k * 8)

    # Sparse syncopated 303 Acid line strictly in G# Natural Minor!
    acid_pats = [
        [(0, 0, 96), (3, 12, 76), (7, 3, 106), (10, 0, 72)],
        [(0, 0, 94), (6, 7, 88), (9, 10, 100), (11, 7, 78)],
    ]
    for bar in range(39, 53):
        _, root = mchord(bar)
        if bar in (44, 52):
            continue
        for st, semi, vel in acid_pats[bar % 2]:
            p = snap_gshm_midi(root + semi)
            acid.note_t(tk(bar) + st * S16, S16 - 18, p, vel)

    # Transparent high-register 3-note G#m strings on every 4-bar breath point
    for bar in (37, 41, 45, 49):
        voicing, _ = mchord(bar)
        for idx, x in enumerate(voicing):
            strings.note_t(tk(bar) + idx * 14, BAR * 1.75, nm(x) + 12, 50 + idx * 4)

    def play_line(pid: str, bar: int, speed: float = 1.0, grid: int = S16, minor: bool = True,
                  max_bars: int = 3, vel: float = 1.0, canon: float | None = None,
                  bank: dict | None = None, beat_offset: int = 0) -> None:
        src = (bank or P)[pid]
        start = tk(bar) + beat_offset
        limit = tk(bar) + max_bars * BAR
        for on, d, m, v in qticks(src, speed, grid):
            if start + on >= limit:
                break
            p = snap_gshm_midi(m) if minor else m
            plug.note_t(start + on, min(d, limit - start - on), p, int(v * vel))
            echo.note_t(start + on + 3 * S16, min(d, S16 * 2), p + 12, int(v * vel * 0.36))
            if canon is not None:
                c_note = snap_gshm_midi(p - 5) if minor else (p - 5)
                fm.note_t(start + on + PPQN, min(d, S16 * 2), c_note, int(v * vel * canon))

    def minor_slice(pid: str, start_tick: int, cid: str, offset: float = 0.0, dur: float | None = None) -> None:
        a = assets[f"hulusi_{pid}"]
        max_dur = a["frames"] / ASSET_SR
        off = max(0.0, min(offset, max_dur - 0.1))
        d = min(dur if dur is not None else (max_dur - off), max_dur - off)
        clips.append({
            "id": cid,
            "name": f"Hulusi G#m {pid}",
            "startTick": int(start_tick),
            "assetId": f"hulusi_{pid}",
            "offset": round(off, 4),
            "duration": d,
        })

    # --- Bars 37-40: Pure Electronic Cyber · 261130_002 G#m leap motifs ---
    play_line("t002_p01", 37, max_bars=2, vel=0.92, minor=True, bank=PM)
    play_line("t002_p04", 38, beat_offset=6 * S16, max_bars=2, vel=0.88, minor=True, bank=PM)
    play_line("t002_p06", 39, max_bars=2, vel=0.95, minor=True, canon=0.42, bank=PM)
    play_line("t002_p08", 40, beat_offset=2 * S16, max_bars=1, vel=0.90, minor=True, bank=PM)

    # --- Bars 41-44: Hypnotic Cyber Escalation · 261130_005 trill ostinato ---
    play_line("t005_p03", 41, speed=1.25, grid=S16, max_bars=3, vel=0.96, minor=True, canon=0.48, bank=PM)
    play_line("t005_p04", 43, beat_offset=6 * S16, max_bars=2, vel=0.94, minor=True, bank=PM)

    # --- Bars 45-48: Hybrid Awakening · Electronic grid + Syncopated Real 002 Acoustic Slices! ---
    # (Stray B-major imprint-47 REMOVED! Replaced with surgical off-beat G#m acoustic slicing.)
    play_line("t002_p10", 45, speed=1.35, grid=S16, max_bars=2, vel=0.90, minor=True, canon=0.42, bank=PM)
    play_line("t002_p12", 47, speed=1.35, grid=S16, max_bars=2, vel=0.92, minor=True, bank=PM)
    minor_slice("t002_p06", tk(45) + 6 * S16, "hybrid-002-p06", offset=0.02, dur=0.72)  # G#4->D#5 off-beat!
    minor_slice("t002_p08", tk(47) + 2 * S16, "hybrid-002-p08", offset=0.02, dur=0.58)  # C#5-D#5-C#5 syncopated!
    minor_slice("t002_p10", tk(48) + 2 * S16, "hybrid-002-p10", offset=0.02, dur=0.54)  # B4-C#5-D#5 syncopated!

    # --- Bars 49-52: True Hybrid Climax · Electronic E-Plug + Real Acoustic 005 Trill Together! ---
    play_line("t005_p03", 49, speed=1.15, grid=S16, max_bars=3, vel=0.84, minor=True, canon=0.44, bank=PM)
    minor_slice("t005_p03", tk(49),           "hybrid-005-p03a", offset=0.02, dur=1.62)  # Real acoustic trill wave 1!
    minor_slice("t005_p03", tk(50) + 6 * S16, "hybrid-005-p03b", offset=2.20, dur=1.42)  # Syncopated trill wave 2!
    minor_slice("t005_p05", tk(51, 2),        "hybrid-005-p05",  offset=0.02, dur=1.12)  # Lament cadence!
    minor_slice("t005_p06", tk(52),           "hybrid-005-p06",  offset=0.02, dur=0.82)  # Held G#4 -> Bar 53 B Major!

    # =====================================================================
    # F · CRISP 2-BAR SUNLIT PIVOT: G# MINOR HYBRID -> B MAJOR PLAZA RELAY (Bars 53-54)
    # Cuts the 8 redundant bars so momentum leaps straight from Act E Hybrid Climax
    # into the Kawaii / Cyber / Furry Plaza Musicking Relay at Bar 55!
    # =====================================================================
    # Bar 53: All cyber drums/acid drop out -> glowing high B Major halo + bright real Hulusi B Major call!
    for idx, x in enumerate(["F#5", "B5", "D#6"]):
        strings.note_t(tk(53) + idx * 14, BAR * 1.15, nm(x), 38)
    sub.note_t(tk(53), BAR * 0.85, 35, 32)
    a_ph35 = assets["hulusi_ph35"]
    clips.append({
        "id": "pivot-hulusi-ph35",
        "name": "Hulusi B Major Pivot",
        "startTick": tk(53),
        "assetId": "hulusi_ph35",
        "offset": 0,
        "duration": min(1.55, a_ph35["frames"] / ASSET_SR),
    })
    # Bar 54: Clean air + reverse inhale + sparkling 3-note Kawaii pickup right into Bar 55!
    clips.append({
        "id": "trans-plaza-inhale",
        "name": "Hulusi Reverse Inhale (Into Kawaii Relay)",
        "startTick": tk(54, 1, 2),
        "assetId": "rev_inhale",
        "offset": 0.35,
        "duration": min(0.95, assets["rev_inhale"]["frames"] / ASSET_SR - 0.35),
    })
    kit.note_t(tk(54, 2), 26, 42, 46)
    kit.note_t(tk(54, 3), 26, 44, 54)
    for idx, p in enumerate([78, 80, 83]):
        kawaii.note_t(tk(54, 2) + idx * 2 * S16, S16 * 2 - 12, p, 72 + idx * 10)

    # =====================================================================
    # VI · PLAZA MUSICKING — CHARACTER RELAY -> LAYERED BUILD -> GRAND TUTTI (Bars 55-106)
    # Every character owns a distinct Faust timbre + stereo/frequency lane + 3D variant/shader!
    # =====================================================================
    # B Major Plaza Harmony Cycle (4-bar progression): B6/9 -> Eadd9 -> G#m7 -> F#6
    PLAZA_CYCLE = [
        (35, ["D#5", "F#5", "C#6"], [47, 51, 54, 59]),  # B6/9
        (28, ["E5", "G#5", "B5"],   [40, 44, 47, 52]),  # Eadd9
        (32, ["D#5", "F#5", "B5"],  [44, 47, 51, 56]),  # G#m7
        (30, ["C#5", "D#5", "A#5"], [42, 46, 49, 54]),  # F#6
    ]
    B_MAJ_PENT = [71, 73, 75, 78, 80, 83, 85, 87, 90]  # B4..F#6 sparkling kawaii pentatonic

    def plaza_harm(bar: int):
        return PLAZA_CYCLE[(bar - 55) % 4]

    # --- 6A · CHARACTER RELAY (你一句我一句接龙，Bars 55-74) ---
    # Light airy 3/4 plaza pulse so every character's signature timbre shines solo!
    for bar in range(55, 75):
        b0 = tk(bar)
        sub_note, _, _ = plaza_harm(bar)
        kit.note_t(b0, 45, 36, 72)
        kit.note_t(b0 + 4 * S16, 26, 42, 44)
        kit.note_t(b0 + 8 * S16, 26, 44, 40)
        if bar % 2 == 1:
            sub.note_t(b0, BAR * 0.88, sub_note, 34)

    # Round 1 (4 bars per soloist — starts straight with ACG KAWAII at Bar 55!):
    # 1) Bars 55-58: ACG KAWAII (Sparkling 8-bit + Music-Box chime!)
    kawaii_r1 = [
        (0, 83, 98), (2, 85, 90), (3, 87, 102), (5, 90, 106), (6, 87, 92), (8, 85, 88), (10, 83, 96),
        (12, 80, 94), (14, 83, 96), (16, 85, 104), (18, 87, 100), (20, 83, 92), (22, 80, 88),
        (24, 83, 102), (25, 85, 88), (26, 87, 104), (28, 90, 108), (30, 87, 94), (32, 85, 92), (34, 83, 96),
        (36, 78, 90), (38, 80, 94), (40, 83, 102), (42, 85, 98), (44, 87, 106),
    ]
    for st, pitch, vel in kawaii_r1:
        kawaii.note_t(tk(55) + st * S16, S16 * 2 - 12, pitch, vel)
        if st % 6 == 0:
            echo.note_t(tk(55) + (st + 3) * S16, S16, pitch + 12 if pitch < 84 else pitch, int(vel * 0.34))

    # 2) Bars 59-62: CYBER ELECTRONIC (Bright B Major Acid 303 + tight Drill glitch slices!)
    cyber_r1 = [
        (0, 47, 102), (3, 54, 96), (6, 51, 98), (8, 59, 106), (10, 54, 90),
        (12, 52, 100), (15, 56, 94), (18, 59, 104), (20, 56, 92), (22, 52, 88),
        (24, 44, 102), (27, 51, 96), (30, 54, 104), (33, 59, 108), (35, 56, 94),
        (36, 42, 100), (39, 49, 96), (42, 54, 104), (44, 58, 106), (46, 59, 110),
    ]
    for st, pitch, vel in cyber_r1:
        acid.note_t(tk(59) + st * S16, S16 * 2 - 20, pitch, vel)
    for bar in range(59, 63):
        b0 = tk(bar)
        drums.note_t(b0, 45, 36, 96)
        drums.note_t(b0 + 4 * S16, 36, 38, 86)
        drums.note_t(b0 + 8 * S16, 32, 39, 82)
        if bar in (60, 62):
            for k in range(4):
                drums.note_t(b0 + 10 * S16 + k * S32, S32 - 8, 50 + k * 2, 74 + k * 8)

    # 3) Bars 63-66: FURRY BOUNCE (Q-elastic syncopated toy-synth pluck groove!)
    furry_r1 = [
        (0, 59, 100), (2, 63, 92), (4, 66, 104), (7, 63, 90), (9, 61, 96), (11, 59, 88),
        (12, 56, 102), (14, 59, 94), (16, 64, 106), (19, 63, 92), (21, 59, 96), (23, 56, 86),
        (24, 56, 100), (26, 59, 94), (28, 63, 104), (31, 66, 98), (33, 63, 92), (35, 61, 88),
        (36, 54, 102), (38, 58, 94), (40, 61, 104), (42, 63, 98), (44, 66, 108), (46, 71, 102),
    ]
    for st, pitch, vel in furry_r1:
        furry.note_t(tk(63) + st * S16, S16 * 2 - 16, pitch, vel)

    # Round 2 (Faster 2-bar baton pass! Bars 67-74):
    # Bars 67-68: QIPAO (Ink-outline soaring high strings)
    for bar, v_notes in [(67, ["D#5", "F#5", "B5", "D#6"]), (68, ["E5", "G#5", "B5", "E6"])]:
        for idx, x in enumerate(v_notes):
            strings.note_t(tk(bar) + idx * 18, BAR * 1.15, nm(x), 68 + idx * 4)
    # Bars 69-70: ACG KAWAII (Twinkling 2-bar arpeggio)
    for idx, pitch in enumerate([83, 85, 87, 90, 87, 85, 83, 80, 83, 87, 90, 95]):
        kawaii.note_t(tk(69) + idx * 2 * S16, S16 * 2 - 10, pitch, 96 + (idx % 3) * 4)
    # Bars 71-72: CYBER (Tight 2-bar glitch/acid answer)
    for idx, pitch in enumerate([47, 54, 59, 54, 52, 56, 59, 63]):
        acid.note_t(tk(71) + idx * 3 * S16, S16 * 2, pitch, 102)
    for bar in (71, 72):
        drums.note_t(tk(bar), 45, 36, 98)
        drums.note_t(tk(bar) + 6 * S16, 36, 38, 90)
        drums.note_t(tk(bar) + 10 * S16, 30, 39, 86)
    # Bars 73-74: YUNNAN (Real Hulusi call-to-gather + reverse inhale swell into Layered Build!)
    call_tick("ph12", tk(73), cid="relay-gather-ph12")
    clips.append({
        "id": "trans-build-inhale",
        "name": "Hulusi Reverse Inhale (Into Build)",
        "startTick": tk(74, 1),
        "assetId": "rev_inhale",
        "offset": 0,
        "duration": assets["rev_inhale"]["frames"] / ASSET_SR,
    })

    # --- Helper: Aphex Twin (Drukqs / Vordhosbn / Cock/Ver10) Bar-by-Bar Tracker Generator ---
    def add_drukqs_bar(bar: int, intensity: int = 1, rush_end: bool = False, wind_down: bool = False) -> None:
        """True bar-by-bar Aphex Twin variation:
        - Front-loaded, mid-bar, and end-of-bar pitch-arpeggio rushes
        - Flat-pitch E9x tracker retriggers (x4 / x8 machine-gun repeats, NO arpeggio!)
        - Sparse breathing contrast bars + L/R ping-pong IDM micro-percussion."""
        b0 = tk(bar)
        S128 = max(12, S64 // 2)

        def flat_retrig(start_t: int, count: int, pitch: int, step_t: int, v_start: int, v_end: int, with_idm: bool = True) -> None:
            """Tracker E9x flat-pitch machine-gun stutter (x4 or x8 on the EXACT same pitch!)."""
            for k in range(count):
                v = int(v_start + (k / max(1, count - 1)) * (v_end - v_start))
                drukqs.note_t(start_t + k * step_t, max(12, step_t - 4), pitch, v)
                if with_idm and k % 2 == 1:
                    idm.note_t(start_t + k * step_t, 14, pitch + 4, min(112, v))

        def pitch_rush(start_t: int, count: int, p_start: int, p_end: int, step_start: float, accel: float, v_start: int, v_end: int) -> None:
            """Pitched arpeggiated snare rush (ascending or descending, front/mid/back placement)."""
            t_cur = float(start_t)
            step = float(step_start)
            for k in range(count):
                frac = k / max(1, count - 1)
                p = int(round(p_start + frac * (p_end - p_start)))
                v = int(round(v_start + frac * (v_end - v_start)))
                drukqs.note_t(int(round(t_cur)), 16, p, v)
                if k % 2 == 0:
                    idm.note_t(int(round(t_cur)), 14, min(80, p + 6), min(108, v))
                t_cur += step
                step = max(float(S128), step * accel)

        if wind_down:
            # Master Bar 137 (P2 Bar 106): decelerating wind-down cadence -> spotless Bar 138 cutoff!
            drukqs.note_t(b0, 36, 36, 114)
            drukqs.note_t(b0 + 4 * S16, 32, 38, 102)
            t_cur = float(b0 + 6 * S16)
            step = float(S64)
            for k in range(8):
                drukqs.note_t(int(round(t_cur)), 20, 72 - k * 3, max(40, 118 - k * 10))
                if k % 2 == 0:
                    idm.note_t(int(round(t_cur)), 16, 60 + k * 2, max(38, 90 - k * 7))
                t_cur += step
                step *= 1.24
            return

        # Distinct kick + hat skeleton per bar so NO two bars share the same groove!
        kick_variants = [
            [0, 7],           # sparse open
            [0, 5, 9],        # syncopated 3/4
            [0, 3, 7, 10],    # driving
            [0, 8],           # wide breath
        ]
        sparse_bar = bar in (89, 102)  # Classic Cock/Ver 10 breathing contrast bars!
        kicks = [0, 7] if sparse_bar else kick_variants[bar % 4]
        for st in kicks:
            drukqs.note_t(b0 + st * S16, 32, 36, 110 if st == 0 else (84 if intensity >= 2 else 74))

        if not sparse_bar:
            drukqs.note_t(b0 + 4 * S16, 26, 38, 96)
            drukqs.note_t(b0 + 8 * S16 + 6, 24, 39, 84)
            hat_pitches = [42, 44, 43, 46, 42, 45, 44, 47, 42, 46, 43, 45]
            for st in range(12):
                if intensity == 1 and st % 2 == 1 and st not in (5, 11):
                    continue
                v = 84 if st % 4 == 0 else (42 + (st * 7 + bar * 5) % 36)
                drift = 0 if st % 4 == 0 else ((st % 3) - 1) * 6
                drukqs.note_t(b0 + st * S16 + drift, 18, hat_pitches[(st + bar) % 12], v)

        # Tracker "Second Drummer" ping-pong stereo clicks (varied per bar)
        idm_sets = [[1, 5, 9, 11], [2, 6, 8, 10], [1, 3, 7, 10, 11], [2, 4, 9]]
        for idx, st in enumerate(idm_sets[bar % 4]):
            idm.note_t(b0 + st * S16 + ((idx % 2) * 5), 16, 54 + ((st * 5 + bar * 3) % 24), 56 + ((idx * 17 + bar * 7) % 42))

        def tuplet_end(divs: int, pitches: list[int], v_start: int, v_end: int, with_idm: bool = True) -> None:
            """Triplet (divs=3, 320 ticks) or Sextuplet (divs=6, 160 ticks) spanning the last 2 beats (960 ticks)!"""
            span = 2 * PPQN  # 960 ticks (Beats 2 & 3)
            start_t = b0 + PPQN
            step_t = span / divs
            for k in range(divs):
                t_hit = int(round(start_t + k * step_t))
                p = pitches[k % len(pitches)]
                v = int(round(v_start + (k / max(1, divs - 1)) * (v_end - v_start)))
                drukqs.note_t(t_hit, max(16, int(step_t * 0.65)), p, v)
                if with_idm:
                    idm.note_t(t_hit, 16, min(80, p + 5), min(110, int(v * 0.88)))

        # === UNIQUE BAR-BY-BAR APHEX ARCHETYPES (Master 114-125 & 130-136) ===
        if bar == 83:     # Master 114: FRONT-LOADED descending pitch-rush right on Beat 1!
            pitch_rush(b0 + S16, 6, 70, 54, S32, 0.90, 108, 52)
        elif bar == 84:   # Master 115: FLAT-PITCH x4 E9x machine-gun retrigger mid-bar (no arp!)
            flat_retrig(b0 + 6 * S16, 4, 58, S64, 54, 114)
        elif bar == 85:   # Master 116: FLAT-PITCH x8 hyper-dense decrescendo burst on Beat 2!
            flat_retrig(b0 + 4 * S16, 8, 62, S64, 116, 46)
        elif bar == 86:   # Master 117: LAST-2-BEATS SEXTUPLET (六连音 160 ticks) ascending rush!
            tuplet_end(6, [52, 56, 60, 64, 68, 72], 48, 120)
        elif bar == 87:   # Master 118: FRONT-LOADED x4 flat-pitch rim/snare stutter on Beat 1!
            flat_retrig(b0 + S16, 4, 54, S64, 112, 62)
        elif bar == 88:   # Master 119: DOUBLE-STUTTER (x4 flat @ Beat 1.5 + x4 flat @ Beat 2.75)
            flat_retrig(b0 + 2 * S16, 4, 54, S64, 58, 108, with_idm=False)
            flat_retrig(b0 + 7 * S16, 4, 64, S64, 62, 118)
        elif bar == 89:   # Master 120: SPARSE BREATHING BAR + lightning x8 128th micro-zip on Beat 2.5!
            flat_retrig(b0 + 6 * S16, 8, 68, S128, 48, 122)
        elif bar == 90:   # Master 121: LAST-2-BEATS TRIPLET (三连音 320 ticks) heavy cross-punch + 6-tuplet shimmer!
            tuplet_end(3, [38, 58, 68], 102, 124, with_idm=False)
            tuplet_end(6, [60, 64, 68, 70, 72, 76], 46, 116, with_idm=True)
        elif bar == 91:   # Master 122: FRONT-LOADED ascending arpeggio on Beat 1!
            pitch_rush(b0 + S16, 6, 50, 68, S32, 0.88, 52, 114)
        elif bar == 92:   # Master 123: FLAT-PITCH x8 machine-gun crescendo across Beat 2.5->3!
            flat_retrig(b0 + 6 * S16, 8, 60, S64, 44, 124)
        elif bar == 93:   # Master 124: Call-and-response (x4 flat drukqs @ 1.5 -> x4 ping-pong idm @ 2.5)
            flat_retrig(b0 + 2 * S16, 4, 56, S64, 106, 56, with_idm=False)
            for k in range(4):
                idm.note_t(b0 + 6 * S16 + k * S64, 14, 66 + k * 3, 64 + k * 14)
        elif bar == 94:   # Master 125: LAST-2-BEATS SEXTUPLET (六连音) decrescendo cascade into Dropout!
            tuplet_end(6, [72, 68, 64, 58, 54, 48], 118, 42)
        elif bar == 99:   # Master 130 (Return!): FRONT-LOADED x4 flat-pitch snare smash on Beat 1.5!
            flat_retrig(b0 + 2 * S16, 4, 58, S64, 122, 72)
        elif bar == 100:  # Master 131: LAST-2-BEATS TRIPLET (三连音 320 ticks) bold 3-against-2 cross-rhythm!
            tuplet_end(3, [66, 58, 52], 118, 92)
        elif bar == 101:  # Master 132: HYPER-DENSE x8 flat-pitch crescendo on Beat 2.5!
            flat_retrig(b0 + 6 * S16, 8, 64, S64, 48, 126)
        elif bar == 102:  # Master 133: SPARSE BREATHING BAR + sudden x4 flat rim burst on Beat 3!
            flat_retrig(b0 + 8 * S16, 4, 56, S64, 66, 118)
        elif bar == 103:  # Master 134: FRONT-LOADED x8 flat-pitch decrescendo right on Beat 1.25!
            flat_retrig(b0 + S16, 8, 56, S128, 122, 46)
        elif bar == 104:  # Master 135: LAST-2-BEATS SEXTUPLET (六连音) octave-jumping Aphex bounce!
            tuplet_end(6, [56, 68, 56, 68, 60, 72], 62, 122)
        elif bar == 105:  # Master 136: PEAK VORDHOSBN CLIMAX (x4 flat @ 1.5 + x8 flat @ 2.5!)
            flat_retrig(b0 + 2 * S16, 4, 62, S64, 62, 114)
            flat_retrig(b0 + 6 * S16, 8, 66, S128, 52, 126)

    # --- 6B · LAYERED POLYPHONIC BUILD + DRUKQS CHARGE (Bars 75-90 = Master 106-121) ---
    for bar in range(75, 91):
        b0 = tk(bar)
        sub_note, str_voicing, furry_chord = plaza_harm(bar)

        # Layer 1 (Bars 75-90): TAISHAN punchy short Sub (leaves headroom for Drukqs kicks!) + Kit + FURRY
        sub.note_t(b0, BAR * 0.62, sub_note, 46)
        kit.note_t(b0, 45, 36, 82)
        kit.note_t(b0 + 4 * S16, 26, 42, 54)
        kit.note_t(b0 + 8 * S16, 26, 44, 50)
        for st, ci, vel in [(2, 1, 86), (5, 2, 92), (8, 3, 88), (11, 1, 78)]:
            furry.note_t(b0 + st * S16, S16 * 2 - 20, furry_chord[ci] + 12, vel)

        # Layer 2 (Bars 79-90): QIPAO Airy High Strings + REAL HULUSI
        if bar >= 79 and bar % 2 == 1:
            for idx, x in enumerate(str_voicing):
                strings.note_t(b0 + idx * 14, BAR * 1.8, nm(x), 52 + idx * 4)

        # Layer 3 (Bars 83-90 = Master 114-121): APHEX TWIN DRUKQS BREAKS ENTER FULL TILT!
        if bar >= 83:
            for st, semi, vel in [(0, 12, 86), (3, 19, 80), (6, 16, 84), (9, 24, 88)]:
                acid.note_t(b0 + st * S16, S16 * 2 - 24, sub_note + semi, vel)
            base_idx = (bar - 83) % 4
            k_pat = [B_MAJ_PENT[(base_idx + k) % len(B_MAJ_PENT)] for k in (0, 2, 4, 3, 5, 4)]
            for k, p in enumerate(k_pat):
                kawaii.note_t(b0 + k * 2 * S16, S16 * 2 - 14, p, 82 + (k % 2) * 10)
            # Master Bars 114-117 (83-86): intensity 1; Master Bars 118-121 (87-90): intensity 2!
            add_drukqs_bar(bar, intensity=(1 if bar < 87 else 2), rush_end=(bar in (84, 86, 88, 90)))

        # Layer 4 (Bars 87-90 = Master 118-121): Foundation Drum Machine locks under Drukqs!
        if bar >= 87:
            drums.note_t(b0, 48, 36, 102)
            drums.note_t(b0 + 4 * S16, 36, 38, 86)
            drums.note_t(b0 + 8 * S16, 32, 39, 82)
            if bar == 90:
                for k in range(6):
                    drums.note_t(b0 + 6 * S16 + k * S16, S16 - 10, 50 + k * 2, 74 + k * 8)

    call_tick("ph22", tk(79), cid="build-hulusi-ph22")
    call_tick("ph35", tk(85), cid="build-hulusi-ph35")
    clips.append({
        "id": "trans-tutti-inhale",
        "name": "Hulusi Reverse Inhale (Into Tutti)",
        "startTick": tk(90, 1),
        "assetId": "rev_inhale",
        "offset": 0,
        "duration": assets["rev_inhale"]["frames"] / ASSET_SR,
    })

    # --- 6C · GRAND PLAZA TUTTI: CHARGE (122-125) -> DROPOUT (126-128) -> FILL (129) -> RETURN (130-137) ---
    for bar in range(91, 107):
        b0 = tk(bar)
        sub_note, str_voicing, furry_chord = plaza_harm(bar)

        # Master Bars 126-128 (P2 Bars 95-97): COMPLETE DRUM DROPOUT (weightless suspension!)
        is_dropout = (95 <= bar <= 97)
        # Master Bar 129 (P2 Bar 98): EPIC APHEX FILL -> Explosive Return at Master Bar 130 (P2 Bar 99)!
        is_fill = (bar == 98)

        if is_dropout:
            # Zero drums / zero kit / zero drukqs / zero idm! Pure suspended musical halo!
            sub.note_t(b0, BAR * 0.70, sub_note, 32)
            for st, ci, vel in [(2, 1, 68), (8, 3, 66)]:
                furry.note_t(b0 + st * S16, S16 * 2 - 18, furry_chord[ci] + 12, vel)
            base_idx = (bar - 91) % 4
            for st, ki in [(0, 0), (4, 4), (8, 5)]:
                kawaii.note_t(b0 + st * S16, S16 * 2 - 12, B_MAJ_PENT[(base_idx + ki) % len(B_MAJ_PENT)], 84)
            if bar in (95, 97):
                for idx, x in enumerate(str_voicing):
                    strings.note_t(b0 + idx * 14, BAR * 1.9, nm(x), 56 + idx * 4)
            continue

        if is_fill:
            # Master Bar 129 (P2 Bar 98): Beat 1 clean breath -> Beat 2-3 accelerating pitch-climbing snare rush!
            for idx, x in enumerate(str_voicing):
                strings.note_t(b0 + idx * 14, BAR * 0.85, nm(x), 48)
            t_cur = float(tk(98, 2))
            step = float(S32)
            for k in range(12):
                p = 50 + k * 2
                v = int(38 + (k / 11.0) * 88)
                drukqs.note_t(int(round(t_cur)), 16, p, v)
                drums.note_t(int(round(t_cur)), 18, 50 + k, min(115, v))
                if k % 2 == 0:
                    idm.note_t(int(round(t_cur)), 14, 62 + k * 2, min(112, v))
                t_cur += step
                step = max(float(S64), step * 0.84)
            clips.append({
                "id": "fill-129-inhale",
                "name": "Hulusi Reverse Inhale (Bar 129 Fill -> 130 Return)",
                "startTick": tk(98, 1, 2),
                "assetId": "rev_inhale",
                "offset": 0.30,
                "duration": min(0.95, assets["rev_inhale"]["frames"] / ASSET_SR - 0.30),
            })
            continue

        # Active Tutti Bars: Master 122-125 (91-94) & Master 130-137 (99-106)!
        is_wind_down = (bar == 106)  # Master Bar 137: decelerating drum wind-down into clean Bar 138 cutoff!
        sub.note_t(b0, BAR * (0.55 if is_wind_down else 0.65), sub_note, 54)
        if bar == 99:
            # Master Bar 130 beat 1: Cinematic Boom + massive explosive return!
            drums.note_t(b0, 160, 35, 118)
        drums.note_t(b0, 50, 36, 110)
        kit.note_t(b0, 45, 36, 84)
        drums.note_t(b0 + 4 * S16, 38, 38, 94)
        kit.note_t(b0 + 4 * S16, 26, 42, 60)
        if not is_wind_down:
            drums.note_t(b0 + 8 * S16, 34, 39, 88)
            kit.note_t(b0 + 8 * S16, 26, 44, 56)
            drums.note_t(b0 + 10 * S16, 22, 46, 60)

        # Full Drukqs + IDM Micro-Perc layers!
        add_drukqs_bar(bar, intensity=2, rush_end=(bar in (92, 94, 100, 102, 104)), wind_down=is_wind_down)

        for st, ci, vel in [(2, 1, 88), (5, 2, 94), (8, 3, 90)]:
            if is_wind_down and st >= 8:
                continue
            furry.note_t(b0 + st * S16, S16 * 2 - 18, furry_chord[ci] + 12, vel)

        for st, semi, vel in [(0, 12, 88), (3, 19, 82), (6, 16, 86), (9, 24, 90)]:
            if is_wind_down and st >= 8:
                continue
            acid.note_t(b0 + st * S16, S16 * 2 - 22, sub_note + semi, vel)

        base_idx = (bar - 91) % 4
        for st, ki in [(0, 0), (2, 2), (4, 4), (6, 3), (8, 5), (10, 4)]:
            if is_wind_down and st >= 8:
                continue
            kawaii.note_t(b0 + st * S16, S16 * 2 - 12, B_MAJ_PENT[(base_idx + ki) % len(B_MAJ_PENT)], 86 + (st % 4) * 3)

        if bar % 2 == 1:
            for idx, x in enumerate(str_voicing):
                strings.note_t(b0 + idx * 14, BAR * 1.85, nm(x), 56 + idx * 4)

    call_tick("ph30", tk(91), cid="tutti-hulusi-ph30")
    call_tick("ph36", tk(95), cid="tutti-hulusi-ph36")  # Soars cleanly over Master 126-128 drum dropout!
    call_tick("ph12", tk(99), cid="tutti-hulusi-ph12")  # Master 130 explosive return!
    play_line("ph12", 99, minor=False, max_bars=3, vel=0.76)
    call_tick("ph24", tk(103), cid="tutti-hulusi-ph24")

    # =====================================================================
    # VII · FINAL BREATH & NON-MIDI ATONAL SINE-FM 'WUUUUU' CODA (Bars 107-114)
    # =====================================================================
    for idx, x in enumerate(["B4", "F#5", "D#6"]):
        strings.note_t(tk(107) + idx * 20, BAR * 3.6, nm(x), 48)
    sub.note_t(tk(107), BAR * 3.2, 35, 34)
    call_tick("ph04", tk(107, 2), cid="coda-final-breath")
    sine.note_t(tk(109, 2), PPQN, 83, 46)
    sine.note_t(tk(110, 1), PPQN, 90, 38)

    w_asset = assets["wuuuuu_coda"]
    clips.append({
        "id": "coda-wuuuuu",
        "name": "Wuuuuu Sine Coda (Non-MIDI)",
        "startTick": tk(111, 1),
        "assetId": "wuuuuu_coda",
        "offset": 0,
        "duration": w_asset["frames"] / ASSET_SR,
    })

    # =====================================================================
    # Automation: Tempo Ramps + Cavernous Boom Reverb + Full 114-Bar AV Stage Automation!
    # =====================================================================
    def lane(lid, track, device, address, label, lo, hi, pts, step=0.001, interp="linear"):
        return {
            "id": lid, "trackId": track, "device": device, "address": address, "label": label,
            "min": lo, "max": hi, "step": step, "scale": "linear", "mode": "read", "interpolation": interp,
            "points": [{"tick": int(round((b - 1) * BAR)), "value": float(max(0.0, min(1.0, v)))} for b, v in pts],
        }

    def bpm_n(b: float) -> float:
        return (b - 60.0) / 140.0

    automation = [
        lane("tempo", "master", "mixer", "bpm", "BPM", 60, 200,
             [(1, bpm_n(120)), (34, bpm_n(120)), (37, bpm_n(136)), (52.5, bpm_n(136)),
              (54, bpm_n(122)), (106.5, bpm_n(122)), (108, bpm_n(110)), (114, bpm_n(110))], 0.01),
        lane("drums-reverb-boom", "ap-drums", "mixer", "send.reverb", "Send Reverb", 0, 1,
             [(1, 0.05), (32.8, 0.05), (33.0, 0.58), (35.5, 0.50), (36.8, 0.06),
              (89.5, 0.06), (90.0, 0.36), (91.0, 0.08),
              (97.8, 0.06), (98.3, 0.48), (98.95, 0.42), (99.0, 0.04), (114, 0.04)]),
        lane("acid-cutoff", "ap-acid", "instrument", "/Acid_Line/Cutoff", "Cutoff", 80, 4000,
             [(1, 0.12), (39, 0.16), (45, 0.44), (51, 0.62), (53, 0.10),
              (59, 0.48), (62, 0.68), (71, 0.54), (83, 0.36), (91, 0.52), (106, 0.44)]),
        lane("plug-breath", "ap-eplug", "instrument", "/CyHulu_E-Plug_Lead/Breath", "Breath", 0, 1,
             [(1, 0.6), (29, 0.68), (37, 0.76), (45, 0.94), (51, 0.96), (53, 0.65), (99, 0.84), (107, 0.4)]),
        lane("drum-drive", "ap-drums", "instrument", "/Drill_Machine_Kit/Drive", "Drive", 0, 1,
             [(1, 0.25), (33, 0.55), (34.8, 0.85), (37, 0.35), (45, 0.52), (53, 0.20),
              (59, 0.38), (87, 0.28), (91, 0.36), (107, 0.15)]),
        lane("strings-tone", "ap-strings", "instrument", "/Lyric_Strings/Tone", "Tone", 0, 1,
             [(1, 0.36), (29, 0.46), (37, 0.44), (49, 0.58), (53, 0.42), (67, 0.58), (91, 0.62), (107, 0.38)]),
        lane("fm-crush", "ap-fm", "instrument", "/FM_Reply_Voice/Crush", "Crush", 0, 1,
             [(1, 0.06), (17, 0.34), (21, 0.12), (29, 0.08), (37, 0.28), (53, 0.10)]),
        lane("tape-hiss", "ap-tape", "instrument", "/Tape_Room_Bed/Hiss", "Hiss", 0, 1,
             [(1, 0.50), (5, 0.30), (33, 0.22), (35, 0.42), (37, 0.18), (55, 0.20), (111, 0.44), (114, 0.18)]),

        # === MASTER STAGE VISUAL AUTOMATION (12 worlds 0..11, cohesive shaders, personal-world relay & beat-locked cues!) ===
        lane("stage-world", "master", "stage", "world", "Stage · 场景 World", 0, 11, [
            (1, 3/11),       # Bar 1-20: kl-home (Alan practices at home -> OTS duet with AI -> manga-home split)
            (21, 5/11),      # Bar 21-32: park-plaza (growing confidence — 3-wave choir outdoors)
            # Bar 33-34: 咚×3 · 咚×6 beat-locked portal montage -> deep cyber-ocean!
            (33.0, 1/11),    # yunnan
            (33.333, 3/11),  # kl-home
            (33.667, 4/11),  # saikung-home
            (34.0, 5/11),    # park-plaza
            (34.333, 7/11),  # storm-ocean
            (34.667, 8/11),  # cyber-ocean
            # Act E (G# Minor Deep Cyber Space & Online Friends):
            (37, 8/11),      # cyber-ocean (high-contrast obsidian neon!)
            (45, 8/11),      # cyber-ocean (manga-cyber split)
            (49, 2/11),      # globe (transcontinental online friends!)
            # Act F (2-bar sunlit pivot):
            (53, 1/11),      # yunnan (bright sunlit bamboo pivot!)
            # Act VI-A (PERSONAL-WORLD RELAY — each soloist plays in their OWN world!):
            (55, 9/11),      # acg-room (Kawaii pastel pixel room!)
            (59, 8/11),      # cyber-ocean (Cyber deep neon!)
            (63, 10/11),     # furry-camp (Furry sunlit forest camp!)
            (67, 4/11),      # saikung-home (Qipao village house!)
            (69, 9/11),      # acg-room (Kawaii 2-bar!)
            (71, 8/11),      # cyber-ocean (Cyber 2-bar!)
            (73, 1/11),      # yunnan (Yunnan call-to-gather!)
            # Act VI-B/C (Converging from online -> OFFLINE PARK PLAZA MUSICKING!):
            (75, 2/11),      # globe (brief online convergence!)
            (77, 5/11),      # park-plaza (everyone meets offline in the sunlit Park Plaza!)
            # Act VII (Clean cutoff -> Full-circle return to Ink River Solo Boat!):
            (107, 0/11),     # river (serene solo boat finale!)
        ], 1, "step"),

        lane("stage-camera", "master", "stage", "camera", "Stage · 镜头 Camera", 0, 7, [
            (1, 0/7),        # hero (solo warm-up)
            (5, 6/7),        # duet-home (cinematic OTS shot-reverse-shot + arc dolly with AI!)
            (21, 7/7),       # orbit-360 (3-wave choir confidence!)
            (33, 2/7),       # fingering (咚·咚·咚)
            (34, 3/7),       # fisheye-rush (咚×6 + siuuuuu~)
            (37, 7/7),       # orbit-360 (deep cyber!)
            (45, 2/7),       # fingering (hybrid acoustic awakening!)
            (49, 5/7),       # globe-dive (online friends climax!)
            (53, 0/7),       # hero (2-bar pivot)
            # Relay spotlights:
            (55, 2/7),       # fingering (Kawaii)
            (59, 3/7),       # fisheye-rush (Cyber)
            (63, 1/7),       # orbit (Furry)
            (67, 0/7),       # hero (Fast 2-bar montage!)
            # Offline Park Plaza & Aphex Drukqs beat-locked camera cuts!
            (75, 5/7),       # globe-dive (online -> offline bridge)
            (77, 1/7),       # orbit (gathering in park plaza)
            (83, 3/7),       # fisheye-rush (Master 114: Drukqs charge!)
            (91, 7/7),       # orbit-360 (Tutti wave 1!)
            (95, 0/7),       # hero (Master 126-128: DRUM DROPOUT intimate focus on Alan!)
            (98, 3/7),       # fisheye-rush (Master 129: Epic Fill!)
            (99, 7/7),       # orbit-360 (Master 130: EXPLOSIVE RETURN 360°!)
            (103, 4/7),      # top-plaza (Overhead musicking circle!)
            (105, 7/7),      # orbit-360 (Final tutti swirl!)
            (107, 0/7),      # hero (Master 138: Clean cutoff -> solo boat bow & wave!)
        ], 1, "step"),

        lane("stage-variant", "master", "stage", "variant", "Stage · 角色 Variant", 0, 8, [
            (1, 0/8),        # alan
            (21, 0/8),       # alan (keeps Alan as hero in choir!)
            (33.0, 1/8), (33.333, 5/8), (33.667, 6/8),
            (34.0, 2/8), (34.333, 7/8), (34.667, 8/8),
            (37, 8/8),       # cyber
            (45, 0/8),       # alan (returns as real acoustic Hulusi breaks through!)
            (53, 1/8),       # yunnan
            # Personal-world Relay:
            (55, 6/8),       # acg (in acg-room!)
            (59, 8/8),       # cyber (in cyber-ocean!)
            (63, 7/8),       # furry (in furry-camp!)
            (67, 3/8),       # qipao (in saikung-home!)
            (69, 6/8),       # acg
            (71, 8/8),       # cyber
            (73, 1/8),       # yunnan
            (75, 0/8),       # alan (reunites with everyone offline in park-plaza!)
        ], 1, "step"),

        # Cohesive story-driven shaders: warm toon in real worlds, wireframe/glitch ONLY in cyber!
        lane("stage-shader", "master", "stage", "charShader", "Stage · 人物 Shader", 0, 6, [
            (1, 0/6),        # toon (real Alan at home & park)
            (34.0, 4/6),     # chromatic-glitch (portal rush)
            (35.0, 6/6),     # wireframe (deep cyber space)
            (45, 0/6),       # toon (real Alan breaks through cyber!)
            (59, 4/6),       # chromatic-glitch (Cyber soloist in cyber-ocean)
            (63, 0/6),       # toon (warm cohesive animation for Furry/Qipao/Yunnan/Park!)
            (71, 6/6),       # wireframe (Cyber 2-bar)
            (73, 0/6),       # toon (Park Plaza offline reunion — cohesive warm film look!)
            (107, 2/6),      # ink-outline (serene solo boat ink finale!)
        ], 1, "step"),

        lane("stage-post", "master", "stage", "postStyle", "Stage · 后期风格 Post", 0, 3, [
            (1, 0/3),        # toon (clean crisp 60fps real world!)
            (34, 3/3),       # cyber-glitch (portal & deep cyber!)
            (49, 0/3),       # toon
            (59, 3/3),       # cyber-glitch (Cyber relay!)
            (63, 0/3),       # toon (Furry / Qipao / Park Plaza!)
            (111, 1/3),      # dither-ink (Wuuuuu Coda dissolution)
        ], 1, "step"),

        lane("stage-guests", "master", "stage", "guests", "Stage · 群像 Guests", 0, 4, [
            (1, 0/4),        # none
            (5, 1/4),        # ai-duet (Alan + Hologram AI face-to-face!)
            (21, 2/4),       # plaza-build (growing confidence outdoors)
            (33, 0/4),       # none
            (37, 1/4),       # ai-duet
            (49, 4/4),       # remote-trio (online friends on globe!)
            (53, 0/4),       # none (clean solo spotlight in each character's own world!)
            (77, 2/4),       # plaza-build (friends arriving at park plaza!)
            (87, 3/4),       # plaza-full (ALL friends reunited offline!)
            (107, 0/4),      # none (solo boat finale)
        ], 1, "step"),

        lane("stage-split", "master", "stage", "split", "Stage · 漫画分屏 Split", 0, 2, [
            (1, 0/2), (13, 1/2), (21, 0/2), (45, 2/2), (49, 0/2),
        ], 1, "step"),

        lane("stage-distortion", "master", "stage", "distortion", "Stage · 鱼眼畸变 Distortion", -0.2, 0.85, [
            (1, 0.19), (21, 0.22), (33, 0.28), (34.8, 0.72), (36.8, 0.80), (37, 0.38),
            (45, 0.30), (53, 0.19), (59, 0.36), (63, 0.19), (83, 0.28), (95, 0.19),
            (98.5, 0.48), (99, 0.26), (107, 0.19),
        ], 0.01),

        lane("stage-chromatic", "master", "stage", "chromatic", "Stage · RGB色差 Chromatic", 0.0, 0.03, [
            (1, 0.0), (21, 0.04), (33, 0.25), (34.8, 0.82), (36.8, 0.90), (37, 0.38),
            (45, 0.42), (53, 0.0), (59, 0.38), (63, 0.0), (83, 0.14), (95, 0.0),
            (98.8, 0.50), (99, 0.12), (107, 0.0),
        ], 0.001),

        lane("stage-flash", "master", "stage", "invertFlash", "Stage · 闪白反相 Flash", 0.0, 1.0, [
            (1, 0.0), (36.2, 0.0), (36.85, 0.88), (37.15, 0.0),
            (98.6, 0.0), (98.95, 0.65), (99.18, 0.0), (114, 0.0),
        ], 0.01),
    ]

    tracks = [
        {"id": "ap-sine", "name": "机器聆听 · Sine Listening", "midi_channel": 1, "gain": 1.25, "pan": 0.0, "events": sine.build()},
        {"id": "ap-fm", "name": "MIDI 回应 · FM Reply", "midi_channel": 2, "gain": 1.30, "pan": 0.14, "events": fm.build()},
        {"id": "ap-echo", "name": "回声复制 · Note Echo", "midi_channel": 3, "gain": 0.96, "pan": 0.0, "events": echo.build()},
        {"id": "ap-kit", "name": "嘭恰恰数据鼓 · Ikeda Waltz Kit", "midi_channel": 10, "gain": 1.28, "pan": 0.0, "events": kit.build(),
         "annotation": {"rhythm_map": {"36": "嘭 Sine Boom", "37": "Processing Glitch", "38": "Data Beep", "42": "恰 Tick", "44": "恰 Tick 2", "46": "Noise Snap"}}},
        {"id": "ap-sub", "name": "正弦低音 · Sine Sub", "midi_channel": 4, "gain": 1.15, "pan": 0.0, "events": sub.build()},
        {"id": "ap-tape", "name": "磁带房间 · Tape Room", "midi_channel": 5, "gain": 0.85, "pan": 0.0, "events": tape.build()},
        {"id": "ap-hulusi", "kind": "audio", "name": "原声葫芦丝 · Siuuuuu & Wuuuuu", "midi_channel": 6, "gain": 0.68, "pan": -0.04,
         "events": [], "audioClips": clips},
        {"id": "ap-drums", "name": "鼓机 · Drill & Boom", "midi_channel": 11, "gain": 1.32, "pan": 0.0, "events": drums.build(),
         "annotation": {"rhythm_map": {"35": "Cinematic Boom (咚)", "36": "808 Kick", "38": "909 Snare", "39": "Clap", "40": "Cowbell/Rim", "42": "Closed Hat", "46": "Open Hat", "50": "Pitched Snare (roll)"}}},
        {"id": "ap-acid", "name": "赛博酸性 · Cyber Acid", "midi_channel": 7, "gain": 0.92, "pan": -0.48, "events": acid.build()},
        {"id": "ap-eplug", "name": "电子塞 · CyHulu E-Plug", "midi_channel": 8, "gain": 1.42, "pan": -0.08, "events": plug.build()},
        {"id": "ap-strings", "name": "旗袍水墨弦乐 · Airy Strings", "midi_channel": 9, "gain": 0.90, "pan": 0.0, "events": strings.build()},
        {"id": "ap-kawaii", "name": "卡哇伊八音盒晶片 · ACG Kawaii", "midi_channel": 12, "gain": 1.28, "pan": 0.52, "events": kawaii.build()},
        {"id": "ap-furry", "name": "福瑞弹跳拨弦 · Furry Bounce", "midi_channel": 13, "gain": 1.32, "pan": 0.28, "events": furry.build()},
        {"id": "ap-drukqs", "name": "Aphex 碎鼓引擎 · Drukqs Break", "midi_channel": 14, "gain": 1.36, "pan": 0.0, "events": drukqs.build(),
         "annotation": {"rhythm_map": {"36": "IDM Tight Kick", "38": "Dry Break Snare", "39": "Rim Snap", "42": "Micro Hat", "50": "Pitch-Retriggered Snare Rush (50-76)"}}},
        {"id": "ap-idm-perc", "name": "IDM 立体声微打击 · Tracker Perc", "midi_channel": 15, "gain": 1.24, "pan": 0.0, "events": idm.build()},
    ]
    for tr in tracks:
        tr.update({"mute": False, "solo": False})

    project = {
        "schema": "shallowgroove-midi-project-v2",
        "title": "II. 穿行与众乐 · Antiphony & Plaza Musicking",
        "timing": {"ppqn": PPQN, "end_tick": END_TICK, "default_tempo_us_per_quarter": TEMPO_US, "bpm": BPM},
        "global_events": [
            {"tick": 0, "order": 0, "kind": "meta", "type": 88, "data": [3, 2, 24, 8]},
            {"tick": 0, "order": 1, "kind": "meta", "type": 81, "data": [(TEMPO_US >> 16) & 255, (TEMPO_US >> 8) & 255, TEMPO_US & 255]},
        ],
        "audioAssets": assets,
        "tracks": tracks,
        "automation": automation,
    }

    rack = {
        "chains": {
            "0": [{"id": "ap-sine-eq", "kind": "eq", "values": {"Low Cut": 300, "High": 1.5}}],
            "1": [{"id": "ap-fm-eq", "kind": "eq", "values": {"Low Cut": 180, "Mid Frequency": 900, "Mid": -1.5, "High": 1.0}},
                  {"id": "ap-fm-comp", "kind": "compressor", "values": {"Threshold": -20, "Ratio": 2.5, "Attack": 6, "Release": 90}}],
            "2": [{"id": "ap-echo-eq", "kind": "eq", "values": {"Low Cut": 450, "High": -2.0}}],
            "3": [{"id": "ap-kit-eq", "kind": "eq", "values": {"Low Cut": 28, "Mid Frequency": 400, "Mid": -2.0, "High": 1.0}},
                  {"id": "ap-kit-comp", "kind": "compressor", "values": {"Threshold": -16, "Ratio": 3.0, "Attack": 2, "Release": 70}}],
            "4": [{"id": "ap-sub-eq", "kind": "eq", "values": {"Low Cut": 24, "High": -8.0}}],
            "5": [{"id": "ap-tape-eq", "kind": "eq", "values": {"Low Cut": 160}}],
            "6": [{"id": "ap-hulusi-eq", "kind": "eq", "values": {"Low Cut": 115, "Mid Frequency": 520, "Mid": -1.8, "High": 2.0}},
                  {"id": "ap-hulusi-comp", "kind": "compressor", "values": {"Threshold": -22, "Ratio": 2.2, "Attack": 15, "Release": 160}}],
            "7": [{"id": "ap-drums-eq", "kind": "eq", "values": {"Low Cut": 30, "Mid Frequency": 420, "Mid": -2.5, "High": 1.8}},
                  {"id": "ap-drums-comp", "kind": "compressor", "values": {"Threshold": -18, "Ratio": 3.5, "Attack": 4, "Release": 80, "Makeup": 2}}],
            "8": [{"id": "ap-acid-eq", "kind": "eq", "values": {"Low Cut": 80, "Mid Frequency": 340, "Mid": -2.2, "High": 1.4}}],
            "9": [{"id": "ap-plug-eq", "kind": "eq", "values": {"Low Cut": 220, "Mid Frequency": 820, "Mid": -1.0, "High": 1.8}},
                  {"id": "ap-plug-chorus", "kind": "chorus", "values": {"Rate": 0.35, "Depth": 2.0, "Mix": 0.22}}],
            "10": [{"id": "ap-strings-eq", "kind": "eq", "values": {"Low Cut": 280, "Mid Frequency": 480, "Mid": -2.5, "High": 1.4}},
                   {"id": "ap-strings-verb", "kind": "reverb", "values": {"Room": 0.84, "Damping": 0.42, "Pre-delay": 24, "Mix": 0.34}}],
            "11": [{"id": "ap-kawaii-eq", "kind": "eq", "values": {"Low Cut": 480, "High": 2.2}}],
            "12": [{"id": "ap-furry-eq", "kind": "eq", "values": {"Low Cut": 160, "Mid Frequency": 620, "Mid": 1.2, "High": -1.0}}],
            "13": [{"id": "ap-drukqs-eq", "kind": "eq", "values": {"Low Cut": 135, "Mid Frequency": 380, "Mid": -1.8, "High": 2.0}},
                   {"id": "ap-drukqs-comp", "kind": "compressor", "values": {"Threshold": -16, "Ratio": 3.5, "Attack": 3, "Release": 55, "Makeup": 1.5}}],
            "14": [{"id": "ap-idm-eq", "kind": "eq", "values": {"Low Cut": 340, "High": 2.2}}],
            "delay": [{"id": "return-delay", "kind": "delay", "values": {"Sync": 1, "Division": 2, "Feedback": 0.36, "Mix": 1.0}}],
            "reverb": [{"id": "return-reverb", "kind": "reverb", "values": {"Room": 0.52, "Damping": 0.52, "Pre-delay": 10, "Mix": 1.0}}],
            "master": [
                {"id": "master-eq", "kind": "eq", "values": {"Low Cut": 28, "Mid Frequency": 320, "Mid": -1.2, "High": 1.4}},
                {"id": "master-comp", "kind": "compressor", "values": {"Threshold": -14, "Ratio": 2.4, "Attack": 18, "Release": 110, "Makeup": 1.5}},
            ],
        },
        "sends": [
            {"delay": 0.20, "reverb": 0.10},
            {"delay": 0.10, "reverb": 0.10},
            {"delay": 0.28, "reverb": 0.20},
            {"delay": 0.00, "reverb": 0.05},
            {"delay": 0.00, "reverb": 0.00},
            {"delay": 0.00, "reverb": 0.00},
            {"delay": 0.08, "reverb": 0.16},
            {"delay": 0.00, "reverb": 0.05},
            {"delay": 0.10, "reverb": 0.06},
            {"delay": 0.22, "reverb": 0.16},
            {"delay": 0.00, "reverb": 0.12},
            {"delay": 0.24, "reverb": 0.14},
            {"delay": 0.06, "reverb": 0.10},
            {"delay": 0.04, "reverb": 0.05},
            {"delay": 0.12, "reverb": 0.08},
        ],
        "buses": {"delay": {"level": 0.48, "muted": False}, "reverb": {"level": 0.58, "muted": False}, "master": {"level": 0.95, "muted": False}},
    }

    desc = {
        "project_id": "PlazaArchipelagos",
        "locale_fallback": "zh-CN",
        "tracks": [
            {"track_id": "ap-sine", "title": {"zh-CN": "机器聆听", "en": "Sine Listening"}, "summary": {"zh-CN": "在原声每个音后 45ms 用正弦点记录。", "en": "Sine dots registering each Hulusi note."}},
            {"track_id": "ap-fm", "title": {"zh-CN": "MIDI 回应", "en": "FM Reply"}, "summary": {"zh-CN": "由原声扒谱量化而来的 FM 数字回应。", "en": "FM answer from transcribed Hulusi phrases."}},
            {"track_id": "ap-echo", "title": {"zh-CN": "回声复制", "en": "Note Echo"}, "summary": {"zh-CN": "MIDI Note Echo 复制与空间散射。", "en": "Note-echo copies scattered in stereo."}},
            {"track_id": "ap-kit", "title": {"zh-CN": "嘭恰恰数据鼓", "en": "Ikeda Waltz Kit"}, "summary": {"zh-CN": "3/4 广场华尔兹的数据化骨架。", "en": "3/4 oom-pah-pah rendered as data."}},
            {"track_id": "ap-sub", "title": {"zh-CN": "正弦低音", "en": "Sine Sub"}, "summary": {"zh-CN": "泰山/广场低音基座。", "en": "Pure sine sub."}},
            {"track_id": "ap-tape", "title": {"zh-CN": "磁带房间", "en": "Tape Room"}, "summary": {"zh-CN": "磁带底噪、稀疏爆裂与房间空气。", "en": "Tape hiss, crackle and room air."}},
            {"track_id": "ap-hulusi", "title": {"zh-CN": "原声葫芦丝 · Siuuuuu & Wuuuuu", "en": "Real Hulusi, Siuuuuu & Wuuuuu"}, "summary": {"zh-CN": "真实葫芦丝乐句、高位俯冲 Siuuuuu~ 穿越、广场大合奏领奏与非调式 Wuuuuu 尾声。", "en": "Real Hulusi lead, siuuuuu dive, plaza musicking lead, and non-MIDI wuuuuu coda."}},
            {"track_id": "ap-drums", "title": {"zh-CN": "鼓机与转场大鼓", "en": "Drill & Cinematic Boom"}, "summary": {"zh-CN": "Bar 33-34 电影级 咚咚咚·咚×6 重击 + 赛博与广场鼓机。", "en": "Cinematic booms + airy Aphex & plaza drum machine."}},
            {"track_id": "ap-acid", "title": {"zh-CN": "赛博酸性贝斯", "en": "Cyber Acid Line"}, "summary": {"zh-CN": "赛博角色专属：B 小调赛博段 & 广场左侧 B 大调电子对位。", "en": "Cyber character signature 303 acid voice."}},
            {"track_id": "ap-eplug", "title": {"zh-CN": "电子塞 · CyHulu", "en": "CyHulu E-Plug"}, "summary": {"zh-CN": "将原声动机转为 B 自然小调演奏，广场大合奏回归 B 大调托举。", "en": "Transforms Hulusi motifs into B Minor, then returns to B Major."}},
            {"track_id": "ap-strings", "title": {"zh-CN": "旗袍水墨弦乐", "en": "Qipao Airy Strings"}, "summary": {"zh-CN": "旗袍角色专属：高把位东方抒情透明弦乐。", "en": "Qipao character signature high-register airy strings."}},
            {"track_id": "ap-kawaii", "title": {"zh-CN": "卡哇伊八音盒晶片", "en": "ACG Kawaii Chip Bell"}, "summary": {"zh-CN": "ACG 卡哇伊角色专属：25% 晶片方波 + 闪亮八音盒高频星光（偏右）。", "en": "ACG Kawaii character voice: 8-bit pulse + music-box sparkle (right lane)."}},
            {"track_id": "ap-furry", "title": {"zh-CN": "福瑞弹跳拨弦", "en": "Furry Bounce Pluck"}, "summary": {"zh-CN": "福瑞角色专属：Q弹共振玩具合成器切分律动（中低频微右）。", "en": "Furry character voice: bouncy resonant toy-synth pluck."}},
            {"track_id": "ap-drukqs", "title": {"zh-CN": "Aphex 碎鼓引擎", "en": "Drukqs Break Kit"}, "summary": {"zh-CN": "总工程 114-125 & 130-137 小节 Aphex Twin (Drukqs) 逐击变调军鼓冲刺与力度斜坡碎鼓。", "en": "Aphex Twin Drukqs-style pitch-retriggered snare rushes and velocity ramps."}},
            {"track_id": "ap-idm-perc", "title": {"zh-CN": "IDM 立体声微打击", "en": "IDM Micro Perc"}, "summary": {"zh-CN": "Tracker 风格左右声像电路弯折与木/金属微颗粒，与主碎鼓交错对话。", "en": "Tracker ping-pong stereo circuit-bent micro-percussion."}},
        ],
    }

    OUT_PROJECT.write_text(json.dumps(project, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    OUT_RACK.write_text(json.dumps(rack, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    OUT_DESC.write_text(json.dumps(desc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PROJECT.name}: {len(tracks)} tracks, {len(clips)} audio clips (incl. siuuuuu_dive + wuuuuu_coda), {len(automation)} automation lanes.")


if __name__ == "__main__":
    build()
