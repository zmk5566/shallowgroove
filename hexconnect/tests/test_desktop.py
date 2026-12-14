import argparse
from pathlib import Path
import unittest
from connect import default_hexblocks_source
from desktop.launcher import create_service
from desktop.smoke import check

class DesktopTests(unittest.IsolatedAsyncioTestCase):
    async def test_packaged_service_lifecycle_and_websocket(self):
        args=argparse.Namespace(hexblocks_source=default_hexblocks_source(),server='',id='desktop-test',name='Desktop test',sim=False,port=0)
        await check(create_service,args)

    async def test_denied_preferred_port_uses_system_assigned_port(self):
        import asyncio
        import errno
        from unittest.mock import patch
        for number in (errno.EACCES, 10013, errno.EADDRINUSE, 10048):
            with self.subTest(error=number):
                loop = asyncio.get_running_loop()
                original = loop.create_server
                attempts = []
                async def bind(*args, **kwargs):
                    port = args[2] if len(args) > 2 else kwargs.get('port')
                    attempts.append(port)
                    if port == 8766:
                        error = OSError(number, 'Test: preferred port unavailable')
                        if number == errno.EACCES: error.winerror = 10013
                        raise error
                    return await original(*args, **kwargs)
                args = argparse.Namespace(hexblocks_source=default_hexblocks_source(),server='',id='fallback-test',name='Fallback test',sim=False,port=8766)
                with patch.object(loop, 'create_server', side_effect=bind):
                    runner, _, port = await create_service(args)
                try:
                    self.assertEqual(attempts, [8766, 0])
                    self.assertGreater(port, 0)
                    self.assertEqual(args.port, port)
                    self.assertEqual(len(runner.sites), 1)
                finally:
                    await runner.cleanup()

    async def test_other_errors_and_ephemeral_failure_do_not_loop(self):
        import asyncio
        import errno
        from unittest.mock import patch
        for port, number, expected in ((8766, errno.EINVAL, [8766]), (0, errno.EACCES, [0]), (8766, errno.EACCES, [8766, 0])):
            with self.subTest(port=port, error=number):
                attempts = []
                async def bind(*args, **kwargs):
                    attempts.append(args[2] if len(args) > 2 else kwargs.get('port'))
                    raise OSError(number, 'Test: binding denied')
                args = argparse.Namespace(hexblocks_source=default_hexblocks_source(),server='',id='failed-test',name='Failed test',sim=False,port=port)
                with patch.object(asyncio.get_running_loop(), 'create_server', side_effect=bind):
                    with self.assertRaises(OSError):
                        await create_service(args)
                self.assertEqual(attempts, expected)
