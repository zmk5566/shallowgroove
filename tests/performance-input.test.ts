import {test} from 'node:test';
import assert from 'node:assert/strict';
import {audioInputPlan,NativePerformanceInput,type AnalysisSample} from '../src/audio/performance-input.ts';
import type {PerformanceGraph} from '../src/model/performance.ts';

const tracks=[{id:'reed'}];
const graph:PerformanceGraph={layout:{},links:[],nodes:[
 {id:'mic',kind:'audio-input',name:'Mic'}, {id:'speaker',kind:'audio-output',name:'Speakers'},
 {id:'env',kind:'envelope',name:'Level',attackMs:15,releaseMs:160},
 {id:'brightness',kind:'spectral-centroid',name:'Brightness',windowSize:4096},
 {id:'fx',kind:'effect',name:'Echo',trackId:'reed',device:'echo'}
],routes:[
 {id:'r1',source:'mic',target:'fx',input:'audio'}, {id:'r2',source:'fx',target:'speaker',input:'audio'},
 {id:'r3',source:'mic',target:'brightness',input:'audio'}, {id:'r4',source:'mic',target:'env',input:'audio'}
]};
test('one capture serves only connected destinations, with independent analysis window',()=>{
 const plan=audioInputPlan(graph,tracks);
 assert.deepEqual(plan,{config:{enabled:true,monitor:true,dry:false,racks:[{track:0,device:'echo'}],envelope:true,centroid:true,windowSize:4096,attackMs:15,releaseMs:160},inputId:'mic',envelopeId:'env',centroidId:'brightness'});
 const silent=audioInputPlan({...graph,routes:graph.routes!.slice(2)},tracks);
 assert.equal(silent.config.monitor,false);assert.equal(silent.config.enabled,true);
 assert.equal(audioInputPlan({...graph,routes:[]},tracks).config.monitor,false);
 assert.equal(audioInputPlan(undefined,tracks).config.enabled,false);
});
test('analysis preserves native timestamps, suppresses repeated samples and isolates MIR failures',async()=>{
 const commands:Record<string,unknown>[]=[],samples:AnalysisSample[]=[],errors:string[]=[];
 let frame:Record<string,unknown>={position:4800,sampleRate:48000,envelope:.4,centroidHz:300,centroidPosition:2400};
 const input=new NativePerformanceInput(async msg=>{commands.push(msg);return msg.op==='performanceAudioRead'?frame:{};},s=>errors.push(s));
 const poll=()=>input.tick(graph,tracks,s=>samples.push(s));
 await poll();await poll();
 assert.equal(samples.length,3);assert.equal(samples[0].time-samples[2].time,50);
 assert.deepEqual(input.values,{mic:.4,env:.4,brightness:300});
 frame={envelope:.7,position:5000,sampleRate:48000,mirError:'Python unavailable'};
 await poll();await poll();assert.deepEqual(errors,['Python unavailable']);assert.deepEqual(input.values,{mic:.7,env:.7});
 await input.tick(undefined,tracks,s=>samples.push(s));assert.deepEqual(input.values,{});
 assert.deepEqual(commands.filter(c=>c.op==='performanceAudio').map(c=>c.enabled),[true,false]);
});
test('DSP off during an asynchronous request discards the old frame and releases the input',async()=>{
 const commands:Record<string,unknown>[]=[],samples:AnalysisSample[]=[];
 let finish!:(r:Record<string,unknown>)=>void;
 const input=new NativePerformanceInput(async msg=>{
  commands.push(msg);return msg.op==='performanceAudioRead'?new Promise(r=>{finish=r;}):{};
 },()=>{});
 const a=input.tick(graph,tracks,s=>samples.push(s));await Promise.resolve();
 await input.tick(undefined,tracks,s=>samples.push(s));
 finish({position:2000,sampleRate:48000,envelope:.9});await a;
 await input.tick(undefined,tracks,s=>samples.push(s));assert.deepEqual(samples,[]);
 assert.equal(commands.at(-1)?.enabled,false);
});
