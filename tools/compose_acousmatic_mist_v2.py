#!/usr/bin/env python3
"""
Compose Benchmark Piece 1 (v3): `AcousmaticMist` — 《雾塞 · Glass Breath》
9-Track Contemporary Electroacoustic Masterwork
Aesthetic: Ryuichi Sakamoto / Alva Noto × Oneohtrix Point Never / Arca
Key & Tuning: G# minor / B major pentatonic (100% locked to real Hulusi +15c pitch)
Tempo: 76 BPM, 4/4, 32 bars (~1m 41s)
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BANK_PATH = ROOT / "tools" / "hulusi_bank_v2.json"
OUT_PROJECT = ROOT / "demo-projects" / "AcousmaticMist.json"
OUT_DESC = ROOT / "track-descriptions" / "AcousmaticMist.json"

PPQN = 480
BAR = PPQN * 4  # 1920 ticks
BEAT = PPQN
BPM = 76.0
TEMPO_US = int(round(60_000_000 / BPM))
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

    def chord(self, start_tick: int, dur_tick: int, pitches: list[int], vel: int, strum_ticks: int = 14) -> None:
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

    # 7 synth/FX tracks + 2 arranged real-Hulusi audio tracks = 9 tracks!
    drone = MidiBuilder(1)   # 0: mist-drone (OPN Glass Formant Cloud)
    piano = MidiBuilder(2)   # 1: mist-felt-epiano (Sakamoto Felt Upright)
    perc = MidiBuilder(10)   # 2: mist-perc (Alva Noto Micro-Pulse)
    sub = MidiBuilder(4)     # 3: mist-reed (Warm Sub-Resonance Anchor)
    bell = MidiBuilder(6)    # 4: mist-bell-pluck (Glass Harmonic Pluck)
    cello = MidiBuilder(7)   # 5: mist-bowed-cello (Bowed Cello Swell)
    fx = MidiBuilder(8)      # 6: mist-fx-transitions (Acousmatic FX & Risers)

    chords_a = [
        (["G#3", "B3", "D#4", "F#4", "A#4"], "G#1"),
        (["E3", "B3", "D#4", "F#4", "A#4"], "E1"),
        (["G#3", "B3", "C#4", "F#4"], "G#1"),
        (["F#3", "B3", "C#4", "D#4"], "F#1"),
    ]
    chords_b = [
        (["G#3", "B3", "D#4", "A#4"], "G#1"),
        (["F#3", "B3", "D#4", "F#4"], "F#1"),
        (["C#3", "G#3", "B3", "D#4", "F#4"], "C#2"),
        (["E3", "G#3", "B3", "D#4", "F#4"], "E1"),
    ]
    chords_c = [
        (["E3", "B3", "D#4", "F#4", "G#4"], "E1"),
        (["F#3", "A#3", "C#4", "D#4", "G#4"], "F#1"),
        (["G#3", "B3", "C#4", "D#4", "F#4"], "G#1"),
        (["D#3", "F#3", "A#3", "C#4", "G#4"], "D#2"),
    ]
    chords_d = [
        (["B2", "F#3", "A#3", "C#4", "D#4"], "B1"),
        (["G#2", "D#3", "A#3", "B3", "F#4"], "G#1"),
        (["E2", "B2", "F#3", "G#3", "D#4"], "E1"),
        (["G#2", "D#3", "A#3", "B3", "D#4"], "G#1"),
    ]

    # ------------------------------------------------------------------
    # 0. OPN GLASS FORMANT CLOUD
    # ------------------------------------------------------------------
    for bar in range(0, TOTAL_BARS, 2):
        t0 = bar * BAR
        if bar < 8:
            voicing, _ = chords_a[(bar // 2) % 4]
            if bar >= 2:
                drone.chord(t0, BAR * 1.92, [n(voicing[0]), n(voicing[2]), n(voicing[-1])], vel=32 + bar * 2, strum_ticks=0)
        elif bar < 16:
            voicing, _ = chords_b[(bar - 8) % 4]
            # Slight breath gap at end of bar 16 before the Bar 17 drop
            dur = BAR * 1.85 if bar == 14 else BAR * 1.92
            drone.chord(t0, dur, [n(voicing[0]), n(voicing[1]), n(voicing[-1])], vel=44, strum_ticks=0)
        elif bar < 24:
            voicing, _ = chords_c[(bar - 16) % 4]
            drone.chord(t0, BAR * 1.95, [n(voicing[0]), n(voicing[1]), n(voicing[2]), n(voicing[-1]) + 12], vel=58, strum_ticks=0)
        else:
            voicing, _ = chords_d[(bar - 24) // 2]
            vel = 40 if bar < 28 else 26
            drone.chord(t0, BAR * 1.95, [n(voicing[0]), n(voicing[2]), n(voicing[3])], vel=vel, strum_ticks=0)

    # ------------------------------------------------------------------
    # 1. SAKAMOTO FELT UPRIGHT
    # ------------------------------------------------------------------
    for bar in range(TOTAL_BARS):
        t0 = bar * BAR
        if bar < 8:
            voicing, _ = chords_a[(bar // 2) % 4]
            if bar % 2 == 0:
                piano.chord(t0 + 18, BAR * 1.82, [n(x) for x in voicing], vel=46 + (bar % 4) * 3, strum_ticks=26)
            else:
                motif = [(BEAT * 1.5, "F#5", 42), (BEAT * 2.5, "D#5", 38), (BEAT * 3.5, "C#5", 34)] if bar % 4 == 1 else [(BEAT * 1.0, "A#4", 40), (BEAT * 2.5, "B4", 44)]
                for off, p, v in motif:
                    piano.note(t0 + off, BEAT * 1.35, n(p), v)
        elif bar < 16:
            voicing, _ = chords_b[(bar - 8) % 4]
            # Bar 16 beats 3.5-4.0 leave a crisp dramatic vacuum before Bar 17 drop!
            max_dur = BEAT * 2.2 if bar == 15 else BEAT * 2.6
            piano.chord(t0 + 10, max_dur, [n(x) for x in voicing[:4]], vel=54, strum_ticks=18)
            if bar != 15:
                piano.note(t0 + BEAT * 2.5, BEAT * 1.3, n(voicing[-1]), 48)
                if bar % 2 == 1:
                    piano.note(t0 + BEAT * 3.25, BEAT * 0.75, n("D#5"), 44)
                    piano.note(t0 + BEAT * 3.75, BEAT * 0.55, n("C#5"), 38)
        elif bar < 24:
            voicing, _ = chords_c[(bar - 16) % 4]
            piano.chord(t0, BEAT * 2.2, [n(x) for x in voicing], vel=62, strum_ticks=14)
            piano.chord(t0 + BEAT * 2.5, BEAT * 1.4, [n(x) for x in voicing[1:]], vel=50, strum_ticks=12)
            top = ["F#5", "G#5", "D#5", "C#5"][(bar - 16) % 4]
            piano.note(t0 + BEAT * 1.5, BEAT * 1.6, n(top), 54)
        else:
            voicing, _ = chords_d[(bar - 24) // 2]
            if bar % 2 == 0:
                piano.chord(t0 + 24, BAR * 1.9, [n(x) for x in voicing], vel=46 if bar < 30 else 36, strum_ticks=32)
            elif bar == 29:
                piano.note(t0 + BEAT * 2.0, BEAT * 2.0, n("F#5"), 36)
                piano.note(t0 + BEAT * 3.0, BEAT * 1.5, n("D#5"), 32)

    # ------------------------------------------------------------------
    # 2. ALVA NOTO MICRO-PULSE (with micro-fills on Bar 8, 12, 16!)
    # ------------------------------------------------------------------
    s16 = BEAT // 4
    s32 = BEAT // 8
    for bar in range(TOTAL_BARS):
        t0 = bar * BAR
        if bar < 4:
            if bar in (1, 3):
                perc.note(t0 + BEAT * 3, 80, 38, 34)
                perc.note(t0 + BEAT * 3 + s16 * 2, 60, 42, 26)
        elif bar < 8:
            perc.note(t0, 140, 36, 56)
            perc.note(t0 + BEAT * 2.5, 80, 38, 42)
            perc.note(t0 + BEAT * 1.5, 60, 42, 32)
            if bar == 7:
                # Bar 8 micro-stutter cue into Bar 9 (leaving beat 4.5 silent!)
                for k, st in enumerate([10, 11, 12, 13]):
                    perc.note(t0 + st * s16, 45, 38 if k % 2 == 0 else 42, 34 + k * 7)
            else:
                perc.note(t0 + BEAT * 3.75, 60, 42, 28)
        elif bar < 16:
            # Bar 9-16: evolving architectural Alva Noto groove
            perc.note(t0, 160, 36, 72)
            if bar != 15:
                perc.note(t0 + BEAT * 2 + s16 * 2, 140, 36, 60)
            perc.note(t0 + BEAT * 1, 70, 38, 54)
            if bar != 15:
                perc.note(t0 + BEAT * 3, 70, 38, 58)
            for step in (2, 6, 7, 10, 14, 15):
                if bar == 15 and step >= 14:
                    continue  # Half-beat silence right before Bar 17 drop!
                perc.note(t0 + step * s16, 45, 42, 30 + (step % 3) * 8)
            if bar == 11:
                # Bar 12 -> 13 micro-fill (double sine-click + modal wood lift!)
                perc.note(t0 + 13 * s16, 55, 38, 56)
                perc.note(t0 + 14 * s16, 55, 38, 64)
                perc.note(t0 + 15 * s16, 95, 50, 58)
            elif bar == 15:
                # Bar 16 accelerating 32nd-note Alva Noto micro-roll into Bar 17 vacuum!
                for k in range(6):
                    perc.note(t0 + BEAT * 2.5 + k * s32, 32, 38 if k % 2 == 0 else 42, 42 + k * 6)
            elif bar % 2 == 1:
                perc.note(t0 + BEAT * 3.5, 160, 46, 46)
                perc.note(t0 + BEAT * 1.75, 110, 50, 44)
        elif bar < 24:
            kick_steps = [0, 6, 10] if bar % 2 == 0 else [0, 3, 10, 13]
            for ks in kick_steps:
                perc.note(t0 + ks * s16, 160, 36, 82 if ks == 0 else 66)
            for rs in [4, 11, 12]:
                perc.note(t0 + rs * s16, 65, 38, 62 if rs == 4 else 48)
            for hs in range(0, 16, 2):
                perc.note(t0 + hs * s16, 40, 42, 34 + (hs % 4) * 7)
            perc.note(t0 + 14 * s16, 180, 46, 54)
            if bar % 2 == 0:
                perc.note(t0 + 7 * s16, 120, 50, 52)
        elif bar < 28:
            perc.note(t0, 140, 36, 50)
            perc.note(t0 + BEAT * 2, 70, 38, 36)
            perc.note(t0 + BEAT * 3.5, 50, 42, 26)
        elif bar == 28:
            perc.note(t0, 140, 36, 38)

    # ------------------------------------------------------------------
    # 3. WARM SUB-RESONANCE ANCHOR
    # ------------------------------------------------------------------
    for bar in range(4, 30):
        t0 = bar * BAR
        if bar < 8:
            _, root = chords_a[(bar // 2) % 4]
            if bar % 2 == 0:
                sub.note(t0, BAR * 1.85, n(root), 48)
        elif bar < 16:
            _, root = chords_b[(bar - 8) % 4]
            dur = BEAT * 2.5 if bar == 15 else BEAT * 2.75
            sub.note(t0, dur, n(root), 64)
            if bar != 15:
                sub.note(t0 + BEAT * 3.0, BEAT * 0.9, n(root) + 12, 42)
        elif bar < 24:
            _, root = chords_c[(bar - 16) % 4]
            sub.note(t0, BEAT * 3.5, n(root), 74)
            sub.note(t0 + BEAT * 3.5, BEAT * 0.45, n(root), 52)
        else:
            _, root = chords_d[(bar - 24) // 2]
            if bar % 2 == 0:
                sub.note(t0, BAR * 1.85, n(root), 44 if bar < 28 else 32)

    # ------------------------------------------------------------------
    # 4. GLASS HARMONIC PLUCK (NEW — crystalline Sakamoto/OPN sparkle!)
    # Enters delicately at Bar 11 (right after the Bar 10.5 glass ping cue!),
    # deepens in Bar 13-15, and cascades in Bar 17-24!
    # ------------------------------------------------------------------
    bell_motifs = {
        # Bar 11-12: delicate sparkling entry answering Hulusi triad
        10: [(0.5, "F#5", 46), (1.25, "D#5", 38), (2.75, "B5", 44), (3.5, "C#6", 36)],
        11: [(1.0, "D#5", 42), (2.25, "F#5", 48), (3.25, "B5", 40)],
        # Bar 13-15: richer interlocking pentatonic sparkles lifting Bars 13-15
        12: [(0.0, "G#5", 50), (0.75, "F#5", 42), (1.5, "D#5", 46), (2.5, "C#5", 40), (3.25, "F#5", 48)],
        13: [(0.5, "B5", 48), (1.5, "G#5", 44), (2.25, "F#5", 50), (3.0, "D#5", 42)],
        14: [(0.25, "C#6", 46), (1.0, "B5", 44), (2.0, "F#5", 52), (3.25, "D#5", 44)],
        15: [(0.5, "G#5", 50), (1.25, "F#5", 46), (2.0, "D#5", 42)],  # Stops cleanly for Bar 16.5 vacuum!
        # Bar 17-24: OPN / Sakamoto crystalline cascade
        16: [(0.5, "B5", 56), (1.0, "F#5", 48), (1.75, "D#5", 52), (2.5, "G#5", 58), (3.25, "C#6", 50)],
        17: [(0.25, "A#5", 52), (1.0, "F#5", 48), (1.5, "C#6", 54), (2.75, "G#5", 50), (3.5, "D#5", 46)],
        18: [(0.5, "B5", 58), (1.25, "G#5", 52), (2.0, "F#5", 54), (2.75, "D#5", 48), (3.5, "F#5", 52)],
        19: [(0.0, "C#6", 54), (1.0, "A#5", 48), (1.75, "F#5", 52), (2.5, "D#5", 46), (3.25, "G#5", 56)],
        20: [(0.5, "B5", 60), (1.25, "C#6", 54), (2.0, "G#5", 56), (2.75, "F#5", 50), (3.5, "D#5", 48)],
        21: [(0.25, "F#5", 52), (1.0, "A#5", 50), (2.0, "C#6", 56), (3.0, "G#5", 48)],
        22: [(0.5, "B5", 52), (1.5, "F#5", 46), (2.5, "D#5", 44), (3.5, "C#5", 40)],
        23: [(0.5, "G#5", 46), (1.75, "D#5", 40), (3.0, "B4", 36)],
        # Bar 26 & 28: solitary crystal memory echoes
        25: [(2.0, "F#5", 34), (3.25, "D#5", 30)],
        27: [(2.5, "B5", 30)],
    }
    for bar_idx, items in bell_motifs.items():
        for beat_off, p, vel in items:
            bell.note(bar_idx * BAR + beat_off * BEAT, BEAT * 1.15, n(p), vel)

    # ------------------------------------------------------------------
    # 5. BOWED CELLO SWELL (NEW — Arca/Sakamoto warm emotional gravity!)
    # Creeps in warmly at Bar 9, lifts emotionally at Bar 13, soars in Bar 17-24,
    # and holds a tender pedal in Bar 25-28.
    # ------------------------------------------------------------------
    cello_lines = [
        # Act II (Bars 9-16): slow melancholic low-mid counterpoint
        (8,  0.0, 7.2, "G#2", 48),
        (10, 0.0, 3.6, "F#2", 52),
        (11, 0.0, 3.6, "B2",  50),
        (12, 0.0, 3.7, "C#3", 58),  # Emotional lift right on Bar 13!
        (13, 0.0, 3.7, "D#3", 62),
        (14, 0.0, 3.7, "E3",  64),
        (15, 0.0, 3.0, "F#3", 68),  # Swells into Bar 16.5 vacuum!
        # Act III (Bars 17-24): soaring melodic cello line
        (16, 0.0, 3.8, "G#3", 74),
        (17, 0.0, 3.8, "F#3", 72),
        (18, 0.0, 3.8, "B3",  78),
        (19, 0.0, 3.8, "A#3", 72),
        (20, 0.0, 3.8, "B3",  80),
        (21, 0.0, 3.8, "C#4", 76),
        (22, 0.0, 3.8, "D#4", 72),
        (23, 0.0, 3.8, "A#3", 62),
        # Act IV (Bars 25-28): tender fading pedal
        (24, 0.0, 7.6, "B2",  46),
        (26, 0.0, 7.4, "G#2", 38),
    ]
    for bar_idx, beat_off, dur_beats, p, vel in cello_lines:
        cello.note(bar_idx * BAR + beat_off * BEAT, dur_beats * BEAT, n(p), vel)

    # ------------------------------------------------------------------
    # 6. ACOUSMATIC FX & TRANSITIONS (NEW — micro-cues & sculpted transitions!)
    # 36=Sub-Drop, 40=Air Riser, 44=B5 Glass Ping, 48=Data-Static Flutter, 52=Air Exhale
    # ------------------------------------------------------------------
    fx_cues = [
        # Bar 4 -> 5: soft air riser into first sub-pulse
        (3,  2.0, 2.0, 40, 44),
        (4,  0.0, 1.5, 44, 34),   # Subtle glass ping on Bar 5.1

        # Bar 8 -> 9 (Major Pivot into Act II): air riser + Sub-Drop Boom!
        (7,  1.5, 2.2, 40, 62),
        (8,  0.0, 2.5, 36, 76),   # Deep cinematic sub-drop on Bar 9.1!

        # Bars 9-13 (User-requested ultra-delicate perceptual & emotional cues!):
        (9,  3.5, 0.5, 48, 42),   # Bar 10.4.5: crisp data-static flutter tick
        (10, 0.0, 2.2, 44, 48),   # Bar 11.1: luminous B5 glass ping announcing Glass Pluck entry!
        (11, 2.0, 1.9, 40, 52),   # Bar 12.3-12.4: soft rising air-whoosh into Bar 13 emotional lift!
        (12, 0.0, 2.0, 36, 54),   # Bar 13.1: gentle sub-impact grounding C#m11 shift
        (12, 0.0, 2.2, 44, 44),   # Bar 13.1: crystalline ping over Cello lift
        (13, 3.25, 0.6, 48, 48),  # Bar 14.4: micro-glitch flutter

        # Bar 16 -> 17 (Climactic Drop into Act III OPN/Arca Granular Bloom!):
        (15, 1.0, 2.5, 40, 82),   # Big filtered air riser across Bar 16
        (15, 2.75, 0.5, 48, 60),  # Data-static flutter right before vacuum
        (16, 0.0, 3.0, 36, 94),   # Massive sub-drop impact on Bar 17.1!
        (16, 0.0, 2.5, 44, 62),   # Shimmering B5 ping blooming into Granular Cloud!

        # Bar 20 -> 21 (Mid-Climax Spark Cue):
        (19, 2.5, 1.4, 40, 58),
        (20, 0.0, 2.4, 44, 58),
        (22, 3.25, 0.6, 48, 52),

        # Bar 24 -> 25 (Dissolution into Act IV Still Water):
        (23, 2.0, 2.5, 52, 66),   # Long downward air-exhale sweep!
        (24, 0.0, 2.4, 44, 40),   # Final distant glass ping
        (27, 2.5, 2.2, 52, 44),   # Gentle fading mist exhale at Bar 28
    ]
    for bar_idx, beat_off, dur_beats, pitch, vel in fx_cues:
        fx.note(bar_idx * BAR + beat_off * BEAT, dur_beats * BEAT, pitch, vel)

    # ------------------------------------------------------------------
    # 7 & 8. TWO DEDICATED ARRANGED REAL HULUSI AUDIO TRACKS!
    # Track 7: Clean / Lead Expressive Hulusi (live automated Granular Cloud)
    # Track 8: Acousmatic Ghost / Reverse Swell / Octave-Down / Micro-Chop Hulusi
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
        # Act I: Intimate solo voice
        clip("hl-01", "hulusi_tone_dsharp", 1, 2.0),
        clip("hl-02", "hulusi_cell_sigh", 5, 1.0),
        clip("hl-03", "hulusi_cell_resolve", 7, 1.5),
        # Act II: Expressive call-and-response with Glass Pluck & Cello
        clip("hl-04", "hulusi_cell_arpeggio", 11, 0.5),
        clip("hl-05", "hulusi_cell_sigh", 12, 2.5),
        clip("hl-06", "hulusi_cell_lift", 14, 2.0),
        # Act III: Soaring climactic phrases entering Granular Bloom
        clip("hl-07", "hulusi_climax_gsharp", 19, 0.5),
        clip("hl-08", "hulusi_phrase_luminous", 21, 0.0),
        # Act IV: Luminous dissolution & tender A#4->B4 ending
        clip("hl-09", "hulusi_tone_dsharp_long", 27, 1.0),
        clip("hl-10", "hulusi_cell_tender_res", 30, 0.5),
    ]

    hulusi_ghost_clips = [
        # Reversed inhale risers & octave-down subterranean ghosts & 76BPM micro-chops!
        clip("hg-01", "hulusi_rev_swell", 4, 2.0),                      # Reverse breath into Bar 5
        clip("hg-02", "hulusi_rev_swell", 8, 1.75),                     # Reverse breath into Bar 9 Drop!
        clip("hg-03", "hulusi_ghost_oct_down", 9, 0.0),                 # Lossless octave-down baritone ghost!
        clip("hg-04", "hulusi_rev_swell", 12, 2.0, trim_dur=1.45),      # Subtle reverse breath cue into Bar 13!
        clip("hg-05", "hulusi_ghost_sigh_down", 13, 0.0),               # Deep baritone sigh on Bar 13 lift
        clip("hg-06", "hulusi_rev_swell", 16, 1.5),                     # Big reverse inhale into Bar 17 vacuum!
        clip("hg-07", "hulusi_micro_chop_76", 17, 0.0),                 # 2-bar 76BPM grid-locked micro-chops!
        clip("hg-08", "hulusi_ghost_oct_down", 21, 1.0),                # Subterranean ghost doubling climax
        clip("hg-09", "hulusi_micro_chop_76", 23, 0.0, trim_dur=3.15),  # Dissolving micro-chop echo
        clip("hg-10", "hulusi_ghost_oct_down", 25, 0.5),                # Warm baritone memory in Act IV
    ]

    used_assets = {c["assetId"]: bank[c["assetId"]] for c in (hulusi_lead_clips + hulusi_ghost_clips)}

    # ------------------------------------------------------------------
    # Dynamic Automation Lanes (Instruments + Live Granular + Live Filter!)
    # ------------------------------------------------------------------
    def lane(lid: str, track_id: str, device: str, address: str, label: str, vmin: float, vmax: float, pts: list[tuple[int, float]], step: float = 0.001, interpolation: str = "linear") -> dict[str, object]:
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
            "points": [{"tick": int(bar_idx * BAR), "value": val} for bar_idx, val in pts],
        }

    automation = [
        lane("auto-drone-formant", "mist-drone", "instrument", "/OPN_Glass_Formant_Cloud/Formant", "Formant", 0.0, 1.0,
             [(0, 0.22), (8, 0.40), (12, 0.56), (16, 0.80), (22, 0.88), (26, 0.34), (31, 0.16)]),
        lane("auto-drone-shimmer", "mist-drone", "instrument", "/OPN_Glass_Formant_Cloud/Shimmer", "Shimmer", 0.0, 1.0,
             [(0, 0.18), (8, 0.34), (12, 0.52), (16, 0.84), (23, 0.72), (27, 0.26), (31, 0.14)]),
        lane("auto-piano-tone", "mist-felt-epiano", "instrument", "/Sakamoto_Felt_Upright/Tone", "Tone", 0.0, 1.0,
             [(0, 0.30), (8, 0.46), (12, 0.56), (16, 0.72), (23, 0.62), (26, 0.36), (31, 0.24)]),
        lane("auto-sub-cutoff", "mist-reed", "instrument", "/Warm_Sub-Resonance_Anchor/Cutoff", "Cutoff", 70.0, 1800.0,
             [(0, 0.06), (8, 0.14), (12, 0.22), (16, 0.36), (23, 0.26), (26, 0.10), (31, 0.05)]),
        lane("auto-cello-warmth", "mist-bowed-cello", "instrument", "/Bowed_Cello_Swell/Warmth", "Warmth", 0.0, 1.0,
             [(8, 0.32), (12, 0.58), (16, 0.82), (22, 0.76), (26, 0.35), (30, 0.22)]),
        # Live Granular Cloud on Lead Hulusi Track
        lane("auto-hulusi-gran-mix", "mist-hulusi-audio", "mist-hulusi-granular", "/Granular_Cloud/Mix", "Mix", 0.0, 1.0,
             [(0, 0.14), (8, 0.18), (12, 0.28), (15, 0.34), (16, 0.58), (21, 0.66), (24, 0.36), (28, 0.18), (31, 0.14)]),
        lane("auto-hulusi-gran-fb", "mist-hulusi-audio", "mist-hulusi-granular", "/Granular_Cloud/Feedback", "Feedback", 0.0, 0.9,
             [(0, 0.36), (12, 0.48), (16, 0.76), (22, 0.82), (26, 0.44), (31, 0.30)]),
        # Live Auto-Filter + Granular on Acousmatic Ghost Hulusi Track (opens dramatically at Bar 13 & Bar 17!)
        lane("auto-ghost-cutoff", "mist-hulusi-acousmatic", "mist-ghost-filter", "/Auto_Filter/Cutoff", "Cutoff", 80.0, 8000.0,
             [(0, 0.12), (8, 0.18), (12, 0.42), (16, 0.78), (22, 0.68), (25, 0.24), (31, 0.12)]),
        lane("auto-ghost-gran-mix", "mist-hulusi-acousmatic", "mist-ghost-granular", "/Granular_Cloud/Mix", "Mix", 0.0, 1.0,
             [(0, 0.28), (8, 0.24), (12, 0.40), (16, 0.56), (22, 0.62), (25, 0.34), (31, 0.22)]),
        # Native Stage Visual Automation on Master Bus (editable directly in ShallowGroove!)
        lane("stage-world", "master", "stage", "world", "Stage · 场景 World", 0, 8,
             [(0, 0/8), (8, 3/8), (12, 1/8), (16, 6/8), (20, 7/8), (24, 0/8)], step=1, interpolation="step"),
        lane("stage-camera", "master", "stage", "camera", "Stage · 镜头 Camera", 0, 5,
             [(0, 0/5), (4, 1/5), (8, 0/5), (10, 2/5), (12, 1/5), (16, 3/5), (20, 1/5), (24, 0/5)], step=1, interpolation="step"),
        lane("stage-variant", "master", "stage", "variant", "Stage · 角色 Variant", 0, 8,
             [(0, 0/8), (12, 1/8), (16, 0/8), (20, 8/8), (24, 0/8)], step=1, interpolation="step"),
        lane("stage-shader", "master", "stage", "charShader", "Stage · 人物 Shader", 0, 6,
             [(0, 1/6), (4, 2/6), (8, 0/6), (10, 3/6), (12, 2/6), (16, 4/6), (20, 3/6), (24, 2/6)], step=1, interpolation="step"),
        lane("stage-post", "master", "stage", "postStyle", "Stage · 后期风格 Post", 0, 3,
             [(0, 0/3), (4, 1/3), (8, 0/3), (12, 2/3), (20, 3/3), (24, 0/3)], step=1, interpolation="step"),
        lane("stage-guests", "master", "stage", "guests", "Stage · 群像 Guests", 0, 4,
             [(0, 0/4), (16, 1/4), (24, 0/4)], step=1, interpolation="step"),
        lane("stage-distortion", "master", "stage", "distortion", "Stage · 鱼眼畸变 Distortion", -0.2, 0.85,
             [(0, 0.22), (4, 0.28), (8, 0.25), (12, 0.32), (16, 0.48), (21, 0.56), (24, 0.21), (31, 0.19)], step=0.01, interpolation="linear"),
        lane("stage-chromatic", "master", "stage", "chromatic", "Stage · RGB色差 Chromatic", 0.0, 0.03,
             [(0, 0.05), (4, 0.14), (8, 0.10), (12, 0.22), (16, 0.48), (21, 0.62), (24, 0.04), (31, 0.0)], step=0.001, interpolation="linear"),
    ]

    project = {
        "schema": "shallowgroove-midi-project-v2",
        "title": "I. 雾塞 · Glass Breath (9-Track G#m Master)",
        "timing": {
            "ppqn": PPQN,
            "end_tick": END_TICK,
            "default_tempo_us_per_quarter": TEMPO_US,
            "bpm": BPM,
        },
        "global_events": [
            {"tick": 0, "order": 0, "meta": "set_tempo", "data": [(TEMPO_US >> 16) & 255, (TEMPO_US >> 8) & 255, TEMPO_US & 255]},
            {"tick": 0, "order": 1, "meta": "time_signature", "data": [4, 2, 24, 8]},
        ],
        "audioAssets": used_assets,
        "tracks": [
            {
                "id": "mist-drone",
                "name": "OPN 共振峰云 · Formant Cloud",
                "midi_channel": 1,
                "gain": 1.18,
                "pan": 0.0,
                "mute": False,
                "solo": False,
                "events": drone.build(),
            },
            {
                "id": "mist-felt-epiano",
                "name": "坂本毛毡钢琴 · Felt Upright",
                "midi_channel": 2,
                "gain": 1.38,
                "pan": -0.06,
                "mute": False,
                "solo": False,
                "events": piano.build(),
            },
            {
                "id": "mist-perc",
                "name": "Alva 微脉冲 · Micro-Pulse",
                "midi_channel": 10,
                "gain": 1.28,
                "pan": 0.04,
                "mute": False,
                "solo": False,
                "annotation": {
                    "rhythm_map": {
                        "36": "Sub-Pulse Kick",
                        "38": "Sine-Click Rim",
                        "42": "Static Grain",
                        "46": "Air-Burst",
                        "50": "Modal Wood",
                    }
                },
                "events": perc.build(),
            },
            {
                "id": "mist-reed",
                "name": "深海模拟低频 · Sub Anchor",
                "midi_channel": 4,
                "gain": 1.30,
                "pan": 0.0,
                "mute": False,
                "solo": False,
                "events": sub.build(),
            },
            {
                "id": "mist-bell-pluck",
                "name": "玻璃谐波点描 · Glass Pluck",
                "midi_channel": 6,
                "gain": 1.25,
                "pan": 0.16,
                "mute": False,
                "solo": False,
                "events": bell.build(),
            },
            {
                "id": "mist-bowed-cello",
                "name": "低音擦弦共鸣 · Bowed Cello",
                "midi_channel": 7,
                "gain": 1.26,
                "pan": -0.14,
                "mute": False,
                "solo": False,
                "events": cello.build(),
            },
            {
                "id": "mist-fx-transitions",
                "name": "幻听过门声效 · Acousmatic FX",
                "midi_channel": 8,
                "gain": 1.25,
                "pan": 0.0,
                "mute": False,
                "solo": False,
                "annotation": {
                    "rhythm_map": {
                        "36": "Sub-Drop Impact",
                        "40": "Air Riser Swell",
                        "44": "B5 Glass Ping",
                        "48": "Data-Static Flutter",
                        "52": "Air Exhale Sweep",
                    }
                },
                "events": fx.build(),
            },
            {
                "id": "mist-hulusi-audio",
                "kind": "audio",
                "name": "原声葫芦丝主奏 · Hulusi Lead (G#m)",
                "midi_channel": 5,
                "gain": 0.56,
                "pan": 0.06,
                "mute": False,
                "solo": False,
                "events": [],
                "audioClips": hulusi_lead_clips,
            },
            {
                "id": "mist-hulusi-acousmatic",
                "kind": "audio",
                "name": "葫芦丝幻听变形 · Hulusi Ghost & FX",
                "midi_channel": 9,
                "gain": 0.46,
                "pan": -0.10,
                "mute": False,
                "solo": False,
                "events": [],
                "audioClips": hulusi_ghost_clips,
            },
        ],
        "automation": automation,
    }

    descriptions = {
        "project_id": "AcousmaticMist",
        "locale_fallback": "zh-CN",
        "tracks": [
            {"track_id": "mist-drone", "title": {"zh-CN": "OPN 共振峰云", "en": "OPN Glass Formant Cloud"}, "summary": {"zh-CN": "对齐原声葫芦丝 +15 音分律制的双共振峰玻璃云，随段落演化打开声场。", "en": "Dual-formant harmonic cloud tuned +15c."}},
            {"track_id": "mist-felt-epiano", "title": {"zh-CN": "坂本毛毡钢琴", "en": "Sakamoto Felt Upright"}, "summary": {"zh-CN": "带毛毡锤击瞬态与木腔共振的立式钢琴，以留白点描构筑 G#m9 / Emaj7#11 和声。", "en": "Intimate dampened felt upright piano."}},
            {"track_id": "mist-perc", "title": {"zh-CN": "Alva 微脉冲", "en": "Alva Noto Micro-Pulse"}, "summary": {"zh-CN": "48Hz 纯净正弦低频脉冲、高频正弦点击与静电微粒，在第 8/12/16 小节加入精致碎拍过门。", "en": "Architectural 48Hz sine sub-thumps and micro-fills."}},
            {"track_id": "mist-reed", "title": {"zh-CN": "深海模拟低频", "en": "Warm Sub-Resonance Anchor"}, "summary": {"zh-CN": "温润折叠三角波与正弦基频锚定 G#1 / E1 / B1 / F#1 低音根基。", "en": "Warm folded sub-bass anchor."}},
            {"track_id": "mist-bell-pluck", "title": {"zh-CN": "玻璃谐波点描", "en": "Glass Harmonic Pluck"}, "summary": {"zh-CN": "第 11 小节随玻璃叮鸣 Cue 亮起，以高频五声点描与原声葫芦丝形成晶体呼应。", "en": "Crystalline modal glass-harp pointillism entering at Bar 11."}},
            {"track_id": "mist-bowed-cello", "title": {"zh-CN": "低音擦弦共鸣", "en": "Bowed Cello Swell"}, "summary": {"zh-CN": "第 9 小节潜入、第 13 小节情绪抬升、第 17–24 小节拉满叙事张力的温暖大提琴擦弦。", "en": "Warm bowed cello counterpoint building tension from Bar 9 to 24."}},
            {"track_id": "mist-fx-transitions", "title": {"zh-CN": "幻听过门声效", "en": "Acousmatic FX & Risers"}, "summary": {"zh-CN": "专职段落转折与第 9–13 小节微观情绪 Cue：低频下潜冲击、滤波气流吸气、B5 玻璃叮鸣、数据静电颤动与呼气消散。", "en": "Dedicated transitions, risers, glass pings, and glitch cues."}},
            {"track_id": "mist-hulusi-audio", "title": {"zh-CN": "原声葫芦丝主奏", "en": "Arranged Hulusi Lead (G#m)"}, "summary": {"zh-CN": "干净原声乐句与动机应答，实时经过 Faust 颗粒云自动化，在第 17–24 小节绽放高八度星云。", "en": "Expressive real Hulusi phrases through automated live Granular FX."}},
            {"track_id": "mist-hulusi-acousmatic", "title": {"zh-CN": "葫芦丝幻听变形", "en": "Hulusi Ghost & Micro-FX"}, "summary": {"zh-CN": "独立声场的倒放吸气、192kHz 无损降八度低音幽灵与 76BPM 碎拍微切片，配自动滤波与颗粒云独立演化。", "en": "Dedicated acousmatic track for reverse swells, octave-down ghosts, and 76BPM micro-chops."}},
        ],
    }

    OUT_PROJECT.write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    OUT_DESC.write_text(json.dumps(descriptions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote 9-track {OUT_PROJECT.name} ({OUT_PROJECT.stat().st_size/1024:.1f} KB), {len(hulusi_lead_clips)} lead clips, {len(hulusi_ghost_clips)} ghost clips, {len(automation)} automation lanes.")


if __name__ == "__main__":
    build_project()
