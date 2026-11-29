import {tempoMap, tempoTicks, tickToSeconds, type AudioAsset, type AudioClip, type Project} from './project.ts';

export type AudioClipEdit =
 | {op:'split'|'move'; clipId:string; tick:number}
 | {op:'delete'|'ripple'|'mute'|'join'; startTick:number; endTick:number}
 | {op:'toggleMute'|'remove'; clipId:string};

function toBase64(bytes:Uint8Array){
 const chunks:string[]=[];
 for(let i=0;i<bytes.length;i+=0x6000)chunks.push(btoa(String.fromCharCode(...bytes.subarray(i,i+0x6000))));
 return chunks.join('');
}

export function pcm16Samples(asset:AudioAsset){
 const binary=atob(asset.pcm),samples=new Int16Array(asset.frames*asset.channels);
 for(let i=0;i<samples.length;i++)samples[i]=binary.charCodeAt(i*2)|(binary.charCodeAt(i*2+1)<<8);
 return samples;
}

function encodeAsset(name:string,rate:number,channels:number,frames:number,sample:(f:number,c:number)=>number):AudioAsset {
 if(!Number.isSafeInteger(frames)||frames<1||!Number.isSafeInteger(frames*channels*2))
  throw Error('Invalid audio sample count');
 const bytes=new Uint8Array(frames*channels*2),view=new DataView(bytes.buffer);
 for(let f=0;f<frames;f++)for(let c=0;c<channels;c++)
  view.setInt16((f*channels+c)*2,Math.max(-32768,Math.min(32767,Math.round(sample(f,c)))),true);
 return {name,sampleRate:rate,channels,frames,pcm:toBase64(bytes)};
}

export async function decodeAudioFile(file:File):Promise<AudioAsset>{
 if(!file.size)throw Error('Audio file is empty');
 const decoder=new OfflineAudioContext(2,1,48000);
 const buffer=await decoder.decodeAudioData(await file.arrayBuffer());
 if(buffer.numberOfChannels>2)throw Error('Please import a mono or stereo audio file');
 const data=Array.from({length:buffer.numberOfChannels},(_,c)=>buffer.getChannelData(c));
 return encodeAsset(file.name,buffer.sampleRate,data.length,buffer.length,(f,c)=>data[c][f]*32768);
}

function unboundedTick(project:Project,seconds:number){
 const points=tempoMap(project);
 let point=points[0];
 for(const p of points){if(p.seconds>seconds)break;point=p;}
 return point.tick+tempoTicks(point,seconds-point.seconds,project.timing.ppqn);
}
export function audioClipEndTick(project:Project,clip:AudioClip){
 return unboundedTick(project,tickToSeconds(project,clip.startTick)+clip.duration);
}
export function withAudioExtent(project:Project):Project{
 let end=project.timing.end_tick;
 for(const track of project.tracks)for(const clip of track.audioClips??[])
  end=Math.max(end,Math.ceil(audioClipEndTick(project,clip)-1e-8));
 if(end>1e10)throw Error('Audio clip is outside the timeline');
 return end===project.timing.end_tick?project:{...project,timing:{...project.timing,end_tick:end}};
}
function audioTrack(project:Project,id:string){
 const track=project.tracks.find(t=>t.id===id);
 if(!track||track.kind!=='audio')throw Error('Select an audio track');
 return track;
}

function matchesPCMSize(a:AudioAsset){
 const bytes=a.frames*a.channels*2;
 const padding=(3-bytes%3)%3;
 const firstPadding=a.pcm.indexOf('=');
 return a.pcm.length===4*Math.ceil(bytes/3)&&
  firstPadding===(padding?a.pcm.length-padding:-1)&&
  a.pcm.endsWith('='.repeat(padding))&&!/[^A-Za-z0-9+/=]/.test(a.pcm);
}
function validAsset(a:AudioAsset){
 return a&&typeof a.name==='string'&&Number.isSafeInteger(a.frames)&&a.frames>0&&
  (a.channels===1||a.channels===2)&&Number.isInteger(a.sampleRate)&&a.sampleRate>=8000&&a.sampleRate<=384000&&
  typeof a.pcm==='string'&&matchesPCMSize(a);
}
export function validateAudioTracks(p:Project){
 if(p.audioAssets!==undefined&&(!p.audioAssets||typeof p.audioAssets!=='object'||Array.isArray(p.audioAssets)))throw Error('Invalid audio assets');
 for(const a of Object.values(p.audioAssets??{}))if(!validAsset(a))throw Error('Invalid PCM audio');
 for(const t of p.tracks){
  if(t.kind!==undefined&&t.kind!=='audio'&&t.kind!=='synth')throw Error('Invalid track kind');
  if(t.audioClips===undefined)continue;
  if(t.kind!=='audio'||!Array.isArray(t.audioClips))throw Error('Invalid audio track');
  const ids=new Set<string>();
  for(const c of t.audioClips){
   const a=p.audioAssets&&Object.hasOwn(p.audioAssets,c.assetId)?p.audioAssets[c.assetId]:null;
   if(!a||!c.id||typeof c.id!=='string'||ids.has(c.id)||typeof c.name!=='string'||!Number.isSafeInteger(c.startTick)||c.startTick<0||
     !Number.isFinite(c.offset)||c.offset<0||!Number.isFinite(c.duration)||c.duration<=0||
     c.offset+c.duration>a.frames/a.sampleRate+1e-8||(c.muted!==undefined&&typeof c.muted!=='boolean'))throw Error('Invalid audio clip');
   ids.add(c.id);
  }
 }
}
export function pruneAudioAssets(p:Project){
 if(!p.audioAssets)return;
 const used=new Set(p.tracks.flatMap(t=>t.audioClips?.map(c=>c.assetId)??[]));
 p.audioAssets=Object.fromEntries(Object.entries(p.audioAssets).filter(([id])=>used.has(id)));
}

export function insertAudioAsset(p:Project,id:string,asset:AudioAsset,startTick:number):AudioClip{
 const track=audioTrack(p,id);
 if(!Number.isSafeInteger(startTick)||startTick<0||!validAsset(asset))throw Error('Invalid audio import');
 const assets=p.audioAssets??{};
 const existing=Object.entries(assets).find(([,a])=>a.sampleRate===asset.sampleRate&&a.channels===asset.channels&&a.frames===asset.frames&&a.pcm===asset.pcm);
 const assetId=existing?.[0]??crypto.randomUUID();
 const clip={id:crypto.randomUUID(),name:asset.name,assetId,startTick,offset:0,duration:asset.frames/asset.sampleRate};
 const end=Math.ceil(audioClipEndTick(p,clip));
 if(end>1e10)throw Error('Audio clip is outside the timeline');
 if(!existing)p.audioAssets={...assets,[assetId]:asset};
 track.audioClips=[...(track.audioClips??[]),clip].sort((a,b)=>a.startTick-b.startTick);
 p.timing={...p.timing,end_tick:Math.max(p.timing.end_tick,end)};
 return clip;
}

function splitAt(p:Project,c:AudioClip,tick:number):AudioClip[]{
 const elapsed=tickToSeconds(p,tick)-tickToSeconds(p,c.startTick);
 if(elapsed<=1e-9||elapsed>=c.duration-1e-9)return [c];
 return [{...c,duration:elapsed},{...c,id:crypto.randomUUID(),startTick:tick,offset:c.offset+elapsed,duration:c.duration-elapsed}];
}

function renderSelection(p:Project,clips:AudioClip[],start:number,end:number){
 const assets=p.audioAssets!;
 const channels=Math.max(...clips.map(c=>assets[c.assetId].channels));
 const sampleRate=Math.max(...clips.map(c=>assets[c.assetId].sampleRate));
 const duration=tickToSeconds(p,end)-tickToSeconds(p,start),frames=Math.max(1,Math.round(duration*sampleRate));
 const mixed=new Float32Array(frames*channels),cache=new Map<string,Int16Array>();
 for(const c of clips){
  if(c.muted)continue;
  const a=assets[c.assetId],samples=cache.get(c.assetId)??pcm16Samples(a);
  cache.set(c.assetId,samples);
  const first=Math.round((tickToSeconds(p,c.startTick)-tickToSeconds(p,start))*sampleRate);
  const count=Math.min(frames-first,Math.round(c.duration*sampleRate));
  for(let i=0;i<count;i++){
   const src=Math.min(a.frames-1,(c.offset+i/sampleRate)*a.sampleRate),lo=Math.floor(src),hi=Math.min(lo+1,a.frames-1),f=src-lo;
   for(let ch=0;ch<channels;ch++){
    const channel=Math.min(ch,a.channels-1);
    mixed[(first+i)*channels+ch]+=samples[lo*a.channels+channel]*(1-f)+samples[hi*a.channels+channel]*f;
   }
  }
 }
 return encodeAsset(clips[0].name,sampleRate,channels,frames,(f,c)=>mixed[f*channels+c]);
}

export function editAudioClips(p:Project,id:string,edit:AudioClipEdit){
 const track=audioTrack(p,id),clips=track.audioClips??[];
 if(!edit||typeof edit!=='object')throw Error('Invalid audio edit');
 if(edit.op==='split'||edit.op==='move'||edit.op==='toggleMute'||edit.op==='remove'){
  if(typeof edit.clipId!=='string'||!edit.clipId)throw Error('Select an audio clip');
  const clip=clips.find(c=>c.id===edit.clipId);
  if(!clip)throw Error('Unknown audio clip');
  if(edit.op==='move'){
   if(!Number.isSafeInteger(edit.tick)||edit.tick<0)throw Error('Invalid audio clip start tick');
   const moved={...clip,startTick:edit.tick};
   const end=Math.ceil(audioClipEndTick(p,moved)-1e-8);
   if(end>1e10)throw Error('Audio clip is outside the timeline');
   track.audioClips=clips.map(c=>c===clip?moved:c).sort((a,b)=>a.startTick-b.startTick);
   p.timing={...p.timing,end_tick:Math.max(end,p.timing.end_tick)};
  }else if(edit.op==='split'){
   if(!Number.isSafeInteger(edit.tick))throw Error('Invalid split tick');
   const divided=splitAt(p,clip,edit.tick);
   if(divided.length!==2)throw Error('Place the cursor inside the clip');
   track.audioClips=clips.flatMap(c=>c===clip?divided:[c]);
  }else if(edit.op==='remove')track.audioClips=clips.filter(c=>c!==clip);
  else track.audioClips=clips.map(c=>c===clip?{...c,muted:!c.muted}:c);
 }else{
  if(!['delete','ripple','mute','join'].includes(edit.op))throw Error('Unknown audio edit');
  if(!('startTick' in edit)||!('endTick' in edit))throw Error('Select a time range');
  const {startTick:start,endTick:end}=edit;
  if(!Number.isSafeInteger(start)||!Number.isSafeInteger(end)||start<0||end<=start)throw Error('Select a time range');
  const parts=clips.flatMap(c=>splitAt(p,c,start)).flatMap(c=>splitAt(p,c,end));
  const inside=(c:AudioClip)=>c.startTick>=start&&c.startTick<end;
  const selected=parts.filter(inside);
  if(!selected.length&&edit.op!=='ripple')throw Error('Selection contains no audio clips');
  if(edit.op==='join'){
   const consolidated=renderSelection(p,selected,start,end);
   // Commit the replacement only once the new asset fits after releasing unused sources.
   const draft={...p,tracks:p.tracks.map(t=>t===track?{...t,audioClips:parts.filter(c=>!inside(c))}:t)};
   pruneAudioAssets(draft);
   insertAudioAsset(draft,id,consolidated,start);
   track.audioClips=audioTrack(draft,id).audioClips;p.audioAssets=draft.audioAssets;p.timing=draft.timing;
  }else if(edit.op==='mute'){
   const muted=selected.some(c=>!c.muted);
   track.audioClips=parts.map(c=>inside(c)?{...c,muted}:c);
  }else track.audioClips=parts.filter(c=>!inside(c)).map(c=>edit.op==='ripple'&&c.startTick>=end?{...c,startTick:c.startTick-(end-start)}:c);
 }
 pruneAudioAssets(p);
}
