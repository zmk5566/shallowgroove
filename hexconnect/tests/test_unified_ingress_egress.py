"""End-to-end loopback WebSocket tests for Connect unified /api/ingress & /api/events."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
import unittest

from aiohttp import ClientSession, web

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connect import default_hexblocks_source
from desktop.launcher import create_service

HEXBLOCKS_BRIDGE = default_hexblocks_source()


class UnifiedIngressEgressTests(unittest.IsolatedAsyncioTestCase):
    async def test_external_ingress_fans_out_to_shallowgroove_and_egress_and_isolates_disconnect(self):
        sg_messages = []
        sg_ws_holder = []

        async def sg_handler(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            sg_ws_holder.append(ws)
            auth = await ws.receive_json()
            self.assertEqual(auth["role"], "connector")
            await ws.send_json({"type": "welcome"})
            async for msg in ws:
                if msg.type == web.WSMsgType.TEXT:
                    sg_messages.append(json.loads(msg.data))
            return ws

        sg_app = web.Application()
        sg_app.router.add_get("/hexblocks/ws", sg_handler)
        sg_runner = web.AppRunner(sg_app)
        await sg_runner.setup()
        await web.TCPSite(sg_runner, "127.0.0.1", 0).start()
        sg_port = sg_runner.addresses[0][1]

        args = argparse.Namespace(
            hexblocks_source=HEXBLOCKS_BRIDGE,
            server=f"ws://127.0.0.1:{sg_port}/hexblocks/ws",
            id="unified-test",
            name="Unified Test",
            sim=True,
            port=0,
        )
        runner, service, port = await create_service(args)
        try:
            async with ClientSession() as session:
                # Wait for Connect <-> ShallowGroove link and sim modules
                for _ in range(80):
                    if service.network_connected and "C0FFEE01" in service.modules:
                        break
                    await asyncio.sleep(0.025)
                self.assertTrue(service.network_connected)

                # Reject cross-origin WS attempts on ingress and events
                with self.assertRaises(Exception):
                    async with session.ws_connect(
                        f"ws://127.0.0.1:{port}/api/ingress",
                        headers={"Origin": "https://evil.example"},
                    ):
                        pass

                egress_msgs = []
                async with session.ws_connect(f"ws://127.0.0.1:{port}/api/events") as egress_ws:
                    snap = await asyncio.wait_for(egress_ws.receive_json(), 3)
                    self.assertEqual(snap["type"], "snapshot")
                    self.assertTrue(any(m["uid"] == "C0FFEE01" for m in snap["modules"]))

                    async def drain_egress():
                        async for m in egress_ws:
                            if m.type == web.WSMsgType.TEXT:
                                egress_msgs.append(json.loads(m.data))

                    egress_task = asyncio.create_task(drain_egress())
                    try:
                        # Attach external self-describing joystick via /api/ingress
                        async with session.ws_connect(f"ws://127.0.0.1:{port}/api/ingress") as ingress_ws:
                            await ingress_ws.send_json({
                                "type": "register",
                                "source_id": "usb-joy",
                                "label": "USB Gamepad",
                            })
                            welcome = await asyncio.wait_for(ingress_ws.receive_json(), 3)
                            self.assertEqual(welcome, {"type": "welcome", "source_id": "ext:usb-joy"})

                            await ingress_ws.send_json({
                                "type": "hello",
                                "uid": "A1B2C301",
                                "id": "usb-joy",
                                "parent_remote": True,
                                "parent_face": 0,
                            })
                            await ingress_ws.send_json({
                                "type": "descriptor",
                                "uid": "A1B2C301",
                                "data": {
                                    "name": "USB Gamepad",
                                    "channels": [
                                        {"id": 128, "label": "Left X", "min": -1, "max": 1, "kind": "axis", "context": "Spring centered"},
                                        {"id": 131, "label": "Btn A", "min": 0, "max": 1, "kind": "button", "context": "Momentary"},
                                    ],
                                },
                            })
                            # Button edges must forward immediately without coalescing
                            await ingress_ws.send_json({"type": "sensor", "uid": "A1B2C301", "channel_id": 131, "value": 1})
                            await ingress_ws.send_json({"type": "sensor", "uid": "A1B2C301", "channel_id": 131, "value": 0})
                            await asyncio.sleep(0.08)

                            # Both ShallowGroove and /api/events received the self-describing descriptor & immediate button edges
                            sg_btn = [
                                m["event"]["value"]
                                for m in sg_messages
                                if m.get("type") == "event"
                                and m["event"].get("uid") == "A1B2C301"
                                and m["event"].get("channel_id") == 131
                            ]
                            eg_btn = [
                                m["event"]["value"]
                                for m in egress_msgs
                                if m.get("type") == "event"
                                and m["event"].get("uid") == "A1B2C301"
                                and m["event"].get("channel_id") == 131
                            ]
                            self.assertEqual(sg_btn, [1, 0])
                            self.assertEqual(eg_btn, [1, 0])

                            # Downstream subscribe from ShallowGroove routes back to the ingress client
                            await sg_ws_holder[0].send_json({"type": "subscribe", "uid": "A1B2C301", "channel": 128})
                            sub_reply = await asyncio.wait_for(ingress_ws.receive_json(), 3)
                            self.assertEqual(sub_reply, {"type": "subscribe", "uid": "A1B2C301", "channel": 128})

                        # After ingress closes, ONLY A1B2C301 is unplugged; sim C0FFEE01 stays alive
                        def unplugged_at(msgs):
                            return any(
                                m.get("type") == "event"
                                and m["event"].get("type") == "unplug"
                                and m["event"].get("uid") == "A1B2C301"
                                for m in msgs
                            )

                        for _ in range(80):
                            if "A1B2C301" not in service.modules and unplugged_at(sg_messages) and unplugged_at(egress_msgs):
                                break
                            await asyncio.sleep(0.025)
                        self.assertNotIn("A1B2C301", service.modules)
                        self.assertIn("C0FFEE01", service.modules)
                        self.assertTrue(unplugged_at(sg_messages))
                        self.assertTrue(unplugged_at(egress_msgs))
                    finally:
                        egress_task.cancel()
                        await asyncio.gather(egress_task, return_exceptions=True)
        finally:
            await runner.cleanup()
            await sg_runner.cleanup()


if __name__ == "__main__":
    unittest.main()
