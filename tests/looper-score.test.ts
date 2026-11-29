import assert from 'node:assert/strict';
import {test} from 'node:test';
import {LooperScore,summarizeScore} from '../src/audio/looper-score.ts';

test('performance scores preserve pickups, carried notes, chord releases and expression',()=>{
 const s=new LooperScore();
 s.input([176,11,40],2);
 s.input([144,65,99],3.75);
 s.input([144,60,80],4.51);s.input([145,60,77],4.51);
 s.input([177,123,0],4.99);s.input([176,11,70],5.1);s.input([128,60,2],5.25);
 assert.deepEqual(s.describe(4,6,'1/16'),{
  beats:2,notes:[[0,65,2,99,'in+out'],[.5,60,.5,77],[.5,60,.75,80]],cc11:[[0,40],[1.1,70]]
 });
 s.input([144,65,0],6.25);s.input([144,70,100],6.5);s.input([128,70,0],6.75);
 assert.deepEqual(s.describe(6,7,'off').notes,[[0,65,.25,99,'in'],[.5,70,.25,100]]);
 s.clear();assert.deepEqual(s.describe(6,7,'off'),{beats:1,notes:[]});
});

test('quantization changes descriptions only and keeps retriggers and boundary grace notes',()=>{
 const s=new LooperScore();s.input([144,64,110],.32);s.input([144,64,80],.68);s.input([176,120,0],.99);
 s.input([144,72,70],1.98);s.input([128,72,0],1.99);
 assert.deepEqual(s.describe(0,2,'1/8T').notes,[[.3333,64,.3334,110],[.6667,64,.3333,80],[1.98,72,.01,70]]);
 assert.deepEqual(s.describe(0,2,'off').notes,[[.32,64,.36,110],[.68,64,.31,80],[1.98,72,.01,70]]);
});

test('dense history samples complete notes over the whole span and reports omissions',()=>{
 const s=new LooperScore();
 for(let i=0;i<100;i++){s.input([144,60,80],i/10);s.input([128,60,0],i/10+.05);}
 const summary=summarizeScore(s.describe(0,10,'off'),8);
 assert.equal(summary.notes.length,8);assert.equal(summary.omittedNotes,92);
 assert.deepEqual(summary.notes[0],[0,60,.05,80]);assert.deepEqual(summary.notes.at(-1),[9.9,60,.05,80]);
});
