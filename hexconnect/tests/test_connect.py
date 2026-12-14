import asyncio
import argparse
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from connect import Connect, default_hexblocks_source, validate_destination, local_destination

class ConnectTests(unittest.IsolatedAsyncioTestCase):
    def make(self):
        return Connect(argparse.Namespace(hexblocks_source=default_hexblocks_source(),server='',id='test',name='test',sim=False,port=8766))
    async def test_descriptor_channels_and_hot_unplug(self):
        c=self.make()
        await c.event({'type':'hello','uid':'aabbccdd','id':'knob','parent_face':1})
        await c.event({'type':'descriptor','uid':'aabbccdd','data':{'caps':[{'t':'sensor','m':'knob','rn':0,'rx':1}]}})
        ch=c.modules['AABBCCDD']['descriptor']['channels'][0]
        self.assertEqual(ch,{'id':40,'label':'knob','min':0,'max':1})
        await c.event({'type':'sensor','uid':'aabbccdd','channel_id':40,'value':.5})
        self.assertEqual(c.modules['AABBCCDD']['channels']['40'],.5)
        self.assertEqual(c.modules['AABBCCDD']['history']['40'][-1]['value'],.5)
        self.assertIsNone(c.modules['AABBCCDD']['parent'])
        await c.event({'type':'unplug','uid':'aabbccdd'})
        self.assertEqual(c.modules,{})
        self.assertEqual(c.events,{})
        self.assertEqual(c.samples,{})
    async def test_transport_discovery_never_changes_eca(self):
        c=self.make()
        class Fake:
            is_open=True
            async def write(self, value): writes.append(value.decode().strip())
            async def read_line(self): await asyncio.sleep(.01);return ''
            async def close(self): self.is_open=False
        writes=[];c.transport=Fake();c.source={'connected':True,'kind':'test','label':'test'}
        task=asyncio.create_task(c.read_hardware());await asyncio.sleep(.04);task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertEqual(writes,['$Q,TOPO','$Q,STATUS'])
    async def test_local_connection_policy(self):
        for host in ['localhost','127.0.0.1','[::1]']:
            self.assertTrue(local_destination(f'ws://{host}:5198/hexblocks/ws'))
        for host in ['192.168.1.2','localhost.evil.example','127.0.0.1.evil.example']:
            self.assertFalse(local_destination(f'ws://{host}:5198/hexblocks/ws'))

    async def test_removed_serial_request_keeps_existing_connection(self):
        c = self.make()
        c.source = {'connected': True, 'kind': 'ble', 'label': 'Test Hub'}
        source = c.source
        with self.assertRaisesRegex(ValueError, 'Choose ble or sim'):
            await c.connect_source('serial', 'COM1')
        self.assertIs(c.source, source)
        self.assertTrue(c.source['connected'])
        self.assertNotIn('ports', c.state())

    async def test_translation_resource_uses_existing_origin_guard(self):
        from aiohttp import web
        from aiohttp.test_utils import make_mocked_request
        c = self.make()
        response = await c.handle(make_mocked_request('GET', '/i18n.js', headers={'Host': '127.0.0.1:8766'}))
        self.assertIsInstance(response, web.FileResponse)
        self.assertEqual(response.status, 200)
        self.assertTrue((Path(__file__).resolve().parents[1] / 'web/i18n.js').is_file())
        with self.assertRaises(web.HTTPForbidden):
            await c.handle(make_mocked_request('GET', '/i18n.js', headers={'Host': '127.0.0.1:8766', 'Origin': 'https://example.org'}))

    async def test_invalid_destination(self):
        self.assertEqual(validate_destination('ws://localhost:5198/hexblocks/ws'),'ws://localhost:5198/hexblocks/ws')
        for url in ['https://localhost','ws://user:secret@localhost/hexblocks/ws','ws://localhost/hexblocks/ws?token=secret']:
            with self.assertRaises(ValueError): validate_destination(url)

    async def test_self_describing_channels_and_button_immediate_forwarding(self):
        from unittest.mock import AsyncMock
        c = self.make()
        c.network_connected = True
        c.send = AsyncMock()
        await c.event({'type': 'hello', 'uid': '12345678', 'id': 'diy_joy', 'parent_remote': True, 'parent_face': 0})
        await c.event({
            'type': 'descriptor',
            'uid': '12345678',
            'data': {
                'name': 'DIY Joystick',
                'channels': [
                    {'id': 128, 'label': 'Left X', 'min': -1, 'max': 1, 'kind': 'axis', 'context': 'Spring centered'},
                    {'id': 129, 'label': 'Btn A', 'min': 0, 'max': 1, 'kind': 'button', 'context': 'Momentary press'},
                ],
            },
        })
        m = c.modules['12345678']
        self.assertEqual(m['parent'], 'REMOTE')
        self.assertEqual([ch['id'] for ch in m['descriptor']['channels']], [128, 129])
        self.assertEqual(m['descriptor']['channels'][0]['kind'], 'axis')
        c.send.reset_mock()
        # Continuous axis goes into 30Hz coalescing buffer
        await c.event({'type': 'sensor', 'uid': '12345678', 'channel_id': 128, 'value': 0.5})
        self.assertIn(('12345678', 128), c.samples)
        self.assertEqual(c.send.call_count, 0)
        # Momentary button bypasses 30Hz coalescing and forwards both edges immediately
        await c.event({'type': 'sensor', 'uid': '12345678', 'channel_id': 129, 'value': 1})
        await c.event({'type': 'sensor', 'uid': '12345678', 'channel_id': 129, 'value': 0})
        sent = [call.args[0]['event'] for call in c.send.call_args_list]
        self.assertEqual([e['value'] for e in sent if e['channel_id'] == 129], [1, 0])
        self.assertNotIn(('12345678', 129), c.samples)

    async def test_multi_ble_concurrent_sources_and_isolated_disconnect(self):
        c = self.make()
        class FakeBle:
            def __init__(self, address, label=None):
                self.address = address
                self.label = label or address
                self.is_open = False
                self.writes = []
                self.queue = asyncio.Queue()
            async def open(self):
                self.is_open = True
                return True
            async def close(self):
                self.is_open = False
                await self.queue.put(None)
            async def read_line(self):
                return await self.queue.get()
            async def write(self, data):
                self.writes.append(data.decode().strip())

        created = {}
        def make_ble(address, label=None):
            dev = FakeBle(address, label=label)
            created[address] = dev
            return dev

        c.transport_api.BleTransport = make_ble
        c.scanned = [
            {'address': 'AA:01', 'name': 'HEX-HUB1', 'rssi': -45, 'matched_by': 'prefix'},
            {'address': 'BB:02', 'name': 'DIY-JOY', 'rssi': -40, 'matched_by': 'nus'},
        ]
        await c.connect_source('ble', 'AA:01')
        await c.connect_source('ble', 'BB:02')
        self.assertEqual(len(c.state()['sources']), 2)
        await created['AA:01'].queue.put('$H,AAAA0001,HubKnob,HUB,1\n')
        await created['AA:01'].queue.put('$D,AAAA0001,{"caps":[{"t":"sensor","m":"knob","rn":0,"rx":1}]}\n')
        await created['BB:02'].queue.put('$H,BBBB0002,DiyJoy,REMOTE,0\n')
        await created['BB:02'].queue.put('$D,BBBB0002,{"name":"DIY Joy","channels":[{"id":128,"label":"X","min":-1,"max":1,"kind":"axis"}]}\n')
        await asyncio.sleep(0.03)
        self.assertIn('AAAA0001', c.modules)
        self.assertIn('BBBB0002', c.modules)
        await c.subscribe('BBBB0002', 128)
        self.assertIn('$TE BBBB0002 128', created['BB:02'].writes)
        self.assertNotIn('$TE BBBB0002 128', created['AA:01'].writes)
        # Disconnect only AA:01; BB:02 remains intact
        await c.disconnect_source('ble:AA:01')
        self.assertNotIn('AAAA0001', c.modules)
        self.assertIn('BBBB0002', c.modules)
        self.assertTrue(c.source['connected'])
        self.assertEqual(c.source['label'], 'DIY-JOY')
        await c.disconnect_source()
        self.assertEqual(c.modules, {})
        self.assertFalse(c.source['connected'])

if __name__=='__main__':unittest.main()
