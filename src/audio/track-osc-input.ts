import type {OscArgument,OscMessage} from '../hardware/performance-signals.ts';
import type {Track} from '../model/project.ts';
import type {TrackOscInput} from '../model/track-input.ts';

export interface TrackOscActivity {
 trackId: string;
 rawNote: number | null;
 pitch: number | null;
 gate: boolean;
 breath: number;
 touches: boolean[] | null;
 atMs: number;
}

export interface LiveHulusiSnapshot {
 note: number | null;
 gate: boolean;
 breath: number;
 touches: boolean[] | null;
 atMs: number;
}

interface HeldVoice {
 trackIndex: number;
 channel: number;
 pitch: number;
}

export interface TrackOscContext {
 tracks: readonly Track[];
 armedTrackId: string | null;
 performanceMode: boolean;
 nowMs?: number;
 sendMidi: (trackIndex: number, data: number[], recordable: boolean) => void;
 setExpression?: (trackIndex: number, input: TrackOscInput, normalized: number) => void;
}

const clamp = (n: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, n));

function numericArg(arg: OscArgument | undefined): number | null {
 if (typeof arg === 'number' && Number.isFinite(arg)) return arg;
 if (typeof arg === 'boolean') return arg ? 1 : 0;
 return null;
}

function readTouches(args: readonly OscArgument[], startArg: number): boolean[] | null {
 if (startArg < 0 || args.length < startArg + 7) return null;
 const out: boolean[] = [];
 for (let i = 0; i < 7; i++) {
  const v = args[startArg + i];
  if (v === null || v === undefined) return null;
  if (typeof v === 'boolean') out.push(v);
  else if (typeof v === 'number' && Number.isFinite(v)) out.push(v > 0.5);
  else return null;
 }
 return out;
}

export class TrackOscRouter {
 private held = new Map<string, HeldVoice>();
 private activities = new Map<string, TrackOscActivity>();
 private latestCyHulu: LiveHulusiSnapshot | null = null;
 private liveNotes = new Map<string, number>();

 activity(trackId: string, nowMs = Date.now(), staleMs = 2000): TrackOscActivity | null {
  const rec = this.activities.get(trackId);
  if (!rec || nowMs - rec.atMs > staleMs) return null;
  return rec;
 }

 liveHulusi(nowMs = Date.now(), staleMs = 450): LiveHulusiSnapshot | null {
  if (!this.latestCyHulu || nowMs - this.latestCyHulu.atMs > staleMs) return null;
  return this.latestCyHulu;
 }

 activePitch(trackId: string): number | null {
  return this.liveNotes.get(trackId) ?? null;
 }

 activeTrackNotes(): Record<string, number> {
  const out: Record<string, number> = {};
  for (const [id, pitch] of this.liveNotes) out[id] = pitch;
  return out;
 }

 private releaseTrack(trackId: string, sendMidi: (trackIndex: number, data: number[], recordable: boolean) => void) {
  const voice = this.held.get(trackId);
  if (!voice) return;
  this.held.delete(trackId);
  this.liveNotes.delete(trackId);
  sendMidi(voice.trackIndex, [0x80 | (voice.channel & 15), voice.pitch, 0], false);
 }

 sync(ctx: TrackOscContext) {
  const active = new Map<string, {index: number; channel: number}>();
  if (!ctx.performanceMode) {
   ctx.tracks.forEach((track, index) => {
    if (track.kind === 'audio' || track.input?.kind !== 'osc') return;
    if (!track.monitor && ctx.armedTrackId !== track.id) return;
    active.set(track.id, {index, channel: track.midi_channel - 1});
   });
  }
  for (const [trackId, voice] of [...this.held]) {
   const target = active.get(trackId);
   if (!target || target.index !== voice.trackIndex || target.channel !== voice.channel) {
    this.releaseTrack(trackId, ctx.sendMidi);
   }
  }
 }

 releaseAll(sendMidi: (trackIndex: number, data: number[], recordable: boolean) => void) {
  for (const trackId of [...this.held.keys()]) this.releaseTrack(trackId, sendMidi);
 }

 receive(msg: OscMessage, ctx: TrackOscContext) {
  const nowMs = ctx.nowMs ?? Date.now();
  const msgEndpoint = msg.endpointId ?? 'default';

  // Always capture live /cyhulu/flute sensor state for 3D stage telemetry (works even during acoustic mic monitoring!).
  if (msgEndpoint === 'cyhulu' && msg.address === '/cyhulu/flute') {
   const noteVal = numericArg(msg.args[0]);
   const gateVal = numericArg(msg.args[1]);
   const breathVal = numericArg(msg.args[2]);
   const touches = readTouches(msg.args, 3);
   const gate = (gateVal ?? 0) >= 0.5;
   const note = gate && noteVal !== null && noteVal > 0 ? clamp(Math.round(noteVal), 0, 127) : null;
   this.latestCyHulu = {
    note,
    gate,
    breath: breathVal !== null ? clamp(breathVal, 0, 1) : 0,
    touches,
    atMs: nowMs,
   };
  }

  if (ctx.performanceMode) {
   this.releaseAll(ctx.sendMidi);
   return;
  }

  for (let i = 0; i < ctx.tracks.length; i++) {
   const track = ctx.tracks[i];
   if (track.kind === 'audio' || track.input?.kind !== 'osc') continue;
   const input = track.input;
   const targetEndpoint = input.endpointId ?? 'default';
   if (targetEndpoint !== msgEndpoint || input.address !== msg.address) continue;

   const rawPitch = numericArg(msg.args[input.pitchArg]);
   const gateThreshold = input.gateThreshold ?? 0.5;
   const gate = input.gateArg >= 0
    ? ((numericArg(msg.args[input.gateArg]) ?? 0) >= gateThreshold)
    : (rawPitch !== null && rawPitch > 0);

   let normalizedBreath: number | null = null;
   if (input.breathArg !== undefined && input.breathArg >= 0) {
    const rawBreath = numericArg(msg.args[input.breathArg]);
    if (rawBreath !== null) {
     const bMin = input.breathMin ?? 0;
     const bMax = input.breathMax ?? 1;
     const span = Math.abs(bMax - bMin) > 1e-9 ? (bMax - bMin) : 1;
     normalizedBreath = clamp((rawBreath - bMin) / span, 0, 1);
    }
   }

   const touches = input.stageTouchesStartArg !== undefined && input.stageTouchesStartArg >= 0
    ? readTouches(msg.args, input.stageTouchesStartArg)
    : null;

   const transposed = gate && rawPitch !== null && rawPitch > 0
    ? clamp(Math.round(rawPitch + (input.transpose ?? 0)), 0, 127)
    : null;

   this.activities.set(track.id, {
    trackId: track.id,
    rawNote: rawPitch !== null && rawPitch > 0 ? Math.round(rawPitch) : null,
    pitch: transposed,
    gate,
    breath: normalizedBreath ?? 0,
    touches,
    atMs: nowMs,
   });

   if (touches && msg.address !== '/cyhulu/flute') {
    this.latestCyHulu = {
     note: transposed,
     gate,
     breath: normalizedBreath ?? 0,
     touches,
     atMs: nowMs,
    };
   }

   // Only route audio/MIDI when the track is monitored (IN) or armed for recording.
   const isMonitored = Boolean(track.monitor);
   const isArmed = ctx.armedTrackId === track.id;
   if (!isMonitored && !isArmed) {
    if (this.held.has(track.id)) this.releaseTrack(track.id, ctx.sendMidi);
    continue;
   }

   const ch = (track.midi_channel - 1) & 15;
   const exprMin = clamp(input.expressionMin ?? 0, 0, 1);
   const exprMax = clamp(input.expressionMax ?? 1, 0, 1);
   const scaledExpr = normalizedBreath !== null
    ? clamp(exprMin + (exprMax - exprMin) * normalizedBreath, 0, 1)
    : null;

   const velocity = input.expressionMode === 'velocity' && scaledExpr !== null
    ? clamp(Math.round(1 + 126 * scaledExpr), 1, 127)
    : clamp(Math.round(input.velocity ?? 100), 1, 127);

   const current = this.held.get(track.id);
   const recordable = isArmed;

   if (transposed !== null) {
    if (!current) {
     ctx.sendMidi(i, [0x90 | ch, transposed, velocity], recordable);
     this.held.set(track.id, {trackIndex: i, channel: ch, pitch: transposed});
     this.liveNotes.set(track.id, transposed);
    } else if (current.pitch !== transposed && input.legato !== false) {
     ctx.sendMidi(i, [0x80 | current.channel, current.pitch, 0], recordable);
     ctx.sendMidi(i, [0x90 | ch, transposed, velocity], recordable);
     this.held.set(track.id, {trackIndex: i, channel: ch, pitch: transposed});
     this.liveNotes.set(track.id, transposed);
    }
   } else if (current) {
    ctx.sendMidi(i, [0x80 | current.channel, current.pitch, 0], recordable);
    this.held.delete(track.id);
    this.liveNotes.delete(track.id);
   }

   if (scaledExpr !== null && input.expressionMode !== 'none' && input.expressionMode !== 'velocity') {
    ctx.setExpression?.(i, input, scaledExpr);
   }
  }
 }
}
