import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';

const child=spawn(process.argv[2],['--headless','--sample-rate','48000'],{stdio:['pipe','pipe','inherit']});
let exitInfo='';
child.on('exit',(code,signal)=>{exitInfo=` (exit=${code}, signal=${signal})`;});
const lines=createInterface({input:child.stdout})[Symbol.asyncIterator]();
let id=0;
async function command(op,fields={}){
 const request={op,id:++id,...fields};
 child.stdin.write(JSON.stringify(request)+'\n');
 const {value,done}=await lines.next();
 assert.equal(done,false,`native helper closed during op=${op}${exitInfo}`);
 const result=JSON.parse(value);
 assert.equal(result.id,request.id);
 if(!result.ok)throw Error(result.error);
 return result;
}
const code='import("stdfaust.lib"); freq=hslider("freq",440,1,20000,1); gain=hslider("gain",0.5,0,1,0.001); gate=button("gate"); process=os.osc(freq)*gain*gate <: _,_;';
const peak=values=>values.reduce((v,s)=>Math.max(v,Math.abs(s)),0);
try{
 const options=await command('outputOptions',{device:null});
 assert.deepEqual(options.sampleRates,[48000]);
 assert.deepEqual(options.bufferSizes,[512]);
 const defaults={device:null,sampleRate:null,bufferSize:null};
 await command('configureOutput',{output:defaults});
 await command('configureOutput',{output:{...defaults,sampleRate:48000,bufferSize:512}});
 for(const invalid of [{sampleRate:44101},{sampleRate:true},{bufferSize:32.5},{device:'missing'}])
  await assert.rejects(command('configureOutput',{output:{...defaults,...invalid}}));
 assert.equal((await command('status')).sampleRate,48000);
 await command('load',{preset:{instrument:code,gain:.5}});
 await command('setPerformanceMidiRoutes',{routes:[{deviceId:'keyboard',track:0},{deviceId:'keyboard',track:1}]});
 await assert.rejects(command('setPerformanceMidiRoutes',{routes:[{deviceId:'keyboard',track:64}]}));
 await command('setPerformanceMidiRoutes',{routes:[]});
 await command('midi',{track:0,status:0x95,data1:64,data2:100});
 assert.ok(peak((await command('render',{frames:256})).left)>.01,'live performance MIDI sounds with transport stopped');
 await command('midi',{track:0,status:0x85,data1:64,data2:0});
 assert.equal((await command('status')).playing,false);
 await command('setMonitor',{enabled:true});
 assert.equal((await command('status')).monitoring,true);
 await command('setMonitor',{enabled:false});
 await command('play',{events:[{time:.01,track:0,status:144,data1:62,data2:100},{time:.05,track:0,status:128,data1:62,data2:0}],position:0,end:.2});
 const onset=await command('render',{frames:960});
 assert.equal(peak(onset.left.slice(0,480)),0);
 assert.ok(peak(onset.left.slice(480))>.01);
 await command('seek',{position:.03});
 assert.ok(peak((await command('render',{frames:128})).right)>.01,'seek chases held note');
 await command('setLoop',{loop:{start:.02,end:.04}});
 await command('render',{frames:960});
 const {position,playing}=await command('status');
 assert.equal(playing,true);assert.ok(position>=.02&&position<.04);
 await assert.rejects(command('replaceRack',{preset:{instrument:'invalid?;'}}));
 assert.ok(peak((await command('render',{frames:256})).left)>.01,'failed DSP preserves active rack');
 const snapshot=await command('snapshot');assert.equal(snapshot.racks[0].instrument,code);
 await command('stop');
 assert.equal((await command('status')).playing,false);
 // Two constant-voice racks make routing and transition levels measurable at exact frames.
 const near=(actual,expected)=>assert.ok(Math.abs(actual-expected)<1e-5,actual+' != '+expected);
 const constant=level=>({instrument:'g=button("gate");process=g*'+level+' <: _,_;'});
 const times=(frame)=>frame/48000;
 const note=(frame,track,status=144)=>({time:times(frame),track,status,data1:60,data2:127});
 const fx=id=>({id,code:'process=*(2),*(2);',values:{},bypass:false});
 const returns={delay:{gain:.5,effects:[{...fx('echo'),wetOnly:true}]},reverb:{gain:1,effects:[]},master:{gain:.5,effects:[fx('master-gain')]}};
 await command('load',{racks:[{...constant('0.25'),effects:[fx('a1'),fx('a2')],sends:{delay:.5,reverb:1}},constant('0.125')],buses:returns});
 await command('setMonitor',{enabled:true,track:1});assert.equal((await command('status')).monitorTrack,1);
 await command('setMidiInputs',{ids:[]});assert.equal((await command('status')).monitorTrack,1);
 await command('play',{events:[note(0,0),note(0,1),{time:times(32),track:0,device:'mixer',address:'send.delay',value:0},
  {time:times(64),track:'master',device:'mixer',address:'gain',value:.25}],end:.1});
 const mixed=(await command('render',{frames:96})).left;
 near(mixed[0],1.625);near(mixed[32],1.125);near(mixed[64],.5625);
 await command('setMix',{track:0,sends:{delay:1}});
 await command('bypass',{track:'delay',device:'echo',bypassed:true});
 near((await command('render',{frames:16})).left[15],.5625);
 await command('bypass',{track:'delay',device:'echo',bypassed:false});
 near((await command('render',{frames:16})).left[15],1.0625);
 await command('setMix',{track:'master',gain:0});
 near(peak((await command('render',{frames:16})).left),0);
 await command('load',{racks:[constant('0.25'),constant('0.125')]});
 await command('play',{events:[note(0,0),note(0,1)],end:times(120)});
 await command('launch',{at:times(32),slots:[{track:0,duration:times(32),events:[note(8,0),note(24,0,128)]}]});
 const clip=(await command('render',{frames:100})).left;
 for(const [frame,level] of [[0,.375],[31,.375],[32,.125],[40,.375],[56,.125],[64,.125],[72,.375],[88,.125]])near(clip[frame],level);
 await command('launch',{at:times(112),slots:[{track:0,duration:0,events:[]}]});
 await command('render',{frames:32});
 const extending=await command('status');assert.ok(extending.playing&&extending.sessionPosition>times(120));
 await command('launch',{at:times(132),slots:[{track:0,arrangement:true}]});
 await command('render',{frames:32});assert.equal((await command('status')).playing,false);
 // Return to arrangement inside a held note before the arrangement ends.
 await command('play',{events:[note(0,0)],end:1,slots:[{track:0,duration:0,events:[]}]});
 await command('launch',{at:times(16),slots:[{track:0,arrangement:true}]});
 const returned=(await command('render',{frames:32})).left;near(returned[15],0);near(returned[16],.25);
 // Musical clip time accelerates with the arrangement's BPM ramp, then
 // repeats the local ramp across a 30-tick arrangement loop (clip is 24 ticks).
 const grid=[{tick:0,seconds:0,ppqn:480,bpm:120,slope:2,origin:0,step:480,beats:4}];
 const timeAt=tick=>60*Math.log1p(tick/60)/(480*2);
 const tickSlot={track:0,duration:timeAt(24),lengthTicks:24,phaseTicks:0,events:[
  {...note(0,0),time:timeAt(4),tick:4},{...note(0,0,128),time:timeAt(8),tick:8}
 ]};
 for(const looping of [false,true]){
  const loopEnd=Math.round(timeAt(30)*48000);
  const sampleAt=tick=>looping?Math.floor(tick/30)*loopEnd+Math.round(timeAt(tick%30)*48000):Math.round(timeAt(tick)*48000);
  await command('play',{events:[],slots:[tickSlot],end:.4,beatGrid:grid,loop:looping?{start:0,end:timeAt(30)}:undefined});
  const samples=(await command('render',{frames:sampleAt(80)+40})).left;
  const onsets=[],releases=[];
  for(let i=1;i<samples.length;++i){
   if(samples[i]>.1&&samples[i-1]<=.1)onsets.push(i);
   if(samples[i]<=.1&&samples[i-1]>.1)releases.push(i);
  }
  assert.equal(onsets.length,4);assert.equal(releases.length,4);
  for(let i=0;i<4;++i){
   assert.ok(Math.abs(onsets[i]-sampleAt(4+24*i))<=1,'ramped clip onset '+i);
   assert.ok(Math.abs(releases[i]-sampleAt(8+24*i))<=1,'ramped clip release '+i);
  }
 }
 // Inject a known microphone signal at the same entry point as the JUCE callback.
 const selected={id:'selected',code:'d=hslider("drive",2,0,4,0.01);process=*(d),*(d);'};
 const loaded=await command('load',{racks:[{...constant('0.25'),effects:[selected,fx('other')]},constant('0.125')],buses:{master:{gain:.5}}});
 const optionsAudio={enabled:true,monitor:true,dry:false,envelope:true,centroid:true,windowSize:512,attackMs:10,releaseMs:100,racks:[{track:0,device:'selected'}]};
 await command('performanceAudio',optionsAudio);
 await command('performanceDsp',{active:true,enabled:true,bpm:120,beats:4,unit:4,click:false});
 const inject=(inputLeft,inputRight)=>command('render',{frames:inputLeft.length,inputLeft,inputRight});
 const steady=Array(512).fill(.25);
 const stereo=await inject(steady,Array(512).fill(-.125));
 near(stereo.left.at(-1),.25);near(stereo.right.at(-1),-.125);
 const measured=await command('performanceAudioRead');
 assert.equal(measured.position,512);assert.equal(measured.sampleRate,48000);
 near(measured.envelope,Math.sqrt((.25**2+.125**2)*.5*(1-Math.exp(-512/480))));
 const pcm=Buffer.from(measured.pcm,'base64');
 assert.equal(pcm.length,2048);near(pcm.readFloatLE(0),.0625);
 await inject(Array(512).fill(0));
 near((await command('performanceAudioRead')).envelope,measured.envelope*Math.exp(-512/(2*4800)));
 await command('performanceAudio',{...optionsAudio,monitor:false});
 const silent=await inject(steady);near(peak(silent.left),0);
 assert.equal((await command('performanceAudioRead')).position,1536);
 await command('performanceAudio',{...optionsAudio,dry:true});
 const route=loaded.parameters[0].find(p=>p.device==='selected');
 await command('setParam',{track:0,device:'selected',address:route.address,value:3});
 const mono=await inject(steady);near(mono.left.at(-1),.5);near(mono.right.at(-1),.5);
 await command('bypass',{track:0,device:'selected',bypassed:true});
 near((await inject(steady)).left.at(-1),.25);
 await assert.rejects(command('performanceAudio',{...optionsAudio,racks:[{track:0,device:'missing'}]}));
 await assert.rejects(command('performanceAudio',{...optionsAudio,windowSize:513}));
 await command('performanceAudio',{...optionsAudio,enabled:false,racks:[]});
 near(peak((await inject(steady)).left),0);
 const off=await command('performanceAudioRead');
 assert.equal(off.position,0);assert.equal(off.pcm,undefined);assert.equal(off.envelope,undefined);
 // With identical attack/release and many sine periods the detector converges to RMS.
 await command('performanceAudio',{...optionsAudio,monitor:false,attackMs:50,releaseMs:50});
 const tone=Array.from({length:24000},(_,i)=>.5*Math.sin(2*Math.PI*1000*i/48000));
 await inject(tone,tone.map(v=>-v));
 const antiphase=await command('performanceAudioRead');
 assert.ok(Math.abs(antiphase.envelope-.5/Math.sqrt(2))<.001);
 assert.ok(Buffer.from(antiphase.pcm,'base64').every(x=>x===0));
 await command('load',{racks:[constant('0.25')]});
 const fresh=await command('performanceAudioRead');
 assert.equal(fresh.position,0);assert.equal(fresh.envelope,0);assert.equal(fresh.pcm,undefined);
 // Arrangement per-track monitor mode: non-destructively bypasses pre-recorded MIDI & audio clips while passing live input through FX.
 const clipFrames=512;
 const clipBuf=Buffer.alloc(clipFrames*2);
 for(let i=0;i<clipFrames;i++)clipBuf.writeInt16LE(Math.round(0.25*32768),i*2);
 await command('load',{
  audioAssets:{backing:{sampleRate:48000,channels:1,frames:clipFrames,pcm:clipBuf.toString('base64')}},
  racks:[
   {...constant('0.25'),effects:[fx('m-fx')]},
   {audioTrack:true,instrument:'',effects:[fx('a-fx')]},
  ],
 });
 await command('setTrackMonitors',{
  audioCapture:true,
  tracks:[
   {track:0,monitor:true,audioInputMode:'stereo',audioInputGain:1,midiDeviceId:'',midiChannel:0,transpose:0},
   {track:1,monitor:true,audioInputMode:'left',audioInputGain:2,midiDeviceId:'__none__',midiChannel:0,transpose:0},
  ],
 });
 await command('play',{
  events:[note(0,0)],
  audioClips:[{track:1,assetId:'backing',time:0,offset:0,duration:clipFrames/48000}],
  end:clipFrames/48000,
 });
 // Track 0 ignores its scheduled MIDI note (0), track 1 ignores its 0.25 clip and routes live left=0.1 * gain(2) * fx(2) = 0.4 to L & R.
 const monOut=await inject(Array(64).fill(0.1),Array(64).fill(-0.9));
 near(monOut.left[32],0.4);near(monOut.right[32],0.4);
 // Live MIDI on monitored track 0 STILL sounds through track 0's FX (0.25 * 2 = 0.5) on top of track 1 live mic (0.4) => 0.9.
 await command('midi',{track:0,status:0x90,data1:60,data2:100});
 const liveMix=await inject(Array(64).fill(0.1),Array(64).fill(-0.9));
 near(liveMix.left[32],0.9);near(liveMix.right[32],0.9);
 await command('midi',{track:0,status:0x80,data1:60,data2:0});
 // Disabling monitor non-destructively restores pre-recorded audio clip (0.25 * fx(2) = 0.5) and MIDI (0.25 * fx(2) = 0.5) => 1.0!
 await command('setTrackMonitors',{
  audioCapture:false,
  tracks:[
   {track:0,monitor:false,audioInputMode:'stereo',audioInputGain:1,midiDeviceId:'',midiChannel:0,transpose:0},
   {track:1,monitor:false,audioInputMode:'left',audioInputGain:2,midiDeviceId:'__none__',midiChannel:0,transpose:0},
  ],
 });
 await command('seek',{position:0});
 const restored=await inject(Array(64).fill(0.1),Array(64).fill(-0.9));
 near(restored.left[32],1.0);near(restored.right[32],1.0);
 await command('quit');console.log('Native transport, routing, Session tempo ramps, monitoring and failed-swap rollback passed');
}catch(err){
 console.error('CLI_TEST_ERROR:',err?.message??String(err));
 console.error((err?.stack??'').split('\n').slice(0,5).join('\n'));
 process.exitCode=1;
}finally{child.stdin.end();child.kill();}
