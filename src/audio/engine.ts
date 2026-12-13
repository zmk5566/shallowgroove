import {withAudioExtent} from '../model/audio-clips.ts';
import {sessionTiming} from './native-session';
import {ArrangementAudio,arrangementDuration} from './arrangement-audio';
import type {NativeOutput} from './native-output';
import {NativePreview,nativePreset,nativeGraph,nativeBus,nativeChannel,busNames} from './native-preview';
import type {LibraryRef,LibraryEntry} from '../model/user-library';
import {libraryParameters} from './library-parameters';
import {LiveClips,type Launch} from './live-clips';
import {barRange,musicalPosition,meterMap} from '../model/meter';
import {bpmAtTick,retimePosition,MIN_BPM,MAX_BPM} from '../model/tempo';
import {hardwareKey,type HardwareMapping} from '../model/hardware';
import {secondsToTick,normalizedValue,physicalValue,type AutomationLane} from '../model/automation';
import {FaustPolyDspGenerator,type FaustPolyAudioWorkletNode,type FaustDspFactory} from '@grame/faustwasm';
import type {Project,Track} from '../model/project';
import {defaultTrackInput} from '../model/track-input';
import {chaseMidi} from './transport';
import {timeline,tickToSeconds,tempoMap,tempoTicks,isTempoTarget} from '../model/project';
import {EffectsRack,type TrackRack,type EffectKind,type ChannelTarget} from './effects';
import defaultCode from './synth.dsp?raw';
export {defaultCode};
import {assignedPatch,type SoundSet} from './patch-bank';
export interface Control {address:string;label:string;min:number;max:number;step:number;init:number}
export interface Compiled {voiceFactory:FaustDspFactory;mixerModule:WebAssembly.Module;effectFactory:FaustDspFactory|null}
interface Voice {libraryRef?:LibraryRef;compiled:Compiled;code:string;rack:TrackRack;trim:number;basePan:number;node:FaustPolyAudioWorkletNode;output:GainNode;gain:GainNode;pan:StereoPannerNode;analyser:AnalyserNode;values:Record<string,number>}
export class AudioEngine {
 private arrangementAudio=new ArrangementAudio();
 context:AudioContext|null=null; voices:Voice[]=[]; controls:Control[]=[]; playing=false; loop=false; startTime=0; duration=0; project:Project|null=null;
 effects:EffectsRack|null=null; private master:GainNode|null=null; private tempoCursor=0;
 native:NativePreview|null=null;
 private monitorTrack=-1;
 private monitoredTracks=new Set<number>();
 private trackMonitorSpecs:Array<{track:number;monitor:boolean;kind:'audio'|'synth';audioInputMode:'stereo'|'left'|'right';audioInputGain:number;midiDeviceId:string;midiChannel:number;transpose:number}>=[];
 private trackMonitorKey='';
 private micStream:MediaStream|null=null;
 private micSource:MediaStreamAudioSourceNode|null=null;
 private micNodes:AudioNode[]=[];
 private micRequest=0;
 setMonitorTrack(track:number){
  if(this.monitorTrack===track)return;
  this.monitorTrack=track;this.native?.send({op:'setMonitor',enabled:track>=0,track:Math.max(0,track)});
 }
 isTrackMonitored(track:number){return this.monitoredTracks.has(track);}
 syncTrackMonitors(tracks:readonly Track[],performanceMode=false,force=false){
  const nextSet=new Set<number>();
  const specs=tracks.map((t,track)=>{
   const mon=!performanceMode&&Boolean(t.monitor);
   if(mon)nextSet.add(track);
   const input=defaultTrackInput(t);
   const audioInputMode=input.kind==='audio'?(input.channelMode??'stereo'):'stereo';
   const audioInputGain=input.kind==='audio'?(input.inputGain??1):1;
   const midiDeviceId=input.kind==='osc'?'__none__':(input.kind==='midi'?(input.deviceId??''):'__none__');
   const midiChannel=input.kind==='midi'?(input.channel??0):0;
   const transpose=input.kind==='midi'?(input.transpose??0):0;
   return {track,monitor:mon,kind:(t.kind==='audio'?'audio':'synth') as 'audio'|'synth',audioInputMode,audioInputGain,midiDeviceId,midiChannel,transpose};
  });
  const key=JSON.stringify(specs);
  if(!force&&key===this.trackMonitorKey)return;
  const previous=this.monitoredTracks;
  this.trackMonitorKey=key;
  this.trackMonitorSpecs=specs;
  this.monitoredTracks=nextSet;
  if(!this.native&&this.context){
   for(const s of specs){
    const entered=s.monitor&&!previous.has(s.track);
    if(entered&&s.kind==='audio')this.arrangementAudio.stopTrack(s.track);
    if(entered&&s.kind!=='audio'&&this.voices[s.track]){
     const v=this.voices[s.track],ch=(this.project?.tracks[s.track]?.midi_channel??1)-1;
     this.scheduledMidi=this.scheduledMidi.filter(m=>m.track!==s.track);
     v.node.stop();v.node.allNotesOff(true);
     v.node.midiMessage([0xB0|ch,64,0]);v.node.midiMessage([0xB0|ch,123,0]);
     v.node.start();
    }
   }
   void this.syncWebAudioInput();
  }
  if(this.native){
   const audioCapture=specs.some(s=>s.monitor&&s.kind==='audio');
   const wire=specs.map(({kind:_k,...rest})=>rest);
   void this.native.setTrackMonitors(wire,audioCapture).catch(error=>{
    this.lastError=String(error);
   });
  }
 }
 private releaseWebMic(stopStream=true){
  for(const node of this.micNodes){try{node.disconnect();}catch{}}
  this.micNodes=[];
  if(stopStream){
   try{this.micSource?.disconnect();}catch{}
   this.micSource=null;
   if(this.micStream){for(const tr of this.micStream.getTracks())tr.stop();this.micStream=null;}
  }
 }
 private async syncWebAudioInput(){
  const token=++this.micRequest;
  const targets=this.trackMonitorSpecs.filter(s=>s.monitor&&s.kind==='audio');
  if(!targets.length||this.native||!this.context){this.releaseWebMic(true);return;}
  try{
   if(!this.micStream){
    if(!navigator.mediaDevices?.getUserMedia)throw Error('当前环境不支持麦克风监听 / Microphone input is unavailable.');
    const stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false}});
    if(token!==this.micRequest||this.native||!this.context){for(const tr of stream.getTracks())tr.stop();return;}
    this.micStream=stream;
    this.micSource=this.context.createMediaStreamSource(stream);
   }
   this.releaseWebMic(false);
   if(this.context.state==='suspended')await this.context.resume();
   if(token!==this.micRequest||!this.context||!this.micSource)return;
   if(!this.playing)this.master?.gain.setTargetAtTime(1,this.context.currentTime,.005);
   const splitter=this.context.createChannelSplitter(2);
   this.micSource.connect(splitter);
   this.micNodes.push(splitter);
   for(const s of targets){
    const voice=this.voices[s.track];if(!voice)continue;
    const merger=this.context.createChannelMerger(2);
    const gain=this.context.createGain();
    gain.gain.value=s.audioInputGain;
    if(s.audioInputMode==='left'){splitter.connect(merger,0,0);splitter.connect(merger,0,1);}
    else if(s.audioInputMode==='right'){splitter.connect(merger,1,0);splitter.connect(merger,1,1);}
    else {splitter.connect(merger,0,0);splitter.connect(merger,1,1);}
    merger.connect(gain).connect(voice.rack.input);
    this.micNodes.push(merger,gain);
   }
  }catch(error){
   if(token===this.micRequest)this.lastError=String(error);
  }
 }
 get nativeMonitor(){return {enabled:this.monitorTrack>=0,track:Math.max(0,this.monitorTrack)};}
 onNativeOutputPause?:()=>void;
 pauseForOutputChange(){this.onNativeOutputPause?.();this.pause();}
 replayNativeControls(){
  this.syncPerformanceClock(true);
  this.native?.send({op:'setMonitor',...this.nativeMonitor});
  if(this.project)this.syncTrackMonitors(this.project.tracks,this.performanceDsp!==null,true);
  for(const entry of this.hardwareValues.values())this.nativeHardware(entry.mapping,entry.value);
 }
 onNativeDevices?:()=>void;
 onPerformanceMidiControl?:(event:{deviceId:string;data:number[];at?:number})=>void;
 onNativeMidi?:(data:number[],position:number,track?:number)=>void;
 private nativeChange=0;
 private webWasRunning=false;
 nativeIssue='';
 async changeNativeOutput(output:NativeOutput){
  if(this.native)await this.native.applyOutput(output);
  else await this.selectNative(true,true,output);
 }
 async selectNative(enable:boolean,resumeWebOutput=true,output?:NativeOutput){
  if(this.playing)throw Error('请先停止播放 / Stop playback before switching audio engines.');
  if(enable===!!this.native)return;
  const token=++this.nativeChange;
  if(!enable){await this.leaveNative();if(resumeWebOutput)await this.resumeAudio();void this.syncWebAudioInput();return;}
  const bridge=window.sgNativeAudio;
  if(!bridge||!(await bridge.status()).available)throw Error('原生音频不可用 / Native audio is unavailable.');
  nativeGraph(this);
  if(token!==this.nativeChange||this.playing)throw Error('Engine or playback changed');
  this.releaseWebMic(true);
  this.stop(false);
  const preview=new NativePreview(bridge,this,e=>this.failNative(e),offset=>{this.playing=false;this.stoppedPosition=offset;});
  this.webWasRunning=this.context?.state==='running';
  this.native=preview;
  try{
   await this.context!.suspend();
   await preview.load(output);
   if(this.native!==preview)throw Error('Native audio disconnected');
   this.nativeIssue='';this.replayNativeControls();preview.readyForOutputChanges();
  }catch(error){
   this.nativeIssue=String(error);if(this.native===preview)await this.recoverWebAudio();
   throw error;
  }
 }
 private async leaveNative(){
  const preview=this.native;if(!preview)return;
  ++this.nativeChange;
  if(this.playing)this.stoppedPosition=preview.position;
  this.native=null;this.playing=false;this.playRequest++;
  await preview.close();
 }
 private async recoverWebAudio(){
  const context=this.context,token=this.nativeChange+1;
  await this.leaveNative();
  if(context&&this.context===context&&this.nativeChange===token&&(this.monitorTrack>=0||this.webWasRunning)&&context.state==='suspended')await context.resume();
 }
 private failNative(error:unknown){
  if(!this.native)return;
  this.nativeIssue=String(error);this.lastError='已停播并切回 Web Audio / Stopped and switched to Web Audio: '+String(error);
  void this.recoverWebAudio().catch(e=>{this.lastError+=' · '+String(e);});
 }
 private nativeStructure(){
  if(!this.native)return;
  if(this.playing)throw Error('请先停播再修改原生机架 / Stop before editing the native rack.');
 }
 private hasNativeGainLane(trackId:string){
  return this.project?.automation?.some(l=>l.trackId===trackId&&l.device==='mixer'&&l.address==='gain'&&l.mode==='read'&&l.points.length&&!this.automationOverrides.has(l.id));
 }
 private updateNativeSequence(){
  if(this.native&&this.playing){const active=this.native;void active.play(this.position).catch(e=>{if(this.native===active)this.failNative(e);});}
 }
 private nativeHardware(m:HardwareMapping,value:number){
  if(!this.native||isTempoTarget(m))return;
  const entry=this.hardwareValues.get(hardwareKey(m));
  if(entry)this.native.hardwareParameter(m,value,entry.restore);
 }
 lastError=""; private playRequest=0;
 private stoppedPosition=0;
 timingProject:Project|null=null;
 private effectiveTiming(project:Project):Project{const hardware=this.hardwareValues.get(hardwareKey({trackId:'master',device:'mixer',address:'bpm'}));return withAudioExtent({...project,timing:hardware?{...project.timing,bpm:hardware.value}:project.timing,automation:project.automation?.map(l=>isTempoTarget(l)&&(hardware||this.automationOverrides.has(l.id))?{...l,mode:'off'}:l)});}
 mixerOutput(track:ChannelTarget):AudioNode|null{
  if(typeof track==='number')return this.voices[track]?.pan??null;
  if(track==='master')return this.master;
  return this.effects?.returns[track]?.gain??null;
 }
 private tapTimes:number[]=[];
 private tempoTapped=false;
 private mappedPerformanceBpm?:number;
 private performanceBpm?:number;
 tapPerformanceClock(at=performance.now()){
  if(this.performanceDsp!==true||!Number.isFinite(at))return;
  const last=this.tapTimes.at(-1);
  if(last!==undefined&&at<=last)return;
  if(last!==undefined&&at-last>3000)this.tapTimes=[];
  this.tapTimes.push(at);
  if(this.tapTimes.length>5)this.tapTimes.shift();
  if(this.tapTimes.length>=3){this.tempoTapped=true;this.applyPerformanceBpm(this.tapEstimate());}
 }
 private tapEstimate(){
  const intervals=this.tapTimes.slice(1).map((time,i)=>time-this.tapTimes[i]).sort((a,b)=>a-b);
  const sample=intervals.length===4?intervals.slice(1,-1):intervals;
  const average=sample.reduce((sum,interval)=>sum+interval,0)/sample.length;
  return Math.round(Math.max(MIN_BPM,Math.min(MAX_BPM,60000/average))*100)/100;
 }
 setPerformanceBpm(value:number|undefined){
  if(this.mappedPerformanceBpm===value)return;
  this.mappedPerformanceBpm=value;
  if(value===undefined&&this.tempoTapped)return;
  this.tempoTapped=false;
  this.applyPerformanceBpm(value);
 }
 private applyPerformanceBpm(value:number|undefined){
  if(this.performanceBpm===value)return;
  this.performanceBpm=value;
  if(this.performanceDsp===true){
   this.syncPerformanceClock();
   if(!this.native&&this.context)this.effects?.tempo(this.bpm,this.context.currentTime);
   if(this.native&&this.effects)for(const track of [...this.voices.keys(),...busNames])for(const fx of this.effects.chain(track).effects){
    const control=fx.controls.find(c=>c.label==='BPM');
    if(control)this.native.parameter(track,fx.id,control.address,Math.max(control.min,Math.min(control.max,this.bpm)));
   }
  }
 }
 get bpm(){if(this.performanceDsp===true&&this.performanceBpm!==undefined)return this.performanceBpm;const p=this.timingProject??this.project;return p?bpmAtTick(p,secondsToTick(p,this.position)):120;}
 get tempoSource(){if(this.performanceDsp===true&&this.performanceBpm!==undefined)return 'performance';if(this.hardwareValues.has(hardwareKey({trackId:'master',device:'mixer',address:'bpm'})))return 'hardware';const p=this.timingProject??this.project;return p?.automation?.some(l=>isTempoTarget(l)&&l.mode==='read'&&l.points.length)?'automation':p?.timing.bpm!==undefined?'override':'midi';}
 hardwareValues=new Map<string,{mapping:HardwareMapping;value:number;param?:AudioParam;restore:number;overrides:string[];updated?:number}>();
 applyHardware(mapping:HardwareMapping,value:number){
  if(isTempoTarget(mapping)){
   if(!this.context||!this.project||mapping.outputMin<20||mapping.outputMax>300||!Number.isFinite(value))return false;
   const key=hardwareKey(mapping),entry=this.hardwareValues.get(key),now=performance.now()/1000;
   if(entry&&now-(entry.updated??0)<.08)return true;
   const start=entry?.value??this.bpm,dt=entry?now-(entry.updated??now):.08;
   const goal=Math.max(20,Math.min(300,value)),next=Math.round((Math.abs(goal-start)<.02||!mapping.smoothingMs?goal:start+(goal-start)*(1-Math.exp(-dt/(mapping.smoothingMs/1000))))*100)/100;
   this.hardwareValues.set(key,{mapping,value:next,restore:0,overrides:[],updated:now});
   if(!entry||entry.value!==next)this.setTempoProject(this.project);return true;
  }
  const key=hardwareKey(mapping),lane={...mapping,min:mapping.outputMin,max:mapping.outputMax} as unknown as AutomationLane,target=this.automationTarget(lane);if(!target?.param||!this.context)return false;
  if(mapping.outputMin<target.control.min||mapping.outputMax>target.control.max)return false;
  let entry=this.hardwareValues.get(key);
  if(entry&&entry.param!==target.param){this.releaseHardware(key);entry=undefined;}
  const overrides=entry?.overrides??(this.project?.automation??[]).filter(l=>l.trackId===mapping.trackId&&l.device===mapping.device&&l.address===mapping.address&&!this.automationOverrides.has(l.id)).map(l=>l.id);
  this.overrideAutomation(mapping.trackId,mapping.device,mapping.address);
  value=Math.max(target.control.min,Math.min(target.control.max,value));
  if(target.control.step>0)value=Math.max(target.control.min,Math.min(target.control.max,target.control.min+Math.round((value-target.control.min)/target.control.step)*target.control.step));
  const now=this.context.currentTime;target.param.cancelScheduledValues(now);if(mapping.smoothingMs)target.param.setTargetAtTime(target.mapValue(value),now,mapping.smoothingMs/1000);else target.param.setValueAtTime(target.mapValue(value),now);
  this.hardwareValues.set(key,{mapping,value,param:target.param,restore:target.base,overrides});this.nativeHardware(mapping,value);return true;
 }
 releaseHardware(key:string){const entry=this.hardwareValues.get(key);if(!entry||!this.context)return;if(isTempoTarget(entry.mapping)){this.hardwareValues.delete(key);if(this.project)this.setTempoProject(this.project);return;}entry.param?.cancelScheduledValues(this.context.currentTime);entry.param?.setValueAtTime(entry.restore,this.context.currentTime);this.hardwareValues.delete(key);for(const id of entry.overrides)this.automationOverrides.delete(id);if(this.native){
   this.native.releaseHardware(key);
   const m=entry.mapping;const l=this.project?.automation?.find(l=>hardwareKey(l)===key&&l.mode==='read'&&!this.automationOverrides.has(l.id));
   if(this.playing&&l)this.resumeNativeLane(l);
   else if(m.device==='mixer')this.native.mix(nativeChannel(this,m.trackId),m.address);else this.native.parameter(nativeChannel(this,m.trackId),m.device,m.address,entry.restore);
  }else if(this.playing)this.scheduleAutomation();}
 automationOverrides=new Set<string>();
 private automated=new Map<AudioParam,number>();
 private automationUntil=0;
 automationTarget(lane:Pick<AutomationLane,'trackId'|'device'|'address'>){
  if(isTempoTarget(lane))return {param:undefined,control:{address:'bpm',label:'BPM',min:20,max:300,step:.01,init:this.bpm},base:this.bpm,mapValue:(n:number)=>n};
  const index=this.project?.tracks.findIndex(t=>t.id===lane.trackId)??-1;
  const channel=index>=0?index:['delay','reverb','master'].includes(lane.trackId)?lane.trackId as 'delay'|'reverb'|'master':null;
  if(channel===null)return null;
  if(lane.device==='mixer'){
   const voice=this.voices[index],track=this.project?.tracks[index],rack=this.effects;
   const control=this.mixerControls(channel).find(c=>c.address===lane.address);if(!control||!rack)return null;
   if(typeof channel==='number'&&voice&&track){
    if(lane.address.startsWith('send.')){const kind=lane.address.slice(5) as 'delay'|'reverb';return {param:rack.tracks[index].sends[kind].gain,control,base:rack.tracks[index].amounts[kind],mapValue:(n:number)=>n};}
    if(lane.address==='pan'){const offset=track.kind==='audio'?0:voice.basePan;return {param:voice.pan.pan,control,base:Math.max(-1,Math.min(1,track.pan+offset)),mapValue:(n:number)=>Math.max(-1,Math.min(1,n+offset))};}
    const muted=track.mute||(this.project!.tracks.some(t=>t.solo)&&!track.solo),factor=muted?0:(track.kind==='audio'?1:.2*voice.trim);return {param:voice.gain.gain,control,base:track.gain*factor,mapValue:(n:number)=>n*factor};
   }
   const bus=channel==='master'?rack.master:rack.returns[channel as 'delay'|'reverb'];return bus?{param:bus.gain.gain,control,base:bus.muted?0:bus.level,mapValue:(n:number)=>bus.muted?0:n}:null;
  }
  if(lane.device==='instrument'){const v=this.voices[index],c=v&&this.describe(v.node).find(c=>c.address===lane.address);return c?{param:v.node.parameters.get(c.address),control:c,base:v.values[c.address]??c.init,mapValue:(n:number)=>n}:null;}
  const fx=this.effects?.chain(channel).effects.find(d=>d.id===lane.device),c=fx?.controls.find(c=>c.address===lane.address);
  return fx&&c&&c.label!=='BPM'&&!(fx.wetOnly&&c.label==='Mix')?{param:fx.node.parameters.get(c.address),control:c,base:fx.values[c.address]??c.init,mapValue:(n:number)=>n}:null;
 }
 mixerControls(channel:ChannelTarget):Control[]{
  const track=typeof channel==='number'?this.project?.tracks[channel]:undefined,rack=this.effects;if(!rack)return [];
  const c=(address:string,label:string,min:number,max:number,init:number)=>({address,label,min,max,step:.01,init});
  if(track)return [c('gain','Volume',0,1.5,track.gain),c('pan','Pan',-1,1,track.pan),c('send.delay','Send A · Delay',0,1,rack.tracks[channel as number].amounts.delay),c('send.reverb','Send B · Reverb',0,1,rack.tracks[channel as number].amounts.reverb)];
  const bus=channel==='master'?rack.master:typeof channel==='string'?rack.returns[channel]:null;return bus?[c('gain','Volume',0,1.5,bus.level),...(channel==='master'?[c('bpm','BPM',20,300,this.bpm)]:[])]:[];
 }
 private releaseAutomation(){if(!this.context)return;for(const [param,base] of this.automated){param.cancelScheduledValues(this.context.currentTime);param.setValueAtTime(base,this.context.currentTime);}this.automated.clear();}
 overrideAutomation(trackId:string,device:string,address:string){for(const l of this.project?.automation??[])if(l.trackId===trackId&&l.device===device&&l.address===address){this.automationOverrides.add(l.id);const t=this.automationTarget(l);if(t?.param){t.param.cancelScheduledValues(this.context!.currentTime);this.automated.delete(t.param);}}}
 private resumeNativeLane(lane:AutomationLane){
  if(!this.native||!this.project||this.hardwareValues.has(hardwareKey(lane)))return;
  const n=normalizedValue(lane,secondsToTick(this.timingProject??this.project,this.position));
  if(this.playing&&lane.mode==='read'&&n!==null){
   const value=physicalValue(lane,n);
   if(lane.device==='mixer')this.native.mix(nativeChannel(this,lane.trackId),lane.address,value);
   else this.native.parameter(nativeChannel(this,lane.trackId),lane.device,lane.address,value);
  }
  this.native.send({op:'resumeParam',track:nativeChannel(this,lane.trackId),device:lane.device,address:lane.address});
 }
 resumeAutomation(id:string){this.automationOverrides.delete(id);const lane=this.project?.automation?.find(l=>l.id===id);
  if(this.native&&lane&&!isTempoTarget(lane)&&lane.device!=='stage')this.resumeNativeLane(lane);if(this.project?.automation?.some(l=>l.id===id&&isTempoTarget(l)))this.setTempoProject(this.project);else if(this.playing)this.scheduleAutomation();}
 automationDisplay(trackId:string,device:string,address:string,base:number){const hardware=this.hardwareValues.get(hardwareKey({trackId,device,address}));if(hardware)return hardware.value;const l=this.project?.automation?.find(l=>l.trackId===trackId&&l.device===device&&l.address===address);if(!this.playing||!l||l.mode==='off'||this.automationOverrides.has(l.id))return base;const n=normalizedValue(l,secondsToTick(this.timingProject??this.project!,this.position));return n===null?base:physicalValue(l,n);}
 validateNativeProject(project:Project){if(this.native&&project.tracks.length!==this.voices.length)throw Error('Track layout changed');}
 setAutomationProject(project:Project){this.validateNativeProject(project);this.releaseAutomation();if(JSON.stringify(project.automation?.filter(isTempoTarget))!==JSON.stringify(this.project?.automation?.filter(isTempoTarget)))this.setTempoProject(project);else{
   this.project=project;
   if(this.native)this.updateNativeSequence();else if(this.playing)this.scheduleAutomation();
  }}
 private scheduleAutomation(extend=false){
  if(this.native||!this.context||!this.project||!this.playing||!this.duration)return;
  if(!this.project.automation?.length&&!this.automated.size)return;
  const now=this.context.currentTime,end=now+.25,active=new Set<AudioParam>();
  const project=this.timingProject??this.project;
  const timing=sessionTiming(project),tempo=tempoMap(project);
  for(const lane of this.project.automation??[]){
   if(lane.mode!=='read'||!lane.points.length||this.automationOverrides.has(lane.id)||this.hardwareValues.has(hardwareKey(lane)))continue;
   const target=this.automationTarget(lane);
   if(!target?.param)continue;
   const param=target.param;
   const append=extend&&this.automated.has(param)&&this.automationUntil>now;
   const from=append?this.automationUntil:now;
   active.add(param);
   this.automated.set(param,target.base);
   if(from>=end)continue;
   if(!append)param.cancelScheduledValues(now);
   const times=new Set<number>([end]);
   if(!append)times.add(from);
   for(let time=from+.01;time<end;time+=.01)times.add(time);
   const firstCycle=this.cycleAt(Math.max(0,from-this.startTime)),lastCycle=this.cycleAt(Math.max(0,end-this.startTime));
   for(let c=firstCycle;c<=lastCycle;c++){
    const start=this.startTime+c*this.span;
    for(const point of lane.points){
     const time=start+timing.seconds(point.tick);
     if(time>=end)break;
     if(time>from)times.add(time);
    }
    for(const point of tempo){const time=start+point.seconds;if(time>from&&time<end)times.add(time);}
    const boundary=start+this.loopEnd;
    if(this.loop&&boundary>from&&boundary<=end){
     const before=boundary-1/this.context.sampleRate;
     if(before>from)times.add(before);
     times.add(boundary);
    }
   }
   let previousCycle=firstCycle;
   for(const time of [...times].sort((a,b)=>a-b)){
    const elapsed=Math.max(0,time-this.startTime),cycle=this.cycleAt(elapsed),seconds=this.songTime(elapsed);
    const n=normalizedValue(lane,Math.min(project.timing.end_tick,timing.tick(seconds)))!;
    const value=target.mapValue(Math.max(target.control.min,Math.min(target.control.max,physicalValue(lane,n))));
    if(time===now||cycle!==previousCycle||lane.interpolation==='step')param.setValueAtTime(value,time);
    else if(lane.scale==='log'&&value>0)param.exponentialRampToValueAtTime(value,time);
    else param.linearRampToValueAtTime(value,time);
    previousCycle=cycle;
   }
  }
  this.automationUntil=end;
  for(const [param,base] of this.automated)if(!active.has(param)){param.cancelScheduledValues(now);param.setValueAtTime(base,now);this.automated.delete(param);}
 }

 private timer=0; private worker:Worker|null=null; private requestId=0; private cache=new Map<string,Compiled>(); private soundSet:SoundSet='basic';
 private pending=new Map<number,{resolve:(c:Compiled)=>void;reject:(e:Error)=>void}>();
 private events:ReturnType<typeof timeline>=[]; private cursor=0; private cycle=0;
 private async compile(code:string,kind='instrument'):Promise<Compiled>{
  if(!this.worker){this.worker=new Worker(new URL('./compiler.worker.ts',import.meta.url),{type:'module'});
   this.worker.onmessage=({data})=>{const p=this.pending.get(data.id);if(!p)return;this.pending.delete(data.id);data.error?p.reject(new Error(data.error)):p.resolve(data);};
   this.worker.onerror=(e)=>{for(const p of this.pending.values())p.reject(new Error(e.message));this.pending.clear();};
  }
  const id=++this.requestId;
  return new Promise((resolve,reject)=>{this.pending.set(id,{resolve,reject});this.worker!.postMessage({id,code,kind});});
 }
 performanceDsp:boolean|null=null;
 private dspClock=0;
 private dspFade=0;
 private resumeAfterPerformance=false;
 private quarterClock={beat:0,at:0,bpm:120,numerator:4,denominator:4};
 get performanceBeat(){
  const c=this.quarterClock;
  return this.performanceDsp===true?c.beat+(performance.now()-c.at)*c.bpm/60000:0;
 }
 get performanceBeatUnit(){return 4/this.quarterClock.denominator;}
 get performanceBarBeats(){return this.quarterClock.numerator*4/this.quarterClock.denominator;}
 readPerformanceClock(){
  if(this.performanceDsp===true){
   const {numerator,denominator,bpm}=this.quarterClock;
   const count=this.tapTimes.length;
   const tap=count&&performance.now()-this.tapTimes[count-1]<=3000?{count,bpm:count>1?this.tapEstimate():undefined}:undefined;
   return {beat:this.performanceBeat,numerator,denominator,bpm,running:true,...(tap?{tap}:{})};
  }
  const project=this.timingProject??this.project;
  const meter=project?musicalPosition(project,secondsToTick(project,this.position)):undefined;
  return {beat:0,numerator:meter?.numerator??4,denominator:meter?.denominator??4,bpm:this.bpm,running:false};
 }
 resetPerformanceClock(){
  if(this.performanceDsp!==true)return;
  this.clearClicks();
  this.quarterClock.beat=0;this.quarterClock.at=performance.now();
  this.dspBeat=0;
  this.syncPerformanceClock(true,true);
 }
 private dspBeat=0;
 private nativeClockKey='';
 syncPerformanceClock(force=false,reset=false){
  if(this.performanceDsp===null||!this.project)return;
  const project=this.timingProject??this.project;
  const meter=musicalPosition(project,secondsToTick(project,this.position)),bpm=this.bpm;
  const previous=this.quarterClock,beat=this.performanceBeat;
  const changed=previous.bpm!==bpm||previous.numerator!==meter.numerator||previous.denominator!==meter.denominator;
  if(changed){
   this.quarterClock={beat,at:performance.now(),bpm,numerator:meter.numerator,denominator:meter.denominator};
   if(!this.native&&this.context){
    for(const [click,when] of this.clicks)if(when>this.context.currentTime)click.stop();
    this.dspBeat=reset?0:Math.ceil(beat*meter.denominator/4);
   }
  }
  if(this.native){
   const msg={op:'performanceDsp',active:true,enabled:this.performanceDsp,bpm,beats:meter.numerator,unit:meter.denominator,click:this.metronome};
   const key=JSON.stringify(msg);
   if(force||key!==this.nativeClockKey){this.nativeClockKey=key;this.native.send(reset?{...msg,reset:true}:msg);}
  }else if(this.performanceDsp&&this.context?.state==='running'){
   const now=this.context.currentTime,beatLength=4/meter.denominator;
   this.dspBeat=Math.max(this.dspBeat,Math.floor(beat/beatLength));
   for(;;this.dspBeat++){
    const delay=(this.dspBeat*beatLength-beat)*60/bpm;
    if(delay>.055)break;
    if(this.metronome)this.clickAt(this.context,now+Math.max(0,delay),this.dspBeat%meter.numerator===0);
   }
  }
 }
 setPerformanceDsp(state:boolean|null){
  if(this.performanceDsp===state)return;
  window.clearInterval(this.dspClock);window.clearTimeout(this.dspFade);
  if(this.performanceDsp===null)this.resumeAfterPerformance=this.context?.state==='running';
  this.tapTimes=[];this.tempoTapped=false;this.mappedPerformanceBpm=undefined;this.applyPerformanceBpm(undefined);
  this.performanceDsp=state;this.clearClicks();
  const ctx=this.context;
  if(state===null){
   if(this.native)this.native.send({op:'performanceDsp',active:false,enabled:false,bpm:120,beats:4,unit:4});
   this.stop(false);
   if(!this.native&&this.resumeAfterPerformance)void this.resumeAudio().catch(error=>{this.lastError=String(error);});
   return;
  }
  if(!this.native&&ctx&&this.master){
   const gain=this.master.gain;
   gain.cancelAndHoldAtTime(ctx.currentTime);gain.linearRampToValueAtTime(state?1:0,ctx.currentTime+.008);
   if(!state)this.dspFade=window.setTimeout(()=>{
    if(this.performanceDsp===false&&!this.native){this.stop(false);void ctx.suspend().catch(()=>{});}
   },16);
  }
  this.quarterClock={beat:0,at:performance.now(),bpm:this.bpm,numerator:4,denominator:4};
  this.dspBeat=0;
  this.syncPerformanceClock(true,state);
  if(state)this.dspClock=window.setInterval(()=>this.syncPerformanceClock(),25);
 }
 async resumeAudio(){
  if(this.native||this.performanceDsp===false)return;
  this.context??=new AudioContext({latencyHint:'interactive'});
  const context=this.context;const isRunning=()=>context.state==='running';if(isRunning())return;
  let timer:ReturnType<typeof setTimeout>|undefined;
  try{await Promise.race([context.resume(),new Promise<never>((_,reject)=>{timer=setTimeout(()=>reject(Error('浏览器阻止了音频启动，请点击顶部播放按钮后再试。 Browser audio permission required: click Play.')),2500);})]);}
  finally{clearTimeout(timer);}
  if(!isRunning())throw Error('Audio output is not running. Click Play to allow playback.');
 }
 async initialize(project:Project,soundSet:SoundSet='basic',projectId='',activate=true){
  if(this.native)await this.leaveNative();
  if(activate)await this.resumeAudio();else{this.context??=new AudioContext({latencyHint:'interactive'});await this.context.suspend();}
  if(this.project===project&&this.soundSet===soundSet&&this.voices.length)return;
  const position=this.position;for(const key of this.hardwareValues.keys())this.releaseHardware(key);this.stop(true);this.releaseVoices();this.effects?.dispose();this.master?.disconnect();this.master=this.context!.createGain();this.master.gain.value=0;this.master.connect(this.context!.destination);this.effects=new EffectsRack(this.context!,async code=>(await this.compile(code,'effect')).voiceFactory,this.master,message=>{this.lastError=message;this.stop();});this.effects.beforeChainChange=async (t,devices)=>{if(this.native){
    this.nativeStructure();
    await this.native.replace(t,typeof t==='number'?nativePreset(this,t,devices):nativeBus(this,t,devices));
   }};
  const owner=(device:import('./effects').EffectDevice)=>[...this.voices.keys(),...busNames].find(t=>this.effects?.chain(t).effects.includes(device));
  this.effects.onDeviceValue=(device,address,value)=>{if(this.native){const track=owner(device);if(track!==undefined)this.native.parameter(track,device.id,address,value);}};
  this.effects.onBypass=device=>{if(this.native){const track=owner(device);if(track!==undefined)this.native.send({op:'bypass',track,device:device.id,bypassed:device.bypassed});}};
  this.effects.onBusChange=(track,address,muteChanged)=>{
   if(!this.native)return;
   this.native.mix(track,address);
   if(muteChanged&&typeof track==='string'&&this.hasNativeGainLane(track))this.updateNativeSequence();
  };
  this.effects.onMix=(channel,address)=>{const id=typeof channel==='number'?this.project?.tracks[channel]?.id:channel;if(id)this.overrideAutomation(id,'mixer',address);};this.effects.onParameter=(device,address)=>{for(const l of this.project?.automation??[])if(l.device===device.id&&l.address===address)this.overrideAutomation(l.trackId,l.device,address);};this.project=project;this.timingProject=this.effectiveTiming(project);this.duration=arrangementDuration(this.timingProject);this.events=timeline(this.timingProject);this.stoppedPosition=Math.min(position,this.duration);
  this.soundSet=soundSet;
  try {await this.effects.initialize();for(const track of project.tracks){
   const {directory,code:bundledCode,patch}=assignedPatch(projectId,track.id,soundSet);
   let code=bundledCode;
   if(import.meta.env?.DEV&&directory&&patch?.file&&typeof fetch==='function'){
    try{const res=await fetch(`/patches/${directory}/${patch.file}?t=${Date.now()}`,{cache:'no-store'});if(res.ok)code=await res.text();}catch{}
   }
   let compiled=this.cache.get(code);if(!compiled){compiled=await this.compile(code);this.cache.set(code,compiled);}
   const voice=await this.createVoice(compiled,code,patch?.mix_gain??1,patch?.pan??0);
   // The existing session format stores one voice per track. Audio regions enter the rack directly.
   if(track.kind==='audio')voice.node.disconnect();
   this.voices.push(voice);
  }}
  catch(e){this.releaseVoices();this.effects?.dispose();throw e;}
  this.controls=this.voices[0]?this.describe(this.voices[0].node):[];this.updateMix(project);
 }
 private async createVoice(compiled:Compiled,code:string,trim=1,basePan=0){
  const ctx=this.context!;const generator=new FaustPolyDspGenerator();
  const node=await generator.createNode(ctx,16,'ShallowSynth',compiled.voiceFactory,compiled.mixerModule,compiled.effectFactory);
  if(!node)throw new Error('Unable to create Faust instrument');
  (node as AudioWorkletNode).onprocessorerror=()=>{this.lastError='Faust AudioWorklet stopped unexpectedly. Reload the page to reinitialize audio.';this.stop();};
  const gain=ctx.createGain(),pan=ctx.createStereoPanner(),analyser=ctx.createAnalyser();analyser.fftSize=256;
  // Conservative mix headroom for simultaneous polyphonic tracks.
  gain.gain.value=0;gain.connect(pan).connect(analyser).connect(this.effects!.master!.input);
  const rack=this.effects!.addTrack(pan);const output=ctx.createGain();node.connect(output).connect(rack.input);rack.output.connect(gain);
  return {compiled,code,node,output,gain,pan,analyser,values:{},trim,basePan,rack};
 }
 describe(node:FaustPolyAudioWorkletNode):Control[]{
  return node.getDescriptors().filter(d=>!['freq','gain','gate','key','vel','velocity'].includes(d.address.split('/').at(-1)??''))
   .filter(d=>['hslider','vslider','nentry'].includes(d.type)).map(d=>({address:d.address,label:d.label,min:d.min??0,max:d.max??1,step:d.step??0.01,init:d.init??0}));
 }
 async replaceInstrument(index:number,code:string,values?:Record<string,number>){
  if(!this.context||!this.project)throw new Error('Initialize audio first');
  const previous=this.voices[index];
  if(!previous||this.project.tracks[index]?.kind==='audio')throw Error('Instrument not found');
  const originalNode=previous.node;
  const compiled=await this.compile(code);
  const node=await new FaustPolyDspGenerator().createNode(this.context,16,'ShallowSynth',compiled.voiceFactory,compiled.mixerModule,compiled.effectFactory);
  if(!node)throw Error('Unable to create Faust instrument');
  (node as AudioWorkletNode).onprocessorerror=()=>{this.lastError='Instrument AudioWorklet stopped';this.stop();};
  if(this.voices[index]!==previous||previous.node!==originalNode){node.destroy();throw Error('Project changed while compiling');}
  const controls=this.describe(node),applied=libraryParameters(controls,values??(this.native?previous.values:{}));
  try{
   for(const [address,value] of Object.entries(applied))node.setParamValue(address,value);
   // Commit the editor's new patch only after both DSP backends accept it.
   if(this.native)await this.native.replace(index,{...nativePreset(this,index),instrument:code,values:applied});
   if(this.voices[index]!==previous||previous.node!==originalNode)throw Error('Project changed while compiling');
  }
  catch(error){node.destroy();throw error;}
  const now=this.context.currentTime,output=this.context.createGain(),oldNode=previous.node,oldOutput=previous.output;
  output.gain.value=0;node.connect(output).connect(previous.rack.input);
  if(this.playing&&!this.native){
   const live=this.live.engaged?this.live.chase(index,this.liveTick(now)):null;
   const chase=live?chaseMidi(live.events,live.phase):chaseMidi(this.events,this.position);
   for(const msg of chase.messages)if(msg.trackIndex===index)node.midiMessage(msg.data,now);
   for(const m of this.scheduledMidi)if(m.track===index&&m.when>=now)node.midiMessage(m.data,m.when);
  }
  previous.compiled=compiled;previous.node=node;previous.output=output;previous.values=applied;previous.code=code;
  output.gain.linearRampToValueAtTime(1,now+.02);oldOutput.gain.cancelScheduledValues(now);oldOutput.gain.setValueAtTime(oldOutput.gain.value,now);oldOutput.gain.linearRampToValueAtTime(0,now+.02);
  window.setTimeout(()=>{oldNode.disconnect();oldNode.destroy();oldOutput.disconnect();},60);

  return controls;
 }
 private requireStopped(){if(!this.effects)throw Error('Click Play to initialize audio first');}
 async addEffect(index:ChannelTarget,kind:EffectKind,code?:string,presetId?:string,values?:Record<string,number>){this.requireStopped();this.nativeStructure();const device=await this.effects!.add(index,kind,code,presetId,values);const tempo=device.controls.find(c=>c.label==='BPM');if(tempo)device.node.setParamValue(tempo.address,this.bpm,this.context!.currentTime);return device;}
 moveEffect(index:ChannelTarget,id:string,direction:number){this.requireStopped();return this.effects!.move(index,id,direction);}
 async removeEffect(index:ChannelTarget,id:string){this.requireStopped();this.nativeStructure();await this.effects!.remove(index,id);}
 async replaceEffect(index:ChannelTarget,id:string,code:string){this.requireStopped();this.nativeStructure();const fx=await this.effects!.replace(index,id,code);return fx;}

 async loadLibraryPatch(target:ChannelTarget,entry:LibraryEntry,replaceEffectId?:string):Promise<string>{
  this.requireStopped();
  const libraryRef={id:entry.id,revision:entry.revision,name:entry.name};
  if(entry.kind==='instrument'){
   if(typeof target!=='number'||this.project?.tracks[target]?.kind==='audio'||replaceEffectId)throw Error('Choose an instrument track');
   await this.replaceInstrument(target,entry.code,entry.values);
   this.voices[target].libraryRef=libraryRef;
   return 'instrument';
  }
  const rack=this.effects!;
  if(replaceEffectId){
   const old=rack.chain(target).effects.find(effect=>effect.id===replaceEffectId);
   if(!old||old.kind!==entry.kind)throw Error('Choose a matching effect to update');
   this.nativeStructure();const effect=await rack.replace(target,replaceEffectId,entry.code,entry.values);
   const tempo=effect.controls.find(c=>c.label==='BPM');
   if(tempo)effect.node.setParamValue(tempo.address,this.bpm,this.context!.currentTime);
   effect.libraryRef=libraryRef;
   return effect.id;
  }
  const effect=await this.addEffect(target,entry.kind,entry.code,undefined,entry.values);
  effect.libraryRef=libraryRef;
  return effect.id;
 }

 setParameter(index:number,path:string,value:number){if(this.project?.tracks[index])this.overrideAutomation(this.project.tracks[index].id,'instrument',path);const v=this.voices[index];if(v){v.node.setParamValue(path,value);v.values[path]=value;this.native?.parameter(index,'instrument',path,value);}}
 updateMix(project:Project){const old=this.project?.tracks,wasSolo=old?.some(t=>t.solo);const solo=project.tracks.some(t=>t.solo);this.project=project;
  project.tracks.forEach((t,i)=>{const voice=this.voices[i];if(!voice||!this.context)return;
   voice.gain.gain.setTargetAtTime(t.mute||(solo&&!t.solo)?0:t.gain*(t.kind==='audio'?1:0.2*voice.trim),this.context.currentTime,0.01);
   voice.pan.pan.setTargetAtTime(Math.max(-1,Math.min(1,t.pan+(t.kind==='audio'?0:voice.basePan))),this.context.currentTime,0.01);
  });
  if(this.native){
   let refreshGain=false;
   project.tracks.forEach((t,i)=>{
    const prev=old?.[i];
    if((prev?.mute!==t.mute||prev?.solo!==t.solo||wasSolo!==solo)&&this.hasNativeGainLane(t.id))refreshGain=true;
    if(prev?.gain!==t.gain||prev?.mute!==t.mute||prev?.solo!==t.solo||wasSolo!==solo)this.native!.mix(i,'gain');
    if(prev?.pan!==t.pan)this.native!.mix(i,'pan');
   });
   if(refreshGain)this.updateNativeSequence();
  }
  for(const entry of [...this.hardwareValues.values()])if(!isTempoTarget(entry.mapping))this.applyHardware(entry.mapping,entry.value);
  if(this.playing)this.scheduleAutomation();
 }
 setTempoProject(project:Project){
  this.clearClicks();
  const next=this.effectiveTiming(project),wasPlaying=this.playing,position=this.project?retimePosition(this.timingProject??this.project,next,this.position):0;
  if(this.native){this.project=project;this.timingProject=next;this.duration=arrangementDuration(next);this.stoppedPosition=Math.min(position,this.duration);this.refreshLoopBounds();
   if(wasPlaying){const preview=this.native;void preview.play(this.stoppedPosition).catch(e=>{if(this.native===preview)this.failNative(e);});}
   else for(const track of [...this.voices.keys(),...busNames])for(const fx of this.effects!.chain(track).effects){const bpm=fx.controls.find(c=>c.label==='BPM');if(bpm)this.native.parameter(track,fx.id,bpm.address,Math.max(bpm.min,Math.min(bpm.max,this.bpm)));}
   return;}
  const liveTick=wasPlaying&&this.context&&this.live.engaged?this.liveTick(this.context.currentTime):null;
  // Flush future MIDI without clearing currently sounding voices or effect tails.
  this.releaseAutomation();if(this.timer)window.clearInterval(this.timer);this.timer=0;
  for(const voice of this.voices){voice.node.stop();voice.node.start();}this.effects?.retime();
  this.scheduledMidi=[];this.arrangementAudio.prepare(next,this.context!);this.project=project;this.timingProject=next;this.duration=arrangementDuration(next);this.events=timeline(next);this.stoppedPosition=Math.min(position,this.duration);this.refreshLoopBounds();
  if(wasPlaying&&this.context&&(this.stoppedPosition<this.duration||liveTick!==null)){
   this.startTime=this.context.currentTime-this.stoppedPosition;this.cycle=0;this.cursor=chaseMidi(this.events,this.stoppedPosition).cursor;
   if(liveTick!==null)this.live.rebase(liveTick,this.liveTick(this.context.currentTime));
   this.tempoCursor=0;this.schedule();this.timer=window.setInterval(()=>this.schedule(),25);
  }else {if(wasPlaying)this.pause();if(this.context)this.effects?.tempo(this.bpm,this.context.currentTime);}
 }

 // Preserve queued audio and the playing clip snapshots across source edits.
 setClipProject(project:Project,reconcileNotes=false){
  const previous=this.events;
  this.project=project;this.timingProject=this.effectiveTiming(project);
  this.events=timeline(this.timingProject);this.duration=arrangementDuration(this.timingProject);
  this.refreshLoopBounds();
  if(this.native){this.updateNativeSequence();return;}
  if(this.playing&&this.context)this.arrangementAudio.prepare(this.timingProject,this.context);
  if(this.playing){
   const elapsed=this.queuedUntil-this.startTime;
   this.cycle=this.cycleAt(elapsed);
   const at=elapsed-this.cycle*this.span;
   const next=chaseMidi(this.events,at+1e-9);
   this.cursor=next.cursor;
   if(reconcileNotes){
    const old=chaseMidi(previous,at+1e-9).messages;
    for(let track=0;track<project.tracks.length;track++){
     const notes=(messages:typeof old)=>messages.filter(m=>m.trackIndex===track&&[8,9].includes(m.data[0]>>4)).map(m=>m.data);
     const before=notes(old),after=notes(next.messages);
     if(JSON.stringify(before)===JSON.stringify(after))continue;
     // Repair notes crossing the end of the already scheduled audio window.
     const send=(data:number[])=>this.arrangementMessage(track,data,this.queuedUntil);
     for(const ch of new Set(before.map(data=>data[0]&15)))send([176+ch,64,0]);
     for(const [status,pitch] of before)if(status>>4===9)send([128+(status&15),pitch,0]);
     for(const m of next.messages)if(m.trackIndex===track)send(m.data);
    }
   }
  }
 }
 readonly live=new LiveClips();
 get sessionEngaged(){return this.native?this.native.sessionEngaged:this.live.engaged;}
 private queuedUntil=0;
 private scheduledMidi:{track:number;data:number[];when:number}[]=[];
 private sendTimed(track:number,data:number[],when:number){
  if(this.project?.tracks[track]?.kind==='audio')return;
  this.voices[track].node.midiMessage(data,when);
  this.scheduledMidi.push({track,data,when});
 }
 private pausedSlots:{track:number;launch:Launch}[]=[];
 currentLaunches(){
  if(!this.playing)return this.pausedSlots;
  if(this.native)return this.native.currentLaunches();
  return this.live.tracks().flatMap(track=>{
   const state=this.liveState(track),launch=state.active??state.pending;
   return launch?[{track,launch}]:[];
  });
 }
 clockTick(seconds:number){
  const p=this.timingProject!;
  if(seconds<=this.duration)return secondsToTick(p,Math.max(0,seconds));
  const last=tempoMap(p).at(-1)!;
  return last.tick+tempoTicks(last,seconds-last.seconds,p.timing.ppqn);
 }
 private liveTick(when:number){
  const elapsed=when-this.startTime,cycle=this.cycleAt(elapsed);
  if(!cycle)return this.clockTick(elapsed);
  return this.clockTick(elapsed-cycle*this.span)+cycle*(this.clockTick(this.loopEnd)-this.clockTick(this.loopStart));
 }
 private liveTime(tick:number){
  const p=this.timingProject!;
  if(!this.loop)return this.startTime+tickToSeconds(p,tick);
  const start=this.clockTick(this.loopStart),length=this.clockTick(this.loopEnd)-start;
  const cycle=length>0?Math.max(0,Math.floor((tick-start)/length)):0;
  return this.startTime+cycle*this.span+tickToSeconds(p,tick-cycle*length);
 }
 liveState(track:number){if(this.native)return this.native.liveState(track);return this.live.state(track,this.live.engaged&&this.context&&this.playing?this.liveTick(this.context.currentTime):0);}
 async launchSlots(slots:{track:number;launch:Launch}[]){
  if(!slots.length||!this.context||!this.timingProject)return;
  if(!this.playing){
   const tracks=new Set(slots.map(s=>s.track));
   await this.play({slots:[...this.pausedSlots.filter(s=>!tracks.has(s.track)),...slots]});return;
  }
  if(this.native){
   const pos=this.native.position,local=this.clockTick(pos),bar=musicalPosition(this.timingProject,local).bar;
   const target=Math.min(tickToSeconds(this.timingProject,barRange(this.timingProject,bar+1).startTick),this.loop?this.loopEnd:Infinity);
   await this.native.launch(slots,this.native.sessionPosition+Math.max(0,target-pos),this.clockTick(target));return;
  }
  const when=Math.max(this.context.currentTime,this.startTime+this.stoppedPosition);
  const absolute=this.liveTick(when),elapsed=when-this.startTime;
  const local=this.clockTick(this.loop?this.songTime(elapsed):elapsed);
  const bar=musicalPosition(this.timingProject,local).bar;
  const next=barRange(this.timingProject,bar+1).startTick;
  const target=Math.min(next,this.loop?this.clockTick(this.loopEnd):Infinity)+(absolute-local);
  for(const s of slots)this.live.queue(s.track,s.launch,target);
  // A launch can arrive after the scheduler has already posted the next bar.
  // Replace only the affected voices' future MIDI, preserving the rest of this bar.
  const boundary=this.liveTime(target);
  if(boundary<=this.queuedUntil){
   const tracks=new Set(slots.map(s=>s.track));
   const retained=this.scheduledMidi.filter(m=>tracks.has(m.track)&&m.when>this.context!.currentTime&&m.when<boundary-1e-8);
   this.scheduledMidi=this.scheduledMidi.filter(m=>!tracks.has(m.track));
   for(const track of tracks){this.voices[track].node.stop();this.voices[track].node.start();}
   for(const m of retained)this.sendTimed(m.track,m.data,m.when);
   if(!Number.isFinite(this.live.through))this.live.through=target;
   const end=this.liveTick(this.queuedUntil);
   if(this.live.through>=end)this.scheduleLive(this.queuedUntil,{from:target,tracks});
   else this.scheduleLive(this.queuedUntil);
  }
 }
 backToArrangement(){
  if(this.native){this.native.backToArrangement();return;}
  if(!this.context||!this.live.engaged)return;
  const tick=this.liveTick(Math.max(this.context.currentTime+.005,this.queuedUntil+.00001));
  for(const track of this.live.tracks())this.live.queue(track,null,tick);
 }
 private arrangementMessage(track:number,data:number[],when:number){
  if(this.monitoredTracks.has(track))return;
  if(!this.live.engaged||!this.live.owns(track,this.liveTick(when)))this.sendTimed(track,data,when);
 }
 private scheduleLive(horizon:number,repair?:{from:number;tracks:Set<number>}){
  if(!this.live.engaged||!this.context)return;
  const now=this.liveTick(this.context.currentTime),to=this.liveTick(horizon);
  const send=(track:number,data:number[],tick:number)=>this.sendTimed(track,data,this.liveTime(tick));
  this.live.render(repair?.from??(Number.isFinite(this.live.through)?this.live.through:now),to,send,(track,tick,old,next)=>{
   const time=this.liveTime(tick),pos=this.songTime(time-this.startTime);
   const chased=(!old||!next)?chaseMidi(this.events,pos).messages.filter(m=>m.trackIndex===track):[];
   const pitches=new Set<number>(),channels=new Set<number>([this.project!.tracks[track].midi_channel-1]);
   if(old?.clip){
    for(const e of old.clip.events){
     const ch=((e.status??0)%16+old.channel-old.clip.channel+16)%16;
     channels.add(ch);if((e.status!>>4)===9&&e.data[1]>0)pitches.add(ch*128+e.data[0]);
    }
   }else for(const m of chased){channels.add(m.data[0]&15);if(m.data[0]>>4===9)pitches.add((m.data[0]&15)*128+m.data[1]);}
   for(const ch of channels)send(track,[176+ch,64,0],tick);
   for(const key of pitches)send(track,[128+(key>>7),key%128,0],tick);
   for(const ch of channels){send(track,[176+ch,121,0],tick);send(track,[224+ch,0,64],tick);}
   if(!next&&pos<this.duration)for(const m of chased)send(track,m.data,tick);
  },repair?.tracks);
  this.live.prune(now);
 }
 loopRange:{start:number;end:number}|null=null;
 private loopStart=0;
 private loopEnd=0;
 private get span(){return this.loop?this.loopEnd-this.loopStart:this.duration;}
 private cycleAt(elapsed:number){return this.loop&&this.span>0?Math.max(0,Math.floor((elapsed-this.loopStart)/this.span)):0;}
 private songTime(elapsed:number){return Math.min(this.duration,elapsed-this.cycleAt(elapsed)*this.span);}
 private refreshLoopBounds(){
  const p=this.timingProject??this.project,r=this.loopRange;
  this.loopStart=p&&r?tickToSeconds(p,r.start):0;
  this.loopEnd=p&&r?Math.min(this.duration,tickToSeconds(p,r.end)):this.duration;
  if(this.loopStart>=this.loopEnd){this.loopStart=0;this.loopEnd=this.duration;}
 }
 configureLoop(enabled:boolean,range=this.loopRange){
  if(this.native){this.loop=enabled;this.loopRange=range;this.refreshLoopBounds();this.native.configureLoop(enabled,{start:this.loopStart,end:this.loopEnd});return;}
  if(!enabled&&!this.loop){
   this.loopRange=range;this.refreshLoopBounds();
   return;
  }
  const position=this.position,playing=this.playing;
  if(playing)this.pause();
  this.loop=enabled;this.loopRange=range;this.refreshLoopBounds();this.stoppedPosition=position;
  if(playing)this.beginPlayback(position,.05,this.pausedSlots);
 }
 async play({resume=false,slots=[],lead=.05}:{lead?:number;resume?:boolean;slots?:{track:number;launch:Launch}[]}={}){if(this.performanceDsp!==null)throw Error('Leave Performance mode to play the timeline.');if(!this.context||!this.voices.length||this.playing||this.native?.outputPending)return;
  const request=++this.playRequest;await this.resumeAudio();if(request!==this.playRequest)return;
  this.refreshLoopBounds();
  const position=this.stoppedPosition>=this.duration?0:this.stoppedPosition;
  const outsideSelection=this.stoppedPosition<this.loopStart||this.stoppedPosition>=this.loopEnd;
  const offset=this.loop&&!resume&&this.loopRange&&outsideSelection?this.loopStart:position;
  if(this.native){
   const preview=this.native;
   preview.configureLoop(this.loop,{start:this.loopStart,end:this.loopEnd});
   try{await preview.play(offset,slots.length?slots:this.pausedSlots);}catch(e){if(this.native===preview)this.failNative(e);throw e;}
   if(this.native===preview&&request===this.playRequest)this.playing=true;
   return;
  }
  this.beginPlayback(offset,lead,slots.length?slots:this.pausedSlots);
 }
 seek(seconds:number,duration=this.duration){
  if(!Number.isFinite(seconds)||!Number.isFinite(duration))throw Error('Invalid playback position');
  const offset=Math.max(0,Math.min(seconds,Math.max(0,duration))),wasPlaying=this.playing;
  if(this.native){this.stoppedPosition=offset;if(this.playing)this.native.seek(offset);return;}
  this.pause();this.stoppedPosition=offset;
  if(wasPlaying&&offset<this.duration)this.beginPlayback(offset,.05,this.pausedSlots);
 }
 private beginPlayback(offset:number,lead=.05,slots:{track:number;launch:Launch}[]=[]){
  if(!this.context||!this.project||!this.voices.length||this.duration<=0)return;
  this.stop(false);this.refreshLoopBounds();
  this.arrangementAudio.prepare(this.timingProject??this.project,this.context);
  if(this.loop&&(offset<this.loopStart||offset>=this.loopEnd))offset=this.loopStart;
  this.stoppedPosition=offset;
  const when=this.context.currentTime+lead;this.startTime=when-offset;this.cycle=0;
  for(const s of slots)this.live.queue(s.track,s.launch,this.clockTick(offset));
  const chase=chaseMidi(this.events,offset);this.cursor=chase.cursor;
  const tempos=tempoMap(this.timingProject??this.project);this.tempoCursor=0;
  while(this.tempoCursor+1<tempos.length&&tempos[this.tempoCursor+1].seconds<=offset)this.tempoCursor++;
  this.effects?.tempo(bpmAtTick(this.timingProject??this.project,secondsToTick(this.timingProject??this.project,offset)),when);this.tempoCursor++;
  for(const message of chase.messages)this.arrangementMessage(message.trackIndex,message.data,when);
  this.playing=true;this.master!.gain.setTargetAtTime(1,when,.005);
  this.schedule();this.timer=window.setInterval(()=>this.schedule(),25);
 }
 metronome=false;
 private clickUntil=0;
 private clicks=new Map<OscillatorNode,number>();
 setMetronome(enabled:boolean){
  this.native?.send({op:'metronome',enabled});this.metronome=enabled;this.clearClicks();
  if(enabled&&!this.native&&this.performanceDsp===true){
   this.dspBeat=Math.ceil(this.performanceBeat*this.quarterClock.denominator/4);
   this.syncPerformanceClock();
  }
 }
 private clearClicks(){for(const click of this.clicks.keys())click.stop();this.clicks.clear();this.clickUntil=0;}
 private clickAt(ctx:AudioContext,when:number,accent:boolean){
     const osc=ctx.createOscillator(),gain=ctx.createGain();
     osc.frequency.value=accent?1500:950;
     gain.gain.setValueAtTime(.12,when);gain.gain.exponentialRampToValueAtTime(.0001,when+.045);
     osc.connect(gain).connect(ctx.destination);this.clicks.set(osc,when);
     osc.onended=()=>{this.clicks.delete(osc);osc.disconnect();gain.disconnect();};
     osc.start(when);osc.stop(when+.05);
 }
 async countIn(bars:number,signal:AbortSignal,display:(label:string)=>void,launchNative?:()=>Promise<void>){
  await this.resumeAudio();
  if(signal.aborted||!this.context||!this.project)return;
  const ctx=this.context,p=this.timingProject??this.project;
  const offset=this.loop&&(this.position<this.loopStart||this.position>=this.loopEnd)?this.loopStart:this.position>=this.duration?0:this.position;
  const tick=secondsToTick(p,offset),meter=musicalPosition(p,tick);
  const interval=60/bpmAtTick(p,tick)*4/meter.denominator,total=bars*meter.numerator,start=ctx.currentTime+.03;
  if(this.native&&launchNative){await this.native.countedPlay(bars,meter.numerator,interval,signal,display,launchNative);return;}
  let next=0;
  await new Promise<void>(resolve=>{
   const done=()=>{clearInterval(timer);signal.removeEventListener('abort',cancel);resolve();};
   const cancel=()=>{this.clearClicks();done();};
   const update=()=>{
    const elapsed=ctx.currentTime-start,beat=Math.max(0,Math.floor(elapsed/interval));
    if(beat>=total){done();return;}
    display('-'+(bars-Math.floor(beat/meter.numerator))+'.'+(1+beat%meter.numerator));
    while(next<total&&next*interval<=elapsed+.15){this.clickAt(ctx,Math.max(ctx.currentTime,start+next*interval),next%meter.numerator===0);next++;}
   };
   const timer=window.setInterval(update,10);signal.addEventListener('abort',cancel,{once:true});update();
  });
 }
 private scheduleClicks(now:number,horizon:number){
  if(!this.metronome||!this.context||!this.project||this.span<=0)return;
  const p=this.timingProject??this.project,meters=meterMap(p),ctx=this.context;
  const from=Math.max(this.clickUntil,now,this.startTime+this.stoppedPosition);
  this.clickUntil=horizon;
  for(let cycle=this.cycleAt(from-this.startTime);cycle<=this.cycleAt(horizon-this.startTime);cycle++){
   const base=this.startTime+cycle*this.span,start=Math.max(from-base,this.loop?this.loopStart:0),end=Math.min(horizon-base,this.loop?this.loopEnd:this.duration);
   if(start>=end)continue;
   const first=secondsToTick(p,start),last=secondsToTick(p,end);
   for(let i=0;i<meters.length;i++){
    const m=meters[i],limit=Math.min(last,meters[i+1]?.tick??Infinity);
    for(let beat=Math.max(0,Math.ceil((first-m.tick)/m.ticksPerBeat-1e-8));;beat++){
     const tick=m.tick+beat*m.ticksPerBeat;if(tick>limit||tick===meters[i+1]?.tick)break;
     const seconds=tickToSeconds(p,tick);if(seconds>=end-1e-9)break;
     this.clickAt(ctx,Math.max(now,base+seconds),beat%m.numerator===0);
    }
   }
  }
 }
 monitorMidi(track:number,data:number[]){
  if(this.project?.tracks[track]?.kind==='audio')return;
  if(this.performanceDsp===false)return;
  if(this.native){this.native.send({op:'midi',track,status:data[0],data1:data[1],data2:data[2]??0});return;}
  if(!this.context||!this.voices[track])return;
  if(!this.playing)this.master?.gain.setTargetAtTime(1,this.context.currentTime,.005);
  this.voices[track].node.midiMessage(data);
 }
 private schedule(){if(!this.context||!this.playing)return;this.scheduleAutomation(true);
  const now=this.context.currentTime;this.scheduledMidi=this.scheduledMidi.filter(m=>m.when>now);
  const horizon=now+0.25;this.arrangementAudio.schedule(this.context,this.timingProject??this.project!,this.startTime,this.stoppedPosition,this.loop,this.loop?this.loopStart:0,this.loop?this.loopEnd:this.duration,horizon,i=>this.voices[i].rack.input,i=>this.monitoredTracks.has(i));this.scheduleClicks(now,horizon);this.queuedUntil=horizon;this.scheduleLive(horizon);
  for(let when=this.context.currentTime;when<=horizon;when+=.025){const elapsed=Math.max(0,when-this.startTime),seconds=this.songTime(elapsed),p=this.timingProject??this.project!;this.effects?.tempo(bpmAtTick(p,secondsToTick(p,seconds)),when);}
  while(this.playing){
   if(this.cursor>=this.events.length||(this.loop&&this.events[this.cursor].seconds>=this.loopEnd)){
    if(this.loop&&horizon>=this.startTime+this.cycle*this.span+this.loopEnd){const boundary=this.startTime+this.cycle*this.span+this.loopEnd;
      // Faust treats CC 120/123 as panic and cancels future queued notes,
      // including the next cycle. Release held notes without flushing that queue.
      this.voices.forEach((v,i)=>{const ch=this.project!.tracks[i].midi_channel-1;this.arrangementMessage(i,[0xB0|ch,64,0],boundary);});
      for(const message of chaseMidi(this.events,this.loopEnd).messages){
       if((message.data[0]>>4)===9)this.arrangementMessage(message.trackIndex,[0x80|(message.data[0]&15),message.data[1],0],boundary);
      }
      const head=chaseMidi(this.events,this.loopStart);
      this.voices.forEach((v,i)=>{const ch=this.project!.tracks[i].midi_channel-1;this.arrangementMessage(i,[0xb0|ch,121,0],boundary);this.arrangementMessage(i,[0xe0|ch,0,64],boundary);});
      for(const m of head.messages)this.arrangementMessage(m.trackIndex,m.data,boundary);
      this.cycle++;this.cursor=head.cursor;continue;}
    else {if(!this.loop&&this.context.currentTime>=this.startTime+this.duration&&!this.live.engaged)this.pause();break;}
   }
   const event=this.events[this.cursor];if(!event)break;
   const when=this.startTime+this.cycle*this.span+event.seconds;if(when>horizon)break;
   // Program changes are retained in the project; this prototype uses one editable patch per track.
   const kind=(event.status??0)>>4;
   if([8,9,11,14].includes(kind))this.arrangementMessage(event.trackIndex,[event.status!,...event.data],when);
   this.cursor++;
  }
 }
 pause(){const slots=this.currentLaunches();this.stop(false);this.pausedSlots=slots;}
 stop(reset=true){
  this.arrangementAudio.stop();
  if(this.native){this.stoppedPosition=reset?0:this.position;this.native.stop(this.stoppedPosition);this.pausedSlots=[];this.playing=false;this.playRequest++;return;}
  this.clearClicks();
  this.live.clear();this.scheduledMidi=[];this.pausedSlots=[];this.queuedUntil=0;
  this.releaseAutomation();
  const position=this.position;this.playRequest++;window.clearInterval(this.timer);this.playing=false;this.stoppedPosition=reset?0:position;this.cursor=0;this.cycle=0;
  for(let i=0;i<this.voices.length;i++){
   const v=this.voices[i],channel=(this.project?.tracks[i].midi_channel??1)-1;
   // stop flushes Faust's timestamped MIDI queue; allNotesOff alone does not.
   v.node.stop();v.node.allNotesOff(true);v.node.instanceClear();
   v.node.midiMessage([0xB0|channel,121,0]);v.node.midiMessage([0xB0|channel,64,0]);v.node.midiMessage([0xE0|channel,0,64]);
   for(const [address,value] of Object.entries(v.values))v.node.setParamValue(address,value);
   v.node.start();
  }
  this.effects?.reset();for(const entry of [...this.hardwareValues.values()])if(!isTempoTarget(entry.mapping))this.applyHardware(entry.mapping,entry.value);const keepLiveAudio=this.trackMonitorSpecs.some(s=>s.monitor&&s.kind==='audio');if(this.master&&this.context){this.master.gain.cancelScheduledValues(this.context.currentTime);this.master.gain.setValueAtTime(keepLiveAudio?1:0,this.context.currentTime);}
 }
 get position(){
  if(this.native&&this.playing)return this.native.position;
  if(!this.playing||!this.context)return this.stoppedPosition;
  const elapsed=Math.max(this.stoppedPosition,this.context.currentTime-this.startTime);
  return this.songTime(elapsed);
 }
 level(index:number){const v=this.voices[index];if(!v)return 0;const data=new Float32Array(256);v.analyser.getFloatTimeDomainData(data);return Math.sqrt(data.reduce((s,x)=>s+x*x,0)/data.length);}
 private releaseVoices(){for(const v of this.voices){v.node.disconnect();v.node.destroy();v.output.disconnect();v.gain.disconnect();v.pan.disconnect();v.analyser.disconnect();}this.voices=[];}
 async dispose(){this.releaseWebMic(true);window.clearInterval(this.dspClock);window.clearTimeout(this.dspFade);await this.leaveNative();for(const key of this.hardwareValues.keys())this.releaseHardware(key);this.stop(true);this.releaseVoices();this.effects?.dispose();this.effects=null;this.master?.disconnect();this.worker?.terminate();this.worker=null;await this.context?.close();this.context=null;}
}
