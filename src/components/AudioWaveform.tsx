import {memo,useMemo} from 'react';
import type {AudioAsset} from '../model/project';

const blockSize=64,cache=new WeakMap<AudioAsset,Uint16Array>();
function getPeaks(asset:AudioAsset){
 const cached=cache.get(asset);
 if(cached)return cached;
 const bytes=atob(asset.pcm),peaks=new Uint16Array(Math.ceil(asset.frames/blockSize));
 for(let i=0;i<asset.frames;i++){
  const block=Math.floor(i/blockSize);
  for(let ch=0;ch<asset.channels;ch++){
   const k=(i*asset.channels+ch)*2,n=bytes.charCodeAt(k)+(bytes.charCodeAt(k+1)<<8);
   peaks[block]=Math.max(peaks[block],Math.abs(n>32767?n-65536:n));
  }
 }
 cache.set(asset,peaks);return peaks;
}

export const AudioWaveform=memo(function AudioWaveform({asset,from,to}:{asset:AudioAsset;from:number;to:number}){
 const path=useMemo(()=>{
  const peaks=getPeaks(asset),start=from*asset.sampleRate/blockSize,end=to*asset.sampleRate/blockSize;
  const columns=Math.min(512,Math.max(2,Math.ceil(end-start))),top:string[]=[],bottom:string[]=[];
  for(let i=0;i<columns;i++){
   const a=Math.floor(start+(end-start)*i/columns),b=Math.ceil(start+(end-start)*(i+1)/columns);
   let peak=0;for(let j=Math.max(0,a);j<Math.min(peaks.length,b);j++)peak=Math.max(peak,peaks[j]);
   const y=Math.max(.25,peak*15/32768),x=(i*512/(columns-1)).toFixed(1);
   top.push(x+','+(16-y).toFixed(1));bottom.push(x+','+(16+y).toFixed(1));
  }
  return 'M'+top.join(' ')+' '+bottom.reverse().join(' ')+'Z';
 },[asset,from,to]);
 return <svg aria-hidden="true" viewBox="0 0 512 32" preserveAspectRatio="none"><path d={path}/></svg>;
});
