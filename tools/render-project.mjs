// Headless full-mix renderer for ShallowGroove demo projects.
// Uses the app's own offline WAV export engine (desktop/export-wasm.mjs) so the
// result matches the desktop "Export WAV" path: same Faust instruments, effect
// racks, sends, return buses, master chain, audio clips and automation.
//
// Usage: node --experimental-strip-types tools/render-project.mjs <ProjectId> [out.wav] [--seconds N]
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {FaustCompiler,LibFaust,instantiateFaustModuleFromFile,FaustMonoDspGenerator} from '@grame/faustwasm/dist/esm/index.js';
import {timeline,isTempoTarget,tickToSeconds} from '../src/model/project.ts';
import {secondsToTick,physicalValue} from '../src/model/automation.ts';
import {withAudioExtent} from '../src/model/audio-clips.ts';
import {audioPlacements,arrangementDuration} from '../src/audio/arrangement-audio.ts';
import {bpmAtTick} from '../src/model/tempo.ts';
import {createRenderer} from '../desktop/export-wasm.mjs';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const args=process.argv.slice(2);
const projectId=args.find(a=>!a.startsWith('--')&&!a.endsWith('.wav'));
if(!projectId)throw Error('Usage: render-project.mjs <ProjectId> [out.wav] [--seconds N]');
const outPath=path.resolve(args.find(a=>a.endsWith('.wav'))??path.join(root,'build','renders',`${projectId}.wav`));
const secIdx=args.indexOf('--seconds');const limitSeconds=secIdx>=0?Number(args[secIdx+1]):Infinity;
const soloIdx=args.indexOf('--solo');const solo=soloIdx>=0?new Set(args[soloIdx+1].split(',').map(Number)):null;
const sampleRate=48000;

const raw=JSON.parse(fs.readFileSync(path.join(root,'demo-projects',`${projectId}.json`),'utf8'));
const project=withAudioExtent(raw);
const rackPath=path.join(root,'demo-projects','racks',`${projectId}.json`);
const rack=fs.existsSync(rackPath)?JSON.parse(fs.readFileSync(rackPath,'utf8')):{};

// Locate the patch bank whose manifest declares this project.
let manifest=null,bankDir=null;
for(const dir of fs.readdirSync(path.join(root,'patches'))){
 const m=path.join(root,'patches',dir,'manifest.json');
 if(!fs.existsSync(m))continue;
 const data=JSON.parse(fs.readFileSync(m,'utf8'));
 if(data.project_id===projectId){manifest=data;bankDir=dir;break;}
}
const basic=fs.readFileSync(path.join(root,'src','audio','synth.dsp'),'utf8');

// Effect control descriptors (label -> address) from the real effect DSP sources.
const compiler=new FaustCompiler(new LibFaust(await instantiateFaustModuleFromFile(path.join(root,'node_modules/@grame/faustwasm/libfaust-wasm/libfaust-wasm.js'))));
const fxInfo=new Map();
async function effect(kind){
 if(fxInfo.has(kind))return fxInfo.get(kind);
 const code=fs.readFileSync(path.join(root,'patches','effects',`${kind}.dsp`),'utf8');
 const factory=await compiler.createMonoDSPFactory('fx_'+kind,code,'-ftz 2');
 const p=await new FaustMonoDspGenerator().createOfflineProcessor(sampleRate,128,factory);
 const controls=p.getDescriptors().map(d=>({address:d.address,label:d.label,min:d.min,max:d.max,init:d.init}));
 p.destroy();
 const info={code,controls};fxInfo.set(kind,info);return info;
}
const baseBpm=bpmAtTick(project,0);
async function effectSpec(fx,wetOnly){
 const info=await effect(fx.kind),values={};
 for(const c of info.controls)values[c.address]=c.init;
 for(const [k,v] of Object.entries(fx.values??{})){
  const c=info.controls.find(c=>c.address===k||c.label===k);
  if(!c)throw Error(`${projectId}: effect ${fx.id} (${fx.kind}) has no control "${k}"`);
  values[c.address]=Math.max(c.min,Math.min(c.max,v));
 }
 const bpm=info.controls.find(c=>c.label==='BPM');if(bpm)values[bpm.address]=Math.max(bpm.min,Math.min(bpm.max,baseBpm));
 if(wetOnly){const mix=info.controls.find(c=>c.label==='Mix');if(mix)values[mix.address]=1;}
 return {id:fx.id??`${fx.kind}-${Math.random().toString(36).slice(2)}`,code:info.code,values,bypass:!!fx.bypassed,wetOnly};
}

const n=project.tracks.length;
const racks=[],trims=[],basePans=[];
for(let i=0;i<n;i++){
 const t=project.tracks[i];
 const patch=manifest?.patches.find(p=>p.track_id===t.id);
 const code=patch?fs.readFileSync(path.join(root,'patches',bankDir,patch.file),'utf8'):basic;
 const trim=patch?.mix_gain??1,basePan=patch?.pan??0;trims.push(trim);basePans.push(basePan);
 const effects=[];for(const fx of rack.chains?.[String(i)]??[])effects.push(await effectSpec(fx,false));
 const audio=t.kind==='audio';
 racks.push({...(audio?{audioTrack:true}:{}),instrument:code,values:{},effects,
  gain:t.mute||(solo&&!solo.has(i))?0:(audio?1:.2*trim)*t.gain,pan:Math.max(-1,Math.min(1,t.pan+(audio?0:basePan))),
  sends:{delay:rack.sends?.[i]?.delay??0,reverb:rack.sends?.[i]?.reverb??0}});
}
const buses={};
for(const id of ['delay','reverb','master']){
 const effects=[];for(const fx of rack.chains?.[id]??[])effects.push(await effectSpec(fx,id!=='master'&&['delay','reverb'].includes(fx.kind)));
 const b=rack.buses?.[id];buses[id]={gain:b?.muted?0:(b?.level??1),effects};
}

// Keep exact breakpoints like nativeSequence(). A fixed 20 ms grid alone
// skips short fades, and needlessly resends the values of flat sections.
const end=Math.min(arrangementDuration(project),limitSeconds);
const events=timeline(project).filter(e=>[8,9,11,14].includes((e.status??0)>>4)&&e.seconds<=end)
 .map(e=>({time:e.seconds,track:e.trackIndex,status:e.status,data1:e.data[0],data2:e.data[1]}));
const trackIndex=id=>{const i=project.tracks.findIndex(t=>t.id===id);return i>=0?i:(['delay','reverb','master'].includes(id)?id:null);};
let lanes=0;
for(const lane of project.automation??[]){
 if(lane.mode!=='read'||!lane.points.length||isTempoTarget(lane)||lane.device==='stage')continue;
 const track=trackIndex(lane.trackId);if(track===null)continue;
 lanes++;
 function add(t,v){
  let value=physicalValue(lane,v);
  if(lane.device==='mixer'&&typeof track==='number'){
   const audio=project.tracks[track].kind==='audio';
   if(lane.address==='gain')value*=(solo&&!solo.has(track))?0:(audio?1:.2*trims[track]);
   if(lane.address==='pan')value=Math.max(-1,Math.min(1,value+(audio?0:basePans[track])));
  }
  events.push({time:t,track,device:lane.device,address:lane.address,value});
 }
 add(0,lane.points[0].value);
 let from=0;
 for(const [i,point] of lane.points.entries()){
  const prev=lane.points[i-1],time=tickToSeconds(project,point.tick);
  if(prev&&lane.interpolation==='linear'&&prev.value!==point.value){
   for(let t=from+.02;t<time&&t<=end;t+=.02){
    const fraction=(secondsToTick(project,t)-prev.tick)/(point.tick-prev.tick);
    add(t,prev.value+(point.value-prev.value)*fraction);
   }
  }
  if(time>end)break;
  if(time>0)add(time,point.value);
  from=time;
 }
}
// Channel-tail release so held notes stop at the end.
for(let i=0;i<n;i++)for(let ch=0;ch<16;ch++)events.push({time:end,track:i,status:0xb0+ch,data1:123,data2:0});
events.sort((a,b)=>a.time-b.time);
const audioClips=audioPlacements(project).filter(c=>c.time<end).map(c=>({...c,duration:Math.min(c.duration,end-c.time)}));

const renderer=createRenderer({sampleRate});
const t0=Date.now();
try{
 await renderer.request({op:'load',audioAssets:project.audioAssets??{},racks,buses});
 await renderer.request({op:'play',events,audioClips});
 const tail=Number.isFinite(limitSeconds)?0:4;
 const total=Math.ceil((end+tail)*sampleRate),block=32768,chunks=[];let frames=0;
 while(frames<total){
  const want=Math.min(block,total-frames);
  const {pcm}=await renderer.request({op:'renderPcm24',frames:want,tail:false});
  chunks.push(Buffer.from(pcm,'base64'));frames+=want;
 }
 const data=Buffer.concat(chunks),h=Buffer.alloc(44);
 h.write('RIFF',0);h.writeUInt32LE(36+data.length,4);h.write('WAVEfmt ',8);h.writeUInt32LE(16,16);h.writeUInt16LE(1,20);h.writeUInt16LE(2,22);
 h.writeUInt32LE(sampleRate,24);h.writeUInt32LE(sampleRate*6,28);h.writeUInt16LE(6,32);h.writeUInt16LE(24,34);h.write('data',36);h.writeUInt32LE(data.length,40);
 fs.mkdirSync(path.dirname(outPath),{recursive:true});fs.writeFileSync(outPath,Buffer.concat([h,data]));
 console.log(JSON.stringify({project:projectId,out:outPath,seconds:Number((frames/sampleRate).toFixed(2)),tracks:n,automationLanes:lanes,events:events.length,audioClips:audioClips.length,renderMs:Date.now()-t0}));
}finally{await renderer.stop();}
