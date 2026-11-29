// CyHulu legacy Wi-Fi v1, sensor order S0..S6, untransposed sounding MIDI.
const fingerings=new Map(Object.entries({
 '0000000':83,'0000001':81,'1111101':79,'0000011':78,'0000111':76,
 '0001111':74,'0011111':73,'0111111':71,'1111111':69
}));
function createCyHuluDecoder(){
 let touches=Array(7).fill(false),candidate='',stable='',samples=0;
 let source=null;
 let open=false,gateSamples=0,low=null,pitch=null;
 function state(time,note,breath){
  return {address:'/cyhulu/flute',types:'iif'+(stable?'iiiiiii':'NNNNNNN'),args:[note??0,Number(note!==null),breath,...(stable?Array.from(stable,Number):Array(7).fill(null))],time};
 }
 function reset(time){
  source=null;stable='';
  const output=[state(time,null,0)];
  touches.fill(false);candidate=stable='';samples=gateSamples=0;open=false;low=pitch=null;
  return output;
 }
 function decode(message){
  const calibrated=/^\/hulusi\/[A-Za-z0-9_-]{1,64}\/state$/.test(message.address);
  if((!calibrated&&message.address!=='/arduino/sensors')||message.types!=='iiiiiiii'||message.args.length!==8||
     !message.args.every(v=>Number.isInteger(v)&&v>=0&&v<=255))return null;
  // The flute graph is monophonic. Keep one sender until its stale reset.
  if(source!==null&&source!==message.address)return null;
  source=message.address;
  const {args,time}=message;
  touches=touches.map((pressed,i)=>pressed?args[i]>160:args[i]>=200);
  const mask=touches.map(Number).join('');
  samples=mask===candidate?samples+1:1;candidate=mask;
  if(calibrated||samples>=2)stable=mask;
  const breath=calibrated?args[7]/255:Math.max(0,(args[7]-240)/15);
  const desired=calibrated?args[7]>0:(open?breath>.08:breath>=.15);
  gateSamples=desired===open?0:gateSamples+1;
  if(calibrated||gateSamples>=2){open=desired;gateSamples=0;}
  if(!open)low=null;
  else if(calibrated)low=args[7]<90;
  else if(desired)low=low===null?breath<=.35:low?breath<=.38:breath<.32;
  const mapped=fingerings.get(stable);
  const next=open?(desired?(mapped===undefined?null:stable==='1111111'&&low?66:mapped):pitch):null;
  const output=[];
  if(pitch!==null&&next!==null&&next!==pitch)output.push(state(time,null,0));
  output.push(state(time,next,breath));pitch=next;
  return output;
 }
 return {decode,reset};
}
module.exports={createCyHuluDecoder};
