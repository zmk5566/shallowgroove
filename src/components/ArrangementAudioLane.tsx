import {useEffect,useRef,useState,type ReactNode,type PointerEvent as ReactPointerEvent} from 'react';
import {createPortal} from 'react-dom';
import {audioClipEndTick,type AudioClipEdit} from '../model/audio-clips';
import type {Project,Track} from '../model/project';
import {AudioWaveform} from './AudioWaveform';
import './arrangement-audio.css';

type Range={start:number;end:number};
type Selection={id?:string;cursor:number;range?:Range};
type Operation='split'|'delete'|'ripple'|'mute'|'join';
type Props={track:Track;project:Project;viewStart:number;viewEnd:number;toSeconds:(tick:number)=>number;tickAt:(x:number,el:HTMLElement,free:boolean)=>number;selected:boolean;disabled:boolean;zh:boolean;select:()=>void;seek:(tick:number)=>void;onEdit?:(trackId:string,edit:AudioClipEdit)=>void;onImport?:(files:File[],trackId:string|null,startTick:number)=>void;children?:ReactNode};
const free=(e:{metaKey:boolean;altKey:boolean})=>/Mac|iPhone|iPad/.test(navigator.platform)?e.metaKey:e.altKey;
const clipAt=(el:Element)=>el.closest<HTMLElement>('[data-audio-clip]')?.dataset.audioClip;
export function ArrangementAudioLane({track,project,viewStart,viewEnd,toSeconds,tickAt,selected,disabled,zh,select,seek,onEdit,onImport,children}:Props){
 const lane=useRef<HTMLDivElement>(null),picker=useRef<HTMLInputElement>(null),menu=useRef<HTMLDivElement>(null),importTick=useRef(0);
 const drag=useRef<{x:number;tick:number;move?:{id:string;startTick:number;offsetPx:number}}|null>(null);
 const [moving,setMoving]=useState<{id:string;tick:number}|null>(null);
 const [selection,choose]=useState<Selection>({cursor:0}),[popup,setPopup]=useState<{x:number;y:number}|null>(null);
 useEffect(()=>{if(!selected)setPopup(null);},[selected]);
 useEffect(()=>{
  if(!popup)return;
  menu.current?.querySelector<HTMLButtonElement>('button:not(:disabled)')?.focus();
  const outside=(e:PointerEvent)=>{if(!menu.current?.contains(e.target as Node))setPopup(null);};
  const close=()=>setPopup(null);
  document.addEventListener('pointerdown',outside,true);window.addEventListener('blur',close);window.addEventListener('resize',close);
  return ()=>{document.removeEventListener('pointerdown',outside,true);window.removeEventListener('blur',close);window.removeEventListener('resize',close);};
 },[popup]);
 const clips=track.audioClips??[],clip=clips.find(c=>c.id===selection.id),cursor=selection.cursor;
 const range=selection.range??(clip?{start:clip.startTick,end:Math.ceil(audioClipEndTick(project,clip)-1e-8)}:null);
 const splitClip=clip??clips.find(c=>c.startTick<cursor&&cursor<audioClipEndTick(project,c));
 const canSplit=splitClip&&cursor>splitClip.startTick&&cursor<audioClipEndTick(project,splitClip);
 const hasAudio=range&&range.end>range.start&&clips.some(c=>audioClipEndTick(project,c)>range.start&&c.startTick<range.end);
 function edit(op:Operation){
  if(!onEdit||disabled)return;
  let change:AudioClipEdit;
  if(op==='split'){if(!canSplit||!splitClip)return;change={op,clipId:splitClip.id,tick:cursor};}
  else if(clip&&(op==='delete'||op==='mute'))change={op:op==='delete'?'remove':'toggleMute',clipId:clip.id};
  else if(range&&range.end>range.start&&(hasAudio||op==='ripple'))change={op,startTick:range.start,endTick:range.end};
  else return;
  setPopup(null);onEdit(track.id,change);lane.current?.focus();
 }
 function startImport(){importTick.current=cursor;setPopup(null);picker.current?.click();}
 const span=Math.max(.0001,viewEnd-viewStart),left=(s:number)=>(s-viewStart)*100/span+'%';
 const labels:Record<Operation,string>={split:zh?'在光标处分割':'Split at cursor',delete:clip?(zh?'删除片段':'Delete clip'):(zh?'删除选区':'Delete selection'),ripple:zh?'删除并前移':'Delete and close gap',mute:clip?.muted?(zh?'启用片段':'Activate clip'):clip?(zh?'静音片段':'Mute clip'):(zh?'静音选区':'Mute selection'),join:zh?'合并选区':'Consolidate selection'};
 function begin(e:ReactPointerEvent<HTMLDivElement>){
  const target=e.target as Element;
  if(e.button!==0||disabled||target.closest('button,input'))return;
  select();e.currentTarget.focus();
  const tick=tickAt(e.clientX,e.currentTarget,free(e)),id=clipAt(target);
  const source=target.closest('.audio-clip-name')&&onEdit?clips.find(c=>c.id===id):undefined;
  const rect=e.currentTarget.getBoundingClientRect();
  const move=source?{id:source.id,startTick:source.startTick,offsetPx:e.clientX-rect.left-(toSeconds(source.startTick)-viewStart)*rect.width/span}:undefined;
  drag.current={x:e.clientX,tick,move};choose({id,cursor:tick});e.currentTarget.setPointerCapture(e.pointerId);
 }
 function pointerMove(e:ReactPointerEvent<HTMLDivElement>){
  const d=drag.current;if(!d||Math.abs(e.clientX-d.x)<3)return;
  if(d.move){setMoving({id:d.move.id,tick:tickAt(e.clientX-d.move.offsetPx,e.currentTarget,free(e))});return;}
  const tick=tickAt(e.clientX,e.currentTarget,free(e)),start=Math.min(d.tick,tick),end=Math.max(d.tick,tick);
  choose({cursor:start,range:{start,end}});
 }
 function finish(e:ReactPointerEvent<HTMLDivElement>){
  const d=drag.current;if(!d)return;
  if(Math.abs(e.clientX-d.x)<3)seek(d.tick);
  else if(d.move){
   const tick=tickAt(e.clientX-d.move.offsetPx,e.currentTarget,free(e));
   if(tick!==d.move.startTick){onEdit?.(track.id,{op:'move',clipId:d.move.id,tick});choose({id:d.move.id,cursor:tick});}
  }
  drag.current=null;setMoving(null);
 }
 return <div ref={lane} className="lane audio-lane" role="group" aria-label={'Audio · '+track.name} tabIndex={0}
 onFocus={select} onPointerDown={begin} onPointerMove={pointerMove} onPointerUp={finish}
 onLostPointerCapture={()=>{drag.current=null;setMoving(null);}}
 onContextMenu={e=>{e.preventDefault();e.stopPropagation();if(disabled)return;select();const tick=tickAt(e.clientX,e.currentTarget,free(e));if(!selection.range||tick<selection.range.start||tick>selection.range.end)choose({id:clipAt(e.target as Element),cursor:tick});setPopup({x:e.clientX,y:e.clientY});}}
 onKeyDown={e=>{if((e.target as Element).closest('button,input')||disabled)return;
  const key=e.key.toLowerCase(),mod=e.ctrlKey||e.metaKey;
  const op=mod&&key==='e'?'split':mod&&key==='j'?'join':key==='delete'||key==='backspace'?(e.shiftKey?'ripple':'delete'):key==='0'?'mute':undefined;
  if(op){e.preventDefault();e.stopPropagation();edit(op);}
 }}>
 {clips.map(c=>{const start=toSeconds(moving?.id===c.id?moving.tick:c.startTick),a=Math.max(viewStart,start),b=Math.min(viewEnd,start+c.duration),asset=project.audioAssets?.[c.assetId];
  if(b<=a)return null;
  return <span key={c.id} data-audio-clip={c.id} title={c.name} className={'audio-clip'+(moving?.id===c.id?' moving':'')+(c.muted?' muted':'')+(selected&&clip?.id===c.id?' focused':'')} style={{left:left(a),width:(b-a)/span*100+'%'}}>
   {asset&&<AudioWaveform asset={asset} from={c.offset+a-start} to={c.offset+b-start}/>}<span className="audio-clip-name" title={zh?'拖动名称移动片段':'Drag title to move clip'}>{c.name}</span></span>;})}
 {selected&&selection.range&&<span className="audio-edit-range" style={{left:left(toSeconds(selection.range.start)),width:(toSeconds(selection.range.end)-toSeconds(selection.range.start))/span*100+'%'}}/>}
 {!clips.length&&onImport&&<button type="button" className="audio-import" disabled={disabled} onClick={startImport}>{zh?'导入音频…':'Import audio…'}</button>}
 <input ref={picker} type="file" accept="audio/*,.wav,.aif,.aiff,.flac,.mp3,.ogg,.opus,.m4a,.aac,.webm" multiple hidden onChange={e=>{const files=Array.from(e.target.files??[]);e.target.value='';if(files.length)onImport?.(files,track.id,importTick.current);}}/>
 {children}
 {popup&&createPortal(<div ref={menu} className="audio-edit-menu" role="menu" style={{left:Math.max(0,Math.min(popup.x,innerWidth-200)),top:Math.max(0,Math.min(popup.y,innerHeight-235))}} onKeyDown={e=>{if(e.key==='Escape'){setPopup(null);lane.current?.focus();}}} onContextMenu={e=>{e.preventDefault();e.stopPropagation();}}>
  {(Object.keys(labels) as Operation[]).map(op=><button role="menuitem" key={op} disabled={!onEdit||(op==='split'?!canSplit:op==='ripple'?(!range||range.end<=range.start):!hasAudio)} onClick={()=>edit(op)}>{labels[op]}</button>)}
  <button role="menuitem" disabled={!onImport} onClick={startImport}>{zh?'导入音频…':'Import audio…'}</button></div>,document.body)}
 </div>;
}
