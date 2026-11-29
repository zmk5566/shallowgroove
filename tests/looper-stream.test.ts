import { test } from 'node:test'
import assert from 'node:assert/strict'
import { EventEmitter } from 'node:events'
import { Readable } from 'node:stream'
import { generateLooper } from '../server/looper.mjs'
import { assistantPlugin } from '../server/assistant.mjs'
import { requestLooperPhrase } from '../src/assistant/looper-stream.ts'

const args = { beats: 4, bars: 2, bpm: 96, context: '低音 C', instruction: 'answer softly' }
const phrase = { beats: 4, notes: [{ at: 1, pitch: 60, dur: .5, vel: 92 }], expression: [{ at: 0, value: 80 }] }
const env = { DEEPSEEK_API_KEY: 'mock-server-secret', DEEPSEEK_BASE_URL: 'https://example.invalid/v1', SHALLOWGROOVE_MODEL: 'mock-model', SHALLOWGROOVE_MAX_TOKENS: '1200' }
const packet = (content: string) => 'data: ' + JSON.stringify({ choices: [{ delta: { content } }] }) + '\r\n\r\n'
function body(parts: string[]) {
  return new Response(new ReadableStream({
    start(c) { for (const part of parts) c.enqueue(new TextEncoder().encode(part)); c.close() },
  }))
}

test('streams complete musical lines, disables thinking, bounds tokens and stops at requested count', async () => {
  const line = JSON.stringify(phrase)
  const controller = new AbortController()
  const seen: unknown[] = []
  const first = packet(line.slice(0, 12))
  await generateLooper(env, args, controller, p => seen.push(p), async (url, init) => {
    assert.equal(url, 'https://example.invalid/v1/chat/completions')
    const payload = JSON.parse(init.body)
    assert.deepEqual(payload.thinking, { type: 'disabled' })
    assert.equal(payload.reasoning_effort, undefined)
    assert.equal(payload.model, env.SHALLOWGROOVE_MODEL)
    assert.equal(payload.max_tokens, 1200)
    assert.equal(init.headers.Authorization, 'Bearer ' + env.DEEPSEEK_API_KEY)
    return body([first.slice(0, 8), first.slice(8), packet(line.slice(12) + '\n' + line + '\ninvalid\n')])
  })
  assert.deepEqual(seen, [phrase, phrase])
  assert.ok(controller.signal.aborted)
})

test('incomplete or out-of-range lines and reasoning streams fail without retries', async () => {
  for (const s of [
    packet('{"notes":'),
    packet(JSON.stringify({ ...phrase, expression: [{ at: 0, value: 128 }] }) + '\n'),
    packet(JSON.stringify({ ...phrase, notes: [{at:3, pitch:128, dur:2, vel:100}] }) + '\n'),
    'data: {"choices":[{"delta":{"reasoning_content":"hmm"}}]}\n\n',
    'data: {invalid-sse-payload}\n\n',
  ]) {
    let calls = 0
    const controller = new AbortController()
    await assert.rejects(generateLooper(env, args, controller, () => assert.fail(), async () => { calls++; return body([s, 'data: [DONE]\n\n']) }), /no musical phrases|disable thinking|Invalid DeepSeek stream/)
    assert.equal(calls, 1)
    assert.ok(controller.signal.aborted)
  }
})

test('final line without newline is committed only on clean provider completion', async () => {
  const line = packet(JSON.stringify(phrase))
  const seen: unknown[] = []
  await generateLooper(env, args, new AbortController(), p => seen.push(p), async () => body([line, 'data: [DONE]\n\n']))
  assert.deepEqual(seen, [phrase])
  await assert.rejects(generateLooper(env, args, new AbortController(), () => assert.fail(), async () => body([line])), /unexpectedly/)
})

test('middleware enforces origin and token, and aborts a pending provider call on disconnect', async t => {
  const plugin = assistantPlugin(env)
  let run
  plugin.configureServer({ middlewares: { use(fn) {run = fn} } })
  function call(method, path, headers = {}, data = args) {
    const req = Object.assign(Readable.from([Buffer.from(JSON.stringify(data))]), { method, url: '/api/assistant/' + path, headers: {host: 'localhost', ...headers} })
    const res = Object.assign(new EventEmitter(), {
      status: 0, output: '', destroyed: false, headersSent: false,
      writeHead(code) {this.status = code; this.headersSent = true}, flushHeaders() {},
      write(s) {this.output += s; return true}, end(s = '') {this.output += s},
    })
    return { res, done: run(req, res, () => assert.fail()) }
  }
  const status = call('GET', 'status')
  await status.done
  const headers = {'x-shallowgroove-token': JSON.parse(status.res.output).token}
  let providerSignal: AbortSignal
  const ready = Promise.withResolvers<void>()
  t.mock.method(globalThis, 'fetch', async (_url, init) => {
    providerSignal = init.signal
    ready.resolve()
    return new Promise((_r,reject) => providerSignal.addEventListener('abort', () => reject(Error('aborted')), {once: true}))
  })
  for (const h of [{...headers, origin: 'https://example.invalid'}, {}]) {
    const denied = call('POST', 'looper', h)
    await denied.done
    assert.equal(denied.res.status, 403)
  }
  const invalid = call('POST', 'looper', headers, {...args, bars: 999})
  await invalid.done
  assert.equal(invalid.res.status, 400)
  const request = call('POST', 'looper', headers)
  await ready.promise
  request.res.destroyed = true
  request.res.emit('close')
  assert.ok(providerSignal!.aborted)
  await request.done
  assert.equal(request.res.output, '')
  await plugin.closeBundle()
})

test('renderer forwards a completed phrase immediately and respects cancellation within the same chunk', async t => {
  const controller = new AbortController()
  let calls = 0
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls++
    assert.equal(init.signal, controller.signal)
    if (url === '/api/assistant/status') return Response.json({token:'local-token'})
    assert.equal(url, '/api/assistant/looper')
    assert.equal(init.headers['X-ShallowGroove-Token'], 'local-token')
    const event = JSON.stringify({ type:'phrase', phrase }) + '\n'
    return body([event + event + '{"type":"done"}\n'])
  })
  const phrases: unknown[] = []
  await assert.rejects(requestLooperPhrase(args, controller.signal, p => { phrases.push(p); controller.abort() }), {name:'AbortError'})
  assert.deepEqual(phrases, [phrase])
  assert.equal(calls, 2)
})

test('a first complete fragment is usable while the provider is still streaming', async () => {
  const controller = new AbortController()
  const first = Promise.withResolvers<void>()
  let stream!: ReadableStreamDefaultController<Uint8Array>
  let cancelled = false
  const response = new Response(new ReadableStream<Uint8Array>({
    start(c) { stream = c },
    cancel() { cancelled = true },
  }))
  const seen: unknown[] = []
  const result = generateLooper(env, args, controller, p => {seen.push(p); first.resolve()}, async () => response)
  const bytes = new TextEncoder().encode(packet(JSON.stringify(phrase) + '\n'))
  stream.enqueue(bytes)
  await first.promise
  assert.deepEqual(seen, [phrase])
  assert.equal(controller.signal.aborted, false)
  stream.enqueue(bytes)
  await result
  assert.deepEqual(seen, [phrase, phrase])
  assert.ok(controller.signal.aborted)
  assert.ok(cancelled)
})

test('drops malformed JSON and invalid musical events, then accepts valid fragments in the same stream', async () => {
  let calls = 0
  const seen: unknown[] = []
  const controller = new AbortController()
  const invalid = {...phrase, notes:[{at:3, dur:3, pitch:60, vel:95}]}
  await generateLooper(env, args, controller, p => seen.push(p), async () => {
    calls++
    const data = ['garbled', JSON.stringify(invalid), JSON.stringify(phrase), '{truncated']
    return body([packet(data.join('\n')), 'data: [DONE]\n\n'])
  })
  assert.deepEqual(seen, [phrase])
  assert.equal(calls, 1)
  assert.ok(controller.signal.aborted)
})
