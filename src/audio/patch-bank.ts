import korobeiniki from '../../patches/korobeiniki/manifest.json';
import daisy from '../../patches/daisy-bell/manifest.json';
import acousmaticMist from '../../patches/acousmatic-mist/manifest.json';
import plazaArchipelagos from '../../patches/plaza-archipelagos/manifest.json';
import cyberDataOcean from '../../patches/cyber-data-ocean/manifest.json';
import traverseTheReality from '../../patches/traverse-the-reality/manifest.json';
import adhdRiverTrance from '../../patches/adhd-river-trance/manifest.json';
import basic from './synth.dsp?raw';
const sources=import.meta.glob('../../patches/*/*.dsp',{query:'?raw',import:'default',eager:true}) as Record<string,string>;
const banks={
 AdhdRiverTrance:{directory:'adhd-river-trance',bank:adhdRiverTrance,year:'2026'},
 Korobeiniki:{directory:'korobeiniki',bank:korobeiniki,year:'2018'},
 DaisyBell:{directory:'daisy-bell',bank:daisy,year:'1961'},
 TraverseTheReality:{directory:'traverse-the-reality',bank:traverseTheReality,year:'2026'},
 AcousmaticMist:{directory:'acousmatic-mist',bank:acousmaticMist,year:'2026'},
 PlazaArchipelagos:{directory:'plaza-archipelagos',bank:plazaArchipelagos,year:'2026'},
 CyberDataOcean:{directory:'cyber-data-ocean',bank:cyberDataOcean,year:'2026'},
} as const;
export type SoundSet='period'|'basic';
export function periodYear(projectId:string){return banks[projectId as keyof typeof banks]?.year??null;}
export function assignedPatch(projectId:string,trackId:string,soundSet:SoundSet){
 const entry=banks[projectId as keyof typeof banks];
 const patch=soundSet==='period'?entry?.bank.patches.find(p=>p.track_id===trackId):undefined;
 return {directory:entry?.directory,sources:patch?entry!.bank.sources.filter(s=>patch.source_refs.includes(s.id)):[],code:(patch?sources[`../../patches/${entry!.directory}/${patch.file}`]:undefined)??basic,patch};
}

export function factoryInstruments(zh:boolean){
 const locale=zh?'zh-CN':'en';
 const instruments=[{id:'basic',name:zh?'基础合成器':'Basic synth',code:basic}];
 for(const {directory,bank} of Object.values(banks)){
  for(const patch of bank.patches){
   instruments.push({id:patch.id,name:patch.name[locale],code:sources[`../../patches/${directory}/${patch.file}`]});
  }
 }
 return instruments;
}
