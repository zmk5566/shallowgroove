import {envelopeDefaults,type PerformanceGraph} from '../model/performance.ts';

type Track={id:string};
type RoutePlan={
 config:{enabled:boolean;monitor:boolean;racks:{track:number;device:string}[];dry:boolean;envelope:boolean;centroid:boolean;windowSize:number;attackMs:number;releaseMs:number};
 inputId?:string;envelopeId?:string;centroidId?:string;
};
export function audioInputPlan(graph:PerformanceGraph|undefined,tracks:readonly Track[]):RoutePlan {
 const nodes=graph?.nodes??[],routes=graph?.routes??[];
 const input=nodes.find(n=>n.kind==='audio-input');
 const targets=new Set(routes.filter(r=>r.input==='audio'&&r.source===input?.id).map(r=>r.target));
 const output=nodes.find(n=>n.kind==='audio-output');
 const outputs=new Set(routes.filter(r=>r.input==='audio'&&r.target===output?.id).map(r=>r.source));
 const racks:{track:number;device:string}[]=[];
 for(const node of nodes){
  if(node.kind!=='effect'||!node.device||node.device==='instrument'||!outputs.has(node.id)||!targets.has(node.id))continue;
  const track=tracks.findIndex(t=>t.id===node.trackId);
  if(track>=0)racks.push({track,device:node.device});
 }
 const env=nodes.find(n=>n.kind==='envelope'&&targets.has(n.id));
 const mir=nodes.find(n=>n.kind==='spectral-centroid'&&targets.has(n.id));
 const dry=!!input&&outputs.has(input.id);
 return {config:{enabled:!!input,monitor:dry||racks.length>0,racks,dry,envelope:!!input,centroid:!!mir,
  windowSize:mir?.kind==='spectral-centroid'?mir.windowSize??2048:2048,
  attackMs:env?.kind==='envelope'?env.attackMs??envelopeDefaults.attackMs:envelopeDefaults.attackMs,releaseMs:env?.kind==='envelope'?env.releaseMs??envelopeDefaults.releaseMs:envelopeDefaults.releaseMs},
  inputId:input?.id,envelopeId:env?.id,centroidId:mir?.id};
}

type Request=(message:Record<string,unknown>)=>Promise<Record<string,unknown>>;
export type AnalysisSample={id:string;value:number;position:number;sampleRate:number;time:number};
const idle=audioInputPlan(undefined,[]);

// Serializes capture configuration and taps. A late result from a previous patch
// cannot overwrite the new patch's values or restart capture after deactivation.
export class NativePerformanceInput {
 private wanted=idle;
 private applied:RoutePlan|undefined=idle;
 private pending=false;
 private failed=false;
 private lastError='';
 private graph?:PerformanceGraph;
 private tracks?:readonly Track[];
 private positions=new Map<string,number>();
 private clockOffset?:number;
 private previousHead?:{rate:number;head:number};
 values:Record<string,number>={};
 private readonly request:Request;
 private readonly report:(message:string)=>void;
 constructor(request:Request,report:(message:string)=>void){this.request=request;this.report=report;}
 reset(){
  this.graph=undefined;this.tracks=undefined;this.failed=false;this.lastError='';
  this.applied=undefined;this.wanted=idle;this.clear();
 }
 private clear(){this.values={};this.positions.clear();this.clockOffset=undefined;this.previousHead=undefined;}
 private warn(message:string){
  if(message!==this.lastError){this.lastError=message;if(message)this.report(message);}
 }
 async tick(graph:PerformanceGraph|undefined,tracks:readonly Track[],sample:(item:AnalysisSample)=>void){
  if(graph!==this.graph||tracks!==this.tracks){
   this.graph=graph;this.tracks=tracks;
   const plan=graph?audioInputPlan(graph,tracks):idle;
   if(JSON.stringify(this.wanted)!==JSON.stringify(plan)){
    const cancel=this.pending&&this.wanted.config.enabled&&!plan.config.enabled;
    this.wanted=plan;this.failed=false;this.lastError='';this.clear();
    // Invalidate a pending OS microphone permission request immediately.
    if(cancel){
     try{await this.request({op:'performanceAudio',...plan.config});if(this.wanted===plan)this.applied=plan;}
     catch(error){if(this.wanted===plan)this.warn(String(error));}
     return;
    }
   }
  }
  if(this.pending||this.failed)return;
  this.pending=true;
  const plan=this.wanted;
  try{
   if(this.applied!==plan){
    await this.request({op:'performanceAudio',...plan.config});
    if(this.wanted===plan)this.applied=plan;
   }
   if(this.wanted!==plan||!plan.inputId)return;
   const frame=await this.request({op:'performanceAudioRead'});
   if(this.wanted!==plan)return;
   this.warn(typeof frame.mirError==='string'?frame.mirError:'');
   const rate=frame.sampleRate,head=frame.position;
   if(typeof rate!=='number'||rate<=0||typeof head!=='number')return;
   if(this.previousHead&&(rate!==this.previousHead.rate||head<this.previousHead.head))this.clear();
   this.previousHead={rate,head};
   this.clockOffset??=Date.now()-1000*head/rate;
   const read=(id:string|undefined,value:unknown,pos:unknown)=>{
    if(!id)return;
    if(typeof value!=='number'||!Number.isFinite(value)||typeof pos!=='number'){delete this.values[id];return;}
    if(this.positions.get(id)===pos)return;
    this.positions.set(id,pos);this.values[id]=value;
    sample({id,value,position:pos,sampleRate:rate,time:this.clockOffset!+1000*pos/rate});
   };
   read(plan.inputId,frame.envelope,head);read(plan.envelopeId,frame.envelope,head);read(plan.centroidId,frame.centroidHz,frame.centroidPosition);
  }catch(error){
   if(this.wanted===plan){
    this.failed=true;this.clear();this.warn(String(error));
    if(plan.config.enabled){
     try{await this.request({op:'performanceAudio',...idle.config});this.applied=idle;}
     catch(stopError){this.warn(String(error)+' · '+String(stopError));}
    }
   }
  }finally{this.pending=false;}
 }
}
