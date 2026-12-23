import {verifyDspDraft} from './verify-dsp.mjs';

// Isolated headless Faust compiler and acoustic-probe verifier.
export async function validateFxDraft(code, signal, options = {}) {
  return verifyDspDraft(code, {mode: 'effect', acousticProbe: true, throwOnFail: true, signal, ...options});
}
