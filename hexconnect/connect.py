"""Hexblocks Connect: Multi-BLE + external ingress to ShallowGroove & unified events.
No ECA authoring, program upload, clear or run commands are supported.
"""
import argparse
import asyncio
import contextlib
import importlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import sys
import time
from urllib.parse import urlsplit
from aiohttp import web, ClientSession, ClientTimeout, WSMsgType

ROOT = Path(__file__).resolve().parent
LOOPBACK_PEERS = {'127.0.0.1', '::1', '::ffff:127.0.0.1'}
VALID_EVENTS = frozenset({
    'hello', 'descriptor', 'module_info', 'sensor', 'topology',
    'face_swap', 'unplug', 'detach_pending', 'command_ack',
})


def default_hexblocks_source():
    """Prefer vendored `hexconnect/shared/frontend/bridge`, then sibling checkouts."""
    vendored = ROOT / 'shared/frontend/bridge'
    if vendored.is_dir():
        return str(vendored)
    for base in (ROOT.parent, ROOT.parent.parent):
        for sibling in ('hexblocks', 'Hexblocks'):
            cand = base / sibling / 'frontend/bridge'
            if cand.is_dir():
                return str(cand)
    return str(vendored)


def shared_protocol(source):
    source = Path(source).resolve()
    required = ('transport.py', 'serial_io.py', 'wb_protocol.py', 'wb_descriptor.py', 'source_manager.py')
    if not all((source / f).is_file() for f in required):
        raise RuntimeError(f'Hexblocks shared bridge modules missing: {source}; use --hexblocks-source')
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))
    return tuple(
        importlib.import_module(m)
        for m in ('transport', 'wb_protocol', 'wb_descriptor', 'source_manager')
    )


def validate_destination(url):
    p = urlsplit(url)
    if p.scheme not in ('ws', 'wss') or not p.hostname or p.username or p.password or p.query or p.fragment or p.path != '/hexblocks/ws':
        raise ValueError('Use ws://HOST:PORT/hexblocks/ws (or wss), without credentials in the URL')
    return url


def local_destination(url):
    return urlsplit(url).hostname in ('localhost', '127.0.0.1', '::1')


def _safe_source_slug(value: str, fallback: str) -> str:
    cleaned = re.sub(r'[^\w.-]+', '-', str(value or '').strip())[:64].strip('-')
    return cleaned or fallback


# Connector-local virtual channels; never sent as hardware channel IDs.
HEX25_POSITION = 240
HEX25_TOUCHING = 241
HEX25_PITCH = 242
# isolation-v2 PCB E1..E12 clockwise, zero-based MPR121 raw index + 48.
HEX25_OUTER_CHANNELS = (61, 63, 65, 66, 68, 70, 49, 51, 53, 54, 56, 58)
HEX25_INNER_CHANNELS = (60, 62, 64, 67, 69, 71, 48, 50, 52, 55, 57, 59)
HEX25_PITCHES = {
    channel: base + (6 - position) % 12
    for ring, base in ((HEX25_OUTER_CHANNELS, 60), (HEX25_INNER_CHANNELS, 72))
    for position, channel in enumerate(ring)
}
HEX25_CONTEXT = (
    'HEX25 外圈位置旋钮：顶部 E1 起，顺时针 12 档；E1=0，E12=1，回 E1 跳回 0；松手保持，首次触摸前无位置值。多点按最后新按下的外圈触点，松开后回到仍按住的最近触点；内圈与 MODE 不参与，不测压力。 / outer-ring absolute position. Derived, not a physical encoder or pressure. '
    'isolation-v2 layout: E1 at the top, clockwise E1..E12; source channels '
    '61,63,65,66,68,70,49,51,53,54,56,58. value=(pad-1)/11, 12 discrete steps, normalized 0..1. '
    'E12=1 -> E1=0 (jump, not relative accumulation). Release holds last value; '
    'no position sample before first touch. Most recently pressed outer pad wins; '
    'if it releases while another is held, use the most recently pressed remaining pad. '
    'Inner pads and MODE do not change position. No smoothing here. '
    'Channel 241 is touching (0/1); channel 43 is hardware ready. On hardware fault, touching becomes 0.'
)


def hex25_channels():
    return [
        {
            'id': HEX25_POSITION,
            'label': 'HEX25 外圈位置旋钮 / Outer position',
            'min': 0,
            'max': 1,
            'derived': True,
            'context': HEX25_CONTEXT,
        },
        {
            'id': HEX25_TOUCHING,
            'label': 'HEX25 外圈触摸 / Outer touching',
            'min': 0,
            'max': 1,
            'derived': True,
            'context': 'HEX25 derived outer-ring contact: 1=one or more outer pads held, 0=none or hardware not ready. Not pressure. Position is channel 240 and remains held after release.',
        },
        {
            'id': HEX25_PITCH,
            'label': 'HEX25 MIDI pitch',
            'min': 60,
            'max': 83,
            'derived': True,
            'context': 'Spiral MIDI note number. Bottom C4 (60) outside, C5 (72) inside, rising counterclockwise. Last held pad wins; release holds the last pitch. MODE excluded.',
        },
    ]


class Hex25Position:
    def __init__(self):
        self.pressed = []
        self.pitch_keys = []
        self.pitch = None
        self.position = None
        self.touching = 0

    def update(self, channel, value):
        old_pitch = self.pitch
        if channel == 43 and value == 0:
            self.pitch_keys.clear()
        elif channel in HEX25_PITCHES:
            if value == 1 and channel not in self.pitch_keys:
                self.pitch_keys.append(channel)
            elif value == 0 and channel in self.pitch_keys:
                self.pitch_keys.remove(channel)
        if self.pitch_keys:
            self.pitch = HEX25_PITCHES[self.pitch_keys[-1]]
        previous = self.position, self.touching
        if channel == 43 and value == 0:
            self.pressed.clear()
        elif channel in HEX25_OUTER_CHANNELS and value in (0, 1):
            if value == 1 and channel not in self.pressed:
                self.pressed.append(channel)
            elif value == 0 and channel in self.pressed:
                self.pressed.remove(channel)
        if self.pressed:
            self.position = HEX25_OUTER_CHANNELS.index(self.pressed[-1]) / 11
        self.touching = int(bool(self.pressed))
        return [
            (ch, value)
            for ch, value, old in (
                (HEX25_PITCH, self.pitch, old_pitch),
                (HEX25_POSITION, self.position, previous[0]),
                (HEX25_TOUCHING, self.touching, previous[1]),
            )
            if value is not None and value != old
        ]


class Connect:
    def __init__(self, args):
        self.args = args
        (
            self.transport_api,
            self.protocol,
            self.descriptor_api,
            self.source_api,
        ) = shared_protocol(args.hexblocks_source)
        self.catalog = json.loads(
            (Path(args.hexblocks_source).resolve().parent / 'channel_catalog.json').read_text()
        )
        self.destination = validate_destination(args.server) if args.server else ''
        self.token = os.environ.get('SHALLOWGROOVE_HEXBLOCKS_TOKEN', '')
        self.csrf = secrets.token_hex(24)
        self.transport = None
        self.source_task = None
        self.peer = None
        self.network_connected = False
        self.source = {'connected': False, 'kind': '', 'label': ''}
        self.modules = {}
        self.events = {}
        self.samples = {}
        self.hex25 = {}
        self.log = []
        self.lock = asyncio.Lock()
        self.write_lock = asyncio.Lock()
        self.wake = asyncio.Event()
        self.sim_value = .5
        self.scanned = []
        self.tasks = []
        self.event_subscribers = set()
        self.ingress_sockets = {}
        self.manager = self.source_api.SourceManager(
            on_event=self._on_source_event,
            on_sources_changed=self._on_sources_changed,
            on_note=self.note,
            protocol_parser=self.protocol.parse_line,
            discovery_commands=('$Q,TOPO', '$Q,STATUS'),
        )

    def note(self, message):
        # Never log credentials or a URL query string.
        self.log.append({'time': time.strftime('%H:%M:%S'), 'text': str(message)[:240]})
        self.log = self.log[-60:]

    def _sync_source_summary(self):
        summary = self.manager.summary_transport()
        if summary['connected'] or not (self.transport and getattr(self.transport, 'is_open', False)):
            self.source = summary

    def _snapshot_payload(self):
        return {
            'type': 'snapshot',
            'transport': self.source,
            'sources': self.manager.snapshot(),
            'modules': list(self.modules.values()),
            'events': list(self.events.values()),
        }

    def state(self):
        port = getattr(self.args, 'port', 8766) or 8766
        return {
            'server': self.destination,
            'paired': bool(self.token) or local_destination(self.destination),
            'networkConnected': self.network_connected,
            'connectorId': self.args.id,
            'transport': self.source,
            'sources': self.manager.snapshot(),
            'modules': list(self.modules.values()),
            'devices': self.scanned,
            'log': self.log,
            'simValue': self.sim_value,
            'ingressUrl': f'ws://127.0.0.1:{port}/api/ingress',
            'eventsUrl': f'ws://127.0.0.1:{port}/api/events',
            'subscriberCount': len(self.event_subscribers),
        }

    async def _broadcast_egress(self, message):
        if not self.event_subscribers:
            return
        dead = []
        for ws in list(self.event_subscribers):
            if ws.closed:
                dead.append(ws)
                continue
            try:
                await asyncio.wait_for(ws.send_json(message), 1.5)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.event_subscribers.discard(ws)

    async def send(self, message):
        if self.peer and not self.peer.closed:
            try:
                await asyncio.wait_for(self.peer.send_json(message), 2)
            except Exception:
                self.network_connected = False
                with contextlib.suppress(Exception):
                    await self.peer.close()

    async def _emit_downstream(self, message):
        if self.network_connected:
            await self.send(message)
        await self._broadcast_egress(message)

    async def _on_sources_changed(self):
        self._sync_source_summary()
        payload = {'type': 'transport', **self.source, 'sources': self.manager.snapshot()}
        await self._emit_downstream(payload)

    async def _on_source_event(self, event, source_id):
        await self.event(event, source_id=source_id)

    async def write(self, line):
        # Route UID-addressed commands ($TE/$TD/$A) to the exact owning source.
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0] in ('$TE', '$TD', '$TA', '$A'):
            target_uid = parts[1].upper()
            if await self.manager.write_to_uid(target_uid, line):
                return
        elif self.manager.connected_sources():
            await self.manager.broadcast_line(line, kinds={'ble', 'serial', 'external'})
            return
        async with self.write_lock:
            if self.transport and self.transport.is_open:
                await self.transport.write((line + '\n').encode())

    async def event(self, event, source_id=None):
        kind = event.get('type')
        if kind not in VALID_EVENTS:
            return
        event = dict(event)
        uid = str(event.get('uid', '') or '').upper()
        if uid:
            event['uid'] = uid
            if kind in ('unplug', 'detach_pending'):
                self.modules.pop(uid, None)
                self.hex25.pop(uid, None)
                self.events = {k: v for k, v in self.events.items() if k[0] != uid}
                self.samples = {k: v for k, v in self.samples.items() if k[0] != uid}
            else:
                m = self.modules.setdefault(uid, {'uid': uid, 'channels': {}, 'history': {}})
                if source_id:
                    src = self.manager.sources.get(source_id)
                    m['sourceId'] = source_id
                    if src is not None:
                        m['sourceKind'] = src.kind
                        m['sourceLabel'] = src.label
                if kind == 'sensor':
                    val = event.get('value')
                    ch_id = event.get('channel_id')
                    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
                        return
                    if isinstance(ch_id, bool) or not isinstance(ch_id, int) or not 0 <= ch_id <= 255:
                        return
                    immediate = self.descriptor_api.channel_is_immediate(m.get('descriptor'), ch_id)
                    await self.sensor(event, immediate=immediate)
                    if uid in self.hex25:
                        for channel, value in self.hex25[uid].update(ch_id, val):
                            await self.sensor(
                                {'type': 'sensor', 'uid': uid, 'channel_id': channel, 'value': value},
                                immediate=True,
                            )
                    return
                if kind in ('hello', 'module_info'):
                    m['name'] = event.get('id', uid)
                if kind == 'descriptor':
                    raw_desc = event.get('data')
                    if not isinstance(raw_desc, dict):
                        return
                    is_hex25 = any(
                        isinstance(c, dict) and c.get('t') == 'sensor' and c.get('m') == 'touch_raw36'
                        for c in raw_desc.get('caps', []) or []
                    )
                    extra = hex25_channels() if is_hex25 else None
                    descriptor = self.descriptor_api.enrich_descriptor(
                        raw_desc, self.catalog, extra_channels=extra
                    )
                    if is_hex25:
                        for ch in descriptor['channels']:
                            if ch['id'] in HEX25_PITCHES:
                                ch['midiPitch'] = HEX25_PITCHES[ch['id']]
                        if uid not in self.hex25:
                            decoder = self.hex25[uid] = Hex25Position()
                            for channel, value in list(m['channels'].items()):
                                decoder.update(int(channel), value)
                    event['data'] = descriptor
                    m['descriptor'] = descriptor
                if kind in ('hello', 'topology', 'face_swap'):
                    parent_remote = event.get('parent_remote', False)
                    if parent_remote:
                        m['parent'] = 'REMOTE'
                    else:
                        m['parent'] = event.get('parent_uid', event.get('new_parent_uid')) or (
                            'HUB' if event.get('parent_is_hub', event.get('new_parent_is_hub', False)) else None
                        )
                    m['face'] = event.get('parent_face', event.get('new_parent_face'))
                self.events[(uid, kind)] = event
        await self._emit_downstream({'type': 'event', 'event': event})
        if kind == 'descriptor' and uid in self.hex25:
            decoder = self.hex25[uid]
            for channel, value in (
                (HEX25_POSITION, decoder.position),
                (HEX25_TOUCHING, decoder.touching),
                (HEX25_PITCH, decoder.pitch),
            ):
                if value is not None:
                    await self.sensor(
                        {'type': 'sensor', 'uid': uid, 'channel_id': channel, 'value': value},
                        immediate=True,
                    )

    async def sensor(self, event, immediate=False):
        uid, channel = event['uid'], event['channel_id']
        m = self.modules[uid]
        m['channels'][str(channel)] = event['value']
        points = m['history'].setdefault(str(channel), [])
        points.append({'at': round(time.time() * 1000), 'value': event['value']})
        del points[:-600]
        if immediate:
            self.samples.pop((uid, channel), None)
            await self._emit_downstream({'type': 'event', 'event': event})
        else:
            self.samples[(uid, channel)] = event

    async def subscribe(self, uid, channel):
        uid = str(uid or '').upper()
        if uid not in self.modules or isinstance(channel, bool) or not isinstance(channel, int) or not 0 <= channel <= 255:
            return
        if uid in self.hex25 and channel in (HEX25_POSITION, HEX25_TOUCHING, HEX25_PITCH):
            # These IDs exist only in Connect. Request the source electrodes,
            # and immediately replay the last known virtual state to new mappings.
            value = self.modules[uid]['channels'].get(str(channel))
            if value is not None:
                await self._emit_downstream({
                    'type': 'event',
                    'event': {'type': 'sensor', 'uid': uid, 'channel_id': channel, 'value': value},
                })
            sources = HEX25_PITCHES if channel == HEX25_PITCH else HEX25_OUTER_CHANNELS
            for raw in (43, *sources):
                await self.write(f'$TE {uid} {raw}')
        else:
            await self.write(f'$TE {uid} {channel}')

    async def flush(self):
        while True:
            await asyncio.sleep(1 / 30)
            samples, self.samples = self.samples, {}
            if samples and (self.network_connected or self.event_subscribers):
                for event in samples.values():
                    await self._emit_downstream({'type': 'event', 'event': event})

    async def disconnect_source(self, source_id=None):
        if source_id:
            await self.manager.remove_source(source_id)
            self._sync_source_summary()
            return
        await self.manager.remove_all()
        if self.source_task:
            self.source_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.source_task
            self.source_task = None
        if self.transport:
            await self.transport.close()
            self.transport = None
        self.source = {'connected': False, 'kind': '', 'label': ''}
        self.modules.clear()
        self.events.clear()
        self.samples.clear()
        self.hex25.clear()
        await self._emit_downstream({'type': 'transport', **self.source, 'sources': []})

    async def connect_source(self, kind, address='', label=''):
        if kind not in ('ble', 'sim'):
            raise ValueError('Choose ble or sim')
        async with self.lock:
            if kind == 'sim':
                await self.manager.add_virtual_source(
                    'sim:default',
                    'sim',
                    'Simulation / 模拟旋钮',
                    task_factory=self._simulate_source,
                )
                return
            if kind == 'ble':
                matched = next((d for d in self.scanned if d['address'] == address), None)
                if matched is None:
                    raise ValueError('Scan and select a BLE device first')
                display = label or matched.get('name') or address
                transport = self.transport_api.BleTransport(address, label=display)
                await self.manager.add_transport_source(
                    f'ble:{address}',
                    'ble',
                    display,
                    address,
                    transport,
                )

    async def read_hardware(self):
        """Legacy single-transport reader kept for unit test compatibility."""
        self.note('Hardware connected')
        try:
            await self._emit_downstream({'type': 'transport', **self.source, 'sources': self.manager.snapshot()})
            # Read-only discovery: never query/change an ECA program.
            await self.write('$Q,TOPO')
            await self.write('$Q,STATUS')
            while self.transport and self.transport.is_open:
                line = await self.transport.read_line()
                if line is None:
                    break
                if line:
                    event = self.protocol.parse_line(line)
                    if event:
                        await self.event(event)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.note(f'Hardware read error: {type(e).__name__}')
        finally:
            self.source['connected'] = False
            self.modules.clear()
            self.events.clear()
            self.samples.clear()
            self.hex25.clear()
            if self.transport:
                await self.transport.close()
            await self._emit_downstream({'type': 'transport', **self.source, 'sources': self.manager.snapshot()})
            self.note('Hardware disconnected')

    async def _simulate_source(self, src):
        for uid, name, face in [('C0FFEE01', 'Demo Knob', 1), ('C0FFEE02', 'Inverse Knob', 2)]:
            await self.manager.ingest_event(src.source_id, {
                'type': 'hello',
                'uid': uid,
                'id': name,
                'parent_uid': None,
                'parent_is_hub': True,
                'parent_face': face,
            })
            await self.manager.ingest_event(src.source_id, {
                'type': 'descriptor',
                'uid': uid,
                'data': {
                    'name': name,
                    'cat': 'input_control',
                    'caps': [{'t': 'sensor', 'm': 'knob', 'rn': 0, 'rx': 1, 'sr': [30]}],
                },
            })
        previous = None
        while True:
            if self.sim_value != previous:
                for uid, value in [('C0FFEE01', self.sim_value), ('C0FFEE02', 1 - self.sim_value)]:
                    await self.manager.ingest_event(src.source_id, {
                        'type': 'sensor',
                        'uid': uid,
                        'channel_id': 40,
                        'value': value,
                    })
                previous = self.sim_value
            await asyncio.sleep(1 / 30)

    async def network(self):
        async with ClientSession(timeout=ClientTimeout(total=None, sock_connect=5)) as session:
            while True:
                if not self.destination or (not local_destination(self.destination) and not self.token):
                    self.wake.clear()
                    await self.wake.wait()
                    continue
                try:
                    async with session.ws_connect(self.destination, heartbeat=10, max_msg_size=131072) as ws:
                        self.peer = ws
                        await ws.send_json({
                            'type': 'auth',
                            'role': 'connector',
                            'id': self.args.id,
                            'label': self.args.name,
                            'token': self.token,
                        })
                        first = await asyncio.wait_for(ws.receive_json(), 5)
                        if first.get('type') != 'welcome':
                            raise ValueError('Pairing rejected')
                        self.network_connected = True
                        self.note('Connected to ShallowGroove')
                        await ws.send_json({'type': 'transport', **self.source, 'sources': self.manager.snapshot()})
                        for event in list(self.events.values()):
                            await ws.send_json({'type': 'event', 'event': event})
                        # Replay only the latest held value, not a queue of old movements.
                        for uid, module in list(self.modules.items()):
                            for ch, value in list(module['channels'].items()):
                                await ws.send_json({
                                    'type': 'event',
                                    'event': {'type': 'sensor', 'uid': uid, 'channel_id': int(ch), 'value': value},
                                })
                        async for msg in ws:
                            if msg.type != WSMsgType.TEXT:
                                continue
                            data = json.loads(msg.data)
                            if data.get('type') == 'subscribe':
                                uid, ch = data.get('uid'), data.get('channel')
                                await self.subscribe(uid, ch)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.note(f'Server unavailable / pairing rejected ({type(e).__name__}); retrying')
                finally:
                    self.peer = None
                    self.network_connected = False
                self.wake.clear()
                try:
                    await asyncio.wait_for(self.wake.wait(), 2)
                except asyncio.TimeoutError:
                    pass

    async def start(self, app):
        self.tasks = [asyncio.create_task(self.network()), asyncio.create_task(self.flush())]
        if self.args.sim:
            await self.connect_source('sim')

    async def close(self, app):
        for ws in list(self.event_subscribers):
            with contextlib.suppress(Exception):
                await ws.close()
        self.event_subscribers.clear()
        for ws in list(self.ingress_sockets.values()):
            with contextlib.suppress(Exception):
                await ws.close()
        self.ingress_sockets.clear()
        await self.disconnect_source()
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        if self.peer:
            await self.peer.close()

    def _is_trusted_loopback_ws(self, request):
        remote = request.remote
        if remote is not None and remote not in LOOPBACK_PEERS:
            return False
        host = request.headers.get('Host', '')
        if host not in (f'127.0.0.1:{self.args.port}', f'localhost:{self.args.port}'):
            return False
        origin = request.headers.get('Origin')
        if origin and origin != f'http://{host}':
            return False
        if request.headers.get('Sec-Fetch-Site') == 'cross-site':
            return False
        return True

    async def _handle_ingress_ws(self, request):
        if not self._is_trusted_loopback_ws(request):
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(max_msg_size=131072, heartbeat=15)
        await ws.prepare(request)
        source_id = None
        try:
            async def ensure_registered(sid_hint='', label_hint=''):
                nonlocal source_id
                if source_id is not None:
                    return source_id
                slug = _safe_source_slug(sid_hint, f'client-{secrets.token_hex(3)}')
                sid = slug if slug.startswith('ext:') else f'ext:{slug}'
                label = str(label_hint or slug).strip()[:120]

                async def _write_back(line: str):
                    if ws.closed:
                        return
                    parts = line.strip().split()
                    if len(parts) >= 3 and parts[0] == '$TE':
                        with contextlib.suppress(ValueError, Exception):
                            await ws.send_json({'type': 'subscribe', 'uid': parts[1].upper(), 'channel': int(parts[2])})
                    else:
                        with contextlib.suppress(Exception):
                            await ws.send_json({'type': 'command', 'line': line.strip()})

                await self.manager.add_virtual_source(
                    sid, 'external', label, address=sid, write_callback=_write_back
                )
                source_id = sid
                self.ingress_sockets[sid] = ws
                return sid

            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(msg.data)
                except json.JSONDecodeError:
                    await ws.send_json({'type': 'error', 'error': 'Invalid JSON'})
                    continue
                if not isinstance(data, dict):
                    continue
                mtype = data.get('type')
                if mtype in ('register', 'auth') or (mtype == 'hello' and 'uid' not in data):
                    sid = await ensure_registered(
                        data.get('source_id') or data.get('id') or '',
                        data.get('label') or data.get('name') or '',
                    )
                    await ws.send_json({'type': 'welcome', 'source_id': sid})
                    continue

                sid = await ensure_registered(
                    data.get('source_id') or '',
                    data.get('label') or '',
                )
                if mtype == 'line' and isinstance(data.get('line'), str):
                    parsed = self.protocol.parse_line(data['line'])
                    if parsed:
                        await self.manager.ingest_event(sid, parsed)
                elif mtype == 'event' and isinstance(data.get('event'), dict):
                    await self.manager.ingest_event(sid, data['event'])
                elif mtype in VALID_EVENTS:
                    await self.manager.ingest_event(sid, data)
        finally:
            if source_id is not None:
                if self.ingress_sockets.get(source_id) is ws:
                    self.ingress_sockets.pop(source_id, None)
                await self.manager.remove_source(source_id)
        return ws

    async def _handle_events_ws(self, request):
        if not self._is_trusted_loopback_ws(request):
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(max_msg_size=65536, heartbeat=15)
        await ws.prepare(request)
        self.event_subscribers.add(ws)
        try:
            await ws.send_json(self._snapshot_payload())
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                with contextlib.suppress(Exception):
                    data = json.loads(msg.data)
                    if isinstance(data, dict) and data.get('type') == 'subscribe':
                        await self.subscribe(data.get('uid'), data.get('channel'))
        finally:
            self.event_subscribers.discard(ws)
        return ws

    async def handle(self, request):
        if request.path == '/api/ingress' and request.method == 'GET':
            return await self._handle_ingress_ws(request)
        if request.path == '/api/events' and request.method == 'GET':
            return await self._handle_events_ws(request)

        host = request.headers.get('Host', '')
        if host not in (f'127.0.0.1:{self.args.port}', f'localhost:{self.args.port}') or request.headers.get('Origin', f'http://{host}') != f'http://{host}' or request.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise web.HTTPForbidden()
        if request.path == '/theme.css' and request.method == 'GET':
            return web.FileResponse(Path(self.args.hexblocks_source).resolve().parent / 'css/theme.css')
        if request.path == '/app.css' and request.method == 'GET':
            return web.FileResponse(ROOT / 'web/app.css')
        if request.path in ('/visuals.js', '/i18n.js') and request.method == 'GET':
            return web.FileResponse(ROOT / 'web' / request.path[1:])
        if request.path == '/' and request.method == 'GET':
            return web.FileResponse(ROOT / 'web/index.html')
        if request.path == '/api/state' and request.method == 'GET':
            return web.json_response({**self.state(), 'csrf': self.csrf}, headers={'Cache-Control': 'no-store'})
        if request.method != 'POST' or request.headers.get('X-Connect-Token') != self.csrf:
            raise web.HTTPForbidden()
        try:
            data = await request.json()
            action = data.get('action')
            if action == 'destination':
                destination = validate_destination(data['server'])
                token = str(data.get('token', '')).strip()
                if not local_destination(destination) and not token:
                    raise ValueError('LAN connection requires a pairing token')
                self.destination = destination
                self.token = token
                if self.peer:
                    await self.peer.close()
                self.wake.set()
            elif action == 'scan':
                import bleak  # report a missing optional runtime dependency instead of silently showing no devices
                self.scanned = await self.transport_api.ble_scan(duration=5)
            elif action == 'connect':
                await self.connect_source(
                    data['kind'], data.get('address', ''), data.get('label', '')
                )
            elif action == 'disconnect':
                async with self.lock:
                    await self.disconnect_source(data.get('sourceId'))
            elif action == 'sim_value':
                value = float(data['value'])
                if not math.isfinite(value) or not 0 <= value <= 1:
                    raise ValueError('Value must be 0..1')
                self.sim_value = value
            elif action == 'refresh':
                source_id = data.get('sourceId')
                if source_id:
                    await self.manager.write_to_source(source_id, '$Q,TOPO')
                    await self.manager.write_to_source(source_id, '$Q,STATUS')
                else:
                    await self.write('$Q,TOPO')
                    await self.write('$Q,STATUS')
            else:
                raise ValueError('Unknown action')
            return web.json_response({'ok': True})
        except Exception as e:
            return web.json_response({'error': str(e)[:240]}, status=400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--server', default='ws://127.0.0.1:5198/hexblocks/ws')
    parser.add_argument('--id', default='hexblocks-local')
    parser.add_argument('--name', default='Hexblocks Connect')
    parser.add_argument('--sim', action='store_true')
    parser.add_argument('--hexblocks-source', default=default_hexblocks_source())
    args = parser.parse_args()
    if not re.fullmatch(r'[\w.-]{1,80}', args.id):
        parser.error('Invalid connector ID')
    service = Connect(args)
    app = web.Application(client_max_size=16384)
    app.router.add_route('*', '/{tail:.*}', service.handle)
    app.on_startup.append(service.start)
    app.on_cleanup.append(service.close)
    web.run_app(app, host='127.0.0.1', port=args.port, access_log=None)


if __name__ == '__main__':
    main()
