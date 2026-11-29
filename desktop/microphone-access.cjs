function microphoneAccess({ask,allowed}) {
 let generation=0;
 function cancel(){generation++;}
 async function request(audio,action,event,args) {
  if (action==='stop') cancel();
  if (action==='request' && args[0]?.op==='performanceAudio') {
   const current=++generation;
   if (ask && args[0].enabled===true) {
    const granted=await ask();
    if (current!==generation || !allowed(event)) throw Error('Audio capture request cancelled');
    if (!granted) throw Error('Allow microphone access in System Settings > Privacy & Security > Microphone, then relaunch the app.');
   }
  }
  return audio[action](...args);
 }
 return {request,cancel};
}
module.exports={microphoneAccess};
