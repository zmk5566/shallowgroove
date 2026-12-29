import test from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import http from 'node:http';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { Context } from '@deepseek-ai/cordis';
import { DeepSeekHarness } from '@deepseek-ai/dsh-sdk-client';
import HexblocksService from '@hexblocks/dsh-service';
import * as musicPlugin from '../server/music-plugin/index.mjs';
import { harnessOptions, prepareHarnessHome } from '../server/assistant.mjs';

const ROOT = resolve(import.meta.dirname, '..');
const BRIDGE_SCRIPT = resolve(ROOT, '../hexblocks/frontend/bridge/serial_bridge.py');
const siblingBridgeSkip = process.env.SG_REQUIRE_EXTERNAL_HEXBLOCKS !== '1' && !existsSync(BRIDGE_SCRIPT)
  ? 'Sibling ../hexblocks simulator bridge not present in CI (set SG_REQUIRE_EXTERNAL_HEXBLOCKS=1 to require)'
  : false;

function resolvePython(): string {
  const candidates = [
    process.env.HEXBLOCKS_PYTHON,
    '/opt/anaconda3/bin/python3',
    '/opt/homebrew/bin/python3',
    '/usr/local/bin/python3',
    'python3',
  ].filter((v): v is string => Boolean(v));
  for (const bin of candidates) {
    try {
      execFileSync(bin, ['-c', 'import websockets, aiohttp, serial'], { stdio: 'ignore', timeout: 4000 });
      return bin;
    } catch {
      // try next python binary
    }
  }
  return 'python3';
}

async function spawnSimDaemon(t: test.TestContext): Promise<{ url: string }> {
  const python = resolvePython();
  const proc = spawn(
    python,
    [BRIDGE_SCRIPT, '--daemon', '--sim', '--sim-demo', '--daemon-port', '0', '--no-legacy-ws'],
    { cwd: resolve(BRIDGE_SCRIPT, '..'), stdio: ['ignore', 'pipe', 'pipe'] },
  );
  t.after(async () => {
    if (proc.exitCode === null) {
      proc.kill('SIGTERM');
      await new Promise<void>(r => {
        const timer = setTimeout(() => { try { proc.kill('SIGKILL'); } catch {} r(); }, 2500);
        proc.once('exit', () => { clearTimeout(timer); r(); });
      });
    }
  });

  const ready = await new Promise<{ port: number; mode: string }>((resolveReady, rejectReady) => {
    let buf = '';
    let errBuf = '';
    const timer = setTimeout(() => rejectReady(new Error(`Daemon timeout. stderr=${errBuf}`)), 12000);
    proc.stdout?.on('data', chunk => {
      buf += chunk.toString('utf8');
      for (const line of buf.split(/\r?\n/)) {
        if (line.startsWith('HEXBLOCKS_READY ')) {
          clearTimeout(timer);
          resolveReady(JSON.parse(line.slice('HEXBLOCKS_READY '.length)));
          return;
        }
      }
    });
    proc.stderr?.on('data', chunk => { errBuf += chunk.toString('utf8'); });
    proc.once('exit', code => { clearTimeout(timer); rejectReady(new Error(`Daemon exited ${code}: ${errBuf}`)); });
  });
  return { url: `http://127.0.0.1:${ready.port}` };
}

test('shallowgroove-music-tools binds ctx.hexblocks via Cordis injection against a loopback daemon', async t => {
  const server = http.createServer((req, res) => {
    if (req.url?.startsWith('/api/health')) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: true, mode: 'sim' }));
      return;
    }
    if (req.url?.startsWith('/api/snapshot')) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({
        mode: 'sim',
        transport: { connected: true, kind: 'sim' },
        scopes: ['read', 'actuate', 'program'],
        sources: [],
        modules: [{ uid: 'ABCD1234', id: 'knob-1', name: 'Demo Knob', type: 'knob', sensors: {} }],
        eca: { running: false, rules: [] },
        osc: [],
      }));
      return;
    }
    res.writeHead(404);
    res.end();
  });
  await new Promise<void>(r => server.listen(0, '127.0.0.1', () => r()));
  t.after(() => new Promise<void>(r => server.close(() => r())));
  const addr = server.address() as { port: number };

  const registered = new Map<string, any>();
  const ctx = new Context();
  ctx.reflect.provide('tools', {
    register(tool: any) {
      registered.set(tool.name, tool);
      return () => { registered.delete(tool.name); };
    },
  });

  await ctx.plugin(musicPlugin as any).await();
  assert.ok(registered.has('inspect_workspace'));
  assert.equal(registered.has('inspect_hexblocks_ecosystem'), false);

  await ctx.plugin(HexblocksService as any, {
    daemonUrl: `http://127.0.0.1:${addr.port}`,
    autoSpawn: false,
    scopes: ['read', 'actuate', 'program'],
  }).await();

  for (let i = 0; i < 20 && !registered.has('inspect_hexblocks_ecosystem'); i++) {
    await new Promise(r => setTimeout(r, 25));
  }
  assert.ok(registered.has('inspect_hexblocks_ecosystem'));
  const data = JSON.parse(await registered.get('inspect_hexblocks_ecosystem').execute({ windowMs: 2000 }, {}));
  assert.equal(data.via, 'cordis:ctx.hexblocks');
  assert.equal(data.mode, 'sim');
  assert.equal(data.moduleCount, 1);

  await ctx.fiber.dispose();
});

test('shallowgroove-music-tools directly consumes ctx.hexblocks via Cordis injection', { skip: siblingBridgeSkip }, async t => {
  assert.ok(existsSync(BRIDGE_SCRIPT), `Expected sibling HexBlocks bridge at ${BRIDGE_SCRIPT}`);
  const daemon = await spawnSimDaemon(t);

  const registered = new Map<string, any>();
  const ctx = new Context();
  ctx.reflect.provide('tools', {
    register(tool: any) {
      registered.set(tool.name, tool);
      return () => { registered.delete(tool.name); };
    },
  });

  await ctx.plugin(musicPlugin as any).await();
  assert.ok(registered.has('inspect_workspace'));
  assert.equal(registered.has('inspect_hexblocks_ecosystem'), false, 'should wait until hexblocks service is mounted');

  await ctx.plugin(HexblocksService as any, {
    daemonUrl: daemon.url,
    autoSpawn: false,
    scopes: ['read', 'actuate', 'program'],
  }).await();

  // Wait for Cordis inject callback to register the first-party bridge tool
  for (let i = 0; i < 20 && !registered.has('inspect_hexblocks_ecosystem'); i++) {
    await new Promise(r => setTimeout(r, 25));
  }
  assert.ok(registered.has('inspect_hexblocks_ecosystem'), 'first-party Cordis tool should register once ctx.hexblocks is live');

  const tool = registered.get('inspect_hexblocks_ecosystem');
  let data: any = null;
  for (let i = 0; i < 30; i++) {
    data = JSON.parse(await tool.execute({ windowMs: 3000 }, {}));
    if (data.moduleCount >= 1) break;
    await new Promise(r => setTimeout(r, 100));
  }
  assert.equal(data.via, 'cordis:ctx.hexblocks');
  assert.equal(data.mode, 'sim');
  assert.ok(data.moduleCount >= 1, `expected sim-demo modules, got ${data.moduleCount}`);

  await ctx.fiber.dispose();
});

test('prepareHarnessHome disables HexBlocks plugins in VST FX mode', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'sg-fx-patch-'));
  t.after(() => rm(dir, { recursive: true, force: true }));

  const opts = harnessOptions({
    root: ROOT,
    env: { SHALLOWGROOVE_DATA_DIR: dir, SHALLOWGROOVE_MODEL: 'deepseek-v4-flash' },
    sessionId: '00000000-0000-4000-8000-000000000001',
    bridgeToken: 'tok',
    bridgeURL: 'http://127.0.0.1:9999/api/assistant/internal',
  });
  opts.env.SHALLOWGROOVE_FX = '1';
  await prepareHarnessHome(opts);
  const patchText = await readFile(opts.patches[0], 'utf8');
  assert.match(patchText, /id: hexblocks-service\s+disabled: true/);
  assert.match(patchText, /id: hexblocks-tools\s+disabled: true/);
  assert.match(patchText, /id: hexblocks-skills\s+disabled: true/);
});

test('ShallowGroove DSH 0.3.0-rc.4 harness boots cleanly with music-tools + HexBlocks plugin bundle', { skip: siblingBridgeSkip }, async t => {
  assert.ok(existsSync(BRIDGE_SCRIPT));
  const daemon = await spawnSimDaemon(t);
  const dataDir = await mkdtemp(join(tmpdir(), 'sg-dsh-hex-'));
  t.after(() => rm(dataDir, { recursive: true, force: true }));

  const opts = harnessOptions({
    root: ROOT,
    env: {
      SHALLOWGROOVE_DATA_DIR: dataDir,
      HEXBLOCKS_DAEMON_URL: daemon.url,
      HEXBLOCKS_AUTO_SPAWN: '0',
      DEEPSEEK_API_KEY: 'sk-test-placeholder',
    },
    sessionId: '00000000-0000-4000-8000-000000000002',
    bridgeToken: 'test-token',
    bridgeURL: 'http://127.0.0.1:9999/api/assistant/internal',
  });
  await prepareHarnessHome(opts);

  const harness = new DeepSeekHarness(opts as any);
  t.after(async () => { await harness.close().catch(() => {}); });
  await harness.start();
  // Verify daemon is still healthy and responsive after DSH harness connects
  const snapResp = await fetch(`${daemon.url}/api/snapshot`);
  assert.equal(snapResp.status, 200);
  const snap = await snapResp.json() as any;
  assert.ok(snap.modules.length >= 1);
});
