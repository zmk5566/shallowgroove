#!/usr/bin/env python3
"""
Build the unified ~4m50s ShallowGroove-native master project:
  `TraverseTheReality` =
    Prologue (4 bars @ 60 BPM, 16s: Happy Retirement Party -> Lonely Home + ambient SFX)
    + Part I (`AcousmaticMist`, 76 BPM 4/4: Solo Boat on Ink River -> Learning CyHulu Fingering)
    + Part II (`PlazaArchipelagos`, 120->136->122->110 BPM 3/4: OTS AI Duet -> Manga Split ->
               Deep Cyber G#m -> Personal-World Relay -> Offline Park Plaza Musicking + Drukqs -> Solo Boat Finale)
"""
from __future__ import annotations

import base64
import json
import shutil
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo-projects"
RACKS = DEMO / "racks"
DESC = ROOT / "track-descriptions"
PATCHES = ROOT / "patches"

PROLOGUE_TICKS = 10 * 1920      # 19,200 ticks (10 bars of 4/4 @ 76 BPM = 31.58s cinematic Prologue with Pillow Shots!)
PART1_SPAN = 31 * 1920          # 59,520 ticks (Part I Bars 1-31)
OFFSET_P1 = PROLOGUE_TICKS
OFFSET_P2 = PROLOGUE_TICKS + PART1_SPAN  # 78,720 ticks
ASSET_SR = 24000


def bpm_norm(bpm: float) -> float:
    return (bpm - 60.0) / 140.0


def dedup_points(pts: list[dict]) -> list[dict]:
    by_tick: dict[int, float] = {}
    for p in sorted(pts, key=lambda x: x["tick"]):
        by_tick[int(p["tick"])] = float(max(0.0, min(1.0, p["value"])))
    return [{"tick": t, "value": v} for t, v in sorted(by_tick.items())]


def extract_hulusi_note_lane(tracks: list[dict], assets: dict[str, dict]) -> list[tuple[int, float]]:
    """Fast autocorrelation pitch tracker on real recorded Hulusi audio clips
    (`mist-hulusi-audio` in Part I and `ap-hulusi` in Part II) so Alan's 7-hole
    fingers move in real-time sync with the actual acoustic Hulusi performance!"""
    pts: list[tuple[int, float]] = [(0, 0.0)]
    target_ids = {"mist-hulusi-audio", "ap-hulusi"}
    for tr in tracks:
        if tr.get("id") not in target_ids:
            continue
        is_p1 = tr.get("id") == "mist-hulusi-audio"
        bpm = 76.0 if is_p1 else 120.0
        ticks_per_sec = (bpm / 60.0) * 480.0
        for clip in tr.get("audioClips", []):
            asset = assets.get(clip.get("assetId", ""))
            if not asset or not asset.get("pcm"):
                continue
            sr = int(asset.get("sampleRate", 24000))
            ch = int(asset.get("channels", 1))
            raw = np.frombuffer(base64.b64decode(asset["pcm"]), dtype="<i2").astype(np.float64) / 32768.0
            if ch > 1:
                raw = raw.reshape(-1, ch).mean(axis=1)
            start_tick = int(clip.get("startTick", 0))
            offset_sec = float(clip.get("offset", 0.0))
            dur_sec = float(clip.get("duration", len(raw) / sr))
            i0 = max(0, int(offset_sec * sr))
            i1 = min(len(raw), int((offset_sec + dur_sec) * sr))
            seg = raw[i0:i1]
            if len(seg) < int(0.06 * sr):
                continue

            hop = int(0.14 * sr)
            win = int(0.09 * sr)
            min_lag = max(1, int(sr / 920.0))   # ~A#5
            max_lag = min(win // 2, int(sr / 210.0))  # ~G#3
            prev_midi = 0
            for pos in range(0, len(seg) - win, hop):
                frame = seg[pos:pos + win]
                rms = float(np.sqrt(np.mean(frame * frame)))
                tick = start_tick + int((pos / sr) * ticks_per_sec)
                if rms < 0.025:
                    if prev_midi != 0:
                        pts.append((tick, 0.0))
                        prev_midi = 0
                    continue
                frame = frame - np.mean(frame)
                corr = np.correlate(frame, frame, mode="full")[win - 1:]
                if corr[0] <= 1e-8:
                    continue
                corr /= corr[0]
                sub = corr[min_lag:max_lag]
                if len(sub) == 0:
                    continue
                best_idx = int(np.argmax(sub))
                if sub[best_idx] < 0.38:
                    continue
                freq = sr / float(min_lag + best_idx)
                midi = int(round(69.0 + 12.0 * np.log2(freq / 440.0)))
                midi = max(55, min(81, midi))
                if midi != prev_midi:
                    pts.append((tick, midi / 127.0))
                    prev_midi = midi
            end_clip_tick = start_tick + int((len(seg) / sr) * ticks_per_sec)
            if prev_midi != 0:
                pts.append((end_clip_tick, 0.0))
    return pts


def make_prologue_sfx(dur_sec: float = 31.58, sr: int = ASSET_SR) -> dict:
    """Synthesize a tasteful 25.26s (8 bars @ 76 BPM) cinematic ambient SFX bed:
    0.0-6.2s  : Shot 1 — Quiet office hum, light keyboard clicks, laptop close snap + gentle sigh
    6.3-12.5s : Shot 2 — Warm retirement party room glow + festive glass clinks
    12.6-15.7s: Shot 3 — Farewell applause fade + receding footsteps + soft wooden door-close thud
    15.8-21.5s: Shot 4 — Empty home room tone + gentle 1Hz wall-clock tick-tock
    21.6-25.2s: Shot 5-6 — Crisp paper flyer rustle + warm CyHulu glass chime awakening into Part I!"""
    n = int(dur_sec * sr)
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(2026)
    y = np.zeros(n, dtype=np.float64)

    # 1. Office Last Day (0.0 - 6.2s): subtle HVAC room tone + soft keyboard clicks + laptop lid close at 4.9s
    office_env = np.clip((t - 0.0) / 0.4, 0, 1) * np.clip((6.2 - t) / 0.35, 0, 1)
    hvac = sosfilt(butter(2, [120, 420], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
    hvac /= max(float(np.max(np.abs(hvac))), 1e-6)
    y += 0.03 * hvac * office_env

    for tc in [0.65, 0.84, 1.02, 1.25, 1.55, 1.72, 1.91, 2.35, 2.52, 2.71, 2.94, 3.15, 3.65, 3.85]:
        idx = int(tc * sr)
        ln = min(n - idx, int(0.035 * sr))
        if ln > 0:
            tt = np.arange(ln) / sr
            click = sosfilt(butter(2, [1600, 4200], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(ln)) * np.exp(-tt * 140.0)
            y[idx:idx + ln] += 0.14 * click

    # Laptop lid soft snap at 4.85s
    lid_idx = int(4.85 * sr)
    lid_len = min(n - lid_idx, int(0.18 * sr))
    if lid_len > 0:
        tl = np.arange(lid_len) / sr
        snap = np.sin(2 * np.pi * (160.0 * np.exp(-tl * 26.0) + 65.0) * tl) * np.exp(-tl * 34.0)
        y[lid_idx:lid_idx + lid_len] += 0.24 * snap

    # 2. Warm retirement party room glow (6.3 - 14.5s, fading during Shot 3 farewell)
    party_env = np.clip((t - 6.3) / 0.5, 0, 1) * np.clip((14.8 - t) / 2.2, 0, 1)
    noise = rng.standard_normal(n)
    sos_party = butter(2, [280, 1600], btype="bandpass", fs=sr, output="sos")
    murmur = sosfilt(sos_party, noise)
    murmur /= max(float(np.max(np.abs(murmur))), 1e-6)
    lfo = 0.65 + 0.35 * np.sin(2 * np.pi * 0.6 * t)
    y += 0.14 * murmur * party_env * lfo

    # Festive warm bell/glass clink chimes (B4, D#5, F#5, B5)
    for tc, f0, amp in [(7.1, 1480.0, 0.11), (8.4, 1975.5, 0.09), (9.8, 1244.5, 0.10), (11.1, 2489.0, 0.08), (12.1, 1864.7, 0.09)]:
        idx = int(tc * sr)
        ln = min(n - idx, int(0.9 * sr))
        if ln > 0:
            tt = np.arange(ln) / sr
            clink = (np.sin(2 * np.pi * f0 * tt) + 0.45 * np.sin(2 * np.pi * f0 * 2.41 * tt)) * np.exp(-tt * 7.5)
            y[idx:idx + ln] += amp * clink

    # 3. Soft wooden door-close thud at 15.25s (end of Shot 3 farewell transition)
    d_idx = int(15.25 * sr)
    d_len = min(n - d_idx, int(0.35 * sr))
    if d_len > 0:
        td = np.arange(d_len) / sr
        thud = np.sin(2 * np.pi * (88.0 * np.exp(-td * 14.0) + 38.0) * td) * np.exp(-td * 18.0)
        latch = sosfilt(butter(2, [900, 2600], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(d_len)) * np.exp(-td * 45.0)
        y[d_idx:d_idx + d_len] += 0.34 * thud + 0.08 * latch

    # 4. Lonely apartment: subtle cold air + 1 Hz wall-clock tick-tock (15.8s - 22.0s)
    lonely_env = np.clip((t - 15.7) / 0.6, 0, 1) * np.clip((24.8 - t) / 0.8, 0, 1)
    air = sosfilt(butter(2, [180, 900], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
    air /= max(float(np.max(np.abs(air))), 1e-6)
    y += 0.032 * air * lonely_env

    for k, tc in enumerate([16.2, 17.2, 18.2, 19.2, 20.2, 21.2]):
        idx = int(tc * sr)
        ln = min(n - idx, int(0.06 * sr))
        if ln > 0:
            tt = np.arange(ln) / sr
            f_tick = 1850.0 if k % 2 == 0 else 1420.0
            tick_s = np.sin(2 * np.pi * f_tick * tt) * np.exp(-tt * 95.0)
            y[idx:idx + ln] += 0.16 * tick_s

    # 5. Soft paper flyer rustle at 21.6s
    p_idx = int(21.6 * sr)
    p_len = min(n - p_idx, int(0.45 * sr))
    if p_len > 0:
        tp = np.arange(p_len) / sr
        rustle = sosfilt(butter(2, [2200, 5800], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(p_len))
        rustle *= np.sin(np.pi * tp / 0.45) ** 1.5
        y[p_idx:p_idx + p_len] += 0.09 * rustle

    # 6. CyHulu gentle awakening chime at 23.6s -> dissolves into Part I Bar 1!
    c_idx = int(23.6 * sr)
    c_len = min(n - c_idx, int(1.6 * sr))
    if c_len > 0:
        tc_arr = np.arange(c_len) / sr
        chime = (
            0.55 * np.sin(2 * np.pi * 415.3 * 1.0128 * tc_arr)
            + 0.35 * np.sin(2 * np.pi * 622.25 * 1.0128 * tc_arr)
            + 0.22 * np.sin(2 * np.pi * 987.77 * 1.0128 * tc_arr)
        ) * (1 - np.exp(-tc_arr * 22.0)) * np.exp(-tc_arr * 1.7)
        y[c_idx:c_idx + c_len] += 0.18 * chime

    # Clean edge fades & pack PCM16
    fi, fo = int(0.05 * sr), int(0.15 * sr)
    y[:fi] *= np.linspace(0, 1, fi)
    y[-fo:] *= np.linspace(1, 0, fo)
    pcm = (np.clip(y, -0.95, 0.95) * 32767.0).astype("<i2")
    return {
        "name": "Prologue Retirement SFX.wav",
        "sampleRate": sr,
        "channels": 1,
        "frames": int(len(pcm)),
        "pcm": base64.b64encode(pcm.tobytes()).decode("ascii"),
    }


def main() -> None:
    p1 = json.loads((DEMO / "AcousmaticMist.json").read_text(encoding="utf-8"))
    p2 = json.loads((DEMO / "PlazaArchipelagos.json").read_text(encoding="utf-8"))
    r1 = json.loads((RACKS / "AcousmaticMist.json").read_text(encoding="utf-8"))
    r2 = json.loads((RACKS / "PlazaArchipelagos.json").read_text(encoding="utf-8"))
    d1 = json.loads((DESC / "AcousmaticMist.json").read_text(encoding="utf-8"))
    d2 = json.loads((DESC / "PlazaArchipelagos.json").read_text(encoding="utf-8"))
    m1 = json.loads((PATCHES / "acousmatic-mist" / "manifest.json").read_text(encoding="utf-8"))
    m2 = json.loads((PATCHES / "plaza-archipelagos" / "manifest.json").read_text(encoding="utf-8"))

    # 1. Merge audioAssets + Prologue ambient SFX asset
    assets: dict[str, dict] = {"prologue_sfx": make_prologue_sfx()}
    for k, v in (p1.get("audioAssets") or {}).items():
        assets[f"p1_{k}"] = v
    for k, v in (p2.get("audioAssets") or {}).items():
        assets[f"p2_{k}"] = v

    # 2. Merge tracks (shift Part I by +OFFSET_P1, Part II by +OFFSET_P2)
    tracks: list[dict] = []
    for idx, tr in enumerate(p1["tracks"]):
        t = json.loads(json.dumps(tr))
        t["name"] = f"I · {t['name']}"
        for ev in t.get("events", []):
            ev["tick"] = int(ev["tick"]) + OFFSET_P1
        for clip in t.get("audioClips", []):
            clip["id"] = f"p1-{clip['id']}"
            clip["assetId"] = f"p1_{clip['assetId']}"
            clip["startTick"] = int(clip["startTick"]) + OFFSET_P1
        # Place the 16s Prologue ambient SFX clip at tick 0 on Part I's ghost audio track (track 8)!
        if t.get("id") == "mist-hulusi-acousmatic":
            psfx = assets["prologue_sfx"]
            t.setdefault("audioClips", []).insert(0, {
                "id": "prologue-retirement-sfx",
                "name": "Prologue · 退休派对与独居钟声",
                "startTick": 0,
                "assetId": "prologue_sfx",
                "offset": 0,
                "duration": psfx["frames"] / ASSET_SR,
            })
        tracks.append(t)

    for tr in p2["tracks"]:
        t = json.loads(json.dumps(tr))
        t["name"] = f"II · {t['name']}"
        for ev in t.get("events", []):
            ev["tick"] = int(ev["tick"]) + OFFSET_P2
        for clip in t.get("audioClips", []):
            clip["id"] = f"p2-{clip['id']}"
            clip["assetId"] = f"p2_{clip['assetId']}"
            clip["startTick"] = int(clip["startTick"]) + OFFSET_P2
        tracks.append(t)

    # 3. Merge automation lanes (Prologue + Part I Solo Boat + Part II)
    p1_lanes = p1.get("automation") or []
    p2_lanes = p2.get("automation") or []

    master_lanes: dict[tuple[str, str], dict] = {}
    track_lanes: list[dict] = []

    for lane in p1_lanes:
        ln = json.loads(json.dumps(lane))
        if ln["trackId"] == "master":
            # Replace Part I's old master stage lanes with our cohesive Retirement -> Solo Boat story arc below!
            continue
        ln["id"] = f"p1-{ln['id']}"
        ln["points"] = dedup_points([{"tick": int(pt["tick"]) + OFFSET_P1, "value": pt["value"]} for pt in ln["points"]])
        track_lanes.append(ln)

    # Build cohesive 8-bar Prologue (0..OFFSET_P1) + Part I Solo Boat (OFFSET_P1..OFFSET_P2) UE-Sequencer Stage lanes!
    def mk_stage(lid, addr, label, lo, hi, pts, step=1, interp="step"):
        return {
            "id": lid, "trackId": "master", "device": "stage", "address": addr, "label": label,
            "min": lo, "max": hi, "step": step, "scale": "linear", "mode": "read", "interpolation": interp,
            "points": dedup_points([{"tick": int(t), "value": float(v)} for t, v in pts]),
        }

    # Enum indices (matching src/model/stage-automation.ts):
    # world  (0..12): 0=river, 1=yunnan, 3=kl-home, 11=retirement-party, 12=office-desk
    # camera (0..14): 0=hero, 1=orbit, 2=fingering, 8=office-desk, 9=party-wide, 10=party-farewell, 11=lonely-room, 12=flyer-closeup, 13=cake-pillow, 14=window-timelapse
    # action (0..9) : 0=play, 1=work-finish, 2=toast, 3=wave, 4=sit-lonely, 5=look-flyer, 6=pickup-hulusi, 7=row, 8=listen, 9=bow
    # guests (0..5) : 0=none, 1=ai-duet, 2=plaza-build, 3=plaza-full, 4=remote-trio, 5=office-party
    p1_stage_seed = [
        mk_stage("stage-world", "world", "Stage · 场景 World", 0, 12, [
            (0, 12/12),                          # Bar 1-2 (0:00-0:06): Shot 1 Last Day at Office!
            (2 * 1920, 11/12),                   # Bar 3-7 (0:06-0:22): Unified Office Party -> Farewell -> Cake Pillow -> City Sun-to-Moon Window!
            (7 * 1920, 3/12),                    # Bar 8-10 (0:22-0:31.5): Lonely Home -> Flyer Push-In -> Clean Pickup CyHulu!
            (OFFSET_P1, 0/12),                   # Part I Bar 1: Solo Boat on Ink River!
            (OFFSET_P1 + 16 * 1920, 1/12),       # Part I Bar 17: Yunnan Bamboo Dawn
            (OFFSET_P1 + 26 * 1920, 0/12),       # Part I Bar 27: Calm Ink River mist
        ]),
        mk_stage("stage-camera", "camera", "Stage · 镜头 Camera", 0, 14, [
            (0, 8/14),                           # Bar 1-2: office-desk (Tilt-Up & Pull-Back Reveal)
            (2 * 1920, 9/14),                    # Bar 3-4: party-wide (Curved Arc Tracking around cake & colleagues)
            (4 * 1920, 10/14),                   # Bar 5: party-farewell (Smooth Dolly Out)
            (5 * 1920, 13/14),                   # Bar 6: Pillow Shot A — cake-pillow (Cake & 2 Cups twilight macro glide!)
            (6 * 1920, 14/14),                   # Bar 7: Pillow Shot B — window-timelapse (City Sun-to-Moon time-lapse!)
            (7 * 1920, 11/14),                   # Bar 8: lonely-room (Slow Tilt-Down from night window to Alan)
            (int(8.25 * 1920), 12/14),           # Bar 9: flyer-closeup (Smooth Push-In to bilingual Senior Music Academy flyer!)
            (int(9.25 * 1920), 8/14),            # Bar 10: office-desk MCU (Smooth Pull-Back as Alan lifts CyHulu cleanly!)
            (OFFSET_P1, 0/14),                   # Part I Bar 1: hero (Solo Boat rowing out into ink river mist)
            (OFFSET_P1 + 8 * 1920, 2/14),        # fingering (3/4 close-up on hands & 7 holes!)
            (OFFSET_P1 + 16 * 1920, 1/14),       # orbit (Yunnan bamboo valley dawn breakthrough!)
            (OFFSET_P1 + 25 * 1920, 0/14),       # hero (serene ink river resolution)
        ]),
        mk_stage("stage-camera-cut", "cameraCut", "Stage · 切镜 CameraCut", 0, 1, [
            (0, 1.0),                            # Start clean on Office
            (2 * 1920, 0.0),                     # Smooth (swapped behind warm dissolve veil!)
            (4 * 1920, 0.0),                     # Smooth Dolly Out for Farewell!
            (5 * 1920, 1.0),                     # Crisp Film Cut into Cake & Cups Pillow Shot!
            (6 * 1920, 0.0),                     # Smooth Sweep up into City Sun-to-Moon Window Time-Lapse!
            (7 * 1920, 0.0),                     # Smooth (swapped behind slow fade-to-black into Lonely Room!)
            (int(8.25 * 1920), 0.0),             # Smooth cinematic Push-In from Lonely Room -> Flyer ECU!
            (int(9.25 * 1920), 0.0),             # Smooth Pull-Back & Tilt-Up as Alan lifts CyHulu!
            (OFFSET_P1, 0.0),                    # Smooth Xuan-mist dissolve into Part I Solo Boat!
        ]),
        mk_stage("stage-action", "action", "Stage · 动作 Action", 0, 9, [
            (0, 1/9),                            # Bar 1-2: work-finish (Last Day at Office)
            (2 * 1920, 2/9),                     # Bar 3-4: toast (Retirement Party — cup, NO Hulusi!)
            (4 * 1920, 3/9),                     # Bar 5-7: wave (Farewell Transition)
            (7 * 1920, 4/9),                     # Bar 8: sit-lonely (Legless bow-slump posture)
            (int(8.25 * 1920), 5/9),             # Bar 9: look-flyer (Reading Senior Music Academy flyer)
            (int(9.25 * 1920), 6/9),             # Bar 10: pickup-hulusi (Clean zero-clipping lift of CyHulu!)
            (OFFSET_P1, 7/9),                    # Part I Bar 1-4: Solo Boat rowing
            (OFFSET_P1 + 4 * 1920, 0/9),         # Part I Bar 5+: Playing CyHulu!
            # Part II Bars 5-12: Home AI Duet call-and-response (Alan plays vs listens!)
            (OFFSET_P2 + 4 * 1440, 0/9),         # Bar 5: Alan plays
            (OFFSET_P2 + 6 * 1440, 8/9),         # Bar 7: Alan listens to AI reply!
            (OFFSET_P2 + 8 * 1440, 0/9),         # Bar 9: Alan plays answer!
            (OFFSET_P2 + 10 * 1440, 8/9),        # Bar 11: Alan listens to AI!
            (OFFSET_P2 + 12 * 1440, 0/9),        # Bar 13+: Play together through Split Fiction, Relay & Reunion!
            # Part II Finale Curtain Call (Bars 111-114)
            (OFFSET_P2 + 110 * 1440, 9/9),       # Bar 111: Graceful bow on solo boat
            (OFFSET_P2 + 112 * 1440, 3/9),       # Bar 113: Warm curtain-call wave!
        ]),
        mk_stage("stage-variant", "variant", "Stage · 角色 Variant", 0, 10, [
            (0, 0/10),                           # alan throughout Prologue & Part I!
        ]),
        mk_stage("stage-shader", "charShader", "Stage · 人物 Shader", 0, 6, [
            (0, 0/6),                            # toon (Office + Party + Lonely + Solo Boat — cohesive warm toon!)
        ]),
        mk_stage("stage-post", "postStyle", "Stage · 后期风格 Post", 0, 3, [
            (0, 0/3),                            # toon (crisp 60fps throughout Prologue & Part I!)
        ]),
        mk_stage("stage-guests", "guests", "Stage · 群像 Guests", 0, 5, [
            (0, 0/5),                            # none (alone at office desk)
            (2 * 1920, 5/5),                     # office-party (2 understated neutral colleagues holding cups!)
            (4 * 1920, 0/5),                     # none (colleagues wave & walk out during Shot 3 farewell!)
            (OFFSET_P1, 0/5),                    # none throughout ALL of Part I (Alan practices alone on the boat!)
        ]),
        mk_stage("stage-split", "split", "Stage · 分屏 Split", 0, 2, [(0, 0/2)]),
        mk_stage("stage-split-angle", "splitAngle", "Stage · 分屏角度 SplitAngle", -90, 90, [
            (0, 0.5),                                      # 0 deg vertical default
            (OFFSET_P2 + 12 * 1440, 0.5),                  # Part II Bar 13: manga-home opens 0 deg
            (OFFSET_P2 + 15 * 1440, (16 + 90) / 180.0),    # Bar 16: gentle Split Fiction tilt +16 deg
            (OFFSET_P2 + 18 * 1440, (-12 + 90) / 180.0),   # Bar 19: counter-swing -12 deg
            (OFFSET_P2 + 20 * 1440, 0.5),                  # Bar 21: return 0 deg
            (OFFSET_P2 + 44 * 1440, 0.5),                  # Part II Bar 45: manga-cyber opens 0 deg
            (OFFSET_P2 + 45 * 1440, (22 + 90) / 180.0),    # Bar 46: bold cyber tilt +22 deg!
            (OFFSET_P2 + 47 * 1440, (-18 + 90) / 180.0),   # Bar 48: swing -18 deg!
            (OFFSET_P2 + 48 * 1440, 0.5),                  # Bar 49: return 0 deg
        ], 1, "linear"),
        mk_stage("stage-note", "note", "Stage · 葫芦丝指法音高 Note", 0, 127, extract_hulusi_note_lane(tracks, assets)),
        mk_stage("stage-distortion", "distortion", "Stage · 鱼眼畸变 Distortion", -0.2, 0.85, [(0, 0.19)], 0.01, "linear"),
        mk_stage("stage-chromatic", "chromatic", "Stage · RGB色差 Chromatic", 0.0, 0.03, [(0, 0.0)], 0.001, "linear"),
        mk_stage("stage-flash", "invertFlash", "Stage · 闪白反相 Flash", 0.0, 1.0, [(0, 0.0)], 0.01, "linear"),
    ]
    for ln in p1_stage_seed:
        master_lanes[(ln["device"], ln["address"])] = ln

    for lane in p2_lanes:
        ln = json.loads(json.dumps(lane))
        shifted_pts = [{"tick": int(pt["tick"]) + OFFSET_P2, "value": pt["value"]} for pt in ln["points"]]
        if ln["trackId"] == "master":
            key = (ln["device"], ln["address"])
            if key == ("mixer", "bpm"):
                pts = [
                    {"tick": 0, "value": bpm_norm(76.0)},
                    {"tick": OFFSET_P2 - 1, "value": bpm_norm(76.0)},
                ] + shifted_pts
                ln["points"] = dedup_points(pts)
                master_lanes[key] = ln
            elif key in master_lanes:
                # Safely rescale Part II normalized discrete values if the enum grew in stage-automation.ts!
                old_hi = float(ln.get("max", 1.0))
                old_lo = float(ln.get("min", 0.0))
                new_hi = float(master_lanes[key].get("max", old_hi))
                new_lo = float(master_lanes[key].get("min", old_lo))
                if (old_hi != new_hi or old_lo != new_lo) and (new_hi > new_lo):
                    rescaled = []
                    for pt in shifted_pts:
                        phys = old_lo + float(pt["value"]) * (old_hi - old_lo)
                        rescaled.append({"tick": pt["tick"], "value": (phys - new_lo) / (new_hi - new_lo)})
                    shifted_pts = rescaled
                master_lanes[key]["points"] = dedup_points(master_lanes[key]["points"] + shifted_pts)
            else:
                ln["points"] = dedup_points(shifted_pts)
                master_lanes[key] = ln
        else:
            ln["id"] = f"p2-{ln['id']}"
            ln["points"] = dedup_points(shifted_pts)
            track_lanes.append(ln)

    # Keep Solo Boat Finale (Part II Bar 107+) in warm cohesive toon shading (NOT ink-outline / dither-ink!)
    finale_tick = OFFSET_P2 + 106 * 1440
    for key in [("stage", "charShader"), ("stage", "postStyle")]:
        if key in master_lanes:
            pts = [pt for pt in master_lanes[key]["points"] if pt["tick"] < finale_tick]
            pts.append({"tick": finale_tick, "value": 0.0})
            master_lanes[key]["points"] = dedup_points(pts)

    automation = list(master_lanes.values()) + track_lanes

    # 4. Build unified timing & global_events
    end_tick = OFFSET_P2 + int(p2["timing"]["end_tick"])
    t1_us = int(p1["timing"]["default_tempo_us_per_quarter"])  # 76 BPM unified across Prologue + Part I!
    t0_us = t1_us
    t2_us = int(p2["timing"]["default_tempo_us_per_quarter"])
    global_events = [
        {"tick": 0, "order": 0, "kind": "meta", "type": 88, "data": [4, 2, 24, 8]},
        {"tick": 0, "order": 1, "kind": "meta", "type": 81, "data": [(t0_us >> 16) & 255, (t0_us >> 8) & 255, t0_us & 255]},
        {"tick": OFFSET_P1, "order": 2, "kind": "meta", "type": 88, "data": [4, 2, 24, 8]},
        {"tick": OFFSET_P1, "order": 3, "kind": "meta", "type": 81, "data": [(t1_us >> 16) & 255, (t1_us >> 8) & 255, t1_us & 255]},
        {"tick": OFFSET_P2, "order": 4, "kind": "meta", "type": 88, "data": [3, 2, 24, 8]},
        {"tick": OFFSET_P2, "order": 5, "kind": "meta", "type": 81, "data": [(t2_us >> 16) & 255, (t2_us >> 8) & 255, t2_us & 255]},
    ]

    project = {
        "schema": "shallowgroove-midi-project-v2",
        "title": "《虚实穿行 · 阿兰的退休物语》5分钟完整版 (序幕 + I. 入雾独舟 + II. 穿行众乐)",
        "timing": {
            "ppqn": 480,
            "end_tick": end_tick,
            "default_tempo_us_per_quarter": t0_us,
            "bpm": 76.0,
        },
        "global_events": global_events,
        "audioAssets": assets,
        "tracks": tracks,
        "automation": automation,
    }

    # 5. Merge racks (chains "0".."8" from r1, "9".."23" from r2 + upgraded Master EQ/Comp!)
    chains: dict[str, list] = {}
    n1 = len(p1["tracks"])
    for k, v in r1["chains"].items():
        if k.isdigit():
            chains[k] = v
    for k, v in r2["chains"].items():
        if k.isdigit():
            chains[str(int(k) + n1)] = v
        else:
            chains[k] = v

    rack = {
        "chains": chains,
        "sends": list(r1["sends"]) + list(r2["sends"]),
        "buses": r2["buses"],
    }

    # 6. Merge track descriptions
    desc = {
        "project_id": "TraverseTheReality",
        "locale_fallback": "zh-CN",
        "tracks": list(d1["tracks"]) + list(d2["tracks"]),
    }

    # 7. Merge patch bank into patches/traverse-the-reality/
    out_patch_dir = PATCHES / "traverse-the-reality"
    out_patch_dir.mkdir(parents=True, exist_ok=True)
    for src_dir, manifest in [(PATCHES / "acousmatic-mist", m1), (PATCHES / "plaza-archipelagos", m2)]:
        for patch in manifest["patches"]:
            shutil.copy2(src_dir / patch["file"], out_patch_dir / patch["file"])

    sources_by_id = {}
    for src in (m1.get("sources") or []) + (m2.get("sources") or []):
        sources_by_id[src["id"]] = src

    merged_manifest = {
        "schema": m2.get("schema", "shallowgroove-patch-bank-v1"),
        "project_id": "TraverseTheReality",
        "sources": list(sources_by_id.values()),
        "patches": list(m1["patches"]) + list(m2["patches"]),
    }
    (out_patch_dir / "manifest.json").write_text(json.dumps(merged_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    (DEMO / "TraverseTheReality.json").write_text(json.dumps(project, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (RACKS / "TraverseTheReality.json").write_text(json.dumps(rack, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (DESC / "TraverseTheReality.json").write_text(json.dumps(desc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    print(f"Wrote TraverseTheReality.json: {len(tracks)} tracks, {len(assets)} audio assets (incl. 16s retirement prologue SFX), {len(automation)} automation lanes, end_tick={end_tick}.")


if __name__ == "__main__":
    main()
