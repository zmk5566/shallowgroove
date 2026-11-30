import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync, readFileSync, existsSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {validateSession, type Session} from '../src/model/session.ts';
import {libraryKinds} from '../src/model/effect-library.ts';

const root = resolve(import.meta.dirname, '..');
const demoDir = join(root, 'demo-projects');
const rackDir = join(demoDir, 'racks');

test('every bundled demo project and companion rack passes full Session validation', () => {
 const files = readdirSync(demoDir).filter(f => f.endsWith('.json')).sort();
 assert.ok(files.length >= 5, 'Expected bundled demo projects');
 for (const file of files) {
  const id = file.replace(/\.json$/, '');
  const project = JSON.parse(readFileSync(join(demoDir, file), 'utf8'));
  const n = project.tracks.length;
  const rackPath = join(rackDir, file);
  const rack = existsSync(rackPath) ? JSON.parse(readFileSync(rackPath, 'utf8')) : null;

  const fxIdsByTrack = new Map<string, Set<string>>();
  const chains: Session['chains'] = Array.from({length: n + 3}, () => []);
  if (rack?.chains) {
   for (const [key, list] of Object.entries(rack.chains as Record<string, {id?: string; kind: string; values?: Record<string, number>; bypassed?: boolean}[]>)) {
    const idx = key === 'delay' ? n : key === 'reverb' ? n + 1 : key === 'master' ? n + 2 : Number(key);
    assert.ok(Number.isInteger(idx) && idx >= 0 && idx < n + 3, `${id}: invalid rack target ${key}`);
    const trackId = idx < n ? project.tracks[idx].id : key;
    const idSet = fxIdsByTrack.get(trackId) ?? new Set<string>();
    for (const fx of list) {
     assert.ok(libraryKinds.includes(fx.kind as (typeof libraryKinds)[number]), `${id}: unknown effect kind ${fx.kind}`);
     const fxId = fx.id ?? `${key}-${fx.kind}`;
     idSet.add(fxId);
     chains[idx].push({id: fxId, kind: fx.kind as Session['chains'][number][number]['kind'], code: 'process=_,_;', values: fx.values ?? {}, bypassed: !!fx.bypassed});
    }
    fxIdsByTrack.set(trackId, idSet);
   }
  }

  // Verify every effect automation lane targets an actual mounted effect ID on that track
  for (const lane of project.automation ?? []) {
   if (lane.device !== 'instrument' && lane.device !== 'mixer' && lane.device !== 'stage') {
    const mounted = fxIdsByTrack.get(lane.trackId);
    assert.ok(mounted?.has(lane.device), `${id}: automation lane ${lane.id} targets missing device ${lane.device} on track ${lane.trackId}`);
   }
  }

  const sends = Array.from({length: n}, (_, i) => ({
   delay: rack?.sends?.[i]?.delay ?? 0,
   reverb: rack?.sends?.[i]?.reverb ?? 0,
  }));
  const buses = [
   {level: rack?.buses?.delay?.level ?? 1, muted: !!rack?.buses?.delay?.muted},
   {level: rack?.buses?.reverb?.level ?? 1, muted: !!rack?.buses?.reverb?.muted},
   {level: rack?.buses?.master?.level ?? 1, muted: !!rack?.buses?.master?.muted},
  ];
  const session: Session = {
   project,
   voices: project.tracks.map(() => ({code: 'process=_,_;', values: {}, trim: 1, basePan: 0})),
   chains,
   sends,
   buses,
  };
  assert.doesNotThrow(() => validateSession(session), `${id}: validateSession failed`);
 }
});
