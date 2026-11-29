import { streamLines, validPhrase, type LooperPhrase, type LooperRequest } from './looper-phrase.ts'

export async function requestLooperPhrase(args: LooperRequest, signal: AbortSignal, onPhrase: (phrase: LooperPhrase) => void): Promise<void> {
  const status = await fetch('/api/assistant/status', { signal, cache: 'no-store' })
  if (!status.ok) throw Error('Cannot connect to the local assistant')
  const { token } = await status.json()
  if (typeof token !== 'string' || !token) throw Error('Missing assistant connection token')
  const response = await fetch('/api/assistant/looper', {
    method: 'POST', signal,
    headers: { 'Content-Type': 'application/json', 'X-ShallowGroove-Token': token },
    body: JSON.stringify(args),
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw Error(typeof error?.error === 'string' ? error.error : 'Looper generation failed')
  }
  if (!response.body) throw Error('Missing looper response')
  let count = 0
  for await (const line of streamLines(response.body, 256 * 1024)) {
    signal.throwIfAborted()
    const event = JSON.parse(line)
    if (event.type === 'error') throw Error(event.message)
    if (event.type === 'done' && count > 0) return
    if (event.type !== 'phrase' || ++count > args.bars || !validPhrase(event.phrase, args.beats)) throw Error('Invalid looper response')
    onPhrase(event.phrase)
    signal.throwIfAborted()
  }
  throw Error('Looper stream ended unexpectedly')
}
