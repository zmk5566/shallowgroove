import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {lookupFaustApi, loadFaustApiIndex, findFaustLibraryDir} from '../server/music-plugin/faust-api.mjs';
import {buildMusicTools, allowsMusicCommand} from '../server/music-plugin/index.mjs';

const requireFaust = process.env.SG_REQUIRE_FAUST_TESTS === '1';
const faustSkip = !requireFaust && !findFaustLibraryDir()
  ? 'Local stdfaust.lib not installed (set SG_REQUIRE_FAUST_TESTS=1 to fail)'
  : false;

test('lookupFaustApi parses and ranks signatures from any stdfaust.lib directory', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'sg-faust-lib-'));
  t.after(() => rm(dir, {recursive: true, force: true}));
  await writeFile(join(dir, 'stdfaust.lib'), 'fi = library("filters.lib");\n');
  await writeFile(join(dir, 'filters.lib'), [
    '//-------`(fi.)resonlp`-------',
    '// Second-order resonant lowpass filter.',
    '// #### Usage',
    '// ```',
    '// _ : resonlp(fc, Q, gain) : _',
    '// ```',
    '//----------------',
  ].join('\n'));
  const res = lookupFaustApi({query: 'resonlp', limit: 2}, {SG_FAUST_LIBRARY_DIR: dir});
  assert.equal(res.available, true);
  assert.equal(res.matches[0].symbol, 'fi.resonlp');
  assert.match(res.matches[0].usage, /resonlp\(fc,\s*Q,\s*gain\)/);
});

test('loadFaustApiIndex discovers stdfaust.lib namespaces and parses functions', {skip: faustSkip}, () => {
  const idx = loadFaustApiIndex();
  assert.ok(idx.dir, 'expected local stdfaust.lib directory');
  assert.equal(idx.namespaces.fi, 'filters.lib');
  assert.equal(idx.namespaces.co, 'compressors.lib');
  assert.equal(idx.namespaces.re, 'reverbs.lib');
  assert.ok(idx.entries.length > 400, `expected >400 indexed Faust API entries, got ${idx.entries.length}`);
});

test('lookupFaustApi resolves exact signatures for frequently hallucinated Faust functions', {skip: faustSkip}, () => {
  const bp = lookupFaustApi({query: 'fi.bandpass', limit: 3});
  assert.equal(bp.available, true);
  assert.equal(bp.matches[0].symbol, 'fi.bandpass');
  assert.match(bp.matches[0].usage, /bandpass\(Nh,\s*fl,\s*fu\)/);

  const rbp = lookupFaustApi({query: 'resonbp', limit: 3});
  assert.equal(rbp.matches[0].symbol, 'fi.resonbp');
  assert.match(rbp.matches[0].usage, /resonbp\(fc,\s*Q,\s*gain\)/);

  const tanh = lookupFaustApi({query: 'tanh', limit: 5});
  assert.ok(tanh.matches.some(m => m.symbol === 'ma.tanh'));

  const db = lookupFaustApi({query: 'db2linear', limit: 3});
  assert.equal(db.matches[0].symbol, 'ba.db2linear');

  const comp = lookupFaustApi({query: 'stereo compressor', library: 'co', limit: 5});
  assert.ok(comp.matches.some(m => m.symbol === 'co.compressor_stereo'));

  const rev = lookupFaustApi({query: 'stereo_freeverb', limit: 3, includeTest: true});
  assert.equal(rev.matches[0].symbol, 're.stereo_freeverb');
  assert.ok(rev.matches[0].usage.length > 0);
});

test('lookup_faust_api is exposed in both studio and VST3 FX modes and executes locally', async () => {
  assert.equal(allowsMusicCommand('lookup_faust_api', false), true);
  assert.equal(allowsMusicCommand('lookup_faust_api', true), true);
  const tools = buildMusicTools();
  const tool = tools.find(t => t.name === 'lookup_faust_api');
  assert.ok(tool);
  const raw = await tool.execute({query: 'fi.resonlp', limit: 2}, {});
  const parsed = JSON.parse(raw);
  if (findFaustLibraryDir()) {
    assert.equal(parsed.available, true);
    assert.equal(parsed.matches[0].symbol, 'fi.resonlp');
  } else {
    assert.equal(parsed.available, false);
  }
});
