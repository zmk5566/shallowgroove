import { streamLines, validPhrase } from '../src/assistant/looper-phrase.ts';
import { outputTokenBudget } from './assistant-options.mjs';

export function validLooperRequest(data) {
  return data && typeof data.context === 'string' && data.context.length <= 24000 &&
    typeof data.instruction === 'string' && data.instruction.length <= 4000 &&
    Number.isInteger(data.bars) && data.bars >= 1 && data.bars <= 16 &&
    Number.isFinite(data.beats) && data.beats > 0 && data.beats <= 128 &&
    Number.isFinite(data.bpm) && data.bpm >= 20 && data.bpm <= 300;
}

const system = `Compose live MIDI music. Return only newline-delimited JSON, one complete musical fragment per line.
Each line must have this shape: {"beats":4,"notes":[{"at":0,"pitch":60,"dur":0.5,"vel":88}],"expression":[{"at":0,"value":90}]}.
Use the exact requested beats for EACH fragment, and return the requested number of fragments. Time is in quarter notes from the beginning of each fragment. Keep every note and its tail inside its fragment. Pitch is MIDI 0..127, velocity 1..127. Optional expression points represent CC11 integers 0..127. Use at most 64 notes and 64 points per line. A rest has an empty notes array. Use concise musical motifs and variation. The context contains the performer's musical brief and may include scored performance history. For scored notes, tuples are [onset,pitch,duration,velocity,optional tie], in quarter notes from that turn's start. 'in' means sustained from before the window and 'out' means still held at its end. Treat gaps as rests. Reply to the current call while drawing on motifs from earlier human and AI turns. Preserve the call's rhythmic character and leave space. Do not stretch the call to fill the response. The instruction identifies the fragment to write; its output offsets start at zero. No markdown or commentary.`;

export async function generateLooper(env, data, controller, onPhrase, fetchImpl = fetch) {
  const base = (env.DEEPSEEK_BASE_URL || 'https://api.deepseek.com').replace(/\/+$/, '').replace(/\/anthropic$/, '');
  const { beats, bars, bpm, context, instruction } = data;
  const request = {
    model: env.SHALLOWGROOVE_MODEL || 'deepseek-v4-flash', stream: true, thinking: { type: 'disabled' },
    max_tokens: Math.min(8192, outputTokenBudget(env) ?? 8192, 900 * data.bars),
    messages: [{ role: 'system', content: system }, { role: 'user', content: JSON.stringify({ beats, bars, bpm, context, instruction }) }],
  };
  let fragments = 0, pending = '';
  function publish(line) {
    if (!line.trim()) return;
    let phrase;
    try { phrase = JSON.parse(line); } catch { return; }
    if (!validPhrase(phrase, data.beats)) return;
    // Forward only supported fields; model text must never reach the performer as markup.
    const { beats, notes, expression } = phrase;
    onPhrase({ beats, notes: notes.map(({at,pitch,dur,vel}) => ({at,pitch,dur,vel})),
      ...(expression ? {expression: expression.map(({at,value}) => ({at,value}))} : {}) });
    fragments++;
  }
  try {
    const response = await fetchImpl(base + '/chat/completions', {
      method: 'POST', redirect: 'error', signal: controller.signal,
      headers: { Authorization: 'Bearer ' + env.DEEPSEEK_API_KEY, 'Content-Type': 'application/json' },
      body: JSON.stringify(request),
    });
    if (!response.ok) throw Error('DeepSeek rejected the looper request (HTTP ' + response.status + ')');
    if (!response.body) throw Error('DeepSeek returned no stream');
    for await (const raw of streamLines(response.body, 2 * 1024 * 1024)) {
      controller.signal.throwIfAborted();
      if (!raw.startsWith('data:')) continue;
      const payload = raw.slice(5).trim();
      if (payload === '[DONE]') {
        publish(pending);
        if (!fragments) throw Error('DeepSeek returned no musical phrases');
        return;
      }
      let event;
      try { event = JSON.parse(payload); } catch { throw Error('Invalid DeepSeek stream'); }
      if (event.error) throw Error('DeepSeek stream failed');
      const choice = event.choices?.[0];
      if (choice?.delta?.reasoning_content) throw Error('Provider did not disable thinking');
      const content = choice?.delta?.content ?? '';
      if (typeof content !== 'string') throw Error('Invalid DeepSeek content');
      const lines = (pending + content).split('\n');
      pending = lines.pop();
      if (pending.length > 16384) throw Error('Musical phrase exceeds size limit');
      for (const line of lines) {
        if (line.length > 16384) throw Error('Musical phrase exceeds size limit');
        publish(line);
        controller.signal.throwIfAborted();
        if (fragments === data.bars) return;
      }
      if (choice?.finish_reason && choice.finish_reason !== 'stop') throw Error('DeepSeek stopped before completing the phrase');
    }
    throw Error('DeepSeek stream ended unexpectedly');
  } finally {
    controller.abort();
  }
}
