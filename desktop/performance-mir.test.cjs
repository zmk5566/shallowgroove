const test=require('node:test');
const assert=require('node:assert/strict');
const {setTimeout:wait}=require('node:timers/promises');
const {createPerformanceMir}=require('./performance-mir.cjs');

const monoFrame={sampleRate:48000,position:2048,pcm:'AAAAAA==',envelope:0.25};
async function until(get,ready,timeout=5000) {
 const deadline=Date.now()+timeout;
 while(Date.now()<deadline) {
  const result=get();
  if(ready(result))return result;
  await wait(10);
 }
 throw Error('Timed out waiting for worker');
}

test('stalled and terminated workers preserve envelope polling and strip PCM',async t=>{
 for(const [source,expected] of [["setInterval(()=>{},1000)",/timed out/],["process.exit(7)",/exited/]]) {
  const mir=createPerformanceMir({python:process.execPath,args:['-e',source],timeout:source.includes('exit')?5000:300});
  t.after(()=>mir.stop());
  const first=mir.read(monoFrame);
  assert.deepEqual(first,{position:2048,sampleRate:48000,envelope:0.25});
  for(let i=0;i<50;i++) {
   const result=mir.read({...monoFrame,position:2049+i,envelope:i});
   assert.equal(result.envelope,i);
   assert.equal(result.pcm,undefined);
  }
  const failed=await until(()=>mir.read({position:10000,envelope:0.7}),v=>v.mirError);
  assert.match(failed.mirError,expected);
  assert.equal(failed.envelope,0.7);
  mir.stop();
  assert.deepEqual(mir.read({position:0}),{position:0});
 }
});

test('librosa measures windowed test tones in Hz at their capture position',
 {skip:!process.env.SHALLOWGROOVE_MIR_PYTHON},async t=>{
  const fs=require('node:fs');
  const directory=fs.mkdtempSync(require('node:path').join(require('node:os').tmpdir(),'sg-mir-'));
  t.after(()=>fs.rmSync(directory,{recursive:true,force:true}));
  const mir=createPerformanceMir({directory});
  t.after(()=>mir.stop());
  for(const [position,hz] of [[2048,375],[4096,1500],[6144,0]]) {
   const samples=Buffer.alloc(2048*4);
   for(let i=0;i<2048;i++)samples.writeFloatLE(Math.sin(2*Math.PI*hz*i/48000),4*i);
   mir.read({sampleRate:48000,position,pcm:samples.toString('base64')});
   const value=await until(()=>mir.read({position}),v=>v.centroidPosition===position||v.mirError,35000);
   assert.equal(value.mirError,undefined);
   assert.ok(Math.abs(value.centroidHz-hz)<1,`Expected ${hz} Hz, got ${value.centroidHz}`);
  }
 });

test('capture position reset, changed rate and new graph discard cached and in-flight results',async t=>{
 const worker=`require('node:readline').createInterface({input:process.stdin}).on('line',line=>{
  const f=JSON.parse(line);
  setTimeout(()=>console.log(JSON.stringify({centroidHz:f.sampleRate/100,centroidPosition:f.position})),75);
 });`;
 const mir=createPerformanceMir({python:process.execPath,args:['-e',worker]});
 t.after(()=>mir.stop());
 async function capture(rate,position){
  const info={sampleRate:rate,position};
  assert.equal(mir.read({...info,pcm:'AAAAAA=='}).centroidHz,undefined);
  return until(()=>mir.read(info),r=>r.centroidPosition===position);
 }
 assert.equal((await capture(48000,4000)).centroidHz,480);
 assert.equal(mir.read({position:4800,sampleRate:48000,pcm:'AAAAAA=='}).centroidPosition,4000);
 assert.equal((await capture(48000,1000)).centroidHz,480);
 assert.equal((await capture(44100,1000)).centroidHz,441);
 mir.read({position:2000,sampleRate:44100,pcm:'AAAAAA=='});
 mir.reset();
 await wait(125);
 assert.equal(mir.read({position:2000,sampleRate:44100}).centroidHz,undefined);
 assert.equal((await capture(44100,2000)).centroidHz,441);
});
