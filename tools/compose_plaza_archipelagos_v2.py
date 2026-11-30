#!/usr/bin/env python3
"""
Compose Piece 2 (v2): `PlazaArchipelagos` — 《跨洋广场 · Archipelagos of Breath》
9-Track Contemporary Electroacoustic Ensemble:
  - Real 192kHz Hulusi Lead + Acousmatic Ghost Track
  - Physical Modeling Plug A: Faust `pm.fluteModel` (Bamboo Flute Plug)
  - Physical Modeling Plug B: Faust `pm.clarinetModel` (Gourd Reed / EWI Plug)
  - Smooth Linear Master BPM Ramps across 4 Acts (92 -> 108 -> 84 -> 104 BPM)
  - Full Master Stage Visual Automation (Park Plaza -> Globe -> HK Sai Kung -> Global Finale)
Key & Tuning: B major / G# minor (+15c locked to real Hulusi)
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANK_PATH = ROOT / "tools" / "hulusi_bank_v2.json"
OUT_PROJECT = ROOT / "demo-projects" / "PlazaArchipelagos.json"
OUT_DESC = ROOT / "track-descriptions" / "PlazaArchipelagos.json"

PPQN = 480
BAR = PPQN * 4
BEAT = PPQN
BASE_BPM = 92.0
TEMPO_US = int(round(60_000_000 / BASE_BPM))
TOTAL_BARS = 32
END_TICK = TOTAL_BARS * BAR

NOTE_MAP = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
    "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
    "A#": 10, "Bb": 10, "B": 11,
}


def n(name: str) -> int:
    if len(name) >= 2 and name[1] in ("#", "b"):
        pc, octv = name[:2], int(name[2:])
    else:
        pc, octv = name[:1], int(name[1:])
    return (octv + 1) * 12 + NOTE_MAP[pc]


class MidiBuilder:
    def __init__(self, channel: int):
        self.ch = channel - 1
        self.raw: list[tuple[int, int, int, int]] = []

    def note(self, start_tick: int, dur_tick: int, pitch: int, vel: int) -> None:
        s = max(0, min(END_TICK - 1, int(round(start_tick))))
        e = max(s + 12, min(END_TICK, int(round(start_tick + dur_tick))))
        v = max(1, min(127, int(round(vel))))
        self.raw.append((s, 1, 0x90 | self.ch, pitch, v))
        self.raw.append((e, 0, 0x80 | self.ch, pitch, 0))

    def chord(self, start_tick: int, dur_tick: int, pitches: list[int], vel: int, strum_ticks: int = 12) -> None:
        for idx, p in enumerate(pitches):
            self.note(start_tick + idx * strum_ticks, dur_tick - idx * strum_ticks, p, vel + (idx % 2) * 3)

    def build(self) -> list[dict[str, object]]:
        self.raw.sort(key=lambda x: (x[0], x[1], x[3]))
        return [
            {"tick": t, "order": i, "status": st, "data": [d1, d2]}
            for i, (t, _, st, d1, d2) in enumerate(self.raw)
        ]


def build_project() -> dict[str, object]:
    bank: dict[str, dict[str, object]] = json.loads(BANK_PATH.read_text(encoding="utf-8"))

    rhodes = MidiBuilder(1)  # 0: plaza-rhodes
    bass = MidiBuilder(2)    # 1: plaza-bass
    kit = MidiBuilder(10)    # 2: plaza-kit
    pad = MidiBuilder(4)     # 3: plaza-pad
    flute = MidiBuilder(6)   # 4: plaza-cyhulu-flute (Physical Plug A: pm.fluteModel)
    reed = MidiBuilder(7)    # 5: plaza-cyhulu-reed  (Physical Plug B: pm.clarinetModel)
    fx = MidiBuilder(8)      # 6: plaza-fx

    # Radiant B major / G# minor progressions
    chords_plaza = [
        (["B3", "D#4", "F#4", "A#4", "C#5"], "B1"),   # Bmaj9
        (["G#3", "B3", "D#4", "F#4", "A#4"], "G#1"),  # G#m9
        (["E3", "G#3", "B3", "D#4", "F#4"], "E1"),    # Emaj9
        (["F#3", "B3", "C#4", "D#4", "G#4"], "F#1"),  # F#13sus4
    ]
    chords_globe = [
        (["E3", "B3", "D#4", "F#4", "A#4"], "E1"),    # Emaj7#11
        (["C#3", "G#3", "B3", "D#4", "F#4"], "C#2"),  # C#m11
        (["G#3", "B3", "D#4", "F#4", "A#4"], "G#1"),  # G#m9
        (["F#3", "A#3", "C#4", "D#4", "G#4"], "F#1"), # F#6add9
    ]

    s16 = BEAT // 4
    s32 = BEAT // 8

    # ------------------------------------------------------------------
    # 0. WARM RHODES & 1. ANALOG BASS & 3. ARCHIPELAGO PAD
    # ------------------------------------------------------------------
    for bar in range(TOTAL_BARS):
        t0 = bar * BAR
        if bar < 8:
            voicing, root = chords_plaza[bar % 4]
            rhodes.chord(t0, BEAT * 2.4, [n(x) for x in voicing[:4]], vel=54, strum_ticks=14)
            if bar != 7:
                rhodes.chord(t0 + BEAT * 2.5, BEAT * 1.3, [n(x) for x in voicing[1:]], vel=46, strum_ticks=10)
            bass.note(t0, BEAT * 1.75, n(root), 68)
            bass.note(t0 + BEAT * 2.5, BEAT * 1.2, n(root) + 12, 50)
            if bar % 2 == 0 and bar >= 2:
                pad.chord(t0, BAR * 1.9, [n(voicing[0]), n(voicing[2]), n(voicing[3])], vel=34, strum_ticks=0)
        elif bar < 16:
            voicing, root = chords_plaza[(bar - 8) % 4]
            # Joyful syncopated plaza Rhodes comping
            rhodes.chord(t0, BEAT * 1.4, [n(x) for x in voicing[:4]], vel=64, strum_ticks=10)
            rhodes.chord(t0 + BEAT * 1.5, BEAT * 0.9, [n(x) for x in voicing[1:]], vel=54, strum_ticks=8)
            if bar != 15:
                rhodes.chord(t0 + BEAT * 2.75, BEAT * 1.1, [n(x) for x in voicing[:4]], vel=58, strum_ticks=10)
            bass.note(t0, BEAT * 1.4, n(root), 78)
            bass.note(t0 + BEAT * 1.5, BEAT * 0.85, n(root), 62)
            bass.note(t0 + BEAT * 2.5, BEAT * 1.2, n(root) + 7, 66)
            if bar % 2 == 0:
                pad.chord(t0, BAR * 1.9, [n(voicing[0]), n(voicing[1]), n(voicing[3])], vel=44, strum_ticks=0)
        elif bar < 24:
            # Globe & HK Sai Kung remote duet (84 BPM, spacious atmospheric chords)
            voicing, root = chords_globe[((bar - 16) // 2) % 4]
            if bar % 2 == 0:
                rhodes.chord(t0 + 14, BAR * 1.88, [n(x) for x in voicing], vel=48, strum_ticks=24)
                bass.note(t0, BAR * 1.85, n(root), 56)
                pad.chord(t0, BAR * 1.95, [n(voicing[0]), n(voicing[2]), n(voicing[4])], vel=58, strum_ticks=0)
            elif bar % 4 == 1:
                rhodes.note(t0 + BEAT * 2.0, BEAT * 1.5, n("F#5"), 42)
                rhodes.note(t0 + BEAT * 3.0, BEAT * 1.0, n("D#5"), 36)
        else:
            # Global Unison Finale (104 BPM)
            voicing, root = chords_plaza[(bar - 24) % 4]
            rhodes.chord(t0, BEAT * 1.8, [n(x) for x in voicing], vel=66, strum_ticks=12)
            rhodes.chord(t0 + BEAT * 2.25, BEAT * 1.5, [n(x) for x in voicing[1:]], vel=58, strum_ticks=10)
            bass.note(t0, BEAT * 1.75, n(root), 80)
            bass.note(t0 + BEAT * 2.25, BEAT * 1.5, n(root), 68)
            if bar % 2 == 0:
                pad.chord(t0, BAR * 1.95, [n(voicing[0]), n(voicing[1]), n(voicing[2]), n(voicing[4])], vel=60, strum_ticks=0)

    # ------------------------------------------------------------------
    # 2. PLAZA ORGANIC MICRO-KIT (evolving with every BPM ramp!)
    # 36=Kick, 37=Wood Rim, 38=Snare, 42=Shaker-Hat, 46=Open Hat, 50=Bamboo Tom
    # ------------------------------------------------------------------
    for bar in range(TOTAL_BARS):
        t0 = bar * BAR
        if bar < 8:
            # Gentle plaza pocket (92 BPM)
            kit.note(t0, 140, 36, 70)
            kit.note(t0 + BEAT * 2.5, 140, 36, 58)
            kit.note(t0 + BEAT * 1, 80, 37, 56)
            kit.note(t0 + BEAT * 3, 95, 38, 52)
            for st in range(0, 16, 2):
                if bar == 7 and st >= 12:
                    continue
                kit.note(t0 + st * s16, 45, 42, 34 + (st % 4) * 6)
            if bar == 7:
                # Bar 8 ramp-up fill into 108 BPM!
                for k in range(4):
                    kit.note(t0 + (11 + k) * s16, 65, 38 if k < 2 else 50, 52 + k * 7)
        elif bar < 16:
            # Full kinetic plaza circle (108 BPM)
            for ks in [0, 6, 10]:
                kit.note(t0 + ks * s16, 140, 36, 82 if ks == 0 else 66)
            kit.note(t0 + BEAT * 1, 95, 38, 66)
            kit.note(t0 + BEAT * 3, 95, 38, 70)
            kit.note(t0 + 7 * s16, 70, 37, 50)
            for st in range(16):
                if bar == 15 and st >= 12:
                    continue
                kit.note(t0 + st * s16, 40, 42, 42 if st % 4 == 0 else 28)
            if bar % 2 == 1 and bar != 15:
                kit.note(t0 + 14 * s16, 120, 46, 52)
                kit.note(t0 + 13 * s16, 95, 50, 54)
            if bar == 15:
                # Bar 16 ritardando fill into 84 BPM Globe!
                kit.note(t0 + 12 * s16, 120, 50, 60)
                kit.note(t0 + 14 * s16, 140, 46, 54)
        elif bar < 24:
            # Spacious remote heartbeat (84 BPM — leaves wide open space for wind dialogue!)
            kit.note(t0, 140, 36, 54)
            kit.note(t0 + BEAT * 2.5, 70, 37, 44)
            kit.note(t0 + BEAT * 1.5, 45, 42, 28)
            kit.note(t0 + BEAT * 3.5, 45, 42, 32)
            if bar == 23:
                # Accelerating micro-roll ramping 84 -> 104 BPM!
                for k in range(6):
                    kit.note(t0 + BEAT * 2.5 + k * s32, 36, 37 if k % 2 == 0 else 38, 44 + k * 6)
        else:
            # Uplifting Global Finale (104 BPM)
            for ks in [0, 6, 10]:
                kit.note(t0 + ks * s16, 140, 36, 84 if ks == 0 else 68)
            kit.note(t0 + BEAT * 1, 95, 38, 68)
            kit.note(t0 + BEAT * 3, 95, 38, 74)
            for st in range(0, 16, 2):
                kit.note(t0 + st * s16, 42, 42, 40 if st % 4 == 0 else 30)
            kit.note(t0 + 14 * s16, 120, 46, 54)

    # ------------------------------------------------------------------
    # 4. PHYSICAL FLUTE PLUG A (pm.fluteModel) — Call & Response + Sai Kung Remote!
    # 5. PHYSICAL REED PLUG B (pm.clarinetModel) — KL Remote + 3-Voice Ensemble!
    # ------------------------------------------------------------------
    flute_notes = [
        # Act I (Bars 1-8): Answering Real Hulusi calls (Call & Response!)
        # Bar 1-2: Real Hulusi calls on Bar 1 -> Flute Plug A replies on Bar 2.5!
        (1, 1.5, 0.75, "D#5", 72), (1, 2.25, 0.75, "F#5", 78), (1, 3.0, 1.2, "D#5", 68),
        # Bar 4: Flute Plug A responds to Bar 3 real Hulusi triad
        (3, 1.0, 0.75, "C#5", 70), (3, 1.75, 0.75, "D#5", 76), (3, 2.5, 1.4, "B4", 72),
        # Bar 6: Expressive breathy ascent
        (5, 1.5, 0.75, "B4", 68), (5, 2.25, 0.75, "C#5", 74), (5, 3.0, 0.75, "D#5", 80), (5, 3.75, 1.2, "F#5", 82),

        # Act II (Bars 9-16 · 108 BPM): 3-Voice Plaza Ensemble Counterpoint!
        (8,  2.0, 0.75, "F#5", 82), (8,  2.75, 0.75, "G#5", 86), (8,  3.5, 1.2, "F#5", 78),
        (10, 0.5, 0.75, "D#5", 76), (10, 1.25, 0.75, "F#5", 82), (10, 2.0, 1.5, "G#5", 88),
        (12, 1.0, 0.75, "F#5", 80), (12, 1.75, 0.75, "D#5", 76), (12, 2.5, 1.2, "C#5", 74),
        (14, 0.5, 0.75, "D#5", 82), (14, 1.25, 0.75, "F#5", 86), (14, 2.0, 1.8, "B5",  88),

        # Act III (Bars 17-24 · 84 BPM): HK Sai Kung Remote Solo echoing across ocean!
        (18, 0.5, 1.2, "F#5", 74), (18, 1.75, 0.75, "G#5", 78), (18, 2.5, 1.8, "F#5", 70),
        (20, 1.0, 1.0, "D#5", 76), (20, 2.0, 0.75, "F#5", 82), (20, 2.75, 1.8, "G#5", 84),
        (22, 0.5, 1.2, "F#5", 76), (22, 1.75, 1.0, "D#5", 72), (22, 2.75, 1.6, "C#5", 68),

        # Act IV (Bars 25-32 · 104 BPM): Radiant 3-Voice Unison Finale!
        (24, 0.5, 0.75, "B4",  82), (24, 1.25, 0.75, "D#5", 86), (24, 2.0, 1.5, "F#5", 90),
        (26, 0.5, 0.75, "G#5", 88), (26, 1.25, 0.75, "F#5", 84), (26, 2.0, 1.8, "D#5", 82),
        (28, 0.5, 0.75, "F#5", 88), (28, 1.25, 0.75, "G#5", 92), (28, 2.0, 2.0, "B5",  92),
        (30, 1.0, 2.8, "F#5", 78),
    ]
    for b, off, dur, p, v in flute_notes:
        flute.note(b * BAR + off * BEAT, dur * BEAT, n(p), v)

    reed_notes = [
        # Act I: Subtle warm lower-register gourd-reed harmony entering Bar 5-7
        (4, 2.0, 1.8, "B4", 66), (5, 0.0, 1.4, "G#4", 64),
        (6, 2.0, 1.8, "F#4", 68), (7, 0.0, 1.5, "B4", 72),

        # Act II (Bars 9-16 · 108 BPM): Rich lower-3rd/5th ensemble counterpoint!
        (9,  0.5, 0.75, "B4",  78), (9,  1.25, 0.75, "C#5", 82), (9,  2.0, 1.5, "D#5", 84),
        (11, 0.5, 0.75, "G#4", 76), (11, 1.25, 0.75, "B4",  80), (11, 2.0, 1.5, "C#5", 82),
        (13, 0.5, 0.75, "B4",  80), (13, 1.25, 0.75, "D#5", 84), (13, 2.0, 1.5, "F#5", 86),
        (15, 0.0, 1.2, "D#5", 80), (15, 1.25, 1.4, "B4", 76),

        # Act III (Bars 17-24 · 84 BPM): KL Apartment Warm Remote Duet!
        (17, 1.0, 1.8, "B4",  72), (17, 2.8, 1.2, "C#5", 70),
        (19, 1.0, 1.6, "G#4", 70), (19, 2.6, 1.4, "B4",  74),
        (21, 1.5, 1.5, "C#5", 76), (21, 3.0, 1.4, "D#5", 78),
        (23, 0.5, 1.8, "B4",  74),

        # Act IV (Bars 25-32 · 104 BPM): Full Ensemble Harmony with Real Hulusi & Plug A!
        (25, 0.5, 0.75, "G#4", 82), (25, 1.25, 0.75, "B4",  86), (25, 2.0, 1.5, "D#5", 88),
        (27, 0.5, 0.75, "C#5", 84), (27, 1.25, 0.75, "D#5", 88), (27, 2.0, 1.8, "B4",  86),
        (29, 0.5, 0.75, "D#5", 88), (29, 1.25, 0.75, "F#5", 90), (29, 2.0, 2.2, "D#5", 86),
        (30, 1.0, 2.8, "B4",  80),
    ]
    for b, off, dur, p, v in reed_notes:
        reed.note(b * BAR + off * BEAT, dur * BEAT, n(p), v)

    # ------------------------------------------------------------------
    # 6. TRANSITION FX & MICRO-CUES (framing every BPM ramp!)
    # 36=Sub-Drop, 40=Air Riser, 44=B5 Glass Ping, 48=Radio Static, 52=Air Exhale
    # ------------------------------------------------------------------
    fx_cues = [
        # Bar 4->5: subtle glass ping introducing Reed Plug B
        (3,  3.25, 0.6, 48, 42),
        (4,  0.0,  2.0, 44, 48),
        # Bar 8->9: BIG BPM Ramp-Up Transition (92 -> 108 BPM)!
        (7,  1.25, 2.4, 40, 74),
        (8,  0.0,  2.6, 36, 86),
        (8,  0.0,  2.2, 44, 58),
        # Bar 12->13: Mid-plaza lift cue
        (11, 2.5,  1.4, 40, 52),
        (12, 0.0,  2.0, 44, 52),
        # Bar 16->17: BPM Slowdown Ramp Transition (108 -> 84 BPM) into Globe!
        (15, 1.5,  2.5, 52, 74),
        (16, 0.0,  2.8, 36, 72),
        (16, 0.0,  2.4, 44, 60),
        # Bar 20->21: Radio-static ping zooming into HK Sai Kung Village House!
        (19, 3.0,  0.8, 48, 52),
        (20, 0.0,  2.4, 44, 56),
        # Bar 24->25: BPM Ramp-Up Transition (84 -> 104 BPM) into Global Finale!
        (23, 1.25, 2.4, 40, 80),
        (24, 0.0,  2.8, 36, 90),
        (24, 0.0,  2.4, 44, 64),
        # Bar 31: Final luminous exhale
        (30, 2.5,  2.2, 52, 50),
    ]
    for b, off, dur, p, v in fx_cues:
        fx.note(b * BAR + off * BEAT, dur * BEAT, p, v)

    # ------------------------------------------------------------------
    # 7 & 8. ARRANGED REAL HULUSI LEAD + GHOST/SWELLS TRACKS
    # ------------------------------------------------------------------
    def clip(cid: str, asset_id: str, bar_1based: int, beat_offset: float = 0.0, trim_dur: float | None = None) -> dict[str, object]:
        a = bank[asset_id]
        exact_dur = float(a["frames"]) / float(a["sampleRate"])
        dur = min(trim_dur, exact_dur) if trim_dur is not None else exact_dur
        start_tick = int(round((bar_1based - 1) * BAR + beat_offset * BEAT))
        return {
            "id": cid,
            "name": str(a["name"]).replace(".wav", ""),
            "startTick": start_tick,
            "assetId": asset_id,
            "offset": 0,
            "duration": dur,
        }

    hulusi_lead_clips = [
        # Act I: Real Hulusi Calls (answered by Physical Flute Plug A!)
        clip("pl-01", "hulusi_cell_resolve", 1, 0.5),
        clip("pl-02", "hulusi_cell_arpeggio", 3, 0.0),
        clip("pl-03", "hulusi_cell_lift", 5, 0.5),
        # Act II: 3-Voice Plaza Ensemble with Plug A & Plug B!
        clip("pl-04", "hulusi_phrase_luminous", 9, 0.0),
        clip("pl-05", "hulusi_cell_sigh", 11, 2.0),
        clip("pl-06", "hulusi_climax_gsharp", 13, 0.5),
        # Act III: Cross-Ocean Call & Response (84 BPM)
        clip("pl-07", "hulusi_tone_dsharp", 17, 1.0),
        clip("pl-08", "hulusi_cell_arpeggio", 20, 0.0),
        clip("pl-09", "hulusi_cell_tender_res", 22, 2.0),
        # Act IV: Global Finale Unison!
        clip("pl-10", "hulusi_phrase_luminous", 25, 0.0),
        clip("pl-11", "hulusi_climax_gsharp", 28, 0.0),
        clip("pl-12", "hulusi_cell_tender_res", 31, 0.0),
    ]

    hulusi_ghost_clips = [
        clip("pg-01", "hulusi_rev_swell", 8, 1.5),                      # Reverse inhale into 92->108 BPM ramp!
        clip("pg-02", "hulusi_ghost_oct_down", 10, 0.0),                # Subterranean baritone doubling plaza
        clip("pg-03", "hulusi_rev_swell", 16, 1.5),                     # Swell into 108->84 BPM slowdown!
        clip("pg-04", "hulusi_ghost_oct_down", 17, 0.5),                # Deep oceanic ghost under Globe!
        clip("pg-05", "hulusi_ghost_sigh_down", 21, 0.0),               # Warm Sai Kung echo
        clip("pg-06", "hulusi_rev_swell", 24, 1.5),                     # Reverse inhale into 84->104 BPM ramp!
        clip("pg-07", "hulusi_micro_chop_76", 26, 0.0, trim_dur=2.4),   # Rhythmic chopped burst in finale!
        clip("pg-08", "hulusi_ghost_oct_down", 29, 0.5),                # Final baritone warmth
    ]

    used_assets = {c["assetId"]: bank[c["assetId"]] for c in (hulusi_lead_clips + hulusi_ghost_clips)}

    # ------------------------------------------------------------------
    # Automation: Master BPM Ramps + Instrument/FX + Native Stage Visuals!
    # ------------------------------------------------------------------
    def lane(lid: str, track_id: str, device: str, address: str, label: str, vmin: float, vmax: float, pts: list[tuple[float, float]], step: float = 0.001, interpolation: str = "linear") -> dict[str, object]:
        return {
            "id": lid,
            "trackId": track_id,
            "device": device,
            "address": address,
            "label": label,
            "min": vmin,
            "max": vmax,
            "step": step,
            "scale": "linear",
            "mode": "read",
            "interpolation": interpolation,
            "points": [{"tick": int(round(bar_pos * BAR)), "value": max(0.0, min(1.0, val))} for bar_pos, val in pts],
        }

    # BPM normalization helper (min=60, max=140 -> (bpm-60)/80)
    def bpm_n(b: float) -> float:
        return round((b - 60.0) / 80.0, 5)

    automation = [
        # MASTER LINEAR BPM RAMPS (92 -> 108 -> 84 -> 104 BPM)!
        lane("master-bpm-ramp", "master", "mixer", "bpm", "BPM", 60.0, 140.0,
             [(0, bpm_n(92)), (7.25, bpm_n(92)), (8.0, bpm_n(108)), (15.25, bpm_n(108)), (16.5, bpm_n(84)), (23.25, bpm_n(84)), (24.0, bpm_n(104)), (32, bpm_n(104))],
             step=0.1, interpolation="linear"),

        # Instrument & Live Granular/Filter Automation
        lane("auto-pad-formant", "plaza-pad", "instrument", "/Archipelago_Formant_Pad/Formant", "Formant", 0.0, 1.0,
             [(0, 0.25), (8, 0.45), (16, 0.78), (22, 0.86), (26, 0.65), (31, 0.38)]),
        lane("auto-flute-breath", "plaza-cyhulu-flute", "instrument", "/CyHulu_Physical_Flute_Plug/Breath", "Breath", 0.0, 1.0,
             [(0, 0.56), (8, 0.76), (16, 0.62), (20, 0.80), (25, 0.88), (31, 0.55)]),
        lane("auto-reed-warmth", "plaza-cyhulu-reed", "instrument", "/CyHulu_Physical_Reed_Plug/Warmth", "Warmth", 0.0, 1.0,
             [(0, 0.40), (8, 0.64), (16, 0.48), (24, 0.78), (31, 0.46)]),
        lane("auto-hulusi-gran-mix", "plaza-hulusi-audio", "plaza-hulusi-granular", "/Granular_Cloud/Mix", "Mix", 0.0, 1.0,
             [(0, 0.14), (8, 0.18), (15, 0.30), (17, 0.56), (22, 0.50), (25, 0.26), (31, 0.20)]),
        lane("auto-ghost-cutoff", "plaza-hulusi-ghost", "plaza-ghost-filter", "/Auto_Filter/Cutoff", "Cutoff", 80.0, 8000.0,
             [(0, 0.18), (8, 0.44), (16, 0.72), (21, 0.58), (25, 0.76), (31, 0.25)]),

        # NATIVE STAGE VISUAL AUTOMATION ON MASTER BUS!
        # Worlds: 5=park-plaza, 2=globe, 4=saikung-home, 6=big-river
        lane("stage-world", "master", "stage", "world", "Stage · 场景 World", 0, 8,
             [(0, 5/8), (16, 2/8), (20, 4/8), (24, 2/8), (28, 6/8)], step=1, interpolation="step"),
        # Cameras: 0=hero, 4=top-plaza, 5=globe-arc, 2=fingering, 1=orbit
        lane("stage-camera", "master", "stage", "camera", "Stage · 镜头 Camera", 0, 5,
             [(0, 0/5), (8, 4/5), (12, 1/5), (16, 5/5), (20, 2/5), (24, 5/5), (28, 1/5)], step=1, interpolation="step"),
        # Variants: 2=taishan, 6=acg (Sai Kung), 1=yunnan, 0=alan
        lane("stage-variant", "master", "stage", "variant", "Stage · 角色 Variant", 0, 8,
             [(0, 2/8), (16, 0/8), (20, 6/8), (24, 1/8)], step=1, interpolation="step"),
        # Shaders: 0=toon, 2=ink-outline, 3=hologram, 1=dither-1bit
        lane("stage-shader", "master", "stage", "charShader", "Stage · 人物 Shader", 0, 6,
             [(0, 0/6), (8, 2/6), (16, 3/6), (20, 3/6), (24, 1/6), (28, 0/6)], step=1, interpolation="step"),
        # Post: 0=toon, 2=dither-color
        lane("stage-post", "master", "stage", "postStyle", "Stage · 后期风格 Post", 0, 3,
             [(0, 0/3), (12, 2/3), (16, 2/3), (24, 0/3)], step=1, interpolation="step"),
        # Guests: 2=plaza-build, 3=plaza-full, 4=remote-trio
        lane("stage-guests", "master", "stage", "guests", "Stage · 群像 Guests", 0, 4,
             [(0, 2/4), (8, 3/4), (16, 4/4), (24, 3/4)], step=1, interpolation="step"),
        # Continuous fisheye & chromatic envelopes surging on BPM ramps!
        lane("stage-distortion", "master", "stage", "distortion", "Stage · 鱼眼畸变 Distortion", -0.2, 0.85,
             [(0, 0.22), (7.5, 0.34), (9, 0.26), (16, 0.42), (20, 0.24), (24, 0.40), (28, 0.32), (31, 0.22)], step=0.01, interpolation="linear"),
        lane("stage-chromatic", "master", "stage", "chromatic", "Stage · RGB色差 Chromatic", 0.0, 0.03,
             [(0, 0.04), (8, 0.16), (16, 0.34), (20, 0.18), (24, 0.32), (31, 0.08)], step=0.001, interpolation="linear"),
    ]

    project = {
        "schema": "shallowgroove-midi-project-v2",
        "title": "II. 跨洋广场 · Archipelagos of Breath (9-Track Dual-Plug)",
        "timing": {
            "ppqn": PPQN,
            "end_tick": END_TICK,
            "default_tempo_us_per_quarter": TEMPO_US,
            "bpm": BASE_BPM,
        },
        "global_events": [
            {"tick": 0, "order": 0, "meta": "set_tempo", "data": [(TEMPO_US >> 16) & 255, (TEMPO_US >> 8) & 255, TEMPO_US & 255]},
            {"tick": 0, "order": 1, "meta": "time_signature", "data": [4, 2, 24, 8]},
        ],
        "audioAssets": used_assets,
        "tracks": [
            {"id": "plaza-rhodes", "name": "温润电钢 · Warm Rhodes", "midi_channel": 1, "gain": 0.80, "pan": -0.08, "mute": False, "solo": False, "events": rhodes.build()},
            {"id": "plaza-bass", "name": "温润模拟贝斯 · Analog Bass", "midi_channel": 2, "gain": 0.78, "pan": 0.0, "mute": False, "solo": False, "events": bass.build()},
            {
                "id": "plaza-kit", "name": "广场微脉冲鼓组 · Organic Kit", "midi_channel": 10, "gain": 0.80, "pan": 0.0, "mute": False, "solo": False,
                "annotation": {"rhythm_map": {"36": "Organic Kick", "37": "Wood Rim", "38": "Brushed Snare", "42": "Shaker-Hat", "46": "Open Air Hat", "50": "Bamboo Tom"}},
                "events": kit.build(),
            },
            {"id": "plaza-pad", "name": "跨洋群岛云 · Archipelago Pad", "midi_channel": 4, "gain": 0.72, "pan": 0.0, "mute": False, "solo": False, "events": pad.build()},
            {"id": "plaza-cyhulu-flute", "name": "电子塞 A · 竹笛气鸣物理建模", "midi_channel": 6, "gain": 0.88, "pan": 0.24, "mute": False, "solo": False, "events": flute.build()},
            {"id": "plaza-cyhulu-reed", "name": "电子塞 B · 芦簧电吹管物理建模", "midi_channel": 7, "gain": 0.86, "pan": -0.22, "mute": False, "solo": False, "events": reed.build()},
            {
                "id": "plaza-fx", "name": "过门与跨洋声效 · Transition FX", "midi_channel": 8, "gain": 0.80, "pan": 0.0, "mute": False, "solo": False,
                "annotation": {"rhythm_map": {"36": "Sub-Drop Impact", "40": "Air Riser Swell", "44": "B5 Glass Ping", "48": "Radio Static", "52": "Air Exhale"}},
                "events": fx.build(),
            },
            {"id": "plaza-hulusi-audio", "kind": "audio", "name": "原声葫芦丝主奏 · Real Hulusi Lead", "midi_channel": 5, "gain": 0.94, "pan": 0.04, "mute": False, "solo": False, "events": [], "audioClips": hulusi_lead_clips},
            {"id": "plaza-hulusi-ghost", "kind": "audio", "name": "葫芦丝呼吸与微切片 · Hulusi Ghost", "midi_channel": 9, "gain": 0.82, "pan": -0.10, "mute": False, "solo": False, "events": [], "audioClips": hulusi_ghost_clips},
        ],
        "automation": automation,
    }

    descriptions = {
        "project_id": "PlazaArchipelagos",
        "locale_fallback": "zh-CN",
        "tracks": [
            {"track_id": "plaza-rhodes", "title": {"zh-CN": "温润电钢", "en": "Plaza Warm Rhodes"}, "summary": {"zh-CN": "Bmaj9 / G#m9 / Emaj9 温暖 Rhodes 电钢，带立体声颤音与铃音。", "en": "Warm Rhodes electric piano in B major / G# minor."}},
            {"track_id": "plaza-bass", "title": {"zh-CN": "温润模拟贝斯", "en": "Plaza Analog Bass"}, "summary": {"zh-CN": "紧实温暖的低音贝斯，托起公园广场律动与跨洋长音。", "en": "Warm analog pocket bass."}},
            {"track_id": "plaza-kit", "title": {"zh-CN": "广场微脉冲鼓组", "en": "Plaza Organic Micro-Kit"}, "summary": {"zh-CN": "随 92→108→84→104 BPM 速度曲线呼吸演化的有机微脉冲打击乐。", "en": "Organic micro-kit riding the 92->108->84->104 BPM ramps."}},
            {"track_id": "plaza-pad", "title": {"zh-CN": "跨洋群岛云", "en": "Archipelago Formant Pad"}, "summary": {"zh-CN": "在地球飞线与香港西贡段落打开宽广声场。", "en": "Wide formant pad for Globe and Sai Kung sections."}},
            {"track_id": "plaza-cyhulu-flute", "title": {"zh-CN": "电子塞 A · 竹笛气鸣物理建模", "en": "CyHulu Physical Flute Plug"}, "summary": {"zh-CN": "Faust pm.fluteModel 物理气鸣波导建模，与原声葫芦丝进行 Call & Response 问答及香港西贡远程独奏。", "en": "Faust pm.fluteModel bamboo flute plug."}},
            {"track_id": "plaza-cyhulu-reed", "title": {"zh-CN": "电子塞 B · 芦簧电吹管物理建模", "en": "CyHulu Physical Reed Plug"}, "summary": {"zh-CN": "Faust pm.clarinetModel 簧片波导+葫芦腔共振峰建模，模拟吉隆坡远程共奏与三声部复调。", "en": "Faust pm.clarinetModel reed plug."}},
            {"track_id": "plaza-fx", "title": {"zh-CN": "过门与跨洋声效", "en": "Plaza Transition FX"}, "summary": {"zh-CN": "承接每一次 BPM Ramp 变速过门的气流吸气、低频下潜与玻璃叮鸣。", "en": "Transition FX framing every BPM ramp."}},
            {"track_id": "plaza-hulusi-audio", "title": {"zh-CN": "原声葫芦丝主奏", "en": "Real Hulusi Lead"}, "summary": {"zh-CN": "真实 192kHz 葫芦丝乐句，与两枚物理建模电子塞形成真实/虚拟问答与齐奏。", "en": "Real Hulusi phrases in dialogue with the two physical-modeling plugs."}},
            {"track_id": "plaza-hulusi-ghost", "title": {"zh-CN": "葫芦丝呼吸与微切片", "en": "Hulusi Ghost & Swells"}, "summary": {"zh-CN": "倒放呼吸 Riser、降八度低音幽灵与微切片，经自动滤波与颗粒云塑造跨洋空间感。", "en": "Reversed swells, octave-down ghosts, and chops."}},
        ],
    }

    OUT_PROJECT.write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_DESC.write_text(json.dumps(descriptions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote 9-track {OUT_PROJECT.name} ({OUT_PROJECT.stat().st_size/1024:.1f} KB), {len(hulusi_lead_clips)} lead clips, {len(hulusi_ghost_clips)} ghost clips, {len(automation)} automation lanes.")


if __name__ == "__main__":
    build_project()
