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

    # 3b. Gentle breath-blow whoosh at 23.35s (Shot 4 Cake Close-Up — blows out the 3 retirement candles!)
    b_idx = int(23.35 * sr)
    b_len = min(n - b_idx, int(0.62 * sr))
    if b_len > 0:
        tb = np.arange(b_len) / sr
        puff = sosfilt(butter(2, [380, 2100], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(b_len))
        puff_env = np.sin(np.pi * np.clip(tb / 0.58, 0, 1)) ** 1.3 * np.exp(-tb * 2.2)
        y[b_idx:b_idx + b_len] += 0.22 * puff * puff_env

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

    # Canonical enums matching ShallowGroove-native/src/model/stage-automation.ts 1:1 (ZERO index drift!)
    WORLDS = ['river','yunnan','globe','kl-home','saikung-home','park-plaza','big-river','storm-ocean','cyber-ocean','acg-room','furry-camp','retirement-party','office-desk']
    CAMERAS = ['hero','orbit','fingering','fisheye-rush','top-plaza','globe-dive','duet-home','orbit-360','office-desk','party-wide','party-farewell','lonely-room','flyer-closeup','cake-pillow','window-timelapse','boat-distant','tablet-electric','river-drift','bamboo-canopy','cyber-low-dutch','relay-closeup','relay-low-arc','plaza-cuts','bird-carry','bird-plunge','river-poetic-pull']
    VARIANTS = ['alan','yunnan','taishan','qipao','student','bearded','acg','furry','cyber','colleague','colleague-b']
    SHADERS = ['toon','dither-1bit','ink-outline','hologram','chromatic-glitch','thermal','wireframe']
    POSTS = ['toon','dither-ink','dither-color','cyber-glitch']
    GUESTS = ['none','ai-duet','plaza-build','plaza-full','remote-trio','office-party','saikung-duet','cyber-duet']
    SPLITS = ['off','manga-home','manga-cyber']
    ACTIONS = ['play','work-finish','toast','wave','sit-lonely','look-flyer','pickup-hulusi','row','listen','bow','row-loop','reveal']

    def ev(enum_list: list[str], name: str) -> float:
        return enum_list.index(name) / float(len(enum_list) - 1)

    def p1bar(bar_1based: float) -> int:
        return OFFSET_P1 + int(round((bar_1based - 1.0) * 1920))

    def gbar(global_bar_1based: float) -> int:
        """Exact tick for ANY global bar (Bars 1..47 = 4/4 @ 1920, Bars 48..161 = 3/4 @ 1440)."""
        if global_bar_1based < 48.0:
            return int(round((global_bar_1based - 1.0) * 1920))
        return OFFSET_P2 + int(round((global_bar_1based - 48.0) * 1440))

    def mk_stage(lid, addr, label, lo, hi, pts, step=1, interp="step"):
        return {
            "id": lid, "trackId": "master", "device": "stage", "address": addr, "label": label,
            "min": lo, "max": hi, "step": step, "scale": "linear", "mode": "read", "interpolation": interp,
            "points": dedup_points([{"tick": int(t), "value": float(v)} for t, v in pts]),
        }

    # Unified 161-Bar Director's Master Stage Choreography (100% beat-locked, bespoke cameras, 1:1 timbre->character!)
    unified_stage_lanes = [
        mk_stage("stage-world", "world", "Stage · 场景 World", 0, len(WORLDS) - 1, [
            # Prologue (Bars 1-16)
            (gbar(1.0),   ev(WORLDS, 'office-desk')),        # Bar 1-3.5: Last Day at Office
            (gbar(3.5),   ev(WORLDS, 'retirement-party')),   # Bar 3.5-11: Party -> Farewell -> Cake Blowout -> Window
            (gbar(11.0),  ev(WORLDS, 'kl-home')),            # Bar 11-15: Lonely Home -> Flyer Hold
            (gbar(15.0),  ev(WORLDS, 'river')),              # Bar 15-32: Song-Dynasty Ink River (Rowing Intro + Part I)
            # Part I (Bars 17-47)
            (gbar(33.0),  ev(WORLDS, 'yunnan')),             # Bar 33-42: Yunnan Bamboo Dawn (ZERO flicker!)
            (gbar(43.0),  ev(WORLDS, 'river')),              # Bar 43-47: Serene Ink River closing Part I
            # Part II Home AI Duet (Bars 48-83)
            (gbar(48.0),  ev(WORLDS, 'kl-home')),            # Bar 48-83: Alan's Home (Solo -> AI F2F -> Split -> AI F2F -> Bar 81 Tablet!)
            # Part II Electronic Awakening & Global Arc (Bars 84-99)
            (gbar(84.0),  ev(WORLDS, 'cyber-ocean')),        # Bar 84-95: Electronic Drop (136 BPM, E-Plug + Acid!) -> Bar 92 Cyber Split
            (gbar(96.0),  ev(WORLDS, 'globe')),              # Bar 96-99: Global Remote Trio Connection
            # Part II Personal-World Relay (Bars 100-123, 0ms beat-locked to exact timbre entry bars!)
            (gbar(100.0), ev(WORLDS, 'yunnan')),             # Bar 100 (strings): Qipao in Yunnan Bamboo
            (gbar(101.0), ev(WORLDS, 'acg-room')),           # Bar 101-105 (kawaii entry!): ACG Cat-Ear Room
            (gbar(106.0), ev(WORLDS, 'cyber-ocean')),        # Bar 106-109 (acid+drums entry!): Cyber Ocean
            (gbar(110.0), ev(WORLDS, 'furry-camp')),         # Bar 110-113 (furry entry!): Furry Forest Camp
            (gbar(114.0), ev(WORLDS, 'big-river')),          # Bar 114-115 (strings return!): Yunnan Brocade on Big River!
            (gbar(116.0), ev(WORLDS, 'acg-room')),           # Bar 116-117 (kawaii return!): ACG Room
            (gbar(118.0), ev(WORLDS, 'storm-ocean')),        # Bar 118-119 (acid+drums return!): Mt. Tai Uncle on Storm Ocean!
            (gbar(120.0), ev(WORLDS, 'saikung-home')),       # Bar 120-121 (hulusi solo!): Bearded Uncle in HK Sai Kung!
            (gbar(122.0), ev(WORLDS, 'globe')),              # Bar 122-123 (furry return!): Global Convergence toward Park!
            # Part II Park Plaza Offline Reunion & Climax (Bars 124-157)
            (gbar(124.0), ev(WORLDS, 'park-plaza')),         # Bar 124-157: Park Plaza Gathering -> Drukqs Climax -> Bar 154 Bird Sky Carry!
            # Part II River Plunge & Solo Boat Finale (Bars 158-161)
            (gbar(158.0), ev(WORLDS, 'river')),              # Bar 158-161: Spinning Plunge into Song Ink River -> Floating Bow & Wave!
        ]),
        mk_stage("stage-camera", "camera", "Stage · 镜头 Camera", 0, len(CAMERAS) - 1, [
            # Prologue bespoke shots (Bars 1-16)
            (gbar(1.0),   ev(CAMERAS, 'office-desk')),
            (gbar(3.5),   ev(CAMERAS, 'party-wide')),
            (gbar(6.5),   ev(CAMERAS, 'party-farewell')),
            (gbar(8.0),   ev(CAMERAS, 'cake-pillow')),       # Candles blown out sequentially + curling smoke!
            (gbar(9.5),   ev(CAMERAS, 'window-timelapse')),
            (gbar(11.0),  ev(CAMERAS, 'lonely-room')),
            (gbar(13.0),  ev(CAMERAS, 'flyer-closeup')),
            (gbar(15.0),  ev(CAMERAS, 'boat-distant')),      # High-diagonal reed sweep onto rowing Alan!
            (gbar(16.75), ev(CAMERAS, 'river-drift')),       # Low water-skimming crane as Alan lays oar down & lifts CyHulu!
            # Part I bespoke modules (Bars 17-47)
            (gbar(21.0),  ev(CAMERAS, 'fingering')),         # Intimate 3/4 macro on real 7-hole acoustic fingering
            (gbar(33.0),  ev(CAMERAS, 'bamboo-canopy')),     # Low-to-high Yunnan bamboo canopy crane (ZERO flicker!)
            (gbar(43.0),  ev(CAMERAS, 'river-poetic-pull')), # Serene ink river pull-back closing Part I
            # Part II Home AI Duet + Bar 81 Neon Tablet (Bars 48-83)
            (gbar(48.0),  ev(CAMERAS, 'lonely-room')),       # Warm home waltz opening
            (gbar(52.0),  ev(CAMERAS, 'duet-home')),         # TRUE Face-to-Face AI Duet (OTS Alan <-> OTS AI <-> 2-Shot!)
            (gbar(68.0),  ev(CAMERAS, 'duet-home')),         # Bar 68 stays at Home Face-to-Face AI Duet!
            (gbar(81.0),  ev(CAMERAS, 'tablet-electric')),   # BAR 81 BEAT 1: Hard-cut to Cyber-Neon "Let's Go Electric!" Tablet!
            # Part II Electronic Ocean & Global Arc (Bars 84-99)
            (gbar(84.0),  ev(CAMERAS, 'cyber-low-dutch')),   # Kinetic 2-bar beat-flipping low-angle cyber cuts (84, 86, 88, 90)!
            (gbar(92.0),  ev(CAMERAS, 'relay-closeup')),     # Split-Fiction Cyber Dual Screen
            (gbar(96.0),  ev(CAMERAS, 'globe-dive')),        # Sweeping orbital globe & arcs
            # Part II Personal-World Relay bespoke soloists (Bars 100-123)
            (gbar(100.0), ev(CAMERAS, 'relay-closeup')),     # Qipao in Yunnan
            (gbar(101.0), ev(CAMERAS, 'relay-low-arc')),     # ACG in ACG Room
            (gbar(106.0), ev(CAMERAS, 'cyber-low-dutch')),   # Cyber in Cyber Ocean
            (gbar(110.0), ev(CAMERAS, 'relay-low-arc')),     # Furry in Furry Camp
            (gbar(114.0), ev(CAMERAS, 'river-drift')),       # Yunnan Brocade on Big River
            (gbar(116.0), ev(CAMERAS, 'relay-closeup')),     # ACG Room return
            (gbar(118.0), ev(CAMERAS, 'cyber-low-dutch')),   # Mt. Tai Uncle on Storm Ocean
            (gbar(120.0), ev(CAMERAS, 'relay-closeup')),     # Bearded Uncle in HK Sai Kung
            (gbar(122.0), ev(CAMERAS, 'globe-dive')),        # Global convergence
            # Part II Park Plaza Reunion & Climax (Bars 124-153)
            (gbar(124.0), ev(CAMERAS, 'top-plaza')),         # Golden-hour Park Plaza crane swooping in
            (gbar(130.0), ev(CAMERAS, 'plaza-cuts')),        # Beat-synced 2-bar multi-angle ensemble cuts (130..141)!
            (gbar(142.0), ev(CAMERAS, 'fingering')),         # Lyrical acoustic breath closeup
            (gbar(145.0), ev(CAMERAS, 'fisheye-rush')),      # Drukqs final climax punch
            (gbar(148.0), ev(CAMERAS, 'plaza-cuts')),        # Final ensemble showcase cuts
            (gbar(151.0), ev(CAMERAS, 'fisheye-rush')),      # Peak breakbeat crescendo
            # Part II Bar 154 Bird Sky Carry -> Bar 158 Spinning Plunge into River -> Finale!
            (gbar(154.0), ev(CAMERAS, 'bird-carry')),        # BAR 154 BEAT 1: Bird snatches camera & flies steadily up into sky!
            (gbar(158.0), ev(CAMERAS, 'bird-plunge')),       # BAR 158 BEAT 1: Bird lets go -> 540° tumbling freefall into river!
            (gbar(159.5), ev(CAMERAS, 'river-poetic-pull')), # Buoyant serene curtain call facing Alan!
        ]),
        mk_stage("stage-camera-cut", "cameraCut", "Stage · 切镜 CameraCut", 0, 1, [
            # Smooth Prologue & Part I motion; 1.0 = instant 0ms beat-locked hard cut on downbeats!
            (gbar(1.0),   1.0),
            (gbar(3.5),   0.0),
            (gbar(6.5),   0.0),
            (gbar(8.0),   1.0),   # Clean cut into Cake Blowout Pillow Shot
            (gbar(9.5),   1.0),   # Clean cut into City Window Time-Lapse
            (gbar(11.0),  0.0),   # Veil into Lonely Home
            (gbar(13.0),  0.0),   # Smooth push into Flyer
            (gbar(15.0),  0.0),   # Breath-Black Veil into River Rowing Intro
            (gbar(33.0),  0.0),   # Smooth entrance into Yunnan Bamboo Canopy
            (gbar(43.0),  0.0),   # Smooth glide back to River
            (gbar(48.0),  1.0),   # Crisp beat-locked Part II opening in Alan's Home!
            (gbar(52.0),  1.0),   # Crisp cut into Face-to-Face AI Duet
            (gbar(60.0),  1.0),   # Crisp cut into Split-Fiction Sai Kung Duet
            (gbar(68.0),  1.0),   # Crisp cut back to Home Face-to-Face AI Duet
            (gbar(81.0),  1.0),   # EXACT BAR 81 BEAT 1 HARD CUT onto "Let's Go Electric!" Tablet!
            (gbar(84.0),  1.0),   # EXACT BAR 84 BEAT 1 HARD CUT into Cyber Ocean (136 BPM drop!)
            (gbar(90.0),  1.0),   # EXACT BAR 90 beat-locked accent cut
            (gbar(92.0),  1.0),   # EXACT BAR 92 Split-Fiction Cyber
            (gbar(96.0),  1.0),   # EXACT BAR 96 Global Connection
            (gbar(100.0), 1.0),   # EXACT BAR 100 Relay: Qipao
            (gbar(101.0), 1.0),   # EXACT BAR 101 Relay: ACG (kawaii entry!)
            (gbar(106.0), 1.0),   # EXACT BAR 106 Relay: Cyber (acid+drums entry!)
            (gbar(110.0), 1.0),   # EXACT BAR 110 Relay: Furry (furry entry!)
            (gbar(114.0), 1.0),   # EXACT BAR 114 Relay: Yunnan on Big River (strings return!)
            (gbar(116.0), 1.0),   # EXACT BAR 116 Relay: ACG return (kawaii return!)
            (gbar(118.0), 1.0),   # EXACT BAR 118 Relay: Mt. Tai on Storm Ocean (acid+drums return!)
            (gbar(120.0), 1.0),   # EXACT BAR 120 Relay: Bearded Uncle in HK Sai Kung (hulusi solo!)
            (gbar(122.0), 1.0),   # EXACT BAR 122 Globe convergence
            (gbar(124.0), 1.0),   # EXACT BAR 124 Park Plaza opening
            (gbar(130.0), 1.0),   # EXACT BAR 130 Full Ensemble + Drukqs breakbeat!
            (gbar(142.0), 1.0),   # EXACT BAR 142 Lyrical acoustic breath
            (gbar(145.0), 1.0),   # EXACT BAR 145 Final Drukqs climax
            (gbar(154.0), 0.0),   # BAR 154: Bird smoothly swoops in & grabs our live plaza camera!
            (gbar(158.0), 1.0),   # BAR 158: Instant cloud-layer world swap into River as camera plunges downward!
            (gbar(159.5), 0.0),   # Smooth buoyant rise into serene curtain-call pull-back
        ]),
        mk_stage("stage-action", "action", "Stage · 动作 Action", 0, len(ACTIONS) - 1, [
            # Prologue + River Intro
            (gbar(1.0),   ev(ACTIONS, 'work-finish')),
            (gbar(3.5),   ev(ACTIONS, 'toast')),
            (gbar(6.5),   ev(ACTIONS, 'wave')),
            (gbar(11.0),  ev(ACTIONS, 'sit-lonely')),
            (gbar(13.0),  ev(ACTIONS, 'look-flyer')),
            (gbar(15.0),  ev(ACTIONS, 'row-loop')),          # Seamless infinite rowing across Song Ink River!
            (gbar(16.75), ev(ACTIONS, 'reveal')),            # Lays oar down & lifts CyHulu cleanly (2.2s)!
            (OFFSET_P1 + 864, ev(ACTIONS, 'play')),          # CyHulu ALREADY at lips 0.16s before 1st D#5 note!
            # Part II Bars 52-59: Home AI Duet call-and-response (Alan plays vs listens!)
            (gbar(52.0),  ev(ACTIONS, 'play')),
            (gbar(54.0),  ev(ACTIONS, 'listen')),            # AI replies on Bar 54-55 (sine+fm)!
            (gbar(56.0),  ev(ACTIONS, 'play')),              # Alan plays Bar 56
            (gbar(58.0),  ev(ACTIONS, 'listen')),            # AI replies Bar 58-59 (fm+echo)!
            (gbar(60.0),  ev(ACTIONS, 'play')),              # Split-Fiction duet Bars 60-67
            # Part II Bars 68-79: Continued Face-to-Face Home AI Duet call-and-response!
            (gbar(68.0),  ev(ACTIONS, 'play')),              # Alan leads Bar 68-69
            (gbar(70.0),  ev(ACTIONS, 'listen')),            # AI replies Bar 70-71 (echo+fm)!
            (gbar(72.0),  ev(ACTIONS, 'play')),              # Alan & AI trade Bar 72-73
            (gbar(74.0),  ev(ACTIONS, 'listen')),            # AI replies Bar 74-75 (sine+fm+echo)!
            (gbar(76.0),  ev(ACTIONS, 'play')),              # Both jam together Bar 76-157!
            # Part II Finale Curtain Call (after river plunge surfaces at Bar 159.5!)
            (gbar(159.5), ev(ACTIONS, 'bow')),               # Warm bow on floating walnut boat
            (gbar(160.5), ev(ACTIONS, 'wave')),              # Curtain-call wave!
        ]),
        mk_stage("stage-variant", "variant", "Stage · 角色 Variant", 0, len(VARIANTS) - 1, [
            # Strict 1:1 Timbre <-> Character mapping (ALL 9 unique characters appear, ZERO random duplicates!)
            (gbar(1.0),   ev(VARIANTS, 'alan')),
            (gbar(84.0),  ev(VARIANTS, 'cyber')),            # Bar 84-91: Cyber Ocean (ap-eplug + ap-acid, NO HALO!)
            (gbar(92.0),  ev(VARIANTS, 'alan')),             # Bar 92-95: Split-Fiction (Left: Alan, Right: Cyber guest!)
            (gbar(96.0),  ev(VARIANTS, 'alan')),             # Bar 96-99: Globe + Remote Trio
            (gbar(100.0), ev(VARIANTS, 'qipao')),            # Bar 100: Strings -> Qipao
            (gbar(101.0), ev(VARIANTS, 'acg')),              # Bar 101-105: Kawaii -> ACG Cat-Ear
            (gbar(106.0), ev(VARIANTS, 'cyber')),            # Bar 106-109: Acid+Drums -> Cyber
            (gbar(110.0), ev(VARIANTS, 'furry')),            # Bar 110-113: Furry Bounce -> Furry Fox
            (gbar(114.0), ev(VARIANTS, 'yunnan')),           # Bar 114-115: Strings -> Yunnan Brocade on Big River!
            (gbar(116.0), ev(VARIANTS, 'acg')),              # Bar 116-117: Kawaii -> ACG Cat-Ear
            (gbar(118.0), ev(VARIANTS, 'taishan')),          # Bar 118-119: Acid+Drums -> Mt. Tai Uncle on Storm Ocean!
            (gbar(120.0), ev(VARIANTS, 'bearded')),          # Bar 120-121: Hulusi -> Bearded Uncle in HK Sai Kung!
            (gbar(122.0), ev(VARIANTS, 'alan')),             # Bar 122-161: Alan returns for Globe -> Park Reunion -> Finale!
        ]),
        mk_stage("stage-shader", "charShader", "Stage · 人物 Shader", 0, len(SHADERS) - 1, [
            (gbar(1.0),   ev(SHADERS, 'toon')),
            (gbar(84.0),  ev(SHADERS, 'chromatic-glitch')),  # Cyber Ocean glitch aesthetic (clean, NO halo!)
            (gbar(92.0),  ev(SHADERS, 'toon')),              # Alan stays warm toon in Split-Fiction (Cyber guest uses wireframe!)
            (gbar(106.0), ev(SHADERS, 'chromatic-glitch')),  # Cyber relay solo
            (gbar(110.0), ev(SHADERS, 'toon')),              # Cohesive warm toon across Furry, Yunnan, Storm, Sai Kung, Park & Finale!
        ]),
        mk_stage("stage-post", "postStyle", "Stage · 后期风格 Post", 0, len(POSTS) - 1, [
            (gbar(1.0),   ev(POSTS, 'toon')),
            (gbar(84.0),  ev(POSTS, 'cyber-glitch')),        # Electronic cyber drop (zero canvas resize flicker!)
            (gbar(92.0),  ev(POSTS, 'toon')),                # Clean Split-Fiction & Globe
            (gbar(106.0), ev(POSTS, 'cyber-glitch')),        # Cyber relay solo
            (gbar(110.0), ev(POSTS, 'toon')),                # Crisp warm toon through Park Reunion, Bird Sky & Finale!
        ]),
        mk_stage("stage-guests", "guests", "Stage · 群像 Guests", 0, len(GUESTS) - 1, [
            (gbar(1.0),   ev(GUESTS, 'none')),
            (gbar(3.5),   ev(GUESTS, 'office-party')),       # 2 distinct colleagues holding upright cups
            (gbar(6.5),   ev(GUESTS, 'none')),
            (gbar(52.0),  ev(GUESTS, 'ai-duet')),            # Bar 52-59: Home Face-to-Face AI Companion!
            (gbar(60.0),  ev(GUESTS, 'saikung-duet')),       # Bar 60-67: Split-Fiction with Bearded Uncle in HK Sai Kung!
            (gbar(68.0),  ev(GUESTS, 'ai-duet')),            # Bar 68-80: BACK TO Home Face-to-Face AI Companion!
            (gbar(81.0),  ev(GUESTS, 'none')),               # Bar 81-83: Clean Tablet Close-Up ("Let's Go Electric!")
            (gbar(84.0),  ev(GUESTS, 'none')),               # Bar 84-91: Cyber solo
            (gbar(92.0),  ev(GUESTS, 'cyber-duet')),         # Bar 92-95: Split-Fiction (Left: Alan, Right: Cyber!)
            (gbar(96.0),  ev(GUESTS, 'remote-trio')),        # Bar 96-99: Globe + 3 unique remote friends (bearded, yunnan, acg)
            (gbar(100.0), ev(GUESTS, 'none')),               # Bar 100-121: Personal-World Relay soloists
            (gbar(122.0), ev(GUESTS, 'remote-trio')),        # Bar 122-123: Globe convergence
            (gbar(124.0), ev(GUESTS, 'plaza-build')),        # Bar 124-129: 3 unique friends arrive (qipao, yunnan, bearded)
            (gbar(130.0), ev(GUESTS, 'plaza-full')),         # Bar 130-157: ALL 6 unique friends + Alan = 7 distinct musicians!
            (gbar(158.0), ev(GUESTS, 'none')),               # Bar 158-161: River Plunge -> Solo Alan Finale!
        ]),
        mk_stage("stage-split", "split", "Stage · 分屏 Split", 0, len(SPLITS) - 1, [
            (gbar(1.0),   ev(SPLITS, 'off')),
            (gbar(60.0),  ev(SPLITS, 'manga-home')),         # Bar 60-67: Split-Fiction Home <-> HK Sai Kung!
            (gbar(68.0),  ev(SPLITS, 'off')),                # Bar 68: Clean return to Home Face-to-Face AI Duet!
            (gbar(92.0),  ev(SPLITS, 'manga-cyber')),        # Bar 92-95: Split-Fiction Yunnan <-> Cyber Ocean!
            (gbar(96.0),  ev(SPLITS, 'off')),
        ]),
        mk_stage("stage-split-angle", "splitAngle", "Stage · 分屏角度 SplitAngle", -90, 90, [
            (gbar(1.0),   0.5),
            (gbar(60.0),  0.5),
            (gbar(62.0),  (16 + 90) / 180.0),
            (gbar(65.0),  (-14 + 90) / 180.0),
            (gbar(68.0),  0.5),
            (gbar(92.0),  0.5),
            (gbar(93.0),  (22 + 90) / 180.0),
            (gbar(94.0),  (-18 + 90) / 180.0),
            (gbar(96.0),  0.5),
        ], 1, "linear"),
        mk_stage("stage-note", "note", "Stage · 葫芦丝指法音高 Note", 0, 127, extract_hulusi_note_lane(tracks, assets, tempo_segs)),
        mk_stage("stage-distortion", "distortion", "Stage · 鱼眼畸变 Distortion", -0.2, 0.85, [
            (gbar(1.0),   (0.0 - (-0.2)) / 1.05),            # Exact 0.0 (no stray post-pass flicker!)
            (gbar(84.0),  (0.22 - (-0.2)) / 1.05),           # Cyber Ocean subtle kinetic wide lens
            (gbar(92.0),  (0.0 - (-0.2)) / 1.05),
            (gbar(145.0), (0.28 - (-0.2)) / 1.05),           # Drukqs climax fisheye punch
            (gbar(154.0), (0.0 - (-0.2)) / 1.05),            # Clean wide sky for Bird Carry & Finale
        ], 0.01, "linear"),
        mk_stage("stage-chromatic", "chromatic", "Stage · RGB色差 Chromatic", 0.0, 0.03, [
            (gbar(1.0),   0.0),
            (gbar(84.0),  0.008 / 0.03),
            (gbar(92.0),  0.0),
            (gbar(106.0), 0.009 / 0.03),
            (gbar(110.0), 0.0),
        ], 0.001, "linear"),
        mk_stage("stage-flash", "invertFlash", "Stage · 闪白反相 Flash", 0.0, 1.0, [(0, 0.0)], 0.01, "linear"),
    ]
    for ln in unified_stage_lanes:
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
            elif ln["device"] == "stage":
                # Replaced completely by our clean beat-locked unified_stage_lanes above (ZERO shifted legacy indices!)
                continue
            else:
                ln["points"] = dedup_points(shifted_pts)
                master_lanes[key] = ln
        else:
            ln["id"] = f"p2-{ln['id']}"
            ln["points"] = dedup_points(shifted_pts)
            track_lanes.append(ln)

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
