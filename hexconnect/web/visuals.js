import {t} from '/i18n.js';
// Lightweight view extracted conceptually from wb-block-canvas / wb-sensor-panel:
// same six-face positioning, UID selection and descriptor-driven charts; no ECA dependency.
const $=id=>document.getElementById(id),NS='http://www.w3.org/2000/svg';
const svg=(tag,attrs={},text)=>{const e=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(text!==undefined)e.textContent=text;return e;};
const name=m=>m.descriptor?.name||m.descriptor?.nm||m.name||m.uid;
const categories=['motion','biometric','environment','haptic','visual','comm','hub','speaker','knob'];
const color=m=>{const category=m?.descriptor?.category;const kind=categories.includes(category)?category:/knob|rotary/i.test(name(m||{}))?'knob':'hub';return `var(--wb-${kind})`;};
function renderModules(){const list=$('module-list'),multi=(state.sources||[]).length>1,key=JSON.stringify(state.modules.map(m=>[m.uid,name(m),color(m),multi?m.sourceLabel:'']));$('module-count').textContent=state.modules.length;if(list.dataset.key!==key){list.dataset.key=key;list.replaceChildren(...state.modules.map(m=>{const b=document.createElement('button');b.className='module-entry';b.dataset.moduleUid=m.uid;b.style.setProperty('--module-color',color(m));const title=document.createElement('strong'),uid=document.createElement('small');title.textContent=name(m);uid.textContent=multi&&m.sourceLabel?`${m.uid} · ${m.sourceLabel}`:m.uid;b.append(title,uid);b.onclick=()=>select(m.uid);return b;}));}for(const b of list.children){b.classList.toggle('selected',b.dataset.moduleUid===selected);b.setAttribute('aria-pressed',String(b.dataset.moduleUid===selected));}}
const hex=(x,y,r)=>Array.from({length:6},(_,i)=>{const a=(i*60+30)*Math.PI/180;return `${i?'L':'M'}${x+r*Math.cos(a)},${y+r*Math.sin(a)}`;}).join(' ')+' Z';
const face=(n,d)=>{const a=((n-1)*60-60)*Math.PI/180;return {x:d*Math.cos(a),y:d*Math.sin(a)};};
let state=null,selected='',paused=false,signature='',fit=[-340,-260,680,520],view=[...fit],drag=null,layoutSignature='';
function setView(){ $('topology').setAttribute('viewBox',view.join(' ')); }
function zoom(f){const [x,y,w,h]=view,nw=Math.max(120,Math.min(8000,w*f)),nh=nw*h/w;view=[x+(w-nw)/2,y+(h-nh)/2,nw,nh];setView();}
$('zoom-in').onclick=()=>zoom(.8);$('zoom-out').onclick=()=>zoom(1.25);$('fit-topology').onclick=()=>{view=[...fit];setView();};
$('topology').addEventListener('wheel',e=>{e.preventDefault();zoom(e.deltaY>0?1.1:.9);},{passive:false});
$('topology').onpointerdown=e=>{if(e.target.closest('.topo-node'))return;drag={x:e.clientX,y:e.clientY,view:[...view]};e.currentTarget.setPointerCapture(e.pointerId);};
$('topology').onpointermove=e=>{if(!drag)return;const r=e.currentTarget.getBoundingClientRect(),scale=Math.max(view[2]/r.width,view[3]/r.height);view=[drag.view[0]-(e.clientX-drag.x)*scale,drag.view[1]-(e.clientY-drag.y)*scale,view[2],view[3]];setView();};
$('topology').onpointerup=$('topology').onpointercancel=()=>{drag=null;};
function select(uid){selected=uid;$('data-module').value=uid;signature='';renderModules();renderTopology();renderCharts();}
$('data-module').onchange=e=>select(e.target.value);
$('pause-charts').onclick=()=>{paused=!paused;$('pause-charts').textContent=t(paused?'resume':'pause');$('pause-charts').setAttribute('aria-pressed',String(paused));if(!paused)renderCharts();};
function renderTopology(){
 const modules=state.modules,newSig=JSON.stringify([state.transport.connected,selected,modules.map(m=>[m.uid,name(m),m.parent,m.face])]);if(newSig===signature)return;signature=newSig;
 const layoutKey=JSON.stringify([state.transport.connected,modules.map(m=>[m.uid,m.parent,m.face])]),layoutChanged=layoutKey!==layoutSignature;layoutSignature=layoutKey;const root=$('topology');root.replaceChildren();if(!state.transport.connected){$('topology-status').textContent=t('connectHub');return;}
 const positions=new Map([['HUB',{x:0,y:0}]]),pending=[...modules],placed=[],unknown=[];
 for(let round=0;round<=modules.length&&pending.length;round++){let moved=false;for(let i=pending.length-1;i>=0;i--){const m=pending[i],parent=positions.get(m.parent);if(!parent||!Number.isInteger(m.face)||m.face<1||m.face>6)continue;const delta=face(m.face,m.parent==='HUB'?170:150);let p={x:parent.x+delta.x,y:parent.y+delta.y};let tries=0;while([...positions.values()].some(q=>Math.hypot(p.x-q.x,p.y-q.y)<115)&&tries++<20)p={x:p.x+35,y:p.y+65};positions.set(m.uid,p);placed.push(m);pending.splice(i,1);moved=true;}if(!moved)break;}
 const maxY=Math.max(160,...[...positions.values()].map(p=>p.y));pending.forEach((m,i)=>{positions.set(m.uid,{x:(i%4)*155-230,y:maxY+160+Math.floor(i/4)*130});unknown.push(m);});
 for(let f=1;f<=6;f++){const p=face(f,170);if(!modules.some(m=>m.parent==='HUB'&&m.face===f))root.append(svg('path',{d:hex(p.x,p.y,48),class:'topo-ghost'}));const t=face(f,76);root.append(svg('text',{x:t.x,y:t.y,fill:'var(--wb-text-dim)','text-anchor':'middle','font-size':11},`F${f}`));}
 for(const m of placed){const p=positions.get(m.uid),q=positions.get(m.parent);root.append(svg('line',{x1:q.x,y1:q.y,x2:p.x,y2:p.y,class:'topo-edge'}));if(m.parent!=='HUB')root.append(svg('text',{x:(q.x+p.x)/2,y:(q.y+p.y)/2,fill:'var(--wb-text-dim)','font-size':10},`F${m.face}`));}
 function node(uid,title,sub,hub=false){const p=positions.get(uid),g=svg('g',{class:`topo-node ${selected===uid?'selected':''}`,transform:`translate(${p.x},${p.y})`,...(hub?{}:{tabindex:0,role:'button','aria-label':`${title} ${uid}`,'data-uid':uid})});g.style.setProperty('--module-color',color(modules.find(m=>m.uid===uid)));g.append(svg('path',{d:hex(0,0,hub?55:61)}),svg('text',{y:-5},title.length>20?title.slice(0,18)+'…':title),svg('text',{y:15,'font-size':9},sub),svg('title',{},`${title} · ${sub}`));if(!hub){g.onclick=()=>select(uid);g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select(uid);}};}root.append(g);}
 node('HUB','HUB',state.transport.kind,true);for(const m of modules)node(m.uid,name(m),m.uid);
 const ps=[...positions.values()];fit=[Math.min(-250,...ps.map(p=>p.x))-90,Math.min(-170,...ps.map(p=>p.y))-90,0,0];fit[2]=Math.max(250,...ps.map(p=>p.x))+90-fit[0];fit[3]=Math.max(170,...ps.map(p=>p.y))+90-fit[1];if(layoutChanged)view=[...fit];setView();
 $('topology-status').textContent=unknown.length?t('unknownCount',{count:modules.length,unknown:unknown.length}):t('moduleCount',{count:modules.length});
}
let chartState=null,chartTime=0;
function renderCharts(languageOnly=false){
 if(paused&&!languageOnly)return;
 if(!paused){chartState=state;chartTime=Date.now();}
 if(!chartState)return;
 const m=chartState.modules.find(m=>m.uid===selected),container=$('charts');container.replaceChildren();const pos=m?(m.parent==='REMOTE'?t('standaloneNode'):`${m.parent||t('unknownPosition')} / F${m.face??'?'}`):'';$('modules').textContent=m?`${name(m)} · ${m.uid}${m.sourceLabel?` · ${m.sourceLabel}`:''}\n${pos}`:t('selectData');if(!m)return;
 const descriptors=m.descriptor?.channels||[],ids=[...new Set([...descriptors.map(c=>String(c.id)),...Object.keys(m.channels)])],now=chartTime;
 const keys=descriptors.filter(d=>Number.isInteger(d.midiPitch));
 if(keys.length){
  const notes=['C','C♯','D','D♯','E','F','F♯','G','G♯','A','A♯','B'];
  const pressed=keys.filter(d=>chartState.transport.connected&&m.channels[43]!==0&&m.channels[d.id]===1);
  const readout=document.createElement('output');
  readout.textContent=pressed.map(d=>notes[d.midiPitch%12]+(Math.floor(d.midiPitch/12)-1)+' · '+d.midiPitch).join(' + ')||'—';
  const panel=document.createElement('div');panel.className='chart';panel.append(readout);
  const wheel=svg('svg',{viewBox:'-52 -52 104 104',role:'img','aria-label':'HEX25 · '+readout.textContent});
  for(const d of keys){
   const angle=Math.PI/2-(d.midiPitch%12)*Math.PI/6,r=d.midiPitch>=72?26:42;
   const x=r*Math.cos(angle),y=r*Math.sin(angle),down=pressed.includes(d);
   wheel.append(svg('circle',{cx:x,cy:y,r:r===42?8:6.4,fill:down?'#66d6ac':'#27303a'}));
   const label=svg('text',{x,y,'text-anchor':'middle','dominant-baseline':'central'},notes[d.midiPitch%12]);
   label.style.fontSize='5px';label.style.fill=down?'#102b22':'#eee';wheel.append(label);
  }
  panel.append(wheel);container.append(panel);
 }
 for(const id of ids){const d=descriptors.find(c=>String(c.id)===id),history=m.history?.[id]||[],start=now-20000;let previous;const points=[];for(const p of history){if(p.at<start)previous=p;else points.push(p);}if(previous)points.unshift({...previous,at:start});
 const vals=points.map(p=>p.value);let lo=Number.isFinite(d?.min)?d.min:Math.min(...vals, m.channels[id]??0),hi=Number.isFinite(d?.max)?d.max:Math.max(...vals,m.channels[id]??1);if(hi<=lo){lo-=.5;hi+=.5;}
 const card=document.createElement('div');card.className='chart';card.style.setProperty('--module-color',color(m));card.dataset.channel=id;const header=document.createElement('header'),label=document.createElement('strong'),output=document.createElement('output');label.textContent=`${d?.label||t('channel')} · ${id}${d?.kind?` · ${d.kind}`:''}`;output.textContent=Number.isFinite(m.channels[id])?m.channels[id].toFixed(3):t('waiting');header.append(label,output);card.append(header);
 const graph=svg('svg',{viewBox:'0 0 480 130',role:'img','aria-label':t('curve',{label:d?.label||id})}),x=t=>45+(t-start)/20000*420,y=v=>105-Math.max(0,Math.min(1,(v-lo)/(hi-lo)))*90;
 for(let i=0;i<3;i++){const v=lo+(hi-lo)*i/2;graph.append(svg('line',{x1:45,x2:465,y1:y(v),y2:y(v)}),svg('text',{x:0,y:y(v)+3},Number(v.toPrecision(4)).toString()));}graph.append(svg('text',{x:45,y:125},'−20s'),svg('text',{x:440,y:125},t('now')));
 if(points.length){const step=d?.kind==='button'||d?.kind==='touch'||d?.kind==='event'||d?.label==='knob'||d?.derived||/^key\d+$/.test(d?.label||''),path=points.map((p,i)=>`${i?(step?'H':'L'):'M'} ${x(p.at)} ${i&&step?'V':''} ${y(p.value)}`).join(' ')+` H ${x(now)}`;graph.append(svg('path',{d:path}));}else graph.append(svg('text',{x:180,y:60},t('waitingChannel')));
 card.append(graph);if(d?.context){const detail=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('p');summary.textContent=t('channelContext');text.textContent=d.context;detail.append(summary,text);card.append(detail);}container.append(card);
 }if(!ids.length)container.textContent=t('noChannels');
}
export function updateVisuals(next){state=next;const previous=selected;if(!state.modules.some(m=>m.uid===selected))selected=state.modules[0]?.uid||'';const rows=state.modules.map(m=>[m.uid,name(m)]),key=JSON.stringify(rows);if($('data-module').dataset.key!==key){$('data-module').dataset.key=key;$('data-module').replaceChildren(...rows.map(([uid,label])=>new Option(`${label} · ${uid}`,uid)));}$('data-module').value=selected;renderModules();renderTopology();if(previous!==selected||!state.transport.connected){chartState=null;$('charts').replaceChildren();$('modules').textContent='';}renderCharts();}

document.addEventListener('localechange',()=>{
 $('pause-charts').textContent=t(paused?'resume':'pause');
 if(!state){$('topology-status').textContent=t('connectHub');$('modules').textContent=t('selectData');return;}
 signature='';renderTopology();renderCharts(true);
});
