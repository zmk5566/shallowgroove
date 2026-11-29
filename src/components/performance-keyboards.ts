type Listener=()=>void;
type Contact={id:string;owner:symbol;key:string;pitch:number};
type Snapshot={armed:boolean;pitches:ReadonlySet<number>};
const idle:Snapshot={armed:false,pitches:new Set()};

/** Contacts own their original pitch until release, including across octave changes. */
export class PerformanceKeyboards{
 private send:(id:string,data:number[])=>void;
 private active?:string;
 private contacts=new Set<Contact>();
 private incoming=new Map<string,Set<number>>();
 private snapshots=new Map<string,Snapshot>();
 private listeners=new Map<string,Set<Listener>>();

 constructor(send:(id:string,data:number[])=>void){this.send=send;}
 snapshot(id:string){return this.snapshots.get(id)??idle;}
 subscribe(id:string,listener:Listener){
  let set=this.listeners.get(id);
  if(!set){set=new Set();this.listeners.set(id,set);}
  set.add(listener);
  return ()=>{set.delete(listener);if(!set.size)this.listeners.delete(id);};
 }
 private publish(id:string){
  const pitches=new Set<number>();
  for(const note of this.incoming.get(id)??[])pitches.add(note%128);
  for(const c of this.contacts)if(c.id===id)pitches.add(c.pitch);
  const armed=this.active===id,old=this.snapshot(id);
  if(armed===old.armed&&pitches.size===old.pitches.size&&[...pitches].every(p=>old.pitches.has(p)))return;
  if(!armed&&!pitches.size)this.snapshots.delete(id);
  else this.snapshots.set(id,{armed,pitches});
  for(const fn of this.listeners.get(id)??[])fn();
 }
 arm(id:string){
  const previous=this.active;
  this.active=previous===id?undefined:id;
  if(previous){
   for(const c of this.contacts)if(c.id===previous&&c.key.startsWith('key:'))this.release(c);
   this.publish(previous);
  }
  this.publish(id);
 }
 press(id:string,owner:symbol,key:string,pitch:number,velocity:number){
  const existing=[...this.contacts].find(c=>c.owner===owner&&c.key===key);
  if(existing?.pitch===pitch)return;
  if(existing)this.release(existing);
  const sounding=[...this.contacts].some(c=>c.id===id&&c.pitch===pitch);
  this.contacts.add({id,owner,key,pitch});
  if(!sounding)this.send(id,[144,pitch,velocity]);
  this.publish(id);
 }
 private release(c:Contact){
  this.contacts.delete(c);
  if(![...this.contacts].some(other=>other.id===c.id&&other.pitch===c.pitch))this.send(c.id,[128,c.pitch,0]);
  this.publish(c.id);
 }
 releaseContact(owner:symbol,key:string){
  for(const c of this.contacts)if(c.owner===owner&&c.key===key){this.release(c);return true;}
  return false;
 }
 releaseOwner(owner:symbol){for(const c of this.contacts)if(c.owner===owner)this.release(c);}
 receive(id:string,data:number[]){
  const [status,pitch,value]=data,kind=status>>4,channel=status&15;
  if(data.length<3||(![8,9].includes(kind)&&!(kind===11&&(pitch===120||pitch===123))))return;
  const note=channel*128+pitch;
  let set=this.incoming.get(id);
  if(kind===9&&value>0){
   if(!set){set=new Set();this.incoming.set(id,set);}
   set.add(note);
  }else if(set){
   if(kind===11){for(const n of set)if(Math.floor(n/128)===channel)set.delete(n);}
   else set.delete(note);
   if(!set.size)this.incoming.delete(id);
  }
  this.publish(id);
 }
 retain(ids:ReadonlySet<string>){
  if(this.active&&!ids.has(this.active)){const prior=this.active;this.active=undefined;this.publish(prior);}
  for(const c of this.contacts)if(!ids.has(c.id))this.release(c);
  for(const id of this.incoming.keys())if(!ids.has(id)){this.incoming.delete(id);this.publish(id);}
 }
 clear(){this.retain(new Set());}
}
