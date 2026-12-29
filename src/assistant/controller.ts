import {libraryKinds} from '../model/effect-library.ts';
import {declaredPatchName} from '../model/patch-name.ts';
import type {AudioEngine} from '../audio/engine';
import type {Project} from '../model/project';
import type {Selection,MusicCommand} from './contracts.ts';
import {finiteRange,sendTarget,resolveParameterTarget} from './contracts.ts';

export type StaleUndoPolicy = 'archive' | 'force' | 'strict';
export const STALE_UNDO_POLICIES: readonly StaleUndoPolicy[] = ['archive', 'force', 'strict'];

export interface UndoSnapshot {
 destination?: 'delay' | 'reverb';
 address?: string;
 label?: string;
 value?: number;
 code?: string;
 values?: Record<string, number>;
 kind?: string;
 presetId?: string;
}

export interface UndoArchiveEntry {
 id: string;
 timestamp: string;
 action: 'set_send' | 'set_parameter' | 'replace_patch' | 'add_effect';
 channel: Selection['channel'];
 device: Selection['device'];
 reason: string;
 superseded: UndoSnapshot;
 restored: UndoSnapshot;
 restoreSuperseded: () => Promise<void>;
}

export interface UndoOptions {
 /**
  * How to handle an undo whose target changed after this command ran:
  * - 'archive' (default): capture the newer superseded state in the archive, then apply the undo.
  * - 'force': overwrite the newer state directly without archiving.
  * - 'strict': refuse the stale undo with an error.
  */
 onStale?: StaleUndoPolicy;
 onArchive?: (entry: UndoArchiveEntry) => void;
}

export interface UndoOutcome {
 stale: boolean;
 archived?: UndoArchiveEntry;
}

export type UndoFn = (options?: UndoOptions) => Promise<UndoOutcome>;

export interface MusicHost {
 engine: AudioEngine;
 project: Project;
 projectId: string;
 generation: string;
 ready: boolean;
 busy: boolean;
 notify: () => void;
 setBusy: (busy: boolean) => void;
 instrumentChanged: (index: number, code: string) => void;
 undoPolicy?: StaleUndoPolicy;
 undoArchive?: UndoArchiveEntry[];
 onArchive?: (entry: UndoArchiveEntry) => void;
}

function makeArchiveId(): string {
 return globalThis.crypto?.randomUUID?.() ?? `archive-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function resolvePolicy(host: MusicHost, options?: UndoOptions): StaleUndoPolicy {
 return options?.onStale ?? host.undoPolicy ?? 'archive';
}

function recordArchive(host: MusicHost, options: UndoOptions | undefined, entry: UndoArchiveEntry): UndoArchiveEntry {
 host.undoArchive?.push(entry);
 host.onArchive?.(entry);
 options?.onArchive?.(entry);
 return entry;
}

export async function executeMusicCommand(
 host: MusicHost,
 selection: Selection,
 command: MusicCommand,
): Promise<{result: unknown; undo?: UndoFn; selection?: Selection}> {
 const {engine, project, ready} = host;
 const target = selection.channel;
 if (typeof target === 'number' && !project.tracks[target]) throw Error('Track no longer exists');
 if (!ready || !engine.effects) throw Error('Enable audio first');
 if (host.busy) throw Error('A device is compiling. Try again when it finishes.');
 const rack = engine.effects;
 if (command.action === 'set_parameter') {
  const voice = typeof target === 'number' ? engine.voices[target] : undefined;
  const candidates = [
   ...(voice ? [{id: 'instrument', controls: engine.describe(voice.node)}] : []),
   ...(rack.chain(target)?.effects.map(d => ({id: d.id, controls: d.controls})) ?? []),
  ];
  const resolved = resolveParameterTarget(selection, command.address, candidates);
  selection = resolved.selection;
  command = {...command, address: resolved.address};
 }
 if (command.action === 'replace_patch' && selection.device === 'channel' && typeof target === 'number') {
  selection = {...selection, device: 'instrument'};
 }
 const device = selection.device === 'channel' || selection.device === 'instrument'
  ? undefined
  : rack.chain(target)?.effects.find(d => d.id === selection.device);
 if (selection.device !== 'channel' && selection.device !== 'instrument' && !device) {
  throw Error('The selected patch was removed. Select a patch again.');
 }
 const refresh = () => host.notify();
 async function structural(fn: () => Promise<void>) {
  host.setBusy(true);
  try { await fn(); } finally { host.setBusy(false); refresh(); }
 }

 if (command.action === 'set_send') {
  const index = sendTarget(selection);
  const kind = command.destination;
  if (kind !== 'delay' && kind !== 'reverb') throw Error('Choose delay or reverb');
  const amount = finiteRange(command.amount, 0, 1);
  const before = rack.tracks[index].amounts[kind];
  rack.setSend(index, kind, amount);
  refresh();
  return {
   selection: {channel: index, device: 'channel'},
   result: {trackId: project.tracks[index].id, destination: kind, before, amount},
   undo: async (options?: UndoOptions): Promise<UndoOutcome> => {
    const trackSend = rack.tracks[index];
    if (!trackSend) throw Error('Track no longer exists.');
    const current = trackSend.amounts[kind];
    const stale = current !== amount;
    const policy = resolvePolicy(host, options);
    let archived: UndoArchiveEntry | undefined;
    if (stale) {
     if (policy === 'strict') {
      throw Error('Send changed since this action; undo would overwrite a newer edit.');
     }
     if (policy === 'archive') {
      archived = recordArchive(host, options, {
       id: makeArchiveId(),
       timestamp: new Date().toISOString(),
       action: 'set_send',
       channel: index,
       device: 'channel',
       reason: 'Send amount changed since this action.',
       superseded: {destination: kind, value: current},
       restored: {destination: kind, value: before},
       restoreSuperseded: async () => {
        if (!rack.tracks[index]) throw Error('Track no longer exists.');
        rack.setSend(index, kind, current);
        refresh();
       },
      });
     }
    }
    rack.setSend(index, kind, before);
    refresh();
    return {stale, ...(archived ? {archived} : {})};
   },
  };
 }

 if (command.action === 'set_parameter') {
  const index = typeof target === 'number' ? target : -1;
  const voice = engine.voices[index];
  const controls = device?.controls ?? (voice ? engine.describe(voice.node) : []);
  const control = controls.find(c => c.address === command.address);
  if (!control) throw Error('Unknown parameter address. Inspect the selected patch first.');
  if (device?.wetOnly && control.label === 'Mix') {
   throw Error('Return effects must stay 100% wet. Use the track send amount.');
  }
  const originalCode = device?.code ?? voice.code;
  const value = finiteRange(command.value, control.min, control.max);
  const before = device ? device.values[control.address] : voice.values[control.address] ?? control.init;
  const applyValue = (activeDevice: typeof device, n: number) => {
   if (activeDevice) rack.setParameter(activeDevice, control.address, n);
   else engine.setParameter(index, control.address, n);
   refresh();
  };
  applyValue(device, value);
  return {
   selection,
   result: {channel: target, device: selection.device, parameter: control.label, before, value},
   undo: async (options?: UndoOptions): Promise<UndoOutcome> => {
    const policy = resolvePolicy(host, options);
    const activeDevice = device ? rack.chain(target)?.effects.find(d => d.id === device.id) : undefined;
    const activeVoice = device ? undefined : engine.voices[index];
    if (device && !activeDevice) throw Error('The selected effect was removed.');
    if (!device && !activeVoice) throw Error('Track no longer exists.');
    const activeControls = activeDevice ? activeDevice.controls : engine.describe(activeVoice!.node);
    const activeControl = activeControls.find(c => c.address === control.address);
    const patchReplaced = activeDevice
     ? activeDevice !== device || activeDevice.code !== originalCode
     : activeVoice !== voice || activeVoice!.code !== originalCode;
    if (patchReplaced && !activeControl) {
     throw Error(
      policy === 'strict'
       ? 'The selected patch has been replaced.'
       : `The selected patch was replaced and no longer exposes ${control.label}.`,
     );
    }
    const current = activeDevice
     ? activeDevice.values[control.address] ?? activeControl?.init
     : activeVoice!.values[control.address] ?? activeControl?.init;
    const stale = patchReplaced || current !== value;
    let archived: UndoArchiveEntry | undefined;
    if (stale) {
     if (policy === 'strict') {
      throw Error(patchReplaced ? 'The selected patch has been replaced.' : 'Parameter changed since this action.');
     }
     if (policy === 'archive' && current !== undefined) {
      archived = recordArchive(host, options, {
       id: makeArchiveId(),
       timestamp: new Date().toISOString(),
       action: 'set_parameter',
       channel: target,
       device: selection.device,
       reason: patchReplaced
        ? 'Patch was replaced since this action (parameter still present).'
        : 'Parameter changed since this action.',
       superseded: {address: control.address, label: control.label, value: current},
       restored: {address: control.address, label: control.label, value: before},
       restoreSuperseded: async () => {
        if (device) {
         const live = rack.chain(target)?.effects.find(d => d.id === device.id);
         if (!live) throw Error('The selected effect was removed.');
         rack.setParameter(live, control.address, current);
        } else {
         if (!engine.voices[index]) throw Error('Track no longer exists.');
         engine.setParameter(index, control.address, current);
        }
        refresh();
       },
      });
     }
    }
    applyValue(activeDevice, before);
    return {stale, ...(archived ? {archived} : {})};
   },
  };
 }

 if (command.action === 'add_effect') {
  const kind = command.kind;
  if (!kind || ![...libraryKinds, 'custom'].includes(kind)) throw Error('Select an effect kind from the library');
  if (kind === 'custom' && (typeof command.code !== 'string' || command.code.length < 10 || command.code.length > 60000)) {
   throw Error('Custom effect requires Faust source, 10–60000 characters.');
  }
  let id = '';
  let addedCode = '';
  let addedValues: Record<string, number> = {};
  await structural(async () => {
   const added = await engine.addEffect(target, kind, command.code, command.presetId);
   id = added.id;
   addedCode = added.code;
   addedValues = {...added.values};
  });
  return {
   selection: {channel: target, device: id},
   result: {channel: target, kind, presetId: command.presetId, deviceId: id, position: 'end of chain'},
   undo: async (options?: UndoOptions): Promise<UndoOutcome> => {
    const policy = resolvePolicy(host, options);
    const live = rack.chain(target)?.effects.find(d => d.id === id);
    if (!live) {
     if (policy === 'strict') throw Error('The added effect was already removed.');
     return {stale: true};
    }
    const modified = live.code !== addedCode
     || Object.keys(live.values).some(k => live.values[k] !== addedValues[k]);
    let archived: UndoArchiveEntry | undefined;
    if (modified) {
     if (policy === 'strict') throw Error('Added effect was edited since this action.');
     if (policy === 'archive') {
      const savedCode = live.code;
      const savedValues = {...live.values};
      archived = recordArchive(host, options, {
       id: makeArchiveId(),
       timestamp: new Date().toISOString(),
       action: 'add_effect',
       channel: target,
       device: id,
       reason: 'Added effect was edited before being removed by undo.',
       superseded: {kind, presetId: command.presetId, code: savedCode, values: savedValues},
       restored: {},
       restoreSuperseded: async () => structural(async () => {
        const restored = await engine.addEffect(target, kind, savedCode, command.presetId);
        for (const c of restored.controls) {
         const n = savedValues[c.address];
         if (n !== undefined) rack.setParameter(restored, c.address, n);
        }
       }),
      });
     }
    }
    await structural(async () => { await engine.removeEffect(target, id); });
    return {stale: modified, ...(archived ? {archived} : {})};
   },
  };
 }

 if (command.action === 'replace_patch') {
  if (selection.device === 'channel') throw Error('Select an instrument or effect patch first.');
  const code = command.code;
  if (typeof code !== 'string' || code.length < 10 || code.length > 60000) {
   throw Error('Expected Faust DSP source (10–60000 characters).');
  }
  const index = typeof target === 'number' ? target : -1;
  const before = device?.code ?? engine.voices[index]?.code;
  if (!before) throw Error('No active DSP source');
  const beforeValues = {...(device?.values ?? engine.voices[index]?.values)};
  const applyPatch = async (source: string, savedValues: Record<string, number>) => {
   await structural(async () => {
    if (device) {
     await engine.replaceEffect(target, device.id, source);
     const restored = rack.chain(target)?.effects.find(d => d.id === device.id);
     if (restored) {
      for (const c of restored.controls) {
       const n = savedValues[c.address];
       if (n !== undefined) rack.setParameter(restored, c.address, n);
      }
     }
    } else {
     await engine.replaceInstrument(index, source);
     host.instrumentChanged(index, source);
     for (const c of engine.describe(engine.voices[index].node)) {
      const n = savedValues[c.address];
      if (n !== undefined) engine.setParameter(index, c.address, n);
     }
    }
   });
  };
  await structural(async () => {
   if (device) await engine.replaceEffect(target, device.id, code);
   else {
    await engine.replaceInstrument(index, code);
    host.instrumentChanged(index, code);
   }
  });
  return {
   selection,
   result: {
    channel: target,
    device: selection.device,
    name: declaredPatchName(code) ?? (device ? 'Custom Faust effect' : 'Custom Faust instrument'),
    compiled: true,
   },
   undo: async (options?: UndoOptions): Promise<UndoOutcome> => {
    const policy = resolvePolicy(host, options);
    const activeDevice = device ? rack.chain(target)?.effects.find(d => d.id === device.id) : undefined;
    const activeVoice = device ? undefined : engine.voices[index];
    if (device && !activeDevice) throw Error('The selected effect was removed.');
    if (!device && !activeVoice) throw Error('Track no longer exists.');
    const activeCode = device ? activeDevice!.code : activeVoice!.code;
    const activeValues = {...(device ? activeDevice!.values : activeVoice!.values)};
    const stale = activeCode !== code;
    let archived: UndoArchiveEntry | undefined;
    if (stale) {
     if (policy === 'strict') throw Error('Patch changed since this action.');
     if (policy === 'archive') {
      archived = recordArchive(host, options, {
       id: makeArchiveId(),
       timestamp: new Date().toISOString(),
       action: 'replace_patch',
       channel: target,
       device: selection.device,
       reason: 'Patch source changed since this action.',
       superseded: {code: activeCode, values: activeValues},
       restored: {code: before, values: {...beforeValues}},
       restoreSuperseded: async () => { await applyPatch(activeCode, activeValues); },
      });
     }
    }
    await applyPatch(before, beforeValues);
    return {stale, ...(archived ? {archived} : {})};
   },
  };
 }

 throw Error('Unknown music command');
}
