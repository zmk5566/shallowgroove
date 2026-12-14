"""Self-describing descriptor channel resolution shared by HexBlocks & Connect.

Supports both:
  1. Explicit self-declared `descriptor["channels"]` (e.g. custom DIY devices
     using channels 128..239 without modifying `channel_catalog.json`), and
  2. Legacy capability-based `descriptor["caps"]` expanded via
     `channel_catalog.json`.

Explicit declarations take precedence over catalog-inferred channels, and
`kind` semantics (`button`, `touch`, `event`) tell bridges to forward edges
immediately without 30 Hz coalescing.
"""
from __future__ import annotations

import math
from typing import Any

CUSTOM_CHANNEL_MIN = 128
CUSTOM_CHANNEL_MAX = 239

TOUCH_CAP_MODALITIES = frozenset({"touch_raw36", "touch_key12"})
IMMEDIATE_CHANNEL_KINDS = frozenset({"button", "touch", "event"})
VALID_CHANNEL_KINDS = frozenset({
    "continuous",
    "axis",
    "trigger",
    "button",
    "touch",
    "event",
    "pitch",
    "state",
})
_RANGE_CAP_MODALITIES = frozenset({"accel", "acceleration", "gyro", "angular_velocity"})


def _finite_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    return None


def _clean_number(value: float) -> int | float:
    # Keep clean integers (e.g. 0, 1) as int to match existing test expectations.
    if value.is_integer():
        return int(value)
    return value


def normalize_channel_entry(raw: Any) -> dict[str, Any] | None:
    """Validate and normalize a single descriptor channel entry."""
    if not isinstance(raw, dict):
        return None
    ch_id = raw.get("id")
    if isinstance(ch_id, bool) or not isinstance(ch_id, int) or not 0 <= ch_id <= 255:
        return None

    label_raw = raw.get("label")
    label = str(label_raw).strip()[:80] if label_raw is not None else ""
    if not label:
        label = f"ch{ch_id}"

    entry: dict[str, Any] = {"id": ch_id, "label": label}

    lo = _finite_float(raw.get("min"))
    hi = _finite_float(raw.get("max"))
    if lo is not None and hi is not None:
        if lo <= hi:
            entry["min"] = _clean_number(lo)
            entry["max"] = _clean_number(hi)
    else:
        if lo is not None:
            entry["min"] = _clean_number(lo)
        if hi is not None:
            entry["max"] = _clean_number(hi)

    kind_raw = raw.get("kind")
    if isinstance(kind_raw, str):
        kind = kind_raw.strip().lower()[:32]
        if kind in VALID_CHANNEL_KINDS:
            entry["kind"] = kind

    unit_raw = raw.get("unit")
    if isinstance(unit_raw, str):
        unit = unit_raw.strip()[:24]
        if unit:
            entry["unit"] = unit

    context_raw = raw.get("context")
    if isinstance(context_raw, str):
        context = context_raw.strip()[:2000]
        if context:
            entry["context"] = context

    midi_pitch = raw.get("midiPitch")
    if not isinstance(midi_pitch, bool) and isinstance(midi_pitch, int) and 0 <= midi_pitch <= 127:
        entry["midiPitch"] = midi_pitch

    if raw.get("derived") is True:
        entry["derived"] = True

    if raw.get("immediate") is True:
        entry["immediate"] = True

    return entry


def resolve_descriptor_channels(
    descriptor: dict[str, Any] | None,
    catalog: dict[str, Any] | None = None,
    *,
    extra_channels: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Resolve the canonical list of channels for a module descriptor.

    Priority order:
      1. Explicit `descriptor["channels"]` entries (self-describing modules)
      2. Catalog expansion of `descriptor["caps"]` (fills non-overlapping IDs)
      3. `extra_channels` (e.g. Connect-local derived channels such as HEX25)
    """
    if not isinstance(descriptor, dict):
        return []

    by_id: dict[int, dict[str, Any]] = {}
    explicit_ids: set[int] = set()

    # 1. Explicit self-declared channels
    raw_channels = descriptor.get("channels")
    if isinstance(raw_channels, list):
        for raw in raw_channels[:256]:
            norm = normalize_channel_entry(raw)
            if norm is not None:
                by_id[norm["id"]] = norm
                explicit_ids.add(norm["id"])

    # 2. Legacy catalog-based capability expansion
    if isinstance(catalog, dict):
        sensor_caps = catalog.get("sensor_capabilities") or {}
        cat_channels = catalog.get("channels") or {}
        for cap in descriptor.get("caps") or []:
            if not isinstance(cap, dict) or cap.get("t") != "sensor":
                continue
            modality = cap.get("m")
            keys = sensor_caps.get(modality, [])
            for key in keys:
                cat_entry = cat_channels.get(key)
                if not isinstance(cat_entry, dict):
                    continue
                ch_id = cat_entry.get("id")
                if isinstance(ch_id, bool) or not isinstance(ch_id, int) or not 0 <= ch_id <= 255:
                    continue
                if ch_id in explicit_ids:
                    continue
                ch: dict[str, Any] = {
                    "id": ch_id,
                    "label": str(cat_entry.get("label") or key.lower())[:80],
                }
                # Derived IMU channels have different units; do not invent their bounds.
                if len(keys) == 1 or modality in _RANGE_CAP_MODALITIES:
                    rn = _finite_float(cap.get("rn"))
                    rx = _finite_float(cap.get("rx"))
                    if rn is not None:
                        ch["min"] = _clean_number(rn)
                    if rx is not None:
                        ch["max"] = _clean_number(rx)
                if modality in TOUCH_CAP_MODALITIES:
                    ch["min"] = 0
                    ch["max"] = 1
                by_id[ch_id] = ch

    # 3. Extra host/connector derived channels
    if extra_channels:
        for raw in extra_channels:
            norm = normalize_channel_entry(raw)
            if norm is not None:
                by_id[norm["id"]] = norm

    return sorted(by_id.values(), key=lambda ch: not ch.get("derived", False))


def enrich_descriptor(
    descriptor: dict[str, Any],
    catalog: dict[str, Any] | None = None,
    *,
    extra_channels: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return a shallow copy of `descriptor` with resolved `channels`."""
    enriched = dict(descriptor)
    enriched["channels"] = resolve_descriptor_channels(
        descriptor, catalog, extra_channels=extra_channels
    )
    return enriched


def channel_is_immediate(descriptor: dict[str, Any] | None, channel_id: int) -> bool:
    """Return True if updates on `channel_id` must bypass 30 Hz coalescing."""
    if not isinstance(descriptor, dict):
        return False
    for cap in descriptor.get("caps") or []:
        if isinstance(cap, dict) and cap.get("t") == "sensor" and cap.get("m") in TOUCH_CAP_MODALITIES:
            return True
    for ch in descriptor.get("channels") or []:
        if not isinstance(ch, dict) or ch.get("id") != channel_id:
            continue
        if ch.get("immediate") is True:
            return True
        if ch.get("kind") in IMMEDIATE_CHANNEL_KINDS:
            return True
        if isinstance(ch.get("midiPitch"), int):
            return True
        return False
    return False


def descriptor_channel_ids(
    descriptor: dict[str, Any] | None,
    catalog: dict[str, Any] | None = None,
) -> set[int]:
    """Return all channel IDs declared or implied by `descriptor`."""
    return {ch["id"] for ch in resolve_descriptor_channels(descriptor, catalog)}


def descriptor_channel_label(
    descriptor: dict[str, Any] | None,
    channel_id: int,
    catalog: dict[str, Any] | None = None,
) -> str | None:
    """Resolve the human-readable label/field name for a channel ID."""
    for ch in resolve_descriptor_channels(descriptor, catalog):
        if ch["id"] == channel_id:
            return ch["label"]
    return None
