import type {PerformanceGraph} from './performance';

export function audioInputExample(trackId:string,device:string):PerformanceGraph {
 return {
  nodes:[
   {id:'mic',kind:'audio-input',name:'Audio In'},
   {id:'delay',kind:'effect',name:'Delay',trackId,device},
   {id:'dac',kind:'audio-output',name:'Audio Out'},
   {id:'level',kind:'envelope',name:'Envelope',attackMs:10,releaseMs:100},
   {id:'knob',kind:'knob',name:'Input level',value:0},
   {id:'centroid',kind:'spectral-centroid',name:'Spectral centroid',windowSize:2048},
   {id:'trend',kind:'trend',name:'Brightness',channels:[{label:'Centroid (Hz)',slot:0}],seconds:5}
  ],
  links:[],
  routes:[
   {id:'mic-delay',source:'mic',target:'delay',input:'audio'},
   {id:'delay-out',source:'delay',target:'dac',input:'audio'},
   {id:'mic-level',source:'mic',target:'level',input:'audio'},
   {id:'level-knob',source:'level',target:'knob',input:'value'},
   {id:'mic-centroid',source:'mic',target:'centroid',input:'audio'},
   {id:'centroid-trend',source:'centroid',target:'trend',input:'ch1'}
  ],
  layout:{mic:{x:16,y:220},delay:{x:260,y:16},dac:{x:520,y:16},level:{x:260,y:270},knob:{x:520,y:270},
   centroid:{x:260,y:436},trend:{x:520,y:436}}
 };
}
