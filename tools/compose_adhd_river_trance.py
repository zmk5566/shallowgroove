#!/usr/bin/env python3
"""
Compose v8 (Complete Cohesive Master · 1:43): `AdhdRiverTrance` — 《河边高速重复 · v8 醒来展开×氛围Rhodes×电子假肢版》

Complete emotional arc rooted in *By This River*'s micro-tuned universe (+24.7c locked):
  1. 0:00.0–0:20.3 (Bars 1..8, 4/4 x 4 + 2/4 x 4 = 6 smooth bars @ 71.0 BPM — exact 1:2 of 142 BPM!):
     - Chill, melancholic "wake up & reflection" prelude on our warm Vintage Suitcase Rhodes
       (`sniff-cluster-keys.dsp`), ZERO *By This River* chord giveaway:
       `Cm9 -> Abmaj9(#11) -> Fm11 -> Dbmaj9 -> Cm11 -> Bbm9 -> Am7b5 -> Abmaj9(#11)`.
  2. 0:20.3–0:27.0 (Bars 9..12, 4 FULL BARS @ 142.0 BPM — EXACT 1:2 Developed Wake-Up Motif!):
     - Direction A+B fusion: expands the beloved 0:20.3 waking-up Rhodes groove into 4 full developed bars:
       Bar 9 (`Eb(add9)/G` motif statement + flowing bass + awake right-hand question) ->
       Bar 10 (`Fsus4(add9) -> Fm9` melodic answer + inner whisper voice) ->
       Bar 11 (`Cm11 -> Abmaj9#11` urgent double-time callback + rising high motif + warm edge + servo chatter) ->
       Bar 12 (`D7sus4(b9) -> D7alt` asymmetric `3+3+3+3+4` pre-limp cross-accents launching onto 13/16!).
  3. 0:27.0–0:41.3 (Bars 13..27 — Bionic-Limping Gallop `13/16->5/16` @ `142->182 BPM` with unbroken bass/Rhodes
     energy handoff + Living Cliff `"Who owns time?"`).
  4. 0:41.3–1:06.1 (Bars 28..45 — Earned 174 BPM Touhou x River Climax -> Deerhoof 5/8+7/8 -> Peak).
  5. 1:06.1–1:42.8 (Bars 46..67 — HAL-9000 Mid-Cut -> Subtle Electrostatic Catches -> 8-Bar Reprise ->
     Tightness-B Ventricular Fibrillation `4->2->1->1/2` -> Instant CRT Power-Off Snap & A4 Ring ->
     STFT + Granular Cloud Spectral-Morphed `"My time..."` Dissolution Coda).

Run with: /opt/anaconda3/bin/python3 tools/compose_adhd_river_trance.py
"""
from __future__ import annotations

import base64
from collections import defaultdict
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import tempfile

import numpy as np
import soundfile as sf
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, istft, resample_poly, sosfiltfilt, stft

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(os.getenv("RIVER_SOURCES", str(Path.home() / "Desktop/无聊的4:4拍")))
CHUANXING = SOURCE / "穿行/制作"
KIT_DIR = CHUANXING / "kit"
SINGER_FLAC = CHUANXING / "cuts/singer.flac"
BANK = ROOT / "patches/adhd-river-trance"

NAME = "AdhdRiverTrance"
TITLE = "4／4"
PPQN = 1920
STEP = PPQN // 4  # 480 ticks = 16th note
SR = 24000
TOTAL_BARS = 71

IDS = (
    "daisy-tract",    # 0: Daisy-Chain Vocal Tract (soaring ZUN lead / Satomi / HAL dying voice)
    "sniff-keys",     # 1: Nimble Nord Stage Electric Piano <-> Biased Diode Fuzz
    "touhou-pad",     # 2: Touhou / FX战士 emotional build-up & pumping brass/string wall
    "river-keys",     # 3: By This River ghost felt electric piano (+24.7c, hidden until 0:22.3!)
    "rubber-bass",    # 4: Thundercat/funk -> bionic-gallop -> Touhou driving bass
    "drukqs-kit",     # 5: Prosthetic hydraulic ratchets, Drukqs 5-stroke rushes, Deerhoof toms/china
    "micro-glitch",   # 6: Electronic prosthetic servo clicks, piezo chirps, dying battery clock
    "jd-kit-audio",   # 7: Real 25-sample acoustic JD Beck kit (NOT TiGHT pocket, flesh leg, climax & fills)
    "eno-vox-audio",  # 8: Subtle breath -> morphed cliff -> climax choir -> STFT-morphed "My time..." coda
    "river-audio",    # 9: Living air sucks, hidden reversed mirage, subtle electrostatic catches, CRT death, coda
    "yao-audio",      # 10: Real Yao Dajuin human-syllable breaths, gallop chants & circular laugh
)
VOICE, CLUSTER, PAD, RIVER, BASS, KIT, CHIP, JDKIT, ENOVOX, TAPE, YAO = range(11)
CHANNELS = (1, 2, 3, 4, 5, 10, 6, 7, 8, 9, 11)
PATCHES = (
    "daisy-chain-tract",
    "sniff-cluster-keys",
    "trance-swell-pad",
    "river-phantom-keys",
    "adhd-rubber-bass",
    "deerhoof-drukqs-kit",
    "micro-glitch-perc",
)
TRIMS = (4.6, 5.2, 4.4, 4.8, 4.6, 3.6, 4.2)

MOTIF = (82, 81, 77, 74, 77, 70, 72, 74)
DESCENT = (53, 51, 50, 48, 46, 45, 43)


# ==============================================================================
# 1. METER & TEMPO MAP (~98.3s arranged, ~99.5s exported = 01:39.5)
# ==============================================================================
def meter(bar: int) -> tuple[int, int]:
    if 1 <= bar <= 4:
        return (4, 4)    # Section 1A: Chill Melancholic Wake-Up @ 71.0 BPM (Cm9 -> Abmaj9#11 -> Fm11 -> Dbmaj9)
    if 5 <= bar <= 8:
        return (2, 4)    # Section 1B: Descending Melancholic Reflection @ 71.0 BPM (Cm11 -> Bbm9 -> Am7b5 -> Abmaj9#11)
    if 9 <= bar <= 16:
        return (4, 4)    # Section 1C: EXACT 1:2 Wake-Up Ignition Bridge @ 142.0 BPM (Eb(add9)/G -> Fsus4(add9))
    # SECTION 2: BIONIC-LIMPING GALLOP BUILD-UP (Bars 11..24)
    if 17 <= bar <= 20:
        return (13, 16)  # 3+3+3+4
    if 21 <= bar <= 24:
        return (11, 16)  # 3+3+2+3
    if 25 <= bar <= 26:
        return (9, 16)   # 3+2+2+2
    if 27 <= bar <= 28:
        return (7, 16)   # 3+2+2
    if 29 <= bar <= 30:
        return (5, 16)   # 3+2
    if bar == 31:
        return (4, 4)    # Living Cliff ("Who owns time?")
    if 32 <= bar <= 39:
        return (4, 4)    # Section 3A: Earned 174 BPM Touhou x River Climax Drop
    if 40 <= bar <= 43:
        return (5 if bar % 2 == 0 else 7, 8)  # Section 3B: Deerhoof 5/8 + 7/8
    if 44 <= bar <= 49:
        return (4, 4)    # Section 3C: High-Octave Twin-Harmony Peak (0:54)
    # SECTION 4: HAL MID-CUT -> 8-BAR REPRISE -> 4-2-1-1/2 VENTRICULAR FIBRILLATION -> CRT DEATH!
    if 50 <= bar <= 51:
        return (3, 4)    # Wave 0: HAL-9000 interrupted halfway (~2.9s)
    if 52 <= bar <= 59:
        return (4, 4)    # Defib Reprise #1: 8 bars @ 174 BPM
    if bar == 60:
        return (4, 4)    # Fib 4 beats HAL
    if bar == 61:
        return (4, 4)    # Fib 4 beats PEAK
    if bar == 62:
        return (2, 4)    # Fib 2 beats HAL
    if bar == 63:
        return (2, 4)    # Fib 2 beats PEAK
    if bar == 64:
        return (1, 4)    # Fib 1 beat HAL
    if bar == 65:
        return (1, 4)    # Fib 1 beat PEAK
    if bar == 66:
        return (1, 8)    # Fib 1/2 beat HAL (A2 gasp, ZERO fart!)
    if bar == 67:
        return (1, 8)    # Fib 1/2 beat FINAL SCREAM -> CRT SNAP DEAD!
    return (4, 4)        # Section 5 (62..65): CRT death ring -> room breath -> Morphed Coda


def bar_steps(bar: int) -> int:
    n, d = meter(bar)
    return n * 16 // d


START: dict[int, int] = {1: 0}
for _b in range(1, TOTAL_BARS + 1):
    START[_b + 1] = START[_b] + bar_steps(_b) * STEP
END = START[TOTAL_BARS + 1]


def at(bar: int, step: float = 0.0) -> int:
    return START[bar] + round(step * STEP)


# Tempo Map: Chill 71.0 BPM -> EXACT 1:2 142.0 BPM -> 142->182 Bionic Gallop -> Climax -> Fibrillation!
TEMPO: dict[int, float] = {0: 71.0}
for _bar, _before, _after in [
    (9,   71.0, 142.0),  # EXACT 1:2 Wake-Up Ignition launch from chill Rhodes into 142 BPM!
    (17, 142.0, 142.0),  # Seamless lock into 142 -> 182 BPM Bionic-Limping Gallop accelerando!
    (31, 182.0, 168.0),  # End of accelerando -> Living Cliff
    (32, 168.0, 174.0),  # Living Cliff -> Earned Climax Drop!
    (40, 174.0, 130.5),  # Climax -> Deerhoof 5/8+7/8
    (44, 130.5, 174.0),  # Deerhoof -> 0:54 Twin-Harmony Peak
    (50, 174.0, 134.8),  # Peak -> Wave 0 HAL (2 bars: 134.8 -> 112 BPM)
    (52, 112.0, 174.0),  # ⚡ 220ms subtle electrostatic catch -> 8-bar Reprise @ 174 BPM!
    (60, 174.0, 110.0),  # Fib 4 beats HAL (110 -> 96 BPM)
    (61,  96.0, 174.0),  # ⚡ 145ms catch -> 4 beats PEAK
    (62, 174.0,  96.0),  # Fib 2 beats HAL (96 -> 86 BPM)
    (63,  86.0, 174.0),  # ⚡ 145ms catch -> 2 beats PEAK
    (64, 174.0,  86.0),  # Fib 1 beat HAL (86 -> 80 BPM)
    (65,  80.0, 174.0),  # ⚡ 90ms catch -> 1 beat PEAK
    (66, 174.0,  80.0),  # Fib 1/2 beat HAL (80 BPM floor — ZERO fart!)
    (67,  80.0, 174.0),  # ⚡ 90ms catch -> 1/2 beat SCREAM -> CRT SNAP DEAD!
    (68, 174.0,  67.4),  # Instant CRT Power-Off Death -> Morphed River Coda
]:
    TEMPO[at(_bar) - 1] = _before
    TEMPO[at(_bar)] = _after


def bpm_at(t: int) -> float:
    pts = sorted(TEMPO.items())
    if t <= pts[0][0]:
        return pts[0][1]
    for idx in range(len(pts) - 1):
        t0, b0 = pts[idx]
        t1, b1 = pts[idx + 1]
        if t0 <= t <= t1:
            if t1 == t0:
                return b1
            return b0 + (b1 - b0) * (t - t0) / (t1 - t0)
    return pts[-1][1]


def tick_to_sec(tick: int) -> float:
    pts = sorted(TEMPO.items())
    sec = 0.0
    for idx, (t0, b0) in enumerate(pts):
        if tick <= t0:
            return sec
        t1 = pts[idx + 1][0] if idx + 1 < len(pts) else END
        b1 = pts[idx + 1][1] if idx + 1 < len(pts) else b0
        seg_end = min(tick, t1)
        dt = seg_end - t0
        if dt > 0:
            slope = (b1 - b0) / (t1 - t0) if t1 > t0 else 0.0
            if abs(slope) < 1e-12:
                sec += dt * 60.0 / (PPQN * b0)
            else:
                sec += 60.0 * math.log1p(slope * dt / b0) / (PPQN * slope)
        if tick <= t1:
            return sec
    return sec


# LIVING BREAKS (Dry groove drops out sharply, while delay throws / reverb halo / reverse air STAY ALIVE!)
DRY_BREAKS: list[tuple[int, int]] = [
    (at(41, 10.0), at(41, 12.0)), # Deerhoof 7/8 living delay-ping break
    (at(43, 8.0),  at(43, 10.0)), # Deerhoof pre-launch suction break
    (at(47, 8.0),  at(47, 12.0)), # Peak Bar 41 reverse-suction fake-out
    (at(57, 8.0),  at(57, 12.0)), # Defib Reprise #1 Bar 51 living fake-out!
    (at(68, 0.0),  at(68, 4.5)),  # CRT Death Ring & room-air breath into Morphed Coda
]


def meta_events() -> list[dict]:
    ev = []
    for b in range(1, TOTAL_BARS + 1):
        if b == 1 or meter(b) != meter(b - 1):
            n, d = meter(b)
            ev.append((at(b), 88, [n, int(math.log2(d)), 24, 8]))
        if (
            at(b) in TEMPO
            or (17 < b <= 30)
            or b in (50, 51, 60, 62, 64, 66)
        ):
            us = round(60e6 / bpm_at(at(b)))
            ev.append((at(b), 81, list(us.to_bytes(3, "big"))))
    return [
        dict(tick=t, order=i, kind="meta", type=k, data=data)
        for i, (t, k, data) in enumerate(ev)
    ]


# ==============================================================================
# 2. REAL AUDIO ASSETS + STFT MORPHING + SUBTLE ELECTROSTATIC & CRT SOUND DESIGN
# ==============================================================================
def taper(x: np.ndarray, fade_ms: float = 5.0) -> np.ndarray:
    y = x.copy()
    k = max(2, min(len(y) // 3, round(SR * fade_ms / 1000.0)))
    c = np.sin(np.linspace(0.0, math.pi / 2.0, k))[:, None] ** 2
    y[:k] *= c
    y[-k:] *= c[::-1]
    return y


def to_stereo_24k(x: np.ndarray, orig_sr: int) -> np.ndarray:
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    elif x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    x = x.astype(np.float32)
    if orig_sr == 48000:
        return resample_poly(x, 1, 2, axis=0).astype(np.float32)
    if orig_sr == 44100:
        return resample_poly(x, 80, 147, axis=0).astype(np.float32)
    if orig_sr == SR:
        return x
    g = math.gcd(SR, orig_sr)
    return resample_poly(x, SR // g, orig_sr // g, axis=0).astype(np.float32)


def pack_asset(label: str, x: np.ndarray, target_peak: float = 0.86, fade_ms: float = 4.0, center_low: bool = True) -> dict:
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    y = x.astype(np.float64)
    if len(y) > 64:
        hp = butter(2, 26.0, fs=SR, btype="highpass", output="sos")
        y = sosfiltfilt(hp, y, axis=0)
        if center_low:
            mid = y.mean(axis=1, keepdims=True)
            side = (y[:, 0] - y[:, 1]) * 0.5
            side_hp = sosfiltfilt(butter(4, 125.0, fs=SR, btype="highpass", output="sos"), side)
            y = mid + side_hp[:, None] * np.array([[1.0, -1.0]])
    y = taper(y, fade_ms)
    pk = float(np.abs(y).max())
    if pk > 1e-6:
        y = y * (target_peak / pk)
    pcm = np.clip(np.rint(y * 32767.0), -32768, 32767).astype("<i2")
    return dict(
        name=label,
        sampleRate=SR,
        channels=2,
        frames=len(pcm),
        pcm=base64.b64encode(pcm.tobytes()).decode("ascii"),
    )


def decode_mp3(filename: str, rate: int, tmp: Path) -> np.ndarray:
    path = tmp / (re.sub(r"[^a-zA-Z0-9]", "_", filename[:12]) + ".f32")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-i", str(SOURCE / filename),
         "-map", "0:a:0", "-ac", "2", "-ar", str(rate), "-f", "f32le", str(path)],
        check=True,
    )
    return np.fromfile(path, dtype="<f4").reshape(-1, 2)


def pitch_shift_24k(stereo: np.ndarray, semitones: float) -> np.ndarray:
    if abs(semitones) < 1e-4:
        return stereo.copy()
    ratio = 2.0 ** (semitones / 12.0)
    idx = np.arange(0, len(stereo) - 1, ratio)
    L = np.interp(idx, np.arange(len(stereo)), stereo[:, 0])
    R = np.interp(idx, np.arange(len(stereo)), stereo[:, 1])
    return np.stack([L, R], axis=1).astype(np.float32)


def load_jd_kit() -> dict[str, list[np.ndarray]]:
    groups: dict[str, list[np.ndarray]] = {}
    for prefix, count in [("kick", 3), ("snare", 4), ("ghost", 4), ("rim", 3), ("hat", 5), ("open", 3), ("ride", 3)]:
        arr = []
        for i in range(1, count + 1):
            w, sr = sf.read(KIT_DIR / f"{prefix}{i}.wav", dtype="float32", always_2d=True)
            arr.append(to_stereo_24k(w, sr))
        groups[prefix] = arr
    return groups


def render_kit_pattern(
    kit: dict[str, list[np.ndarray]],
    bpm: float,
    steps: int,
    hits: list[tuple[float, str, float, float, float]],
    tail_sec: float = 0.20,
    rng_seed: int = 101,
) -> np.ndarray:
    rng = random.Random(rng_seed)
    step_sec = 60.0 / bpm / 4.0
    total_sec = steps * step_sec + tail_sec
    buf = np.zeros((int(round(total_sec * SR)) + 64, 2), dtype=np.float64)
    rr = defaultdict(int)
    for st, kind, g, pan, micro_ms in hits:
        t_sec = max(0.0, st * step_sec + micro_ms * 0.001)
        idx = int(round(t_sec * SR))
        samples = kit[kind]
        choice = samples[(rr[kind] + rng.randint(0, 1)) % len(samples)]
        rr[kind] += 1
        end = min(len(buf), idx + len(choice))
        seg = choice[: end - idx]
        ang = (max(-1.0, min(1.0, pan)) + 1.0) * math.pi / 4.0
        buf[idx:end, 0] += seg[:, 0] * g * math.cos(ang) * 1.414
        buf[idx:end, 1] += seg[:, 1] * g * math.sin(ang) * 1.414
    return np.tanh(buf * 1.12) * 0.92


def render_kit_at_ticks(
    kit: dict[str, list[np.ndarray]],
    tick_hits: list[tuple[int, str, float, float, float]],
    start_tick: int,
    end_tick: int,
    tail_sec: float = 0.22,
    rng_seed: int = 202,
) -> np.ndarray:
    rng = random.Random(rng_seed)
    t0 = tick_to_sec(start_tick)
    total_sec = (tick_to_sec(end_tick) - t0) + tail_sec
    buf = np.zeros((int(round(total_sec * SR)) + 64, 2), dtype=np.float64)
    rr = defaultdict(int)
    for tk, kind, g, pan, micro_ms in tick_hits:
        t_sec = max(0.0, (tick_to_sec(tk) - t0) + micro_ms * 0.001)
        idx = int(round(t_sec * SR))
        if idx >= len(buf):
            continue
        samples = kit[kind]
        choice = samples[(rr[kind] + rng.randint(0, 1)) % len(samples)]
        rr[kind] += 1
        end = min(len(buf), idx + len(choice))
        seg = choice[: end - idx]
        ang = (max(-1.0, min(1.0, pan)) + 1.0) * math.pi / 4.0
        buf[idx:end, 0] += seg[:, 0] * g * math.cos(ang) * 1.414
        buf[idx:end, 1] += seg[:, 1] * g * math.sin(ang) * 1.414
    return np.tanh(buf * 1.12) * 0.92


def load_eno_vocab() -> dict[str, np.ndarray]:
    vox, sr = sf.read(SINGER_FLAC, dtype="float32")
    if vox.ndim > 1:
        vox = vox.mean(axis=1)

    def get(a: float, b: float, steps: float = 0.0, g: float = 1.0) -> np.ndarray:
        y = vox[round(a * sr) : round(b * sr)].astype(np.float32)
        if abs(steps) > 1e-4:
            x = np.arange(0, len(y) - 1, 2.0 ** (steps / 12.0))
            y = np.interp(x, np.arange(len(y)), y).astype(np.float32)
        return y * g

    def blend(*slices: np.ndarray, f: float = 0.023) -> np.ndarray:
        y = slices[0]
        for z in slices[1:]:
            d = min(round(sr * f), len(y) // 2, len(z) // 2)
            mix = np.linspace(0.0, 1.0, d, dtype=np.float32)
            y = np.concatenate([y[:-d], y[-d:] * (1.0 - mix) + z[:d] * mix, z[d:]])
        return y

    m = get(116.08, 116.204, 0, 1.04)
    ai = get(37.413, 38.242)
    n = get(44.454, 44.79, 0, 1.16)
    z = get(60.89, 60.997, 0, 1.70)

    raw_words = {
        "ai":    ai,
        "sky":   get(40.18, 40.91),
        "rise":  blend(get(33.662, 33.796), ai, z),
        "who_short":  blend(get(60.192, 60.305, 0, 2.5), get(57.67, 57.94, -0.32)),
        "owns_short": blend(get(62.444, 62.66, -0.64, 1.10), n[:4200], z),
        "time_short": blend(get(128.86, 129.20), get(130.14, 130.38), f=0.032),
        "my":   blend(m, ai, f=0.038),
        "time": get(128.83, 130.52),
    }

    out = {}
    for k, w in raw_words.items():
        y = to_stereo_24k(w, sr)
        out[k] = taper(y, min(10.0, len(y) / SR * 180.0))
    return out


def render_vocal_sequence(
    vocab: dict[str, np.ndarray],
    bpm: float,
    steps: int,
    events: list[tuple[float, str, float, float, float, float]],
    tail_sec: float = 0.22,
) -> np.ndarray:
    step_sec = 60.0 / bpm / 4.0
    total_sec = steps * step_sec + tail_sec
    buf = np.zeros((int(round(total_sec * SR)) + 64, 2), dtype=np.float64)
    for st, word, semi, max_steps, g, pan in events:
        w = pitch_shift_24k(vocab[word], semi)
        max_len = int(round(max_steps * step_sec * SR))
        if len(w) > max_len:
            w = w[:max_len]
        w = taper(w, min(12.0, len(w) / SR * 200.0))
        pk = float(np.abs(w).max())
        if pk > 1e-5:
            w = w / pk
        idx = int(round(st * step_sec * SR))
        end = min(len(buf), idx + len(w))
        seg = w[: end - idx]
        ang = (max(-1.0, min(1.0, pan)) + 1.0) * math.pi / 4.0
        buf[idx:end, 0] += seg[:, 0] * g * math.cos(ang) * 1.414
        buf[idx:end, 1] += seg[:, 1] * g * math.sin(ang) * 1.414
    return buf


def morph_mytime_to_river_cloud(vocab: dict[str, np.ndarray]) -> np.ndarray:
    my_v = vocab["my"][:, 0].astype(np.float64)
    ti_v = vocab["time"][:, 0].astype(np.float64)
    total_sec = 4.35
    N = int(round(total_sec * SR))
    voice = np.zeros(N, dtype=np.float64)
    voice[: min(len(my_v), int(0.88 * SR))] = my_v[: min(len(my_v), int(0.88 * SR))] * 0.85
    t0 = int(1.08 * SR)
    ti_ext = np.concatenate([ti_v, ti_v[-int(0.55 * SR):][::-1] * 0.72, ti_v[-int(0.55 * SR):] * 0.45])
    ti_end = min(N, t0 + len(ti_ext))
    voice[t0:ti_end] += ti_ext[: ti_end - t0]
    pk = float(np.abs(voice).max())
    if pk > 1e-6:
        voice /= pk

    t_arr = np.arange(N, dtype=np.float64) / SR
    tune_ratio = 2.0 ** (0.247 / 12.0)
    chord_midi = [46, 51, 55, 57, 62, 69, 74]
    rng = np.random.default_rng(777)
    noise_l = sosfiltfilt(butter(2, [320, 4800], fs=SR, btype="bandpass", output="sos"), rng.standard_normal(N)) * 0.14
    noise_r = sosfiltfilt(butter(2, [320, 4800], fs=SR, btype="bandpass", output="sos"), rng.standard_normal(N)) * 0.14
    car_l, car_r = noise_l.copy(), noise_r.copy()
    for idx, m in enumerate(chord_midi):
        f0 = 440.0 * (2.0 ** ((m - 69) / 12.0)) * tune_ratio
        wob = 0.0022 * np.sin(2.0 * math.pi * (0.23 + idx * 0.07) * t_arr)
        ph_l = 2.0 * math.pi * np.cumsum((f0 * (1.0 + wob)) / SR)
        ph_r = 2.0 * math.pi * np.cumsum((f0 * (1.0 - wob * 1.15)) / SR)
        wt = 0.24 / (1.0 + idx * 0.22)
        car_l += (np.sin(ph_l) + 0.45 * np.sin(2.0 * ph_l) + 0.22 * np.sin(3.0 * ph_l) + 0.10 * np.sin(5.0 * ph_l)) * wt
        car_r += (np.sin(ph_r) + 0.45 * np.sin(2.0 * ph_r) + 0.22 * np.sin(3.0 * ph_r) + 0.10 * np.sin(5.0 * ph_r)) * wt
    car_l, car_r = np.tanh(car_l * 1.4), np.tanh(car_r * 1.4)

    nperseg, noverlap = 1024, 768
    _, t_stft, Zv = stft(voice, fs=SR, nperseg=nperseg, noverlap=noverlap)
    _, _, Zcl = stft(car_l, fs=SR, nperseg=nperseg, noverlap=noverlap)
    _, _, Zcr = stft(car_r, fs=SR, nperseg=nperseg, noverlap=noverlap)

    env_v = uniform_filter1d(np.abs(Zv), size=9, axis=0)
    alpha = 0.26 + 0.72 * (np.clip((t_stft - 0.35) / 2.35, 0.0, 1.0) ** 1.15)
    freeze_amt = np.clip((t_stft - 1.95) / 1.4, 0.0, 0.86)
    frozen_env = env_v.copy()
    for k in range(1, frozen_env.shape[1]):
        f = freeze_amt[k]
        frozen_env[:, k] = (1.0 - f) * env_v[:, k] + f * frozen_env[:, k - 1]

    voc_l = (Zcl / (uniform_filter1d(np.abs(Zcl), size=9, axis=0) + 1e-4)) * frozen_env * 1.35
    voc_r = (Zcr / (uniform_filter1d(np.abs(Zcr), size=9, axis=0) + 1e-4)) * frozen_env * 1.35
    Z_out_l = (1.0 - alpha[None, :]) * Zv + alpha[None, :] * voc_l
    Z_out_r = (1.0 - alpha[None, :]) * (Zv * np.exp(1j * 0.28 * alpha[None, :])) + alpha[None, :] * voc_r

    _, out_l = istft(Z_out_l, fs=SR, nperseg=nperseg, noverlap=noverlap)
    _, out_r = istft(Z_out_r, fs=SR, nperseg=nperseg, noverlap=noverlap)
    M = min(len(out_l), N)
    stereo = np.stack([out_l[:M], out_r[:M]], axis=1)
    fade_n = int(1.0 * SR)
    stereo[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)[:, None] ** 1.6
    return stereo


def morph_who_owns_cliff(vocab: dict[str, np.ndarray]) -> np.ndarray:
    dry = render_vocal_sequence(
        vocab, 168.0, 14,
        [
            (0.2, "who_short",  0.0, 4.0, 0.96, -0.14),
            (4.0, "owns_short", 0.0, 4.3, 1.00,  0.14),
            (8.0, "time_short", 0.0, 5.6, 1.00,  0.00),
        ],
        tail_sec=0.12,
    )
    N = len(dry)
    hi = pitch_shift_24k(dry.astype(np.float32), 12.0)
    hi_pad = np.zeros_like(dry)
    start_i = int(0.68 * SR)
    seg = hi[: min(len(hi), N - start_i)]
    if len(seg) > 32:
        bp = butter(2, [900, 5500], fs=SR, btype="bandpass", output="sos")
        seg = sosfiltfilt(bp, seg.astype(np.float64), axis=0)
        hi_pad[start_i : start_i + len(seg)] = seg * 0.24
    return dry + hi_pad


def build_all_assets() -> dict[str, dict]:
    kit = load_jd_kit()
    vocab = load_eno_vocab()

    with tempfile.TemporaryDirectory(dir="/tmp", prefix="river-v6-") as td:
        tmp = Path(td)
        river_48 = decode_mp3("By This River.mp3", 48000, tmp)
        yao_44 = decode_mp3("YAO Dajuin-Satisfaction of Oscillation 震盪的滿足.mp3", 44100, tmp)
        river = to_stereo_24k(river_48, 48000)
        yao = to_stereo_24k(yao_44, 44100)

    def rcut(a: float, b: float) -> np.ndarray:
        return river[round(a * SR) : round(b * SR)]

    def ycut(a: float, b: float) -> np.ndarray:
        return yao[round(a * SR) : round(b * SR)]

    assets: dict[str, dict] = {}

    # === 1. LIVING AIR TEXTURES, HIDDEN MIRAGE & CODA ===
    suck_raw = rcut(5.15, 6.15)[::-1].astype(np.float64)
    suck_bp = sosfiltfilt(butter(2, [480, 4200], fs=SR, btype="bandpass", output="sos"), suck_raw, axis=0)
    suck_env = (np.linspace(0.05, 1.0, len(suck_bp)) ** 2.2)[:, None]
    assets["r_v4_air_suck"] = pack_asset("Living Air · Reverse Suction", suck_bp * suck_env, 0.78, 8.0)

    room_raw = np.concatenate([rcut(6.48, 7.46), rcut(6.48, 7.46)[::-1]]).astype(np.float64)
    room_lp = sosfiltfilt(butter(2, [140, 1250], fs=SR, btype="bandpass", output="sos"), room_raw, axis=0)
    assets["r_v4_room_breath"] = pack_asset("Living Air · Room Collapse Breath", room_lp, 0.62, 35.0)

    mirage_raw = rcut(5.00, 6.95)[::-1].astype(np.float64)
    mirage_lp = sosfiltfilt(butter(2, 2400, fs=SR, btype="lowpass", output="sos"), mirage_raw, axis=0)
    assets["r_v4_mirage_rev"] = pack_asset("Mirage · Hidden Reversed River Swell", mirage_lp, 0.80, 20.0)

    assets["r_hum_coda"] = pack_asset("River · Hummed Ending", rcut(143.12, 146.50), 0.78, 28.0)
    assets["r_room_fade"] = pack_asset("River · Room Decay", rcut(6.49, 7.46), 0.68, 24.0)

    # === 1B. SUBTLE ELECTROSTATIC DEFIB CATCHES + INSTANT CRT POWER-OFF DEATH ===
    def make_subtle_defib_catch(lead_sec: float = 0.22, snap_sec: float = 0.04) -> np.ndarray:
        dur_sec = lead_sec + snap_sec
        n = int(round(dur_sec * SR))
        n_lead = int(round(lead_sec * SR))
        t = np.arange(n, dtype=np.float64) / SR
        rng = np.random.default_rng(int(round(lead_sec * 1000)) + 930)

        corona_l = sosfiltfilt(butter(2, [2400, 9600], fs=SR, btype="bandpass", output="sos"), rng.standard_normal(n))
        corona_r = sosfiltfilt(butter(2, [2400, 9600], fs=SR, btype="bandpass", output="sos"), rng.standard_normal(n))
        u_lead = np.clip(t / max(0.02, lead_sec), 0.0, 1.0)
        f_cap = 1650.0 * ((3400.0 / 1650.0) ** (u_lead ** 1.3))
        ph_cap = 2.0 * math.pi * np.cumsum(f_cap / SR)
        cap_thread = (0.18 * np.sin(ph_cap) + 0.07 * np.sin(ph_cap * 1.503)) * (u_lead ** 2.4)

        lead_env = np.zeros(n, dtype=np.float64)
        lead_env[:n_lead] = (np.linspace(0.0, 1.0, n_lead) ** 2.6)
        if n > n_lead:
            t_post = np.arange(n - n_lead, dtype=np.float64) / SR
            lead_env[n_lead:] = np.exp(-t_post * 90.0)

        snap_l = np.zeros(n, dtype=np.float64)
        snap_r = np.zeros(n, dtype=np.float64)
        if n > n_lead:
            ts = np.arange(n - n_lead, dtype=np.float64) / SR
            sp_n = sosfiltfilt(butter(2, [1900, 10200], fs=SR, btype="bandpass", output="sos"), rng.standard_normal(len(ts)))
            sp_body = np.sin(2.0 * math.pi * np.cumsum((180.0 * np.exp(-ts * 75.0) + 55.0) / SR))
            sp_env = np.exp(-ts * 115.0)
            snap_l[n_lead:] = (sp_n * 0.78 + sp_body * 0.42) * sp_env
            snap_r[n_lead:] = (sp_n * 0.72 + sp_body * 0.42) * sp_env

        L = np.tanh((corona_l * 0.42 * lead_env + cap_thread * lead_env + snap_l * 0.85) * 1.05)
        R = np.tanh((corona_r * 0.42 * lead_env - cap_thread * 0.85 * lead_env + snap_r * 0.85) * 1.05)
        return np.stack([L, R], axis=1)

    def make_crt_power_off(dur_sec: float = 1.65) -> np.ndarray:
        n = int(round(dur_sec * SR))
        t = np.arange(n, dtype=np.float64) / SR
        rng = np.random.default_rng(927)
        pop_n = sosfiltfilt(butter(2, [1400, 8200], fs=SR, btype="bandpass", output="sos"), rng.standard_normal(n))
        pop = pop_n * np.exp(-t * 280.0) * 1.2 + np.sin(2.0 * math.pi * 210.0 * t) * np.exp(-t * 140.0) * 0.45
        f_crt = 6400.0 * np.exp(-t * 6.8) + 1900.0
        ph_crt = 2.0 * math.pi * np.cumsum(f_crt / SR)
        crt = np.sin(ph_crt) * np.exp(-t * 24.0) * 0.34
        f_a4 = 440.0 * (2.0 ** (0.247 / 12.0))
        ring_env = (1.0 - np.exp(-t * 45.0)) * np.exp(-t * 2.05)
        ring_l = (0.34 * np.sin(2.0 * math.pi * f_a4 * t) + 0.08 * np.sin(2.0 * math.pi * f_a4 * 2.0 * t + 0.4)) * ring_env
        ring_r = (0.34 * np.sin(2.0 * math.pi * (f_a4 * 1.0012) * t + 0.25) + 0.08 * np.sin(2.0 * math.pi * f_a4 * 2.0 * t)) * ring_env
        L = np.tanh((pop * 0.85 + crt * 0.72 + ring_l) * 1.05)
        R = np.tanh((pop * 0.82 - crt * 0.68 + ring_r) * 1.05)
        return np.stack([L, R], axis=1)

    assets["r_v5c_defib_main"] = pack_asset("Defib · 220ms Subtle Electrostatic Catch", make_subtle_defib_catch(0.22, 0.04), 0.78, 3.0)
    assets["r_v5c_defib_tight"] = pack_asset("Defib · 145ms Tight Electrostatic Catch", make_subtle_defib_catch(0.145, 0.035), 0.78, 2.5)
    assets["r_v5c_defib_micro"] = pack_asset("Defib · 90ms Micro Electrostatic Catch", make_subtle_defib_catch(0.090, 0.030), 0.80, 2.0)
    assets["r_v5b_crt_kill"] = pack_asset("Death · CRT Power-Off Snap & A4 Ring", make_crt_power_off(1.65), 0.86, 1.5, center_low=False)

    # Subtle envelope-sculpted rhythmic ghost-air texture (Bars 1..8 @ 71.0 BPM = 20.28s):
    # Replaces static room hiss with delicate, breathing multi-band air puffs that quietly foreshadow
    # Bar 3's chill drum groove, Bar 9's 142 BPM double-time hats, and the 13/16 bionic-limp syncopation!
    def make_wakeup_room_air(dur_sec: float = 20.4) -> np.ndarray:
        n = int(round(dur_sec * SR))
        t = np.arange(n, dtype=np.float64) / SR
        rng = np.random.default_rng(707)
        step_sec = 60.0 / 71.0 / 4.0  # exact 16th-note grid @ 71.0 BPM (~0.21127s)

        # Three soft stereo noise bands (warm air-throb, brushed silk mid-air, fine high-air shimmer)
        def band_noise(lo: float, hi: float, corr: float) -> tuple[np.ndarray, np.ndarray]:
            a = sosfiltfilt(butter(2, [lo, hi], fs=SR, btype="bandpass", output="sos"), rng.standard_normal(n))
            b = sosfiltfilt(butter(2, [lo, hi], fs=SR, btype="bandpass", output="sos"), rng.standard_normal(n))
            L = a * (0.5 + 0.5 * corr) + b * (0.5 - 0.5 * corr)
            R = b * (0.5 + 0.5 * corr) + a * (0.5 - 0.5 * corr)
            pk = max(float(np.abs(L).max()), float(np.abs(R).max()), 1e-9)
            return L / pk, R / pk

        low_l, low_r = band_noise(130.0, 460.0, 0.80)
        mid_l, mid_r = band_noise(750.0, 2400.0, 0.35)
        hi_l,  hi_r  = band_noise(2200.0, 5600.0, 0.15)

        # Barely-there ambient breath floor (0.045 instead of static wall — completely non-solid!)
        env_low_l = np.full(n, 0.035, dtype=np.float64)
        env_low_r = np.full(n, 0.035, dtype=np.float64)
        env_mid_l = np.full(n, 0.040, dtype=np.float64)
        env_mid_r = np.full(n, 0.040, dtype=np.float64)
        env_hi_l  = np.full(n, 0.025, dtype=np.float64)
        env_hi_r  = np.full(n, 0.025, dtype=np.float64)

        def stamp(el: np.ndarray, er: np.ndarray, step: float, amp: float, att_ms: float, dec_ms: float, pan: float = 0.0) -> None:
            i0 = int(round(step * step_sec * SR))
            na = max(4, int(round(att_ms * SR / 1000.0)))
            nd = max(8, int(round(dec_ms * 4.5 * SR / 1000.0)))
            i1 = min(n, i0 + na + nd)
            if i0 >= n or i1 <= i0:
                return
            k = i1 - i0
            u = np.arange(k, dtype=np.float64)
            shape = np.empty(k, dtype=np.float64)
            m = min(k, na)
            shape[:m] = 0.5 - 0.5 * np.cos(math.pi * u[:m] / max(1, na))
            if k > na:
                tau = max(1.0, dec_ms * SR / 1000.0)
                shape[na:] = np.exp(-(u[na:] - na) / tau)
            gl = amp * math.sqrt(max(0.0, 0.5 * (1.0 - pan)))
            gr = amp * math.sqrt(max(0.0, 0.5 * (1.0 + pan)))
            el[i0:i1] += shape * gl
            er[i0:i1] += shape * gr

        # 6 smooth 4/4 bars (steps 0..95) with dynamic lung-wave breathing & intricate polyrhythmic ghost-drums:
        for bar0 in range(6):
            base = bar0 * 16.0
            vis = (0.46, 0.64, 0.78, 0.84, 0.92, 1.00)[bar0]
            # Dynamic lung-breathing envelope on low-air (never flat/heavy!)
            lung = 0.62 + 0.38 * math.sin(math.pi * (bar0 + 0.35) / 2.2)

            # 1) Soft warm air-throb synced to the displaced agile bass/kick (Bar 2 & Bar 4 skip 0.0!)
            if bar0 in (2, 4):
                stamp(env_low_l, env_low_r, base + 0.0, 0.50 * vis * lung, 22.0, 145.0, 0.0)
            elif bar0 == 3:  # Bar 4 delays Beat 1 to 1.5!
                stamp(env_low_l, env_low_r, base + 1.5, 0.48 * vis * lung, 20.0, 140.0, -0.06)
            elif bar0 in (1, 5):
                stamp(env_low_l, env_low_r, base + 4.5, 0.42 * vis * lung, 24.0, 135.0, 0.06)
            stamp(env_low_l, env_low_r, base + (7.5 if bar0 % 2 == 0 else 9.25), 0.44 * vis * lung, 20.0, 130.0, -0.10 if bar0 % 2 == 0 else 0.10)

            # 2) Brushed silk-air syncopated rim/backbeat sighs + nimble 32nd-note micro-flams!
            if bar0 < 4:
                stamp(env_mid_l, env_mid_r, base + 4.0,   0.48 * vis, 15.0, 115.0,  0.28)
                stamp(env_mid_l, env_mid_r, base + 11.5,  0.34 * vis, 10.0,  65.0, -0.34)
                stamp(env_mid_l, env_mid_r, base + 12.25, 0.54 * vis, 12.0, 120.0, -0.22)
            else:
                # Bars 5..8 (bar0=4,5): agile asymmetric 3+3+2 brushed-rim cross-accents!
                for k_m, off in enumerate((3.0, 6.0, 10.5, 13.5)):
                    stamp(env_mid_l, env_mid_r, base + off, 0.52 * vis, 9.0, 88.0, 0.30 if k_m % 2 == 0 else -0.30)

            # 3) Intricate swung & triplet-feel fine-air hi-hat breaths + delicate micro-flam doubles
            for off, a_hi, p_hi in [
                (2.5,   0.26, -0.36),
                (5.5,   0.32,  0.38),
                (6.75,  0.24, -0.44),
                (8.5,   0.36,  0.32),
                (10.75, 0.28, -0.34),
                (13.75, 0.34,  0.42),
                (14.5,  0.42, -0.30),
            ]:
                stamp(env_hi_l, env_hi_r, base + off, a_hi * vis, 6.0, 50.0, p_hi)

            # 4) Ultra-subtle hidden 3+3+3+4 asymmetric limp micro-flutters in stereo corners!
            for k_limp, off in enumerate((3.0, 6.0, 9.0, 13.0)):
                stamp(env_hi_l, env_hi_r, base + off, (0.18 + 0.05 * bar0) * vis, 4.5, 32.0, -0.54 if k_limp % 2 == 0 else 0.54)

            # 5) Bars 5..8 (bar0 >= 4): nimble double-time 16th air-brush whispers telegraphing Bar 9's 142 BPM groove!
            if bar0 >= 4:
                for off in (1.5, 4.5, 7.5, 9.5, 11.5, 12.5, 14.75, 15.5):
                    p_dt = -0.42 if int(off * 4) % 2 == 0 else 0.42
                    stamp(env_hi_l, env_hi_r, base + off, 0.28 * vis, 3.5, 34.0, p_dt)

        # Gentle lung-breathing low-end sway across entire 20.4s clip + smooth endpoints
        low_breath = 0.68 + 0.32 * np.sin(2.0 * math.pi * 0.24 * t - 0.8)
        L = low_l * env_low_l * 0.58 * low_breath + mid_l * env_mid_l * 0.52 + hi_l * env_hi_l * 0.48
        R = low_r * env_low_r * 0.58 * low_breath + mid_r * env_mid_r * 0.52 + hi_r * env_hi_r * 0.48
        fade = np.minimum(1.0, t / 0.45) * np.minimum(1.0, (dur_sec - t) / 0.85)
        return np.stack([L * fade, R * fade], axis=1)

    assets["r_v7_wakeup_air"] = pack_asset("Wake-Up · Sculpted Ghost-Drum Air Texture", make_wakeup_room_air(20.4), 0.52, 40.0, center_low=False)

    # === 2. YAO DAJUIN HUMAN-SYLLABLE CHANTS & LAUGH ===
    assets["y_chant_loop"] = pack_asset("震盪 · Ta-Ke Chant Loop", ycut(328.02, 330.88), 0.84, 12.0)
    assets["y_chant_fast"] = pack_asset("震盪 · Rapid Syllable Frenzy", ycut(328.02, 329.45), 0.86, 8.0)
    assets["y_laugh_loop"] = pack_asset("震盪 · 3.32s Circular Laugh", ycut(397.40, 400.72), 0.84, 14.0)
    assets["y_triple"] = pack_asset("震盪 · 90ms Triple Burst", ycut(28.09, 28.56), 0.88, 6.0)

    # === 3. ENO VOCAL ASSETS (CLIFF, CLIMAX CHOIR, STFT-MORPHED CODA) ===
    assets["v_v4_who_owns"] = pack_asset("Eno Morph · Who Owns Time (Living Cliff)", morph_who_owns_cliff(vocab), 0.90, 8.0)

    climax_choir = render_vocal_sequence(
        vocab, 174.0, 32,
        [
            (6.0,  "ai",   12.0, 3.0, 0.80, -0.45),
            (14.0, "rise", 12.0, 2.8, 0.84,  0.42),
            (22.0, "sky",  12.0, 3.2, 0.82, -0.38),
            (28.0, "ai",    7.0, 3.5, 0.86,  0.35),
        ],
        tail_sec=0.18,
    )
    assets["v_v4_climax_choir"] = pack_asset("Eno Choir · 174 BPM Granular Shimmer", climax_choir, 0.84, 10.0)

    assets["v_v4_coda_morph"] = pack_asset(
        "Eno Morph · My Time -> River Spectral Dissolution",
        morph_mytime_to_river_cloud(vocab),
        0.84, 24.0, center_low=False,
    )

    # === 4. REAL ACOUSTIC JD BECK KIT PATTERNS ===
    # 4.1 v9 AGILE INTRICATE CHILL MICRO-GROOVE (71.0 BPM, 4 smooth 4/4 bars = 64 sixteenths, Bars 3..8!)
    # Bars 1..2 have ZERO drums (only sculpted ghost-air breath). At Bar 3 (0:06.8), an agile, whisper-soft,
    # slightly off-kilter micro-groove enters with dynamic velocity breathing, barline breath on Bar 4 (delayed 1.5),
    # delicate 32nd-note ghost flams, and asymmetric 3+3+2 brushed-rim interplay in Bars 5..8!
    chill_pulse = [
        # Bar 3 (steps 0..15, Fm11): Agile whisper-soft pocket with micro-flams & airy middle space
        (0.0,   "kick",  0.52,  0.00, 8),
        (2.5,   "hat",   0.18, -0.28, 15),
        (4.0,   "rim",   0.36,  0.16, 13), (4.5,  "ghost", 0.15, -0.10, 16),
        (6.25,  "hat",   0.16, -0.32, 16), (6.75, "hat",   0.22,  0.26, 14),  # nimble micro-double!
        (7.5,   "kick",  0.44,  0.00, 10),
        (9.5,   "ghost", 0.18,  0.10, 15), (10.5, "hat",   0.20, -0.28, 15),
        (11.5,  "ghost", 0.16, -0.08, 15), (12.0, "rim",   0.40,  0.14, 13),
        (13.75, "hat",   0.20,  0.28, 15), (14.5, "kick",  0.34,  0.00, 12), (14.75, "ghost", 0.16, -0.12, 15),
        # Bar 4 (steps 16..31, Dbmaj9): SKIPS BEAT 1 (16.0) for golden breath! Slips in on 17.5 (step 1.5)!
        (17.5,  "kick",  0.54,  0.00, 9),  (17.5, "ride",  0.20,  0.30, 13),
        (19.0,  "ghost", 0.16, -0.10, 15), (20.0, "rim",   0.38,  0.18, 13),
        (22.25, "hat",   0.18, -0.30, 15), (22.75,"hat",   0.24,  0.24, 14),
        (24.5,  "kick",  0.42,  0.00, 11), (25.5, "ghost", 0.20,  0.08, 14),
        (26.75, "hat",   0.22, -0.28, 14),
        (27.5,  "ghost", 0.18, -0.10, 14), (28.0, "rim",   0.44,  0.14, 12),
        (29.75, "kick",  0.46,  0.00, 10), (30.5, "open",  0.22,  0.28, 12), (31.25, "ghost", 0.20, -0.06, 13),
        # Bars 5..6 (steps 32..47, Cm11 -> anticipated Bbm9 at step 39.0!): Asymmetric 3+3+2 rim/hat wit!
        (32.0,  "kick",  0.60,  0.00, 7),  (32.0, "ride",  0.26,  0.28, 11),
        (33.5,  "hat",   0.20, -0.28, 14), (35.0, "rim",   0.44,  0.20, 11),  # +3
        (36.5,  "ghost", 0.20, -0.08, 13), (38.0, "hat",   0.26, -0.30, 12),  # +3
        (39.0,  "kick",  0.58,  0.00, 8),  (39.0, "open",  0.24,  0.30, 11),  # anticipates Bar 6 Bbm9!
        (41.5,  "hat",   0.22, -0.28, 13), (42.5, "rim",   0.46, -0.18, 11),
        (43.5,  "ghost", 0.22,  0.10, 12), (44.0, "snare", 0.28,  0.00, 12),
        (45.5,  "kick",  0.48,  0.00, 9),  (46.25,"hat",   0.24,  0.28, 12), (46.75, "ghost", 0.22, -0.08, 12),
        # Bars 7..8 (steps 48..63, Am7b5 -> anticipated Abmaj9#11 at step 55.0!): Elastic 3+3 limp hints into 142 BPM!
        (48.0,  "kick",  0.66,  0.00, 6),  (48.0, "ride",  0.32,  0.28, 9),
        (49.5,  "hat",   0.26, -0.28, 11), (51.0, "rim",   0.50,  0.22, 9),   # +3
        (52.0,  "snare", 0.38,  0.00, 10), (53.5, "ghost", 0.24, -0.08, 10),
        (54.0,  "kick",  0.54,  0.00, 8),  (55.0, "kick",  0.62,  0.00, 7), (55.0, "open", 0.30, 0.30, 9),  # anticipates Bar 8!
        (57.0,  "rim",   0.48, -0.20, 9),  (58.25,"hat",   0.28, -0.28, 10), (58.75, "ghost", 0.26, 0.08, 10),
        (60.0,  "snare", 0.48,  0.00, 8),  (60.5, "kick",  0.52,  0.00, 7),
        (61.5,  "hat",   0.30,  0.28, 8),  (62.25,"kick",  0.58,  0.00, 6), (62.75, "open", 0.34, 0.30, 7),
        (63.25, "ghost", 0.30, -0.08, 6),  (63.75,"snare", 0.36,  0.06, 5),
    ]
    assets["k_v7_chill_pulse"] = pack_asset("JD Kit · Agile Intricate Chill Micro-Groove (71 BPM)", render_kit_pattern(kit, 71.0, 64, chill_pulse, 0.35, 319), 0.90, 4.0)

    # 4.2 v8 DEVELOPED 4-BAR WAKE-UP MOTIF GROOVE (Bars 9..12 @ 142.0 BPM = 64 sixteenths, 6.76s!)
    # Bar 9: Warm awake double-time pocket -> Bar 10: Flowing 16th hi-hats & ghost answers ->
    # Bar 11: Brighter ride/syncopation lifting energy -> Bar 12: Asymmetric 3+3+3+3+4 pre-limp launch into 13/16!
    wakeup_4bar = [
        # Bar 9 (steps 0..15): Motif Statement
        (0.0,  "kick",  0.78,  0.00, 4), (0.0,  "ride",  0.46,  0.30, 4),
        (2.0,  "hat",   0.38, -0.30, 5),
        (4.0,  "snare", 0.64,  0.00, 4), (4.0,  "rim",   0.50,  0.18, 4),
        (6.0,  "kick",  0.72,  0.00, 3), (6.0,  "hat",   0.42, -0.30, 4),
        (7.5,  "ghost", 0.30, -0.08, 4),
        (8.0,  "ride",  0.50,  0.30, 3),
        (10.0, "kick",  0.74,  0.00, 3), (10.0, "hat",   0.44, -0.30, 4),
        (11.0, "rim",   0.54,  0.22, 3),
        (12.0, "snare", 0.74,  0.00, 3), (12.0, "hat",   0.48, -0.30, 3),
        (14.0, "kick",  0.70,  0.00, 2), (14.5, "open",  0.42, -0.28, 2),
        (15.0, "ghost", 0.34,  0.08, 2),
        # Bar 10 (steps 16..31): Motif Answer — silky flowing hats & syncopated ghost weave
        (16.0, "kick",  0.82,  0.00, 3), (16.0, "ride",  0.52,  0.30, 3),
        (18.0, "hat",   0.46, -0.30, 4), (19.0, "ghost", 0.32,  0.08, 4),
        (20.0, "snare", 0.72,  0.00, 3), (20.0, "hat",   0.52, -0.30, 3),
        (22.0, "kick",  0.78,  0.00, 2), (22.0, "open",  0.46, -0.28, 2),
        (23.0, "ghost", 0.34, -0.08, 3),
        (24.0, "ride",  0.54,  0.30, 2), (24.5, "kick",  0.66,  0.00, 2),
        (26.0, "kick",  0.78,  0.00, 2), (26.0, "hat",   0.50, -0.30, 2),
        (27.0, "rim",   0.58,  0.24, 2),
        (28.0, "snare", 0.78,  0.00, 2), (28.0, "hat",   0.54, -0.30, 2),
        (29.5, "kick",  0.72,  0.00, 2), (30.5, "open",  0.50,  0.32, 2),
        (31.0, "ghost", 0.38, -0.06, 2),
        # Bar 11 (steps 32..47): Motif Development & Urgent Lift
        (32.0, "kick",  0.86,  0.00, 2), (32.0, "open",  0.58,  0.32, 2),
        (34.0, "ride",  0.56,  0.30, 2), (35.0, "ghost", 0.36,  0.08, 2),
        (36.0, "snare", 0.82,  0.00, 2), (36.0, "ride",  0.58,  0.30, 2),
        (38.0, "kick",  0.82,  0.00, 2), (38.0, "hat",   0.54, -0.30, 2),
        (39.5, "kick",  0.74,  0.00, 1), (40.0, "ride",  0.60,  0.30, 1),
        (41.0, "ghost", 0.40, -0.08, 2),
        (42.0, "kick",  0.84,  0.00, 1), (42.0, "hat",   0.56, -0.30, 1),
        (43.0, "rim",   0.68,  0.24, 1),
        (44.0, "snare", 0.86,  0.00, 1), (44.0, "open",  0.54, -0.30, 1),
        (46.0, "kick",  0.82,  0.00, 1), (46.5, "ghost", 0.44,  0.08, 1),
        (47.0, "snare", 0.72, -0.08, 1),
        # Bar 12 (steps 48..63): Silky JD Beck mid-phrase turnaround fill opening wide into Phrase A' (Bar 13)!
        (48.0, "kick",  0.84,  0.00, 2), (48.0, "ride",  0.56,  0.30, 2),
        (50.0, "hat",   0.50, -0.30, 2), (51.0, "ghost", 0.36,  0.08, 2),
        (52.0, "snare", 0.80,  0.00, 2), (52.0, "hat",   0.52, -0.30, 2),
        (54.0, "kick",  0.80,  0.00, 2), (55.0, "ghost", 0.38, -0.08, 2),
        (56.0, "ride",  0.58,  0.30, 1), (57.0, "rim",   0.64,  0.24, 1),
        (58.0, "kick",  0.82,  0.00, 1), (59.0, "ghost", 0.42,  0.08, 1),
        (60.0, "snare", 0.84,  0.00, 1), (61.0, "kick",  0.78,  0.00, 1),
        (62.0, "snare", 0.80, -0.10, 1), (62.5, "open",  0.60,  0.32, 1),
        (63.0, "kick",  0.84,  0.00, 1), (63.5, "snare", 0.86,  0.08, 1),
    ]
    assets["k_v8_wakeup_4bar"] = pack_asset("JD Kit · 142 BPM Wake-Up Motif Phrase A", render_kit_pattern(kit, 142.0, 64, wakeup_4bar, 0.22, 314), 0.90, 3.0)

    # 4.2b v10 DEVELOPED PHRASE A' GROOVE (Bars 13..16 @ 142.0 BPM = 64 sixteenths, 6.76s!)
    # Elevated open-ride shimmer, crisp syncopated ghost-snare dance -> Bar 16 asymmetric 3+3+3+3+4 launch into 13/16!
    wakeup_A2 = [
        # Bar 13 (steps 0..15): Elevated Motif Statement — shimmering open-ride & agile kick bounce
        (0.0,  "kick",  0.88,  0.00, 2), (0.0,  "open",  0.62,  0.32, 2),
        (2.0,  "ride",  0.56,  0.30, 2), (3.0,  "ghost", 0.36, -0.08, 2),
        (4.0,  "snare", 0.84,  0.00, 2), (4.0,  "ride",  0.60,  0.30, 2),
        (6.0,  "kick",  0.82,  0.00, 2), (6.0,  "hat",   0.52, -0.30, 2),
        (7.5,  "ghost", 0.38,  0.08, 2),
        (8.0,  "ride",  0.62,  0.30, 1), (9.0,  "kick",  0.76,  0.00, 1),
        (10.0, "hat",   0.54, -0.30, 1), (11.0, "rim",   0.66,  0.24, 1),
        (12.0, "snare", 0.86,  0.00, 1), (12.0, "ride",  0.62,  0.30, 1),
        (14.0, "kick",  0.82,  0.00, 1), (14.5, "open",  0.54, -0.28, 1),
        (15.0, "ghost", 0.42,  0.08, 1),
        # Bar 14 (steps 16..31): Deepened Answer — crisp 16th hat/rimshot dialogue
        (16.0, "kick",  0.88,  0.00, 2), (16.0, "ride",  0.62,  0.30, 2),
        (18.0, "hat",   0.52, -0.30, 2), (18.5, "ghost", 0.36, -0.08, 2),
        (20.0, "snare", 0.84,  0.00, 2), (20.0, "hat",   0.56, -0.30, 2),
        (21.5, "kick",  0.76,  0.00, 2), (22.0, "open",  0.54, -0.30, 2),
        (23.0, "ghost", 0.40,  0.08, 2),
        (24.0, "ride",  0.62,  0.30, 1), (25.5, "kick",  0.80,  0.00, 1),
        (26.0, "hat",   0.54, -0.30, 1), (27.0, "rim",   0.70,  0.24, 1),
        (28.0, "snare", 0.88,  0.00, 1), (28.0, "ride",  0.64,  0.30, 1),
        (29.0, "kick",  0.78,  0.00, 1), (30.0, "snare", 0.72, -0.10, 1),
        (30.5, "open",  0.58,  0.32, 1), (31.0, "kick",  0.82,  0.00, 1),
        # Bar 15 (steps 32..47): High-Energy Callback & Polyrhythmic Surge
        (32.0, "kick",  0.90,  0.00, 1), (32.0, "open",  0.66,  0.32, 1),
        (34.0, "ride",  0.64,  0.30, 1), (35.0, "rim",   0.68,  0.24, 1),
        (36.0, "snare", 0.88,  0.00, 1), (36.0, "ride",  0.64,  0.30, 1),
        (37.5, "kick",  0.80,  0.00, 1), (38.5, "hat",   0.58, -0.30, 1),
        (39.5, "kick",  0.82,  0.00, 1), (40.0, "open",  0.60, -0.30, 1),
        (41.0, "ghost", 0.44, -0.08, 1), (42.0, "kick",  0.86,  0.00, 1),
        (43.0, "rim",   0.74,  0.24, 1), (44.0, "snare", 0.90,  0.00, 1),
        (44.0, "ride",  0.66,  0.30, 1), (45.5, "kick",  0.84,  0.00, 0),
        (46.5, "snare", 0.78, -0.08, 0), (47.0, "open",  0.64,  0.32, 0),
        # Bar 16 (steps 48..63): ASYMMETRIC 3+3+3+3+4 PRE-LIMP CROSS-ACCENTS -> LAUNCH INTO 13/16!!
        (48.0, "kick",  0.92,  0.00, 1), (48.0, "open",  0.66,  0.32, 1),
        (49.5, "ghost", 0.42, -0.10, 1),
        (51.0, "kick",  0.90,  0.00, 1), (51.0, "rim",   0.76,  0.24, 1),  # +3
        (52.5, "ghost", 0.44,  0.08, 1),
        (54.0, "kick",  0.92,  0.00, 0), (54.0, "snare", 0.86,  0.00, 0),  # +3
        (55.5, "hat",   0.60, -0.32, 0),
        (57.0, "kick",  0.94,  0.00, 0), (57.0, "open",  0.68, -0.30, 0),  # +3
        (58.5, "snare", 0.80,  0.10, 0),
        # Final 4-step stumble pickup (60..63.5) straight onto the 13/16 broken leg!
        (60.0, "snare", 0.88,  0.00, 0), (61.0, "kick",  0.88,  0.00, 0),
        (62.0, "snare", 0.92, -0.10, 0), (62.5, "open",  0.70,  0.34, 0),
        (63.0, "snare", 0.96,  0.10, 0),
    ]
    assets["k_v10_wakeup_A2"] = pack_asset("JD Kit · 142 BPM Wake-Up Motif Phrase A' & Pre-Limp Launch", render_kit_pattern(kit, 142.0, 64, wakeup_A2, 0.22, 316), 0.90, 3.0)

    # 4.5 THE BIONIC-LIMPING GALLOP BUILD-UP (Bars 11..24 — EXACT TICK-SYNCED TO 142->182 BPM ACCELERANDO!)
    bionic_ticks: list[tuple[int, str, float, float, float]] = []
    for idx, b in enumerate(range(17, 21)):  # 13/16
        prog = idx / 4.0
        bionic_ticks.append((at(b, 0.0),  "kick",  0.66 + 0.14 * prog, -0.12, 11.0))
        bionic_ticks.append((at(b, 2.0),  "ghost", 0.26 + 0.08 * prog, -0.15,  9.0))
        bionic_ticks.append((at(b, 6.0),  "kick",  0.58 + 0.16 * prog, -0.10, 10.0))
        bionic_ticks.append((at(b, 8.0),  "ghost", 0.24 + 0.10 * prog, -0.12,  8.0))
        bionic_ticks.append((at(b, 3.0),  "rim",   0.46 + 0.22 * prog,  0.28,  0.0))
        bionic_ticks.append((at(b, 9.0),  "rim",   0.52 + 0.24 * prog,  0.32,  0.0))
        bionic_ticks.append((at(b, 11.0), "hat",   0.42 + 0.24 * prog,  0.35,  0.0))
        if idx >= 2:
            bionic_ticks.append((at(b, 12.0), "snare", 0.44 + 0.20 * prog, 0.18, 0.0))
    for idx, b in enumerate(range(21, 25)):  # 11/16
        prog = idx / 4.0
        bionic_ticks.append((at(b, 0.0),  "kick",  0.84 + 0.10 * prog, -0.08,  7.0))
        bionic_ticks.append((at(b, 2.0),  "ghost", 0.36 + 0.10 * prog, -0.10,  6.0))
        bionic_ticks.append((at(b, 3.0),  "snare", 0.68 + 0.18 * prog,  0.14,  0.0))
        bionic_ticks.append((at(b, 5.0),  "hat",   0.54 + 0.18 * prog,  0.34,  0.0))
        bionic_ticks.append((at(b, 6.0),  "kick",  0.82 + 0.12 * prog, -0.06,  5.0))
        bionic_ticks.append((at(b, 7.0),  "rim",   0.64 + 0.20 * prog,  0.28,  0.0))
        bionic_ticks.append((at(b, 8.0),  "snare", 0.78 + 0.16 * prog,  0.08,  0.0))
        bionic_ticks.append((at(b, 9.5),  "kick",  0.74 + 0.14 * prog,  0.00,  0.0))
        bionic_ticks.append((at(b, 10.0), "open" if idx == 3 else "hat", 0.64 + 0.18 * prog, 0.32, 0.0))
    for b in range(25, 27):  # 9/16
        bionic_ticks.extend([
            (at(b, 0.0), "kick", 0.94, -0.05, 4.0), (at(b, 2.0), "ghost", 0.48, -0.08, 3.0),
            (at(b, 3.0), "snare", 0.88, 0.10, 0.0), (at(b, 5.0), "kick", 0.90, 0.00, 2.0),
            (at(b, 6.0), "rim", 0.82, 0.26, 0.0), (at(b, 7.0), "snare", 0.94, 0.05, 0.0),
            (at(b, 8.0), "open", 0.72, 0.34, 0.0),
        ])
    for b in range(27, 29):  # 7/16
        bionic_ticks.extend([
            (at(b, 0.0), "kick", 0.96, 0.00, 2.0), (at(b, 1.5), "ghost", 0.56, -0.10, 0.0),
            (at(b, 3.0), "snare", 0.94, 0.08, 0.0), (at(b, 4.0), "kick", 0.92, 0.00, 0.0),
            (at(b, 5.0), "snare", 0.98, -0.06, 0.0), (at(b, 6.0), "open", 0.80, 0.35, 0.0),
        ])
    for b in range(29, 31):  # 5/16
        bionic_ticks.extend([
            (at(b, 0.0), "kick", 1.00, 0.00, 0.0), (at(b, 1.0), "snare", 0.92, -0.12, 0.0),
            (at(b, 2.0), "snare", 0.96, 0.12, 0.0), (at(b, 3.0), "kick", 0.98, 0.00, 0.0),
            (at(b, 3.5), "snare", 0.98, -0.08, 0.0), (at(b, 4.0), "snare", 1.00, 0.08, 0.0),
            (at(b, 4.5), "open", 0.90, 0.36, 0.0),
        ])
    assets["k_v4_bionic_gallop"] = pack_asset(
        "JD Kit · Bionic-Limping Gallop Build-Up (13/16->5/16)",
        render_kit_at_ticks(kit, bionic_ticks, at(17), at(31), tail_sec=0.18, rng_seed=207),
        0.92, 3.0,
    )

    cliff_snap = render_kit_pattern(
        kit, 168.0, 2,
        [(0.0, "rim", 0.78, 0.25, 0), (0.5, "snare", 1.0, 0.0, 0), (1.0, "kick", 0.96, 0.0, 0), (1.5, "snare", 1.0, 0.0, 0)],
        tail_sec=0.08, rng_seed=62,
    )
    assets["k_cliff_snap"] = pack_asset("JD Kit · Bionic Cliff Flam Snap", cliff_snap, 0.92, 2.0)

    # 4.6 Climax 174 BPM Breakbeat + Fills + Deerhoof 5/8+7/8
    climax_hits = [
        (0, "kick", 1.0, 0.0, 0), (0, "open", 0.80, 0.35, 0),
        (2, "ride", 0.64, 0.32, 3), (3, "kick", 0.74, 0.0, 2),
        (4, "snare", 0.98, 0.0, 3), (4, "ride", 0.72, 0.32, 0),
        (6, "kick", 0.90, 0.0, 0), (6, "ride", 0.58, 0.32, 4), (7, "ghost", 0.34, -0.05, 6),
        (8, "ride", 0.74, 0.32, 0), (9, "ghost", 0.32, 0.06, 6),
        (10, "kick", 0.94, 0.0, 0), (10, "ride", 0.62, 0.32, 2),
        (12, "snare", 1.0, 0.0, 3), (12, "ride", 0.76, 0.32, 0),
        (14, "kick", 0.86, 0.0, 0), (14, "open", 0.62, -0.32, 0), (15, "ghost", 0.38, 0.05, 4),
        (16, "kick", 0.98, 0.0, 0), (16, "ride", 0.76, 0.32, 0),
        (18, "ride", 0.60, 0.32, 4), (19, "ghost", 0.35, 0.06, 6),
        (20, "snare", 0.96, 0.0, 3), (20, "ride", 0.72, 0.32, 0),
        (22, "kick", 0.88, 0.0, 0), (22, "hat", 0.62, -0.35, 0), (23, "kick", 0.78, 0.0, 2),
        (24, "ride", 0.72, 0.32, 0), (25, "ghost", 0.34, -0.06, 5), (26, "ride", 0.58, 0.32, 3),
        (27, "snare", 0.98, 0.0, 2), (28, "kick", 0.88, 0.0, 0), (28, "open", 0.68, 0.35, 0),
        (30, "snare", 0.86, 0.0, 2), (31, "kick", 0.92, 0.0, 0),
    ]
    assets["k_climax_2bar"] = pack_asset("JD Kit · 174 BPM Climax Breakbeat", render_kit_pattern(kit, 174.0, 32, climax_hits, 0.16, 71), 0.92, 3.0)

    fill_climax = render_kit_pattern(
        kit, 174.0, 16,
        [
            (0, "kick", 1.0, 0.0, 0), (0, "open", 0.80, 0.35, 0),
            (2, "ride", 0.62, 0.3, 0), (4, "snare", 0.98, 0.0, 2),
            (6, "kick", 0.88, 0.0, 0), (7, "snare", 0.74, -0.1, 0),
            (8, "rim", 0.86, 0.25, 0), (8.5, "ghost", 0.48, -0.1, 0),
            (9, "snare", 0.84, 0.0, 0), (10, "kick", 0.92, 0.0, 0),
            (10.5, "kick", 0.82, 0.0, 0), (11, "snare", 0.90, 0.15, 0),
            (12, "snare", 0.96, -0.15, 0), (12.5, "ghost", 0.54, 0.1, 0),
            (13, "snare", 0.94, 0.0, 0), (13.5, "snare", 0.98, 0.1, 0),
            (14, "kick", 0.98, 0.0, 0), (14.5, "open", 0.86, -0.35, 0), (15, "snare", 1.0, 0.0, 0),
        ],
        tail_sec=0.14, rng_seed=81,
    )
    assets["k_fill_climax"] = pack_asset("JD Kit · 174 BPM Explosive Fill", fill_climax, 0.92, 3.0)

    # 4.6b v11 EVOLVED CLIMAX DRUMS (Connected Ride DNA -> Half-Time Gravity Drop-Down -> Triplet Overdrive & 6-Hit Hammer!)
    T8 = 4.0 / 3.0   # exact eighth-note triplet step (3 per beat)
    T16 = 2.0 / 3.0  # exact sixteenth-note triplet step (6 per beat)
    T4 = 8.0 / 3.0   # exact quarter-note triplet step (6 per bar!)

    # (1) 1:05 Peak Bars 44..45: EPIC HALF-TIME GRAVITY DROP-DOWN (87 BPM feel @ 174 BPM + rolling triplet push!)
    peak_ht = [
        # Bar 44 (0..15): Colossal Beat 3 snare drop-down + wide open splash + triplet kick push!
        (0.0,         "kick",  1.00,  0.00, 0), (0.0,         "open",  0.86,  0.36, 0),
        (2.0,         "ride",  0.58,  0.32, 3), (T4,          "kick",  0.72,  0.00, 2),
        (4.0,         "ride",  0.66,  0.32, 0), (4.0 + T8,    "kick",  0.82,  0.00, 2),
        (4.0 + 2*T8,  "kick",  0.88,  0.00, 1), (4.0 + 2*T8,  "ghost", 0.42, -0.10, 2),
        (8.0,         "snare", 1.00,  0.00, 0), (8.0,         "open",  0.76, -0.34, 0),  # MASSIVE HALF-TIME BEAT 3!
        (8.0 + T8,    "ghost", 0.34,  0.10, 4), (8.0 + 2*T8,  "kick",  0.84,  0.00, 2),
        (12.0,        "ride",  0.70,  0.32, 0), (12.0 + T8,   "ghost", 0.38, -0.08, 3),
        (12.0 + 2*T8, "kick",  0.90,  0.00, 1), (12.0 + 2*T8, "open",  0.64,  0.34, 0),
        # Bar 45 (16..31): Deepening Half-Time weight + triplet rim/snare rebound!
        (16.0,        "kick",  1.00,  0.00, 0), (16.0,        "open",  0.82, -0.34, 0),
        (16.0 + 2*T8, "kick",  0.76,  0.00, 2), (20.0,        "ride",  0.68,  0.32, 0),
        (20.0 + T8,   "rim",   0.64,  0.24, 2), (20.0 + 2*T8, "kick",  0.88,  0.00, 1),
        (24.0,        "snare", 1.00,  0.00, 0), (24.0,        "open",  0.78,  0.34, 0),  # MASSIVE HALF-TIME BEAT 3!
        (24.0 + T8,   "kick",  0.80,  0.00, 2), (24.0 + 2*T8, "ghost", 0.44, -0.10, 2),
        (28.0,        "rim",   0.74,  0.26, 0), (28.0 + T8,   "snare", 0.84, -0.08, 0),
        (28.0 + 2*T8, "kick",  0.94,  0.00, 0), (28.0 + 2*T8, "open",  0.68, -0.32, 0),
    ]
    assets["k_v11_peak_halftime"] = pack_asset("JD Kit · 1:05 Half-Time Gravity Drop-Down (174 BPM)", render_kit_pattern(kit, 174.0, 32, peak_ht, 0.18, 72), 0.92, 3.0)

    # (2) 1:05 Peak Bars 46..47: HYBRID RIDE DNA REJOIN + RAZOR 16TH-TRIPLET FAKE-OUT LAUNCH!
    peak_rejoin = [
        # Bar 46 (0..15): Half-Time Beat 3 weight + Climax ride bell DNA weaving back in + rolling triplet kicks!
        (0.0,         "kick",  1.00,  0.00, 0), (0.0,         "ride",  0.78,  0.32, 0),
        (2.0,         "ride",  0.64,  0.32, 2), (3.0,         "kick",  0.78,  0.00, 2),
        (4.0,         "ride",  0.72,  0.32, 0), (4.0 + T8,    "rim",   0.66,  0.24, 2),
        (4.0 + 2*T8,  "kick",  0.86,  0.00, 1), (8.0,         "snare", 1.00,  0.00, 0), (8.0, "open", 0.78, 0.34, 0),
        (8.0 + 2*T8,  "kick",  0.86,  0.00, 1), (12.0,        "kick",  0.88,  0.00, 1), (12.0, "ride", 0.74, 0.32, 0),
        (12.0 + T8,   "snare", 0.82, -0.08, 1), (12.0 + 2*T8, "kick",  0.92,  0.00, 0), (12.0 + 2*T8, "open", 0.68, -0.32, 0),
        # Bar 47 (16..31): Hard launch -> Living Fake-Out (24..27.5) -> 6-HIT 16TH-TRIPLET SNARE/KICK BURST (28..31.5)!
        (16.0,        "kick",  1.00,  0.00, 0), (16.0,        "open",  0.84,  0.35, 0),
        (18.0,        "ride",  0.66,  0.32, 2), (20.0,        "snare", 0.98,  0.00, 1), (20.0, "ride", 0.76, 0.32, 0),
        (22.0,        "kick",  0.92,  0.00, 0), (22.0 + T16,  "ghost", 0.48, -0.08, 0), (22.0 + 2*T16, "kick", 0.86, 0.00, 0),
        # 24..27.9 = living fake-out silence (reverse air sucks in!)
        # 28.0..31.667: 6-hit razor 16th-triplet launch!
        (28.0,         "snare", 0.90, -0.14, 0),
        (28.0 + T16,   "snare", 0.86,  0.14, 0),
        (28.0 + 2*T16, "kick",  0.94,  0.00, 0),
        (28.0 + 3*T16, "snare", 0.96, -0.10, 0),
        (28.0 + 4*T16, "open",  0.84,  0.35, 0), (28.0 + 4*T16, "kick", 0.96, 0.00, 0),
        (28.0 + 5*T16, "snare", 1.00,  0.08, 0),
    ]
    assets["k_v11_peak_rejoin"] = pack_asset("JD Kit · 1:05 Hybrid Rejoin & 16th-Triplet Launch", render_kit_pattern(kit, 174.0, 32, peak_rejoin, 0.16, 73), 0.92, 3.0)

    # (3) 1:05 Peak Bars 48..49: DOUBLE-TIME EXPLOSION -> GIANT DESCENDING TRIPLET WATERFALL INTO HAL!
    peak_waterfall = [
        # Bar 48 (0..15): Blazing 174 BPM double-time breakbeat with triplet ghost bursts!
        (0.0,         "kick",  1.00,  0.00, 0), (0.0,         "open",  0.84,  0.36, 0),
        (2.0,         "ride",  0.68,  0.32, 2), (2.0 + T8,    "kick",  0.82,  0.00, 1),
        (4.0,         "snare", 1.00,  0.00, 1), (4.0,         "ride",  0.76,  0.32, 0),
        (4.0 + 2*T8,  "kick",  0.92,  0.00, 0), (7.5,         "ghost", 0.44, -0.08, 2),
        (8.0,         "ride",  0.76,  0.32, 0), (8.0 + T8,    "kick",  0.84,  0.00, 1),
        (8.0 + 2*T8,  "kick",  0.94,  0.00, 0), (12.0,        "snare", 1.00,  0.00, 0), (12.0, "open", 0.72, -0.34, 0),
        (12.0 + T8,   "ghost", 0.48,  0.10, 1), (12.0 + 2*T8, "kick",  0.94,  0.00, 0),
        # Bar 49 (16..31): Full throttle -> DESCENDING TRIPLET DROP-DOWN WATERFALL (24.0..31.5)!!
        (16.0,        "kick",  1.00,  0.00, 0), (16.0,        "open",  0.86,  0.36, 0),
        (18.0,        "ride",  0.68,  0.32, 1), (20.0,        "snare", 1.00,  0.00, 0), (20.0, "ride", 0.76, 0.32, 0),
        (22.0,        "kick",  0.92,  0.00, 0), (23.0,        "snare", 0.84, -0.10, 0),
        # Descending triplet waterfall (8th triplets -> 16th triplets crashing into HAL!)
        (24.0,         "rim",   0.86,  0.28, 0), (24.0,        "kick",  0.92,  0.00, 0),
        (24.0 + T8,    "snare", 0.90, -0.14, 0),
        (24.0 + 2*T8,  "snare", 0.94,  0.14, 0), (24.0 + 2*T8, "kick",  0.94,  0.00, 0),
        (28.0,         "snare", 0.96, -0.16, 0),
        (28.0 + T16,   "snare", 0.92,  0.16, 0),
        (28.0 + 2*T16, "kick",  0.98,  0.00, 0),
        (28.0 + 3*T16, "snare", 0.98, -0.10, 0),
        (28.0 + 4*T16, "open",  0.88, -0.36, 0), (28.0 + 4*T16, "kick", 0.98,  0.00, 0),
        (28.0 + 5*T16, "snare", 1.00,  0.00, 0),
    ]
    assets["k_v11_peak_waterfall"] = pack_asset("JD Kit · 1:05 Double-Time & Descending Triplet Waterfall", render_kit_pattern(kit, 174.0, 32, peak_waterfall, 0.16, 74), 0.92, 3.0)

    # (4) 1:16 Defib Reprise Bars 52..55: ADRENALINE TRIPLET BREAKBEAT -> 6-HIT QUARTER-TRIPLET HAMMER BAR!!
    reprise_trip = []
    for m_idx in range(3):  # Bars 52, 53, 54 (0..47): Twitchy triplet-driven breakbeat linked to climax ride DNA!
        b0 = m_idx * 16.0
        reprise_trip.extend([
            (b0 + 0.0,         "kick",  1.00,  0.00, 0), (b0 + 0.0,         "open" if m_idx % 2 == 0 else "ride", 0.82, 0.35, 0),
            (b0 + T8,          "ride",  0.60,  0.32, 2), (b0 + 2*T8,        "kick",  0.84,  0.00, 1),
            (b0 + 4.0,         "snare", 1.00,  0.00, 1), (b0 + 4.0,         "ride",  0.76,  0.32, 0),
            (b0 + 4.0 + T8,    "kick",  0.86,  0.00, 1), (b0 + 4.0 + 2*T8,  "kick",  0.92,  0.00, 0),
            (b0 + 4.0 + 2*T8,  "ghost", 0.44, -0.10, 1),
            (b0 + 8.0,         "ride",  0.76,  0.32, 0), (b0 + 8.0 + T8,    "rim",   0.72,  0.24, 1),
            (b0 + 8.0 + 2*T8,  "kick",  0.94,  0.00, 0),
            (b0 + 12.0,        "snare", 1.00,  0.00, 0), (b0 + 12.0,        "ride",  0.78,  0.32, 0),
            (b0 + 12.0 + T8,   "kick",  0.86,  0.00, 1), (b0 + 12.0 + 2*T8, "snare" if m_idx == 2 else "kick", 0.90, -0.08, 0),
            (b0 + 12.0 + 2*T8, "open",  0.66, -0.32, 0),
        ])
    # Bar 55 (steps 48..63): MASSIVE 6-HIT QUARTER-NOTE TRIPLET DROP-DOWN HAMMER (48.0 + k * 8/3)!!
    for k_h in range(6):
        st_h = 48.0 + k_h * T4
        reprise_trip.append((st_h, "kick",  1.00, 0.00, 0))
        reprise_trip.append((st_h, "snare", 0.94 if k_h in (0, 2, 3, 5) else 0.86, -0.06 if k_h % 2 == 0 else 0.06, 0))
        reprise_trip.append((st_h, "open",  0.82 if k_h % 2 == 0 else 0.72, 0.35 if k_h % 2 == 0 else -0.35, 0))
        if k_h >= 3:
            reprise_trip.append((st_h + T8, "ghost", 0.54, 0.12 if k_h % 2 == 0 else -0.12, 0))
    reprise_trip.append((63.0, "snare", 1.00, 0.00, 0))
    assets["k_v11_reprise_trip"] = pack_asset("JD Kit · 1:16 Triplet Adrenaline & 6-Hit Quarter-Triplet Hammer", render_kit_pattern(kit, 174.0, 64, reprise_trip, 0.16, 75), 0.92, 3.0)

    # (5) 1:16 Defib Reprise Bars 56..59: GRAND SYNTHESIS (Half-Time + Triplet Wire Storm -> Runaway Finale!)
    reprise_fin = [
        # Bar 56 (0..15): Epic Half-Time Beat 3 crush + frantic 16th-triplet snare/ride flurry underneath!
        (0.0,         "kick",  1.00,  0.00, 0), (0.0,         "open",  0.88,  0.36, 0),
        (2.0,         "ride",  0.68,  0.32, 1), (4.0,         "kick",  0.86,  0.00, 1),
        (4.0 + T8,    "ghost", 0.50, -0.12, 1), (4.0 + 2*T8,  "kick",  0.92,  0.00, 0),
        (8.0,         "snare", 1.00,  0.00, 0), (8.0,         "open",  0.84, -0.35, 0),  # GRAND HALF-TIME CRUSH!
        (8.0 + T8,    "kick",  0.84,  0.00, 1), (8.0 + 2*T8,  "snare", 0.80,  0.12, 1),
        (12.0,        "kick",  0.92,  0.00, 0), (12.0 + T16,  "ghost", 0.52, -0.10, 0),
        (12.0 + 2*T16,"snare", 0.86,  0.10, 0), (12.0 + 3*T16,"kick",  0.94,  0.00, 0),
        (12.0 + 4*T16,"snare", 0.92, -0.10, 0), (12.0 + 5*T16,"open",  0.78,  0.34, 0),
        # Bar 57 (16..31): Drives hard -> Living Fake-Out (24..27.5) -> Violent Triplet Flam Launch!
        (16.0,        "kick",  1.00,  0.00, 0), (16.0,        "open",  0.86,  0.35, 0),
        (18.0,        "ride",  0.70,  0.32, 1), (20.0,        "snare", 1.00,  0.00, 0), (20.0, "ride", 0.78, 0.32, 0),
        (22.0,        "kick",  0.94,  0.00, 0), (22.0 + T8,   "snare", 0.86, -0.08, 0),
        # 24..27.9 = living fake-out silence
        (28.0,        "kick",  0.96,  0.00, 0), (28.0,        "snare", 0.94, -0.14, 0),
        (28.0 + T8,   "snare", 0.96,  0.14, 0),
        (28.0 + 2*T8, "kick",  0.98,  0.00, 0), (28.0 + 2*T8, "open",  0.86, -0.35, 0),
        (28.0 + 5*T16,"snare", 1.00,  0.00, 0),
        # Bar 58 (32..47): Full runaway double-time + relentless triplet kicks!
        (32.0,        "kick",  1.00,  0.00, 0), (32.0,        "open",  0.86,  0.36, 0),
        (32.0 + 2*T8, "kick",  0.88,  0.00, 0), (36.0,        "snare", 1.00,  0.00, 0), (36.0, "ride", 0.78, 0.32, 0),
        (36.0 + T8,   "kick",  0.90,  0.00, 0), (36.0 + 2*T8, "kick",  0.94,  0.00, 0),
        (40.0,        "ride",  0.78,  0.32, 0), (40.0 + T8,   "snare", 0.88, -0.12, 0),
        (40.0 + 2*T8, "kick",  0.96,  0.00, 0), (44.0,        "snare", 1.00,  0.00, 0), (44.0, "open", 0.80, -0.34, 0),
        (44.0 + T8,   "snare", 0.92,  0.12, 0), (44.0 + 2*T8, "kick",  0.98,  0.00, 0),
        # Bar 59 (48..63): Staggered Quarter-Triplet + 16th-Triplet Overdrive Crash into Fibrillation!
        (48.0,        "kick",  1.00,  0.00, 0), (48.0,        "open",  0.88,  0.36, 0),
        (48.0 + T4,   "snare", 0.96, -0.10, 0), (48.0 + T4,   "kick",  0.94,  0.00, 0),
        (48.0 + 2*T4, "snare", 0.98,  0.10, 0), (48.0 + 2*T4, "open",  0.84, -0.34, 0),
        (56.0,        "kick",  1.00,  0.00, 0), (56.0,        "snare", 0.96,  0.00, 0),
        (56.0 + T8,   "snare", 0.94, -0.14, 0), (56.0 + 2*T8, "kick",  0.98,  0.00, 0),
        (60.0,        "snare", 0.98,  0.14, 0), (60.0 + T16,  "snare", 0.94, -0.14, 0),
        (60.0 + 2*T16,"kick",  1.00,  0.00, 0), (60.0 + 3*T16,"snare", 0.98,  0.10, 0),
        (60.0 + 4*T16,"open",  0.90,  0.36, 0), (60.0 + 4*T16,"kick",  1.00,  0.00, 0),
        (60.0 + 5*T16,"snare", 1.00,  0.00, 0),
    ]
    assets["k_v11_reprise_finale"] = pack_asset("JD Kit · 1:16 Half-Time Synthesis & Triplet Overdrive Finale", render_kit_pattern(kit, 174.0, 64, reprise_fin, 0.16, 76), 0.92, 3.0)

    dh_hits = [
        (0, "kick", 0.96, 0.0, 0), (0, "open", 0.80, 0.35, 0),
        (2, "snare", 0.90, 0.0, 0), (4, "kick", 0.92, 0.0, 0), (4, "rim", 0.80, -0.25, 0),
        (6, "snare", 0.94, 0.0, 0), (8, "kick", 0.88, 0.0, 0), (9, "hat", 0.70, -0.35, 0),
        (10, "kick", 0.96, 0.0, 0), (10, "open", 0.78, -0.35, 0),
        (12, "snare", 0.92, 0.0, 0), (14, "kick", 0.88, 0.0, 0),
        (16, "kick", 0.92, 0.0, 0), (16, "snare", 0.94, 0.0, 0),
        (18, "rim", 0.84, 0.3, 0), (20, "kick", 0.90, 0.0, 0),
        (22, "snare", 0.96, 0.0, 0), (23, "open", 0.74, 0.35, 0),
    ]
    assets["k_deerhoof_5_7"] = pack_asset("JD Kit · Deerhoof 5/8+7/8 Smash", render_kit_pattern(kit, 130.5, 24, dh_hits, 0.14, 91), 0.90, 3.0)

    return assets


# ==============================================================================
# 3. SCORE BUILDER
# ==============================================================================
def read_dsp_controls(path: Path) -> dict[str, tuple[str, float, float, float, float]]:
    text = path.read_text(encoding="utf-8")
    prefix = re.search(r'declare name "([^"]+)"', text)[1].replace(" ", "_")
    sliders = re.findall(r'hslider\("([^"\[]+)(?:\[[^"]*\])?"\s*,([^)]+)\)', text)
    out = {}
    for label, args in sliders:
        init, lo, hi, step = map(float, args.split(","))
        out[label] = (f"/{prefix}/{label.replace(' ', '_')}", lo, hi, step, init)
    return out


class Score:
    def __init__(self) -> None:
        self.assets = build_all_assets()
        self.notes = [defaultdict(dict) for _ in PATCHES]
        self.clips: dict[int, list[dict]] = {JDKIT: [], ENOVOX: [], TAPE: [], YAO: []}
        self.sliders = [read_dsp_controls(BANK / f"{p}.dsp") for p in PATCHES]
        self.curves: dict[tuple[int, str], dict[int, float]] = defaultdict(dict)
        self.lanes: list[dict] = []
        self.add_lane("master", "mixer", "BPM", ("bpm", 20.0, 300.0, 0.01), TEMPO)

    def add_lane(self, track: str, device: str, label: str, spec: tuple, points: dict[int, float]) -> None:
        addr, lo, hi, step = spec[:4]
        clean = {}
        for t, v in sorted(points.items()):
            tt = max(0, min(END, int(t)))
            vv = max(lo, min(hi, float(v)))
            clean[tt] = vv
        self.lanes.append(dict(
            id=f"{track}-{device}-{label}".lower().replace(" ", "-").replace(":", "-"),
            trackId=track,
            device=device,
            address=addr,
            label=label,
            min=lo,
            max=hi,
            step=step,
            scale="linear",
            mode="read",
            interpolation="linear",
            points=[dict(tick=t, value=round((v - lo) / (hi - lo), 12)) for t, v in sorted(clean.items())],
        ))

    def param(self, track_idx: int, t: int, slew: int = 0, **kwargs: float) -> None:
        for k, v in kwargs.items():
            curve = self.curves[(track_idx, k)]
            if curve and slew and t - slew > max(curve):
                curve[t - slew] = curve[max(curve)]
            curve[t] = float(v)

    def finish_curves(self) -> None:
        for (i, k), curve in self.curves.items():
            self.add_lane(IDS[i], "instrument", k, self.sliders[i][k], curve)

    def hit(self, i: int, t: int, p: int, vel: int, dur_ticks: int, respect_breaks: bool = True) -> None:
        end = min(t + max(16, int(round(dur_ticks))), END)
        if respect_breaks:
            for a, z in DRY_BREAKS:
                if a <= t < z:
                    return
                if t < a < end:
                    end = a
        if end <= t:
            return
        vel = max(1, min(127, int(round(vel))))
        by_time = self.notes[i][p]
        prev = by_time.get(t, (0, 0))
        by_time[t] = (max(prev[0], vel), max(prev[1], end))

    def note(self, i: int, bar: int, step: float, pitch: int, vel: int, dur_steps: float, respect_breaks: bool = True) -> None:
        self.hit(i, at(bar, step), pitch, vel, round(dur_steps * STEP), respect_breaks=respect_breaks)

    def chord(self, i: int, bar: int, step: float, pitches: tuple[int, ...], vel: int, dur_steps: float, strum_ticks: int = 12, gentle: bool = False) -> None:
        for idx, p in enumerate(pitches):
            if gentle:
                # Warm, balanced chill Suitcase Rhodes roll: full lower body, whisper-silky top extensions
                v_adj = vel - idx * 2
            else:
                v_adj = vel + (4 if idx >= len(pitches) - 2 else -4)
            self.hit(i, at(bar, step) + idx * strum_ticks, p, v_adj, round(dur_steps * STEP) - idx * strum_ticks)

    def clip(self, track_idx: int, bar: int, step: float, asset_key: str, max_dur_sec: float | None = None, offset_sec: float = 0.0) -> None:
        a = self.assets[asset_key]
        dur = a["frames"] / SR - offset_sec
        if max_dur_sec is not None:
            dur = min(dur, max_dur_sec)
        if dur <= 0.005:
            return
        t = at(bar, step)
        cid = f"{asset_key}-{t}-{len(self.clips[track_idx])}"
        self.clips[track_idx].append(dict(
            id=cid,
            name=a["name"],
            assetId=asset_key,
            startTick=t,
            offset=round(offset_sec, 6),
            duration=round(dur, 6),
        ))

    def build_events(self, i: int) -> list[dict]:
        ch = CHANNELS[i]
        raw = []
        for p, attacks in self.notes[i].items():
            times = sorted(attacks)
            for t, nxt in zip(times, times[1:] + [END + 16]):
                v, end = attacks[t]
                rel = min(end, nxt - 8)
                if rel <= t:
                    continue
                raw.append((t, 144, p, v))
                raw.append((rel, 128, p, 0))
        raw.sort(key=lambda x: (x[0], 0 if x[1] == 128 else 1, x[2]))
        return [
            dict(tick=t, order=j, kind="midi", channel=ch, status=st + ch - 1, data=[p, v])
            for j, (t, st, p, v) in enumerate(raw)
        ]


# ==============================================================================
# 4. MUSICAL COMPOSITION — v7 CHILL MELANCHOLIC WAKE-UP MASTER (~1:39)
# ==============================================================================
def compose_piece() -> Score:
    q = Score()

    # ------------------------------------------------------------------
    # SECTION 1A & 1B (Bars 1..8, 71.0 BPM = exact 1:2 of 142 BPM, 0:00.0..0:20.28)
    # CHILL, MELANCHOLIC "WAKE UP & REFLECTION" ON WARM VINTAGE SUITCASE RHODES!!
    # Harmonically shadowed from *By This River* WITHOUT giving away its chords or melody:
    #   Cm9 -> Abmaj9(#11) -> Fm11 -> Dbmaj9 -> Cm11 -> Bbm9 -> Am7b5 -> Abmaj9(#11)
    # ------------------------------------------------------------------
    # Warm velvety Suitcase Rhodes: low Snap (long pedal sustain + slow stereo autopan), zero Fuzz!
    q.param(CLUSTER, 0, Snap=0.05, Glass=0.34, Fuzz=0.00, Tune=0.247)
    q.param(CLUSTER, at(5), at(5) - at(1), Snap=0.06, Glass=0.38, Fuzz=0.00)
    q.param(CLUSTER, at(9) - 2, at(9) - at(7), Snap=0.14, Glass=0.46, Fuzz=0.06)

    # Whisper-soft felt ghost halo doubling only select lazy single-note melancholic sighs
    q.param(RIVER, 0, Ghost=0.72, Drift=0.48, Release=3.2, Tine=0.32)

    # Overcast morning gravity mist on PAD (ultra-dark low-passed cello breath, barely felt!)
    q.param(PAD, 0, Cutoff=210.0, Reso=0.18, Swell=0.92, Pump=0.0, PumpRate=2.4, Rise=0.0, Tune=0.247)
    q.param(PAD, at(5), at(5) - at(1), Cutoff=310.0, Reso=0.20, Swell=0.88, Rise=0.02)
    q.param(PAD, at(9), at(9) - at(5), Cutoff=520.0, Reso=0.24, Swell=0.72, Rise=0.06)

    # Pillowy warm sub-bass (zero funk slap!) entering softly at Bar 3
    q.param(BASS, 0, Scoop=0.10, Growl=0.05, Punch=0.14, Tune=0.247)
    q.param(BASS, at(9), at(9) - at(5), Scoop=0.26, Growl=0.22, Punch=0.32)

    # Quiet distant awakening prosthetic micro-glint (enters subtly in Bars 5..10)
    q.param(CHIP, 0, Bite=0.22, Bend=0.08, Spread=0.70)
    q.param(CHIP, at(9), at(9) - at(5), Bite=0.38, Bend=0.18, Spread=0.78)
    q.param(KIT, 0, Tight=0.84, Crack=0.86, Crush=0.20)

    # Cozy overcast morning bedroom air underneath Bars 1..8
    q.clip(TAPE, 1, 0.0, "r_v7_wakeup_air", max_dur_sec=20.28)

    # Lush, chill, slightly melancholic Rhodes voicings (ZERO By This River chord giveaway!)
    CM9      = (48, 55, 58, 62, 63)      # Cm9
    ABMAJ9S  = (44, 51, 55, 58, 60, 62)  # Abmaj9(#11) — aching D4 on top!
    FM11     = (41, 48, 51, 55, 56, 58)  # Fm11
    DBMAJ9   = (49, 56, 60, 63, 65)      # Dbmaj9 — overcast lo-fi melancholy
    CM11_W   = (48, 55, 58, 62, 65)      # Cm11
    BBM9     = (46, 53, 56, 60, 61)      # Bbm9 — cold minor shadow of future Bb major!
    AM7B5    = (45, 51, 55, 60, 62)      # Am7(b5, add11)
    EBADD9_G = (51, 55, 58, 62, 65)      # Eb(add9)/G — wake-up pivot
    FSUS9    = (53, 58, 60, 62, 67)      # Fsus4(add9) — leans into 13/16 Ebmaj9#11!

    # --- BAR 1 (0:00.0–0:03.38): AGILE WEIGHTLESS WAKE-UP (ZERO DRUMS, ZERO HEAVY LOW BRICK!) — Cm9 ---
    q.chord(CLUSTER, 1, 0.0,  CM9,     68, 9.8,  strum_ticks=102, gentle=True)
    # Airy mid-low PAD breath enters AFTER Beat 1 & recedes gently (no static low C2 slab!)
    q.chord(PAD,     1, 2.5,  (48, 55, 62), 46, 11.2, strum_ticks=32, gentle=True)
    # Nimble, off-kilter asymmetric right-hand Rhodes ripple (5.5, 7.0, 8.5, 11.25, 13.0)
    q.note(CLUSTER,  1, 5.5,  63, 50, 1.4)
    q.note(CLUSTER,  1, 7.0,  62, 54, 1.4)
    q.note(CLUSTER,  1, 8.5,  67, 58, 2.4)
    q.note(RIVER,    1, 8.6,  67, 42, 3.6)
    q.note(CLUSTER,  1, 11.25,65, 52, 1.8)
    q.note(CLUSTER,  1, 13.0, 62, 46, 1.6)
    # Whisper-soft high-neck bass breath entering late & fading gently (zero heaviness!)
    q.note(BASS,     1, 8.5,  48, 46, 2.6)
    q.note(BASS,     1, 11.5, 43, 52, 2.8)
    # ANTICIPATED Bar 2 chord (Abmaj9#11 lands 1.5 sixteenths early -> glides weightlessly across barline!)
    q.chord(CLUSTER, 1, 14.5, ABMAJ9S, 68, 10.2, strum_ticks=94, gentle=True)

    # --- BAR 2 (0:03.38–0:06.76): WEIGHTLESS BARLINE GLIDE + CASCADING SIGH (STILL ZERO DRUMS!) ---
    # 0.0 floats in pure sustain from the Bar 1 14.5 anticipation!
    q.chord(PAD,     2, 1.5,  (51, 55, 62), 48, 11.8, strum_ticks=30, gentle=True)
    # Soft off-grid mid-bar re-voicing at 4.5 + delicate 4-note cascading descent
    q.chord(CLUSTER, 2, 4.5,  (51, 55, 60, 62), 56, 5.2, strum_ticks=66, gentle=True)
    q.note(RIVER,    2, 7.5,  79, 34, 4.0)
    q.note(CLUSTER,  2, 9.5,  74, 54, 1.5)
    q.note(CLUSTER,  2, 10.75,72, 50, 1.6)
    q.note(CLUSTER,  2, 12.25,67, 52, 1.8)
    q.note(RIVER,    2, 12.35,67, 42, 3.4)
    q.note(CLUSTER,  2, 14.25,65, 48, 2.4)
    # Feather-soft bass pickup leaning into Bar 3 (Eb2 -> E2/F2 breath!)
    q.note(BASS,     2, 10.5, 44, 50, 2.4)
    q.note(BASS,     2, 13.75,39, 54, 1.8)

    # --- BAR 3 (0:06.76–0:10.14): AGILE INTRICATE MICRO-GROOVE + BREATHING SUB-BASS — Fm11 ---
    q.clip(JDKIT, 3, 0.0, "k_v7_chill_pulse", max_dur_sec=13.52)
    q.chord(CLUSTER, 3, 0.0,  FM11,    72, 6.2, strum_ticks=88, gentle=True)
    q.chord(PAD,     3, 1.0,  (48, 55, 58), 52, 12.5, strum_ticks=24, gentle=True)
    # Articulated, breathing bass phrase with airy middle pocket (NOT a 15-step slab!)
    q.note(BASS,     3, 0.0,  41, 64, 3.5)   # Soft grounded F2 -> then AIR!
    q.note(BASS,     3, 6.5,  39, 52, 0.9)   # Nimble ghost slide Eb2 -> F2
    q.note(BASS,     3, 7.5,  41, 66, 2.6)
    q.note(BASS,     3, 11.25,48, 52, 2.0)   # Airy upper-neck C3 -> Bb2 sigh
    q.note(BASS,     3, 13.5, 46, 48, 2.0)
    # Polyrhythmic 3+3+2 upper-voicing Rhodes comping (5.5, 8.5, 11.5) + falling ornament
    q.chord(CLUSTER, 3, 5.5,  (51, 55, 58), 54, 2.6, strum_ticks=42, gentle=True)
    q.chord(CLUSTER, 3, 8.5,  (53, 56, 60), 58, 2.6, strum_ticks=40, gentle=True)
    q.chord(CLUSTER, 3, 11.5, (56, 60, 65), 54, 3.2, strum_ticks=42, gentle=True)
    q.note(CLUSTER,  3, 12.5, 72, 54, 1.4)
    q.note(RIVER,    3, 12.6, 72, 40, 2.6)
    q.note(CLUSTER,  3, 13.75,70, 50, 1.4)
    q.note(CLUSTER,  3, 15.0, 68, 46, 1.8)

    # --- BAR 4 (0:10.14–0:13.52): GOLDEN DELAYED BARLINE BREATH (1.5) + ASYMMETRIC FLUTTER — Dbmaj9 ---
    # 0.0..1.5 leaves an intimate airy pause before Dbmaj9 slips in softly at step 1.5!
    q.chord(CLUSTER, 4, 1.5,  DBMAJ9,  70, 8.2, strum_ticks=96, gentle=True)
    q.chord(PAD,     4, 2.0,  (49, 56, 60), 54, 11.8, strum_ticks=24, gentle=True)
    # Breathing bass enters on 1.5, rests mid-bar, then nimble 4-note chromatic turnaround
    q.note(BASS,     4, 1.5,  37, 64, 4.2)
    q.note(BASS,     4, 9.25, 44, 50, 1.6)
    q.note(BASS,     4, 11.0, 43, 60, 1.6)
    q.note(BASS,     4, 12.75,41, 56, 1.6)
    q.note(BASS,     4, 14.5, 39, 66, 1.4)
    # Intricate fragile 5-note asymmetric broken-chord flutter (6.5, 8.0, 9.25, 11.0, 13.25)
    q.note(CLUSTER,  4, 6.5,  65, 64, 1.6)
    q.note(CLUSTER,  4, 8.0,  63, 50, 1.4)
    q.note(CLUSTER,  4, 9.25, 72, 60, 1.8)
    q.note(RIVER,    4, 9.35, 72, 42, 3.0)
    q.note(CLUSTER,  4, 11.0, 70, 54, 2.0)
    q.note(CLUSTER,  4, 13.25,68, 48, 2.4)

    # --- BARS 5..8 (2/4 x 4 = 2 smooth 4/4 bars @ 71 BPM, 0:13.52–0:20.28): ---
    # ELASTIC SYNCOPATED CHROMATIC DESCENT (Barline Anticipations + 3+3 Limp Hints + Breathing Low-End!)
    # Bar 5: Cm11 (0.0) -> agile comp tap (4.5) -> Bbm9 ANTICIPATES Bar 6 at step 7.0!
    q.chord(CLUSTER, 5, 0.0,  CM11_W,  74, 5.2, strum_ticks=74, gentle=True)
    q.chord(CLUSTER, 5, 4.5,  (55, 58, 62), 54, 2.2, strum_ticks=36, gentle=True)
    q.note(BASS,     5, 0.0,  36, 70, 3.4)   # Agile short C2 -> airy breath!
    q.note(BASS,     5, 4.5,  43, 56, 2.0)   # G2 upper hop
    q.chord(PAD,     5, 0.5,  (48, 55, 58), 54, 6.8, strum_ticks=18, gentle=True)
    q.note(CLUSTER,  5, 3.0,  67, 56, 1.8)
    q.note(CHIP,     5, 3.0,  72, 42, 0.35)
    q.note(CHIP,     5, 6.0,  75, 46, 0.35)
    # Anticipate Bar 6 Bbm9 cleanly at Bar 5 step 7.0 (matching kick + open hat at step 39.0!)
    q.chord(CLUSTER, 5, 7.0,  BBM9,    74, 7.2, strum_ticks=68, gentle=True)
    q.note(BASS,     5, 7.0,  34, 70, 4.4)

    # Bar 6: Bbm9 floats weightlessly across 0.0! Shimmering 3-note reply + nimble bass pickup
    q.chord(PAD,     6, 1.0,  (46, 53, 60), 56, 6.4, strum_ticks=18, gentle=True)
    q.note(CLUSTER,  6, 2.5,  65, 56, 1.5)
    q.note(RIVER,    6, 2.6,  65, 42, 3.0)
    q.note(CLUSTER,  6, 4.0,  63, 52, 1.5)
    q.note(CLUSTER,  6, 5.5,  61, 50, 2.2)
    q.note(BASS,     6, 5.5,  41, 58, 2.2)   # F2 pickup into A2!
    q.note(CHIP,     6, 2.0,  69, 44, 0.35)
    q.note(CHIP,     6, 5.5,  74, 48, 0.35)

    # Bar 7: Am7(b5, add11) -> asymmetric 3+3 echo (0.0, 3.0, 6.0) -> Abmaj9#11 ANTICIPATES Bar 8 at 7.0!
    q.chord(CLUSTER, 7, 0.0,  AM7B5,   76, 2.8, strum_ticks=62, gentle=True)
    q.chord(CLUSTER, 7, 3.0,  (51, 55, 60, 62), 62, 2.6, strum_ticks=44, gentle=True)
    q.note(BASS,     7, 0.0,  45, 72, 2.8)
    q.note(BASS,     7, 3.5,  48, 58, 1.8)   # C3 agile leap
    q.note(BASS,     7, 6.0,  45, 62, 0.9)
    q.chord(PAD,     7, 0.5,  (45, 51, 60), 58, 6.8, strum_ticks=18, gentle=True)
    q.note(CHIP,     7, 3.0,  71, 52, 0.35)
    q.note(CHIP,     7, 6.0,  76, 56, 0.35)
    # Anticipate Bar 8 Abmaj9(#11) at Bar 7 step 7.0 (matching kick + open hat at step 55.0!)
    q.chord(CLUSTER, 7, 7.0,  ABMAJ9S, 80, 7.4, strum_ticks=64, gentle=True)
    q.note(BASS,     7, 7.0,  44, 74, 3.8)

    # Bar 8: Abmaj9(#11) floats across 0.0 -> nimble ascending sparkles spilling into Bar 9's 142 BPM motif!
    q.chord(PAD,     8, 0.5,  (44, 51, 58), 62, 7.0, strum_ticks=18, gentle=True)
    q.note(CLUSTER,  8, 2.25, 70, 56, 1.4)
    q.note(CLUSTER,  8, 3.75, 72, 60, 1.4)
    q.note(CLUSTER,  8, 5.0,  74, 64, 1.4)
    q.note(RIVER,    8, 5.1,  74, 48, 3.2)
    q.note(CLUSTER,  8, 6.25, 77, 68, 1.8)
    q.note(BASS,     8, 4.5,  44, 68, 1.8)
    q.note(BASS,     8, 6.5,  44, 74, 1.4)   # Crisp pickup stepping down Ab -> G at Bar 9!
    q.note(CHIP,     8, 2.0,  72, 56, 0.35)
    q.note(CHIP,     8, 4.5,  76, 60, 0.35)
    q.note(CHIP,     8, 6.5,  79, 64, 0.35)
    q.clip(TAPE,     8, 2.5, "r_v4_mirage_rev", max_dur_sec=1.35)

    # ------------------------------------------------------------------
    # SECTION 1C (Bars 9..16, 8 FULL BARS @ 142.0 BPM = EXACT 1:2!, 0:20.28..0:33.80)
    # EXPANDED 8-BAR A -> A' WAKE-UP MOTIF DEVELOPMENT:
    #   Phrase A (Bars 9..12): Beloved awake Rhodes motif + flowing bass + inner whisper -> silky turnaround!
    #   Phrase A' (Bars 13..16): Elevated upper-octave harmony + Thundercat bass agility + deepened Fm11/Dbmaj9#11
    #     answer + soaring inner voice + Bar 16 asymmetric `3+3+3+3+4` pre-limp launch into 13/16!
    # ------------------------------------------------------------------
    FM9_W       = (53, 56, 60, 63, 67)      # Fm9 bittersweet turn inside Bar 10
    G7SUS_B9    = (55, 60, 62, 63, 67)      # G7sus4(b9) Bar 12 silky turnaround into A'
    EBMAJ9S_V10 = (51, 58, 62, 65, 69)      # Ebmaj9(#11) elevated shimmer in Bar 13
    FM11_V10    = (53, 56, 60, 63, 65, 67)  # Fm11 rich answer in Bar 14
    DBMAJ9S_V10 = (49, 56, 60, 63, 67)      # Dbmaj9(#11) aching late-Bar 14 color!
    D7SUS_B9    = (50, 55, 58, 60, 63)      # D7sus4(b9) pre-limp tension
    D7ALT_V8    = (50, 54, 60, 63, 70)      # D7alt launch into 13/16!

    q.param(CLUSTER, at(9),  2, Snap=0.18, Glass=0.48, Fuzz=0.08)
    q.param(CLUSTER, at(13), at(13) - at(9), Snap=0.22, Glass=0.56, Fuzz=0.15)
    q.param(CLUSTER, at(15), at(15) - at(13), Snap=0.26, Glass=0.62, Fuzz=0.24)
    q.param(CLUSTER, at(16, 12.0), at(16, 12.0) - at(15), Snap=0.32, Glass=0.66, Fuzz=0.32)
    q.param(BASS,    at(9),  2, Scoop=0.34, Growl=0.28, Punch=0.40)
    q.param(BASS,    at(13), at(13) - at(9), Scoop=0.40, Growl=0.34, Punch=0.46)
    q.param(BASS,    at(16), at(16) - at(13), Scoop=0.44, Growl=0.44, Punch=0.54)
    q.param(PAD,     at(11), at(11) - at(9), Cutoff=720.0, Reso=0.26, Swell=0.66, Rise=0.10)
    q.param(PAD,     at(15), at(15) - at(11), Cutoff=1080.0, Reso=0.32, Swell=0.56, Rise=0.16)
    q.param(RIVER,   at(9),  2, Ghost=0.58, Drift=0.36, Release=2.2, Tine=0.44)
    q.param(RIVER,   at(13), at(13) - at(9), Ghost=0.46, Drift=0.28, Release=1.8, Tine=0.56)
    q.param(VOICE,   at(10), 2, Open=0.48, Front=0.52, Tract=1.02, Nasal=0.22, Chain=0.12,
            Glottis=0.20, Bite=0.10, StepDepth=0.0, Jitter=0.08, Tune=0.247, Vib=0.52)
    q.param(VOICE,   at(13), at(13) - at(10), Open=0.58, Front=0.58, Chain=0.18, Glottis=0.26, Vib=0.60)
    q.param(VOICE,   at(16), at(16) - at(13), Open=0.66, Front=0.62, Chain=0.24, Glottis=0.32, Vib=0.66)

    q.clip(JDKIT, 9,  0.0, "k_v8_wakeup_4bar", max_dur_sec=6.761)
    q.clip(JDKIT, 13, 0.0, "k_v10_wakeup_A2",  max_dur_sec=6.761)

    # Bar 9 (0:20.28–0:21.97): Eb(add9)/G — Motif Statement + Awake Right-Hand Question + Flowing Bass
    q.chord(CLUSTER, 9,  0.0, EBADD9_G, 84, 5.4, strum_ticks=36, gentle=True)
    q.chord(CLUSTER, 9,  6.0, EBADD9_G, 86, 4.4, strum_ticks=28, gentle=True)
    q.chord(CLUSTER, 9, 11.0, EBADD9_G, 88, 4.6, strum_ticks=24, gentle=True)
    # Right-hand waking melodic motif (F4 -> G4 -> Bb4 -> G4) + faint ghost double
    q.note(CLUSTER,  9,  2.0, 65, 76, 2.5)
    q.note(CLUSTER,  9,  5.0, 67, 80, 2.5)
    q.note(CLUSTER,  9,  8.0, 70, 84, 4.0)
    q.note(RIVER,    9,  8.1, 70, 44, 4.4)
    q.note(CLUSTER,  9, 13.0, 67, 78, 2.6)
    # Flowing melodic bass line (G2 -> Bb2 -> F2 -> G2)
    q.note(BASS,     9,  0.0, 43, 86, 5.2)
    q.note(BASS,     9,  6.0, 46, 82, 3.6)
    q.note(BASS,     9, 10.0, 41, 84, 2.8)
    q.note(BASS,     9, 13.0, 43, 88, 2.8)
    q.chord(PAD,     9,  0.0, (43, 51, 58, 62), 66, 15.4, strum_ticks=16)
    q.note(CHIP,     9,  3.0, 74, 58, 0.35)
    q.note(CHIP,     9, 11.0, 77, 62, 0.35)

    # Bar 10 (0:21.97–0:23.66): Fsus4(add9) -> Fm9 — Conversational Answer + Whisper Inner Voice
    q.chord(CLUSTER, 10,  0.0, FSUS9,   86, 5.4, strum_ticks=32, gentle=True)
    q.chord(CLUSTER, 10,  6.0, FSUS9,   88, 4.6, strum_ticks=26, gentle=True)
    q.chord(CLUSTER, 10, 11.0, FM9_W,   90, 4.8, strum_ticks=24, gentle=True)
    # Right-hand conversational answer (G4 -> C5 -> Bb4 -> Ab4)
    q.note(CLUSTER,  10,  2.0, 67, 80, 2.5)
    q.note(CLUSTER,  10,  5.0, 72, 86, 3.2)
    q.note(RIVER,    10,  5.1, 72, 48, 3.6)
    q.note(CLUSTER,  10,  9.0, 70, 82, 2.2)
    q.note(CLUSTER,  10, 12.0, 68, 84, 3.6)
    # Whisper inner thought forming on VOICE
    q.note(VOICE,    10,  5.0, 72, 62, 5.6)
    q.note(VOICE,    10, 11.5, 68, 60, 4.2)
    # Flowing walking bass (F2 -> C3 -> G2 -> F2 -> Eb2)
    q.note(BASS,     10,  0.0, 41, 88, 3.8)
    q.note(BASS,     10,  4.0, 48, 78, 1.8)
    q.note(BASS,     10,  6.0, 43, 84, 3.8)
    q.note(BASS,     10, 10.0, 41, 86, 3.2)
    q.note(BASS,     10, 13.5, 39, 86, 2.3)
    q.chord(PAD,     10,  0.0, (41, 53, 58, 63), 70, 15.4, strum_ticks=14)
    q.note(CHIP,     10,  3.0, 76, 62, 0.35)
    q.note(CHIP,     10,  9.0, 79, 66, 0.35)
    q.note(CHIP,     10, 14.0, 74, 64, 0.35)

    # Bar 11 (0:23.66–0:25.35): Cm11 -> Abmaj9(#11) — Urgent Double-Time Callback & Climbing Lift!
    q.chord(CLUSTER, 11,  0.0, CM11_W,  90, 5.4, strum_ticks=26, gentle=True)
    q.chord(CLUSTER, 11,  6.0, CM11_W,  92, 4.6, strum_ticks=22, gentle=True)
    q.chord(CLUSTER, 11, 11.0, ABMAJ9S, 94, 4.8, strum_ticks=22, gentle=True)
    # Right-hand developed climbing answer (Bb4 -> C5 -> D5 -> C5 -> Bb4)
    q.note(CLUSTER,  11,  2.0, 70, 86, 2.4)
    q.note(CLUSTER,  11,  5.0, 72, 90, 2.6)
    q.note(CLUSTER,  11,  8.0, 74, 94, 3.4)
    q.note(RIVER,    11,  8.1, 74, 54, 3.8)
    q.note(CLUSTER,  11, 12.0, 72, 88, 2.0)
    q.note(CLUSTER,  11, 14.0, 70, 86, 2.0)
    # Inner voice rises urgently with the melody
    q.note(VOICE,    11,  2.0, 70, 68, 5.6)
    q.note(VOICE,    11,  8.0, 74, 74, 4.0)
    q.note(VOICE,    11, 12.0, 72, 70, 3.6)
    # Active driving bass (C2 -> G2 -> Bb2 -> Ab2 -> G2)
    q.note(BASS,     11,  0.0, 36, 92, 3.8)
    q.note(BASS,     11,  4.0, 43, 84, 1.8)
    q.note(BASS,     11,  6.0, 46, 88, 4.6)
    q.note(BASS,     11, 11.0, 44, 92, 3.2)
    q.note(BASS,     11, 14.5, 43, 88, 1.4)
    q.chord(PAD,     11,  0.0, (48, 55, 58, 62, 67), 74, 15.4, strum_ticks=12)
    # Electronic prosthetic servos chattering closer!
    for st, cp, cv in [(3.0, 74, 68), (6.5, 77, 72), (9.0, 79, 76), (12.5, 76, 74), (14.5, 81, 78)]:
        q.note(CHIP, 11, st, cp, cv, 0.35)
    q.clip(YAO,      11, 12.0, "y_triple", max_dur_sec=0.40)

    # Bar 12 (0:25.35–0:27.04): Silky Mid-Phrase Turnaround (D7sus4(b9) -> Fm9/Ab -> G7sus4(b9)) into Phrase A'!
    q.chord(CLUSTER, 12,  0.0, D7SUS_B9, 88, 5.4, strum_ticks=26, gentle=True)
    q.chord(CLUSTER, 12,  6.0, D7SUS_B9, 90, 3.6, strum_ticks=22, gentle=True)
    q.chord(CLUSTER, 12, 10.0, FM9_W,    90, 2.8, strum_ticks=20, gentle=True)
    q.chord(CLUSTER, 12, 13.0, G7SUS_B9, 92, 3.0, strum_ticks=18, gentle=True)
    # Graceful melodic turnaround stepping up into Bar 13's elevated A' statement!
    q.note(CLUSTER,  12,  1.5, 74, 84, 2.4)
    q.note(CLUSTER,  12,  4.5, 72, 86, 2.6)
    q.note(CLUSTER,  12,  8.0, 70, 88, 2.4)
    q.note(CLUSTER,  12, 11.0, 68, 86, 2.0)
    q.note(CLUSTER,  12, 13.5, 67, 88, 2.2)
    q.note(VOICE,    12,  1.5, 74, 68, 5.8)
    q.note(VOICE,    12,  8.0, 70, 70, 6.2)
    # Agile turnaround bass (D2 -> C2 -> Ab2 -> G2 -> G3 octave hop into Bar 13!)
    q.note(BASS,     12,  0.0, 38, 88, 5.2)
    q.note(BASS,     12,  6.0, 36, 86, 3.6)
    q.note(BASS,     12, 10.0, 44, 88, 2.8)
    q.note(BASS,     12, 13.0, 43, 90, 1.8)
    q.note(BASS,     12, 15.0, 55, 82, 1.0)
    q.chord(PAD,     12,  0.0, (50, 55, 60, 63), 72, 15.4, strum_ticks=12)
    for st, cp, cv in [(3.0, 74, 64), (9.0, 77, 68), (13.5, 79, 70)]:
        q.note(CHIP, 12, st, cp, cv, 0.35)

    # --- PHRASE A' (Bars 13..16, 0:27.04–0:33.80): ELEVATED HARMONY, AGILE BASS & PRE-LIMP CLIMAX! ---
    # Bar 13 (0:27.04–0:28.73): Eb(add9)/G -> Ebmaj9(#11) — Elevated Singing Motif Statement!
    q.chord(CLUSTER, 13,  0.0, EBADD9_G,    90, 5.4, strum_ticks=28, gentle=True)
    q.chord(CLUSTER, 13,  6.0, EBADD9_G,    92, 4.6, strum_ticks=24, gentle=True)
    q.chord(CLUSTER, 13, 11.0, EBMAJ9S_V10, 94, 4.8, strum_ticks=22, gentle=True)
    # Elevated right-hand singing motif (Bb4 -> C5 -> D5 -> F5 -> D5) + bell harmony on RIVER!
    q.note(CLUSTER,  13,  2.0, 70, 86, 2.4)
    q.note(CLUSTER,  13,  5.0, 72, 90, 2.2)
    q.note(CLUSTER,  13,  7.5, 74, 94, 2.8)
    q.note(RIVER,    13,  7.6, 69, 54, 3.2)
    q.note(CLUSTER,  13, 10.5, 77, 96, 2.8)
    q.note(RIVER,    13, 10.6, 74, 58, 3.4)
    q.note(CLUSTER,  13, 13.5, 74, 90, 2.4)
    # Warm soaring inner VOICE singing in harmony
    q.note(VOICE,    13,  2.0, 70, 72, 5.2)
    q.note(VOICE,    13,  7.5, 74, 76, 3.0)
    q.note(VOICE,    13, 10.5, 77, 78, 5.2)
    # Agile Thundercat-inflected octave-pop bass (G2 -> G3 -> F2 -> G2 -> Bb2 -> A2)
    q.note(BASS,     13,  0.0, 43, 92, 3.2)
    q.note(BASS,     13,  3.5, 55, 80, 1.8)
    q.note(BASS,     13,  6.0, 41, 88, 2.6)
    q.note(BASS,     13,  9.0, 43, 90, 2.2)
    q.note(BASS,     13, 11.5, 46, 92, 2.2)
    q.note(BASS,     13, 14.0, 45, 88, 1.8)
    q.chord(PAD,     13,  0.0, (43, 51, 58, 62, 69), 74, 15.4, strum_ticks=12)
    for st, cp, cv in [(3.0, 76, 66), (7.5, 79, 70), (12.0, 81, 72)]:
        q.note(CHIP, 13, st, cp, cv, 0.35)

    # Bar 14 (0:28.73–0:30.42): Fsus4(add9) -> Fm11 -> Dbmaj9(#11) — Deepened Heart-Wrenching Answer!
    q.chord(CLUSTER, 14,  0.0, FSUS9,       92, 5.0, strum_ticks=26, gentle=True)
    q.chord(CLUSTER, 14,  5.5, FSUS9,       92, 3.6, strum_ticks=22, gentle=True)
    q.chord(CLUSTER, 14,  9.5, FM11_V10,    94, 3.2, strum_ticks=20, gentle=True)
    q.chord(CLUSTER, 14, 13.0, DBMAJ9S_V10, 96, 3.0, strum_ticks=20, gentle=True)
    # Singing high answer (C5 -> F5 -> Eb5 -> C5 -> Ab4 -> G4)
    q.note(CLUSTER,  14,  1.5, 72, 88, 2.6)
    q.note(CLUSTER,  14,  4.5, 77, 96, 3.2)
    q.note(RIVER,    14,  4.6, 72, 58, 3.6)
    q.note(CLUSTER,  14,  8.0, 75, 92, 2.2)
    q.note(CLUSTER,  14, 10.5, 72, 90, 2.2)
    q.note(CLUSTER,  14, 13.0, 68, 88, 1.6)
    q.note(CLUSTER,  14, 14.75,67, 86, 1.4)
    q.note(VOICE,    14,  4.5, 77, 78, 3.4)
    q.note(VOICE,    14,  8.0, 75, 76, 4.6)
    q.note(VOICE,    14, 13.0, 72, 74, 2.8)
    # Agile walking bass (F2 -> C3 -> G2 -> F2 -> Eb2 -> Db2)
    q.note(BASS,     14,  0.0, 41, 92, 3.4)
    q.note(BASS,     14,  3.5, 48, 82, 1.8)
    q.note(BASS,     14,  5.5, 43, 88, 3.4)
    q.note(BASS,     14,  9.5, 41, 90, 2.0)
    q.note(BASS,     14, 11.5, 39, 88, 1.4)
    q.note(BASS,     14, 13.0, 37, 94, 2.8)
    q.chord(PAD,     14,  0.0, (41, 53, 56, 63, 67), 76, 15.4, strum_ticks=12)
    for st, cp, cv in [(2.5, 75, 68), (6.5, 78, 72), (10.5, 80, 74), (14.0, 77, 74)]:
        q.note(CHIP, 14, st, cp, cv, 0.35)

    # Bar 15 (0:30.42–0:32.11): Cm11 -> Abmaj9(#11) -> Am7b5 — High-Energy Callback & Polyrhythmic Surge!
    q.chord(CLUSTER, 15,  0.0, CM11_W,  94, 4.6, strum_ticks=22, gentle=True)
    q.chord(CLUSTER, 15,  5.0, CM11_W,  94, 3.2, strum_ticks=20, gentle=True)
    q.chord(CLUSTER, 15,  8.5, ABMAJ9S, 96, 3.2, strum_ticks=20, gentle=True)
    q.chord(CLUSTER, 15, 12.0, AM7B5,   98, 3.8, strum_ticks=18, gentle=True)
    # Climbing melody to pre-gallop apex (Bb4 -> C5 -> D5 -> Eb5 -> F5 -> Eb5)
    q.note(CLUSTER,  15,  1.5, 70, 90, 2.2)
    q.note(CLUSTER,  15,  4.0, 72, 92, 2.2)
    q.note(CLUSTER,  15,  6.5, 74, 96, 2.2)
    q.note(CLUSTER,  15,  9.0, 75, 98, 2.2)
    q.note(RIVER,    15,  9.1, 70, 60, 3.0)
    q.note(CLUSTER,  15, 11.5, 77, 100, 2.2)
    q.note(CLUSTER,  15, 14.0, 75, 96, 1.9)
    q.note(VOICE,    15,  1.5, 70, 76, 4.8)
    q.note(VOICE,    15,  6.5, 74, 80, 4.8)
    q.note(VOICE,    15, 11.5, 77, 84, 4.2)
    # Driving ascending bass (C2 -> Eb2 -> G2 -> Ab2 -> A2)
    q.note(BASS,     15,  0.0, 36, 94, 3.2)
    q.note(BASS,     15,  3.5, 39, 88, 1.4)
    q.note(BASS,     15,  5.0, 43, 92, 3.2)
    q.note(BASS,     15,  8.5, 44, 94, 3.2)
    q.note(BASS,     15, 12.0, 45, 96, 3.8)
    q.chord(PAD,     15,  0.0, (48, 55, 58, 63, 67), 78, 15.4, strum_ticks=12)
    for st, cp, cv in [(3.0, 76, 72), (6.0, 79, 76), (9.0, 81, 80), (11.5, 78, 78), (13.5, 82, 82), (15.0, 84, 84)]:
        q.note(CHIP, 15, st, cp, cv, 0.35)
    q.clip(YAO,      15, 12.0, "y_triple", max_dur_sec=0.40)

    # Bar 16 (0:32.11–0:33.80): D7sus4(b9) -> D7alt — ASYMMETRIC 3+3+3+3+4 PRE-LIMP LAUNCH INTO 13/16!!
    q.chord(CLUSTER, 16,  0.0, D7SUS_B9, 94, 2.8, strum_ticks=18, gentle=True)
    q.chord(CLUSTER, 16,  3.0, D7SUS_B9, 96, 2.8, strum_ticks=16, gentle=True)
    q.chord(CLUSTER, 16,  6.0, D7ALT_V8, 98, 2.8, strum_ticks=16, gentle=True)
    q.chord(CLUSTER, 16,  9.0, D7ALT_V8, 100, 4.2, strum_ticks=14, gentle=True)
    # Tight syncopated pre-limp melodic descent (D5 -> C5 -> Bb4 -> A4)
    q.note(CLUSTER,  16,  0.0, 74, 92, 2.4)
    q.note(CLUSTER,  16,  3.0, 72, 94, 2.4)
    q.note(CLUSTER,  16,  6.0, 70, 96, 2.4)
    q.note(CLUSTER,  16,  9.0, 69, 98, 3.6)
    q.note(VOICE,    16,  0.0, 74, 80, 5.6)
    q.note(VOICE,    16,  6.0, 70, 82, 5.6)
    # Bass locks onto the exact 3+3+3 pre-limp stride -> steps into Bar 17 Eb!
    for st, bp, bv, bd in [(0.0, 38, 96, 2.6), (3.0, 38, 94, 2.6), (6.0, 38, 98, 2.6), (9.0, 38, 100, 2.8), (12.0, 38, 96, 3.2)]:
        q.note(BASS, 16, st, bp, bv, bd)
    q.chord(PAD,     16,  0.0, (50, 54, 60, 63, 69), 80, 13.0, strum_ticks=12)
    q.clip(TAPE,     16, 11.0, "r_v4_air_suck", max_dur_sec=0.55)
    for st, cp, cv in [(3.0, 78, 78), (6.0, 81, 82), (9.0, 83, 86), (12.0, 80, 84), (14.0, 85, 88)]:
        q.note(CHIP, 16, st, cp, cv, 0.35)
    q.note(KIT,      16, 10.5, 62, 86, 1.8)
    q.note(KIT,      16, 13.0, 56, 94, 2.4)

    # ------------------------------------------------------------------
    # SECTION 2 (Bars 11..25, 0:22.32..0:36.59)
    # THE BIONIC-LIMPING GALLOP BUILD-UP (13/16 -> 11/16 -> 9/16 -> 7/16 -> 5/16 @ 142->182 BPM!)
    # ------------------------------------------------------------------
    q.clip(JDKIT, 17, 0.0, "k_v4_bionic_gallop", max_dur_sec=tick_to_sec(at(31)) - tick_to_sec(at(17)) + 0.04)

    q.param(CHIP, at(17), 2, Bite=0.52, Bend=0.22, Spread=0.78)
    q.param(CHIP, at(21), at(21) - at(17), Bite=0.72, Bend=0.54, Spread=0.92)
    q.param(CHIP, at(30), at(30) - at(21), Bite=0.94, Bend=0.88, Spread=1.00)
    q.param(KIT, at(17), 2, Tight=0.88, Crack=0.90, Crush=0.22)
    q.param(KIT, at(30), at(30) - at(17), Tight=0.94, Crack=0.98, Crush=0.44)

    for idx, b in enumerate(range(17, 21)):  # 13/16
        q.note(CHIP, b, 3.0,  64, 78 + idx * 6, 0.35)
        q.note(CHIP, b, 3.5,  67, 66 + idx * 6, 0.30)
        q.note(CHIP, b, 5.0,  60, 58 + idx * 5, 0.35)
        q.note(CHIP, b, 9.0,  71, 84 + idx * 6, 0.40)
        q.note(CHIP, b, 9.5,  76, 70 + idx * 6, 0.35)
        q.note(CHIP, b, 11.0, 66, 74 + idx * 6, 0.40)
        q.note(CHIP, b, 12.0, 74, 82 + idx * 7, 0.50)
        if idx >= 2:
            q.note(KIT, b, 10.5, 54 + idx * 2, 70 + idx * 8, 1.8)

    for idx, b in enumerate(range(21, 25)):  # 11/16
        q.note(CHIP, b, 3.0,  66, 90 + idx * 4, 0.35)
        q.note(CHIP, b, 3.5,  70, 78 + idx * 5, 0.30)
        q.note(CHIP, b, 5.0,  73, 86 + idx * 5, 0.40)
        q.note(CHIP, b, 7.0,  65, 92 + idx * 5, 0.35)
        q.note(CHIP, b, 7.5,  78 + idx, 82 + idx * 5, 0.35)
        q.note(CHIP, b, 8.5,  75 + idx, 94 + idx * 5, 0.45)
        q.note(CHIP, b, 10.0, 68, 90 + idx * 5, 0.40)
        q.note(KIT, b, 7.0, 56 + idx * 3, 78 + idx * 8, 1.8)
        if idx >= 2:
            q.note(KIT, b, 9.5, 62 + idx * 3, 86 + idx * 8, 1.4)

    for idx, b in enumerate(range(25, 27)):  # 9/16
        q.note(CHIP, b, 3.0, 72 + idx * 2, 98, 0.45)
        q.note(CHIP, b, 6.0, 76 + idx * 2, 102, 0.45)
        q.note(CHIP, b, 8.0, 80, 106, 0.45)
        q.note(KIT, b, 5.0, 62 + idx * 4, 92, 1.8)
        q.note(KIT, b, 7.0, 68 + idx * 4, 98, 1.8)
    for idx, b in enumerate(range(27, 29)):  # 7/16
        q.note(CHIP, b, 2.0, 75, 104, 0.40)
        q.note(CHIP, b, 4.0, 79, 108, 0.40)
        q.note(CHIP, b, 6.0, 83, 112, 0.45)
        q.note(KIT, b, 3.0, 66 + idx * 4, 98, 1.8)
        q.note(KIT, b, 5.0, 72 + idx * 4, 106, 1.8)
    for idx, b in enumerate(range(29, 31)):  # 5/16
        q.note(CHIP, b, 1.0, 80, 110, 0.35)
        q.note(CHIP, b, 3.0, 84, 116, 0.40)
        q.note(KIT, b, 2.0, 70 + idx * 4, 108, 1.8)
        q.note(KIT, b, 3.5, 76 + idx * 4, 116, 1.4)

    q.param(PAD, at(17), 2, Cutoff=480.0, Reso=0.34, Swell=0.72, Pump=0.0, PumpRate=2.8, Rise=0.10, Tune=0.247)
    q.param(PAD, at(21), at(21) - at(17), Cutoff=1650.0, Reso=0.46, Swell=0.46, Rise=0.34)
    q.param(PAD, at(25), at(25) - at(21), Cutoff=4600.0, Reso=0.58, Swell=0.24, Rise=0.64)
    q.param(PAD, at(31) - 1, at(31) - at(25), Cutoff=10600.0, Reso=0.72, Swell=0.10, Rise=0.98)
    q.param(RIVER, at(17), 2, Ghost=0.52, Drift=0.34, Release=1.4, Tine=0.45)

    BU_CHORDS = [
        (51, 55, 58, 62, 69), (51, 55, 58, 62, 69), (53, 57, 60, 62, 67), (55, 58, 62, 65, 69),
        (52, 57, 61, 64, 67), (51, 58, 62, 65, 70), (53, 60, 64, 67, 72), (55, 62, 65, 69, 74),
        (51, 58, 62, 65, 70), (53, 60, 64, 67, 72), (55, 62, 65, 69, 74), (54, 60, 62, 66, 75),
        (54, 60, 62, 66, 75), (54, 60, 62, 66, 78),
    ]
    BU_ROOTS = [39, 39, 41, 43, 37, 39, 41, 43, 39, 41, 43, 38, 38, 38]

    q.param(BASS, at(17), 2, Scoop=0.34, Growl=0.38, Punch=0.52)
    q.param(BASS, at(21), at(21) - at(17), Scoop=0.38, Growl=0.45, Punch=0.62)
    q.param(BASS, at(30), at(30) - at(21), Growl=0.82, Punch=0.74)

    for idx, b in enumerate(range(17, 31)):
        bs = bar_steps(b)
        r = BU_ROOTS[idx]
        q.chord(PAD, b, 0.0, BU_CHORDS[idx], 76 + idx * 3, bs - 0.3, strum_ticks=12)
        if b <= 20:
            # UNBROKEN ENERGY HANDOFF: keep warm flesh-leg bass pulsing on 0.0 & 6.0 + receding Rhodes echo in Bars 13..14!
            q.note(RIVER, b, 0.0, r + 12, 64, 8.0)
            q.chord(RIVER, b, 6.0, BU_CHORDS[idx][2:], 58, 6.0, 24)
            q.note(BASS, b, 0.0, r, 82 + idx * 3, 4.4)
            q.note(BASS, b, 6.0, r, 78 + idx * 3, 4.2)
            if b <= 18:
                q.chord(CLUSTER, b, 0.0, BU_CHORDS[idx][:4], 72 - idx * 8, 4.2, strum_ticks=18, gentle=True)
                q.chord(CLUSTER, b, 6.0, BU_CHORDS[idx][:4], 66 - idx * 8, 4.0, strum_ticks=18, gentle=True)
        elif b <= 24:
            for st, oct_up, dur in [(0.0, 0, 2.4), (3.0, 12, 2.0), (6.0, 0, 1.8), (8.0, 12, 1.5), (9.5, 7, 1.3)]:
                q.note(BASS, b, st, r + oct_up, 94 + idx * 2, dur)
        elif b <= 26:
            for st, oct_up, dur in [(0.0, 0, 2.2), (3.0, 12, 1.6), (5.0, 0, 1.6), (7.0, 12, 1.6)]:
                q.note(BASS, b, st, r + oct_up, 104, dur)
        elif b <= 28:
            for st, oct_up, dur in [(0.0, 0, 2.2), (3.0, 12, 1.6), (5.0, 7, 1.6)]:
                q.note(BASS, b, st, r + oct_up, 108, dur)
        else:
            q.note(BASS, b, 0.0, r, 114, 2.4)
            q.note(BASS, b, 3.0, r + 12, 116, 1.8)

    q.clip(TAPE, 17, 0.0, "r_v4_mirage_rev", max_dur_sec=1.90)
    q.clip(TAPE, 19, 3.0, "r_v4_mirage_rev", max_dur_sec=1.90)
    q.clip(YAO,  17, 0.0, "y_chant_loop", max_dur_sec=2.80)
    q.clip(YAO,  20, 0.0, "y_chant_loop", max_dur_sec=2.80)
    q.clip(YAO,  23, 0.0, "y_chant_loop", max_dur_sec=2.80)
    q.clip(YAO,  26, 0.0, "y_chant_fast", max_dur_sec=1.42)
    q.clip(YAO,  28, 0.0, "y_chant_fast", max_dur_sec=1.42)

    q.param(VOICE, at(18), 4, Open=0.58, Front=0.44, Tract=1.00, Nasal=0.18, Chain=0.18,
            Glottis=0.28, Bite=0.14, StepDepth=0.0, Jitter=0.08, Tune=0.247, Vib=0.68)
    q.param(VOICE, at(23), at(23) - at(18), Open=0.78, Front=0.68, Chain=0.40, Glottis=0.44)
    q.param(VOICE, at(30), at(30) - at(23), Open=0.90, Front=0.82, Tract=0.86, Chain=0.72, Glottis=0.64, Vib=0.78)
    bu_mel = [
        (18, 0.0, 62, 74, 6.0), (18, 6.0, 65, 78, 6.5),
        (19, 0.0, 67, 82, 6.0), (19, 6.0, 69, 86, 6.5),
        (20, 0.0, 70, 88, 6.0), (20, 6.0, 69, 86, 6.5),
        (21, 0.0, 67, 88, 5.5), (21, 6.0, 69, 92, 4.8),
        (22, 0.0, 70, 94, 5.5), (22, 6.0, 74, 98, 4.8),
        (23, 0.0, 75, 100, 5.5), (23, 6.0, 77, 104, 4.8),
        (24, 0.0, 79, 108, 5.5), (24, 6.0, 77, 104, 4.8),
        (25, 0.0, 81, 110, 4.5), (25, 5.0, 82, 114, 3.8),
        (26, 0.0, 81, 112, 4.5), (26, 5.0, 84, 116, 3.8),
        (27, 0.0, 82, 116, 3.5), (27, 3.5, 84, 118, 3.3),
        (28, 0.0, 86, 120, 6.8),
        (29, 0.0, 84, 120, 4.8),
        (30, 0.0, 86, 124, 4.8),
    ]
    for b, st, p, vel, dur in bu_mel:
        q.note(VOICE, b, st, p, vel, dur)

    # BAR 25 (LIVING CLIFF: "Who owns time?" in shimmering granular vapor!)
    q.chord(PAD, 31, 0.0, (54, 62, 69, 74), 64, 13.0, strum_ticks=18)
    q.clip(ENOVOX, 31, 0.0, "v_v4_who_owns", max_dur_sec=1.30)
    q.clip(TAPE, 31, 10.0, "r_v4_air_suck", max_dur_sec=0.52)
    q.note(CHIP, 31, 13.5, 82, 96, 0.45)
    q.clip(JDKIT, 31, 14.0, "k_cliff_snap", max_dur_sec=0.18)

    # ------------------------------------------------------------------
    # SECTION 3A (Bars 26..33, 4/4, 174 BPM, 0:36.59..0:47.62) — TOUHOU x RIVER CLIMAX DROP!
    # ------------------------------------------------------------------
    q.param(PAD, at(32), 2, Cutoff=4800.0, Reso=0.22, Swell=0.16, Pump=0.78, PumpRate=2.90, Rise=0.10)
    q.param(PAD, at(39), at(39) - at(32), Cutoff=6600.0, Reso=0.26, Rise=0.20)
    q.param(CLUSTER, at(32), 2, Snap=0.32, Glass=0.64, Fuzz=0.16)
    q.param(BASS, at(32), 2, Scoop=0.46, Growl=0.42, Punch=0.58)
    q.param(RIVER, at(32), 2, Ghost=0.18, Drift=0.10, Release=0.28, Tine=0.74)
    q.param(VOICE, at(32), 2, Open=0.80, Front=0.68, Tract=0.92, Nasal=0.14, Chain=0.26,
            Glottis=0.32, Bite=0.14, StepDepth=0.0, Jitter=0.06, Tune=0.247, Vib=0.66)

    C4_CHORDS = [
        (51, 58, 62, 65, 70),
        (53, 60, 64, 67, 72),
        (55, 62, 65, 69, 74),
        (50, 57, 60, 65, 69),
    ]
    C4_ROOTS = [39, 41, 43, 38]

    for idx, b in enumerate(range(32, 40)):
        ch = C4_CHORDS[idx % 4]
        r = C4_ROOTS[idx % 4]
        q.chord(PAD, b, 0.0, ch, 98, 15.5, strum_ticks=10)
        q.chord(CLUSTER, b, 0.0, ch[:4], 88, 3.0, 12)
        q.chord(CLUSTER, b, 6.0, ch[:4], 84, 2.5, 12)
        q.chord(CLUSTER, b, 11.0, ch[:4], 90, 3.5, 12)
        for st, bp, dur in [(0.0, r, 2.2), (3.0, r + 12, 1.4), (6.0, r, 2.0), (8.0, r + 7, 1.8),
                            (10.0, r, 2.0), (12.0, r + 12, 1.5), (14.0, r + 10, 1.5)]:
            q.note(BASS, b, st, bp, 108 if st in (0.0, 10.0) else 94, dur)
        for k, st in enumerate((2.0, 5.0, 8.0, 11.0, 14.0)):
            q.note(RIVER, b, st, MOTIF[(idx * 2 + k) % len(MOTIF)], 72 + (k % 2) * 8, 1.8)

    climax_mel = [
        (32, 0.0, 82, 112, 2.8), (32, 3.0, 81, 108, 2.8), (32, 6.0, 77, 106, 2.0),
        (32, 8.0, 74, 102, 3.8), (32, 12.0, 77, 106, 2.0), (32, 14.0, 79, 110, 2.2),
        (33, 0.0, 81, 114, 2.8), (33, 3.0, 79, 106, 2.0), (33, 5.0, 77, 104, 2.8),
        (33, 8.0, 74, 100, 2.0), (33, 10.0, 72, 102, 2.0), (33, 12.0, 74, 106, 2.0), (33, 14.0, 77, 110, 2.0),
        (34, 0.0, 79, 114, 3.8), (34, 4.0, 77, 106, 2.0), (34, 6.0, 74, 104, 2.8),
        (34, 9.0, 70, 100, 1.8), (34, 11.0, 72, 104, 1.8), (34, 13.0, 74, 108, 2.8),
        (35, 0.0, 81, 116, 5.8), (35, 6.0, 79, 108, 2.0), (35, 8.0, 77, 106, 2.0),
        (35, 10.0, 76, 108, 2.0), (35, 12.0, 74, 110, 3.6),
        (36, 0.0, 82, 116, 2.8), (36, 3.0, 84, 118, 2.8), (36, 6.0, 82, 112, 2.0),
        (36, 8.0, 79, 108, 3.8), (36, 12.0, 77, 106, 2.0), (36, 14.0, 79, 110, 2.0),
        (37, 0.0, 81, 116, 2.8), (37, 3.0, 84, 118, 2.8), (37, 6.0, 81, 112, 2.0),
        (37, 8.0, 77, 108, 3.8), (37, 12.0, 74, 104, 3.8),
        (38, 0.0, 79, 114, 2.8), (38, 3.0, 82, 118, 2.8), (38, 6.0, 81, 114, 2.0),
        (38, 8.0, 79, 110, 2.0), (38, 10.0, 77, 108, 2.0), (38, 12.0, 74, 106, 3.8),
        (39, 0.0, 79, 116, 4.0), (39, 4.0, 81, 118, 4.0), (39, 8.0, 82, 120, 4.0), (39, 12.0, 81, 116, 3.5),
    ]
    for idx, (b, st, p, vel, dur) in enumerate(climax_mel):
        q.note(VOICE, b, st, p, vel, dur)
        if idx % 3 == 0:
            vw = [(0.84, 0.30), (0.58, 0.80), (0.80, 0.62), (0.38, 0.88)][(idx // 3) % 4]
            q.param(VOICE, at(b, st), 60, Open=vw[0], Front=vw[1])

    q.clip(JDKIT, 32, 0.0, "k_climax_2bar", max_dur_sec=2.758)
    q.clip(JDKIT, 34, 0.0, "k_climax_2bar", max_dur_sec=1.379)
    q.clip(JDKIT, 35, 0.0, "k_fill_climax", max_dur_sec=1.379)
    q.clip(JDKIT, 36, 0.0, "k_climax_2bar", max_dur_sec=2.758)
    q.clip(JDKIT, 38, 0.0, "k_climax_2bar", max_dur_sec=1.379)
    q.clip(JDKIT, 39, 0.0, "k_fill_climax", max_dur_sec=1.379)
    q.param(KIT, at(35), 2, Tight=0.84, Crack=0.90, Crush=0.28)
    q.note(KIT, 35, 10.0, 58, 92, 2.0)
    q.note(KIT, 35, 13.0, 66, 100, 2.0)
    q.note(KIT, 39, 8.0, 55, 94, 2.0)
    q.note(KIT, 39, 11.0, 63, 100, 2.0)
    q.note(KIT, 39, 14.0, 71, 106, 1.9)
    q.clip(ENOVOX, 32, 0.0, "v_v4_climax_choir", max_dur_sec=2.758)
    q.clip(ENOVOX, 36, 0.0, "v_v4_climax_choir", max_dur_sec=2.758)

    # ------------------------------------------------------------------
    # SECTION 3B (Bars 34..37, 5/8+7/8, 130.5 BPM, 0:47.62..0:53.14) — DEERHOOF WHIPLASH
    # ------------------------------------------------------------------
    q.param(CLUSTER, at(40), 2, Snap=0.44, Glass=0.45, Fuzz=0.80)
    q.param(BASS, at(40), 2, Scoop=0.35, Growl=0.82, Punch=0.48)
    q.param(KIT, at(40), 2, Tight=0.42, Crack=0.80, Crush=0.56)
    q.param(VOICE, at(40), 2, Open=0.76, Front=0.86, Tract=0.74, Nasal=0.48, Chain=0.52,
            Glottis=0.44, Bite=0.50, StepDepth=0.0, Jitter=0.08, Vib=0.18)

    q.clip(JDKIT, 40, 0.0, "k_deerhoof_5_7", max_dur_sec=2.758)
    q.clip(JDKIT, 42, 0.0, "k_deerhoof_5_7", max_dur_sec=2.758)
    dh_riffs = [
        [(0, 70, 1.6), (2, 69, 1.4), (4, 65, 1.8), (6, 74, 1.8), (8, 62, 1.6)],
        [(0, 63, 1.8), (2, 70, 1.5), (4, 71, 1.6), (6, 65, 1.8), (8, 67, 1.6), (12, 74, 1.8)],
        [(0, 70, 1.6), (2, 65, 1.4), (4, 74, 1.8), (6, 75, 1.6), (8, 77, 1.8)],
        [(0, 74, 1.6), (2, 72, 1.5), (4, 65, 1.6), (6, 70, 1.8)],
    ]
    for j, b in enumerate(range(40, 44)):
        for k, (st, p, dur) in enumerate(dh_riffs[j]):
            q.note(VOICE, b, st, p, 106, dur)
            q.chord(CLUSTER, b, st, (p - 12, p - 5, p), 108, dur * 0.9, 6)
            q.note(BASS, b, st, p - 24, 110, dur)
            q.note(KIT, b, st, 41 + (4 - k + j) % 5, 102, 1.2)
        q.note(KIT, b, 0, 49, 100, 0.9)

    q.note(CHIP, 41, 10.0, 78, 84, 0.60, respect_breaks=False)
    q.clip(TAPE, 43, 7.5, "r_v4_air_suck", max_dur_sec=0.32)
    q.clip(YAO,  40, 6.0, "y_triple", max_dur_sec=0.45)
    q.clip(YAO,  42, 4.0, "y_triple", max_dur_sec=0.45)
    q.note(KIT,  43, 10.0, 58, 102, 1.8)
    q.note(KIT,  43, 12.0, 68, 112, 1.9)

    # ------------------------------------------------------------------
    # SECTION 3C (Bars 44..49, 4/4, 174 BPM, 1:04.63..1:12.90) — 1:05 HALF-TIME DROP-DOWN & TRIPLET WATERFALL PEAK!!
    # Instruments coordinate tightly with the new Half-Time Gravity Drop-Down (Bars 44..46) & Double-Time Waterfall (48..49)!
    # ------------------------------------------------------------------
    T8_S = 4.0 / 3.0
    T16_S = 2.0 / 3.0
    T4_S = 8.0 / 3.0

    # PAD sidechain drops to EXACT HALF-TIME (1.45 Hz = 87 BPM swell) across Bars 44..47, snaps back to 2.90 Hz at Bar 48!
    q.param(PAD, at(44), 2, Cutoff=6200.0, Reso=0.25, Swell=0.14, Pump=0.84, PumpRate=1.45, Rise=0.18)
    q.param(PAD, at(48), 2, Cutoff=6800.0, Reso=0.28, Swell=0.10, Pump=0.84, PumpRate=2.90, Rise=0.24)
    q.param(CLUSTER, at(44), 2, Snap=0.26, Glass=0.66, Fuzz=0.24)
    q.param(CLUSTER, at(48), 2, Snap=0.32, Glass=0.68, Fuzz=0.30)
    q.param(BASS, at(44), 2, Scoop=0.46, Growl=0.52, Punch=0.62)
    q.param(BASS, at(48), 2, Scoop=0.52, Growl=0.58, Punch=0.64)
    q.param(VOICE, at(44), 2, Open=0.82, Front=0.72, Tract=0.88, Nasal=0.15, Chain=0.34,
            Glottis=0.38, Bite=0.18, StepDepth=0.0, Jitter=0.08, Vib=0.70)
    q.param(KIT, at(44), 2, Tight=0.84, Crack=0.92, Crush=0.28)

    for idx, b in enumerate(range(44, 50)):
        ch = C4_CHORDS[idx % 4]
        r = C4_ROOTS[idx % 4]
        q.chord(PAD, b, 0.0, ch, 104, 15.4, 8)
        if b <= 46:
            # HALF-TIME GRAVITY ANCHOR: wide, simple 2-note bass foundation (Beat 1 & Beat 3) letting triplet drums shine!
            q.chord(CLUSTER, b, 0.0, ch[:4], 96, 7.2, 10)
            q.chord(CLUSTER, b, 8.0, ch[:4], 98, 7.2, 10)
            q.note(BASS, b, 0.0, r, 114, 7.4)
            q.note(BASS, b, 8.0, r, 114, 7.2 if b < 46 else 6.0)
            if b == 46:
                q.note(BASS, b, 14.5, r + 2, 98, 1.3)  # single subtle lead-in into Bar 47
            for k, st in enumerate((2.0, 8.0, 12.0 + 2*T8_S)):
                q.note(RIVER, b, st, MOTIF[(idx * 2 + k) % len(MOTIF)], 74, 2.2)
        else:
            # Bars 47..49: Clean, grounded, uncluttered bass foundation underneath double-time & triplet waterfall!
            q.chord(CLUSTER, b, 0.0, ch[:4], 94, 5.4, 10)
            q.chord(CLUSTER, b, 12.0 if b == 47 else 8.0, ch[:4], 96, 3.6 if b == 47 else 7.2, 10)
            if b == 47:
                q.note(BASS, b, 0.0,  r, 112, 7.6)   # Clean hold -> fake-out break -> strong re-entry at 12.0!
                q.note(BASS, b, 12.0, r, 114, 3.6)
            else:
                q.note(BASS, b, 0.0,  r, 114, 5.6)
                q.note(BASS, b, 6.0,  r, 110, 5.4)
                q.note(BASS, b, 12.0, r, 114, 3.6)
            for k, st in enumerate((2.0, 8.0, 12.0)):
                q.note(RIVER, b, st, MOTIF[(idx * 2 + k) % len(MOTIF)], 76, 2.0)

    peak_mel = [
        (44, 0.0, 82, 116, 2.8), (44, 3.0, 84, 118, 2.8), (44, 6.0, 86, 120, 2.0),
        (44, 8.0, 84, 114, 3.8), (44, 12.0, 82, 112, 3.8),
        (45, 0.0, 81, 116, 2.8), (45, 3.0, 84, 118, 2.8), (45, 6.0, 81, 112, 2.0),
        (45, 8.0, 79, 110, 3.8), (45, 12.0, 77, 108, 3.8),
        (46, 0.0, 79, 116, 3.8), (46, 4.0, 82, 118, 3.8), (46, 8.0, 81, 116, 3.8), (46, 12.0, 79, 114, 3.8),
        (47, 0.0, 82, 118, 3.8), (47, 4.0, 84, 120, 3.6), (47, 12.0, 86, 122, 3.8),
        (48, 0.0, 82, 120, 5.8), (48, 6.0, 81, 116, 2.0), (48, 8.0, 79, 114, 3.8), (48, 12.0, 82, 118, 3.8),
        (49, 0.0, 86, 124, 7.8), (49, 8.0, 84, 120, 3.8), (49, 12.0, 82, 118, 3.5),
    ]
    for b, st, p, vel, dur in peak_mel:
        q.note(VOICE, b, st, p, vel, dur)
        if b >= 48:
            q.note(VOICE, b, st, p - 5, vel - 18, dur)

    q.clip(TAPE,   47, 7.5,  "r_v4_air_suck", max_dur_sec=0.40)
    q.clip(YAO,    44, 0.0,  "y_laugh_loop", max_dur_sec=3.32)
    q.clip(ENOVOX, 44, 0.0,  "v_v4_climax_choir", max_dur_sec=2.758)
    q.clip(ENOVOX, 48, 0.0,  "v_v4_climax_choir", max_dur_sec=2.758)
    # New v11 evolved 1:05 drums: Half-Time Drop-Down -> Hybrid Rejoin + 16th-Triplet Launch -> Waterfall!
    q.clip(JDKIT,  44, 0.0,  "k_v11_peak_halftime",  max_dur_sec=2.758)
    q.clip(JDKIT,  46, 0.0,  "k_v11_peak_rejoin",    max_dur_sec=2.758)
    q.clip(JDKIT,  48, 0.0,  "k_v11_peak_waterfall", max_dur_sec=2.758)
    # Bar 47 16th-triplet snare/tom snap + Bar 49 descending triplet tom waterfall locking with JDKIT!
    q.note(KIT, 47, 12.0 + 3*T16_S, 68, 102, 1.0)
    q.note(KIT, 47, 12.0 + 5*T16_S, 74, 108, 1.0)
    for k_wf, (st_wf, p_wf) in enumerate([
        (8.0, 74), (8.0 + T8_S, 70), (8.0 + 2*T8_S, 66),
        (12.0, 62), (12.0 + T16_S, 58), (12.0 + 2*T16_S, 54), (12.0 + 4*T16_S, 50), (12.0 + 5*T16_S, 46),
    ]):
        q.note(KIT, 49, st_wf, p_wf, 96 + k_wf * 3, 1.0)

    # ------------------------------------------------------------------
    # SECTION 4 (Bars 50..67, 1:12.90..1:34.20) — HAL -> TRIPLET OVERDRIVE 8-BAR REPRISE -> FIBRILLATION!
    # ------------------------------------------------------------------
    def write_peak_slice(
        b: int,
        chord_idx: int,
        steps_len: int,
        twin_harmony: bool = True,
        bar_mel: list[tuple] | None = None,
        mode: str = "triplet",
    ) -> None:
        ch = C4_CHORDS[chord_idx % 4]
        r = C4_ROOTS[chord_idx % 4]
        q.chord(PAD, b, 0.0, ch, 106, max(1.6, steps_len - 0.35), 6)

        if mode == "hammer6":
            # SOLID GRANITE 6-HIT QUARTER-NOTE TRIPLET UNISON (steady low root r — ZERO octave jumping!)
            for k_h in range(6):
                st_h = k_h * T4_S
                if st_h >= steps_len:
                    break
                d_h = min(T4_S - 0.35, steps_len - st_h - 0.15)
                q.chord(CLUSTER, b, st_h, ch[:4], 100 + (k_h % 2) * 4, d_h, 6)
                q.note(BASS, b, st_h, r, 116, d_h)
                q.note(KIT, b, st_h, 74 - k_h * 4, 106 + k_h * 2, 1.2)
                q.note(RIVER, b, st_h, MOTIF[(chord_idx * 2 + k_h) % len(MOTIF)], 80, d_h)
        elif mode == "halftime":
            # GRAND SYNTHESIS HALF-TIME MONOLITH: just 2 huge sustained roots (Beat 1 & Beat 3) under triplet drums!
            for st, dur, vel in [(0.0, 7.2, 98), (8.0, 7.2, 100)]:
                if st < steps_len:
                    q.chord(CLUSTER, b, st, ch[:4], vel, min(dur, steps_len - st - 0.15), 8)
                    q.note(BASS, b, st, r, 116, min(dur, steps_len - st - 0.15))
            for k, st in enumerate((2.0, 8.0, 12.0 + 2*T8_S)):
                if st < steps_len:
                    q.note(RIVER, b, st, MOTIF[(chord_idx * 2 + k) % len(MOTIF)], 78, min(2.0, steps_len - st - 0.15))
        else:
            # SIMPLE, SOLID, UNSHAKABLE BASS ANCHOR UNDERNEATH BUSY TRIPLET BREAKBEATS (zero choppiness!)
            for st, dur, vel in [(0.0, 5.2, 94), (6.0, 4.6, 92), (11.0, 4.4, 96)]:
                if st < steps_len:
                    q.chord(CLUSTER, b, st, ch[:4], vel, min(dur, steps_len - st - 0.15), 8)
            for st, bp, dur in [(0.0, r, 7.4), (8.0, r, 5.6), (14.0, r, 1.8)]:
                if st < steps_len:
                    q.note(BASS, b, st, bp, 114 if st in (0.0, 8.0) else 104, min(dur, steps_len - st - 0.15))
            for k, st in enumerate((2.0, 8.0, 12.0)):
                if st < steps_len:
                    q.note(RIVER, b, st, MOTIF[(chord_idx * 2 + k) % len(MOTIF)], 76, min(2.0, steps_len - st - 0.15))

        if bar_mel:
            for st, p, vel, dur in bar_mel:
                if st < steps_len:
                    d_clip = min(dur, steps_len - st - 0.15)
                    q.note(VOICE, b, st, p, vel, d_clip)
                    if twin_harmony:
                        q.note(VOICE, b, st, p - 5, vel - 16, d_clip)

    def write_hal_slice(b: int, descent_idx: int, steps_len: int, ticks: int, servo_on: bool = True) -> None:
        p = DESCENT[descent_idx]
        d_v = max(1.6, steps_len - 0.20)
        q.note(VOICE, b, 0.0, p, max(76, 96 - descent_idx * 3), d_v)
        q.note(RIVER, b, 0.12, p + 12, max(50, 64 - descent_idx * 3), min(d_v, 7.0))
        if steps_len >= 10 and descent_idx in (0, 2, 4):
            q.note(RIVER, b, 6.0, MOTIF[descent_idx], 50, min(3.4, steps_len - 6.2))
        for k in range(ticks):
            st = k * 4.0
            if st >= steps_len - 0.5:
                break
            q.note(CHIP, b, st, (60, 61, 64)[k % 3], max(44, 64 - descent_idx * 3 - k * 6), 0.40)
            if servo_on and k == 1 and st + 2.0 < steps_len - 0.4:
                q.note(CHIP, b, st + 2.0, max(62, 72 - descent_idx * 2), 40, 0.32)

    # Wave 0 (Bars 44..45)
    q.param(RIVER, at(50), 2, Ghost=0.62, Drift=0.68, Release=2.2, Tine=0.28)
    q.param(CHIP, at(50), 2, Bite=0.36, Bend=0.20, Spread=0.76)
    q.param(VOICE, at(50), 2, Open=0.64, Front=0.72, Tract=0.78, Nasal=0.22, Chain=0.20,
            Glottis=0.30, Bite=0.16, StepDepth=0.0, Jitter=0.14, Tune=0.247, Vib=0.45)
    q.param(VOICE, at(52) - 4, at(52) - 4 - at(50), Open=0.52, Front=0.54, Tract=0.98, Nasal=0.36,
            Chain=0.36, Glottis=0.44, Jitter=0.34, Tune=-0.18, Vib=0.32)
    write_hal_slice(50, 0, 12, ticks=3)
    write_hal_slice(51, 1, 12, ticks=3)

    # ⚡ 220ms subtle electrostatic catch -> 8-Bar Triplet Overdrive & 6-Hit Hammer Reprise (Bars 52..59)
    q.clip(TAPE, 51, 10.35, "r_v5c_defib_main", max_dur_sec=0.26)
    q.param(PAD, at(52), 2, Cutoff=6800.0, Reso=0.26, Swell=0.10, Pump=0.84, PumpRate=2.90, Rise=0.22)
    q.param(PAD, at(56), 2, Cutoff=7200.0, Reso=0.28, Swell=0.12, Pump=0.86, PumpRate=1.45, Rise=0.26)  # Grand Half-Time Bar 56!
    q.param(PAD, at(57), 2, Cutoff=7400.0, Reso=0.30, Swell=0.09, Pump=0.86, PumpRate=2.90, Rise=0.30)  # Runaway finale!
    q.param(CLUSTER, at(52), 2, Snap=0.28, Glass=0.66, Fuzz=0.26)
    q.param(CLUSTER, at(55), 2, Snap=0.34, Glass=0.68, Fuzz=0.40)  # Extra bite for 6-Hit Hammer Bar 55!
    q.param(CLUSTER, at(56), 2, Snap=0.28, Glass=0.68, Fuzz=0.32)
    q.param(BASS, at(52), 2, Scoop=0.52, Growl=0.50, Punch=0.62)
    q.param(RIVER, at(52), 2, Ghost=0.18, Drift=0.10, Release=0.28, Tine=0.76)
    q.param(VOICE, at(52), 2, Open=0.84, Front=0.74, Tract=0.88, Nasal=0.15, Chain=0.36,
            Glottis=0.38, Bite=0.18, StepDepth=0.0, Jitter=0.08, Tune=0.247, Vib=0.72)
    q.param(KIT, at(52), 2, Tight=0.84, Crack=0.94, Crush=0.30)

    reprise_mels = {
        52: [(0.0, 82, 118, 2.8), (3.0, 84, 120, 2.8), (6.0, 86, 122, 2.0), (8.0, 84, 116, 3.8), (12.0, 82, 114, 3.8)],
        53: [(0.0, 81, 118, 2.8), (3.0, 84, 120, 2.8), (6.0, 81, 114, 2.0), (8.0, 79, 112, 3.8), (12.0, 77, 110, 3.8)],
        54: [(0.0, 79, 118, 3.8), (4.0, 82, 120, 3.8), (8.0, 81, 118, 3.8), (12.0, 79, 116, 3.8)],
        55: [(0.0, 81, 122, 5.2), (5.33, 79, 116, 2.5), (8.0, 82, 122, 2.6), (10.67, 84, 124, 5.0)],  # Syncs w/ 6-Hit Hammer!
        56: [(0.0, 82, 120, 2.8), (3.0, 86, 124, 2.8), (6.0, 84, 118, 2.0), (8.0, 82, 116, 3.8), (12.0, 79, 114, 3.8)],
        57: [(0.0, 82, 120, 3.8), (4.0, 84, 122, 3.6), (12.0, 86, 124, 3.8)],
        58: [(0.0, 82, 122, 5.8), (6.0, 81, 118, 2.0), (8.0, 79, 116, 3.8), (12.0, 82, 120, 3.8)],
        59: [(0.0, 86, 126, 7.8), (8.0, 84, 122, 3.8), (12.0, 82, 120, 3.5)],
    }
    for idx, b in enumerate(range(52, 60)):
        m_mode = "hammer6" if b == 55 else ("halftime" if b == 56 else "triplet")
        write_peak_slice(b, idx, 16, twin_harmony=(b >= 56), bar_mel=reprise_mels[b], mode=m_mode)

    q.clip(TAPE,   57, 7.5,  "r_v4_air_suck", max_dur_sec=0.40)
    q.clip(YAO,    52, 0.0,  "y_laugh_loop", max_dur_sec=3.32)
    q.clip(YAO,    56, 0.0,  "y_laugh_loop", max_dur_sec=3.32)
    q.clip(ENOVOX, 52, 0.0,  "v_v4_climax_choir", max_dur_sec=2.758)
    q.clip(ENOVOX, 58, 0.0,  "v_v4_climax_choir", max_dur_sec=2.758)
    # New v11 evolved 1:16 drums: Triplet Adrenaline + 6-Hit Hammer (52..55) -> Half-Time Synthesis & Runaway Finale (56..59)!
    q.clip(JDKIT,  52, 0.0,  "k_v11_reprise_trip",   max_dur_sec=5.517)
    q.clip(JDKIT,  56, 0.0,  "k_v11_reprise_finale", max_dur_sec=5.517)
    # Bar 59 runaway triplet toms crashing straight into Fibrillation!
    for k_f, (st_f, p_f) in enumerate([(8.0, 62), (8.0 + T8_S, 68), (12.0, 72), (12.0 + 3*T16_S, 76), (12.0 + 5*T16_S, 80)]):
        q.note(KIT, 59, st_f, p_f, 102 + k_f * 3, 1.0)

    # Ventricular Fibrillation: 4b ↔ 4b -> 2b ↔ 2b -> 1b ↔ 1b -> 1/2b ↔ 1/2b -> 💥 CRT DEATH!
    # 1) 4 beats HAL (Bar 54) ↔ 4 beats PEAK (Bar 55)
    q.param(RIVER, at(60), 2, Ghost=0.66, Drift=0.72, Release=1.8, Tine=0.25)
    q.param(CHIP, at(60), 2, Bite=0.32, Bend=0.14, Spread=0.65)
    q.param(VOICE, at(60), 2, Open=0.50, Front=0.52, Tract=1.02, Nasal=0.38, Chain=0.38,
            Glottis=0.46, Bite=0.22, StepDepth=0.0, Jitter=0.38, Tune=-0.22, Vib=0.28)
    q.param(VOICE, at(61) - 4, at(61) - 4 - at(60), Open=0.44, Front=0.44, Tract=1.18, Nasal=0.42,
            Chain=0.48, Glottis=0.56, Jitter=0.52, Tune=-0.45, Vib=0.20)
    write_hal_slice(60, 2, 16, ticks=4, servo_on=True)

    q.clip(TAPE, 60, 15.07, "r_v5c_defib_tight", max_dur_sec=0.18)
    q.param(PAD, at(61), 2, Cutoff=7400.0, Reso=0.34, Swell=0.08, Pump=0.86, PumpRate=2.90, Rise=0.32)
    q.param(CLUSTER, at(61), 2, Snap=0.34, Glass=0.68, Fuzz=0.42)
    q.param(BASS, at(61), 2, Scoop=0.52, Growl=0.60, Punch=0.64)
    q.param(RIVER, at(61), 2, Ghost=0.18, Drift=0.12, Release=0.25, Tine=0.76)
    q.param(VOICE, at(61), 2, Open=0.88, Front=0.78, Tract=0.86, Nasal=0.18, Chain=0.44,
            Glottis=0.42, Bite=0.24, StepDepth=0.0, Jitter=0.12, Tune=0.247, Vib=0.74)
    q.param(KIT, at(61), 2, Tight=0.86, Crack=0.96, Crush=0.36)
    write_peak_slice(61, 0, 16, twin_harmony=True, bar_mel=[
        (0.0, 82, 122, 2.5), (2.67, 86, 124, 2.5), (5.33, 84, 120, 2.5), (8.0, 86, 125, 2.6), (10.67, 84, 124, 4.8)
    ], mode="hammer6")
    # Use the crushing 6-Hit Quarter-Triplet Hammer bar (offset 4.138s of k_v11_reprise_trip)!
    q.clip(JDKIT,  61, 0.0, "k_v11_reprise_trip", max_dur_sec=1.36, offset_sec=4.138)
    q.clip(YAO,    61, 0.0, "y_laugh_loop", max_dur_sec=1.34)
    q.clip(ENOVOX, 61, 0.0, "v_v4_climax_choir", max_dur_sec=1.34)

    # 2) 2 beats HAL (Bar 62) ↔ 2 beats PEAK (Bar 63)
    q.param(RIVER, at(62), 2, Ghost=0.70, Drift=0.74, Release=1.4, Tine=0.24)
    q.param(VOICE, at(62), 2, Open=0.44, Front=0.44, Tract=1.18, Nasal=0.42, Chain=0.48,
            Glottis=0.56, Bite=0.24, StepDepth=0.0, Jitter=0.52, Tune=-0.45, Vib=0.20)
    q.param(VOICE, at(63) - 4, at(63) - 4 - at(62), Open=0.38, Front=0.38, Tract=1.28, Nasal=0.44,
            Chain=0.54, Glottis=0.62, Jitter=0.60, Tune=-0.62, Vib=0.14)
    write_hal_slice(62, 3, 8, ticks=2, servo_on=True)

    q.clip(TAPE, 62, 7.17, "r_v5c_defib_tight", max_dur_sec=0.18)
    q.param(CLUSTER, at(63), 2, Snap=0.38, Glass=0.68, Fuzz=0.56)
    q.param(BASS, at(63), 2, Scoop=0.48, Growl=0.72, Punch=0.68)
    q.param(VOICE, at(63), 2, Open=0.88, Front=0.80, Tract=0.85, Nasal=0.20, Chain=0.50,
            Glottis=0.46, Bite=0.28, StepDepth=0.0, Jitter=0.16, Tune=0.247, Vib=0.76)
    write_peak_slice(63, 3, 8, twin_harmony=True, bar_mel=[(0.0, 86, 125, 2.5), (2.67, 84, 123, 2.5), (5.33, 86, 125, 2.5)], mode="hammer6")
    q.clip(JDKIT, 63, 0.0, "k_v11_reprise_finale", max_dur_sec=0.67, offset_sec=4.827)
    q.clip(YAO,   63, 0.0, "y_triple", max_dur_sec=0.45)

    # 3) 1 beat HAL (Bar 64) ↔ 1 beat PEAK (Bar 65)
    q.param(VOICE, at(64), 2, Open=0.38, Front=0.38, Tract=1.28, Nasal=0.44, Chain=0.54,
            Glottis=0.62, Bite=0.26, StepDepth=0.0, Jitter=0.60, Tune=-0.62, Vib=0.14)
    q.param(VOICE, at(65) - 4, at(65) - 4 - at(64), Open=0.34, Front=0.34, Tract=1.36, Nasal=0.46,
            Chain=0.58, Glottis=0.66, Jitter=0.66, Tune=-0.74, Vib=0.10)
    write_hal_slice(64, 4, 4, ticks=1, servo_on=False)

    q.clip(TAPE, 64, 3.52, "r_v5c_defib_micro", max_dur_sec=0.12)
    q.param(CLUSTER, at(65), 2, Snap=0.42, Glass=0.66, Fuzz=0.68)
    q.param(VOICE, at(65), 2, Open=0.90, Front=0.82, Tract=0.84, Nasal=0.22, Chain=0.56,
            Glottis=0.50, Bite=0.32, StepDepth=0.0, Jitter=0.20, Tune=0.247, Vib=0.78)
    write_peak_slice(65, 3, 4, twin_harmony=True, bar_mel=[(0.0, 86, 126, 3.6)], mode="triplet")
    q.clip(JDKIT, 65, 0.0, "k_v11_reprise_finale", max_dur_sec=0.33, offset_sec=5.172)
    q.note(KIT, 65, 1.5, 76, 118, 2.0)

    # 4) 1/2 beat HAL (Bar 66) ↔ 1/2 beat FINAL SCREAM (Bar 67) -> 💥 CRT POWER-OFF DEATH!
    q.param(VOICE, at(66), 2, Open=0.34, Front=0.34, Tract=1.36, Nasal=0.48, Chain=0.58,
            Glottis=0.66, Bite=0.24, StepDepth=0.0, Jitter=0.66, Tune=-0.74, Vib=0.08)
    write_hal_slice(66, 5, 2, ticks=1, servo_on=False)

    q.clip(TAPE, 66, 1.52, "r_v5c_defib_micro", max_dur_sec=0.12)
    q.param(CLUSTER, at(67), 2, Snap=0.44, Glass=0.68, Fuzz=0.74)
    q.param(VOICE, at(67), 2, Open=0.92, Front=0.84, Tract=0.84, Nasal=0.24, Chain=0.62,
            Glottis=0.52, Bite=0.34, StepDepth=0.0, Jitter=0.22, Tune=0.247, Vib=0.80)
    write_peak_slice(67, 3, 2, twin_harmony=True, bar_mel=[(0.0, 86, 127, 1.85)], mode="triplet")
    q.clip(JDKIT, 67, 0.0, "k_v11_reprise_finale", max_dur_sec=0.165, offset_sec=5.345)
    q.note(KIT, 67, 0.0, 82, 122, 1.6)

    # ------------------------------------------------------------------
    # SECTION 5 (Bars 62..65, 4/4, 67.4 BPM, 1:22.72..1:36.96)
    # 💥 CRT POWER-OFF SNAP & A4 RING -> ROOM BREATH -> STFT+GRANULAR MORPHED "My time..." CODA!!
    # ------------------------------------------------------------------
    q.clip(TAPE, 68, 0.0, "r_v5b_crt_kill", max_dur_sec=1.65)
    q.clip(TAPE, 68, 1.2, "r_v4_room_breath", max_dur_sec=1.95)
    q.param(RIVER, at(68), 2, Ghost=0.78, Drift=0.80, Release=4.5, Tine=0.22)
    q.note(RIVER, 68, 0.25, 69, 44, 6.5, respect_breaks=False)

    q.clip(TAPE,   68, 5.5, "r_hum_coda", max_dur_sec=3.35)
    q.clip(ENOVOX, 69, 0.0, "v_v4_coda_morph", max_dur_sec=4.35)

    q.param(VOICE, at(69), 2, Open=0.44, Front=0.58, Tract=1.02, Nasal=0.34, Chain=0.14,
            Glottis=0.16, Bite=0.06, Jitter=0.18, Tune=0.247, Vib=0.34)
    q.param(VOICE, at(71), at(71) - at(69), Open=0.16, Front=0.22, Tract=1.42, Nasal=0.76, Chain=0.06,
            Glottis=0.08, Jitter=0.30, Vib=0.12)
    q.note(VOICE, 69, 8.0, 51, 58, 12.0, respect_breaks=False)
    q.note(VOICE, 70, 6.0, 43, 54, 16.0, respect_breaks=False)

    q.note(RIVER, 69, 0.0, 46, 66, 15.0, respect_breaks=False)
    q.chord(RIVER, 69, 8.0, (51, 69), 62, 18.0, 48)
    q.clip(TAPE, 70, 10.0, "r_room_fade", max_dur_sec=0.96)

    q.finish_curves()

    # ------------------------------------------------------------------
    # 5. DENSE PROGRESSIVE FX, ENVELOPE & LIVING-SPACE AUTOMATION
    # ------------------------------------------------------------------
    # 5A. JD Kit: Muffled micro-groove (Bars 3..8) -> 8-bar A->A' awakening (Bars 9..16) -> seamless 13/16!
    q.add_lane(
        IDS[JDKIT], "jdkit-filter", "Cutoff", ("/Auto_Filter/Cutoff", 60.0, 16000.0, 1.0),
        {
            0: 980.0,
            at(3): 980.0,
            at(5): 1450.0,
            at(8): 2600.0,
            at(9): 3400.0,
            at(12): 6400.0,
            at(13): 7600.0,
            at(16, 15.0): 10600.0,
            at(17): 4000.0,
            at(21): 7800.0,
            at(25): 12600.0,
            at(30): 16000.0,
            at(32): 16000.0,
        },
    )

    # 5B. CLUSTER (Warm Suitcase Rhodes): Velvety chill (Bars 1..8) -> 8-bar A->A' motif (Bars 9..16) -> handoff!
    q.add_lane(
        IDS[CLUSTER], "cluster-filter", "Cutoff", ("/Auto_Filter/Cutoff", 60.0, 16000.0, 1.0),
        {
            0: 2350.0,
            at(4): 2550.0,
            at(5): 2850.0,
            at(8): 3200.0,
            at(9): 3800.0,
            at(12): 6200.0,
            at(13): 7200.0,
            at(16, 14.0): 9200.0,
            at(19): 5200.0,
            at(32): 10400.0,
            at(40): 11200.0,
            at(44): 11000.0,
        },
    )
    q.add_lane(
        IDS[CLUSTER], "cluster-filter", "Depth", ("/Auto_Filter/Depth", 0.0, 3.0, 0.01),
        {
            0: 0.06,
            at(9): 0.04,
            at(32): 0.06,
            at(40): 0.04,
        },
    )

    # 5C. ENOVOX: Living Cliff morph -> Ethereal Climax Choir -> STFT+Granular Morphed Coda
    q.add_lane(
        IDS[ENOVOX], "eno-filter", "Cutoff", ("/Auto_Filter/Cutoff", 60.0, 16000.0, 1.0),
        {
            0: 7400.0,
            at(31, 0.0): 850.0,
            at(31, 6.0): 4600.0,
            at(31, 12.0): 5800.0,
            at(31, 15.0): 1900.0,
            at(32): 7400.0,
            at(52): 7800.0,
            at(61): 8400.0,
            at(69, 0.0): 760.0,
            at(69, 7.0): 3600.0,
            at(70, 4.0): 2100.0,
            at(71, 8.0): 460.0,
        },
    )
    q.add_lane(
        IDS[ENOVOX], "eno-grain", "Mix", ("/Granular_Cloud/Mix", 0.0, 1.0, 0.01),
        {
            0: 0.30,
            at(31, 0.0): 0.14,
            at(31, 9.0): 0.48,
            at(32): 0.42,
            at(52): 0.44,
            at(61): 0.48,
            at(69, 0.0): 0.16,
            at(69, 8.0): 0.56,
            at(70, 8.0): 0.72,
            at(71, 8.0): 0.78,
        },
    )
    q.add_lane(
        IDS[ENOVOX], "eno-grain", "Pitch", ("/Granular_Cloud/Pitch", -12.0, 12.0, 0.5),
        {
            0: 12.0,
            at(31, 0.0): 0.0,
            at(31, 9.0): 7.0,
            at(32): 12.0,
            at(52): 12.0,
            at(69, 0.0): 0.0,
            at(69, 10.0): 5.0,
            at(70, 8.0): 12.0,
        },
    )
    q.add_lane(
        IDS[ENOVOX], "eno-grain", "Feedback", ("/Granular_Cloud/Feedback", 0.0, 0.82, 0.01),
        {
            0: 0.32,
            at(31): 0.52,
            at(32): 0.40,
            at(52): 0.42,
            at(69): 0.34,
            at(70, 4.0): 0.68,
            at(71, 8.0): 0.74,
        },
    )
    q.add_lane(
        IDS[ENOVOX], "eno-grain", "GrainSize", ("/Granular_Cloud/GrainSize", 20.0, 450.0, 5.0),
        {
            0: 90.0,
            at(31): 110.0,
            at(69): 95.0,
            at(70, 8.0): 280.0,
        },
    )

    # 5D. YAO Filter & Granular Cloud across Wake-Up Bridge & Bionic-Limping Gallop
    q.add_lane(
        IDS[YAO], "yao-filter", "Cutoff", ("/Auto_Filter/Cutoff", 60.0, 16000.0, 1.0),
        {
            0: 1400.0,
            at(9): 1600.0,
            at(17): 360.0,
            at(21): 1050.0,
            at(25): 3400.0,
            at(28): 6800.0,
            at(30): 9400.0,
            at(40): 6200.0,
            at(44): 4800.0,
        },
    )
    q.add_lane(
        IDS[YAO], "yao-grain", "Mix", ("/Granular_Cloud/Mix", 0.0, 1.0, 0.01),
        {
            0: 0.10,
            at(17): 0.14,
            at(21): 0.28,
            at(25): 0.44,
            at(30): 0.52,
            at(40): 0.16,
            at(44): 0.24,
        },
    )

    # 5E. CHIP stereo pan (Electronic Prosthetic Servo Leg)
    q.add_lane(
        IDS[CHIP], "mixer", "Pan", ("pan", -1.0, 1.0, 0.01),
        {
            0: 0.38,
            at(17): 0.48,
            at(19): -0.32,
            at(21): 0.55,
            at(23): -0.45,
            at(25): 0.62,
            at(27): -0.58,
            at(29): 0.65,
            at(31): 0.35,
            at(50): 0.18,
            at(60): -0.14,
            at(64): 0.10,
            at(68): 0.0,
        },
    )

    # 5F. RETURN BUSES: Lush overcast morning hall in Bars 1..8 -> Tightens in Ignition -> Living throws -> Cavern Coda!
    q.add_lane(
        "delay", "ret-delay", "Feedback", ("/Stereo_Delay/Feedback", 0.0, 0.85, 0.01),
        {
            0: 0.44,
            at(8): 0.48,
            at(9): 0.36,
            at(17): 0.46,
            at(25): 0.58,
            at(31, 0.0): 0.72,
            at(32, 0.0): 0.36,
            at(40): 0.26,
            at(41, 9.5): 0.76,
            at(41, 12.5): 0.24,
            at(43, 7.5): 0.72,
            at(44, 0.0): 0.38,
            at(47, 7.5): 0.70,
            at(47, 12.5): 0.38,
            at(50): 0.42,
            at(52): 0.38,
            at(57, 7.5): 0.70,
            at(57, 12.5): 0.38,
            at(60): 0.18,
            at(68): 0.56,
            at(69): 0.62,
        },
    )
    q.add_lane(
        "delay", "ret-delay", "High Cut", ("/Stereo_Delay/High_Cut", 800.0, 16000.0, 100.0),
        {
            0: 2200.0,
            at(8): 2800.0,
            at(9): 4200.0,
            at(17): 3200.0,
            at(30): 7200.0,
            at(31): 2800.0,
            at(32): 5200.0,
            at(41, 10.0): 2200.0,
            at(44): 5400.0,
            at(52): 5600.0,
            at(60): 3600.0,
            at(68): 2200.0,
            at(69): 3400.0,
            at(71): 1300.0,
        },
    )
    q.add_lane(
        "reverb", "ret-reverb", "Room", ("/Stereo_Reverb/Room", 0.0, 0.95, 0.01),
        {
            0: 0.86,        # Lush dark overcast wake-up hall!
            at(8): 0.84,
            at(9): 0.78,    # Smoothly focuses across 8-bar A->A' (Bars 9..16) into Bionic Gallop!
            at(13): 0.72,
            at(16, 12.0): 0.62,
            at(17): 0.76,
            at(31): 0.90,
            at(32): 0.74,
            at(40): 0.36,
            at(44): 0.76,
            at(50): 0.80,
            at(52): 0.74,
            at(60): 0.34,
            at(68): 0.92,
        },
    )

    # 5G. SURGICAL GAIN STAGING
    def build_gain_curve(
        base_by_section: list[tuple],
        cut_on_dry_breaks: bool = True,
        mute_on_bar25: bool = False,
        floor_during_breaks: float = 0.0,
    ) -> dict[int, float]:
        pts: dict[int, float] = {}
        norm = [(item[0], float(item[1]), bool(item[2]) if len(item) > 2 else False) for item in base_by_section]
        for idx, (t, val, is_ramp) in enumerate(norm):
            if idx > 0 and not is_ramp:
                prev_t, prev_val, _ = norm[idx - 1]
                step_fade = max(6, round(0.006 * PPQN * bpm_at(t) / 60.0))
                hold_t = t - step_fade
                if hold_t > prev_t:
                    pts[hold_t] = prev_val
            pts[t] = val

        def val_at(t: int) -> float:
            ks = [item for item in norm if item[0] <= t]
            return ks[-1][1] if ks else norm[0][1]

        cut_list: list[tuple[int, int]] = list(DRY_BREAKS) if cut_on_dry_breaks else []
        if mute_on_bar25:
            cut_list.append((at(31, 0.0), at(32, 0.0)))

        for a, z in cut_list:
            fade = max(8, round(0.006 * PPQN * bpm_at(a) / 60.0))
            for k in [k for k in pts if a < k < z]:
                del pts[k]
            pts[max(0, a - fade)] = val_at(max(0, a - fade))
            pts[a] = floor_during_breaks
            pts[max(a + 1, z - fade)] = floor_during_breaks
            pts[z] = val_at(z)
        return pts

    q.add_lane(IDS[VOICE], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.0), (at(10, 4.0), 0.28), (at(11), 0.38, True), (at(13), 0.48, True), (at(16, 12.0), 0.56, True),
        (at(18), 0.72), (at(24), 0.88, True), (at(30, 4.5), 0.96, True),
        (at(32), 0.94), (at(40), 0.86), (at(44), 0.96),
        (at(50), 0.92), (at(52), 0.96), (at(60), 0.92), (at(61), 0.98),
        (at(62), 0.92), (at(63), 0.98), (at(64), 0.92), (at(65), 1.00),
        (at(66), 0.92), (at(67), 1.02),
        (at(68), 0.0), (at(69), 0.68), (at(71, 10.0), 0.12, True),
    ], cut_on_dry_breaks=True, mute_on_bar25=True))

    q.add_lane(IDS[CLUSTER], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        # Dynamic lung-wave ebb & flow across Bars 1..8 (inhales & exhales naturally!)
        (0, 0.90), (at(1, 10.0), 1.06, True), (at(2, 4.0), 0.86, True), (at(2, 13.0), 1.04, True),
        (at(3, 8.0), 0.92, True), (at(4, 1.0), 0.84, True), (at(4, 10.0), 1.06, True),
        (at(6, 2.0), 0.88, True), (at(8, 5.0), 1.04, True),
        (at(9), 0.96), (at(13), 0.98), (at(16, 12.0), 0.94), (at(17), 0.56), (at(19), 0.0, True),
        (at(32), 0.74), (at(40), 0.72), (at(44), 0.76),
        (at(50), 0.0), (at(52), 0.78), (at(60), 0.0), (at(61), 0.78),
        (at(62), 0.0), (at(63), 0.78), (at(64), 0.0), (at(65), 0.78),
        (at(66), 0.0), (at(67), 0.78), (at(68), 0.0),
    ], cut_on_dry_breaks=True, mute_on_bar25=True))

    q.add_lane(IDS[PAD], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        # Breathing ocean-wave pad swells (ZERO flat low brick!)
        (0, 0.06), (at(1, 10.0), 0.24, True), (at(2, 1.0), 0.09, True), (at(2, 10.0), 0.26, True),
        (at(3, 1.0), 0.12, True), (at(3, 11.0), 0.28, True), (at(4, 1.5), 0.10, True), (at(4, 11.0), 0.30, True),
        (at(5, 4.0), 0.18, True), (at(6, 5.0), 0.32, True), (at(7, 2.0), 0.22, True), (at(8, 6.0), 0.38, True),
        (at(9), 0.38, True), (at(13), 0.44, True), (at(16), 0.52, True),
        (at(17), 0.54), (at(21), 0.76, True), (at(25), 0.86, True), (at(30, 4.5), 0.96, True),
        (at(31, 0.0), 0.18), (at(31, 13.5), 0.12, True),
        (at(32), 0.78), (at(40), 0.0), (at(44), 0.80),
        (at(50), 0.0), (at(52), 0.82), (at(60), 0.0), (at(61), 0.82),
        (at(62), 0.0), (at(63), 0.84), (at(64), 0.0), (at(65), 0.84),
        (at(66), 0.0), (at(67), 0.86), (at(68), 0.0),
    ], cut_on_dry_breaks=True, mute_on_bar25=False))

    q.add_lane(IDS[RIVER], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.36), (at(9), 0.38), (at(13), 0.44), (at(16), 0.0), (at(17), 0.74), (at(21), 0.0), (at(32), 0.68),
        (at(40), 0.0), (at(44), 0.70), (at(50), 0.86),
        (at(52), 0.72), (at(60), 0.84), (at(61), 0.72), (at(62), 0.84), (at(63), 0.72),
        (at(64), 0.82), (at(65), 0.72), (at(66), 0.80), (at(67), 0.72),
        (at(68), 0.86), (at(69), 0.94), (at(71, 12.0), 0.18, True),
    ], cut_on_dry_breaks=False, mute_on_bar25=True))

    q.add_lane(IDS[BASS], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        # Dynamic breathing low-end volume waves across Bars 1..8 (never solid/static!)
        (0, 0.0), (at(1, 8.0), 0.34, True), (at(1, 13.0), 0.50, True), (at(2, 4.0), 0.24, True),
        (at(2, 13.0), 0.56, True), (at(3, 5.0), 0.44, True), (at(3, 8.0), 0.68, True), (at(3, 14.0), 0.48, True),
        (at(4, 2.0), 0.64, True), (at(4, 8.0), 0.42, True), (at(4, 14.0), 0.72, True),
        (at(5, 3.0), 0.52, True), (at(5, 7.0), 0.74, True), (at(6, 4.0), 0.54, True),
        (at(7, 0.0), 0.72, True), (at(7, 4.0), 0.56, True), (at(7, 7.0), 0.78, True), (at(8, 6.0), 0.82, True),
        (at(9), 0.80, True), (at(13), 0.84, True), (at(16), 0.86, True),
        (at(17), 0.68), (at(21), 0.84, True), (at(30, 4.5), 0.94, True),
        (at(32), 0.92), (at(40), 0.78), (at(44), 0.92),
        (at(50), 0.0), (at(52), 0.92), (at(60), 0.0), (at(61), 0.92),
        (at(62), 0.0), (at(63), 0.92), (at(64), 0.0), (at(65), 0.92),
        (at(66), 0.0), (at(67), 0.90), (at(68), 0.0),
    ], cut_on_dry_breaks=True, mute_on_bar25=True))

    q.add_lane(IDS[KIT], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.0), (at(16, 10.0), 0.78),
        (at(19), 0.66), (at(21), 0.78), (at(25), 0.84), (at(29), 0.88),
        (at(32), 0.82), (at(40), 0.70), (at(44), 0.80),
        (at(50), 0.0), (at(52), 0.82), (at(60), 0.0), (at(61), 0.84),
        (at(62), 0.0), (at(63), 0.86), (at(64), 0.0), (at(65), 0.88),
        (at(66), 0.0), (at(67), 0.90), (at(68), 0.0),
    ], cut_on_dry_breaks=True, mute_on_bar25=True))

    q.add_lane(IDS[CHIP], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.0), (at(5), 0.28), (at(7), 0.42, True), (at(9), 0.54, True), (at(13), 0.66, True), (at(15), 0.80, True), (at(16), 0.88, True),
        (at(17), 0.96), (at(21), 1.04), (at(25), 1.06),
        (at(31, 0.0), 0.0), (at(31, 13.0), 0.96), (at(32), 0.0),
        (at(41, 9.5), 0.84), (at(42), 0.0),
        (at(50), 0.78), (at(52), 0.0), (at(60), 0.76), (at(61), 0.0),
        (at(62), 0.76), (at(63), 0.0), (at(64), 0.74), (at(65), 0.0),
        (at(66), 0.72), (at(67), 0.0),
    ], cut_on_dry_breaks=False, mute_on_bar25=False))

    q.add_lane(IDS[JDKIT], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.0), (at(3), 0.56), (at(5), 0.66, True), (at(9), 0.76, True), (at(13), 0.82, True), (at(15), 0.85, True),
        (at(17), 0.84), (at(21), 0.88), (at(30, 4.5), 0.94, True),
        (at(31, 0.0), 0.0), (at(31, 13.95), 0.94),
        (at(32), 0.90), (at(40), 0.74), (at(44), 0.90),
        (at(50), 0.0), (at(52), 0.90), (at(60), 0.0), (at(61), 0.90),
        (at(62), 0.0), (at(63), 0.90), (at(64), 0.0), (at(65), 0.90),
        (at(66), 0.0), (at(67), 0.90), (at(68), 0.0),
    ], cut_on_dry_breaks=True, mute_on_bar25=False))

    q.add_lane(IDS[ENOVOX], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.0), (at(31), 1.02), (at(32), 0.64), (at(40), 0.0), (at(44), 0.66),
        (at(50), 0.0), (at(52), 0.66), (at(60), 0.0), (at(61), 0.66),
        (at(62), 0.0), (at(69), 0.96), (at(71, 10.0), 0.16, True),
    ], cut_on_dry_breaks=True, mute_on_bar25=False))

    q.add_lane(IDS[TAPE], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.22), (at(5), 0.28, True), (at(8, 2.0), 0.44), (at(9, 1.0), 0.0),
        (at(16, 10.5), 0.74), (at(17), 0.72), (at(21), 0.0),
        (at(31, 9.5), 0.80), (at(32, 0.5), 0.0),
        (at(43, 7.0), 0.78), (at(44, 0.5), 0.0),
        (at(47, 7.0), 0.80), (at(47, 12.5), 0.0),
        (at(51, 10.2), 0.62), (at(52, 1.5), 0.0),
        (at(57, 7.0), 0.80), (at(57, 12.5), 0.0),
        (at(60, 14.9), 0.60), (at(61, 1.5), 0.0),
        (at(62, 7.0), 0.60), (at(63, 1.5), 0.0),
        (at(64, 3.4), 0.64), (at(65, 1.5), 0.0),
        (at(66, 1.4), 0.66), (at(68, 0.0), 0.88), (at(71, 10.0), 0.15, True),
    ], cut_on_dry_breaks=False, mute_on_bar25=False))

    q.add_lane(IDS[YAO], "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.0), (at(11, 11.5), 0.42), (at(12, 4.0), 0.0), (at(15, 11.5), 0.48), (at(16, 4.0), 0.0),
        (at(17), 0.52), (at(21), 0.68, True), (at(25), 0.78, True), (at(30, 4.5), 0.84, True),
        (at(31), 0.0), (at(40), 0.72), (at(44), 0.54), (at(48), 0.0),
        (at(52), 0.56), (at(60), 0.0), (at(61), 0.58), (at(62), 0.0),
        (at(63), 0.74), (at(64), 0.0),
    ], cut_on_dry_breaks=False, mute_on_bar25=False))

    q.add_lane("delay", "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.46), (at(9), 0.48), (at(13), 0.52),
        (at(17), 0.64), (at(31), 0.74), (at(32), 0.54),
        (at(40), 0.24), (at(41, 9.5), 0.72), (at(41, 12.5), 0.22),
        (at(43, 7.5), 0.68), (at(44), 0.56), (at(50), 0.48),
        (at(52), 0.54), (at(60), 0.22), (at(68), 0.60),
    ], cut_on_dry_breaks=False, mute_on_bar25=False))

    q.add_lane("reverb", "mixer", "Gain", ("gain", 0.0, 1.5, 0.01), build_gain_curve([
        (0, 0.78), (at(9), 0.72, True), (at(13), 0.66, True), (at(16, 12.0), 0.58, True),
        (at(17), 0.74), (at(31), 0.68), (at(32), 0.60),
        (at(40), 0.22), (at(44), 0.64), (at(50), 0.72),
        (at(52), 0.62), (at(60), 0.24), (at(68), 0.88),
    ], cut_on_dry_breaks=False, mute_on_bar25=False))

    return q


# ==============================================================================
# 6. EFFECT RACK (CRYSTALLINE NORD EP EQ + LIVE GRANULAR CLOUD!), MANIFEST & OUTPUT
# ==============================================================================
def build_rack() -> dict:
    def eq(cut, mid, gain, high):
        return dict(kind="eq", values={"Low Cut": cut, "Mid Frequency": mid, "Mid": gain, "High": high})

    def comp(thr, rat, att, rel, mk=0):
        return dict(kind="compressor", values=dict(Threshold=thr, Ratio=rat, Attack=att, Release=rel, Makeup=mk))

    def sat(drv, out, mix):
        return dict(kind="saturator", values=dict(Drive=drv, Output=out, Mix=mix))

    def chorus(rate, depth, mix):
        return dict(kind="chorus", values=dict(Rate=rate, Depth=depth, Mix=mix))

    def flt(cut, depth, rate):
        return dict(kind="filter", values=dict(Cutoff=cut, Depth=depth, Rate=rate, Sync=0))

    def grain(ms, dens, pitch, fb, spread, mix):
        return dict(kind="granular", values=dict(GrainSize=ms, Density=dens, Pitch=pitch, Feedback=fb, Spread=spread, Mix=mix))

    def util(width, gain=0):
        return dict(kind="utility", values=dict(Width=width, Gain=gain))

    raw = {
        str(VOICE):   [eq(110, 1800, 1.4, 0.2), comp(-16, 2.4, 8, 90, 1.5), chorus(0.55, 2.0, 0.22)],
        str(CLUSTER): [eq(58, 320, 1.4, 0.4), dict(id="cluster-filter", **flt(2350, 0.06, 0.28)), comp(-16, 1.8, 18, 120, 1), chorus(0.32, 2.8, 0.28)],
        str(PAD):     [eq(150, 2200, -3.2, 0.4), comp(-14, 2.2, 18, 130, 0.5), chorus(0.32, 3.2, 0.34), util(138)],
        str(RIVER):   [eq(80, 2000, -2.8, 1.2), sat(2.2, -1.2, 0.35), chorus(0.28, 2.2, 0.22)],
        str(BASS):    [eq(42, 650, 2.4, -2.0), comp(-14, 3.0, 12, 85, 2), sat(2.6, -1.5, 0.42), util(65)],
        str(KIT):     [eq(65, 2400, 2.0, 1.4), comp(-12, 2.6, 10, 65, 1)],
        str(CHIP):    [eq(280, 3200, 1.8, 2.0), sat(2.4, -1.2, 0.35)],
        str(JDKIT):   [eq(44, 2200, 1.8, 1.4), dict(id="jdkit-filter", **flt(980, 0.04, 0.3)), comp(-13, 2.6, 12, 75, 1.5), sat(2.0, -1.0, 0.28)],
        str(ENOVOX):  [eq(140, 2100, 1.4, 0.8), dict(id="eno-filter", **flt(7400, 0.10, 0.28)), dict(id="eno-grain", **grain(90, 0.72, 12.0, 0.32, 0.75, 0.30)), comp(-15, 2.6, 8, 85, 1.5)],
        str(TAPE):    [eq(90, 900, -1.0, 1.2)],
        str(YAO):     [eq(180, 1200, 1.0, 0.8), dict(id="yao-filter", **flt(1400, 0.18, 0.22)), dict(id="yao-grain", **grain(90, 0.65, 5.0, 0.32, 0.68, 0.10)), comp(-14, 2.5, 10, 90, 1)],
        "delay":      [dict(id="ret-delay", kind="delay", values={"Sync": 1, "Division": 2, "Feedback": 0.44, "High Cut": 2200, "Mix": 1.0})],
        "reverb":     [dict(id="ret-reverb", kind="reverb", values={"Room": 0.86, "Damping": 0.56, "Pre-delay": 28, "Mix": 1.0})],
        "master":     [comp(-12, 1.7, 28, 100, 0.5), sat(2.0, -2.4, 0.52)],
    }
    chains = {}
    for k, lst in raw.items():
        chains[k] = []
        for idx, fx in enumerate(lst):
            item = dict(fx)
            item.setdefault("id", f"fx-{k}-{idx}-{fx['kind']}")
            chains[k].append(item)

    sends = [
        dict(delay=0.24, reverb=0.34),  # 0: VOICE
        dict(delay=0.26, reverb=0.48),  # 1: CLUSTER (Lush Vintage Suitcase Rhodes!)
        dict(delay=0.18, reverb=0.40),  # 2: PAD
        dict(delay=0.20, reverb=0.52),  # 3: RIVER
        dict(delay=0.00, reverb=0.04),  # 4: BASS
        dict(delay=0.12, reverb=0.14),  # 5: KIT
        dict(delay=0.22, reverb=0.26),  # 6: CHIP
        dict(delay=0.12, reverb=0.16),  # 7: JDKIT
        dict(delay=0.26, reverb=0.36),  # 8: ENOVOX
        dict(delay=0.18, reverb=0.42),  # 9: TAPE
        dict(delay=0.20, reverb=0.26),  # 10: YAO
    ]
    buses = {
        "delay":  dict(level=0.56, muted=False),
        "reverb": dict(level=0.68, muted=False),
        "master": dict(level=0.72, muted=False),
    }
    return dict(chains=chains, sends=sends, buses=buses)


def write_all() -> None:
    q = compose_piece()
    total_sec = tick_to_sec(END)

    names_zh = [
        "Daisy-Chain 歌唱声道主奏",
        "温暖氛围 Suitcase Rhodes / Deerhoof 失真",
        "Touhou 情绪爬坡弦乐铜管",
        "By This River 幻听毛毡电钢",
        "温润低频 & 跑马滑音贝斯",
        "电子假肢棘轮 & Drukqs 碎滚通鼓",
        "电子假肢伺服微打击 & 断电木钟",
        "JD Beck 原声鼓组（朦胧脉冲 / 病腿 / 高潮）",
        "Brian Eno 活悬崖 & 频谱形变尾声",
        "清晨房间空气 · 静电牵引 · CRT 死机",
        "姚大钧《震盪的滿足》人声循环（颗粒扫频）",
    ]
    names_en = [
        "Daisy-Chain Singing Vocal Lead",
        "Warm Vintage Suitcase Rhodes / Deerhoof Fuzz",
        "Touhou Emotional Build-Up Pad",
        "River Phantom Felt Keys",
        "Warm Sub & Bionic-Gallop Bass",
        "Prosthetic Ratchets & Drukqs/Deerhoof Kit",
        "Electronic Prosthetic Servos & Dying Clock",
        "Real Acoustic JD Beck Kit (Chill Pulse & Bionic Limp)",
        "Eno Cliff, Choir & Spectral-Morphed Coda",
        "Morning Room Air, Electrostatic Catches & CRT Death",
        "Yao Dajuin Granular Filter-Swept Chants",
    ]

    tracks = []
    for i, tid in enumerate(IDS):
        is_audio = i >= len(PATCHES)
        tr = dict(
            id=tid,
            name=names_zh[i],
            kind="audio" if is_audio else "synth",
            midi_channel=CHANNELS[i],
            gain=1.0,
            pan=(-0.05, -0.06, 0.0, 0.16, 0.0, 0.0, 0.35, 0.0, 0.05, 0.0, -0.08)[i],
            mute=False,
            solo=False,
            events=[] if is_audio else q.build_events(i),
        )
        if is_audio:
            tr["audioClips"] = q.clips[i]
        else:
            tr["annotation"] = dict(
                instrument=names_en[i],
                basis="v8 complete master ShallowGroove Faust instrument",
                initial_program=None,
                program_history=[],
                rhythm_map=1 if i == KIT else 0,
                note_count=len(tr["events"]) // 2,
                pitch_range=None,
                role=tid,
                role_source="composed",
            )
        tracks.append(tr)

    t0_us = round(60e6 / 71.0)
    project = dict(
        schema="shallowgroove-midi-project-v2",
        title=TITLE,
        timing=dict(ppqn=PPQN, end_tick=END, default_tempo_us_per_quarter=t0_us),
        global_events=meta_events(),
        audioAssets=q.assets,
        tracks=tracks,
        automation=q.lanes,
    )

    manifest_patches = []
    for i, pfile in enumerate(PATCHES):
        code = (BANK / f"{pfile}.dsp").read_text(encoding="utf-8")
        manifest_patches.append(dict(
            id=pfile,
            track_id=IDS[i],
            midi_channel=CHANNELS[i],
            file=f"{pfile}.dsp",
            name={"zh-CN": names_zh[i], "en": names_en[i]},
            description={"zh-CN": names_zh[i], "en": names_en[i]},
            status="prototype",
            source_refs=["adhd-river-trance-v8"],
            mix_gain=TRIMS[i],
            pan=0.0,
            parameters=[],
            source_sha256=sha256(code.encode("utf-8")).hexdigest(),
        ))
    manifest = dict(
        schema="shallowgroove-patch-bank-v1",
        project_id=NAME,
        sources=[dict(
            id="adhd-river-trance-v8",
            url="https://shallowgroove.local/adhd-river-trance-v8",
            scope="v8 1:43 Chill Melancholic Wake-Up Rhodes + Developed 4-Bar 142 BPM Motif + Bionic-Limping Gallop + Tightness-B Fibrillation + CRT Death + Spectral Morphed Coda",
        )],
        patches=manifest_patches,
    )

    desc = dict(
        project_id=NAME,
        locale_fallback="zh-CN",
        tracks=[
            dict(
                track_id=IDS[i],
                title={"zh-CN": names_zh[i], "en": names_en[i]},
                summary={"zh-CN": names_zh[i], "en": names_en[i]},
            )
            for i in range(len(IDS))
        ],
    )

    (ROOT / "demo-projects" / f"{NAME}.json").write_text(json.dumps(project, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (ROOT / "demo-projects/racks" / f"{NAME}.json").write_text(json.dumps(build_rack(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / "track-descriptions" / f"{NAME}.json").write_text(json.dumps(desc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (BANK / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    bar_times = [round(tick_to_sec(START[b]), 4) for b in range(1, TOTAL_BARS + 2)]
    out_bt = ROOT / "build/renders/AdhdRiverTrance_v11b_bar_times.txt"
    out_bt.parent.mkdir(parents=True, exist_ok=True)
    out_bt.write_text(",".join(map(str, bar_times)), encoding="utf-8")

    print(json.dumps(dict(
        project=NAME,
        version="v11b",
        bars=TOTAL_BARS,
        seconds=round(total_sec, 2),
        tracks=len(tracks),
        midi_notes=sum(len(t["events"]) // 2 for t in tracks),
        audio_assets=len(q.assets),
        audio_clips=sum(len(t.get("audioClips", [])) for t in tracks),
        automation_lanes=len(q.lanes),
        json_mb=round((ROOT / "demo-projects" / f"{NAME}.json").stat().st_size / 1e6, 2),
        section_starts={
            "S1A_ChillWakeUp_71": round(tick_to_sec(at(1)), 2),
            "S1B_ChromaticDescent_71": round(tick_to_sec(at(5)), 2),
            "S1C_Motif_PhraseA_142": round(tick_to_sec(at(9)), 2),
            "S1D_Motif_PhraseA2_142": round(tick_to_sec(at(13)), 2),
            "S2_BionicGallop_13_16": round(tick_to_sec(at(17)), 2),
            "S2_LivingCliff_WhoOwns": round(tick_to_sec(at(31)), 2),
            "S3A_ClimaxDrop_174": round(tick_to_sec(at(32)), 2),
            "S3B_Deerhoof_5_7": round(tick_to_sec(at(40)), 2),
            "S3C_Peak_0_54": round(tick_to_sec(at(44)), 2),
            "S4_Wave0_HAL": round(tick_to_sec(at(50)), 2),
            "S4_Defib1_8barReprise": round(tick_to_sec(at(52)), 2),
            "S4_Fib_4_2_1_Half": round(tick_to_sec(at(60)), 2),
            "S5_CRT_Kill_MorphCoda": round(tick_to_sec(at(68)), 2),
        },
    ), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    write_all()
