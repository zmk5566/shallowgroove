#!/usr/bin/env python3
"""External self-describing Joystick / Gamepad bridge for HexBlocks & ShallowGroove.

Demonstrates how any third-party PC input device plugs into the unified
HexBlocks ecosystem using the self-describing `$D` channel schema (`128..239`).

Modes:
  1. Unified ingress (default — feeds BOTH ShallowGroove AND HexBlocks via Connect):
       hexblocks_connect/.venv/bin/python hexblocks/tools/external_joystick_bridge.py --demo
       hexblocks_connect/.venv/bin/python hexblocks/tools/external_joystick_bridge.py --usb

  2. Direct to ShallowGroove `/hexblocks/ws` (standalone connector, no Connect needed):
       hexblocks_connect/.venv/bin/python hexblocks/tools/external_joystick_bridge.py \
         --target shallowgroove --url ws://127.0.0.1:5198/hexblocks/ws --demo

  3. Direct to HexBlocks `serial_bridge.py` (`ws://127.0.0.1:8765`):
       hexblocks_connect/.venv/bin/python hexblocks/tools/external_joystick_bridge.py \
         --target hexblocks --url ws://127.0.0.1:8765 --demo

For real USB gamepads (`--usb`), install pygame: `pip install pygame`.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
import time
from typing import Any

from aiohttp import ClientSession, ClientTimeout, WSMsgType

DEFAULT_URLS = {
    "connect": "ws://127.0.0.1:8766/api/ingress",
    "shallowgroove": "ws://127.0.0.1:5198/hexblocks/ws",
    "hexblocks": "ws://127.0.0.1:8765",
}


def deterministic_uid(seed: str) -> str:
    """Stable 8-hex-character UID derived from a user-chosen device ID."""
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8].upper()


def build_joystick_descriptor(device_id: str, name: str) -> dict[str, Any]:
    """Self-describing HexBlocks descriptor (no channel_catalog.json edits needed)."""
    return {
        "id": device_id,
        "name": name,
        "cat": "input_control",
        "color": "#98AF6F",
        "ver": "1.0",
        "channels": [
            {
                "id": 128,
                "label": "Left X",
                "min": -1,
                "max": 1,
                "kind": "axis",
                "unit": "norm",
                "context": "Spring-centered horizontal stick axis (-1 left .. 0 center .. +1 right). Returns to 0 on release; suited for pitch bend, pan, or momentary filter sweeps.",
            },
            {
                "id": 129,
                "label": "Left Y",
                "min": -1,
                "max": 1,
                "kind": "axis",
                "unit": "norm",
                "context": "Spring-centered vertical stick axis (-1 down .. 0 center .. +1 up). Returns to 0 on release.",
            },
            {
                "id": 130,
                "label": "Trigger R",
                "min": 0,
                "max": 1,
                "kind": "trigger",
                "unit": "norm",
                "context": "Unipolar analog trigger (0 released .. 1 fully pressed). Suited for continuous modulation depth, send level, or filter cutoff.",
            },
            {
                "id": 131,
                "label": "Btn A",
                "min": 0,
                "max": 1,
                "kind": "button",
                "context": "Momentary action button (1 while held, 0 on release). Forwarded immediately without 30 Hz coalescing.",
            },
            {
                "id": 132,
                "label": "Btn B",
                "min": 0,
                "max": 1,
                "kind": "button",
                "context": "Secondary momentary button (1 while held, 0 on release). Forwarded immediately.",
            },
        ],
    }


def _apply_deadzone(value: float, deadzone: float) -> float:
    if abs(value) < deadzone:
        return 0.0
    sign = 1.0 if value > 0 else -1.0
    return sign * min(1.0, (abs(value) - deadzone) / max(1e-6, 1.0 - deadzone))


class DemoJoystickReader:
    """Zero-hardware animated joystick source for end-to-end testing."""

    def __init__(self) -> None:
        self._t0 = time.monotonic()

    def sample(self) -> dict[int, float]:
        t = time.monotonic() - self._t0
        lx = round(math.sin(t * 1.4), 4)
        ly = round(math.cos(t * 0.9), 4)
        trig = round(0.5 + 0.5 * math.sin(t * 0.7 - 1.57), 4)
        btn_a = 1.0 if (t % 2.4) < 0.25 else 0.0
        btn_b = 1.0 if ((t + 1.2) % 3.6) < 0.25 else 0.0
        return {128: lx, 129: ly, 130: trig, 131: btn_a, 132: btn_b}

    def close(self) -> None:
        pass


class PygameJoystickReader:
    """Real USB HID / Bluetooth gamepad reader backed by `pygame`."""

    def __init__(self, index: int = 0, deadzone: float = 0.08) -> None:
        try:
            import pygame
        except ImportError as exc:
            raise RuntimeError(
                "Real USB gamepad mode requires pygame (`pip install pygame`), "
                "or run with `--demo` for hardware-free testing."
            ) from exc
        self._pygame = pygame
        pygame.init()
        pygame.joystick.init()
        count = pygame.joystick.get_count()
        if count == 0 or index >= count:
            raise RuntimeError(f"No USB joystick found at index {index} (detected: {count})")
        self._joy = pygame.joystick.Joystick(index)
        self._joy.init()
        self.name = self._joy.get_name() or f"USB Joystick #{index}"
        self._deadzone = deadzone

    def sample(self) -> dict[int, float]:
        self._pygame.event.pump()
        num_axes = self._joy.get_numaxes()
        num_buttons = self._joy.get_numbuttons()
        lx = _apply_deadzone(self._joy.get_axis(0), self._deadzone) if num_axes > 0 else 0.0
        # Invert Y so pushing stick upward yields +1.0
        ly = _apply_deadzone(-self._joy.get_axis(1), self._deadzone) if num_axes > 1 else 0.0
        if num_axes > 5:
            trig = max(0.0, min(1.0, (self._joy.get_axis(5) + 1.0) * 0.5))
        elif num_axes > 2:
            trig = max(0.0, min(1.0, (self._joy.get_axis(2) + 1.0) * 0.5))
        else:
            trig = 0.0
        btn_a = 1.0 if (num_buttons > 0 and self._joy.get_button(0)) else 0.0
        btn_b = 1.0 if (num_buttons > 1 and self._joy.get_button(1)) else 0.0
        return {
            128: round(lx, 4),
            129: round(ly, 4),
            130: round(trig, 4),
            131: btn_a,
            132: btn_b,
        }

    def close(self) -> None:
        try:
            self._joy.quit()
            self._pygame.joystick.quit()
            self._pygame.quit()
        except Exception:
            pass


async def _send_event(ws, target: str, source_id: str, event: dict[str, Any]) -> None:
    if target == "connect":
        await ws.send_json({"type": "event", "event": event})
    elif target == "shallowgroove":
        await ws.send_json({"type": "event", "event": event})
    elif target == "hexblocks":
        await ws.send_json({"action": "external_event", "source_id": source_id, "event": event})


async def run_bridge(args: argparse.Namespace) -> None:
    reader: DemoJoystickReader | PygameJoystickReader
    if args.usb:
        reader = PygameJoystickReader(index=args.joystick_index, deadzone=args.deadzone)
        name = args.name or reader.name
    else:
        reader = DemoJoystickReader()
        name = args.name or "Demo Joystick"

    source_id = args.source_id
    uid = (args.uid or deterministic_uid(f"joystick:{source_id}")).upper()
    url = args.url or DEFAULT_URLS[args.target]
    token = args.token or os.environ.get("SHALLOWGROOVE_HEXBLOCKS_TOKEN", "")
    descriptor = build_joystick_descriptor(source_id, name)

    print(f"[joystick] target={args.target} url={url} uid={uid} name={name!r}")
    interval = 1.0 / max(5.0, min(120.0, args.rate))

    try:
        async with ClientSession(timeout=ClientTimeout(total=None, sock_connect=5)) as session:
            while True:
                try:
                    async with session.ws_connect(url, heartbeat=10) as ws:
                        # 1. Handshake per target
                        if args.target == "connect":
                            await ws.send_json({"type": "register", "source_id": source_id, "label": name})
                            welcome = await asyncio.wait_for(ws.receive_json(), 5)
                            print(f"[joystick] connected to Connect ingress: {welcome}")
                        elif args.target == "shallowgroove":
                            await ws.send_json({
                                "type": "auth",
                                "role": "connector",
                                "id": f"joystick-{source_id}",
                                "label": name,
                                "token": token,
                            })
                            first = await asyncio.wait_for(ws.receive_json(), 5)
                            if first.get("type") != "welcome":
                                raise RuntimeError(f"ShallowGroove rejected auth: {first}")
                            await ws.send_json({"type": "transport", "connected": True, "kind": "external", "label": name})
                            print("[joystick] connected directly to ShallowGroove")
                        elif args.target == "hexblocks":
                            await ws.send_json({"action": "external_register", "source_id": source_id, "label": name})
                            print("[joystick] connected directly to HexBlocks serial_bridge")

                        # 2. Announce module + self-describing channels
                        await _send_event(ws, args.target, source_id, {
                            "type": "hello",
                            "uid": uid,
                            "id": source_id,
                            "parent_uid": None,
                            "parent_is_hub": False,
                            "parent_remote": True,
                            "parent_face": 0,
                        })
                        await _send_event(ws, args.target, source_id, {
                            "type": "descriptor",
                            "uid": uid,
                            "data": descriptor,
                        })

                        last_sent: dict[int, float] = {}

                        async def drain_rx() -> None:
                            async for msg in ws:
                                if msg.type != WSMsgType.TEXT:
                                    continue
                                try:
                                    payload = json.loads(msg.data)
                                except json.JSONDecodeError:
                                    continue
                                if payload.get("type") == "subscribe" and str(payload.get("uid", "")).upper() == uid:
                                    ch = payload.get("channel")
                                    if isinstance(ch, int) and ch in last_sent:
                                        await _send_event(ws, args.target, source_id, {
                                            "type": "sensor",
                                            "uid": uid,
                                            "channel_id": ch,
                                            "value": last_sent[ch],
                                        })

                        rx_task = asyncio.create_task(drain_rx())
                        try:
                            while not ws.closed and not rx_task.done():
                                sample = reader.sample()
                                for ch_id, val in sample.items():
                                    prev = last_sent.get(ch_id)
                                    threshold = 0.0 if ch_id in (131, 132) else 0.004
                                    if prev is None or abs(val - prev) > threshold:
                                        last_sent[ch_id] = val
                                        await _send_event(ws, args.target, source_id, {
                                            "type": "sensor",
                                            "uid": uid,
                                            "channel_id": ch_id,
                                            "value": val,
                                        })
                                await asyncio.sleep(interval)
                        finally:
                            rx_task.cancel()
                            await asyncio.gather(rx_task, return_exceptions=True)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    print(f"[joystick] disconnected ({type(exc).__name__}: {exc}); retrying in 2s...")
                    await asyncio.sleep(2.0)
    finally:
        reader.close()


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Self-describing Joystick bridge for HexBlocks & ShallowGroove")
    ap.add_argument("--target", choices=("connect", "shallowgroove", "hexblocks"), default="connect",
                    help="Where to push events (default: connect unified ingress)")
    ap.add_argument("--url", default="", help="Override WebSocket destination URL")
    ap.add_argument("--source-id", default="usb-joystick", help="Stable source ID")
    ap.add_argument("--uid", default="", help="Optional explicit 8-hex UID")
    ap.add_argument("--name", default="", help="Human-readable device name")
    ap.add_argument("--token", default="", help="Optional pairing token for remote ShallowGroove")
    ap.add_argument("--usb", action="store_true", help="Read a physical USB joystick via pygame")
    ap.add_argument("--demo", action="store_true", help="Run animated demo joystick without hardware (default when --usb is omitted)")
    ap.add_argument("--joystick-index", type=int, default=0, help="USB joystick index (with --usb)")
    ap.add_argument("--deadzone", type=float, default=0.08, help="Stick deadzone radius (0..0.5)")
    ap.add_argument("--rate", type=float, default=30.0, help="Polling rate in Hz (default: 30)")
    return ap.parse_args()


if __name__ == "__main__":
    try:
        asyncio.run(run_bridge(parse_args()))
    except KeyboardInterrupt:
        print("\n[joystick] stopped.")
