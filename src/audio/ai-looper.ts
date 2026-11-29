import type { LooperPhrase, LooperRequest } from '../assistant/looper-phrase.ts';
import { LooperScore, summarizeScore } from './looper-score.ts';
export type { LooperPhrase, LooperRequest } from '../assistant/looper-phrase.ts';

export type LooperSettings = {
  kind: 'ai-accompaniment' | 'ai-call-response';
  context: string;
  bpm: number;
  barBeats: number;
  beat: number;
  velocityScale?: number;
  countInBeatUnit?: number; // Quarter notes per metrical beat of the opening count-in.
  humanBars?: number;
  replyBars?: number;
  quantize?: 'off' | '1/16' | '1/8T';
};
type Request = (args: LooperRequest, signal: AbortSignal, onPhrase: (phrase: LooperPhrase) => void) => Promise<void>;
export type LooperStatus = 'off' | 'counting' | 'buffering' | 'playing' | 'listening' | 'resting';
export type LooperState = { on: boolean; status: LooperStatus; preview: string; error?: string; requesting: boolean; bufferedBars: number; countRemaining?: number; locked: boolean };
const clamp = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n));
const midi = (n: number) => Math.round(clamp(n, 0, 127));
const EPS = 1e-7;
const LOW = 2;
const HIGH = 4;

function fitPhrase(phrase: LooperPhrase, length: number): LooperPhrase {
  const notes = phrase.notes.filter(n => [n.at, n.dur, n.pitch, n.vel].every(Number.isFinite)
    && n.at >= 0 && n.at < length && n.dur > 0 && n.vel > 0)
    .map(n => ({ at: n.at, pitch: midi(n.pitch), dur: Math.min(n.dur, length - n.at), vel: midi(n.vel) }))
    .sort((a, b) => a.at - b.at);
  const expression = phrase.expression?.filter(p => Number.isFinite(p.at) && Number.isFinite(p.value)
    && p.at >= 0 && p.at <= length).map(p => ({ at: p.at, value: midi(p.value) })).sort((a, b) => a.at - b.at);
  return { beats: length, notes, expression };
}

type Score = ReturnType<LooperScore['describe']>;
type Round = { turn:number; call:Score; reply:Score };
type Turn = {
  index:number; ordinal:number; start:number; answer:number; end:number;
  beats:number; count:number; phrases:(LooperPhrase|undefined)[];
  prepared:boolean; nextRequest:number; segment:number; skipped:boolean;
  context?:string; call?:Score;
};

export class AiLooper {
  private readonly request: Request;
  private readonly emit: (data: number[]) => void;
  private settings?: LooperSettings;
  private on = false;
  private locked = false;
  private preview = '';
  private error?: string;
  private status: LooperStatus = 'off';
  private pending = new Map<AbortController, {expires: number; started?: number}>();
  private retryAt = 0;
  private retryBars = 1;
  private queue: LooperPhrase[] = [];
  private playback?: { phrase: LooperPhrase; start: number; next: number };
  private sounding = new Map<number, number>();
  private lastCC?: number;
  expression?: number;
  private origin = 0;
  private countEnd?: number;
  private turn?:Turn;
  private rounds:Round[] = [];
  private nextTurn=1;
  private player = new LooperScore();
  private performed = new LooperScore();
  private latencyMs = 850;
  private readonly now:()=>number;
  private history: { beat: number; data: number[] }[] = [];
  private lastBar?: LooperPhrase;
  private lastAnswer: (LooperPhrase | undefined)[] = [];
  private held = new Map<number, number>();
  private inputCC11?: number;
  private soundedBar = -1;
  private recentBars: LooperPhrase[] = [];
  private nextStart?: number;

  constructor(request: Request, emit: (data: number[]) => void, now=()=>performance.now()) {
    this.request = request;
    this.now = now;
    this.emit = data=>{
      if(this.settings?.kind==='ai-call-response')this.performed.input(data,this.settings.beat);
      emit(data);
    };
  }

  get state(): LooperState {
    const s = this.settings;
    const countRemaining = s?.countInBeatUnit && this.countEnd !== undefined
      ? Math.min(Math.round(s.barBeats / s.countInBeatUnit), Math.ceil((this.countEnd - s.beat) / s.countInBeatUnit - EPS)) : undefined;
    return { countRemaining, on: this.on, status: this.status, preview: this.preview, error: this.error, requesting: this.pending.size > 0,
      bufferedBars: this.on && this.settings?.kind === 'ai-accompaniment' ? this.queue.length + Number(!!this.playback) : 0, locked: this.locked };
  }

  update(settings: LooperSettings) {
    if (![settings.beat, settings.barBeats, settings.bpm].every(Number.isFinite) || settings.barBeats <= 0 || settings.bpm <= 0) return;
    const old = this.settings;
    this.settings = { ...settings };
    if (!this.on) return;
    if (old && (old.kind !== settings.kind || old.barBeats !== settings.barBeats ||
      old.humanBars !== settings.humanBars || old.replyBars !== settings.replyBars || settings.beat < old.beat - EPS)) {
      const counting = this.countEnd !== undefined;
      this.reset();
      if (counting) this.startCountIn();
    } else if (old && old.context !== settings.context && !this.locked && settings.kind === 'ai-accompaniment') {
      this.cancel();
      this.queue = [];
      this.recentBars = this.playback ? [this.playback.phrase] : [];
      this.retryAt = settings.beat;
    }
    this.tick();
  }

  action(action: 'toggle' | 'lock' | 'skip') {
    if (!this.settings) return;
    if (action === 'toggle') {
      this.on = !this.on;
      this.locked = false;
      this.reset();
      if (this.on) { this.startCountIn(); this.tick(); }
      return;
    }
    if (!this.on || this.countEnd !== undefined) return;
    if (action === 'lock') {
      this.locked = !this.locked;
      this.cancel();
      if (this.settings.kind === 'ai-accompaniment') {
        this.lastBar = this.playback?.phrase ?? this.queue[0] ?? this.lastBar;
        this.queue = [];
      } else if (this.locked && this.turn?.phrases.some(Boolean)) {
        this.lastAnswer = this.turn!.phrases.slice();
      }
      this.retryAt = this.settings.beat;
    } else if (this.settings.kind === 'ai-accompaniment') {
      this.release();
      this.nextStart = Math.ceil(this.settings.beat - EPS);
      if (!this.queue.length && !this.locked) this.cancel();
      this.retryAt = this.settings.beat;
    } else {
      this.cancel();
      this.release();
      if(this.turn){
        this.turn.skipped=true;
        if(this.settings.beat>=this.turn.answer)this.status='resting';
      }
    }
    this.tick();
  }

  input(data: number[], beat: number) {
    if (beat + EPS < this.origin && this.settings?.countInBeatUnit) return;
    const type = data[0] & 0xf0;
    if (!this.on || !Number.isFinite(beat) || data.length < 3 || ![0x80, 0x90, 0xb0].includes(type)) return;
    if (type === 0xb0 && data[1] === 11) this.inputCC11 = data[2];
    if (this.settings?.kind === 'ai-call-response') {
      this.player.input(data,beat);
      const call = this.settings.barBeats*(this.settings.humanBars??1);
      const cycle = call+this.settings.barBeats*(this.settings.replyBars??1);
      const relativeBar = Math.floor((beat-this.origin)/cycle);
      const human = relativeBar>=0 && beat-this.origin-relativeBar*cycle<call;
      const key = (data[0] & 15) * 128 + data[1];
      if (type === 0xb0 && (data[1] === 120 || data[1] === 123)) {
        for (const held of this.held.keys()) {
          if (Math.floor(held / 128) === (data[0] & 15)) this.held.delete(held);
        }
      } else if (type === 0x90 && data[2] > 0) {
        this.held.set(key, data[2]);
        if (human) this.soundedBar = relativeBar;
      } else if ((type === 0x80 || type === 0x90) && this.held.delete(key) && human) {
        this.soundedBar = relativeBar;
      }
      return;
    }
    this.history.push({ beat, data: data.slice(0, 3) });
    if (this.history.length > 1024) {
      const cc = this.history.findIndex(e => (e.data[0] & 0xf0) === 0xb0);
      this.history.splice(cc < 0 ? 0 : cc, 1);
    }
  }

  resetClock() {
    if (!this.settings) return;
    const counting = this.countEnd !== undefined;
    const previous = this.playback?.phrase ?? this.lastBar;
    const queued = this.queue;
    this.settings = {...this.settings, beat: 0};
    this.reset();
    this.lastBar = previous;
    this.queue = queued;
    if (counting) this.startCountIn();
    if (this.on) this.tick();
  }

  dispose() {
    this.on = false;
    this.locked = false;
    this.reset();
  }

  private cancel() {
    for (const controller of this.pending.keys()) {
      this.pending.delete(controller);
      controller.abort();
    }
  }

  private release(clearExpression = true) {
    for (const pitch of this.sounding.keys()) this.emit([0x80, pitch, 0]);
    this.sounding.clear();
    this.playback = undefined;
    if (clearExpression) {this.expression = undefined;this.lastCC = undefined;}
  }

  private reset() {
    this.cancel();
    this.countEnd = undefined;
    this.release();
    this.queue = [];
    this.lastBar = undefined;
    this.lastAnswer = [];
    this.history = [];
    this.held.clear();
    this.inputCC11 = undefined;
    this.soundedBar = -1;
    this.recentBars = [];
    this.player.clear();
    this.performed.clear();
    this.turn = undefined;
    this.error = undefined;
    this.nextStart = undefined;
    const s = this.settings;
    this.origin = s ? Math.floor(s.beat / s.barBeats) * s.barBeats : 0;
    this.retryAt = s?.beat ?? 0;
    this.retryBars = 1;
    this.status = this.on ? 'buffering' : 'off';
  }

  private startCountIn() {
    const s = this.settings!;
    const unit = s.countInBeatUnit;
    if (!unit || unit <= 0) return;
    this.countEnd = Math.ceil(s.beat / unit - EPS) * unit + s.barBeats;
    this.origin = this.countEnd;
    this.status = 'counting';
  }

  private tick() {
    const s = this.settings!;
    if (this.countEnd !== undefined) {
      if (s.beat + EPS < this.countEnd) return;
      this.countEnd = undefined;
    }
    this.expireRequests(s.beat);
    if (s.kind === 'ai-accompaniment') this.accompaniment(s);
    else this.callResponse(s);
    this.render(s);
  }

  private generate(args: LooperRequest, expires: number, accept: (p: LooperPhrase) => void) {
    if (this.locked) return;
    const controller = new AbortController();
    const timing = { expires, started: this.settings?.kind === 'ai-call-response' ? this.now() : undefined };
    this.pending.set(controller, timing);
    const finish = () => {
      this.pending.delete(controller);
      controller.abort();
    };
    // The server bounds instructions separately from observed musical data.
    if (args.instruction.length > 4000) {
      args = { ...args, context: args.context + '\n' + args.instruction, instruction: args.instruction.split('.')[0] + '. Use the supplied performance history.' };
    }
    this.preview = JSON.stringify(args, null, 2);
    let count = 0;
    const onPhrase = (p: LooperPhrase) => {
      if (!this.pending.has(controller) || this.settings!.beat >= expires || count >= args.bars) return;
      if(timing.started!==undefined){
        const elapsed=Math.max(50,this.now()-timing.started);
        // Reserve a slow observed response immediately, and reduce the lead gradually.
        this.latencyMs=clamp(Math.max(elapsed,.8*this.latencyMs+.2*elapsed),250,15000);
        timing.started=undefined;
      }
      this.error=undefined;this.retryBars=1;
      accept(fitPhrase(p, args.beats));
      if (++count === args.bars) finish();
    };
    const failed = (reason: unknown) => {
      if (!this.pending.has(controller)) return;
      finish();
      // A provider failure ends this request only. Already scheduled notes keep their note-offs.
      const timing=this.settings!;
      if(timing.kind==='ai-accompaniment'){
        this.retryAt=Math.max(this.retryAt,timing.beat+timing.barBeats*this.retryBars);
        this.retryBars=Math.min(8,this.retryBars*2);
        if(!this.playback)this.status='resting';
      }
      this.error = reason instanceof Error ? reason.message : String(reason);
    };
    try {
      void this.request(args, controller.signal, onPhrase).catch(failed).finally(() => {
        this.pending.delete(controller);
      });
    } catch (error) {
      failed(error);
      this.pending.delete(controller);
    }
  }

  private accompaniment(s: LooperSettings) {

    if (this.playback && s.beat + EPS >= this.playback.start + this.playback.phrase.beats) {
      this.nextStart = this.playback.start + this.playback.phrase.beats;
      this.release(false);
    }
    // Discard elapsed buffered bars after a suspended audio callback.
    while (this.nextStart !== undefined && s.beat >= this.nextStart + s.barBeats && this.queue.length) {
      this.queue.shift();
      this.nextStart += s.barBeats;
    }
    if (this.nextStart === undefined && (this.queue.length >= LOW || (this.locked && this.lastBar))) {
      this.nextStart = Math.ceil(s.beat - EPS);
    }
    if (!this.playback && this.nextStart !== undefined && s.beat + EPS >= this.nextStart) {
      const bar = (!this.locked && this.queue.shift()) || this.lastBar;
      if (bar) {
        const elapsedBars = Math.floor(Math.max(0, s.beat - this.nextStart) / s.barBeats);
        this.playback = { phrase: bar, start: this.nextStart + elapsedBars * s.barBeats, next: 0 };
        this.lastBar = bar;
      }
    }
    this.status = this.playback ? 'playing' : (this.error ? 'resting' : 'buffering');
    const buffered = this.queue.length + Number(!!this.playback);
    if (!this.locked && !this.pending.size && buffered < LOW && s.beat >= this.retryAt) {
      this.retryAt = s.beat + s.barBeats / 2;
      const queued = this.recentBars.map(p => this.describePhrase(p));
      const context = queued.length ? s.context + '\nMost recently queued bars: ' + JSON.stringify(queued) : s.context;
      this.generate({ context, instruction: 'Generate independent accompaniment. End each bar at its boundary. Recent MIDI with beat offsets: ' + this.humanInput(s.beat - 2 * s.barBeats, s.beat),
        beats: s.barBeats, bars: HIGH - buffered, bpm: s.bpm }, s.beat + 4 * s.barBeats, p => {
          this.queue.push(p);
          this.recentBars.push(p);
          if (this.recentBars.length > HIGH) this.recentBars.shift();
        });
    }
  }

  private callResponse(s: LooperSettings) {
    const call=s.barBeats*(s.humanBars??1);
    const reply=s.barBeats*(s.replyBars??1);
    const cycle=call+reply;
    const index=Math.floor((s.beat-this.origin+EPS)/cycle);
    const grid=s.quantize??'1/16';
    let turn=this.turn;
    if(!turn||turn.index!==index){
      this.release();
      if (turn) {
        if (!this.locked && !turn.skipped && turn.phrases.some(Boolean)) this.lastAnswer = turn.phrases.slice();
        const playedCall = turn.call ?? this.player.describe(turn.start, turn.answer, grid);
        if (playedCall.notes.length) {
          this.rounds.push({turn: turn.ordinal, call: playedCall, reply: this.performed.describe(turn.answer, turn.end, 'off')});
          if (this.rounds.length > 8) this.rounds.shift();
        }
      }
      this.performed.clear();
      const start=this.origin+index*cycle;
      const fragmentsPerBar=Math.ceil(s.barBeats/128);
      const count=Math.max(2,(s.replyBars??1)*fragmentsPerBar);
      turn=this.turn={index,ordinal:this.nextTurn++,start,answer:start+call,end:start+cycle,beats:reply/count,count,
        phrases:[],prepared:false,nextRequest:0,segment:-1,skipped:false};
    }
    const t=turn;
    if(s.beat+EPS<t.answer){
      this.status='listening';
      if(this.held.size)this.soundedBar=index;
      const lead=clamp((this.latencyMs+200)*s.bpm/60000,call*.3,call*.8);
      const remaining=t.answer-s.beat;
      if(!t.prepared && remaining<=lead+EPS && this.soundedBar===index && !t.skipped && !this.locked){
        const partial=this.player.describe(t.start,s.beat,grid);
        if(partial.notes.length){
          t.prepared=true;
          t.context=s.context;
          this.requestReply(s,t,0,1,partial,t.answer+t.beats);
        }
      }
      return;
    }
    const segment=Math.min(t.count-1,Math.floor((s.beat-t.answer+EPS)/t.beats));
    if(segment===t.segment)return;
    const start=t.answer+segment*t.beats;
    this.release(false);
    t.segment=segment;
    if(!t.call)t.call=this.player.describe(t.start,t.answer,grid);
    if(!t.call.notes.length||t.skipped){this.status='resting';return;}
    if(this.locked)t.phrases=this.lastAnswer.slice();
    const phrase=t.phrases[segment];
    if(phrase)this.playback={phrase,start,next:0};
    this.status=phrase?.notes.length?'playing':'resting';
    if(!this.locked && segment<t.count-1 && segment>=t.nextRequest){
      const first=segment+1;
      const count=Math.min(16,t.count-first);
      t.nextRequest=first+count-1;
      this.requestReply(s,t,first,count,t.call,t.answer+(t.nextRequest+1)*t.beats);
    }
  }

  private expireRequests(beat: number) {
    for (const [controller, timing] of this.pending) {
      if (beat < timing.expires) continue;
      if (timing.started !== undefined) {
        const waited = Math.max(0, this.now() - timing.started);
        this.latencyMs = clamp(Math.max(this.latencyMs * 1.25, waited + 200), 250, 15000);
      }
      this.pending.delete(controller);
      controller.abort();
    }
  }

  private requestReply(s:LooperSettings,t:Turn,first:number,count:number,score:Score,expires:number){
    const opening=first===0;
    const instruction=opening?'Compose the opening of the reply from the partial human call.':
      'Continue the reply using the full human call. The committed opening is in the supplied context.';
    const previous=t.phrases[first-1];
    const committed=previous?this.describePhrase(previous):null;
    const brief=t.context??s.context;
    const music={
      units:'quarter-note beats relative to each part; notes [at,pitch,duration,velocity,optional tie]; cc11 [at,value]',
      turn:t.ordinal,humanBars:s.humanBars??1,replyBars:s.replyBars??1,barBeats:s.barBeats,
      grid:s.quantize??'1/16',call:score,callComplete:!opening,replyOffset:first*t.beats,committed,
      history:this.rounds
    };
    // Keep all eight pairs even for dense passages. Thin complete note tuples across each phrase.
    let context='';
    for(const limit of [64,32,16,8,4,2]){
      music.history=this.rounds.map(r=>({...r,call:summarizeScore(r.call,limit,Math.min(12,limit)),reply:summarizeScore(r.reply,limit,Math.min(12,limit))}));
      context=brief+'\n'+JSON.stringify(music);
      if(context.length<=24000)break;
    }
    let received=0;
    this.generate({context,instruction,beats:t.beats,bars:count,bpm:s.bpm},expires,phrase=>{
      const i=first+received++;
      const start = t.answer + i * t.beats;
      const beat = this.settings!.beat;
      if (beat >= start + t.beats || this.turn !== t) return;
      if (beat > start) {
        phrase = {...phrase, notes: phrase.notes.filter(note => start + note.at + EPS >= beat)};
      }
      t.phrases[i] = phrase;
      if (i === t.segment) {
        this.playback = {phrase, start, next: 0};
        this.status = phrase.notes.length ? 'playing' : 'resting';
        this.render(this.settings!);
      }
    });
  }

  private describePhrase(p: LooperPhrase) {
    const round = (x: number) => Number(x.toFixed(3));
    return { 'notes [at,pitch,dur,vel]': p.notes.map(n => [round(n.at), n.pitch, round(n.dur), n.vel]),
      'CC11 [at,value]': p.expression?.map(e => [round(e.at), e.value]) };
  }

  private humanInput(start: number, end: number) {
    const events = this.history.filter(e => e.beat >= start && e.beat <= end);
    // Breath can change every frame. Preserve the note contour and sample controllers across the whole call.
    const sample = (group: typeof events, max: number) => group.length <= max ? group :
      Array.from({ length: max }, (_, i) => group[Math.round(i * (group.length - 1) / (max - 1))]);
    const notes = sample(events.filter(e => (e.data[0] & 0xf0) !== 0xb0), 64);
    const cc = sample(events.filter(e => (e.data[0] & 0xf0) === 0xb0), 24);
    const chronological = [...notes, ...cc].sort((a, b) => a.beat - b.beat);
    const held = [...this.held.keys()].slice(-32).map(key => key % 128);
    return JSON.stringify({ held, cc11: this.inputCC11,
      events: chronological.map(e => [Number((e.beat - start).toFixed(3)), ...e.data]) });

  }

  private render(s: LooperSettings) {
    const play = this.playback;
    if (!play) return;
    const t = s.beat - play.start;
    for (const [pitch, until] of this.sounding) {
      if (s.beat + EPS < until) continue;
      this.emit([0x80, pitch, 0]);
      this.sounding.delete(pitch);
    }
    const points = play.phrase.expression;
    if (points?.length) {
      let i = 0;
      while (i + 1 < points.length && points[i + 1].at <= t) i++;
      const a = points[i], b = points[i + 1] ?? a;
      const fraction = b.at === a.at ? 0 : clamp((t - a.at) / (b.at - a.at), 0, 1);
      const value = midi(a.value + (b.value - a.value) * fraction);
      this.expression = value / 127;
      if (value !== this.lastCC) { this.emit([0xb0, 11, value]); this.lastCC = value; }
    }
    const notes = play.phrase.notes;
    while (play.next < notes.length && notes[play.next].at <= t + EPS) {
      const n = notes[play.next++];
      if (n.at + n.dur <= t + EPS) continue;
      const vel = midi(n.vel * (s.velocityScale ?? 1));
      if (!vel) continue;
      if (this.sounding.has(n.pitch)) this.emit([0x80, n.pitch, 0]);
      this.emit([0x90, n.pitch, vel]);
      this.sounding.set(n.pitch, play.start + n.at + n.dur);
    }
  }
}
