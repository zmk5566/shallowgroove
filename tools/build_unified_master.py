#!/usr/bin/env python3
"""
Build the unified 5-minute ShallowGroove-native project:
  `TraverseTheReality` = Part I (`AcousmaticMist`, 76 BPM 4/4) + Part II (`PlazaArchipelagos`, 120->136->122->110 BPM 3/4)
Creates:
  - demo-projects/TraverseTheReality.json
  - demo-projects/racks/TraverseTheReality.json
  - track-descriptions/TraverseTheReality.json
  - patches/traverse-the-reality/manifest.json + copied .dsp files
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo-projects"
RACKS = DEMO / "racks"
DESC = ROOT / "track-descriptions"
PATCHES = ROOT / "patches"

# Part I is 32 bars of 4/4 (1920 ticks/bar). Bar 31 dissolves into mist; Part II enters smoothly at Bar 31!
OFFSET_TICK = 31 * 1920  # 59,520 ticks (~97.9s at 76 BPM)


def bpm_norm(bpm: float) -> float:
    return (bpm - 60.0) / 140.0


def dedup_points(pts: list[dict]) -> list[dict]:
    by_tick: dict[int, float] = {}
    for p in sorted(pts, key=lambda x: x["tick"]):
        by_tick[int(p["tick"])] = float(max(0.0, min(1.0, p["value"])))
    return [{"tick": t, "value": v} for t, v in sorted(by_tick.items())]


def main() -> None:
    p1 = json.loads((DEMO / "AcousmaticMist.json").read_text(encoding="utf-8"))
    p2 = json.loads((DEMO / "PlazaArchipelagos.json").read_text(encoding="utf-8"))
    r1 = json.loads((RACKS / "AcousmaticMist.json").read_text(encoding="utf-8"))
    r2 = json.loads((RACKS / "PlazaArchipelagos.json").read_text(encoding="utf-8"))
    d1 = json.loads((DESC / "AcousmaticMist.json").read_text(encoding="utf-8"))
    d2 = json.loads((DESC / "PlazaArchipelagos.json").read_text(encoding="utf-8"))
    m1 = json.loads((PATCHES / "acousmatic-mist" / "manifest.json").read_text(encoding="utf-8"))
    m2 = json.loads((PATCHES / "plaza-archipelagos" / "manifest.json").read_text(encoding="utf-8"))

    # 1. Merge audioAssets with clean prefixes to guarantee zero collisions
    assets: dict[str, dict] = {}
    for k, v in (p1.get("audioAssets") or {}).items():
        assets[f"p1_{k}"] = v
    for k, v in (p2.get("audioAssets") or {}).items():
        assets[f"p2_{k}"] = v

    # 2. Merge tracks (9 from Part I + 13 from Part II = 22 tracks)
    tracks: list[dict] = []
    for tr in p1["tracks"]:
        t = json.loads(json.dumps(tr))
        t["name"] = f"I · {t['name']}"
        for clip in t.get("audioClips", []):
            clip["id"] = f"p1-{clip['id']}"
            clip["assetId"] = f"p1_{clip['assetId']}"
        tracks.append(t)

    for tr in p2["tracks"]:
        t = json.loads(json.dumps(tr))
        t["name"] = f"II · {t['name']}"
        for ev in t.get("events", []):
            ev["tick"] = int(ev["tick"]) + OFFSET_TICK
        for clip in t.get("audioClips", []):
            clip["id"] = f"p2-{clip['id']}"
            clip["assetId"] = f"p2_{clip['assetId']}"
            clip["startTick"] = int(clip["startTick"]) + OFFSET_TICK
        tracks.append(t)

    # 3. Merge automation lanes
    p1_lanes = p1.get("automation") or []
    p2_lanes = p2.get("automation") or []

    # Separate master lanes (merged by address) vs track lanes (kept / shifted)
    master_lanes: dict[tuple[str, str], dict] = {}
    track_lanes: list[dict] = []

    for lane in p1_lanes:
        ln = json.loads(json.dumps(lane))
        if ln["trackId"] == "master":
            key = (ln["device"], ln["address"])
            ln["points"] = [pt for pt in ln["points"] if pt["tick"] < OFFSET_TICK]
            master_lanes[key] = ln
        else:
            ln["id"] = f"p1-{ln['id']}"
            track_lanes.append(ln)

    for lane in p2_lanes:
        ln = json.loads(json.dumps(lane))
        shifted_pts = [{"tick": int(pt["tick"]) + OFFSET_TICK, "value": pt["value"]} for pt in ln["points"]]
        if ln["trackId"] == "master":
            key = (ln["device"], ln["address"])
            if key == ("mixer", "bpm"):
                # Seamless tempo step: 76 BPM for Part I, then jump to 120 BPM at OFFSET_TICK
                pts = [
                    {"tick": 0, "value": bpm_norm(76.0)},
                    {"tick": OFFSET_TICK - 1, "value": bpm_norm(76.0)},
                ] + shifted_pts
                ln["points"] = dedup_points(pts)
                master_lanes[key] = ln
            elif key in master_lanes:
                master_lanes[key]["points"] = dedup_points(master_lanes[key]["points"] + shifted_pts)
            else:
                ln["points"] = dedup_points(shifted_pts)
                master_lanes[key] = ln
        else:
            ln["id"] = f"p2-{ln['id']}"
            ln["points"] = dedup_points(shifted_pts)
            track_lanes.append(ln)

    # Ensure tempo lane exists cleanly
    if ("mixer", "bpm") not in master_lanes:
        master_lanes[("mixer", "bpm")] = {
            "id": "tempo", "trackId": "master", "device": "mixer", "address": "bpm", "label": "BPM",
            "min": 60, "max": 200, "step": 0.01, "scale": "linear", "mode": "read", "interpolation": "linear",
            "points": [{"tick": 0, "value": bpm_norm(76.0)}, {"tick": OFFSET_TICK - 1, "value": bpm_norm(76.0)}, {"tick": OFFSET_TICK, "value": bpm_norm(120.0)}],
        }

    automation = list(master_lanes.values()) + track_lanes

    # 4. Build unified timing & global_events
    end_tick = OFFSET_TICK + int(p2["timing"]["end_tick"])
    t1_us = int(p1["timing"]["default_tempo_us_per_quarter"])
    t2_us = int(p2["timing"]["default_tempo_us_per_quarter"])
    global_events = [
        {"tick": 0, "order": 0, "kind": "meta", "type": 88, "data": [4, 2, 24, 8]},
        {"tick": 0, "order": 1, "kind": "meta", "type": 81, "data": [(t1_us >> 16) & 255, (t1_us >> 8) & 255, t1_us & 255]},
        {"tick": OFFSET_TICK, "order": 2, "kind": "meta", "type": 88, "data": [3, 2, 24, 8]},
        {"tick": OFFSET_TICK, "order": 3, "kind": "meta", "type": 81, "data": [(t2_us >> 16) & 255, (t2_us >> 8) & 255, t2_us & 255]},
    ]

    project = {
        "schema": "shallowgroove-midi-project-v2",
        "title": "《虚实穿行 · Traverse the Reality》5分钟完整版 (I. 入雾 + II. 穿行与众乐)",
        "timing": {
            "ppqn": 480,
            "end_tick": end_tick,
            "default_tempo_us_per_quarter": t1_us,
            "bpm": 76.0,
        },
        "global_events": global_events,
        "audioAssets": assets,
        "tracks": tracks,
        "automation": automation,
    }

    # 5. Merge racks (chains "0".."8" from r1, "9".."21" from r2)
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

    print(f"Wrote TraverseTheReality.json: {len(tracks)} tracks, {len(assets)} audio assets, {len(automation)} automation lanes, end_tick={end_tick}.")


if __name__ == "__main__":
    main()
