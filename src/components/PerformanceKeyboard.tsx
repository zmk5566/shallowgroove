import {useCallback,useEffect,useEffectEvent,useRef,useSyncExternalStore,type PointerEvent} from 'react';
import {keyboardDefaults,type PerformanceNode} from '../model/performance';
import {PerformanceKeyboards} from './performance-keyboards';
import './performance-keyboard.css';

export {PerformanceKeyboards};
type Node=Extract<PerformanceNode,{kind:'keyboard'}>;
type Props={node:Node;keyboards:PerformanceKeyboards;enabled:boolean;zh:boolean;onEdit:(node:Node)=>void};
const letters='AWSEDFTGYHUJKOL'.split('');
const pitches=['C','C♯','D','D♯','E','F','F♯','G','G♯','A','A♯','B'];
const white=[0,2,4,5,7,9,11,12,14],black=[1,3,6,8,10,13];
function name(pitch:number){return pitches[pitch%12]+(Math.floor(pitch/12)-1);}
function writing(target:EventTarget|null){
 const element=target as HTMLElement|null;
 return element?.isContentEditable||!!element?.closest?.('input,textarea,select,[role="textbox"],[contenteditable="true"],dialog,[role="dialog"]');
}
export function PerformanceKeyboard({node,keyboards,enabled,zh,onEdit}:Props){
 const root=useRef<HTMLDivElement>(null),owner=useRef(Symbol());
 const subscribe=useCallback((listener:()=>void)=>keyboards.subscribe(node.id,listener),[keyboards,node.id]);
 const snapshot=useSyncExternalStore(subscribe,()=>keyboards.snapshot(node.id));
 const octave=node.octave??keyboardDefaults.octave,velocity=node.velocity??keyboardDefaults.velocity,base=60+octave*12;
 const setOctave=(v:number)=>onEdit({...node,octave:Math.max(keyboardDefaults.minOctave,Math.min(keyboardDefaults.maxOctave,v))});
 const setVelocity=(v:number)=>onEdit({...node,velocity:Math.max(1,Math.min(127,v))});
 const down=useEffectEvent((event:KeyboardEvent)=>{
  if(!enabled||!keyboards.snapshot(node.id).armed||event.metaKey||event.ctrlKey||event.altKey||event.shiftKey||event.isComposing||writing(event.target))return;
  if(!event.code.startsWith('Key')||root.current?.ownerDocument.querySelector('dialog:modal,[aria-modal="true"]:not([hidden])'))return;
  const letter=event.code.slice(3),pitch=letters.indexOf(letter);
  if(pitch<0&&!['Z','X','C','V'].includes(letter))return;
  event.preventDefault();event.stopImmediatePropagation();
  if(event.repeat)return;
  if(pitch>=0)keyboards.press(node.id,owner.current,'key:'+event.code,base+pitch,velocity);
  else if(letter==='Z'||letter==='X')setOctave(octave+(letter==='Z'?-1:1));
  else setVelocity(velocity+(letter==='C'?-20:20));
 });
 useEffect(()=>{
  const win=root.current?.ownerDocument.defaultView;
  if(!win||!enabled)return;
  const token=owner.current;
  const release=()=>keyboards.releaseOwner(token);
  const visibility=()=>{if(win.document.hidden)release();};
  const focus=(e:FocusEvent)=>{if(writing(e.target))release();};
  const press=(e:KeyboardEvent)=>down(e);
  const up=(e:KeyboardEvent)=>{if(keyboards.releaseContact(token,'key:'+e.code)){e.preventDefault();e.stopImmediatePropagation();}};
  win.addEventListener('keydown',press,true);win.addEventListener('keyup',up,true);win.addEventListener('blur',release);
  win.addEventListener('pagehide',release);win.addEventListener('focusin',focus);win.document.addEventListener('visibilitychange',visibility);
  return ()=>{win.removeEventListener('keydown',press,true);win.removeEventListener('keyup',up,true);
   win.removeEventListener('blur',release);win.removeEventListener('pagehide',release);
   win.removeEventListener('focusin',focus);win.document.removeEventListener('visibilitychange',visibility);release();};
 },[enabled,keyboards,node.id]);
 function move(e:PointerEvent<HTMLButtonElement>){
  if(!e.currentTarget.hasPointerCapture(e.pointerId)||!enabled)return;
  const hit=e.currentTarget.ownerDocument.elementFromPoint(e.clientX,e.clientY)?.closest<HTMLButtonElement>('button[data-note]');
  if(hit&&root.current?.contains(hit))keyboards.press(node.id,owner.current,'pointer:'+e.pointerId,Number(hit.dataset.note),velocity);
  else keyboards.releaseContact(owner.current,'pointer:'+e.pointerId);
 }
 function pianoKey(offset:number,dark=false){
  const pitch=base+offset;
  return <button key={offset} type="button" disabled={!enabled} aria-label={name(pitch)+' · '+letters[offset]} aria-pressed={snapshot.pitches.has(pitch)}
    data-note={pitch} className={dark?'sg-key-black':'sg-key-white'}
    style={dark?{left:(white.indexOf(offset-1)+1)*100/white.length+'%'}:undefined}
    onPointerDown={e=>{if(e.button!==0)return;e.preventDefault();e.currentTarget.setPointerCapture(e.pointerId);
     keyboards.press(node.id,owner.current,'pointer:'+e.pointerId,pitch,velocity);}}
    onPointerMove={move} onPointerUp={e=>keyboards.releaseContact(owner.current,'pointer:'+e.pointerId)}
    onPointerCancel={e=>keyboards.releaseContact(owner.current,'pointer:'+e.pointerId)}
    onLostPointerCapture={e=>keyboards.releaseContact(owner.current,'pointer:'+e.pointerId)}
    onKeyDown={e=>{if(e.code==='Space'||e.code==='Enter'){e.preventDefault();e.stopPropagation();
     if(!e.repeat)keyboards.press(node.id,owner.current,'button:'+offset,pitch,velocity);}}}
    onKeyUp={e=>{if(e.code==='Space'||e.code==='Enter'){e.preventDefault();e.stopPropagation();keyboards.releaseContact(owner.current,'button:'+offset);}}}
    onBlur={()=>keyboards.releaseContact(owner.current,'button:'+offset)}>
    {letters[offset]}</button>;
 }
 const outside=[...snapshot.pitches].filter(p=>p<base||p>base+14).sort((a,b)=>a-b);
 return <div className="sg-live-keyboard" ref={root}>
  <div className="sg-key-tools">
   <button type="button" aria-pressed={snapshot.armed} disabled={!enabled} onClick={()=>keyboards.arm(node.id)}>
    {zh?'电脑键盘':'Computer keys'}</button>
   <label title={zh?'Z / X 切换八度':'Z / X change octave'}>{zh?'八度':'Oct.'}
    <select aria-label={zh?'八度':'Octave'} value={octave} onChange={e=>setOctave(Number(e.target.value))}>
     {Array.from({length:keyboardDefaults.maxOctave-keyboardDefaults.minOctave+1},(_,i)=>keyboardDefaults.minOctave+i).map(o=>
      <option value={o} key={o}>{name(60+o*12)}</option>)}</select></label>
   <label title={zh?'C / V 调整力度':'C / V change velocity'}>{zh?'力度':'Vel.'}
    <input type="number" aria-label={zh?'力度':'Velocity'} min={1} max={127} key={velocity} defaultValue={velocity}
     onBlur={e=>{const input=e.currentTarget;const v=Math.round(input.valueAsNumber);
      if(input.value&&Number.isFinite(v)&&v!==velocity)setVelocity(v);else input.value=String(velocity);}}
     onKeyDown={e=>{if(e.key==='Enter')e.currentTarget.blur();}}/></label>
  </div>
  <div className="sg-key-manual" role="group" aria-label={node.name}>
   {white.map(offset=>pianoKey(offset))}{black.map(offset=>pianoKey(offset,true))}
  </div>
  {outside.length>0&&<output className="sg-key-outside" aria-label={zh?'范围外的音':'Notes outside range'}>{outside.map(name).join(' · ')}</output>}
 </div>;
}
