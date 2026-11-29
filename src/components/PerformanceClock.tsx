import {useEffect,useEffectEvent,useReducer,useRef} from 'react';

export type PerformanceClockReading = {
  beat:number;
  numerator:number;
  denominator:number;
  bpm:number;
  running:boolean;
  tap?:{count:number;bpm?:number};
};

type Props = {
  read?:()=>PerformanceClockReading;
  onReset?:()=>void;
  onTap?:(at?:number)=>void;
  zh:boolean;
};

function position(clock:PerformanceClockReading){
  const pulse=Math.floor(Math.max(0,clock.beat)*clock.denominator/4);
  return {bar:Math.floor(pulse/clock.numerator)+1,beat:pulse%clock.numerator+1};
}

export function PerformanceClock({read,onReset,onTap,zh}:Props){
  const display=useRef<HTMLDivElement>(null);
  const [,refresh]=useReducer((n:number)=>n+1,0);
  const clock=read?.()??{beat:0,numerator:4,denominator:4,bpm:120,running:false};
  const {bar,beat}=position(clock);
  const check=useEffectEvent(()=>{
    const next=read?.();
    if(!next)return;
    const p=position(next);
    if(next.tap?.count!==clock.tap?.count||next.tap?.bpm!==clock.tap?.bpm||next.bpm!==clock.bpm||next.running!==clock.running||next.numerator!==clock.numerator||next.denominator!==clock.denominator||p.bar!==bar||p.beat!==beat)refresh();
  });
  useEffect(()=>{
    if(!clock.running)return;
    // External triggers can reset the phase between beats. Refresh React only on a visible change.
    const host=display.current?.ownerDocument.defaultView??window;
    const timer=host.setInterval(check,32);
    return ()=>host.clearInterval(timer);
  },[clock.running]);
  function tap(at?:number){onTap?.(at);refresh();}
  const downbeat=clock.running&&beat===1;
  return <div ref={display} className="perf-clock-display" data-downbeat={downbeat}>
    <div className="perf-clock-face">
      <span role="timer" aria-label={zh?'小节与拍':'Bar and beat'}>{bar}.{beat}</span>
      <small>{clock.numerator}/{clock.denominator}</small>
    </div>
    <div className="perf-clock-beats" aria-hidden="true">
      {Array.from({length:clock.numerator},(_,i)=><i key={i} data-current={clock.running&&beat===i+1}/>)}
    </div>
    <div className="perf-clock-actions">
    <button disabled={!clock.running||!onTap} onPointerDown={event=>{
      if(event.isPrimary&&event.button===0)tap(event.timeStamp+event.currentTarget.ownerDocument.defaultView!.performance.timeOrigin-performance.timeOrigin);
    }} onKeyDown={event=>{
      if(event.key===' '||event.key==='Enter'){event.preventDefault();if(!event.repeat)tap();}
    }} onClick={event=>{if(event.detail===0)tap();}}>{zh?'打拍':'Tap'}{clock.tap&&clock.tap.count<3?' '+clock.tap.count+'/3':''}</button>
    <button disabled={!clock.running||!onReset} onClick={()=>{onReset?.();refresh();}}>{zh?'重置到 1.1':'Reset to 1.1'}</button>
    </div>
    <small>{clock.tap?.count===2?'≈ '+clock.tap.bpm:clock.bpm} BPM</small>
  </div>;
}
