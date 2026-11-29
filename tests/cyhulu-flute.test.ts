import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {PerformanceMidi} from '../src/audio/performance-midi.ts';
import {fluteGraph} from '../src/model/cyhulu-flute.ts';
import {evaluateRemaps,validatePerformance} from '../src/model/performance.ts';

const {createCyHuluDecoder}=createRequire(import.meta.url)('../desktop/cyhulu.cjs');
test('CyHulu fingers, breath register, release and stale reset drive the flute graph',()=>{
 const graph=fluteGraph('track','/Flute/Breath'),decoder=createCyHuluDecoder(),notes:number[][]=[];
 validatePerformance(graph);
 const router=new PerformanceMidi((_track,bytes)=>notes.push(bytes));
 const thresholds=new Map<string,boolean>();
 function deliver(samples:{args:number[]}[]){
  for(const {args:[pitch,open,breath]} of samples){
   const values={pitch,open,breath};
   evaluateRemaps(graph,values,thresholds);
   router.sync(graph,[{id:'track',midi_channel:1}],values,120,[],-1);
  }
 }
 function frame(mask:string,pressure:number){
  deliver(decoder.decode({address:'/arduino/sensors',types:'iiiiiiii',args:[...Array.from(mask,b=>Number(b)*255),pressure],time:0}));
 }
 const twice=(mask:string,pressure:number)=>{frame(mask,pressure);frame(mask,pressure);};
 try{
  assert.equal(decoder.decode({address:'/arduino/sensors',types:'ffffffff',args:Array(8).fill(255)}),null);
  twice('1111111',244);twice('1111111',252);twice('0001111',252);
  twice('1000000',252);twice('0000000',252);twice('0000000',240);
  twice('0000001',255);deliver(decoder.reset(250));frame('0000001',255);
  assert.deepEqual(notes.map(([status,pitch])=>[status,pitch]),[
   [144,66],[128,66],[144,69],[128,69],[144,74],[128,74],
   [144,83],[128,83],[144,81],[128,81]
  ]);
 }finally{router.stop();}
});

test('finger holes remain visible without breath and become unknown after timeout',()=>{
 const decoder=createCyHuluDecoder();
 const raw={address:'/arduino/sensors',types:'iiiiiiii',args:[0,0,0,255,255,255,255,240],time:123};
 assert.deepEqual(decoder.decode(raw).at(-1).args.slice(3),Array(7).fill(null));
 assert.deepEqual(decoder.decode(raw).at(-1).args,[0,0,0,0,0,0,1,1,1,1]);
 assert.deepEqual(decoder.reset(373).at(-1).args.slice(3),Array(7).fill(null));
});

test('S3 calibrated OSC state opens on the first positive pressure and releases at zero and isolates the active instrument',()=>{
 const decoder=createCyHuluDecoder();
 const frame=(pressure:number,address='/hulusi/A0764E640268/state')=>decoder.decode({address,types:'iiiiiiii',args:[255,255,255,255,255,255,255,pressure],time:0})?.at(-1).args;
 assert.deepEqual(frame(0),[0,0,0,1,1,1,1,1,1,1]);
 assert.deepEqual(frame(1)?.slice(0,3),[66,1,1/255]);
 assert.equal(frame(5)?.[1],1);assert.equal(frame(90)?.[0],69);
 assert.equal(frame(1)?.[1],1);assert.equal(frame(0)?.[1],0);assert.equal(frame(120,'/hulusi/other/state'),undefined);
 decoder.reset(250);assert.equal(frame(120,'/hulusi/other/state')?.[0],69);
});

test('one frame feeds seven finger cells without exposing seven scalar nodes',()=>{
 const graph=fluteGraph('flute-track','/Flute/Breath');
 validatePerformance(JSON.parse(JSON.stringify(graph)));
 const matrix=graph.nodes.find(n=>n.kind==='matrix');
 assert.ok(matrix?.kind==='matrix');
 assert.deepEqual(matrix.channels.map(c=>c.argument),[8,7,6,5,4,3,9]);
 assert.deepEqual(graph.routes?.filter(r=>r.target===matrix.id).map(r=>r.input),['frame']);
 assert.equal(graph.nodes.some(n=>n.id.startsWith('hole')),false);
 const badRange={...graph,nodes:graph.nodes.map(n=>n===matrix?{...n,inMin:2,inMax:1}:n)};
 assert.throws(()=>validatePerformance(badRange));
 assert.throws(()=>validatePerformance({...graph,routes:graph.routes?.map(r=>r.input==='frame'?{...r,source:'note'}:r)}));
});
