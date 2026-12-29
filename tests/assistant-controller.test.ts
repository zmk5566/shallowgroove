import test from 'node:test';
import assert from 'node:assert/strict';
import {executeMusicCommand, type MusicHost, type UndoArchiveEntry} from '../src/assistant/controller.ts';

interface FakeControl {
  address: string;
  label: string;
  min: number;
  max: number;
  step: number;
  init: number;
}

interface FakeEffect {
  id: string;
  kind: string;
  code: string;
  controls: FakeControl[];
  values: Record<string, number>;
  wetOnly?: boolean;
}

function makeHost(overrides: Partial<MusicHost> = {}) {
  const voiceControls: FakeControl[] = [
    {address: '/Synth/Cutoff', label: 'Cutoff', min: 80, max: 12000, step: 1, init: 1000},
    {address: '/Synth/Tone', label: 'Tone', min: 0, max: 1, step: 0.01, init: 0.4},
  ];
  const voices: {node: object; code: string; values: Record<string, number>; controls: FakeControl[]}[] = [
    {
      node: {id: 'voice-0'},
      code: 'declare name "Init Synth"; process = _;',
      values: {'/Synth/Cutoff': 1000, '/Synth/Tone': 0.4},
      controls: voiceControls,
    },
  ];
  const chains: Record<string, {effects: FakeEffect[]}> = {
    '0': {
      effects: [
        {
          id: 'fx-1',
          kind: 'delay',
          code: 'declare name "Tape Delay"; process = _, _;',
          controls: [{address: '/Delay/Mix', label: 'Mix', min: 0, max: 1, step: 0.01, init: 0.25}],
          values: {'/Delay/Mix': 0.25},
        },
      ],
    },
    reverb: {
      effects: [
        {
          id: 'ret-rev',
          kind: 'reverb',
          code: 'declare name "Hall"; process = _, _;',
          controls: [{address: '/Hall/Mix', label: 'Mix', min: 0, max: 1, step: 0.01, init: 1}],
          values: {'/Hall/Mix': 1},
          wetOnly: true,
        },
      ],
    },
    delay: {effects: []},
    master: {effects: []},
  };
  const trackSends = [{amounts: {delay: 0.1, reverb: 0.2}}];
  let fxSeq = 1;
  const archive: UndoArchiveEntry[] = [];
  const notifications: number[] = [];

  const engine = {
    voices,
    effects: {
      tracks: trackSends,
      chain(target: number | 'delay' | 'reverb' | 'master') {
        return chains[String(target)];
      },
      setSend(index: number, kind: 'delay' | 'reverb', amount: number) {
        trackSends[index].amounts[kind] = amount;
      },
      setParameter(device: FakeEffect, address: string, value: number) {
        device.values[address] = value;
      },
    },
    describe(node: object) {
      return voices.find(v => v.node === node)?.controls ?? [];
    },
    setParameter(index: number, address: string, value: number) {
      voices[index].values[address] = value;
    },
    async addEffect(target: number | 'delay' | 'reverb' | 'master', kind: string, code?: string) {
      const id = `fx-new-${++fxSeq}`;
      const fx: FakeEffect = {
        id,
        kind,
        code: code ?? `declare name "${kind}"; process = _, _;`,
        controls: [{address: '/FX/Amt', label: 'Amt', min: 0, max: 1, step: 0.01, init: 0.5}],
        values: {'/FX/Amt': 0.5},
      };
      chains[String(target)].effects.push(fx);
      return fx;
    },
    async removeEffect(target: number | 'delay' | 'reverb' | 'master', id: string) {
      chains[String(target)].effects = chains[String(target)].effects.filter(d => d.id !== id);
    },
    async replaceEffect(target: number | 'delay' | 'reverb' | 'master', id: string, code: string) {
      const list = chains[String(target)].effects;
      const idx = list.findIndex(d => d.id === id);
      list[idx] = {...list[idx], code, values: {...list[idx].values}};
    },
    async replaceInstrument(index: number, code: string) {
      const nextControls = code.includes('NoCutoff')
        ? [{address: '/Synth/Drive', label: 'Drive', min: 0, max: 1, step: 0.01, init: 0.5}]
        : voiceControls;
      voices[index] = {
        node: {id: `voice-${index}-${Math.random()}`},
        code,
        values: Object.fromEntries(nextControls.map(c => [c.address, c.init])),
        controls: nextControls,
      };
    },
  };

  const host: MusicHost = {
    engine: engine as any,
    project: {tracks: [{id: 'track-1', name: 'Lead'}]} as any,
    projectId: 'test',
    generation: 'gen-1',
    ready: true,
    busy: false,
    undoArchive: archive,
    notify: () => notifications.push(Date.now()),
    setBusy: () => {},
    instrumentChanged: () => {},
    ...overrides,
  };

  return {host, engine, voices, chains, trackSends, archive};
}

test('default archive policy captures superseded send edit on stale undo and restores it on demand', async () => {
  const {host, trackSends, archive} = makeHost();
  const cmd = await executeMusicCommand(host, {channel: 0, device: 'channel'}, {
    action: 'set_send',
    destination: 'reverb',
    amount: 0.5,
  });
  assert.equal(trackSends[0].amounts.reverb, 0.5);

  // User makes a newer manual edit after the assistant action.
  trackSends[0].amounts.reverb = 0.85;

  // Default policy ('archive') archives the newer edit (0.85) instead of refusing, and restores 0.2.
  const outcome = await cmd.undo!();
  assert.equal(outcome.stale, true);
  assert.ok(outcome.archived);
  assert.equal(trackSends[0].amounts.reverb, 0.2);
  assert.equal(archive.length, 1);
  assert.equal(archive[0].superseded.value, 0.85);
  assert.equal(archive[0].restored.value, 0.2);

  // Restoring from archive brings back the superseded 0.85 edit.
  await archive[0].restoreSuperseded();
  assert.equal(trackSends[0].amounts.reverb, 0.85);
});

test('stale undo supports strict refusal and force overwrite options (host default & per-call override)', async () => {
  const {host, voices, archive} = makeHost({undoPolicy: 'strict'});
  const cmd = await executeMusicCommand(host, {channel: 0, device: 'instrument'}, {
    action: 'set_parameter',
    address: 'Cutoff',
    value: 2400,
  });
  assert.equal(voices[0].values['/Synth/Cutoff'], 2400);

  // Newer edit changes Cutoff to 4200.
  voices[0].values['/Synth/Cutoff'] = 4200;

  // Host policy 'strict' refuses and preserves 4200.
  await assert.rejects(() => cmd.undo!(), /Parameter changed since this action/);
  assert.equal(voices[0].values['/Synth/Cutoff'], 4200);
  assert.equal(archive.length, 0);

  // Per-call 'force' overrides without archiving.
  const forced = await cmd.undo!({onStale: 'force'});
  assert.equal(forced.stale, true);
  assert.equal(forced.archived, undefined);
  assert.equal(voices[0].values['/Synth/Cutoff'], 1000);
  assert.equal(archive.length, 0);
});

test('stale replace_patch undo archives newer patch code and values with reversible restore', async () => {
  const {host, voices, archive} = makeHost();
  const v1 = voices[0].code;
  const v2 = 'declare name "Assistant Patch"; process = _ * 0.5;';
  const v3 = 'declare name "User Refined Patch"; process = _ * 0.8;';

  const cmd = await executeMusicCommand(host, {channel: 0, device: 'instrument'}, {
    action: 'replace_patch',
    code: v2,
  });
  assert.equal(voices[0].code, v2);

  // User later replaces the patch with v3 and tweaks Cutoff.
  await host.engine.replaceInstrument(0, v3);
  voices[0].values['/Synth/Cutoff'] = 3300;

  const outcome = await cmd.undo!();
  assert.equal(outcome.stale, true);
  assert.ok(outcome.archived);
  assert.equal(voices[0].code, v1);
  assert.equal(voices[0].values['/Synth/Cutoff'], 1000);
  assert.equal(archive[0].superseded.code, v3);
  assert.equal(archive[0].superseded.values?.['/Synth/Cutoff'], 3300);

  await archive[0].restoreSuperseded();
  assert.equal(voices[0].code, v3);
  assert.equal(voices[0].values['/Synth/Cutoff'], 3300);
});

test('set_parameter stale undo works across compatible patch replacement and fails cleanly if address vanished', async () => {
  const {host, voices, archive} = makeHost();
  const cmd = await executeMusicCommand(host, {channel: 0, device: 'instrument'}, {
    action: 'set_parameter',
    address: 'Cutoff',
    value: 1800,
  });

  // Compatible patch replacement keeps /Synth/Cutoff.
  await host.engine.replaceInstrument(0, 'declare name "Recompiled"; process = _;');
  voices[0].values['/Synth/Cutoff'] = 5000;

  await assert.rejects(() => cmd.undo!({onStale: 'strict'}), /replaced/);
  const res = await cmd.undo!({onStale: 'archive'});
  assert.equal(res.stale, true);
  assert.equal(voices[0].values['/Synth/Cutoff'], 1000);
  assert.equal(archive[0].superseded.value, 5000);

  // Incompatible patch replacement removes /Synth/Cutoff completely.
  const cmd2 = await executeMusicCommand(host, {channel: 0, device: 'instrument'}, {
    action: 'set_parameter',
    address: 'Cutoff',
    value: 1600,
  });
  await host.engine.replaceInstrument(0, 'declare name "NoCutoff"; process = _;');
  await assert.rejects(() => cmd2.undo!({onStale: 'archive'}), /no longer exposes Cutoff/);
});

test('add_effect undo archives edits made to the newly added effect before removing it', async () => {
  const {host, chains, archive} = makeHost();
  const cmd = await executeMusicCommand(host, {channel: 0, device: 'channel'}, {
    action: 'add_effect',
    kind: 'custom',
    code: 'declare name "Warm Sat"; process = _, _;',
  });
  const addedId = (cmd.result as {deviceId: string}).deviceId;
  const fx = chains['0'].effects.find(d => d.id === addedId)!;
  fx.values['/FX/Amt'] = 0.9;

  const outcome = await cmd.undo!();
  assert.equal(outcome.stale, true);
  assert.ok(outcome.archived);
  assert.equal(chains['0'].effects.some(d => d.id === addedId), false);
  assert.equal(archive[0].superseded.values?.['/FX/Amt'], 0.9);

  await archive[0].restoreSuperseded();
  const readded = chains['0'].effects.find(d => d.code === 'declare name "Warm Sat"; process = _, _;');
  assert.ok(readded);
  assert.equal(readded.values['/FX/Amt'], 0.9);
});

test('return effects still reject Mix edits to stay 100% wet', async () => {
  const {host} = makeHost();
  await assert.rejects(
    () => executeMusicCommand(host, {channel: 'reverb', device: 'ret-rev'}, {
      action: 'set_parameter',
      address: 'Mix',
      value: 0.5,
    }),
    /100% wet/,
  );
});
