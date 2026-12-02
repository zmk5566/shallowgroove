import {tickToSeconds,type Project} from '../model/project.ts';

export function audioPlacements(p:Project){
 return p.tracks.flatMap((t,track)=>t.kind==='audio'?(t.audioClips??[]).filter(c=>!c.muted)
  .map(c=>({track,assetId:c.assetId,time:tickToSeconds(p,c.startTick),offset:c.offset,duration:c.duration})):[]);
}
export function arrangementDuration(p:Project){
 let end=tickToSeconds(p,p.timing.end_tick);
 for(const track of p.tracks)for(const c of track.audioClips??[])end=Math.max(end,tickToSeconds(p,c.startTick)+c.duration);
 return end;
}

export class ArrangementAudio {
 private buffers=new WeakMap<NonNullable<Project['audioAssets']>[string],AudioBuffer>();
 private sources=new Map<AudioBufferSourceNode,number>();
 private until=0;
 private placements:ReturnType<typeof audioPlacements>=[];
 prepare(p:Project,ctx:AudioContext){
  this.stop();
  this.placements=audioPlacements(p);
  for(const c of this.placements){
   const asset=p.audioAssets?.[c.assetId];
   if(!asset||this.buffers.has(asset))continue;
   const pcm=atob(asset.pcm),buffer=ctx.createBuffer(2,asset.frames,asset.sampleRate);
   for(let ch=0;ch<2;ch++){
    const data=buffer.getChannelData(ch);
    for(let f=0;f<data.length;f++){
     const i=(f*asset.channels+Math.min(ch,asset.channels-1))*2;
     data[f]=((pcm.charCodeAt(i)|(pcm.charCodeAt(i+1)<<8))<<16>>16)/32768;
    }
   }
   this.buffers.set(asset,buffer);
  }
 }
 schedule(ctx:AudioContext,p:Project,start:number,offset:number,loop:boolean,a:number,b:number,horizon:number,input:(track:number)=>AudioNode,isMonitored?:(track:number)=>boolean){
  if(!this.placements.length||b<=a)return;
  const from=Math.max(ctx.currentTime,start+offset,this.until),span=b-a;
  if(from>=horizon)return;
  const first=loop?Math.max(0,Math.floor((from-start-a)/span)):0;
  const last=loop?Math.max(0,Math.floor((horizon-start-a)/span)):0;
  for(let cycle=first;cycle<=last;cycle++){
   const base=start+cycle*span;
   for(const c of this.placements){
    if(isMonitored?.(c.track))continue;
    const begin=Math.max(c.time,a,cycle===0?offset:0),end=Math.min(b,c.time+c.duration);
    if(end<=begin||base+begin>=horizon||(this.until&&base+begin<this.until))continue;
    const when=Math.max(from,base+begin),skip=Math.max(0,when-base-c.time);
    const startOffset=Math.max(0,c.offset+skip),playDur=base+end-when;
    if(playDur<=0)continue;
    const asset=p.audioAssets?.[c.assetId],buffer=asset&&this.buffers.get(asset);
    if(!buffer)continue;
    const source=ctx.createBufferSource();source.buffer=buffer;source.connect(input(c.track));
    source.onended=()=>{source.disconnect();this.sources.delete(source);};
    source.start(when,startOffset,playDur);
    this.sources.set(source,c.track);
   }
  }
  this.until=horizon;
 }
 stopTrack(track:number){
  for(const [s,t] of [...this.sources]){
   if(t!==track)continue;
   try{s.stop();}catch{}
   s.disconnect();
   this.sources.delete(s);
  }
 }
 stop(){this.until=0;for(const s of this.sources.keys()){try{s.stop();}catch{}s.disconnect();}this.sources.clear();}
}
