import {randomUUID} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {basename} from 'node:path';
import {editAudioClips, insertAudioAsset} from '../src/model/audio-clips.ts';
import {editNotes, inspectNotes} from '../src/model/notes.ts';
import {withTempo} from '../src/model/tempo.ts';

const tick={type:'integer',minimum:0,maximum:1e10};
const id={type:'string',minLength:1};
const object=(properties,required)=>({type:'object',properties,required,additionalProperties:false});
const action=(name,description,properties,required=[])=>({
 ...object({action:{const:name,type:'string'},...properties},['action',...required]),description,
});
const note=object({
 pitch:{type:'integer',minimum:0,maximum:127},startTick:tick,
 durationTicks:{type:'integer',minimum:1,maximum:1e10},velocity:{type:'integer',minimum:1,maximum:127},
},['pitch','startTick','durationTicks','velocity']);
const clipEdits=[
 object({op:{type:'string',enum:['split','move']},clipId:id,tick},['op','clipId','tick']),
 object({op:{type:'string',enum:['toggleMute','remove']},clipId:id},['op','clipId']),
 object({op:{type:'string',enum:['delete','ripple','mute','join']},startTick:tick,endTick:tick},['op','startTick','endTick']),
];

export const editSchemas=[
 action('add_track','Append a track. Supply a unique trackId to address it later in the same edit batch.',{
  trackType:{type:'string',enum:['audio','synth']},name:{type:'string',minLength:1},trackId:id,
 },['trackType']),
 action('import_audio','Place a local mono/stereo PCM or float WAV at an absolute MIDI tick on an audio track.',{
  path:id,trackId:id,startTick:tick,
 },['path','trackId','startTick']),
 action('edit_audio','Edit audio clips by ID or a half-open range of absolute ticks. Range mute toggles the selection.',{
  trackId:id,edit:{oneOf:clipEdits},
 },['trackId','edit']),
 action('add_notes','Add MIDI notes to a synth track. pitch 60 is C4. Timing is in absolute project ticks.',{
  trackId:id,notes:{type:'array',minItems:1,maxItems:512,items:note},
 },['trackId','notes']),
 action('set_tempo','Set the project tempo in BPM.',{bpm:{type:'number',minimum:20,maximum:300}},['bpm']),
 action('set_mix','Set one or more track mixer values. Gain is linear.',{
  trackId:id,gain:{type:'number',minimum:0,maximum:1.5},pan:{type:'number',minimum:-1,maximum:1},
  mute:{type:'boolean'},solo:{type:'boolean'},
 },['trackId']),
];

async function readWav(path){
 const data=await readFile(path);
 if(data.length<12||data.toString('ascii',0,4)!=='RIFF'||data.toString('ascii',8,12)!=='WAVE')
  throw Error('Expected a RIFF/WAVE audio file');
 const end=8+data.readUInt32LE(4);
 if(end>data.length)throw Error('Truncated WAV');
 let format,pcm;
 for(let pos=12;pos+8<=end;){
  const name=data.toString('ascii',pos,pos+4),size=data.readUInt32LE(pos+4),start=pos+8;
  if(start+size>end)throw Error('Truncated WAV chunk');
  if(name==='fmt '&&size>=16)format=data.subarray(start,start+size);
  if(name==='data'&&!pcm)pcm=data.subarray(start,start+size);
  pos=start+size+(size%2);
 }
 if(!format||!pcm?.length)throw Error('Missing WAV format or audio samples');
 const channels=format.readUInt16LE(2),sampleRate=format.readUInt32LE(4),bits=format.readUInt16LE(14);
 let encoding=format.readUInt16LE(0);
 if(encoding===0xfffe&&format.length>=40&&format.readUInt16LE(16)>=22&&
    format.subarray(26,40).toString('hex')==='000000001000800000aa00389b71')encoding=format.readUInt16LE(24);
 const stride=channels*bits/8;
 if(![1,2].includes(channels)||sampleRate<8000||sampleRate>384000||
    !(encoding===1&&[8,16,24,32].includes(bits)||encoding===3&&bits===32)||
    stride!==format.readUInt16LE(12)||pcm.length%stride)
  throw Error('Expected mono/stereo PCM (8/16/24/32-bit) or float32 WAV at 8–384 kHz');
 let samples=pcm;
 if(bits!==16){
  samples=Buffer.allocUnsafe(pcm.length/(bits/8)*2);
  for(let i=0,j=0;i<pcm.length;i+=bits/8,j+=2){
   const value=encoding===3?pcm.readFloatLE(i)*32768:bits===8?(pcm[i]-128)*256:pcm.readIntLE(i,bits/8)/2**(bits-16);
   if(!Number.isFinite(value))throw Error('Invalid floating-point WAV sample');
   samples.writeInt16LE(Math.max(-32768,Math.min(32767,Math.round(value))),j);
  }
 }
 return {name:basename(path),sampleRate,channels,frames:pcm.length/stride,pcm:samples.toString('base64')};
}

export async function applyEdit(session,cmd){
 const p=session.project;
 if(cmd.action==='set_tempo')return {...session,project:withTempo(p,cmd.bpm)};
 if(cmd.action==='add_track'){
  const index=p.tracks.length;
  if(index>=64)throw Error('Track limit: 64');
  const id=cmd.trackId??randomUUID(),kind=cmd.trackType;
  if(!['synth','audio'].includes(kind)||typeof id!=='string'||!id||p.tracks.some(t=>t.id===id))
   throw Error('Invalid track type or duplicate track ID');
  const name=cmd.name?.trim()||(kind==='audio'?'Audio':'New track');
  const code=await readFile(new URL('../src/audio/synth.dsp',import.meta.url),'utf8');
  p.tracks.push({id,name,kind,user_named:true,events:[],midi_channel:1,gain:1,pan:0,mute:false,solo:false,...(kind==='audio'?{audioClips:[]}:{})});
  session.voices.push({code,values:{},trim:1,basePan:0});
  session.chains.splice(index,0,[]);session.sends.push({delay:0,reverb:0});
  return session;
 }
 const index=p.tracks.findIndex(t=>t.id===cmd.trackId),track=p.tracks[index];
 if(!track)throw Error('Unknown track ID');
 switch(cmd.action){
  case 'import_audio':
   if(track.kind!=='audio')throw Error('Select an audio track');
   insertAudioAsset(p,track.id,await readWav(cmd.path),cmd.startTick);
   break;
  case 'edit_audio':
   editAudioClips(p,track.id,cmd.edit);
   break;
  case 'add_notes':{
   const {revision}=inspectNotes(p,index,{summaryOnly:true});
   const add=cmd.notes.map(n=>({tick:n.startTick,end:n.startTick+n.durationTicks,pitch:n.pitch,velocity:n.velocity}));
   return {...session,project:editNotes(p,index,{revision,add}).project};
  }
  case 'set_mix':{
   const keys=['gain','pan','mute','solo'].filter(k=>Object.hasOwn(cmd,k));
   if(!keys.length)throw Error('Provide at least one mixer value');
   for(const key of keys)track[key]=cmd[key];
   break;
  }
  default:throw Error('Unknown edit action');
 }
 return session;
}
