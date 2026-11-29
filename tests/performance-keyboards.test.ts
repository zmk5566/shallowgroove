import assert from 'node:assert/strict';
import {test} from 'node:test';
import {PerformanceKeyboards} from '../src/components/performance-keyboards.ts';

test('canvas and panel share chords while each releases its own contacts',()=>{
 const sent:[string,number[]][]=[];
 const keys=new PerformanceKeyboards((id,data)=>sent.push([id,data]));
 const canvas=Symbol(),panel=Symbol();
 keys.arm('left');
 keys.press('left',canvas,'key:KeyA',60,90);
 keys.press('left',panel,'pointer:1',60,100);
 keys.press('left',canvas,'key:KeyD',64,90);
 keys.receive('left',[144,48,40]);
 assert.deepEqual([...keys.snapshot('left').pitches].sort(),[48,60,64]);
 keys.arm('right');
 assert.equal(keys.snapshot('right').armed,true);
 assert.equal(keys.snapshot('left').armed,false);
 assert.deepEqual([...keys.snapshot('left').pitches].sort(),[48,60]);
 keys.releaseOwner(panel);
 keys.receive('left',[128,48,0]);
 assert.deepEqual(sent,[['left',[144,60,90]],['left',[144,64,90]],['left',[128,64,0]],['left',[128,60,0]]]);
 assert.equal(keys.snapshot('left').pitches.size,0);
 keys.clear();assert.equal(keys.snapshot('right').armed,false);
});

test('incoming MIDI feedback follows independent channels without triggering local MIDI',()=>{
 const keys=new PerformanceKeyboards(()=>assert.fail('MIDI echo'));
 keys.receive('keys',[144,47,80]);keys.receive('keys',[145,47,90]);
 keys.receive('keys',[144,47,0]);assert.ok(keys.snapshot('keys').pitches.has(47));
 keys.receive('keys',[177,123,0]);assert.equal(keys.snapshot('keys').pitches.size,0);
});
