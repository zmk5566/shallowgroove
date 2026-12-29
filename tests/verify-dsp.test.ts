import {test, after} from 'node:test';
import assert from 'node:assert/strict';
import {verifyDspDraft, shutdownSandbox, hasNativeVerifierBinary} from '../server/music-plugin/verify-dsp.mjs';

const requireNative = process.env.SG_REQUIRE_NATIVE_TESTS === '1';
const nativeSkip = !requireNative && !hasNativeVerifierBinary()
  ? 'ShallowGrooveEngine native binary not built yet (set SG_REQUIRE_NATIVE_TESTS=1 to fail)'
  : false;

after(async () => {
  await shutdownSandbox();
});

test('verifyDspDraft rejects empty or oversized source without invoking native engine', async () => {
  const empty = await verifyDspDraft('   ', {mode: 'effect', throwOnFail: false});
  assert.equal(empty.ok, false);
  assert.equal(empty.stage, 'input');
  assert.equal(empty.reason, 'invalid_source');
});

test('verifyDspDraft verifies a valid low-pass filter and detects negative spectral centroid shift', {skip: nativeSkip}, async () => {
  const lpf = `
declare name "Warm LPF";
import("stdfaust.lib");
cut = hslider("Cutoff", 600, 100, 12000, 1) : si.smoo;
process = fi.lowpass(2, cut), fi.lowpass(2, cut);
`;
  const res = await verifyDspDraft(lpf, {mode: 'effect', throwOnFail: false});
  assert.equal(res.ok, true, res.error ?? 'expected ok');
  assert.equal(res.stage, 'verified');
  assert.ok(res.telemetry.deltaSpectralCentroidHz < -300, `expected centroid drop, got ${res.telemetry.deltaSpectralCentroidHz}`);
  assert.ok(res.parameters.some((p: {label: string}) => p.label === 'Cutoff'));
});

test('verifyDspDraft verifies a stereo delay and detects increased tail energy and stereo width', {skip: nativeSkip}, async () => {
  const delay = `
declare name "PingPong Delay";
import("stdfaust.lib");
dl = de.delay(48000, int(0.18 * ma.SR));
dr = de.delay(48000, int(0.27 * ma.SR));
process = par(i, 2, _) : (\\(l, r).(l + 0.55 * dl(l), r + 0.55 * dr(r)));
`;
  const res = await verifyDspDraft(delay, {mode: 'effect', throwOnFail: false});
  assert.equal(res.ok, true, res.error ?? 'expected ok');
  assert.ok(res.telemetry.tailEnergyRatioDb > -25, `expected delay tail energy, got ${res.telemetry.tailEnergyRatioDb}`);
  assert.ok(res.telemetry.stereoDiffRatio > 0.1, `expected stereo difference, got ${res.telemetry.stereoDiffRatio}`);
});

test('verifyDspDraft verifies a polyphonic synth instrument in auto mode', {skip: nativeSkip}, async () => {
  const synth = `
declare name "Simple Saw";
import("stdfaust.lib");
freq = hslider("freq", 440, 20, 20000, 0.01);
gain = hslider("gain", 0.5, 0, 1, 0.01);
gate = button("gate");
env = en.adsr(0.01, 0.1, 0.7, 0.2, gate);
process = os.sawtooth(freq) * env * gain * 0.3 <: _, _;
`;
  const res = await verifyDspDraft(synth, {mode: 'auto', throwOnFail: false});
  assert.equal(res.ok, true, res.error ?? 'expected ok');
  assert.equal(res.mode, 'instrument');
  assert.ok(res.telemetry.rmsDbFS > -40);
});

test('verifyDspDraft rejects syntax errors at compile stage', {skip: nativeSkip}, async () => {
  const res = await verifyDspDraft('process = ;', {mode: 'effect', throwOnFail: false});
  assert.equal(res.ok, false);
  assert.equal(res.stage, 'compile');
});

test('verifyDspDraft rejects silent, severely clipping, and unguarded compressor overshoot effects', {skip: nativeSkip}, async () => {
  const silent = await verifyDspDraft('process = _, _ : *(0), *(0);', {mode: 'effect', throwOnFail: false});
  assert.equal(silent.ok, false);
  assert.equal(silent.stage, 'acoustic');
  assert.equal(silent.reason, 'silent');

  const blowup = await verifyDspDraft('process = _, _ : *(80), *(80);', {mode: 'effect', throwOnFail: false});
  assert.equal(blowup.ok, false);
  assert.equal(blowup.stage, 'acoustic');
  assert.equal(blowup.reason, 'clipping');

  // Slow-attack compressor with +6 dB unguarded makeup gain overshoots the hot -1.5 dBFS transient probe
  const overshootComp = `
declare name "Overshoot Comp";
import("stdfaust.lib");
process = co.compressor_stereo(4, -20, 0.015, 0.15) : *(ba.db2linear(6)), *(ba.db2linear(6));
`;
  const over = await verifyDspDraft(overshootComp, {mode: 'effect', throwOnFail: false});
  assert.equal(over.ok, false);
  assert.equal(over.stage, 'acoustic');
  assert.equal(over.reason, 'clipping');
});
