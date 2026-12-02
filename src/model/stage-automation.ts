import {normalizedValue,physicalValue} from './automation.ts';
import type {Project} from './project.ts';

export const STAGE_WORLDS=['river','yunnan','globe','kl-home','saikung-home','park-plaza','big-river','storm-ocean','cyber-ocean','acg-room','furry-camp','retirement-party','office-desk'] as const;
export const STAGE_CAMERAS=['hero','orbit','fingering','fisheye-rush','top-plaza','globe-dive','duet-home','orbit-360','office-desk','party-wide','party-farewell','lonely-room','flyer-closeup','cake-pillow','window-timelapse','boat-distant','tablet-electric','river-drift','bamboo-canopy','cyber-low-dutch','relay-closeup','relay-low-arc','plaza-cuts','bird-carry','bird-plunge','river-poetic-pull','hulusi-zoom-in','hulusi-zoom-out'] as const;
export const STAGE_VARIANTS=['alan','yunnan','taishan','qipao','student','bearded','acg','furry','cyber','colleague','colleague-b'] as const;
export const STAGE_SHADERS=['toon','dither-1bit','ink-outline','hologram','chromatic-glitch','thermal','wireframe'] as const;
export const STAGE_POST_STYLES=['toon','dither-ink','dither-color','cyber-glitch'] as const;
export const STAGE_GUESTS=['none','ai-duet','plaza-build','plaza-full','remote-trio','office-party','saikung-duet','cyber-duet'] as const;
export const STAGE_SPLITS=['off','manga-home','manga-cyber','quad-4','penta-5','octa-9'] as const;
export const STAGE_ACTIONS=['play','work-finish','toast','wave','sit-lonely','look-flyer','pickup-hulusi','row','listen','bow','row-loop','reveal'] as const;

export interface StageControlSpec {
 address:string;
 label:string;
 min:number;
 max:number;
 step:number;
 init:number;
 discrete:boolean;
}

export const STAGE_CONTROLS:readonly StageControlSpec[]=[
 {address:'world',label:'Stage · 场景 World',min:0,max:STAGE_WORLDS.length-1,step:1,init:0,discrete:true},
 {address:'camera',label:'Stage · 镜头 Camera',min:0,max:STAGE_CAMERAS.length-1,step:1,init:0,discrete:true},
 {address:'cameraCut',label:'Stage · 切镜 CameraCut',min:0,max:1,step:1,init:0,discrete:true},
 {address:'action',label:'Stage · 动作 Action',min:0,max:STAGE_ACTIONS.length-1,step:1,init:0,discrete:true},
 {address:'variant',label:'Stage · 角色 Variant',min:0,max:STAGE_VARIANTS.length-1,step:1,init:0,discrete:true},
 {address:'charShader',label:'Stage · 人物 Shader',min:0,max:STAGE_SHADERS.length-1,step:1,init:0,discrete:true},
 {address:'postStyle',label:'Stage · 后期风格 Post',min:0,max:STAGE_POST_STYLES.length-1,step:1,init:0,discrete:true},
 {address:'guests',label:'Stage · 群像 Guests',min:0,max:STAGE_GUESTS.length-1,step:1,init:0,discrete:true},
 {address:'split',label:'Stage · 分屏 Split',min:0,max:STAGE_SPLITS.length-1,step:1,init:0,discrete:true},
 {address:'splitAngle',label:'Stage · 分屏角度 SplitAngle',min:-90,max:90,step:1,init:0,discrete:false},
 {address:'note',label:'Stage · 葫芦丝指法音高 Note',min:0,max:127,step:1,init:0,discrete:true},
 {address:'distortion',label:'Stage · 鱼眼畸变 Distortion',min:-0.2,max:0.85,step:0.01,init:0,discrete:false},
 {address:'chromatic',label:'Stage · RGB色差 Chromatic',min:0,max:0.03,step:0.001,init:0,discrete:false},
 {address:'scanlines',label:'Stage · 扫描线 Scanlines',min:0,max:1,step:0.01,init:0,discrete:false},
 {address:'invertFlash',label:'Stage · 闪白反相 Flash',min:0,max:1,step:0.01,init:0,discrete:false},
];

export interface StageAutomationSnapshot {
 world?:(typeof STAGE_WORLDS)[number];
 camera?:(typeof STAGE_CAMERAS)[number];
 cameraCut?:boolean;
 action?:(typeof STAGE_ACTIONS)[number];
 variant?:(typeof STAGE_VARIANTS)[number];
 charShader?:(typeof STAGE_SHADERS)[number];
 postStyle?:(typeof STAGE_POST_STYLES)[number];
 guests?:(typeof STAGE_GUESTS)[number];
 split?:(typeof STAGE_SPLITS)[number];
 splitAngle?:number;
 note?:number;
 distortion?:number;
 chromatic?:number;
 scanlines?:number;
 invertFlash?:number;
}

function clampIndex<T>(arr:readonly T[],v:number):T{
 return arr[Math.max(0,Math.min(arr.length-1,Math.round(v)))];
}

export function evaluateStageAutomation(project:Project|null|undefined,tick:number):StageAutomationSnapshot|undefined{
 const lanes=(project?.automation??[]).filter(l=>l.trackId==='master'&&l.device==='stage'&&l.mode==='read'&&l.points.length>0);
 if(!lanes.length)return undefined;
 const out:StageAutomationSnapshot={};
 for(const lane of lanes){
  const n=normalizedValue(lane,tick);
  if(n===null)continue;
  const v=physicalValue(lane,n);
  switch(lane.address){
   case 'world': out.world=clampIndex(STAGE_WORLDS,v); break;
   case 'camera': out.camera=clampIndex(STAGE_CAMERAS,v); break;
   case 'cameraCut': out.cameraCut=v>=0.5; break;
   case 'action': out.action=clampIndex(STAGE_ACTIONS,v); break;
   case 'variant': out.variant=clampIndex(STAGE_VARIANTS,v); break;
   case 'charShader': out.charShader=clampIndex(STAGE_SHADERS,v); break;
   case 'postStyle': out.postStyle=clampIndex(STAGE_POST_STYLES,v); break;
   case 'guests': out.guests=clampIndex(STAGE_GUESTS,v); break;
   case 'split': out.split=clampIndex(STAGE_SPLITS,v); break;
   case 'splitAngle': out.splitAngle=Number(v.toFixed(2)); break;
   case 'note': out.note=Math.max(0,Math.min(127,Math.round(v))); break;
   case 'distortion': out.distortion=Number(v.toFixed(4)); break;
   case 'chromatic': out.chromatic=Number(v.toFixed(5)); break;
   case 'scanlines': out.scanlines=Number(v.toFixed(4)); break;
   case 'invertFlash': out.invertFlash=Number(v.toFixed(4)); break;
  }
 }
 return Object.keys(out).length?out:undefined;
}
