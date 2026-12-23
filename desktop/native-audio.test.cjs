const {test} = require('node:test');
const assert = require('node:assert/strict');
const {createNativeAudio,engineName} = require('./native-audio.cjs');

function harness(source, options = {}) {
 return createNativeAudio({binary: process.execPath, args: ['-e', source], arch:'arm64', platform:'darwin', ...options});
}

test('status probes without starting audio and rejects an unavailable binary', async () => {
 const bridge = createNativeAudio({binary:'/missing/ShallowGrooveEngine'});
 assert.deepEqual(bridge.status(), {available:false, running:false});
 await assert.rejects(bridge.request({op:'status'}), /unavailable/);
});

test('routes replies by id, forwards events and rejects pending requests when stopped', async t => {
 const events = [];
 const bridge = harness(`
  require('node:readline').createInterface({input:process.stdin}).on('line', line => {
   const {id,op} = JSON.parse(line);
   if(op === 'wait') return;
   if(op === 'status') console.log(JSON.stringify({event:'clock',frame:512}));
   setTimeout(() => console.log(JSON.stringify({id, ok:op!=='bad', op, error:'bad patch'})), op === 'status' ? 20 : 0);
  });
 `, {onEvent:e=>events.push(e)});
 t.after(()=>bridge.stop());
 assert.equal(bridge.status().running,false);
 const results = await Promise.all([bridge.request({op:'status'}),bridge.request({op:'noteOn'})]);
 assert.deepEqual(results.map(r=>r.op), ['status','noteOn']);
 await assert.rejects(bridge.request({op:'bad'}), /bad patch/);
 assert.deepEqual(events,[{event:'clock',frame:512}]);
 const pending = assert.rejects(bridge.request({op:'wait'}), /exited/);
 await bridge.stop();
 await pending;
 assert.equal(bridge.status().running,false);
 assert.equal(events.length,1);
 assert.equal((await bridge.request({op:'status'})).ok,true);
});

test('an unexpected helper exit notifies the renderer and releases pending requests',async () => {
 const events = [];
 const bridge = harness('process.exit(7)',{onEvent:e=>events.push(e)});
 await assert.rejects(bridge.request({op:'load'}),/exited/);
 assert.equal(events[0].event,'disconnected');
 assert.equal(bridge.status().running,false);
});

test('engine and MIDI choices persist independently across process lifetimes',t=>{
 const fs=require('node:fs'),path=require('node:path');
 const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'sg-audio-prefs-'));
 t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const make=()=>require('./native-audio.cjs').audioPreferences(dir);
 assert.deepEqual(make().preferences(),{engine:'web',midiInputs:[],output:{device:null,sampleRate:null,bufferSize:null}});
 make().savePreferences({engine:'native'});
 make().savePreferences({midiInputs:['first','first']});
 assert.deepEqual(make().preferences(),{engine:'native',midiInputs:['first'],output:{device:null,sampleRate:null,bufferSize:null}});
 assert.throws(()=>make().savePreferences({engine:'invalid'}));
 assert.equal(make().preferences().engine,'native');
});

test('late meter polls and inspector disposal leave a stopped engine stopped',async()=>{
 const bridge=harness('');
 await assert.rejects(bridge.request({op:'meters'}),/stopped/);
 await assert.rejects(bridge.request({op:'inspectRead'}),/stopped/);
 assert.ok((await bridge.request({op:'inspectClose'})).ok);
 assert.equal(bridge.status().running,false);
});

test('selects the Windows x64 executable and detects supported desktop runtimes', () => {
 assert.equal(engineName('win32'),'ShallowGrooveEngine.exe');
 assert.equal(engineName('darwin'),'ShallowGrooveEngine');
 for(const [platform,arch,available] of [['win32','x64',true],['darwin','arm64',true],['win32','ia32',false],['linux','x64',false]]){
  assert.equal(createNativeAudio({binary:process.execPath,platform,arch}).status().available,available);
 }
});

test('performance reads return raw levels during MIR failure and stop without restarting capture',async t=>{
 const previous=process.env.SHALLOWGROOVE_MIR_PYTHON;
 process.env.SHALLOWGROOVE_MIR_PYTHON='/missing/sg-mir-python';
 let bridge;
 try {
  bridge=harness(`
   require('node:readline').createInterface({input:process.stdin}).on('line',line=>{
    const {id,op}=JSON.parse(line);
    const frame=op==='performanceAudioRead'?{position:2048,sampleRate:48000,pcm:'AAAAAA==',envelope:0.25}:{};
    console.log(JSON.stringify({id,ok:true,...frame}));
   });
  `);
 } finally {
  if(previous===undefined)delete process.env.SHALLOWGROOVE_MIR_PYTHON;
  else process.env.SHALLOWGROOVE_MIR_PYTHON=previous;
 }
 t.after(()=>bridge.stop());
 await bridge.request({op:'performanceAudio',enabled:true,centroid:false});
 const read=()=>bridge.request({op:'performanceAudioRead'});
 assert.deepEqual(await read(),{id:2,ok:true,position:2048,sampleRate:48000,envelope:0.25});
 await bridge.request({op:'performanceAudio',enabled:true,centroid:true});
 const deadline=Date.now()+3000;
 let result;
 do {
  result=await read();
  assert.equal(result.pcm,undefined);
  assert.equal(result.envelope,0.25);
 } while(!result.mirError && Date.now()<deadline);
 assert.match(result.mirError,/ENOENT/);
 await bridge.request({op:'performanceAudio',enabled:false,centroid:false});
 assert.equal((await read()).mirError,undefined);
 await bridge.stop();
 await assert.rejects(read(),/stopped/);
 assert.ok((await bridge.request({op:'performanceAudio',enabled:false})).ok);
 assert.equal(bridge.status().running,false);
});

test('disabling or stopping while macOS asks for permission invalidates the pending enable',async()=>{
 const {microphoneAccess}=require('./microphone-access.cjs');
 for(const action of ['disable','stop','navigate','deny']){
  let reply;
  const mic=microphoneAccess({ask:()=>new Promise(resolve=>{reply=resolve;}),allowed:()=>true});
  const called=[];
  const audio={request:command=>called.push(command.enabled),stop:()=>called.push('stop')};
  const enable=mic.request(audio,'request',null,[{op:'performanceAudio',enabled:true}]);
  if(action==='disable')await mic.request(audio,'request',null,[{op:'performanceAudio',enabled:false}]);
  if(action==='stop')await mic.request(audio,'stop',null,[]);
  if(action==='navigate')mic.cancel();
  reply(action!=='deny');
  await assert.rejects(enable,action==='deny'?/System Settings/:/cancelled/);
  assert.deepEqual(called,action==='disable'?[false]:action==='stop'?['stop']:[]);
 }
});

test('a graph reload or FFT window change clears the bridge centroid before fresh PCM arrives',
 {skip:!process.env.SHALLOWGROOVE_MIR_PYTHON},async t=>{
 const fs=require('node:fs'),path=require('node:path');
 const directory=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'sg-native-mir-'));
 const bridge=harness(`
  let position=0,windowSize=512;
  require('node:readline').createInterface({input:process.stdin}).on('line',line=>{
   const q=JSON.parse(line),response={id:q.id,ok:true};
   if(q.op==='performanceAudio')windowSize=q.windowSize;
   if(q.op==='performanceAudioRead'){
    if(q.fresh)position+=windowSize;
    Object.assign(response,{sampleRate:48000,position});
    if(q.fresh)response.pcm=Buffer.alloc(windowSize*4).toString('base64');
   }
   console.log(JSON.stringify(response));
  });
 `,{directory});
 t.after(async()=>{await bridge.stop();fs.rmSync(directory,{recursive:true,force:true});});
 const configure=windowSize=>bridge.request({op:'performanceAudio',enabled:true,centroid:true,windowSize});
 const read=fresh=>bridge.request({op:'performanceAudioRead',fresh});
 await configure(512);
 for(const change of [()=>configure(2048),()=>bridge.request({op:'load'})]){
  await read(true);
  const deadline=Date.now()+35000;
  let frame;
  do{
   await new Promise(resolve=>setTimeout(resolve,30));
   frame=await read(false);
   assert.equal(frame.mirError,undefined);
  }while(frame.centroidHz===undefined && Date.now()<deadline);
  assert.equal(frame.centroidHz,0);
  await change();
  assert.equal((await read(false)).centroidHz,undefined);
 }
});

test('DSP compiler backend preference persists and validates allowed values',t=>{
 const fs=require('node:fs'),path=require('node:path');
 const dir=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'sg-audio-backend-'));
 t.after(()=>fs.rmSync(dir,{recursive:true,force:true}));
 const make=()=>require('./native-audio.cjs').audioPreferences(dir);
 assert.equal(make().preferences().dspBackend,undefined);
 make().savePreferences({dspBackend:'wasm'});
 assert.equal(make().preferences().dspBackend,'wasm');
 make().savePreferences({dspBackend:'llvm'});
 assert.equal(make().preferences().dspBackend,'llvm');
 make().savePreferences({dspBackend:'auto'});
 assert.equal(make().preferences().dspBackend,undefined);
 assert.throws(()=>make().savePreferences({dspBackend:'invalid'}));
});
