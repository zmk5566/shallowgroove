import {isLooperNode,oscSignalKey,isPerformanceUnitSource,retriggerDivisions,type PerformanceGraph,type PerformanceNode} from '../model/performance.ts';
import type {TrackInput} from '../model/track-input.ts';
const syncBeats=retriggerDivisions.map(option=>option.beats).sort((a,b)=>a-b);
const clamp=(n:number,lo:number,hi:number)=>Math.max(lo,Math.min(hi,n));
type Output={track:number;channel:number;looper?:string;keyboard?:string;inputChannel?:number;transpose?:number};
const sameSink=(a:Output,b:Output)=>a.track===b.track&&a.looper===b.looper&&a.keyboard===b.keyboard;
type Track={id:string;midi_channel:number;kind?:'audio'|'synth';monitor?:boolean;input?:TrackInput};
type StreamRoute={kind:'ai'|'keyboard'|'device';source:string;output:Output};
type Held={routeId?:string;output:Output;notes:Set<number>;pedal:boolean};
type Voice={nodeId:string;pitch:number;velocity:number;lengthMs:number;trigger?:string;oscKey?:string;risingId?:string;gate?:string;output:Output};
type Pulse={interval:number;next:number};
export class PerformanceMidi {
 private streams=new Map<string,StreamRoute>();
 private keyboardFeedback?: (id:string,data:number[])=>void;
 private listen:((id:string,data:number[])=>void)|undefined;
 private held=new Map<string,Held>();
 private inputs=new Map<string,Map<number,Output>>();
 private pulses=new Map<string,Pulse>();
 private voices=new Map<string,Voice>();
 private ends=new Map<string,number>();
 readonly readings:Record<string,number>=Object.create(null);
 readonly intervals:Record<string,number>=Object.create(null);
 readonly pitches:Record<string,number>=Object.create(null);
 private timer:ReturnType<typeof setTimeout>|undefined;
 private deadline=Infinity;
 private send:(track:number,data:number[])=>void;
 private now:()=>number;
 private clockPorts:{input:'reset'|'tap';fire?:(at:number)=>void;binding?:string;held?:boolean;event?:string;osc?:string}[];
 constructor(send:(track:number,data:number[])=>void,now=()=>performance.now(),listen?:(id:string,data:number[])=>void,onReset?:()=>void,onTap?:(at:number)=>void,keyboardFeedback?:(id:string,data:number[])=>void){
  this.clockPorts=[{input:'reset',fire:onReset},{input:'tap',fire:onTap}];
  this.send=send;this.now=now;this.listen=listen;this.keyboardFeedback=keyboardFeedback;
 }
 private dispatch(output:Output,data:number[]){
  if(output.keyboard){
   this.keyboardFeedback?.(output.keyboard,data);
   this.emitStream('keyboard',output.keyboard,data,true);
  }else if(output.looper)this.listen?.(output.looper,data);
  else this.send(output.track,data);
 }
 generatedMidi(source:string,data:number[]){this.emitStream('ai',source,data);}
 keyboardMidi(id:string,data:number[]){this.emitStream('keyboard',id,data);}
 inputKeyboardDevice(deviceId:string,data:number[]){this.emitStream('device',deviceId,data);}
 private emitStream(kind:StreamRoute['kind'],source:string,data:number[],through=false){
  if(data.length<2||data[0]<128||data[0]>=240)return;
  for(const [id,route] of this.streams){
   if(route.kind!==kind||route.source!==source)continue;
   const owner=JSON.stringify(['stream',id,through,data[0]&15]);
   if(data[0]>>4===11&&(data[1]===120||data[1]===123))this.release(owner);
   else this.deliver(owner,route.output,data,id);
  }
 }
 private deliver(owner:string,output:Output,data:number[],routeId?:string){
  const [status,a,b]=data,kind=status>>4;
  let h=this.held.get(owner);
  const on=kind===9&&b>0,off=kind===8||(kind===9&&b===0),pedal=kind===11&&a===64;
  if(on||(pedal&&b>=64)){
   if(!h){h={routeId,output,notes:new Set(),pedal:false};this.held.set(owner,h);}
   if(on){
    const already=[...this.held.values()].some(other=>other!==h&&sameSink(other.output,output)&&other.notes.has(a));
    if(h.notes.has(a)&&!already)this.dispatch(output,[128|output.channel,a,0]);
    h.notes.add(a);if(already)return;
   }else h.pedal=true;
  }else if(off||pedal){
   if(!h)return;
   if(off&&!h.notes.delete(a))return;
   if(pedal)h.pedal=false;
   if(!h.notes.size&&!h.pedal)this.held.delete(owner);
   if([...this.held.values()].some(other=>sameSink(other.output,output)&&(off?other.notes.has(a):other.pedal)))return;
  }
  this.dispatch(output,[(status&240)|output.channel,...data.slice(1)]);
 }
 private release(owner:string){
  const held=this.held.get(owner);if(!held)return;
  for(const note of [...held.notes])this.deliver(owner,held.output,[128,note,0]);
  if(held.pedal)this.deliver(owner,held.output,[176,64,0]);
 }
 input(deviceId:string,data:number[]){
  if(data.length<2||data[0]<128||data[0]>=240)return;
  const kind=data[0]>>4,ch=data[0]&15;
  for(const output of this.inputs.get(deviceId)?.values()??[]){
   if(output.inputChannel&&ch+1!==output.inputChannel)continue;
   const owner=JSON.stringify(['input',deviceId,output.track,ch]);
   if(kind===11&&[120,123].includes(data[1])){this.release(owner);continue;}
   const routed=(output.transpose&&(kind===8||kind===9))?[data[0],clamp(data[1]+output.transpose,0,127),...data.slice(2)]:data;
   this.deliver(owner,output,routed);
  }
 }
 disconnect(deviceId:string){
  for(const track of this.inputs.get(deviceId)?.keys()??[])this.releaseInput(deviceId,track);
  this.inputs.delete(deviceId);
  for(const [id,route] of this.streams)if(route.kind==='device'&&route.source===deviceId)this.releaseStream(id);
 }
 private releaseStream(id:string){
  for(const [owner,held] of this.held)if(held.routeId===id)this.release(owner);
 }
 private releaseInput(id:string,track:number){
  for(let ch=0;ch<16;ch++)this.release(JSON.stringify(['input',id,track,ch]));
 }
 sync(graph:PerformanceGraph|undefined,tracks:Track[],values:Record<string,number>,bpm:number,webDevices:string[],armed:number,eventAt?:number){
  const nodes=new Map(graph?.nodes.map(n=>[n.id,n])),routes=graph?.routes??[];
  const inputs=new Map<string,Map<number,Output>>(),nativeRoutes=new Map<string,{deviceId:string;track:number}>();
  const streams=new Map<string,StreamRoute>();
  const voices=new Map<string,Voice>(),pulses=new Map<string,Pulse>();
  const now=this.now(),web=new Set(webDevices);
  const inputsOf=new Map(routes.filter(r=>r.input!=='midi').map(r=>[JSON.stringify([r.target,r.input]),r]));
  function addInput(id:string,track:number,inputChannel?:number,transpose?:number){
   let targets=inputs.get(id);if(!targets){targets=new Map();inputs.set(id,targets);}
   targets.set(track,{track,channel:tracks[track].midi_channel-1,inputChannel,transpose});
  }
  const routeTrackMidi=(trackIndex:number)=>{
   const t=tracks[trackIndex];
   if(!t||t.kind==='audio'||t.input?.kind==='osc')return;
   const deviceFilter=t.input?.kind==='midi'?t.input.deviceId:undefined;
   const inputChannel=t.input?.kind==='midi'?t.input.channel:undefined;
   const transpose=t.input?.kind==='midi'?t.input.transpose:undefined;
   for(const id of web){
    if(deviceFilter&&deviceFilter!==id)continue;
    addInput(id,trackIndex,inputChannel,transpose);
   }
  };
  if(tracks[armed])routeTrackMidi(armed);
  if(!graph){
   for(let i=0;i<tracks.length;i++)if(tracks[i].monitor)routeTrackMidi(i);
  }
  const readings=this.readings;
  for(const id of Object.keys(readings))delete readings[id];
  function control(target:string,input:string,fallback:number,normalized:(n:number)=>number,inUnits:(n:number)=>number,disconnect?:number){
   const route=inputsOf.get(JSON.stringify([target,input]));
   if(!route)return fallback;
   const sample=values[route.source];
   const value=Number.isFinite(sample)
    ? isPerformanceUnitSource(nodes.get(route.source))?inUnits(sample):normalized(clamp(sample,0,1))
    : disconnect;
   if(value!==undefined)readings[route.id]=value;
   return value;
  }
  const timeScale=(n:number)=>10+1990*n;
  const milliseconds=(n:number)=>Math.max(1,n);
  function intervalValue(clock:Extract<PerformanceNode,{kind:'retrigger'}>){
   if(clock.timing==='free')return control(clock.id,'interval',clock.intervalMs??250,timeScale,milliseconds);
   return control(clock.id,'interval',clock.division,
    n=>syncBeats[Math.round(n*(syncBeats.length-1))],
    n=>syncBeats.reduce((best,b)=>Math.abs(b-n)<Math.abs(best-n)?b:best));
  }
  for(const id of Object.keys(this.intervals))delete this.intervals[id];
  for(const id of Object.keys(this.pitches))delete this.pitches[id];
  const activeClocks=new Set<string>(),notes=new Map<string,{pitch:number;velocity:number;lengthMs:number}>();
  const gate=(n:number)=>Number(n>=.5);
  for(const node of nodes.values()){
   if(node.kind==='retrigger'){
    if(control(node.id,'enabled',Number(node.enabled),gate,gate,Number(node.enabled)))activeClocks.add(node.id);
    const value=intervalValue(node);
    if(value!==undefined)this.intervals[node.id]=value;
   }
   if(node.kind!=='note')continue;
   const low=node.pitchMin??0,high=node.pitchMax??127;
   const pitch=control(node.id,'pitch',node.pitch,n=>Math.round(low+(high-low)*n),n=>clamp(Math.round(n),0,127));
   const velocity=control(node.id,'velocity',node.velocity,n=>Math.round(1+126*n),n=>clamp(Math.round(n),1,127));
   const lengthMs=inputsOf.has(JSON.stringify([node.id,'gate']))?node.lengthMs:control(node.id,'lengthMs',node.lengthMs,timeScale,milliseconds);
   if(pitch!==undefined)this.pitches[node.id]=pitch;
   if(pitch!==undefined&&velocity!==undefined&&lengthMs!==undefined)notes.set(node.id,{pitch,velocity,lengthMs});
  }
  const schedulePulse=(trigger:Extract<PerformanceNode,{kind:'retrigger'}>)=>{
   if(!activeClocks.has(trigger.id))return false;
   const units=this.intervals[trigger.id];
   const interval=trigger.timing==='free'?units:Math.max(1,60000*units/bpm);
   if(!(interval>0&&Number.isFinite(interval)))return false;
   const old=this.pulses.get(trigger.id);
   const next=old?(old.interval===interval?old.next:now+Math.max(0,(old.next-now)/old.interval)*interval):now;
   pulses.set(trigger.id,{interval,next});return true;
  };
  for(const port of this.clockPorts){
   const route=routes.find(r=>r.input===port.input&&nodes.get(r.target)?.kind==='clock');
   const source=route&&nodes.get(route.source);
   port.event=undefined;port.osc=undefined;
   if(source?.kind==='retrigger'){if(schedulePulse(source))port.event=source.id;}
   else if(source?.kind==='threshold')port.event=source.id;
   else if(source?.kind==='osc-input'&&source.output==='trigger')port.osc=oscSignalKey(source.endpointId,source.address);
   const binding=route&&JSON.stringify([route.id,route.source,route.target]);
   const held=!!source&&values[source.id]>=.5;
   const pressed=binding&&binding===port.binding&&!port.event&&!port.osc&&source?.kind!=='retrigger'&&held&&!port.held;
   port.binding=binding;port.held=held;
   if(pressed)port.fire?.(eventAt??now);
  }
  for(const route of routes){
   if(route.input!=='midi')continue;
   const source=nodes.get(route.source),dest=nodes.get(route.target);
   if(!dest)continue;
   let output:Output;
   if(dest.kind==='keyboard')output={track:-1,channel:0,keyboard:dest.id};
   else if(isLooperNode(dest))output={track:-1,channel:0,looper:dest.id};
   else{
    const track=tracks.findIndex(t=>t.id===dest.trackId);
    if(dest.device!=='instrument'||track<0)continue;
    output={track,channel:tracks[track].midi_channel-1};
   }
   if(isLooperNode(source)||source?.kind==='keyboard'){
    streams.set(route.id,{kind:isLooperNode(source)?'ai':'keyboard',source:source.id,output});continue;
   }
   if(source?.kind==='midi-input'){
    const deviceId=source.midiDeviceId,track=output.track;
    if(output.keyboard){streams.set(route.id,{kind:'device',source:deviceId,output});continue;}
    if(output.looper)continue; // Physical inputs reach the looper once per device, independent of monitor routes.
    nativeRoutes.set(JSON.stringify([deviceId,track]),{deviceId,track});
    if(web.has(deviceId))addInput(deviceId,track);
   }else if(source?.kind==='note'){
    const note=notes.get(source.id);if(!note)continue;
    const gateRoute=inputsOf.get(JSON.stringify([source.id,'gate']));
    if(gateRoute){
     const open=Number(values[gateRoute.source]>0);
     readings[gateRoute.id]=open;
     if(!open)continue;
    }
    const triggerRoute=inputsOf.get(JSON.stringify([source.id,'trigger']));
    const trigger=triggerRoute&&nodes.get(triggerRoute.source);
    const oscKey=trigger?.kind==='osc-input'?oscSignalKey(trigger.endpointId,trigger.address):undefined;
    if(triggerRoute&&oscKey===undefined&&trigger?.kind!=='threshold'){
     if(trigger?.kind!=='retrigger'||!schedulePulse(trigger))continue;
    }
    voices.set(route.id,{nodeId:source.id,...note,trigger:triggerRoute?.source,gate:gateRoute?.source,risingId:trigger?.kind==='threshold'?trigger.id:undefined,oscKey,output});
   }
  }
  for(const [id,targets] of this.inputs){
   for(const [track,target] of targets){
    const next=inputs.get(id)?.get(track);
    if(!next||next.channel!==target.channel||next.inputChannel!==target.inputChannel||next.transpose!==target.transpose)this.releaseInput(id,track);
   }
  }
  for(const [id,v] of this.voices){
   const next=voices.get(id);
   if(!next||next.nodeId!==v.nodeId||next.risingId!==v.risingId||next.gate!==v.gate||next.trigger!==v.trigger||next.oscKey!==v.oscKey||!sameSink(next.output,v.output)||next.output.channel!==v.output.channel){
    this.release('note:'+id);this.ends.delete(id);
   }
  }
  for(const [id,old] of this.streams){
   const next=streams.get(id);
   if(!next||next.kind!==old.kind||next.source!==old.source||!sameSink(next.output,old.output)||next.output.channel!==old.output.channel)this.releaseStream(id);
  }
  this.streams=streams;
  for(const [id,v] of voices){
   const source=nodes.get(v.nodeId),owner='note:'+id,held=this.held.get(owner);
   if(v.gate!==undefined&&held&&source?.kind==='note'&&source.followPitchWhileHeld&&!held.notes.has(v.pitch))this.release(owner);
   if(v.gate!==undefined&&!this.held.has('note:'+id))this.deliver('note:'+id,v.output,[144,v.pitch,v.velocity]);
  }
  this.inputs=inputs;this.voices=voices;this.pulses=pulses;
  this.tick();
  return [...nativeRoutes.values()];
 }
 private playVoice(route:string,v:Voice,now:number){
  this.release('note:'+route);this.deliver('note:'+route,v.output,[144,v.pitch,v.velocity]);
  this.ends.set(route,now+v.lengthMs);
 }
 thresholdTrigger(id:string,eventAt=this.now()){
  for(const port of this.clockPorts)if(port.event===id)port.fire?.(eventAt);
  const now=this.now();
  for(const [route,v] of this.voices)if(v.risingId===id)this.playVoice(route,v,now);
  this.tick();
 }
 oscTrigger(address:string,endpointId?:string,eventAt=this.now()){
  const now=this.now(),key=oscSignalKey(endpointId,address);
  for(const port of this.clockPorts)if(port.osc===key)port.fire?.(eventAt);
  for(const [route,v] of this.voices)if(v.oscKey===key)this.playVoice(route,v,now);
  this.tick();
 }
 trigger(noteId:string){
  const now=this.now();
  for(const [route,v] of this.voices)if(v.nodeId===noteId&&v.trigger===undefined&&v.gate===undefined)this.playVoice(route,v,now);
  this.tick();
 }
 tick(){
  const now=this.now();
  for(const [id,end] of this.ends)if(end<=now){this.release('note:'+id);this.ends.delete(id);}
  for(const [id,pulse] of this.pulses)if(pulse.next<=now){
   for(const port of this.clockPorts)if(port.event===id)port.fire?.(now);
   for(const [route,v] of this.voices)if(v.trigger===id)this.playVoice(route,v,now);
   // Preserve pulse phase without queuing a burst after a suspended renderer.
   pulse.next+=(1+Math.floor((now-pulse.next)/pulse.interval))*pulse.interval;
  }
  const next=Math.min(Infinity,...this.ends.values(),...[...this.pulses.values()].map(p=>p.next));
  if(this.deadline===next)return;
  clearTimeout(this.timer);this.deadline=next;
  if(Number.isFinite(next))this.timer=setTimeout(()=>{this.deadline=Infinity;this.tick();},Math.min(2147483647,Math.max(1,next-now)));
 }
 stop(){
  for(const port of this.clockPorts){port.binding=port.event=port.osc=undefined;port.held=false;}
  clearTimeout(this.timer);this.deadline=Infinity;
  for(const owner of this.held.keys())this.release(owner);
  this.streams.clear();this.inputs.clear();this.voices.clear();this.pulses.clear();this.ends.clear();
 }
}
