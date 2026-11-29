import assert from 'node:assert/strict';
import {test} from 'node:test';
import {PerformanceLoopers} from '../src/audio/performance-loopers.ts';
import {PerformanceMidi} from '../src/audio/performance-midi.ts';
import {cyhuluLooperGraph} from '../src/model/cyhulu-flute.ts';
import {validatePerformance} from '../src/model/performance.ts';
import type {LooperRequest} from '../src/assistant/looper-phrase.ts';

test('CyHulu note and breath drive a response on its own track, with silent startup and cleanup',()=>{
 const graph=cyhuluLooperGraph('human','/flute/breath','answer-track','/flute/breath','bass-track');
 validatePerformance(graph);
 const requests:LooperRequest[]=[],messages:number[][]=[],tracks=['human','answer-track','bass-track'].map((id,i)=>({id,midi_channel:i+1}));
 let beat=0;
 const bank=new PerformanceLoopers(async(req,_signal,accept)=>{
  requests.push(req);
  accept({beats:req.beats,notes:[{at:0,dur:req.beats,pitch:65,vel:85}],expression:[{at:0,value:66}]});
 },(id,msg)=>router.generatedMidi(id,msg));
 const router=new PerformanceMidi((track,msg)=>messages.push([track,...msg]),()=>beat*500,(id,msg)=>bank.input(id,msg,beat));
 function frame(at:number,pitch=60,gate=0,breath=.5){
  beat=at;
  const v={pitch,open:gate,breath};
  router.sync(graph,tracks,v,120,[],-1);
  bank.update(graph,{beat,bpm:120,barBeats:4},v);
 }
 try{
  frame(0);assert.equal(bank.snapshot().answer.on,false);assert.equal(requests.length,0);
  bank.action('answer','toggle');
  assert.equal(bank.snapshot().answer.countRemaining,4);
  frame(.1,90,1);frame(1,90,0);assert.equal(bank.snapshot().answer.countRemaining,3);
  frame(2);frame(3);assert.equal(bank.snapshot().answer.countRemaining,1);
  frame(4);assert.equal(bank.snapshot().answer.status,'listening');
  frame(4.1,60,1);frame(5,62,1);frame(6,62,1);assert.equal(requests.length,0);
  for(let at=6.25;at<11.75;at+=.25)frame(at,65,1,.8);
  frame(11.75,65,0,.1);assert.equal(requests.length,1);
  frame(12);assert.equal(requests.length,2);
  assert.match(requests[1].context,/65/);
  assert.ok(messages.some(([track,status,pitch])=>track===1&&status===145&&pitch===65));
  assert.equal(bank.expression('answer'),66/127);assert.equal(bank.snapshot().backing.on,false);
  const preview=bank.snapshot().answer.preview;
  assert.ok(preview);
  bank.suspend();assert.ok(messages.some(([track,status,pitch])=>track===1&&status===129&&pitch===65));
  assert.equal(messages.some(([track])=>track===2),false);
  bank.update(undefined,{beat:0,bpm:120,barBeats:4},{});
  assert.equal(bank.snapshot().answer.preview,preview);
  frame(13);assert.equal(bank.snapshot().answer.on,false);assert.equal(bank.snapshot().answer.preview,preview);
  assert.equal(requests.length,2);
  bank.dispose();assert.deepEqual(bank.snapshot(),{});
 }finally{bank.dispose();router.stop();}
});

test('the example plays without OSC and both loopers receive the keyboard phrase',()=>{
 const graph=cyhuluLooperGraph('human','/breath','reply','/breath','bass');
 validatePerformance(graph);
 const played:number[][]=[],heard:[string,...number[]][]=[],shown:[string,...number[]][]=[];
 const router=new PerformanceMidi((track,data)=>played.push([track,...data]),()=>0,
  (id,data)=>heard.push([id,...data]),undefined,undefined,(id,data)=>shown.push([id,...data]));
 try{
  router.sync(graph,['human','reply','bass'].map((id,i)=>({id,midi_channel:i+1})),{},120,[],-1);
  router.keyboardMidi('player-keys',[144,60,100]);router.keyboardMidi('player-keys',[128,60,0]);
  router.generatedMidi('answer',[144,67,80]);router.generatedMidi('answer',[128,67,0]);
  assert.deepEqual(played,[[0,144,60,100],[0,128,60,0],[1,145,67,80],[1,129,67,0]]);
  for(const id of ['answer','backing'])assert.deepEqual(heard.filter(e=>e[0]===id),[[id,144,60,100],[id,128,60,0]]);
  assert.deepEqual(shown,[['reply-keys',144,67,80],['reply-keys',128,67,0]]);
 }finally{router.stop();}
});
