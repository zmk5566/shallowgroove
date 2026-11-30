import { resolve } from 'node:path';
import { nativeGraph, nativeSequence, busNames } from '../src/audio/native-preview.ts';
import { bpmAtTick } from '../src/model/tempo.ts';
import { withAudioExtent } from '../src/model/audio-clips.ts';
import nativeAudio from '../desktop/native-audio.cjs';
import exporter from '../desktop/export-audio.cjs';
import { createRenderer as wasmRenderer } from '../desktop/export-wasm.mjs';

// Build the same rack/sequence view consumed by the desktop exporter. A saved
// effect contains every slider address and value (including Mix and BPM).
function effectChain(devices, isReturn) {
  return devices.map(device => {
    const wetOnly = isReturn && ['delay', 'reverb', 'custom'].includes(device.kind);
    const values = { ...device.values };
    const controls = Object.keys(values).map(address => {
      const label = address.split('/').at(-1);
      if (wetOnly && label === 'Mix') values[address] = 1;
      // The Faust parameter clamps scheduled values to its compiled range.
      return { address, label, min: -Infinity, max: Infinity };
    });
    return { ...device, controls, values, wetOnly };
  });
}

function arrangement(session) {
  const { project, voices, chains, sends, buses } = session;
  const tracks = project.tracks.map((_, i) => ({
    amounts: sends[i], effects: effectChain(chains[i], false),
  }));
  const returns = Object.fromEntries(busNames.map((bus, i) => [
    bus, { ...buses[i], effects: effectChain(chains[tracks.length + i], bus !== 'master') },
  ]));
  const chain = channel => typeof channel === 'number' ? tracks[channel] : returns[channel];
  const timingProject = withAudioExtent(project);
  return {
    project, timingProject, voices, bpm: bpmAtTick(timingProject, 0),
    effects: { tracks, returns, master: returns.master, chain },
    automationTarget(lane) {
      const i = project.tracks.findIndex(track => track.id === lane.trackId);
      const rack = i >= 0 ? tracks[i] : Object.hasOwn(returns, lane.trackId) && returns[lane.trackId];
      if (!rack) return false;
      if (lane.device === 'mixer') return (i >= 0 ? ['gain', 'pan', 'send.delay', 'send.reverb'] : ['gain']).includes(lane.address);
      if (lane.device === 'instrument') return i >= 0 && project.tracks[i].kind !== 'audio';
      const fx = rack.effects.find(device => device.id === lane.device);
      const control = fx?.controls.find(item => item.address === lane.address);
      return control && control.label !== 'BPM' && !(fx.wetOnly && control.label === 'Mix');
    },
  };
}

export async function renderSession(session, { path, sampleRate = 48000, bitDepth = 24, signal }) {
  const engine = arrangement(session);
  const binary = resolve(import.meta.dirname, '..', 'build-native', nativeAudio.engineName());
  const native = nativeAudio.createNativeAudio({ binary }).status().available;
  const result = await exporter.exportAudio({
    path, sampleRate, bitDepth, binary, signal,
    graph: nativeGraph(engine), sequence: nativeSequence(engine),
    createRenderer: native ? undefined : wasmRenderer,
  });
  return { ...result, bitDepth, backend: native ? 'native' : 'wasm' };
}
