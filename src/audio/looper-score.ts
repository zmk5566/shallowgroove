export type ScoreQuantize = '1/16' | '1/8T' | 'off';
type Tie = 'in' | 'out' | 'in+out';
type ScoreNote = [at: number, pitch: number, duration: number, velocity: number, tie?: Tie];
type Expression = [at: number, value: number];

export interface LooperScoreDescription {
  beats: number;
  notes: ScoreNote[];
  cc11?: Expression[];
  omittedNotes?: number;
}

type RecordedNote = {start: number; end: number; pitch: number; velocity: number};
const round = (value: number) => Number(value.toFixed(4));

function representative<T>(items: T[], limit: number): T[] {
  if (items.length <= limit) return items;
  if (limit <= 1) return items.slice(0, limit);
  return Array.from({length: limit}, (_, i) => items[Math.round(i * (items.length - 1) / (limit - 1))]);
}

export function summarizeScore(score: LooperScoreDescription, maxNotes = 64, maxCC = 16): LooperScoreDescription {
  const notes = representative(score.notes, maxNotes);
  const omittedNotes = (score.omittedNotes ?? 0) + score.notes.length - notes.length;
  const cc11 = representative(score.cc11 ?? [], maxCC);
  return {beats: score.beats, notes, ...(cc11.length ? {cc11} : {}), ...(omittedNotes ? {omittedNotes} : {})};
}

/** Keep complete note pairs for prompt construction. The input and playback streams remain untouched. */
export class LooperScore {
  private held = new Map<number, RecordedNote>();
  private finished: RecordedNote[] = [];
  private expression: Expression[] = [];

  input(bytes: number[], beat: number) {
    if (!Number.isFinite(beat) || bytes.length < 3) return;
    const [status, pitch, velocity] = bytes;
    if (![status, pitch, velocity].every(Number.isInteger) || status < 128 || status >= 240 ||
        pitch < 0 || pitch > 127 || velocity < 0 || velocity > 127) return;
    const kind = status >> 4, channel = status & 15, key = 128 * channel + pitch;
    if (kind === 11) {
      if (pitch === 120 || pitch === 123) {
        for (const key of this.held.keys()) if ((key >> 7) === channel) this.finish(key, beat);
      } else if (pitch === 11 && velocity !== this.expression.at(-1)?.[1]) {
        this.expression.push([beat, velocity]);
        if (this.expression.length > 8192) this.expression.splice(0, 1024);
      }
      return;
    }
    if (kind !== 8 && kind !== 9) return;
    this.finish(key, beat);
    if (kind === 9 && velocity > 0) this.held.set(key, {start: beat, end: Infinity, pitch, velocity});
  }

  private finish(key: number, beat: number) {
    const note = this.held.get(key);
    if (!note) return;
    this.held.delete(key);
    note.end = beat;
    if (beat <= note.start) return;
    this.finished.push(note);
    if (this.finished.length > 8192) this.finished.splice(0, 1024);
  }

  describe(start: number, end: number, quantize: ScoreQuantize, maxNotes = 64, maxCC = 16): LooperScoreDescription {
    if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) return {beats: 0, notes: []};
    const beats = round(end - start), notes: ScoreNote[] = [];
    const step = quantize === '1/16' ? 1 / 4 : quantize === '1/8T' ? 1 / 3 : 0;
    const snap = (position: number) => {
      if (!step) return position;
      const nearest = Math.round(position / step) * step;
      // Preserve deliberately off-grid attacks, such as a swung pair against a straight grid.
      return Math.abs(nearest - position) <= step * .35 ? nearest : position;
    };
    for (const note of [...this.finished, ...this.held.values()]) {
      if (note.end <= start || note.start >= end) continue;
      const carriesIn = note.start < start, carriesOut = note.end > end;
      const rawAt = Math.max(0, note.start - start);
      const rawEnd = Math.min(end, note.end) - start;
      let at = round(snap(rawAt));
      let until = round(carriesOut ? beats : Math.min(beats, snap(rawEnd)));
      // Grace notes and pickups near a boundary must survive rounding.
      if (until <= at || at >= beats) { at = round(rawAt); until = round(rawEnd); }
      if (until <= at) continue;
      const tuple: ScoreNote = [at, note.pitch, round(until - at), note.velocity];
      if (carriesIn || carriesOut) tuple.push(carriesIn && carriesOut ? 'in+out' : carriesIn ? 'in' : 'out');
      notes.push(tuple);
    }
    notes.sort((a,b) => a[0] - b[0] || a[1] - b[1]);
    const cc11: Expression[] = [];
    for (const [beat, value] of this.expression) {
      if (beat <= start) cc11[0] = [0, value];
      else if (beat < end) cc11.push([round(beat - start), value]);
    }
    return summarizeScore({beats, notes, cc11}, maxNotes, maxCC);
  }

  clear() {
    this.held.clear();
    this.finished = [];
    this.expression = [];
  }
}
