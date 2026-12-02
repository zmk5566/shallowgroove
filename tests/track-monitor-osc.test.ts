import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {TrackOscRouter} from '../src/audio/track-osc-input.ts';
import {PerformanceMidi} from '../src/audio/performance-midi.ts';
import {defaultTrackInput,presetOscInput,validateTrackInput} from '../src/model/track-input.ts';
import {packFile,parseFile,type Session} from '../src/model/session.ts';
import type {Track} from '../src/model/project.ts';

const require = createRequire(import.meta.url);
const {microphoneAccess} = require('../desktop/microphone-access.cjs');

function makeTrack(overrides: Partial<Track> = {}): Track {
 return {
  id: overrides.id ?? 't1',
  name: overrides.name ?? 'Lead',
  midi_channel: overrides.midi_channel ?? 1,
  events: overrides.events ?? [],
  gain: 1,
  pan: 0,
  mute: false,
  solo: false,
  ...overrides,
 };
}

test('TrackOscRouter translates CyHulu OSC with transpose, legato, expression, and live 7-hole telemetry', () => {
 const router = new TrackOscRouter();
 const sent: Array<{track: number; data: number[]; recordable: boolean}> = [];
 const expr: Array<{track: number; val: number}> = [];
 const tracks: Track[] = [
  makeTrack({id: 'eplug', midi_channel: 2, monitor: true, input: presetOscInput('cyhulu-b')}),
 ];
 const ctx = {
  tracks,
  armedTrackId: null,
  performanceMode: false,
  nowMs: 1000,
  sendMidi: (track: number, data: number[], recordable: boolean) => sent.push({track, data, recordable}),
  setExpression: (track: number, _input: unknown, val: number) => expr.push({track, val}),
 };

 // D-key 78 (F#5) transposed -3 => 75 (D#5), gate=1, breath=0.8, 7 holes
 router.receive({
  endpointId: 'cyhulu',
  address: '/cyhulu/flute',
  args: [78, 1, 0.8, 0, 0, 0, 0, 0, 1, 1],
  time: 1000,
 }, ctx);

 assert.deepEqual(sent, [{track: 0, data: [0x91, 75, 108], recordable: false}]);
 assert.equal(expr.length, 1);
 assert.ok(Math.abs(expr[0].val - 0.8) < 1e-6);
 const live = router.liveHulusi(1050);
 assert.ok(live);
 assert.equal(live.note, 78);
 assert.deepEqual(live.touches, [false, false, false, false, false, true, true]);

 // Legato pitch switch to 81 -> 78 cleanly releases 75 then attacks 78
 router.receive({
  endpointId: 'cyhulu',
  address: '/cyhulu/flute',
  args: [81, 1, 0.9, 0, 0, 0, 0, 0, 0, 1],
  time: 1020,
 }, {...ctx, nowMs: 1020});
 assert.deepEqual(sent.slice(1), [
  {track: 0, data: [0x81, 75, 0], recordable: false},
  {track: 0, data: [0x91, 78, 108], recordable: false},
 ]);
 assert.equal(router.activePitch('eplug'), 78);

 // Turning monitor OFF immediately releases held note (no stuck notes)
 tracks[0] = {...tracks[0], monitor: false};
 router.sync({...ctx, tracks});
 assert.deepEqual(sent.at(-1), {track: 0, data: [0x81, 78, 0], recordable: false});
 assert.equal(router.activePitch('eplug'), null);

 // Non-monitored OSC still updates liveHulusi telemetry (for acoustic mic + real CyHulu fingers) without emitting MIDI
 const beforeLen = sent.length;
 router.receive({
  endpointId: 'cyhulu',
  address: '/cyhulu/flute',
  args: [74, 1, 0.5, 0, 0, 0, 1, 1, 1, 1],
  time: 1100,
 }, {...ctx, tracks, nowMs: 1100});
 assert.equal(sent.length, beforeLen);
 assert.deepEqual(router.liveHulusi(1150)?.touches, [false, false, false, true, true, true, true]);
});

test('TrackOscRouter supports generic custom OSC instruments and armed recording flag', () => {
 const router = new TrackOscRouter();
 const sent: Array<{track: number; data: number[]; recordable: boolean}> = [];
 const tracks: Track[] = [
  makeTrack({
   id: 'custom-osc',
   midi_channel: 1,
   monitor: true,
   input: {
    kind: 'osc',
    endpointId: 'touchosc',
    address: '/pad/play',
    pitchArg: 1,
    gateArg: -1, // auto gate on pitch > 0
    breathArg: 2,
    breathMin: 0,
    breathMax: 127,
    expressionMode: 'velocity',
    transpose: 12,
    legato: true,
   },
  }),
 ];
 const ctx = {
  tracks,
  armedTrackId: 'custom-osc',
  performanceMode: false,
  nowMs: 2000,
  sendMidi: (track: number, data: number[], recordable: boolean) => sent.push({track, data, recordable}),
 };

 router.receive({endpointId: 'touchosc', address: '/pad/play', args: ['ignored', 60, 127], time: 2000}, ctx);
 assert.deepEqual(sent, [{track: 0, data: [0x90, 72, 127], recordable: true}]);

 // Pitch 0 closes auto-gate
 router.receive({endpointId: 'touchosc', address: '/pad/play', args: ['ignored', 0, 0], time: 2050}, {...ctx, nowMs: 2050});
 assert.deepEqual(sent[1], {track: 0, data: [0x80, 72, 0], recordable: true});

 // Entering Performance mode releases held arrangement OSC notes
 router.receive({endpointId: 'touchosc', address: '/pad/play', args: ['x', 64, 64], time: 2100}, {...ctx, nowMs: 2100});
 router.sync({...ctx, performanceMode: true});
 assert.deepEqual(sent.at(-1), {track: 0, data: [0x80, 76, 0], recordable: false});
});

test('PerformanceMidi routes WebMIDI to monitored MIDI tracks with device, channel, and transpose filters', () => {
 const sent: Array<{track: number; data: number[]}> = [];
 const pm = new PerformanceMidi((track, data) => sent.push({track, data}));
 const tracks: Track[] = [
  makeTrack({id: 'm1', midi_channel: 1, monitor: true, input: {kind: 'midi', deviceId: 'kbd-a', channel: 1, transpose: -3}}),
  makeTrack({id: 'o1', midi_channel: 2, monitor: true, input: presetOscInput('cyhulu')}),
  makeTrack({id: 'a1', kind: 'audio', midi_channel: 3, monitor: true, input: {kind: 'audio', channelMode: 'left', inputGain: 1.5}}),
 ];
 pm.sync(undefined, tracks, {}, 120, ['kbd-a', 'kbd-b'], -1);

 // Wrong device ignored
 pm.input('kbd-b', [0x90, 60, 100]);
 assert.equal(sent.length, 0);

 // Wrong MIDI channel ignored
 pm.input('kbd-a', [0x91, 60, 100]);
 assert.equal(sent.length, 0);

 // Matching device & channel transposed -3 (60 -> 57), OSC & audio tracks untouched
 pm.input('kbd-a', [0x90, 60, 100]);
 assert.deepEqual(sent, [{track: 0, data: [0x90, 57, 100]}]);

 // Changing transpose while held cleanly releases old held note
 tracks[0] = {...tracks[0], input: {kind: 'midi', deviceId: 'kbd-a', channel: 1, transpose: 0}};
 pm.sync(undefined, tracks, {}, 120, ['kbd-a', 'kbd-b'], -1);
 assert.deepEqual(sent[1], {track: 0, data: [0x80, 57, 0]});
});

test('track monitor and input settings round-trip through session packing and reject invalid values', () => {
 const session: Session = {
  project: {
   title: 'Monitor Test',
   schema: 'shallowgroove-project-v1',
   timing: {ppqn: 480, end_tick: 1920, default_tempo_us_per_quarter: 500000},
   global_events: [],
   tracks: [
    makeTrack({id: 'inst', monitor: true, input: presetOscInput('cyhulu-b')}),
    makeTrack({id: 'mic', kind: 'audio', midi_channel: 2, monitor: true, input: {kind: 'audio', channelMode: 'left', inputGain: 1.5}}),
   ],
  },
  voices: [
   {code: 'process = _,_;', values: {}, trim: 1, basePan: 0},
   {code: 'process = _,_;', values: {}, trim: 1, basePan: 0},
  ],
  chains: [[], [], [], [], []],
  sends: [{delay: 0, reverb: 0}, {delay: 0, reverb: 0}],
  buses: [{level: 1, muted: false}, {level: 1, muted: false}, {level: 1, muted: false}],
 };
 const packed = JSON.stringify(packFile(session));
 const parsed = parseFile(packed);
 assert.equal(parsed.session.project.tracks[0].monitor, true);
 assert.equal(parsed.session.project.tracks[0].input?.kind, 'osc');
 assert.equal(parsed.session.project.tracks[0].input?.transpose, -3);
 assert.equal(parsed.session.project.tracks[1].monitor, true);
 assert.deepEqual(parsed.session.project.tracks[1].input, {kind: 'audio', channelMode: 'left', inputGain: 1.5});
 assert.equal(defaultTrackInput(makeTrack({kind: 'audio'})).kind, 'audio');
 assert.equal(defaultTrackInput(makeTrack()).kind, 'midi');

 assert.throws(() => validateTrackInput({kind: 'audio', channelMode: 'bad'}, 'audio'));
 assert.throws(() => validateTrackInput({kind: 'osc', address: '/a', pitchArg: 0, gateArg: 1}, 'audio'));
 assert.throws(() => validateTrackInput({kind: 'audio'}, 'synth'));
});

test('microphoneAccess prompts only when setTrackMonitors requests audioCapture', async () => {
 let asks = 0;
 const calls: unknown[] = [];
 const mic = microphoneAccess({
  ask: async () => { asks++; return true; },
  allowed: () => true,
 });
 const fakeAudio = {request: async (cmd: unknown) => { calls.push(cmd); return {ok: true}; }};
 await mic.request(fakeAudio, 'request', {}, [{op: 'setTrackMonitors', audioCapture: false, tracks: []}]);
 assert.equal(asks, 0);
 await mic.request(fakeAudio, 'request', {}, [{op: 'setTrackMonitors', audioCapture: true, tracks: [{track: 0, monitor: true}]}]);
 assert.equal(asks, 1);
 assert.equal(calls.length, 2);
});
