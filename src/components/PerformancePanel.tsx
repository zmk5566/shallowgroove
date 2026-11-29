import {useEffect,useRef,useState,type PointerEvent,type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import {panelTiles,type PanelTile,type PerformanceGraph,type PerformanceNode} from '../model/performance';

type Props={graph:PerformanceGraph;zh:boolean;save:(id:string,tile:PanelTile)=>void;render:(node:PerformanceNode)=>ReactNode};
type Drag={id:string;tile:PanelTile;resize:boolean;x:number;y:number;pointer:number};

export function PerformancePanel({graph,zh,save,render}:Props){
 const popup=useRef<Window|null>(null),drag=useRef<Drag|null>(null);
 const [mount,setMount]=useState<HTMLElement|null>(null),[editing,setEditing]=useState(false);
 const [preview,setPreview]=useState<{id:string;tile:PanelTile}|null>(null),[blocked,setBlocked]=useState(false);
 const title=zh?'演出面板':'Performance panel';
 const tiles=panelTiles(graph.nodes,graph.panel);
 useEffect(()=>()=>{popup.current?.close();},[]);
 useEffect(()=>{if(mount)mount.ownerDocument.title=title;},[mount,title]);
 function open(){
  if(popup.current&&!popup.current.closed){popup.current.focus();return;}
  const win=window.open('about:blank','sg-performance-panel','popup,width=940,height=650');
  setBlocked(!win);if(!win)return;
  popup.current=win;
  const doc=win.document;
  for(const el of document.head.querySelectorAll('style,link[rel="stylesheet"]')){
   const copy=el.cloneNode(true) as HTMLElement;
   if(el instanceof HTMLLinkElement)copy.setAttribute('href',el.href);
   doc.head.append(copy);
  }
  const root=doc.createElement('main');doc.body.append(root);
  setMount(root);setEditing(false);
  win.addEventListener('pagehide',()=>{if(popup.current===win){popup.current=null;drag.current=null;setMount(null);setPreview(null);}},{once:true});
 }
 function start(e:PointerEvent<HTMLElement>,id:string,tile:PanelTile,resize:boolean){
  if(!editing||e.button!==0)return;
  e.currentTarget.setPointerCapture(e.pointerId);
  drag.current={id,tile,resize,x:e.clientX,y:e.clientY,pointer:e.pointerId};
 }
 function moved(e:PointerEvent<HTMLElement>,commit:boolean){
  const d=drag.current;if(!d||d.pointer!==e.pointerId)return;
  const dx=e.clientX-d.x,dy=e.clientY-d.y,t=d.tile;
  const tile=d.resize?{...t,width:Math.max(150,t.width+dx),height:Math.max(96,t.height+dy)}:{...t,x:Math.max(0,t.x+dx),y:Math.max(0,t.y+dy)};
  if(commit){drag.current=null;setPreview(null);if(dx||dy)save(d.id,tile);}
  else setPreview({id:d.id,tile});
 }
 function show(id:string){
  const tile=tiles.get(id);if(!tile)return;
  const others=[...tiles.values()].filter(v=>v.visible);
  const overlap=others.some(v=>v.x<tile.x+tile.width&&v.x+v.width>tile.x&&v.y<tile.y+tile.height&&v.y+v.height>tile.y);
  const placed=overlap?{...tile,x:12,y:Math.max(...others.map(v=>v.y+v.height))+12}:tile;
  save(id,{...placed,visible:true});
  popup.current?.requestAnimationFrame(()=>mount?.querySelectorAll<HTMLElement>('article').forEach(el=>{if(el.dataset.node===id)el.scrollIntoView({block:'nearest'});}));
 }
 const hidden=graph.nodes.filter(n=>!tiles.get(n.id)?.visible);
 return <><button onClick={open}>{title} ↗</button>{blocked&&<small role="status">{zh?'请允许打开演出窗口':'Allow pop-ups to open the panel'}</small>}
 {mount&&createPortal(<section className="performance-view perf-live-panel" onKeyDown={e=>e.stopPropagation()}>
  <header className="perf-toolbar"><strong>{title}</strong>
   <button aria-pressed={editing} onClick={()=>setEditing(v=>!v)}>{editing?(zh?'完成':'Done'):(zh?'编辑布局':'Edit layout')}</button>
   {editing&&hidden.length>0&&<select aria-label={zh?'添加视图':'Add view'} value="" onChange={e=>show(e.target.value)}><option value="">{zh?'添加视图…':'Add view…'}</option>
    {hidden.map(n=><option key={n.id} value={n.id}>{n.name}</option>)}</select>}
  </header>
  <div className="perf-panel-stage" onPointerMove={e=>moved(e,false)} onPointerUp={e=>moved(e,true)} onPointerCancel={()=>{drag.current=null;setPreview(null);}}>
   {hidden.length===graph.nodes.length&&<p>{zh?'在「编辑布局」中添加节点视图。':'Choose Edit layout to add node views.'}</p>}
   {graph.nodes.map(n=>{
    const tile=preview?.id===n.id?preview.tile:tiles.get(n.id)!;if(!tile.visible)return null;
    return <article key={n.id} data-node={n.id} className="perf-panel-tile" style={{left:tile.x,top:tile.y,width:tile.width,height:tile.height}}>
     <header><strong data-draggable={editing} onPointerDown={e=>start(e,n.id,tile,false)}>{n.name}</strong>
      {editing&&<button aria-label={(zh?'隐藏 ':'Hide ')+n.name} onClick={()=>save(n.id,{...tile,visible:false})}>×</button>}</header>
     <div className="perf-panel-content">{render(n)}</div>
     {editing&&<button className="perf-panel-resize" aria-label={zh?'调整大小':'Resize'} onPointerDown={e=>start(e,n.id,tile,true)}>◢</button>}
    </article>;
   })}
  </div>
 </section>,mount)}</>;
}
