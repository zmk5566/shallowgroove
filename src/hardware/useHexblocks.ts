import {useEffect,useEffectEvent,useRef,useState} from 'react';
import type {MusicCommand} from '../assistant/contracts';
export interface HardwareChannelDescriptor {id:number;label:string;min?:number;max?:number;kind?:string;unit?:string;context?:string;midiPitch?:number;derived?:boolean}
export interface HardwareSourceInfo {id:string;kind:string;label:string;address?:string;connected:boolean;moduleCount:number}
export interface HardwareModule {uid:string;name?:string;parent?:string|null;face?:number;hub?:boolean;remote?:boolean;descriptor?:{name?:string;nm?:string;channels?:HardwareChannelDescriptor[];[key:string]:unknown};channels:Record<string,{value:number;at:number}>}
export interface Connector {id:string;label:string;connected:boolean;transport:{connected:boolean;kind?:string;label?:string;sources?:HardwareSourceInfo[]};modules:HardwareModule[]}
// isolation-v2 PCB channels ordered clockwise from the top, outer then inner.
const spiralChannels=[61,63,65,66,68,70,49,51,53,54,56,58,60,62,64,67,69,71,48,50,52,55,57,59];
export function restoreHex25Pitches(module:HardwareModule){
 const d=module.descriptor;
 if(!d||!Array.isArray(d.caps)||!d.caps.some(cap=>cap?.t==='sensor'&&cap.m==='touch_raw36'))return;
 for(const ch of d.channels??[]){
  const i=spiralChannels.indexOf(ch.id);
  if(i>=0&&ch.midiPitch===undefined)ch.midiPitch=(i<12?60:72)+(18-i%12)%12;
 }
}
const padUpdates=new EventTarget();
export function watchHex25(id:string,refresh:()=>void){
 padUpdates.addEventListener(id,refresh);
 return ()=>padUpdates.removeEventListener(id,refresh);
}
export function useHexblocks(onControl:(command:MusicCommand)=>Promise<unknown>,onSensor?:(at:number)=>void,onKey?:(id:string,data:number[])=>void){
 const [view,setView]=useState<{connected:boolean;active:boolean;connectors:Connector[];error:string}>({connected:false,active:false,connectors:[],error:''});
 const [config,setConfig]=useState<{token:string;path:string;network:boolean}|null>(null);
 const live=useRef(view),socket=useRef<WebSocket|null>(null);const control=useEffectEvent(onControl);const sensor=useEffectEvent((at:number)=>onSensor?.(at));
 const keyEvent=useEffectEvent((id:string,data:number[])=>onKey?.(id,data));
 useEffect(()=>{let cancelled=false,timer:ReturnType<typeof setTimeout>;const held=new Map<string,Set<number>>(), subscribed=new Set<string>();
 const syncKeys=()=>{
  const seen=new Set<string>();
  for(const c of live.current.active?live.current.connectors:[])for(const m of c.transport.connected?c.modules:[]){
   const pads=m.descriptor?.channels?.filter(p=>p.midiPitch!==undefined);
   if(!pads?.length)continue;
   const id=hexMidiId(c.id,m.uid);seen.add(id);
   if(!subscribed.has(id)&&socket.current?.readyState===WebSocket.OPEN){
    subscribed.add(id);
    for(const channel of [43,72,...pads.map(p=>p.id)])socket.current.send(JSON.stringify({type:'subscribe',connectorId:c.id,uid:m.uid,channel}));
   }
   const before=held.get(id)??new Set<number>(), next=new Set(pads.filter(p=>m.channels[43]?.value!==0&&m.channels[p.id]?.value===1).map(p=>p.midiPitch!));
   held.set(id,next);
   for(const pitch of before)if(!next.has(pitch))keyEvent(id,[128,pitch,0]);
   for(const pitch of next)if(!before.has(pitch))keyEvent(id,[144,pitch,100]);
  }
  for(const [id,notes] of held)if(!seen.has(id)){
   for(const pitch of notes)keyEvent(id,[128,pitch,0]);
   held.delete(id);subscribed.delete(id);
  }
 };
 const connect=async()=>{try{
  const r=await fetch('/api/hexblocks/config');if(!r.ok)throw Error('Hexblocks service unavailable');const conf=await r.json();if(cancelled)return;setConfig(conf);
  const ws=new WebSocket(`${location.protocol==='https:'?'wss:':'ws:'}//${location.host}${conf.path}`);socket.current=ws;
  ws.onopen=()=>ws.send(JSON.stringify({type:'auth',role:'audio',token:conf.token}));
  ws.onmessage=async event=>{try{const m=JSON.parse(event.data);
   if(m.type==='welcome')live.current={...live.current,connected:true,error:''};
   if(m.type==='ownership')live.current={...live.current,active:m.active};
   if(m.type==='snapshot'){
    for(const connector of m.connectors)for(const module of connector.modules)restoreHex25Pitches(module);
    live.current={...live.current,connectors:m.connectors};
   }
   if(m.type==='sensor'){const mod=live.current.connectors.find(c=>c.id===m.connectorId)?.modules.find(d=>d.uid===m.uid);if(mod){mod.channels[m.channel]={value:m.value,at:m.at};live.current={...live.current};if((m.channel===43||spiralChannels.includes(m.channel)||m.channel===72)&&mod.descriptor?.channels?.some(ch=>ch.midiPitch!==undefined))padUpdates.dispatchEvent(new Event(hexMidiId(m.connectorId,mod.uid)));sensor(m.at-performance.timeOrigin);}}
   if(['ownership','snapshot','sensor'].includes(m.type))syncKeys();
   if(m.type==='error')live.current={...live.current,error:m.message};
   if(m.type==='control'){let result,error;try{if(!live.current.active)throw Error('Audio session is not active');result=await control(m.command);}catch(e){error=String(e);}if(ws.readyState===WebSocket.OPEN)ws.send(JSON.stringify({type:'result',id:m.id,result,error}));}
  }catch(e){live.current={...live.current,error:String(e)};}};
  ws.onclose=()=>{live.current={connected:false,active:false,connectors:[],error:'Disconnected; reconnecting…'};syncKeys();if(!cancelled)timer=setTimeout(connect,1500);};ws.onerror=()=>ws.close();
 }catch(e){live.current={connected:false,active:false,connectors:[],error:String(e)};if(!cancelled)timer=setTimeout(connect,2000);}};void connect();const render=setInterval(()=>setView(live.current),100);return()=>{cancelled=true;clearTimeout(timer);clearInterval(render);socket.current?.close();};},[]);
 const send=(message:unknown)=>{if(socket.current?.readyState===WebSocket.OPEN)socket.current.send(JSON.stringify(message));};
 return {...view,config,live,send,claim:()=>send({type:'claim'}),subscribe:(connectorId:string,uid:string,channel:number)=>send({type:'subscribe',connectorId,uid,channel})};
}

export const hexMidiId=(connector:string,uid:string)=>`hex25:${connector}:${uid}`;
