import type {PerformanceGraph,PerformanceNode} from './performance';
export function fluteGraph(trackId:string,breathAddress:string):PerformanceGraph{
 const source=(id:string,name:string,argument:number):PerformanceNode=>({id,name,kind:'osc-input',endpointId:'cyhulu',address:'/cyhulu/flute',output:'value',argument});
 const holes=[5,4,3,2,1,0,6];
 return {
  nodes:[{id:'fingering',kind:'matrix',name:'Fingering',channels:holes.map((s,i)=>({label:s===6?'S6 · Back':'S'+s,slot:i,argument:3+s}))},
   {id:'history',kind:'trend',name:'Breath / Gate',seconds:5,channels:[{label:'Breath',slot:0},{label:'Gate',slot:1}]},
   source('pitch','Pitch',0),source('open','Gate',1),source('breath','Breath',2),
   {id:'note',name:'Note',kind:'note',pitch:69,velocity:100,lengthMs:180},
   {id:'flute',name:'CyHulu Flute',kind:'effect',device:'instrument',trackId}],
  routes:[{id:'holes-frame',source:'pitch',target:'fingering',input:'frame'},
   {id:'plot-breath',source:'breath',target:'history',input:'ch1'},{id:'plot-gate',source:'open',target:'history',input:'ch2'},
   {id:'pitch-in',source:'pitch',target:'note',input:'pitch'},
   {id:'hold',source:'open',target:'note',input:'gate'},
   {id:'play',source:'note',target:'flute',input:'midi'}],
  links:[{id:'expression',source:'breath',target:'flute',address:breathAddress,min:0,max:1,scale:'linear',smoothMs:0}],
  layout:{fingering:{x:16,y:16},history:{x:240,y:16},pitch:{x:16,y:400},open:{x:16,y:570},breath:{x:240,y:400},note:{x:470,y:400},flute:{x:700,y:400}}
 };
}

export function cyhuluLooperGraph(trackId:string,breath:string,replyTrack:string,replyBreath:string,bassTrack:string):PerformanceGraph{
 const graph=fluteGraph(trackId,breath);
 for(const n of graph.nodes)if(n.kind==='note')n.followPitchWhileHeld=true;
 graph.nodes.push(
  {id:'answer',kind:'ai-call-response',name:'AI 轮奏 · Reply',humanBars:2,replyBars:2,quantize:'1/16',context:'Listen to the flute. Answer its rhythm with a short variation. Let its last note and breath shape your ending.'},
  {id:'reply-flute',kind:'effect',trackId:replyTrack,device:'instrument',name:'Reply flute'},
  {id:'backing',kind:'ai-accompaniment',name:'AI 伴奏 · Bass',context:'Play a sparse, low-register bass line under the flute. Use two or three notes per bar and leave room for the melody.'},
  {id:'bass',kind:'effect',trackId:bassTrack,device:'instrument',name:'Bass'}
 );
 const routes=graph.routes!;
 // Merge the wind controller and playable keys before fanning out to the instrument and both listeners.
 graph.routes=routes.map(route=>route.id==='play'?{...route,source:'player-keys'}:route);
 graph.routes.push({id:'wind-keys',source:'note',target:'player-keys',input:'midi'},
  {id:'reply-sound',source:'reply-keys',target:'reply-flute',input:'midi'});
 for(const [looper,destination] of [['answer','reply-keys'],['backing','bass']]){
  graph.routes.push({id:looper+'-listen',source:'player-keys',target:looper,input:'midi'},
   {id:looper+'-breath',source:'breath',target:looper,input:'expression'},
   {id:looper+'-play',source:looper,target:destination,input:'midi'});
 }
 graph.links.push({id:'reply-expression',source:'answer',target:'reply-flute',address:replyBreath,min:0,max:1,scale:'linear',smoothMs:10});
 graph.nodes.unshift({id:'player-keys',kind:'keyboard',name:'演奏 · Player'},
  {id:'reply-keys',kind:'keyboard',name:'AI 回应 · Reply'},
  {id:'clock',kind:'clock',name:'Clock'});
 Object.assign(graph.layout,{clock:{x:480,y:16},'player-keys':{x:700,y:340},flute:{x:1060,y:340},'reply-keys':{x:1040,y:680},answer:{x:700,y:680},'reply-flute':{x:1400,y:680},backing:{x:16,y:1040},bass:{x:270,y:1040}});
 return graph;
}
