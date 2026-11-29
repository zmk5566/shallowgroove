import assert from 'node:assert/strict';
import { test } from 'node:test';
import { AiLooper, type LooperPhrase, type LooperRequest, type LooperSettings } from '../src/audio/ai-looper.ts';

function harness(kind: LooperSettings['kind'], now?:()=>number) {
  const requests: { args: LooperRequest; signal: AbortSignal; push: (p: LooperPhrase) => void; fail: (reason: Error) => void }[] = [];
  const output: number[][] = [];
  let settings:LooperSettings = { kind, context: 'bass', bpm: 120, barBeats: 4, beat: 0, velocityScale: 1 };
  const looper = new AiLooper((args, signal, push) => new Promise((_, fail) => {
    requests.push({ args, signal, push, fail });
  }), data => output.push([settings.beat, ...data]),now);
  const tick = (beat: number, patch: Partial<typeof settings> = {}) => {
    settings = { ...settings, beat, ...patch };
    looper.update(settings);
  };
  tick(0);
  return { looper, requests, output, tick };
}
const observed=(req:{args:LooperRequest})=>JSON.parse(req.args.context.slice(req.args.context.lastIndexOf('\n')+1));
const note = (pitch: number, beats = 4): LooperPhrase => ({
  beats, notes: [{ at: 0, pitch, vel: 100, dur: beats }],
  expression: [{ at: 0, value: 20 }, { at: beats / 2, value: 100 }],
});

test('accompaniment starts with two streamed bars, tops up below two, interpolates CC11, and samples velocity', () => {
  const { looper, requests, output, tick } = harness('ai-accompaniment');
  assert.equal(looper.state.on, false);
  tick(10);
  assert.equal(requests.length, 0);
  looper.action('toggle');
  assert.equal(requests[0].args.bars, 4);
  requests[0].push(note(60)); tick(10);
  assert.deepEqual(output, []);
  for (const pitch of [61, 62, 63]) requests[0].push(note(pitch));
  tick(10, { velocityScale: 0.5 });
  tick(11);
  assert.deepEqual(output, [[10,176,11,20], [10,144,60,50], [11,176,11,60]]);
  assert.equal(looper.expression, 60/127);
  tick(14); assert.equal(requests.length, 1);
  tick(18); assert.equal(requests.length, 1);
  tick(22); assert.equal(requests.length, 2);
  assert.match(requests[1].args.context, /0,63,4,100/);
  assert.equal(requests[1].args.bars, 3);
  assert.equal(looper.state.status, 'playing');
  looper.dispose();
  assert.equal(requests[1].signal.aborted, true);
  assert.deepEqual(output.at(-1), [22,128,63,0]);
  const count = output.length;
  requests[1].push(note(99)); tick(19);
  assert.equal(output.length, count);
});

test('a context edit drops future accompaniment, keeping the sounding bar, and skip releases it', () => {
  const { looper, requests, tick, output } = harness('ai-accompaniment');
  looper.action('toggle');
  requests[0].push(note(60)); requests[0].push(note(61)); tick(0);
  tick(1, {context:'chords'});
  assert.equal(requests[0].signal.aborted, true);
  assert.match(requests[1].args.context, /^chords/);
  assert.equal(output.some(e => e[1] === 128), false);
  requests[0].push(note(62)); requests[1].push(note(72)); requests[1].push(note(73));
  looper.action('skip');
  assert.deepEqual(output.filter(e => e[1] !== 176), [[0,144,60,100],[1,128,60,0],[1,144,72,100]]);
  looper.action('lock');
  const count = requests.length;
  tick(5); tick(9);
  assert.equal(requests.length, count);
  assert.deepEqual(output.at(-1), [9,144,72,100]);
  looper.action('toggle');
  assert.equal(looper.expression, undefined);
});

test('call/response uses the partial call for the opening and the full call and committed notes for the ending', () => {
  const { looper, requests, tick, output } = harness('ai-call-response');
  looper.action('toggle');
  looper.input([144,42,99], 0.5);
  tick(2);
  assert.equal(requests[0].args.beats, 2);
  assert.deepEqual(observed(requests[0]).call.notes,[[0.5,42,1.5,99,'out']]);
  requests[0].push(note(65,2));
  looper.input([176,11,112], 3);
  tick(4);
  assert.deepEqual(observed(requests[1]).call.cc11,[[3,112]]);
  assert.deepEqual(observed(requests[1]).committed['notes [at,pitch,dur,vel]'],[[0,65,2,100]]);
  assert.deepEqual(output.at(-1), [4,144,65,100]);
  tick(5, {context:'new context'});
  assert.equal(requests[1].signal.aborted, false);
  requests[1].push(note(69,2));
  tick(6);
  assert.deepEqual(output.at(-1), [6,144,69,100]);
  tick(8);
  assert.deepEqual(output.at(-1), [8,128,69,0]);
  tick(11); assert.ok(requests[2].args.context.startsWith('new context\n'));
  looper.action('lock');
  tick(12); tick(14); tick(16);
  assert.deepEqual(output.filter(e => e[1] === 144).map(e => [e[0],e[2]]), [[4,65],[6,69],[12,65],[14,69]]);
  assert.equal(requests.length, 3);
});

test('stalled and cancelled reply fragments never leak into a human turn', () => {
  const { looper, requests, tick, output } = harness('ai-call-response');
  looper.action('toggle');
  looper.input([144,42,100],0.2);
  tick(2); tick(4);
  assert.equal(requests[0].signal.aborted, false);
  assert.equal(observed(requests[1]).committed,null);
  tick(6);
  assert.equal(requests[0].signal.aborted, true);
  requests[0].push(note(80,2)); tick(8);
  assert.equal(requests[1].signal.aborted, true);
  requests[1].push(note(81,2)); tick(9);
  assert.deepEqual(output, []);
  tick(10);
  looper.action('skip');
  assert.equal(requests[2].signal.aborted, true);
  tick(12); tick(14);
  assert.deepEqual(output, []);
  assert.equal(requests.length, 3);
  tick(16); tick(18, { bpm: 90 });
  assert.equal(requests[3].args.bpm, 90);
  tick(18.25, { barBeats: 3 });
  assert.equal(requests[3].signal.aborted, true);
  looper.input([144,45,80],18.5); tick(19.5);
  assert.equal(requests[4].args.beats, 1.5);
});

test('accompaniment retries an empty stalled stream and rejects its late output', async () => {
  const { looper, requests, tick, output } = harness('ai-accompaniment');
  looper.action('toggle');
  tick(16);
  assert.equal(requests[0].signal.aborted, true);
  requests[0].push(note(98)); requests[0].push(note(99));
  tick(16.1); assert.deepEqual(output, []);
  requests[1].fail(new Error('offline'));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(looper.state.error, 'offline');
  assert.equal(looper.state.on, true);
  tick(18);assert.equal(looper.state.status,'resting');
  assert.equal(requests.length, 2);
  tick(20.1);assert.equal(requests.length,3);
  requests[2].push(note(72)); requests[2].push(note(74));
  assert.equal(looper.state.error,undefined);
  tick(20.2);assert.deepEqual(output, []);
  tick(21); assert.deepEqual(output.at(-1), [21,144,72,100]);
});

test('silence and expression alone cost zero requests; a late note only commissions the ending', () => {
  const { looper, requests, tick, output } = harness('ai-call-response');
  looper.action('toggle');
  looper.input([176,11,110],0.3);
  tick(2); tick(4); tick(6); tick(8); tick(10);
  assert.equal(requests.length,0);
  looper.input([144,55,80],11); looper.input([128,55,0],11.5);
  tick(12);
  assert.equal(requests.length,1);
  assert.equal(observed(requests[0]).committed,null);
  requests[0].push(note(70,2)); tick(14); tick(16);
  assert.deepEqual(output.filter(e=>e[1]===144), [[14,144,70,100]]);
});

test('antiphonal context stays fixed through an answer even when edited during the human bar', () => {
  const { looper, requests, tick } = harness('ai-call-response');
  looper.action('toggle'); looper.input([144,42,100],0);
  tick(2); tick(3,{context:'new'});
  assert.equal(requests.length,1);
  assert.equal(requests[0].signal.aborted,false);
  tick(4); assert.ok(requests[1].args.context.startsWith('bass\n'));
  tick(8); tick(10); assert.ok(requests[2].args.context.startsWith('new\n'));
});

test('starvation repeats the last complete bar while a replacement stream is in flight', () => {
  const { looper, requests, tick, output } = harness('ai-accompaniment');
  looper.action('toggle'); requests[0].push(note(48)); requests[0].push(note(49));
  tick(0); tick(4); tick(8);
  assert.deepEqual(output.filter(e=>e[1]===144).map(e=>e[2]),[48,49,49]);
  assert.equal(looper.state.requesting,true);
  assert.equal(looper.state.bufferedBars,1);
  looper.action('lock'); assert.equal(looper.state.requesting,false);
});

test('clock reset restarts a locked phrase and keeps a disabled looper silent',()=>{
 const {looper,requests,output,tick}=harness('ai-accompaniment');
 looper.resetClock();assert.equal(requests.length,0);
 looper.action('toggle');
 requests[0].push(note(60));requests[0].push(note(63));tick(0);tick(1);
 looper.action('lock');output.length=0;looper.resetClock();
 assert.deepEqual(output.map(e=>e.slice(1)),[[128,60,0],[176,11,20],[144,60,100]]);
 assert.equal(requests.length,1);assert.equal(looper.state.locked,true);
 looper.dispose();
});

test('independent call and reply lengths stream a three-bar response after a two-bar call',()=>{
  const {looper,requests,tick,output}=harness('ai-call-response');
  tick(0,{humanBars:2,replyBars:3,quantize:'1/8T'});
  looper.action('toggle');
  looper.input([144,60,90],1.36);
  tick(4);assert.equal(requests.length,0);
  tick(6);
  assert.deepEqual(observed(requests[0]).call.notes,[[1.3333,60,4.6667,90,'out']]);
  requests[0].push(note(48));looper.input([128,60,0],6.35);
  tick(8);assert.equal(requests[1].args.bars,2);
  assert.deepEqual(observed(requests[1]).call.notes,[[1.3333,60,5,90]]);
  assert.equal(observed(requests[1]).replyOffset,4);
  requests[1].push(note(49));requests[1].push(note(50));
  tick(12);tick(16);tick(20);
  assert.deepEqual(output.filter(x=>x[1]===144).map(x=>[x[0],x[2]]),[[8,48],[12,49],[16,50]]);
});

test('timeout increases lead and a faster model can prefetch later',()=>{
  let ms=0;
  const {looper,requests,tick}=harness('ai-call-response',()=>ms);
  tick(0,{humanBars:2});looper.action('toggle');
  looper.input([144,60,100],0.25);
  const advance=(b:number)=>{ms=b*500;tick(b);};
  advance(5.5);assert.equal(requests.length,0);
  advance(5.6);assert.equal(requests.length,1);
  advance(8);assert.equal(requests[0].signal.aborted,false);
  ms+=100;requests[1].push(note(64,2));advance(10);assert.ok(requests[0].signal.aborted);advance(12);
  // Subsequent turns with immediate replies reduce the estimator.
  for(let i=1;i<=5;i++){
    const origin=12*i;let openingAt=0;
    for(let step=1;step<=32;step++){
      const before=requests.length;
      advance(origin+step*.25);
      if(requests.length>before){
        if(!observed(requests.at(-1)!).callComplete)openingAt=step*.25;
        ms+=50;requests.at(-1)!.push(note(66,2));
      }
    }
    assert.ok(openingAt>=1.6&&openingAt<=5.75);
    if(i===1)assert.ok(openingAt<5);
    if(i===5)assert.equal(openingAt,5.75);
    advance(origin+10);advance(origin+12);
  }
});

test('both request stages see eight bounded rounds of heard music; skipping excludes future notes',()=>{
  const {looper,requests,tick}=harness('ai-call-response',()=>0);
  tick(0,{context:'x'.repeat(4000)});looper.action('toggle');
  for(let i=0;i<10;i++){
    const at=i*8;
    for(let n=0;n<64;n++){
      const start=at+.01*n;
      looper.input([144,20+n,91],start);
      looper.input([128,20+n,0],start+.004);
    }
    for(let beat=1;beat<4;beat+=.125)tick(at+beat);
    const opening=requests.at(-1)!;
    const history=observed(opening).history;
    assert.deepEqual(history.map((r: {turn:number})=>r.turn),Array.from({length:Math.min(i,8)},(_,j)=>Math.max(0,i-8)+j+1));
    const notes=Array.from({length:64},(_,n)=>({at:0,pitch:10+n,vel:99,dur:2}));
    opening.push({beats:2,notes});
    tick(at+4);
    const ending=requests.at(-1)!;
    assert.deepEqual(observed(ending).history.map((r:{turn:number})=>r.turn),history.map((r:{turn:number})=>r.turn));
    ending.push(note(110,2));
    if(i===7){tick(at+4.387);looper.action('skip');}
    tick(at+6);tick(at+8);
    for(const r of [opening,ending])assert.ok(r.args.context.length<=24000&&r.args.instruction.length<=4000);
    if(i===8){
      const skipped=history.at(-1).reply;
      assert.ok(skipped.notes.length>0);
      assert.ok(skipped.notes.every((n:number[])=>n[1]!==110&&Math.abs(n[2]-.387)<.0001));
    }
  }
  const last=looper.state.preview;
  looper.action('toggle');assert.equal(looper.state.preview,last);
  looper.resetClock();tick(0);looper.action('toggle');
  looper.input([144,66,88],0);for(let b=.25;b<4;b+=.125)tick(b);
  const resumed=observed(requests.at(-1)!);
  assert.equal(resumed.history.length,8);assert.equal(resumed.history.at(-1).turn,10);assert.ok(resumed.turn>10);
});

test('failed continuation leaves the sounding opening intact and the next round recovers on time',async()=>{
  const {looper,requests,output,tick}=harness('ai-call-response');
  looper.action('toggle');
  looper.input([144,55,90],2.95);looper.input([128,55,0],3.1);
  tick(3.2); // Late call, after the old prefetch window.
  assert.equal(requests.length,1);requests[0].push(note(68,2));
  tick(4);requests[1].fail(Error('offline'));
  await new Promise(resolve=>setImmediate(resolve));
  tick(5);assert.equal(looper.state.on,true);assert.equal(looper.state.status,'playing');
  assert.equal(output.some(e=>e[1]===128),false);
  tick(6);assert.deepEqual(output.at(-1),[6,128,68,0]);assert.equal(looper.state.status,'resting');
  tick(8);assert.equal(looper.state.status,'listening');
  looper.input([144,57,85],8.25);looper.input([128,57,0],9.5);
  tick(10.5);assert.equal(requests.length,3);
  const prior=observed(requests[2]).history.at(-1);
  assert.deepEqual(prior.reply.notes,[[0,68,2,100]]);
  requests[2].push(note(72,2));assert.equal(looper.state.error,undefined);
  tick(12);assert.deepEqual(output.at(-1),[12,144,72,100]);
});

test('an empty response is a rest and a silent call never starts another request',()=>{
  const {looper,requests,tick,output}=harness('ai-call-response');
  looper.action('toggle');looper.input([144,60,88],.2);looper.input([128,60,0],1.2);
  tick(2);requests[0].push({beats:2,notes:[]});
  tick(4);assert.equal(looper.state.status,'resting');
  requests[1].push({beats:2,notes:[]});tick(6);tick(8);tick(10);tick(12);
  assert.equal(looper.state.on,true);assert.equal(looper.state.status,'resting');
  assert.equal(requests.length,2);assert.deepEqual(output,[]);
});

test('overlapping streams play remaining onsets on the original clock', () => {
  const {looper, requests, tick, output} = harness('ai-call-response');
  looper.action('toggle');
  looper.input([144, 60, 100], 0.25);
  tick(2);
  looper.input([128, 60, 0], 3.5);
  tick(4);
  assert.equal(requests.length, 2);
  assert.ok(observed(requests[1]).callComplete);
  const latePhrase = (pitch: number): LooperPhrase => ({beats: 2, notes: [
    {at: 0, pitch, dur: 2, vel: 90}, {at: 1, pitch: pitch+1, dur: 1, vel: 90}
  ]});
  tick(4.5); requests[0].push(latePhrase(60));
  assert.ok(looper.state.requesting);
  tick(5); tick(6); tick(6.5); requests[1].push(latePhrase(70));
  tick(7); tick(8);
  assert.deepEqual(output, [[5,144,61,90],[6,128,61,0],[7,144,71,90],[8,128,71,0]]);
  assert.equal(requests.length, 2);
});

test('accompaniment counts six eighth notes, can cancel, and ignores warm-up MIDI', () => {
  const {looper, requests, tick} = harness('ai-accompaniment');
  tick(.2, {barBeats: 3, countInBeatUnit: .5});
  looper.action('toggle');
  assert.equal(looper.state.countRemaining, 6);
  tick(1);
  assert.equal(looper.state.countRemaining, 5);
  looper.action('toggle');
  tick(4);
  assert.equal(requests.length, 0);
  looper.action('toggle');
  tick(5, {bpm: 90});
  looper.input([144, 97, 99], 5);
  assert.equal(looper.state.countRemaining, 4);
  tick(6.99);
  assert.equal(requests.length, 0);
  tick(7);
  assert.equal(requests.length, 1);
  assert.doesNotMatch(requests[0].args.instruction, /144,97/);
  assert.equal(looper.state.countRemaining, undefined);
});
