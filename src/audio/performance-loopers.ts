import {AiLooper} from './ai-looper.ts';
import {isLooperNode,type PerformanceGraph} from '../model/performance.ts';

type Generate=ConstructorParameters<typeof AiLooper>[0];
type State=AiLooper['state'];
type Timing={beat:number;bpm:number;barBeats:number;beatUnit?:number};

export class PerformanceLoopers{
 private nodes=new Map<string,AiLooper>();
 private lastExpression=new Map<string,number>();
 private suspended=false;
 private current:Record<string,State>={};
 private generate:Generate;
 private emit:(id:string,data:number[])=>void;
 constructor(generate:Generate,emit:(id:string,data:number[])=>void){this.generate=generate;this.emit=emit;}
 update(graph:PerformanceGraph|undefined,time:Timing,values:Record<string,number>){
  if(!graph){this.suspend();return;}
  this.suspended=false;
  const live=new Set<string>();
  for(const node of graph?.nodes??[]){
   if(!isLooperNode(node))continue;
   live.add(node.id);
   let runtime=this.nodes.get(node.id);
   if(!runtime){
    runtime=new AiLooper(this.generate,data=>this.emit(node.id,data));
    this.nodes.set(node.id,runtime);
   }
   const turns=node.kind==='ai-call-response'?{humanBars:node.humanBars??1,replyBars:node.replyBars??1,quantize:node.quantize??'1/16'}:{};
   runtime.update({...time,countInBeatUnit:time.beatUnit??1,kind:node.kind,context:node.context,velocityScale:node.velocityScale??1,...turns});
   if(runtime.state.on && runtime.state.status!=='counting'){
    const route=graph?.routes?.find(r=>r.target===node.id&&r.input==='expression');
    const sample=route?values[route.source]:undefined;
    if(sample!==undefined&&Number.isFinite(sample)){
     const cc=Math.round(Math.max(0,Math.min(1,sample))*127);
     if(cc!==this.lastExpression.get(node.id)){runtime.input([176,11,cc],time.beat);this.lastExpression.set(node.id,cc);}
    }else this.lastExpression.delete(node.id);
   }else this.lastExpression.delete(node.id);

  }
  for(const [id,runtime] of this.nodes)if(!live.has(id)){runtime.dispose();this.nodes.delete(id);this.lastExpression.delete(id);}
 }
 resetClock(){for(const runtime of this.nodes.values())runtime.resetClock();this.lastExpression.clear();}
 action(id:string,action:'toggle'|'lock'|'skip'){this.nodes.get(id)?.action(action);}
 input(id:string,data:number[],beat:number){
  const r=this.nodes.get(id);if(r?.state.on)r.input(data,beat);
 }
 deviceInput(graph:PerformanceGraph,deviceId:string,data:number[],beat:number){
  const sources=new Set(graph.nodes.filter(n=>n.kind==='midi-input'&&n.midiDeviceId===deviceId).map(n=>n.id));
  for(const dest of new Set(graph.routes?.filter(r=>r.input==='midi'&&sources.has(r.source)).map(r=>r.target)))this.input(dest,data,beat);
 }
 expression(id:string){const r=this.nodes.get(id);return r?.state.on?r.expression:undefined;}
 snapshot(){
  const next=Object.fromEntries([...this.nodes].map(([id,r])=>[id,r.state]));
  const keys=Object.keys(next);
  if(keys.length!==Object.keys(this.current).length||keys.some(id=>{
   const a=next[id],b=this.current[id];return !b||a.on!==b.on||a.status!==b.status||a.countRemaining!==b.countRemaining||a.preview!==b.preview||a.locked!==b.locked||a.error!==b.error||a.requesting!==b.requesting||a.bufferedBars!==b.bufferedBars;
  }))this.current=next;
  return this.current;
 }
 suspend(){
  if(this.suspended)return;
  this.suspended=true;
  for(const runtime of this.nodes.values())runtime.dispose();
  this.lastExpression.clear();
 }
 dispose(){this.suspend();this.nodes.clear();}
}
