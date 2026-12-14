"""Own the local service for the desktop window; stop when its stdin closes."""
import argparse
import asyncio
import errno
import json
from pathlib import Path
import sys
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from aiohttp import web
from connect import Connect

async def create_service(args):
    service = Connect(args)
    app = web.Application(client_max_size=16384)
    app.router.add_route('*', '/{tail:.*}', service.handle)
    app.on_startup.append(service.start)
    app.on_cleanup.append(service.close)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        site = web.TCPSite(runner, '127.0.0.1', args.port)
        try:
            await site.start()
        except OSError as error:
            # Windows reserved/exclusive ports can report WSAEACCES instead
            # of EADDRINUSE. Ask the OS for a usable port once, on loopback.
            unavailable = {errno.EADDRINUSE, errno.EACCES, 10048, 10013}
            if not args.port or not ({error.errno, getattr(error, 'winerror', None)} & unavailable):
                raise
            await site.stop()
            site = web.TCPSite(runner, '127.0.0.1', 0)
            await site.start()
        args.port = runner.addresses[0][1]
        return runner, service, args.port
    except BaseException:
        await runner.cleanup()
        raise

async def run(args):
    if args.smoke:
        from smoke import check
        await check(create_service, args)
        return
    runner, _, port = await create_service(args)
    print('HEXBLOCKS_READY ' + json.dumps({'port': port}), flush=True)
    try:
        await asyncio.to_thread(sys.stdin.readline)
    finally:
        await runner.cleanup()

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--hexblocks-source', required=True)
    parser.add_argument('--port', type=int, default=8766)
    parser.add_argument('--server', default='ws://127.0.0.1:5198/hexblocks/ws')
    parser.add_argument('--id', default='hexblocks-desktop')
    parser.add_argument('--name', default='Hexblocks Connect Desktop')
    parser.add_argument('--sim', action='store_true')
    parser.add_argument('--smoke', action='store_true')
    asyncio.run(run(parser.parse_args()))
