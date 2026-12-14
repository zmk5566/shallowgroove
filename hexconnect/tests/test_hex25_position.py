import argparse
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock
from connect import Connect, default_hexblocks_source, Hex25Position, HEX25_POSITION, HEX25_TOUCHING, HEX25_OUTER_CHANNELS

ROOT = Path(__file__).resolve().parents[2]
UID = 'AABBCCDD'

class PositionTests(unittest.TestCase):
    def test_physical_clockwise_order_matches_existing_layout(self):
        for base in (ROOT, ROOT.parent):
            for sibling in ('Hexblocks', 'hexblocks'):
                candidate = base / sibling / 'frontend/js/data/touch-layouts.js'
                if candidate.is_file():
                    text = candidate.read_text()
                    layout = json.loads(text.split('export const TOUCH_LAYOUTS = ', 1)[1].rstrip().rstrip(';'))
                    outer = [pad['rawIndex']+48 for pad in layout['hex'] if 1 <= pad['id'] <= 12]
                    self.assertEqual(list(HEX25_OUTER_CHANNELS), outer)
                    return
        self.assertEqual(len(HEX25_OUTER_CHANNELS), 12)
        self.assertEqual(len(set(HEX25_OUTER_CHANNELS)), 12)

    def test_full_circle_wrap_and_hold(self):
        decoder = Hex25Position()
        self.assertIsNone(decoder.position)
        for index, channel in enumerate(HEX25_OUTER_CHANNELS):
            decoder.update(channel, 1)
            self.assertAlmostEqual(decoder.position, index/11)
            self.assertEqual(decoder.touching, 1)
            decoder.update(channel, 0)
            self.assertAlmostEqual(decoder.position, index/11)
            self.assertEqual(decoder.touching, 0)
        decoder.update(HEX25_OUTER_CHANNELS[0], 1)
        self.assertEqual(decoder.position, 0)

    def test_multi_touch_duplicate_snapshots_and_inner_mode_ignored(self):
        d=Hex25Position();a,b=HEX25_OUTER_CHANNELS[:2]
        d.update(a,1);d.update(b,1);d.update(a,1)
        self.assertAlmostEqual(d.position,1/11)
        d.update(72,1);d.update(60,1);self.assertAlmostEqual(d.position,1/11)
        d.update(b,0);self.assertEqual(d.position,0);self.assertEqual(d.touching,1)
        d.update(43,0);self.assertEqual(d.touching,0);self.assertEqual(d.pressed,[])

class ConnectPositionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.c=Connect(argparse.Namespace(hexblocks_source=default_hexblocks_source(),server='',id='test',name='test',sim=False,port=0))
        self.c.network_connected=True;self.c.send=AsyncMock();self.c.write=AsyncMock()
        await self.c.event({'type':'descriptor','uid':UID,'data':{'caps':[{'t':'sensor','m':'touch_raw36','rn':0,'rx':1}]}})

    async def sensor(self,ch,value):
        await self.c.event({'type':'sensor','uid':UID,'channel_id':ch,'value':value})

    async def test_descriptor_and_fast_edges_not_coalesced(self):
        m=self.c.modules[UID];channels=m['descriptor']['channels']
        self.assertEqual(channels[0]['id'],HEX25_POSITION)
        self.assertEqual(channels[0]['max'],1);self.assertIn('12 discrete steps',channels[0]['context'])
        self.assertNotIn(str(HEX25_POSITION),m['channels'])
        self.c.send.reset_mock()
        await self.sensor(61,1);await self.sensor(61,0)
        events=[call.args[0]['event'] for call in self.c.send.call_args_list]
        self.assertEqual([e['value'] for e in events if e['channel_id']==61],[1,0])
        self.assertEqual([e['value'] for e in events if e['channel_id']==HEX25_TOUCHING],[1,0])
        self.assertEqual(m['channels'][str(HEX25_POSITION)],0)
        self.assertEqual(self.c.samples,{})

    async def test_virtual_subscription_never_sent_to_hardware_and_detach_resets(self):
        await self.sensor(58,1);await self.sensor(58,0)
        self.c.send.reset_mock();await self.c.subscribe(UID,HEX25_POSITION)
        self.assertEqual(self.c.send.call_args.args[0]['event']['value'],1)
        self.assertEqual([c.args[0] for c in self.c.write.call_args_list],[f'$TE {UID} {ch}' for ch in (43,*HEX25_OUTER_CHANNELS)])
        await self.c.event({'type':'unplug','uid':UID});self.assertNotIn(UID,self.c.hex25)
        await self.c.event({'type':'descriptor','uid':UID,'data':{'caps':[{'t':'sensor','m':'touch_key12'}]}})
        self.assertNotIn(UID,self.c.hex25)
        self.assertFalse(any(ch.get('derived') for ch in self.c.modules[UID]['descriptor']['channels']))

    async def test_descriptor_after_initial_samples_and_repeated_descriptor(self):
        other='11223344'
        await self.c.event({'type':'sensor','uid':other,'channel_id':58,'value':1})
        descriptor={'type':'descriptor','uid':other,'data':{'caps':[{'t':'sensor','m':'touch_raw36'}]}}
        await self.c.event(descriptor)
        self.assertEqual(self.c.modules[other]['channels'][str(HEX25_POSITION)],1)
        await self.c.event(descriptor)
        self.assertEqual(self.c.hex25[other].pressed,[58])

    async def test_spiral_pitch_chord_release_and_mode(self):
        channels = self.c.modules[UID]['descriptor']['channels']
        pitches = {d['id']: d['midiPitch'] for d in channels if 'midiPitch' in d}
        self.assertEqual(set(pitches.values()), set(range(60,84)))
        self.assertEqual([pitches[c] for c in (49,48,61,60)], [60,72,66,78])
        self.assertNotIn(72, pitches)  # MODE channel
        self.c.send.reset_mock()
        for channel, down in [(49,1),(48,1),(48,1),(72,1),(48,0),(49,0)]:
            await self.sensor(channel, down)
        events = [c.args[0]['event'] for c in self.c.send.call_args_list]
        self.assertEqual([e['value'] for e in events if e['channel_id']==242], [60,72,60])
