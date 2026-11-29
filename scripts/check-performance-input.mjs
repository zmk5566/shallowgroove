import assert from 'node:assert/strict';
import {mkdtemp,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {setTimeout as wait} from 'node:timers/promises';
import desktop from '../desktop/native-audio.cjs';
import {audioInputExample} from '../src/model/audio-input-example.ts';
import {validatePerformance} from '../src/model/performance.ts';
import {NativePerformanceInput} from '../src/audio/performance-input.ts';
import {PerformanceControls} from '../src/audio/performance-controls.ts';

const directory=await mkdtemp(join(tmpdir(),'sg-live-audio-'));
const binary=resolve(process.argv[2]??join('build-native',desktop.engineName()));
const bridge=desktop.createNativeAudio({directory,binary,args:['--headless','--sample-rate','48000']});
const graph=audioInputExample('test-track','insert'),tracks=[{id:'test-track'}];
const errors=[],samples=[];
const input=new NativePerformanceInput(cmd=>bridge.request(cmd),msg=>errors.push(msg));
const controls=new PerformanceControls(),engine={native:{performanceInput:input},performanceDsp:true,setPerformanceBpm(){}};
const tick=async()=>{
 await input.tick(graph,tracks,s=>samples.push(s));
 assert.deepEqual(errors,[]);
 controls.frame(graph,engine,[],()=>{},new Set(),performance.now());
};
const rms=xs=>Math.sqrt(xs.reduce((sum,x)=>sum+x*x,0)/xs.length);
async function tone(hz,amplitude){
 const inputLeft=Array.from({length:16384},(_,i)=>amplitude*Math.sin(2*Math.PI*i*hz/48000));
 const output=await bridge.request({op:'render',inputLeft,frames:inputLeft.length});
 assert.ok(rms(output.left)>amplitude*.2,'audible effect output');
 await tick();
 const end=Date.now()+30000;
 while(!(Math.abs(controls.values.centroid-hz)<5)&&Date.now()<end){await wait(60);await tick();}
 assert.ok(Math.abs(controls.values.centroid-hz)<5,'centroid in Hz for '+hz);
 assert.equal(controls.values.knob,controls.values.level);
 const measured=samples.findLast(s=>s.id==='centroid');
 assert.ok(measured.position>=2048&&measured.sampleRate===48000);
 return {pitch:hz,amplitude,outputRms:rms(output.left),knob:controls.values.knob,centroid:controls.values.centroid,position:measured.position};
}
try{
 validatePerformance(graph);
 const delay=await readFile(new URL('../patches/effects/delay.dsp',import.meta.url),'utf8');
 await bridge.request({op:'load',racks:[{instrument:'g=button("gate"); process=g <: _,_;',effects:[{id:'insert',code:delay}],gain:1}]});
 await bridge.request({op:'performanceDsp',active:true,enabled:true,bpm:120,beats:4,unit:4,click:false});
 await tick();
 const low=await tone(375,.1),high=await tone(1500,.5);
 assert.ok(high.knob>low.knob*3);assert.ok(high.outputRms>low.outputRms*3);
 await input.tick(undefined,tracks,()=>{});assert.deepEqual(input.values,{});
 console.table([low,high]);
}finally{await bridge.stop();await rm(directory,{recursive:true,force:true});}
