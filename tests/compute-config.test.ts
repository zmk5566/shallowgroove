import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp, readFile, rm, stat} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {
  createComputeConfigStore,
  deriveRemoteEndpoints,
  normalizeComputeUrl,
} from '../server/compute-config.mjs';
import {harnessOptions, prepareHarnessHome} from '../server/assistant.mjs';
import {buildMusicTools} from '../server/music-plugin/index.mjs';

test('normalizeComputeUrl and deriveRemoteEndpoints handle bare origins, /mcp, and reject bad URLs', () => {
  assert.equal(normalizeComputeUrl('http://localhost:8790/'), 'http://localhost:8790');
  assert.equal(normalizeComputeUrl('https://audio.example.com/mcp/'), 'https://audio.example.com/mcp');
  assert.equal(normalizeComputeUrl(''), '');

  assert.deepEqual(deriveRemoteEndpoints('http://localhost:8790'), {
    url: 'http://localhost:8790',
    mcpUrl: 'http://localhost:8790/mcp',
    artifactBaseUrl: 'http://localhost:8790',
  });
  assert.deepEqual(deriveRemoteEndpoints('https://audio.example.com/v2/mcp/'), {
    url: 'https://audio.example.com/v2/mcp',
    mcpUrl: 'https://audio.example.com/v2/mcp',
    artifactBaseUrl: 'https://audio.example.com/v2',
  });

  assert.throws(() => normalizeComputeUrl('ftp://localhost:8790'), /http:\/\/ or https:\/\//);
  assert.throws(() => normalizeComputeUrl('http://user:pass@localhost:8790'), /credentials/i);
  assert.throws(() => normalizeComputeUrl('not-a-url'), /Invalid remote server URL/i);
});

test('createComputeConfigStore persists with 0600, honors env fallback, preserves token, and removes cleanly', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'sg-mcp-cfg-'));
  try {
    const file = join(dir, 'compute-config.json');
    const store = createComputeConfigStore(file, {
      SHALLOWGROOVE_COMPUTE_URL: 'http://127.0.0.1:8790',
      SHALLOWGROOVE_COMPUTE_TOKEN: 'env-tok',
    });

    const initial = await store.resolve();
    assert.equal(initial.url, 'http://127.0.0.1:8790');
    assert.equal(initial.mcpUrl, 'http://127.0.0.1:8790/mcp');
    assert.equal(initial.artifactBaseUrl, 'http://127.0.0.1:8790');
    assert.equal(initial.token, 'env-tok');
    assert.equal(initial.source, 'environment');

    const saved = await store.save({url: 'https://audio.example.com/mcp', token: 'secret-tok'});
    assert.equal(saved.url, 'https://audio.example.com/mcp');
    assert.equal(saved.mcpUrl, 'https://audio.example.com/mcp');
    assert.equal(saved.artifactBaseUrl, 'https://audio.example.com');
    assert.equal(saved.token, 'secret-tok');
    assert.equal(saved.hasToken, true);
    assert.equal(saved.source, 'user');
    assert.equal(saved.revision, 1);

    const st = await stat(file);
    assert.equal(st.mode & 0o777, 0o600);

    const kept = await store.save({url: 'https://audio2.example.com', keepExistingToken: true});
    assert.equal(kept.mcpUrl, 'https://audio2.example.com/mcp');
    assert.equal(kept.token, 'secret-tok');
    assert.equal(kept.revision, 2);

    const cleared = await store.save({url: null});
    assert.equal(cleared.source, 'environment');
    assert.equal(cleared.mcpUrl, 'http://127.0.0.1:8790/mcp');
    assert.equal(cleared.revision, 3);
  } finally {
    await rm(dir, {recursive: true, force: true});
  }
});

test('testConnection probes Streamable HTTP MCP (JSON and SSE), verifies Bearer auth, and closes session', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'sg-mcp-probe-'));
  try {
    const store = createComputeConfigStore(join(dir, 'compute-config.json'), {});
    const calls = [];

    const mockFetch = async (url, init) => {
      calls.push({url: String(url), method: init?.method, headers: init?.headers});
      const auth = init?.headers?.Authorization;
      if (auth !== 'Bearer good-token') {
        return new Response('Unauthorized', {status: 401});
      }
      if (init?.method === 'DELETE') {
        return new Response(null, {status: 204});
      }
      const rpc = JSON.parse(init?.body || '{}');
      if (rpc.method === 'initialize') {
        return new Response(
          JSON.stringify({
            jsonrpc: '2.0',
            id: rpc.id,
            result: {
              protocolVersion: '2025-03-26',
              capabilities: {tools: {}},
              serverInfo: {name: 'example-audio-mcp', version: '1.2.3'},
            },
          }),
          {status: 200, headers: {'Content-Type': 'application/json', 'Mcp-Session-Id': 'sess-42'}},
        );
      }
      if (rpc.method === 'notifications/initialized') {
        return new Response(null, {status: 202});
      }
      if (rpc.method === 'tools/list') {
        // Test SSE response parsing too
        const sse = `event: message\ndata: ${JSON.stringify({
          jsonrpc: '2.0',
          id: rpc.id,
          result: {tools: [{name: 'audio_a'}, {name: 'audio_b'}]},
        })}\n\n`;
        return new Response(sse, {status: 200, headers: {'Content-Type': 'text/event-stream'}});
      }
      return new Response('Not found', {status: 404});
    };

    const badAuth = await store.testConnection({
      url: 'https://audio.example.com',
      token: 'wrong-token',
      fetchImpl: mockFetch,
    });
    assert.equal(badAuth.ok, false);
    assert.equal(badAuth.reason, 'auth');

    const ok = await store.testConnection({
      url: 'https://audio.example.com',
      token: 'good-token',
      fetchImpl: mockFetch,
    });
    assert.equal(ok.ok, true);
    assert.equal(ok.normalizedUrl, 'https://audio.example.com/mcp');
    assert.equal(ok.serverName, 'example-audio-mcp');
    assert.equal(ok.serverVersion, '1.2.3');
    assert.equal(ok.protocolVersion, '2025-03-26');
    assert.equal(ok.toolCount, 2);
    assert.ok(calls.some(c => c.method === 'DELETE' && c.headers?.['Mcp-Session-Id'] === 'sess-42'));
  } finally {
    await rm(dir, {recursive: true, force: true});
  }
});

test('prepareHarnessHome mounts dsh-mcp-client only when remote URL is set and never writes token to YAML', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'sg-harness-home-'));
  const root = resolve(process.cwd());
  try {
    const optsOff = harnessOptions({
      root,
      env: {SHALLOWGROOVE_DATA_DIR: dir},
      sessionId: '00000000-0000-4000-8000-000000000001',
      bridgeToken: 'bridge-1',
      bridgeURL: 'http://127.0.0.1:1234/api/assistant/internal',
    });
    await prepareHarnessHome(optsOff);
    const yamlOff = await readFile(optsOff.patches[0], 'utf8');
    assert.equal(yamlOff.includes('@deepseek-ai/dsh-mcp-client'), false);

    const optsOn = harnessOptions({
      root,
      env: {
        SHALLOWGROOVE_DATA_DIR: dir,
        SHALLOWGROOVE_COMPUTE_URL: 'https://audio.example.com',
        SHALLOWGROOVE_COMPUTE_TOKEN: 'super-secret-token-value',
      },
      sessionId: '00000000-0000-4000-8000-000000000002',
      bridgeToken: 'bridge-2',
      bridgeURL: 'http://127.0.0.1:1234/api/assistant/internal',
    });
    assert.equal(optsOn.env.SHALLOWGROOVE_COMPUTE_MCP_URL, 'https://audio.example.com/mcp');
    await prepareHarnessHome(optsOn);
    const yamlOn = await readFile(optsOn.patches[0], 'utf8');
    assert.equal(yamlOn.includes("name: '@deepseek-ai/dsh-mcp-client'"), true);
    assert.equal(yamlOn.includes('serverName: compute'), true);
    assert.equal(yamlOn.includes("Authorization: !!js '`Bearer ${process.env.SHALLOWGROOVE_COMPUTE_TOKEN}`'"), true);
    assert.equal(yamlOn.includes('super-secret-token-value'), false);

    // FX mode must NOT mount remote MCP client
    const optsFx = harnessOptions({
      root,
      env: {
        SHALLOWGROOVE_DATA_DIR: dir,
        SHALLOWGROOVE_COMPUTE_URL: 'https://audio.example.com/mcp',
      },
      sessionId: '00000000-0000-4000-8000-000000000003',
      bridgeToken: 'bridge-3',
      bridgeURL: 'http://127.0.0.1:1234/api/assistant/internal',
    });
    optsFx.env.SHALLOWGROOVE_FX = '1';
    await prepareHarnessHome(optsFx);
    const yamlFx = await readFile(optsFx.patches[0], 'utf8');
    assert.equal(yamlFx.includes('@deepseek-ai/dsh-mcp-client'), false);
  } finally {
    await rm(dir, {recursive: true, force: true});
  }
});

test('buildMusicTools gates upload_attached_audio on remote config and exposes zero hardcoded remote tools', () => {
  const localNames = buildMusicTools({}).map(t => t.name);
  assert.equal(localNames.includes('import_midi_notes'), true);
  assert.equal(localNames.includes('upload_attached_audio'), false);
  assert.equal(localNames.some(n => n.startsWith('sg_')), false);

  const remoteNames = buildMusicTools({SHALLOWGROOVE_COMPUTE_URL: 'https://audio.example.com/mcp'}).map(t => t.name);
  assert.equal(remoteNames.includes('upload_attached_audio'), true);
  assert.equal(remoteNames.some(n => n.startsWith('sg_')), false);

  const fxNames = buildMusicTools({
    SHALLOWGROOVE_FX: '1',
    SHALLOWGROOVE_COMPUTE_URL: 'https://audio.example.com/mcp',
  }).map(t => t.name);
  assert.equal(fxNames.includes('upload_attached_audio'), false);
  assert.equal(fxNames.includes('import_midi_notes'), false);
});
