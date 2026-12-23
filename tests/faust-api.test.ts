import {test} from 'node:test';
import assert from 'node:assert/strict';
import {lookupFaustApi, loadFaustApiIndex} from '../server/music-plugin/faust-api.mjs';
import {buildMusicTools, allowsMusicCommand} from '../server/music-plugin/index.mjs';

test('loadFaustApiIndex discovers stdfaust.lib namespaces and parses functions', () => {
  const idx = loadFaustApiIndex();
  assert.ok(idx.dir, 'expected local stdfaust.lib directory');
  assert.equal(idx.namespaces.fi, 'filters.lib');
  assert.equal(idx.namespaces.co, 'compressors.lib');
  assert.equal(idx.namespaces.re, 'reverbs.lib');
  assert.ok(idx.entries.length > 400, `expected >400 indexed Faust API entries, got ${idx.entries.length}`);
});

test('lookupFaustApi resolves exact signatures for frequently hallucinated Faust functions', () => {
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
  assert.equal(parsed.available, true);
  assert.equal(parsed.matches[0].symbol, 'fi.resonlp');
});
