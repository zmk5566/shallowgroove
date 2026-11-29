import {useEffect,useRef,useState,useSyncExternalStore} from 'react';
import {displayInput,midiControlKey,oscSignalKey,type PerformanceNode,type PerformanceRoute} from '../model/performance.ts';
import type {PerformanceSignals} from '../hardware/performance-signals';
type Display=Extract<PerformanceNode,{kind:'lamps'|'trend'|'matrix'}>;
type Props={node:Display;nodes:PerformanceNode[];routes:PerformanceRoute[];signals:PerformanceSignals;values:Record<string,number>;zh:boolean;change:(n:PerformanceNode)=>void};
type Sample={t:number;v:number};
const colors=['#e1ba45','#83cbbc','#ef9b87','#a3a5e0','#a3c87d','#dc8fb3','#81badc','#d9aa80'];
function stream(n:PerformanceNode|undefined){
 if(!n)return null;
 if(n.kind==='osc-input')return {type:'osc',key:oscSignalKey(n.endpointId,n.address),arg:n.argument};
 if(n.kind==='midi-control')return {type:'midi',key:midiControlKey(n),arg:0};
 if(n.kind==='envelope'||n.kind==='spectral-centroid')return {type:'analysis',key:n.id,arg:0};
 if(n.kind==='sensor')return {type:'sensor',key:JSON.stringify([n.uid,n.channel]),arg:0};
 return {type:'frame',key:n.id,arg:0};
}
export function PerformanceDisplay(props:Props){
 const {node,nodes,routes,values,zh}=props;
 if(node.kind==='matrix'){
  const wire=routes.find(r=>r.target===node.id&&r.input==='frame');
  const source=nodes.find(n=>n.id===wire?.source);
  const key=source?.kind==='osc-input'?oscSignalKey(source.endpointId,source.address):undefined;
  return <Matrix key={key} {...props} frameKey={key}/>;
 }
 const sources=node.channels.map((_,i)=>nodes.find(n=>n.id===routes.find(r=>r.target===node.id&&r.input===displayInput(i))?.source));
 if(node.kind==='trend')return <Trend {...props} bindings={JSON.stringify(sources.map(stream))}/>;
 return <div className="perf-lamp-grid">{node.channels.map((c,i)=>{
  const source=sources[i],v=source&&values[source.id],state=v==null?'unknown':v>=.5?'on':'off';
  const label=state==='unknown'?(zh?'无数据':'No data'):state==='on'?(zh?'开':'On'):(zh?'关':'Off');
  return <span key={i} style={{gridArea:(Math.floor(c.slot/4)+1)+' / '+(c.slot%4+1)}} aria-label={c.label+' · '+label} title={c.label+' · '+label}>
   <i data-lamp={state}>{state==='unknown'?'–':''}</i>{c.label}</span>;
 })}</div>;
}
function Matrix(props:Props&{frameKey?:string}){
 const {node,frameKey,signals,zh}=props;
 const args=useSyncExternalStore(signals.subscribe,()=>frameKey?signals.oscValues.get(frameKey):undefined);
 const [selected,select]=useState<number[]>([]);
 const channels=node.channels,min=node.inMin??0,max=node.inMax??1;
 const bindings=JSON.stringify(channels.map((c,i)=>frameKey?{type:'osc',key:frameKey,arg:c.argument??i}:null));
 const slots=Array.from({length:Math.max(...channels.map(c=>c.slot))+1},(_,slot)=>channels.findIndex(c=>c.slot===slot));
 return <><div className="perf-value-matrix">{slots.map((i,slot)=>{
  if(i<0)return <span key={'empty-'+slot} aria-hidden="true"/>;
  const c=channels[i];
  const raw=args?.[c.argument??i],value=typeof raw==='boolean'?Number(raw):typeof raw==='number'&&Number.isFinite(raw)?raw:undefined;
  const strength=value===undefined?0:Math.max(0,Math.min(1,(value-min)/(max-min)));
  return <button key={i} aria-pressed={selected.includes(i)} title={c.label+' · '+(value??'—')}
   onClick={()=>select(prev=>prev.includes(i)?prev.filter(k=>k!==i):[...prev,i])}>
   <i data-level={value===undefined?'unknown':strength} style={value===undefined?undefined:{backgroundColor:'rgba(229,193,82,'+strength+')'}}>{value===undefined?'–':''}</i>
   <small>{c.label}</small></button>;
 })}</div>
 {selected.filter(i=>i<channels.length).map(i=><output className="perf-matrix-reading" key={i}>{channels[i].label} · {String(args?.[channels[i].argument??i]??'—')}</output>)}
 <Trend {...props} bindings={bindings} visible={selected}/></>;
}
function Trend({node,bindings,signals,zh,change,visible}:Props&{bindings:string;visible?:number[]}){
 const data=useRef<Sample[][]>([]),[now,setNow]=useState(Date.now);
 const [frozen,freeze]=useState<{end:number;data:Sample[][]}|null>(null);
 useEffect(()=>{
  const keys=JSON.parse(bindings) as ReturnType<typeof stream>[];
  data.current=keys.map(()=>[]);freeze(null);
  return signals.watchSamples((type,key,args,t)=>{
   keys.forEach((s,i)=>{
    if(!s||s.type!==type||s.key!==key)return;
    const raw=args[s.arg],v=typeof raw==='boolean'?Number(raw):raw;
    const points=data.current[i];points.push({t,v:typeof v==='number'?v:NaN});
    if(points.length>8192||points[0].t<t-31000){
     let drop=Math.max(0,points.length-8192);while(drop<points.length&&points[drop].t<t-31000)drop++;
     points.splice(0,drop);
    }
   });
  });
 },[signals,bindings]);
 const show=visible===undefined||visible.some(i=>i<node.channels.length);
 useEffect(()=>{if(frozen||!show)return;setNow(Date.now());const timer=setInterval(()=>setNow(Date.now()),100);return ()=>clearInterval(timer);},[frozen,show]);
 if(!show)return null;
 const end=frozen?.end??now,seconds=node.seconds??5,start=end-seconds*1000;
 const lines=(frozen?.data??data.current).map((points,i)=>visible&&!visible.includes(i)?[]:points.filter(p=>p.t>=start&&p.t<=end));
 let lo=Infinity,hi=-Infinity;
 for(const line of lines)for(const {v} of line)if(Number.isFinite(v)){lo=Math.min(lo,v);hi=Math.max(hi,v);}
 if(lo>=0&&hi<=1){lo=0;hi=1;}else if(lo===hi){lo-=.5;hi+=.5;}
 return <div className="perf-trend-chart"><svg viewBox="0 0 160 54" role="img" aria-label={zh?'信号时间曲线':'Signal history'}>
  <path d="M0 2H160 M0 27H160 M0 52H160" stroke="#42433d" fill="none"/>
  {lines.map((points,i)=>{
   let last=-Infinity,path='';
   for(const {t,v} of points){if(!Number.isFinite(v)){last=-Infinity;continue;}
    const x=((t-start)/(end-start)*160).toFixed(1),y=(52-50*(v-lo)/(hi-lo)).toFixed(1);
    path+=(t-last>=250?'M'+x+' '+y+'l0 .1':'L'+x+' '+y);last=t;
   }
   return <path key={i} d={path} stroke={colors[i%colors.length]} fill="none" strokeWidth="1.6" strokeLinecap="round"/>;
  })}</svg>
  <small>{Number.isFinite(lo)?Number(lo.toFixed(2))+' – '+Number(hi.toFixed(2)):'—'} · −{seconds}s … 0</small>
  <div>{node.channels.map((c,i)=>(!visible||visible.includes(i))&&<small key={i} style={{color:colors[i%colors.length]}}>{c.label} </small>)}</div>
  <select aria-label={zh?'时间窗口':'Time window'} value={seconds} onChange={e=>change({...node,seconds:Number(e.target.value) as 5|30})}><option value="5">5 s</option><option value="30">30 s</option></select>
  <button aria-pressed={!!frozen} onClick={()=>freeze(frozen?null:{end:Date.now(),data:data.current.map(a=>a.slice())})}>{frozen?(zh?'继续':'Resume'):(zh?'冻结':'Freeze')}</button>
 </div>;
}
export function DisplaySettings({node,zh,change}:{node:Display;zh:boolean;change:(n:PerformanceNode)=>void}){
 return <div className="perf-display-settings">{node.kind==='matrix'&&<MatrixRange node={node} zh={zh} change={change}/>}
 {node.channels.map((c,i)=><div key={i}>
  <input aria-label={'CH '+(i+1)} maxLength={80} key={c.label} defaultValue={c.label} onBlur={e=>{const label=e.target.value.trim()||c.label;e.target.value=label;if(label!==c.label)change({...node,channels:node.channels.map((x,j)=>j===i?{...x,label}:x)});}}/>
  {node.kind==='matrix'&&<label>{zh?'参数':'Arg'} <input key={c.argument??i} type="number" min="1" step="1" defaultValue={(c.argument??i)+1}
   onBlur={e=>{const arg=e.target.valueAsNumber-1;if(!Number.isSafeInteger(arg)||arg<0){e.target.value=String((c.argument??i)+1);return;}
   if(arg!==(c.argument??i))change({...node,channels:node.channels.map((x,j)=>j===i?{...x,argument:arg}:x)});}}/></label>}
  {(node.kind==='lamps'||node.kind==='matrix')&&<select aria-label={(zh?'位置':'Position')+' '+(i+1)} value={c.slot} onChange={e=>{const slot=Number(e.target.value);change({...node,channels:node.channels.map((x,j)=>j===i?{...x,slot}:x.slot===slot?{...x,slot:c.slot}:x)});}}>
   {Array.from({length:16},(_,j)=><option key={j} value={j}>{node.kind==='matrix'?String(j+1):(1+Math.floor(j/4))+' × '+(1+j%4)}</option>)}</select>}
 {node.kind==='matrix'&&node.channels.length>1&&<button aria-label={(zh?'移除格子 ':'Remove cell ')+c.label} onClick={()=>change({...node,channels:node.channels.map((cell,j)=>({...cell,argument:cell.argument??j})).filter((_,j)=>j!==i)})}>×</button>}
 </div>)}{node.channels.length<16&&<button onClick={()=>{const slot=Array.from({length:16},(_,i)=>i).find(i=>node.channels.every(c=>c.slot!==i))!;
 change({...node,channels:[...node.channels,{label:'CH '+(node.channels.length+1),slot}]});}}>{zh?'＋ 通道':'+ Channel'}</button>}</div>;
}

function MatrixRange({node,zh,change}:{node:Display;zh:boolean;change:(n:PerformanceNode)=>void}){
 const min=node.inMin??0,max=node.inMax??1,presets=[[0,1],[0,255],[-1,1]];
 const [custom,setCustom]=useState(false);
 const preset=presets.findIndex(([a,b])=>a===min&&b===max);
 return <div className="perf-matrix-range"><label>{zh?'显示范围':'Display range'} <select value={custom?-1:preset} onChange={e=>{
  const i=Number(e.target.value);setCustom(i<0);if(i>=0)change({...node,inMin:presets[i][0],inMax:presets[i][1]});
 }}>{presets.map(([a,b],i)=><option key={i} value={i}>{a} … {b}</option>)}<option value={-1}>{zh?'自定义':'Custom'}</option></select></label>
 {(custom||preset<0)&&<form key={min+','+max} onSubmit={e=>{
  e.preventDefault();const form=e.currentTarget,lower=form.elements.namedItem('min') as HTMLInputElement,upper=form.elements.namedItem('max') as HTMLInputElement;
  if(lower.valueAsNumber>=upper.valueAsNumber){upper.setCustomValidity(zh?'上限必须大于下限':'Maximum must exceed minimum');upper.reportValidity();upper.setCustomValidity('');return;}
  change({...node,inMin:lower.valueAsNumber,inMax:upper.valueAsNumber});
 }}><input type="number" step="any" required name="min" aria-label="Min" defaultValue={min}/><input type="number" step="any" required name="max" aria-label="Max" defaultValue={max}/>
 <button>{zh?'应用':'Apply'}</button></form>}</div>;
}
