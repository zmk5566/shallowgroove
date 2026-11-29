export interface LooperPhrase {
  beats: number
  notes: { at: number, pitch: number, dur: number, vel: number }[]
  expression?: { at: number, value: number }[]
}

export interface LooperRequest {
  context: string
  instruction: string
  beats: number
  bars: number
  bpm: number
}

const record = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null
const number = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x)
const midi = (x: unknown, min: number): x is number => number(x) && Number.isInteger(x) && x >= min && x <= 127

export function validPhrase(x: unknown, beats: number): x is LooperPhrase {
  if (!record(x) || x.beats !== beats || !Array.isArray(x.notes) || x.notes.length > 64) return false
  const onset = (at: unknown): at is number => number(at) && at >= 0 && at < beats
  if (!x.notes.every(n => record(n) && onset(n.at) && midi(n.pitch, 0) && midi(n.vel, 1) &&
    number(n.dur) && n.dur > 0 && n.at + n.dur <= beats + 1e-8)) return false
  return x.expression === undefined || (Array.isArray(x.expression) && x.expression.length <= 64 &&
    x.expression.every(p => record(p) && number(p.at) && p.at >= 0 && p.at <= beats && midi(p.value, 0)))
}

// Limit before accumulating an unterminated line. Always cancel a partially consumed body.
export async function* streamLines(body: ReadableStream<Uint8Array>, byteLimit: number) {
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let tail = '', size = 0
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      size += value.byteLength
      if (size > byteLimit) throw Error('Stream exceeds size limit')
      const lines = (tail + decoder.decode(value, { stream: true })).split('\n')
      tail = lines.pop()!
      for (const line of lines) yield line.trimEnd()
    }
    tail += decoder.decode()
    if (tail) yield tail.trimEnd()
  } finally {
    void reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
