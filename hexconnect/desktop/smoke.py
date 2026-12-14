"""Exercise packaged resources and simulated hardware without touching real devices."""
import asyncio
import socket
import sys
from aiohttp import web, ClientSession

async def check(create_service, args):
    import bleak
    if sys.platform == 'darwin':
        from bleak.backends.corebluetooth.client import BleakClientCoreBluetooth
    elif sys.platform == 'win32':
        from bleak.backends.winrt.client import BleakClientWinRT
    messages = []
    async def peer(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        auth = await ws.receive_json()
        assert auth['role'] == 'connector'
        await ws.send_json({'type': 'welcome'})
        async for message in ws:
            if message.type == web.WSMsgType.TEXT:
                import json
                messages.append(json.loads(message.data))
        return ws
    fake = web.Application()
    fake.router.add_get('/hexblocks/ws', peer)
    upstream = web.AppRunner(fake)
    await upstream.setup()
    await web.TCPSite(upstream, '127.0.0.1', 0).start()
    args.server = f'ws://127.0.0.1:{upstream.addresses[0][1]}/hexblocks/ws'
    args.sim = True
    blocker = socket.socket()
    blocker.bind(('127.0.0.1', 0))
    blocker.listen()
    args.port = blocker.getsockname()[1]
    occupied = args.port
    runner = None
    try:
        runner, service, port = await create_service(args)
        assert port != occupied
        async with ClientSession() as client:
            for path in ['/', '/theme.css', '/app.css', '/visuals.js', '/i18n.js']:
                async with client.get(f'http://127.0.0.1:{port}{path}') as response:
                    assert response.status == 200, (path, response.status)
                    content = await response.text()
                    assert content
                    if path == '/':
                        assert 'connect-serial' not in content and 'USB 串口' not in content
                        assert 'connect-ble' in content
            for _ in range(100):
                if service.network_connected and any(m.get('event', {}).get('type') == 'sensor' for m in messages):
                    break
                await asyncio.sleep(.05)
            assert service.network_connected
            assert len(service.modules) == 2
            assert any(m.get('event', {}).get('type') == 'sensor' for m in messages)
            async with client.get(f'http://127.0.0.1:{port}/api/state') as response:
                assert response.status == 200
                state = await response.json()
                assert state['networkConnected']
                assert 'ports' not in state
            async with client.post(f'http://127.0.0.1:{port}/api/action', headers={'X-Connect-Token':state['csrf']}, json={'action':'connect','kind':'serial','address':'COM1'}) as response:
                assert response.status == 400
            assert service.source['kind'] == 'sim' and len(service.modules) == 2
            async with client.post(f'http://127.0.0.1:{port}/api/action', json={'action':'disconnect'}) as response:
                assert response.status == 403
        print('PASS: BLE imports, bundled pages/theme, port fallback, WebSocket sensor forwarding, API protection', flush=True)
    finally:
        if runner:
            await runner.cleanup()
        blocker.close()
        await upstream.cleanup()
