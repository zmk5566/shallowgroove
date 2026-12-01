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

PROLOGUE_TICKS = 16 * 1920      # 30,720 ticks (14-bar cinematic Prologue + 2-bar rowing-in river lead-in @ 76 BPM = 50.53s!)
PART1_SPAN = 31 * 1920          # 59,520 ticks (Part I Bars 1-31)
OFFSET_P1 = PROLOGUE_TICKS
OFFSET_P2 = PROLOGUE_TICKS + PART1_SPAN  # 90,240 ticks
ASSET_SR = 24000

# Authentic 9-note B-key / G#m Hulusi scale matching CyHulu `fingering-map-v1.json`:
# 5̣=F#4(66), 6̣=G#4(68), 7̣=A#4(70), 1=B4(71), 2=C#5(73), 3=D#5(75), 4=E5(76), 5=F#5(78), 6=G#5(80)
HULUSI_SCALE_MIDI = np.array([66, 68, 70, 71, 73, 75, 76, 78, 80], dtype=np.int32)


def bpm_norm(bpm: float) -> float:
    return (bpm - 60.0) / 140.0


def dedup_points(pts: list[dict]) -> list[dict]:
    by_tick: dict[int, float] = {}
    for p in sorted(pts, key=lambda x: x["tick"]):
        by_tick[int(p["tick"])] = float(max(0.0, min(1.0, p["value"])))
    return [{"tick": t, "value": v} for t, v in sorted(by_tick.items())]


def build_tempo_segments(bpm_pts: list[dict]) -> list[tuple[int, float]]:
    """Return sorted (tick, bpm) step segments for exact seconds-to-tick integration."""
    segs: list[tuple[int, float]] = []
    for pt in sorted(bpm_pts, key=lambda x: int(x["tick"])):
        t = int(pt["tick"])
        bpm = 60.0 + float(pt["value"]) * 140.0
        if segs and segs[-1][0] == t:
            segs[-1] = (t, bpm)
        else:
            segs.append((t, bpm))
    return segs or [(0, 76.0)]


def advance_tick_by_seconds(start_tick: int, delta_sec: float, tempo_segs: list[tuple[int, float]]) -> int:
    """Integrate exact elapsed audio seconds across piece tempo changes (76 / 120->136->122->110 BPM)."""
    if delta_sec <= 0.0:
        return start_tick
    rem_sec = delta_sec
    cur_tick = float(start_tick)
    # Find active segment containing start_tick
    idx = 0
    for i, (seg_tick, _) in enumerate(tempo_segs):
        if seg_tick <= start_tick:
            idx = i
        else:
            break
    while rem_sec > 1e-9:
        bpm = tempo_segs[idx][1]
        tps = (bpm / 60.0) * 480.0
        if idx + 1 < len(tempo_segs):
            next_tick = float(tempo_segs[idx + 1][0])
            ticks_left = max(0.0, next_tick - cur_tick)
            sec_left = ticks_left / tps
            if rem_sec <= sec_left:
                cur_tick += rem_sec * tps
                rem_sec = 0.0
            else:
                cur_tick = next_tick
                rem_sec -= sec_left
                idx += 1
        else:
            cur_tick += rem_sec * tps
            rem_sec = 0.0
    return int(round(cur_tick))


def extract_hulusi_note_lane(
    tracks: list[dict],
    assets: dict[str, dict],
    tempo_segs: list[tuple[int, float]],
) -> list[tuple[int, float]]:
    """Melody-band pitch tracker on the user's real recorded Hulusi audio clips
    (`mist-hulusi-audio` in Part I and `ap-hulusi` in Part II):
    1. 4th-order 330-1150 Hz bandpass rejects the low drone pipe & breath rumble
    2. High-res FFT fundamental + subharmonic check prevents 2nd-harmonic octave jumps
    3. 5-frame median smoothing eliminates tongue-attack glitches
    4. Snaps strictly to the authentic 9-note B-key/G#m Hulusi scale [66..80]
    5. Uses exact multi-tempo integration so Part II fingering stays 100% locked!"""
    pts: list[tuple[int, float]] = [(0, 0.0)]
    target_ids = {"mist-hulusi-audio", "ap-hulusi"}
    for tr in tracks:
        if tr.get("id") not in target_ids:
            continue
        for clip in sorted(tr.get("audioClips", []), key=lambda c: int(c.get("startTick", 0))):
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
            if len(seg) < int(0.08 * sr):
                continue

            # Isolate the melody pipe (F#4=370Hz .. G#5=831Hz), rejecting the lower drone pipe!
            bp = sosfilt(butter(4, [330.0, 1150.0], btype="bandpass", fs=sr, output="sos"), seg)
            win = int(0.075 * sr)
            hop = int(0.055 * sr)
            nfft = 1 << int(np.ceil(np.log2(win * 4)))
            freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
            band_mask = (freqs >= 340.0) & (freqs <= 980.0)
            window = np.hanning(win)

            raw_frames: list[tuple[float, int]] = []
            for pos in range(0, len(bp) - win, hop):
                fr = bp[pos:pos + win] * window
                rms = float(np.sqrt(np.mean(fr * fr)))
                t_sec = (pos + win * 0.5) / sr
                if rms < 0.011:
                    raw_frames.append((t_sec, 0))
                    continue
                spec = np.abs(np.fft.rfft(fr, n=nfft))
                masked = spec * band_mask
                peak_idx = int(np.argmax(masked))
                peak_mag = float(masked[peak_idx])
                mean_mag = float(np.mean(spec[band_mask])) + 1e-9
                # Reject unvoiced breath noise (low spectral tonality)
                if peak_mag / mean_mag < 4.5:
                    raw_frames.append((t_sec, 0))
                    continue
                f0 = float(freqs[peak_idx])
                # Subharmonic guard: if f0/2 has a strong peak inside melody range, prefer fundamental
                if f0 > 680.0:
                    half_mask = (freqs >= f0 * 0.475) & (freqs <= f0 * 0.525) & band_mask
                    if np.any(half_mask):
                        half_idx = int(np.argmax(spec * half_mask))
                        if float(spec[half_idx]) > 0.28 * peak_mag:
                            f0 = float(freqs[half_idx])
                midi_f = 69.0 + 12.0 * np.log2(f0 / 440.0)
                # Snap to nearest authentic 9-note B-key / G#m Hulusi pitch
                nearest = int(HULUSI_SCALE_MIDI[int(np.argmin(np.abs(HULUSI_SCALE_MIDI - midi_f)))])
                raw_frames.append((t_sec, nearest))

            # 5-frame median smoothing over voiced runs to eliminate single-frame transient glitches
            smoothed: list[tuple[float, int]] = []
            n_fr = len(raw_frames)
            for idx_f, (t_sec, m) in enumerate(raw_frames):
                if m == 0:
                    smoothed.append((t_sec, 0))
                    continue
                lo = max(0, idx_f - 2)
                hi = min(n_fr, idx_f + 3)
                voiced = [raw_frames[j][1] for j in range(lo, hi) if raw_frames[j][1] > 0]
                med = int(np.median(voiced)) if voiced else m
                nearest = int(HULUSI_SCALE_MIDI[int(np.argmin(np.abs(HULUSI_SCALE_MIDI - med)))])
                smoothed.append((t_sec, nearest))

            prev_midi = 0
            for t_sec, midi in smoothed:
                tick = advance_tick_by_seconds(start_tick, t_sec, tempo_segs)
                if midi != prev_midi:
                    pts.append((tick, midi / 127.0 if midi > 0 else 0.0))
                    prev_midi = midi
            end_clip_tick = advance_tick_by_seconds(start_tick, len(seg) / sr, tempo_segs)
            if prev_midi != 0:
                pts.append((end_clip_tick, 0.0))
    return pts


def make_prologue_sfx(dur_sec: float = 50.53, sr: int = ASSET_SR) -> dict:
    """Synthesize a calm, unhurried 50.53s (16 bars @ 76 BPM) cinematic ambient SFX bed:
    0.0-7.8s  : Shot 1 — Quiet office hum, light keyboard clicks, laptop close snap + gentle sigh
    7.9-17.3s : Shot 2 — Warm retirement party room glow + festive glass clinks
    17.4-22.0s: Shot 3 — Farewell applause fade + receding footsteps + soft wooden door-close thud
    22.1-31.5s: Shot 4-5 — Quiet dusk room tone (Still Cake & Cups + Indigo City Sunset-to-Moonrise Window)
    31.6-41.8s: Shot 6-7 — Lonely apartment room tone + 1Hz wall-clock tick-tock + soft flyer paper rustle
    42.0-44.2s: Breath of silence & fade-to-black
    44.2-50.5s: Bars 15-16 — Tranquil misty river lapping + 2 soft wooden oar strokes as Alan rows in!"""
    n = int(dur_sec * sr)
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(2026)
    y = np.zeros(n, dtype=np.float64)

    # 1. Office Last Day (0.0 - 7.8s)
    office_env = np.clip((t - 0.0) / 0.4, 0, 1) * np.clip((7.8 - t) / 0.4, 0, 1)
    hvac = sosfilt(butter(2, [120, 420], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
    hvac /= max(float(np.max(np.abs(hvac))), 1e-6)
    y += 0.028 * hvac * office_env

    for tc in [0.85, 1.04, 1.24, 1.52, 1.85, 2.04, 2.25, 2.75, 2.94, 3.16, 3.42, 3.68, 4.15, 4.38, 4.62, 5.15]:
        idx = int(tc * sr)
        ln = min(n - idx, int(0.035 * sr))
        if ln > 0:
            tt = np.arange(ln) / sr
            click = sosfilt(butter(2, [1600, 4200], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(ln)) * np.exp(-tt * 140.0)
            y[idx:idx + ln] += 0.13 * click

    lid_idx = int(6.2 * sr)
    lid_len = min(n - lid_idx, int(0.18 * sr))
    if lid_len > 0:
        tl = np.arange(lid_len) / sr
        snap = np.sin(2 * np.pi * (160.0 * np.exp(-tl * 26.0) + 65.0) * tl) * np.exp(-tl * 34.0)
        y[lid_idx:lid_idx + lid_len] += 0.22 * snap

    # 2. Warm retirement party room glow (7.9 - 21.0s, gently fading during Shot 3 farewell)
    party_env = np.clip((t - 7.9) / 0.6, 0, 1) * np.clip((21.4 - t) / 3.2, 0, 1)
    noise = rng.standard_normal(n)
    sos_party = butter(2, [280, 1600], btype="bandpass", fs=sr, output="sos")
    murmur = sosfilt(sos_party, noise)
    murmur /= max(float(np.max(np.abs(murmur))), 1e-6)
    lfo = 0.65 + 0.35 * np.sin(2 * np.pi * 0.55 * t)
    y += 0.13 * murmur * party_env * lfo

    for tc, f0, amp in [(9.0, 1480.0, 0.10), (10.8, 1975.5, 0.08), (12.6, 1244.5, 0.09), (14.4, 2489.0, 0.07), (16.2, 1864.7, 0.08)]:
        idx = int(tc * sr)
        ln = min(n - idx, int(0.9 * sr))
        if ln > 0:
            tt = np.arange(ln) / sr
            clink = (np.sin(2 * np.pi * f0 * tt) + 0.45 * np.sin(2 * np.pi * f0 * 2.41 * tt)) * np.exp(-tt * 7.5)
            y[idx:idx + ln] += amp * clink

    # 3. Soft wooden door-close thud at 21.6s (end of Shot 3 farewell transition -> Still Cake & Window Pillow Shots)
    d_idx = int(21.6 * sr)
    d_len = min(n - d_idx, int(0.35 * sr))
    if d_len > 0:
        td = np.arange(d_len) / sr
        thud = np.sin(2 * np.pi * (88.0 * np.exp(-td * 14.0) + 38.0) * td) * np.exp(-td * 18.0)
        latch = sosfilt(butter(2, [900, 2600], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(d_len)) * np.exp(-td * 45.0)
        y[d_idx:d_idx + d_len] += 0.32 * thud + 0.07 * latch

    # 4. Quiet dusk -> Lonely apartment room tone + 1 Hz wall-clock tick-tock (22.2s - 42.0s)
    lonely_env = np.clip((t - 22.2) / 1.0, 0, 1) * np.clip((42.8 - t) / 1.4, 0, 1)
    air = sosfilt(butter(2, [180, 900], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
    air /= max(float(np.max(np.abs(air))), 1e-6)
    y += 0.028 * air * lonely_env

    for k, tc in enumerate([32.4, 33.4, 34.4, 35.4, 36.4, 37.4, 38.4, 39.4]):
        idx = int(tc * sr)
        ln = min(n - idx, int(0.06 * sr))
        if ln > 0:
            tt = np.arange(ln) / sr
            f_tick = 1850.0 if k % 2 == 0 else 1420.0
            tick_s = np.sin(2 * np.pi * f_tick * tt) * np.exp(-tt * 95.0)
            y[idx:idx + ln] += 0.14 * tick_s

    # 5. Soft paper flyer rustle at 38.6s (Shot 7 Flyer Close-Up hold, followed by quiet fade-to-black breath!)
    p_idx = int(38.6 * sr)
    p_len = min(n - p_idx, int(0.5 * sr))
    if p_len > 0:
        tp = np.arange(p_len) / sr
        rustle = sosfilt(butter(2, [2200, 5800], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(p_len))
        rustle *= np.sin(np.pi * tp / 0.5) ** 1.5
        y[p_idx:p_idx + p_len] += 0.08 * rustle

    # 6. Bars 15-16 (44.6s - 50.5s): Tranquil misty river lapping + 2 gentle wooden oar dips during Alan's row-loop intro!
    river_env = np.clip((t - 44.4) / 1.2, 0, 1) * np.clip((dur_sec - t) / 0.8, 0, 1)
    lap_lfo = 0.65 + 0.35 * np.sin(2 * np.pi * 0.38 * t)
    water = sosfilt(butter(2, [190, 950], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(n))
    water /= max(float(np.max(np.abs(water))), 1e-6)
    y += 0.048 * water * river_env * lap_lfo

    for oar_t in [45.6, 48.35]:
        o_idx = int(oar_t * sr)
        o_len = min(n - o_idx, int(1.15 * sr))
        if o_len > 0:
            to = np.arange(o_len) / sr
            # Soft wooden water-entry splash + warm low hull resonance
            splash = sosfilt(butter(2, [340, 1650], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(o_len))
            splash_env = np.sin(np.pi * np.clip(to / 1.1, 0, 1)) ** 1.4 * np.exp(-to * 1.35)
            hull = np.sin(2 * np.pi * (112.0 * np.exp(-to * 6.0) + 58.0) * to) * np.exp(-to * 9.5)
            y[o_idx:o_idx + o_len] += 0.095 * splash * splash_env + 0.06 * hull

    # Clean edge fades & pack PCM16
    fi, fo = int(0.05 * sr), int(0.6 * sr)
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

    # Extract exact piece tempo map (76 BPM Prologue+Part I, then Part II 120->136->122->110 BPM) BEFORE pitch extraction!
    p2_bpm_pts = []
    for lane in p2_lanes:
        if lane.get("trackId") == "master" and lane.get("device") == "mixer" and lane.get("address") == "bpm":
            p2_bpm_pts = [{"tick": int(pt["tick"]) + OFFSET_P2, "value": pt["value"]} for pt in lane["points"]]
            break
    unified_bpm_pts = [
        {"tick": 0, "value": bpm_norm(76.0)},
        {"tick": OFFSET_P2 - 1, "value": bpm_norm(76.0)},
    ] + p2_bpm_pts
    tempo_segs = build_tempo_segments(unified_bpm_pts)

    # Build cohesive 14-bar Prologue + 2-bar River Rowing Intro (0..OFFSET_P1) + Part I Solo Boat (OFFSET_P1..OFFSET_P2)!
    def mk_stage(lid, addr, label, lo, hi, pts, step=1, interp="step"):
        return {
            "id": lid, "trackId": "master", "device": "stage", "address": addr, "label": label,
            "min": lo, "max": hi, "step": step, "scale": "linear", "mode": "read", "interpolation": interp,
            "points": dedup_points([{"tick": int(t), "value": float(v)} for t, v in pts]),
        }

    # Enum indices (matching src/model/stage-automation.ts):
    # world  (0..12): 0=river, 1=yunnan, 3=kl-home, 11=retirement-party, 12=office-desk
    # camera (0..15): 0=hero, 1=orbit, 2=fingering, 8=office-desk, 9=party-wide, 10=party-farewell, 11=lonely-room, 12=flyer-closeup, 13=cake-pillow, 14=window-timelapse, 15=boat-distant
    # action (0..11): 0=play, 1=work-finish, 2=toast, 3=wave, 4=sit-lonely, 5=look-flyer, 6=pickup-hulusi, 7=row, 8=listen, 9=bow, 10=row-loop, 11=reveal
    # guests (0..5) : 0=none, 1=ai-duet, 2=plaza-build, 3=plaza-full, 4=remote-trio, 5=office-party
    p1_stage_seed = [
        mk_stage("stage-world", "world", "Stage · 场景 World", 0, 12, [
            (0, 12/12),                          # Bar 1-2.5 (0:00-0:07.9): Shot 1 Last Day at Office!
            (int(2.5 * 1920), 11/12),            # Bar 2.5-10 (0:07.9-0:31.6): Office Party -> Farewell -> Still Cake -> Indigo Window!
            (10 * 1920, 3/12),                   # Bar 10-14 (0:31.6-0:44.2): Lonely Home -> Flyer Hold -> Breath-Black Fade!
            (14 * 1920, 0/12),                   # Bar 15-16 (0:44.2-0:50.5): 3-Layer Ink-Wash River -> Alan rows in -> reveals CyHulu!
            (OFFSET_P1 + 16 * 1920, 1/12),       # Part I Bar 17: Yunnan Bamboo Dawn
            (OFFSET_P1 + 26 * 1920, 0/12),       # Part I Bar 27: Calm Ink River mist
        ]),
        mk_stage("stage-camera", "camera", "Stage · 镜头 Camera", 0, 15, [
            (0, 8/15),                           # Bar 1-2.5 (7.9s): office-desk (Calm Tilt-Up & Pull-Back)
            (int(2.5 * 1920), 9/15),             # Bar 2.5-5.5 (9.5s): party-wide (Warm Office Party)
            (int(5.5 * 1920), 10/15),            # Bar 5.5-7 (4.7s): party-farewell (Smooth Dolly Out)
            (7 * 1920, 13/15),                   # Bar 7-8.5 (4.7s): Pillow Shot A — Dead-Steady Cake & Cups!
            (int(8.5 * 1920), 14/15),            # Bar 8.5-10 (4.7s): Pillow Shot B — Soft Indigo Sun-to-Moon Window!
            (10 * 1920, 11/15),                  # Bar 10-12 (6.3s): lonely-room (Slow Pan-Down from night window to Alan)
            (12 * 1920, 12/15),                  # Bar 12-14 (6.3s): flyer-closeup (Unhurried Push-In & Quiet Hold -> Fade-to-Black!)
            (14 * 1920, 15/15),                  # Bar 15-16.75 (~5.5s): boat-distant (High-diagonal reed sweep -> tiny Alan rows in!)
            (int(15.75 * 1920), 0/15),           # Bar 16.75 -> Part I Bar 5: hero (Smooth push-in as Alan lays oar down & lifts CyHulu!)
            (OFFSET_P1 + 4 * 1920, 2/15),        # Part I Bar 5-16: fingering (3/4 close-up on authentic 7-hole finger work!)
            (OFFSET_P1 + 16 * 1920, 1/15),       # Part I Bar 17-25: orbit (Yunnan bamboo valley dawn breakthrough!)
            (OFFSET_P1 + 25 * 1920, 0/15),       # Part I Bar 26-31: hero (serene ink river resolution)
        ]),
        mk_stage("stage-camera-cut", "cameraCut", "Stage · 切镜 CameraCut", 0, 1, [
            (0, 1.0),                            # Start clean on Office
            (int(2.5 * 1920), 0.0),              # Smooth (swapped behind warm dissolve veil!)
            (int(5.5 * 1920), 0.0),              # Smooth Dolly Out for Farewell!
            (7 * 1920, 1.0),                     # Clean Film Cut into Dead-Steady Cake & Cups Pillow Shot!
            (int(8.5 * 1920), 1.0),              # Clean Film Cut into Soft Indigo City Window!
            (10 * 1920, 0.0),                    # Smooth (swapped behind fade-to-black into Lonely Room!)
            (12 * 1920, 0.0),                    # Smooth Push-In from Lonely Room -> Flyer Hold!
            (14 * 1920, 0.0),                    # Breath-Black Fade into 3-Layer Shanshui River & Rowing Intro!
        ]),
        mk_stage("stage-action", "action", "Stage · 动作 Action", 0, 11, [
            (0, 1/11),                           # Bar 1-2.5: work-finish (Last Day at Office)
            (int(2.5 * 1920), 2/11),             # Bar 2.5-5.5: toast (Retirement Party — upright cup, rounded hands!)
            (int(5.5 * 1920), 3/11),             # Bar 5.5-10: wave (Farewell Transition)
            (10 * 1920, 4/11),                   # Bar 10-12: sit-lonely (Legless bow-slump posture)
            (12 * 1920, 5/11),                   # Bar 12-14: look-flyer (Quiet contemplation -> Breath-Black Fade!)
            (14 * 1920, 10/11),                  # Bar 15-16.75: row-loop (Seamless infinite rowing across 3-layer Shanshui river!)
            (int(15.75 * 1920), 11/11),          # Bar 16.75 -> Part I Bar 1.45 (2.2s): reveal (Lays oar down & lifts CyHulu cleanly!)
            (OFFSET_P1 + 864, 0/11),             # Part I Bar 1.45 (0.16s before 1st D#5 note at +960!): play (CyHulu already at lips!)
            # Part II Bars 5-12: Home AI Duet call-and-response (Alan plays vs listens!)
            (OFFSET_P2 + 4 * 1440, 0/11),        # Bar 5: Alan plays
            (OFFSET_P2 + 6 * 1440, 8/11),        # Bar 7: Alan listens to AI reply!
            (OFFSET_P2 + 8 * 1440, 0/11),        # Bar 9: Alan plays answer!
            (OFFSET_P2 + 10 * 1440, 8/11),       # Bar 11: Alan listens to AI!
            (OFFSET_P2 + 12 * 1440, 0/11),       # Bar 13+: Play together through Split Fiction, Relay & Reunion!
            # Part II Finale Curtain Call (Bars 111-114)
            (OFFSET_P2 + 110 * 1440, 9/11),      # Bar 111: Graceful bow on solo boat
            (OFFSET_P2 + 112 * 1440, 3/11),      # Bar 113: Warm curtain-call wave!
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
            (int(2.5 * 1920), 5/5),              # office-party (2 understated neutral colleagues holding cups!)
            (int(5.5 * 1920), 0/5),              # none (colleagues wave & walk out during farewell!)
            (14 * 1920, 0/5),                    # none throughout ALL of River Intro & Part I (Alan practices alone!)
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
        mk_stage("stage-note", "note", "Stage · 葫芦丝指法音高 Note", 0, 127, extract_hulusi_note_lane(tracks, assets, tempo_segs)),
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
