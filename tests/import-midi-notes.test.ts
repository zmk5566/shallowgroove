import test from 'node:test';
import assert from 'node:assert/strict';
import {bulkImportNotes, inspectNotes} from '../src/model/notes.ts';
import {validateSession, type Session} from '../src/model/session.ts';
import type {Project} from '../src/model/project';

function makeProject(ppqn = 480, bpm = 120): Project {
  const beatUs = Math.round(60_000_000 / bpm);
  return {
    schema: 'test',
    title: 'Bulk Import Test',
    timing: {
      ppqn,
      bpm,
      end_tick: ppqn * 16,
      default_tempo_us_per_quarter: beatUs,
    },
    global_events: [],
    tracks: [
      {
        id: 'trk-1',
        name: 'Lead',
        user_named: true,
        midi_channel: 1,
        events: [],
        gain: 1,
        pan: 0,
        mute: false,
        solo: false,
      },
    ],
    clips: [],
  };
}

function makeSession(project: Project): Session {
  return {
    project,
    voices: project.tracks.map(() => ({code: 'import("stdfaust.lib"); process = 0, 0;', values: {}, trim: 1, basePan: 0})),
    chains: project.tracks.map(() => []).concat([[], [], []]),
    sends: project.tracks.map(() => ({delay: 0, reverb: 0})),
    buses: [
      {level: 1, muted: false},
      {level: 1, muted: false},
      {level: 1, muted: false},
    ],
  };
}

test('bulkImportNotes rescales sourcePpqn, applies BPM via withTempo, and keeps session valid', () => {
  const proj = makeProject(960, 120);
  const res = bulkImportNotes(proj, 0, {
    sourcePpqn: 480,
    bpm: 132,
    notes: [
      {tick: 0, end: 480, pitch: 60, velocity: 100},
      {tick: 480, end: 960, pitch: 64, velocity: 90},
    ],
  });
  assert.equal(res.importedNotes, 2);
  assert.equal(res.rescaledFromPpqn, 480);
  assert.equal(res.project.timing.bpm, 132);
  assert.equal(res.project.timing.ppqn, 960);

  const inspected = inspectNotes(res.project, 0);
  assert.equal(inspected.notes.length, 2);
  assert.equal(inspected.notes[0].tick, 0);
  assert.equal(inspected.notes[0].end, 960);
  assert.equal(inspected.notes[1].tick, 960);
  assert.equal(inspected.notes[1].end, 1920);

  validateSession(makeSession(res.project));
});

test('bulkImportNotes trims same-pitch overlaps against both incoming and existing retained notes', () => {
  const first = bulkImportNotes(makeProject(480, 120), 0, {
    notes: [{tick: 240, end: 720, pitch: 60, velocity: 100}],
  });
  const second = bulkImportNotes(first.project, 0, {
    replace: false,
    notes: [
      {tick: 0, end: 480, pitch: 60, velocity: 90},
      {tick: 300, end: 600, pitch: 60, velocity: 80},
      {tick: 600, end: 960, pitch: 60, velocity: 85},
    ],
  });
  assert.equal(second.importedNotes, 2);
  const notes = inspectNotes(second.project, 0).notes;
  assert.deepEqual(
    notes.map(n => [n.tick, n.end, n.pitch]),
    [
      [0, 240, 60],
      [240, 720, 60],
      [720, 960, 60],
    ],
  );
  validateSession(makeSession(second.project));
});

test('bulkImportNotes refuses replace:true on clip-referenced tracks and rejects empty valid batches', () => {
  const proj = makeProject(480, 120);
  proj.clips = [{id: 'clip-1', name: 'Phrase', length: 1920, channel: 1, events: []}];
  proj.tracks[0].clipRefs = [{id: 'ref-1', clipId: 'clip-1', start: 0}];

  assert.throws(
    () => bulkImportNotes(proj, 0, {replace: true, notes: [{tick: 0, end: 240, pitch: 60}]}),
    /linked clip references/i,
  );
  assert.throws(
    () => bulkImportNotes(makeProject(480, 120), 0, {notes: [{tick: 100, end: 100, pitch: 60}]}),
    /No valid MIDI notes/i,
  );
});
