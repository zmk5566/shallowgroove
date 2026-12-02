import type {Track} from './project.ts';

export type AudioInputMode = 'stereo' | 'left' | 'right';
export type OscExpressionMode = 'auto' | 'param' | 'cc' | 'velocity' | 'none';

export interface TrackMidiInput {
 kind: 'midi';
 deviceId?: string;
 channel?: number;
 transpose?: number;
}

export interface TrackOscInput {
 kind: 'osc';
 preset?: string;
 name?: string;
 endpointId?: string;
 address: string;
 pitchArg: number;
 gateArg: number;
 gateThreshold?: number;
 breathArg?: number;
 breathMin?: number;
 breathMax?: number;
 legato?: boolean;
 transpose?: number;
 velocity?: number;
 expressionMode?: OscExpressionMode;
 expressionDevice?: string;
 expressionAddress?: string;
 expressionCc?: number;
 expressionMin?: number;
 expressionMax?: number;
 stageTouchesStartArg?: number;
}

export interface TrackAudioInput {
 kind: 'audio';
 channelMode?: AudioInputMode;
 inputGain?: number;
}

export type TrackInput = TrackMidiInput | TrackOscInput | TrackAudioInput;

export interface OscInputPreset {
 id: string;
 name: string;
 nameZh?: string;
 builtin?: boolean;
 input: TrackOscInput;
}

export const BUILTIN_OSC_INPUT_PRESETS: readonly OscInputPreset[] = [
 {
  id: 'cyhulu',
  name: 'CyHulu Flute (OSC · D key)',
  nameZh: 'CyHulu 葫芦丝（OSC · 原调 D）',
  builtin: true,
  input: {
   kind: 'osc',
   preset: 'cyhulu',
   name: 'CyHulu Flute',
   endpointId: 'cyhulu',
   address: '/cyhulu/flute',
   pitchArg: 0,
   gateArg: 1,
   gateThreshold: 0.5,
   breathArg: 2,
   breathMin: 0,
   breathMax: 1,
   legato: true,
   transpose: 0,
   velocity: 100,
   expressionMode: 'auto',
   expressionCc: 2,
   expressionMin: 0,
   expressionMax: 1,
   stageTouchesStartArg: 3,
  },
 },
 {
  id: 'cyhulu-b',
  name: 'CyHulu E-Plug (OSC · B key −3st)',
  nameZh: 'CyHulu 电子塞（OSC · B调 −3半音）',
  builtin: true,
  input: {
   kind: 'osc',
   preset: 'cyhulu-b',
   name: 'CyHulu E-Plug (B)',
   endpointId: 'cyhulu',
   address: '/cyhulu/flute',
   pitchArg: 0,
   gateArg: 1,
   gateThreshold: 0.5,
   breathArg: 2,
   breathMin: 0,
   breathMax: 1,
   legato: true,
   transpose: -3,
   velocity: 108,
   expressionMode: 'auto',
   expressionCc: 2,
   expressionMin: 0,
   expressionMax: 1,
   stageTouchesStartArg: 3,
  },
 },
 {
  id: 'generic',
  name: 'Generic OSC Instrument',
  nameZh: '通用 OSC 乐器',
  builtin: true,
  input: {
   kind: 'osc',
   preset: 'generic',
   name: 'OSC Instrument',
   endpointId: 'default',
   address: '/instrument/note',
   pitchArg: 0,
   gateArg: 1,
   gateThreshold: 0.5,
   breathArg: 2,
   breathMin: 0,
   breathMax: 1,
   legato: true,
   transpose: 0,
   velocity: 100,
   expressionMode: 'auto',
   expressionCc: 2,
   expressionMin: 0,
   expressionMax: 1,
  },
 },
];

const CUSTOM_PRESETS_KEY = 'shallowgroove.oscInputPresets.v1';

export function defaultTrackInput(track: Pick<Track, 'kind' | 'input'>): TrackInput {
 if (track.kind === 'audio') {
  if (track.input?.kind === 'audio') return track.input;
  return {kind: 'audio', channelMode: 'stereo', inputGain: 1};
 }
 if (track.input && track.input.kind !== 'audio') return track.input;
 return {kind: 'midi'};
}

export function presetOscInput(id: string, customPresets: readonly OscInputPreset[] = []): TrackOscInput {
 const found = [...BUILTIN_OSC_INPUT_PRESETS, ...customPresets].find(p => p.id === id) ?? BUILTIN_OSC_INPUT_PRESETS[0];
 return {...found.input};
}

export function trackInputBadge(track: Pick<Track, 'kind' | 'input'>, zh: boolean): string {
 const input = defaultTrackInput(track);
 if (input.kind === 'audio') {
  if (input.channelMode === 'left') return zh ? '麦 L' : 'MIC L';
  if (input.channelMode === 'right') return zh ? '麦 R' : 'MIC R';
  return zh ? '音频' : 'MIC';
 }
 if (input.kind === 'osc') {
  if (input.name?.trim()) return `OSC · ${input.name.trim()}`;
  return `OSC · ${input.address || '/osc'}`;
 }
 return input.deviceId ? 'MIDI*' : 'MIDI';
}

export function loadCustomOscPresets(): OscInputPreset[] {
 try {
  const raw = localStorage.getItem(CUSTOM_PRESETS_KEY);
  if (!raw) return [];
  const parsed = JSON.parse(raw);
  if (!Array.isArray(parsed)) return [];
  return parsed.filter((p): p is OscInputPreset =>
   Boolean(p && typeof p.id === 'string' && typeof p.name === 'string' && p.input?.kind === 'osc' && typeof p.input.address === 'string')
  );
 } catch {
  return [];
 }
}

export function saveCustomOscPreset(name: string, input: TrackOscInput): OscInputPreset[] {
 const trimmed = name.trim();
 if (!trimmed) return loadCustomOscPresets();
 const existing = loadCustomOscPresets();
 const id = 'custom-' + trimmed.toLowerCase().replace(/[^a-z0-9\u4e00-\u9fa5]+/g, '-').replace(/^-|-$/g, '') || ('custom-' + Date.now());
 const entry: OscInputPreset = {
  id,
  name: trimmed,
  builtin: false,
  input: {...input, preset: id, name: trimmed},
 };
 const next = [...existing.filter(p => p.id !== id), entry];
 try { localStorage.setItem(CUSTOM_PRESETS_KEY, JSON.stringify(next)); } catch {}
 return next;
}

export function deleteCustomOscPreset(id: string): OscInputPreset[] {
 const next = loadCustomOscPresets().filter(p => p.id !== id);
 try { localStorage.setItem(CUSTOM_PRESETS_KEY, JSON.stringify(next)); } catch {}
 return next;
}

export function validateTrackInput(input: unknown, trackKind?: Track['kind']) {
 if (input === undefined) return;
 const fail = () => { throw Error('Invalid ShallowGroove track input'); };
 const finite = (n: unknown, min: number, max: number) => typeof n === 'number' && Number.isFinite(n) && n >= min && n <= max;
 if (!input || typeof input !== 'object') fail();
 const value = input as Record<string, unknown>;
 if (value.kind === 'audio') {
  if (trackKind !== 'audio') fail();
  if (value.channelMode !== undefined && !['stereo', 'left', 'right'].includes(String(value.channelMode))) fail();
  if (value.inputGain !== undefined && !finite(value.inputGain, 0, 8)) fail();
  return;
 }
 if (value.kind === 'midi') {
  if (trackKind === 'audio') fail();
  if (value.deviceId !== undefined && (typeof value.deviceId !== 'string' || value.deviceId.length > 512)) fail();
  if (value.channel !== undefined && (!Number.isInteger(value.channel) || !finite(value.channel, 0, 16))) fail();
  if (value.transpose !== undefined && (!Number.isInteger(value.transpose) || !finite(value.transpose, -48, 48))) fail();
  return;
 }
 if (value.kind === 'osc') {
  if (trackKind === 'audio') fail();
  if (typeof value.address !== 'string' || value.address.length > 256) fail();
  if (value.endpointId !== undefined && (typeof value.endpointId !== 'string' || value.endpointId.length > 128)) fail();
  if (value.preset !== undefined && (typeof value.preset !== 'string' || value.preset.length > 128)) fail();
  if (value.name !== undefined && (typeof value.name !== 'string' || value.name.length > 128)) fail();
  if (!Number.isInteger(value.pitchArg) || !finite(value.pitchArg, 0, 31)) fail();
  if (!Number.isInteger(value.gateArg) || !finite(value.gateArg, -1, 31)) fail();
  if (value.gateThreshold !== undefined && !finite(value.gateThreshold, -1e6, 1e6)) fail();
  if (value.breathArg !== undefined && (!Number.isInteger(value.breathArg) || !finite(value.breathArg, -1, 31))) fail();
  if (value.breathMin !== undefined && !finite(value.breathMin, -1e6, 1e6)) fail();
  if (value.breathMax !== undefined && !finite(value.breathMax, -1e6, 1e6)) fail();
  if (value.legato !== undefined && typeof value.legato !== 'boolean') fail();
  if (value.transpose !== undefined && (!Number.isInteger(value.transpose) || !finite(value.transpose, -48, 48))) fail();
  if (value.velocity !== undefined && (!Number.isInteger(value.velocity) || !finite(value.velocity, 1, 127))) fail();
  if (value.expressionMode !== undefined && !['auto', 'param', 'cc', 'velocity', 'none'].includes(String(value.expressionMode))) fail();
  if (value.expressionDevice !== undefined && (typeof value.expressionDevice !== 'string' || value.expressionDevice.length > 128)) fail();
  if (value.expressionAddress !== undefined && (typeof value.expressionAddress !== 'string' || value.expressionAddress.length > 256)) fail();
  if (value.expressionCc !== undefined && (!Number.isInteger(value.expressionCc) || !finite(value.expressionCc, 0, 127))) fail();
  if (value.expressionMin !== undefined && !finite(value.expressionMin, 0, 1)) fail();
  if (value.expressionMax !== undefined && !finite(value.expressionMax, 0, 1)) fail();
  if (value.stageTouchesStartArg !== undefined && (!Number.isInteger(value.stageTouchesStartArg) || !finite(value.stageTouchesStartArg, -1, 31))) fail();
  return;
 }
 fail();
}
