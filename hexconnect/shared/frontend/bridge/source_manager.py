"""Multi-source transport pool shared by HexBlocks bridge and Hexblocks Connect.

Manages multiple concurrent input sources (multiple BLE peripherals, optional
USB serial ports, simulator sources, and external software ingress sources)
with:
  - Serialized BLE open handshakes (prevents macOS CoreBluetooth / WinRT races)
  - Independent async read tasks per source
  - `uid -> source_id` routing for downstream commands ($TE, $Q, $A)
  - Per-source disconnect isolation (unplugs only the disconnected source's UIDs)
"""
from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

MAX_BLE_SOURCES = 6


@dataclass
class ManagedSource:
    source_id: str
    kind: str  # "ble" | "serial" | "external" | "sim"
    label: str
    address: str = ""
    connected: bool = False
    transport: Any = None
    task: asyncio.Task | None = None
    write_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    uids: set[str] = field(default_factory=set)
    write_callback: Callable[[str], Awaitable[None]] | None = None
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.source_id,
            "kind": self.kind,
            "label": self.label,
            "address": self.address,
            "connected": self.connected,
            "moduleCount": len(self.uids),
            "uids": sorted(self.uids),
        }


class SourceManager:
    """Concurrent multi-device source pool with per-UID routing and isolation."""

    def __init__(
        self,
        *,
        on_event: Callable[[dict[str, Any], str], Awaitable[None]],
        on_sources_changed: Callable[[], Awaitable[None]] | None = None,
        on_note: Callable[[str], None] | None = None,
        on_log_line: Callable[[str, str], Awaitable[None]] | None = None,
        protocol_parser: Callable[[str], dict[str, Any] | None] | None = None,
        max_ble: int = MAX_BLE_SOURCES,
        discovery_commands: tuple[str, ...] = ("$Q,TOPO", "$Q,STATUS"),
    ) -> None:
        self._on_event = on_event
        self._on_sources_changed = on_sources_changed
        self._on_note = on_note or (lambda _msg: None)
        self._on_log_line = on_log_line
        self._parse_line = protocol_parser
        self.max_ble = max_ble
        self.discovery_commands = discovery_commands

        self.sources: dict[str, ManagedSource] = {}
        self.uid_to_source: dict[str, str] = {}
        self._connect_lock = asyncio.Lock()

    def connected_sources(self) -> list[ManagedSource]:
        return [s for s in self.sources.values() if s.connected]

    def summary_transport(self) -> dict[str, Any]:
        """Backward-compatible aggregate transport summary for single-field consumers."""
        active = self.connected_sources()
        if not active:
            return {"connected": False, "kind": "", "label": ""}
        if len(active) == 1:
            s = active[0]
            return {"connected": True, "kind": s.kind, "label": s.label}
        kinds = {s.kind for s in active}
        kind = next(iter(kinds)) if len(kinds) == 1 else "multi"
        preview = ", ".join(s.label for s in active[:3])
        if len(active) > 3:
            preview += f" +{len(active) - 3}"
        return {
            "connected": True,
            "kind": kind,
            "label": f"{len(active)} devices ({preview})",
        }

    def snapshot(self) -> list[dict[str, Any]]:
        return [s.to_dict() for s in self.sources.values()]

    def register_uid(self, uid: str, source_id: str) -> None:
        uid = uid.upper()
        prev_source_id = self.uid_to_source.get(uid)
        if prev_source_id and prev_source_id != source_id:
            prev = self.sources.get(prev_source_id)
            if prev is not None:
                prev.uids.discard(uid)
        self.uid_to_source[uid] = source_id
        src = self.sources.get(source_id)
        if src is not None:
            src.uids.add(uid)

    def unregister_uid(self, uid: str) -> None:
        uid = uid.upper()
        owner = self.uid_to_source.pop(uid, None)
        if owner is not None:
            src = self.sources.get(owner)
            if src is not None:
                src.uids.discard(uid)

    def source_for_uid(self, uid: str) -> ManagedSource | None:
        owner = self.uid_to_source.get(uid.upper())
        return self.sources.get(owner) if owner else None

    async def _notify_changed(self) -> None:
        if self._on_sources_changed is not None:
            await self._on_sources_changed()

    async def _unplug_source_uids(self, source: ManagedSource) -> None:
        owned = [
            uid for uid in list(source.uids)
            if self.uid_to_source.get(uid) == source.source_id
        ]
        source.uids.clear()
        for uid in owned:
            self.uid_to_source.pop(uid, None)
            await self._on_event({"type": "unplug", "uid": uid}, source.source_id)

    async def write_to_source(self, source_id: str, line: str) -> bool:
        src = self.sources.get(source_id)
        if src is None or not src.connected:
            return False
        async with src.write_lock:
            if src.write_callback is not None:
                await src.write_callback(line)
                return True
            if src.transport is not None and getattr(src.transport, "is_open", False):
                await src.transport.write((line.rstrip("\n") + "\n").encode())
                return True
        return False

    async def write_to_uid(self, uid: str, line: str) -> bool:
        src = self.source_for_uid(uid)
        if src is None:
            return False
        return await self.write_to_source(src.source_id, line)

    async def broadcast_line(
        self,
        line: str,
        *,
        kinds: set[str] | None = None,
    ) -> int:
        sent = 0
        for src in list(self.sources.values()):
            if not src.connected:
                continue
            if kinds is not None and src.kind not in kinds:
                continue
            try:
                if await self.write_to_source(src.source_id, line):
                    sent += 1
            except Exception as exc:
                self._on_note(f"Write error on {src.label}: {type(exc).__name__}")
        return sent

    async def add_transport_source(
        self,
        source_id: str,
        kind: str,
        label: str,
        address: str,
        transport: Any,
        *,
        discovery_commands: tuple[str, ...] | None = None,
    ) -> ManagedSource:
        """Open (if needed) and register a line-protocol transport source."""
        if self._parse_line is None:
            raise RuntimeError("SourceManager requires protocol_parser for transport sources")

        # Serialize open() handshakes so BLE stacks (CoreBluetooth/WinRT) never race.
        async with self._connect_lock:
            if source_id in self.sources:
                await self.remove_source(source_id)

            if kind == "ble":
                active_ble = sum(
                    1 for s in self.sources.values()
                    if s.kind == "ble" and s.connected
                )
                if active_ble >= self.max_ble:
                    raise RuntimeError(
                        f"Maximum concurrent BLE connections reached ({self.max_ble})"
                    )

            if not getattr(transport, "is_open", False):
                opened = await transport.open()
                if not opened:
                    with contextlib.suppress(Exception):
                        await transport.close()
                    err = getattr(transport, "last_error", None) or "Could not connect hardware"
                    raise RuntimeError(str(err))

            src = ManagedSource(
                source_id=source_id,
                kind=kind,
                label=label or getattr(transport, "label", "") or address or source_id,
                address=address,
                connected=True,
                transport=transport,
            )
            self.sources[source_id] = src
            cmds = self.discovery_commands if discovery_commands is None else discovery_commands

        self._on_note(f"Connected {kind}: {src.label}")
        await self._notify_changed()
        if self.sources.get(source_id) is src and src.connected:
            src.task = asyncio.create_task(self._read_loop(src, cmds))
        return src

    async def _read_loop(
        self,
        src: ManagedSource,
        discovery_commands: tuple[str, ...],
    ) -> None:
        try:
            for cmd in discovery_commands:
                await self.write_to_source(src.source_id, cmd)
            while src.transport is not None and getattr(src.transport, "is_open", False):
                line = await src.transport.read_line()
                if line is None:
                    break
                if not line:
                    continue
                if not line.startswith("$"):
                    if self._on_log_line is not None:
                        text = line.rstrip()
                        if text:
                            await self._on_log_line(src.source_id, text)
                    continue
                event = self._parse_line(line)
                if event:
                    uid = event.get("uid")
                    if uid and event.get("type") not in ("unplug", "detach_pending"):
                        self.register_uid(uid, src.source_id)
                    await self._on_event(event, src.source_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            src.last_error = f"{type(exc).__name__}: {exc}"
            self._on_note(f"Read error ({src.label}): {type(exc).__name__}")
        finally:
            await self._cleanup_source(src, cancel_task=False)

    async def add_virtual_source(
        self,
        source_id: str,
        kind: str,
        label: str,
        address: str = "",
        *,
        task_factory: Callable[[ManagedSource], Awaitable[None]] | None = None,
        write_callback: Callable[[str], Awaitable[None]] | None = None,
    ) -> ManagedSource:
        """Register a non-transport source (simulator or external ingress)."""
        if source_id in self.sources:
            await self.remove_source(source_id)

        src = ManagedSource(
            source_id=source_id,
            kind=kind,
            label=label or source_id,
            address=address,
            connected=True,
            write_callback=write_callback,
        )
        self.sources[source_id] = src
        if task_factory is not None:
            async def _runner() -> None:
                try:
                    await task_factory(src)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    src.last_error = f"{type(exc).__name__}: {exc}"
                    self._on_note(f"Source error ({src.label}): {type(exc).__name__}")
                finally:
                    await self._cleanup_source(src, cancel_task=False)

            src.task = asyncio.create_task(_runner())

        self._on_note(f"Source attached ({kind}): {src.label}")
        await self._notify_changed()
        return src

    async def ingest_event(self, source_id: str, event: dict[str, Any]) -> None:
        """Feed a canonical event from a virtual/external source into the pool."""
        src = self.sources.get(source_id)
        if src is None or not src.connected:
            return
        uid = event.get("uid")
        if uid:
            if event.get("type") in ("unplug", "detach_pending"):
                self.unregister_uid(uid)
            else:
                self.register_uid(uid, source_id)
        await self._on_event(event, source_id)

    async def _cleanup_source(self, src: ManagedSource, *, cancel_task: bool) -> None:
        if cancel_task and src.task is not None and not src.task.done():
            src.task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await src.task
        src.task = None

        already_removed = self.sources.get(src.source_id) is not src
        if not already_removed:
            self.sources.pop(src.source_id, None)

        was_connected = src.connected
        src.connected = False

        if src.transport is not None:
            transport = src.transport
            src.transport = None
            with contextlib.suppress(Exception):
                await transport.close()

        if was_connected or src.uids:
            await self._unplug_source_uids(src)
            self._on_note(f"Disconnected ({src.kind}): {src.label}")
            await self._notify_changed()

    async def remove_source(self, source_id: str) -> bool:
        src = self.sources.get(source_id)
        if src is None:
            return False
        await self._cleanup_source(src, cancel_task=True)
        return True

    async def remove_all(self) -> None:
        for sid in list(self.sources.keys()):
            await self.remove_source(sid)
