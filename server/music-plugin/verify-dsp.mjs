import {existsSync} from 'node:fs';
import {resolve} from 'node:path';
import {performance} from 'node:perf_hooks';
import nativeAudio from '../../desktop/native-audio.cjs';

const SAMPLE_RATE = 48000;
const PROBE_FRAMES = Math.round(SAMPLE_RATE * 0.8); // 0.3s active excitation + 0.5s silent tail
const ACTIVE_END = Math.round(SAMPLE_RATE * 0.32);
const TAIL_START = Math.round(SAMPLE_RATE * 0.36);
const MAX_CODE_BYTES = 60000;
const EPS = 1e-12;

export function resolveVerifierBinary() {
  const root = resolve(import.meta.dirname, '../..');
  const name = nativeAudio.engineName();
  const candidates = [
    process.env.SG_TEST_NATIVE_BINARY,
    resolve(root, '../runtime/native', name),
    resolve(root, 'build-native', name),
    resolve(root, 'build/windows-x64-native', name),
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (existsSync(candidate)) return candidate;
  }
  return resolve(root, 'build-native', name);
}

export function hasNativeVerifierBinary() {
  return nativeAudio.createNativeAudio({binary: resolveVerifierBinary()}).status().available;
}

function resolveBinary() {
  return resolveVerifierBinary();
}

// Deterministic broadband + multi-harmonic centered stereo probe for FX telemetry.
function buildSyntheticFxProbe() {
  const left = new Float32Array(PROBE_FRAMES);
  const right = new Float32Array(PROBE_FRAMES);
  let seed = 0x12345678;
  const rand = () => {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return (seed / 0xffffffff) * 2 - 1;
  };
  const freqs = [110, 220, 330, 440, 880, 1760, 3520, 7040];
  const amps = [0.16, 0.18, 0.12, 0.16, 0.14, 0.12, 0.10, 0.08];
  const impulseAt = Math.round(SAMPLE_RATE * 0.01);
  const impulseLen = Math.round(SAMPLE_RATE * 0.008);
  const hotTransientAt = Math.round(SAMPLE_RATE * 0.032);
  const hotTransientLen = Math.round(SAMPLE_RATE * 0.014);
  const toneStart = Math.round(SAMPLE_RATE * 0.05);
  const toneEnd = Math.round(SAMPLE_RATE * 0.285);
  const fade = Math.round(SAMPLE_RATE * 0.012);

  for (let i = 0; i < PROBE_FRAMES; i++) {
    let x = 0;
    if (i >= impulseAt && i < impulseAt + impulseLen) {
      const env = Math.exp(-((i - impulseAt) / (impulseLen * 0.28)));
      x += 0.42 * env * rand();
    }
    // Brief -1.5 dBFS (~0.84) sharp-onset transient burst so slow-attack compressor overshoots and limiters are exercised.
    if (i >= hotTransientAt && i < hotTransientAt + hotTransientLen) {
      const u = (i - hotTransientAt) / hotTransientLen;
      const env = Math.min(1, u / 0.06) * Math.exp(-u * 2.2);
      const t = (i - hotTransientAt) / SAMPLE_RATE;
      x += 0.92 * env * Math.sin(2 * Math.PI * 330 * t + Math.PI / 4);
    }
    if (i >= toneStart && i < toneEnd) {
      let env = 1;
      if (i - toneStart < fade) env = 0.5 - 0.5 * Math.cos(Math.PI * (i - toneStart) / fade);
      else if (toneEnd - i < fade) env = 0.5 - 0.5 * Math.cos(Math.PI * (toneEnd - i) / fade);
      const t = i / SAMPLE_RATE;
      let sum = 0;
      for (let k = 0; k < freqs.length; k++) sum += amps[k] * Math.sin(2 * Math.PI * freqs[k] * t);
      x += 0.48 * env * sum;
    }
    left[i] = Math.max(-0.85, Math.min(0.85, x));
    right[i] = left[i];
  }
  return {left, right};
}

export function floatStereoToAudioAsset(left, right, sampleRate = SAMPLE_RATE) {
  const frames = left.length;
  const pcm16 = new Int16Array(frames * 2);
  for (let i = 0; i < frames; i++) {
    const l = Math.max(-1, Math.min(1, left[i]));
    const r = Math.max(-1, Math.min(1, right[i]));
    pcm16[i * 2] = Math.round(l * 32767);
    pcm16[i * 2 + 1] = Math.round(r * 32767);
  }
  return {
    sampleRate,
    channels: 2,
    frames,
    pcm: Buffer.from(pcm16.buffer).toString('base64'),
  };
}

export function encodeStereoWav(left, right, sampleRate = SAMPLE_RATE) {
  const frames = left.length;
  const dataBytes = frames * 4;
  const buf = Buffer.alloc(44 + dataBytes);
  buf.write('RIFF', 0);
  buf.writeUInt32LE(36 + dataBytes, 4);
  buf.write('WAVE', 8);
  buf.write('fmt ', 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20); // PCM
  buf.writeUInt16LE(2, 22); // stereo
  buf.writeUInt32LE(sampleRate, 24);
  buf.writeUInt32LE(sampleRate * 4, 28);
  buf.writeUInt16LE(4, 32);
  buf.writeUInt16LE(16, 34);
  buf.write('data', 36);
  buf.writeUInt32LE(dataBytes, 40);
  for (let i = 0; i < frames; i++) {
    const l = Math.max(-1, Math.min(1, left[i]));
    const r = Math.max(-1, Math.min(1, right[i]));
    buf.writeInt16LE(Math.round(l * 32767), 44 + i * 4);
    buf.writeInt16LE(Math.round(r * 32767), 44 + i * 4 + 2);
  }
  return buf;
}

// In-place radix-2 Cooley-Tukey FFT (power-of-two length N).
function fft(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      [re[i], re[j]] = [re[j], re[i]];
      [im[i], im[j]] = [im[j], im[i]];
    }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const half = len >> 1;
    const ang = (-2 * Math.PI) / len;
    const wRe = Math.cos(ang);
    const wIm = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let curRe = 1, curIm = 0;
      for (let j = 0; j < half; j++) {
        const uRe = re[i + j], uIm = im[i + j];
        const vRe = re[i + j + half] * curRe - im[i + j + half] * curIm;
        const vIm = re[i + j + half] * curIm + im[i + j + half] * curRe;
        re[i + j] = uRe + vRe;
        im[i + j] = uIm + vIm;
        re[i + j + half] = uRe - vRe;
        im[i + j + half] = uIm - vIm;
        const nextRe = curRe * wRe - curIm * wIm;
        curIm = curRe * wIm + curIm * wRe;
        curRe = nextRe;
      }
    }
  }
}

function spectralCentroidHz(left, right, start, end, sampleRate = SAMPLE_RATE) {
  const N = 2048;
  const hop = 1024;
  const re = new Float64Array(N);
  const im = new Float64Array(N);
  let weightedSum = 0;
  let totalPower = 0;
  for (let pos = start; pos + N <= end; pos += hop) {
    for (let i = 0; i < N; i++) {
      const win = 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (N - 1));
      re[i] = 0.5 * (left[pos + i] + right[pos + i]) * win;
      im[i] = 0;
    }
    fft(re, im);
    for (let k = 1; k <= N / 2; k++) {
      const mag2 = re[k] * re[k] + im[k] * im[k];
      const freq = (k * sampleRate) / N;
      weightedSum += freq * mag2;
      totalPower += mag2;
    }
  }
  return totalPower > EPS ? weightedSum / totalPower : 0;
}

const toDb = x => (x > 1e-6 ? 20 * Math.log10(x) : -120);
const round2 = x => Math.round(x * 100) / 100;

export function analyzeStereoBuffer(left, right, {activeEnd = ACTIVE_END, tailStart = TAIL_START, sampleRate = SAMPLE_RATE} = {}) {
  const n = Math.min(left.length, right.length);
  let finite = true;
  let peak = 0;
  let fullSq = 0;
  let activeSq = 0;
  let activeCount = 0;
  let tailSq = 0;
  let tailCount = 0;
  let diffSq = 0;
  let sumSq = 0;
  let clippedSamples = 0;

  for (let i = 0; i < n; i++) {
    const l = left[i], r = right[i];
    if (!Number.isFinite(l) || !Number.isFinite(r)) {
      finite = false;
      continue;
    }
    const al = Math.abs(l), ar = Math.abs(r);
    if (al > peak) peak = al;
    if (ar > peak) peak = ar;
    if (al >= 0.999) clippedSamples++;
    if (ar >= 0.999) clippedSamples++;
    const e = 0.5 * (l * l + r * r);
    fullSq += e;
    if (i < activeEnd) {
      activeSq += e;
      activeCount++;
    }
    if (i >= tailStart) {
      tailSq += e;
      tailCount++;
    }
    const d = l - r, s = l + r;
    diffSq += d * d;
    sumSq += s * s;
  }

  const rms = Math.sqrt(fullSq / Math.max(1, n));
  const activeRms = Math.sqrt(activeSq / Math.max(1, activeCount));
  const tailRms = Math.sqrt(tailSq / Math.max(1, tailCount));
  const rmsDbFS = toDb(rms);
  const activeRmsDbFS = toDb(activeRms);
  const tailRmsDbFS = toDb(tailRms);
  const peakDbFS = toDb(peak);
  const crestFactorDb = peakDbFS - activeRmsDbFS;
  const tailEnergyRatioDb = tailRmsDbFS - activeRmsDbFS;
  const stereoDiffRatio = sumSq > EPS ? Math.sqrt(diffSq / sumSq) : 0;
  const clippedFraction = clippedSamples / Math.max(1, 2 * n);
  const centroidHz = finite ? spectralCentroidHz(left, right, 0, Math.min(n, activeEnd), sampleRate) : 0;

  return {
    finite,
    peak: round2(peak),
    peakDbFS: round2(peakDbFS),
    rmsDbFS: round2(rmsDbFS),
    activeRmsDbFS: round2(activeRmsDbFS),
    tailRmsDbFS: round2(tailRmsDbFS),
    crestFactorDb: round2(crestFactorDb),
    tailEnergyRatioDb: round2(tailEnergyRatioDb),
    stereoDiffRatio: round2(stereoDiffRatio),
    clippedFraction: round2(clippedFraction),
    spectralCentroidHz: round2(centroidHz),
  };
}

const SYNTHETIC_FX_PROBE = buildSyntheticFxProbe();
const SYNTHETIC_FX_ASSET = floatStereoToAudioAsset(SYNTHETIC_FX_PROBE.left, SYNTHETIC_FX_PROBE.right, SAMPLE_RATE);
const DRY_FX_STATS = analyzeStereoBuffer(SYNTHETIC_FX_PROBE.left, SYNTHETIC_FX_PROBE.right);

// Persistent isolated headless sandbox worker with serialized queue and auto-recovery.
class HeadlessSandboxPool {
  constructor() {
    this.engine = null;
    this.queue = Promise.resolve();
  }
  ensure() {
    if (!this.engine) {
      this.engine = nativeAudio.createNativeAudio({
        binary: resolveBinary(),
        args: ['--headless', '--sample-rate', String(SAMPLE_RATE)],
        timeout: 15000,
      });
    }
    return this.engine;
  }
  async reset() {
    const old = this.engine;
    this.engine = null;
    if (old) {
      try { await old.stop(); } catch {}
    }
  }
  run(fn, signal) {
    const task = this.queue.then(async () => {
      signal?.throwIfAborted();
      const onAbort = () => { void this.reset(); };
      signal?.addEventListener('abort', onAbort, {once: true});
      try {
        const engine = this.ensure();
        return await fn(engine);
      } catch (err) {
        if (!this.engine?.status().running) await this.reset();
        throw err;
      } finally {
        signal?.removeEventListener('abort', onAbort);
      }
    });
    this.queue = task.catch(() => {});
    return task;
  }
}

export const sandboxPool = new HeadlessSandboxPool();

async function renderFrames(engine, totalFrames) {
  const left = new Float32Array(totalFrames);
  const right = new Float32Array(totalFrames);
  for (let offset = 0; offset < totalFrames; offset += 8192) {
    const chunk = Math.min(8192, totalFrames - offset);
    const out = await engine.request({op: 'render', frames: chunk});
    for (let i = 0; i < chunk; i++) {
      left[offset + i] = out.left[i];
      right[offset + i] = out.right[i];
    }
  }
  return {left, right};
}

function checkAcousticSafety(stats) {
  if (!stats.finite) {
    return {ok: false, reason: 'non_finite', message: 'DSP produced NaN or infinite samples during sandbox probe.'};
  }
  if (stats.rmsDbFS < -60) {
    return {ok: false, reason: 'silent', message: `DSP output is effectively silent (${stats.rmsDbFS} dBFS RMS). Check signal routing, gain, or gate/freq parameter names.`};
  }
  if (stats.peak > 1.25 || stats.clippedFraction > 0.25) {
    return {ok: false, reason: 'clipping', message: `DSP output severely clipped or diverged (peak=${stats.peak}, ${stats.peakDbFS} dBFS, clipped=${Math.round(stats.clippedFraction * 100)}%). Add gain staging, feedback damping, or soft limiting.`};
  }
  return {ok: true};
}

async function compileAndProbe(engine, code, mode, {acousticProbe = true, returnWav = false} = {}) {
  const t0 = performance.now();
  let loadRes;
  if (mode === 'effect') {
    loadRes = await engine.request({
      op: 'load',
      audioAssets: {probe: SYNTHETIC_FX_ASSET},
      racks: [{audioTrack: true, gain: 1, pan: 0, effects: [{id: 'effect', code}]}],
    });
  } else {
    loadRes = await engine.request({
      op: 'load',
      racks: [{instrument: code, effects: [], gain: 1, pan: 0}],
    });
  }
  const compileMs = Math.round(performance.now() - t0);
  const parameters = (loadRes.parameters?.[0] ?? []).map(p => ({
    label: p.label, address: p.address, min: p.min, max: p.max, init: p.init,
  }));

  if (!acousticProbe) {
    return {ok: true, mode, compileMs, probeMs: 0, parameters, telemetry: null};
  }

  const t1 = performance.now();
  if (mode === 'effect') {
    await engine.request({
      op: 'play',
      events: [],
      audioClips: [{assetId: 'probe', track: 0, time: 0, duration: PROBE_FRAMES / SAMPLE_RATE, offset: 0}],
      position: 0,
      end: PROBE_FRAMES / SAMPLE_RATE,
    });
  } else {
    await engine.request({
      op: 'play',
      events: [
        {time: 0.02, track: 0, status: 0x90, data1: 60, data2: 100},
        {time: 0.32, track: 0, status: 0x80, data1: 60, data2: 0},
      ],
      position: 0,
      end: PROBE_FRAMES / SAMPLE_RATE,
    });
  }
  const {left, right} = await renderFrames(engine, PROBE_FRAMES);
  const probeMs = Math.round(performance.now() - t1);
  const stats = analyzeStereoBuffer(left, right);
  const safety = checkAcousticSafety(stats);

  const telemetry = mode === 'effect'
    ? {
        rmsDbFS: stats.rmsDbFS,
        activeRmsDbFS: stats.activeRmsDbFS,
        deltaRmsDb: round2(stats.activeRmsDbFS - DRY_FX_STATS.activeRmsDbFS),
        peakDbFS: stats.peakDbFS,
        crestFactorDb: stats.crestFactorDb,
        deltaCrestFactorDb: round2(stats.crestFactorDb - DRY_FX_STATS.crestFactorDb),
        spectralCentroidHz: stats.spectralCentroidHz,
        deltaSpectralCentroidHz: round2(stats.spectralCentroidHz - DRY_FX_STATS.spectralCentroidHz),
        tailEnergyRatioDb: stats.tailEnergyRatioDb,
        stereoDiffRatio: stats.stereoDiffRatio,
      }
    : {
        rmsDbFS: stats.rmsDbFS,
        activeRmsDbFS: stats.activeRmsDbFS,
        peakDbFS: stats.peakDbFS,
        crestFactorDb: stats.crestFactorDb,
        spectralCentroidHz: stats.spectralCentroidHz,
        tailEnergyRatioDb: stats.tailEnergyRatioDb,
        stereoDiffRatio: stats.stereoDiffRatio,
      };

  const result = {
    ok: safety.ok,
    stage: safety.ok ? 'verified' : 'acoustic',
    reason: safety.reason ?? null,
    error: safety.ok ? null : safety.message,
    mode,
    compileMs,
    probeMs,
    parameters,
    telemetry,
  };
  if (returnWav) {
    result.wetWav = encodeStereoWav(left, right, SAMPLE_RATE);
    if (mode === 'effect') result.dryWav = encodeStereoWav(SYNTHETIC_FX_PROBE.left, SYNTHETIC_FX_PROBE.right, SAMPLE_RATE);
  }
  return result;
}

/**
 * Isolated headless Faust compilation and acoustic-probe verifier.
 * Throws structured Error on failure if `throwOnFail` is true (default for live tool bridge).
 */
export async function verifyDspDraft(code, {mode = 'effect', acousticProbe = true, returnWav = false, throwOnFail = true, signal} = {}) {
  if (typeof code !== 'string' || !code.trim() || Buffer.byteLength(code) > MAX_CODE_BYTES) {
    const err = Object.assign(Error('Expected a complete Faust DSP program of at most 60000 bytes.'), {stage: 'input', reason: 'invalid_source'});
    if (throwOnFail) throw err;
    return {ok: false, stage: 'input', reason: 'invalid_source', error: err.message};
  }
  const out = await sandboxPool.run(async engine => {
    try {
      const targetMode = mode === 'auto' ? 'effect' : mode;
      return await compileAndProbe(engine, code, targetMode, {acousticProbe, returnWav});
    } catch (firstErr) {
      if (mode === 'auto' && /Effect needs stereo input and output/i.test(String(firstErr.message))) {
        try {
          return await compileAndProbe(engine, code, 'instrument', {acousticProbe, returnWav});
        } catch (instErr) {
          return {ok: false, stage: 'compile', reason: 'compile_error', error: String(instErr.message || instErr)};
        }
      }
      return {ok: false, stage: 'compile', reason: 'compile_error', error: String(firstErr.message || firstErr)};
    }
  }, signal);

  if (!out.ok && throwOnFail) {
    const detail = out.telemetry ? `${out.error} Telemetry: ${JSON.stringify(out.telemetry)}` : out.error;
    throw Object.assign(Error(detail), {stage: out.stage, reason: out.reason, telemetry: out.telemetry});
  }
  return out;
}

/**
 * Offline render a Faust effect on an arbitrary stereo buffer (e.g., held-out real music stem)
 * or a Faust instrument on arbitrary MIDI events, inside the isolated headless sandbox.
 */
export async function renderCandidateOnStem({code, mode = 'effect', left, right, midiEvents, durationSec, sampleRate = SAMPLE_RATE, signal}) {
  return sandboxPool.run(async engine => {
    const totalFrames = Math.round((durationSec ?? (left ? left.length / sampleRate : 2.0)) * sampleRate);
    if (mode === 'effect') {
      const asset = floatStereoToAudioAsset(left, right, sampleRate);
      await engine.request({
        op: 'load',
        audioAssets: {stem: asset},
        racks: [{audioTrack: true, gain: 1, pan: 0, effects: [{id: 'effect', code}]}],
      });
      await engine.request({
        op: 'play',
        events: [],
        audioClips: [{assetId: 'stem', track: 0, time: 0, duration: left.length / sampleRate, offset: 0}],
        position: 0,
        end: totalFrames / sampleRate,
      });
    } else {
      await engine.request({
        op: 'load',
        racks: [{instrument: code, effects: [], gain: 1, pan: 0}],
      });
      await engine.request({
        op: 'play',
        events: midiEvents ?? [
          {time: 0.05, track: 0, status: 0x90, data1: 60, data2: 100},
          {time: 0.55, track: 0, status: 0x80, data1: 60, data2: 0},
          {time: 0.80, track: 0, status: 0x90, data1: 67, data2: 100},
          {time: 1.30, track: 0, status: 0x80, data1: 67, data2: 0},
        ],
        position: 0,
        end: totalFrames / sampleRate,
      });
    }
    return renderFrames(engine, totalFrames);
  }, signal);
}

export async function shutdownSandbox() {
  await sandboxPool.reset();
}
