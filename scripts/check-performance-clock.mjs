import {build} from 'vite';
import assert from 'node:assert/strict';
import {mock} from 'node:test';

const bundle=await build({configFile:false,logLevel:'error',build:{write:false,minify:false,rolldownOptions:{output:{codeSplitting:false}},lib:{entry:'src/audio/engine.ts',formats:['es']}}});
try {
 const {AudioEngine}=await import('data:text/javascript;base64,'+Buffer.from(bundle[0].output[0].code).toString('base64'));
 let ms=0;
 mock.method(performance,'now',()=>ms);
 globalThis.window={clearInterval(){},clearTimeout(){},setInterval(){return 1;}};
 const engine=new AudioEngine();
 engine.project={timing:{ppqn:480,end_tick:9600,default_tempo_us_per_quarter:500000},tracks:[],global_events:[{kind:'meta',type:88,tick:0,order:0,data:[3,3]}]};
 assert.deepEqual(engine.readPerformanceClock(),{running:false,bpm:120,numerator:3,denominator:8,beat:0});
 const clicks=[];
 engine.context={
  state:'running',get currentTime(){return ms/1000;},
  createGain(){return {gain:{setValueAtTime(){},exponentialRampToValueAtTime(){}},connect(){}};},
  createOscillator(){return {
   frequency:{value:0},connect(gain){return gain;},
   start(time){this.startTime=time;clicks.push(this);},stop(time){this.stopTime=time;}
  };}
 };
 engine.setMetronome(true);
 engine.setPerformanceDsp(true);
 assert.equal(clicks[0].frequency.value,1500);
 ms=210;
 engine.syncPerformanceClock();
 assert.equal(clicks[1].startTime,.25);
 engine.resetPerformanceClock();
 assert.equal(clicks[1].stopTime,undefined);
 assert.equal(clicks[2].startTime,.21);
 assert.equal(clicks[2].frequency.value,1500);
 assert.equal(engine.readPerformanceClock().beat,0);
 ms=310;
 engine.setPerformanceBpm(60);
 assert.equal(engine.readPerformanceClock().beat,.2);
 ms=560;
 engine.syncPerformanceClock();
 assert.ok(Math.abs(clicks[3].startTime-.61)<1e-6);
 engine.setMetronome(false);
 engine.resetPerformanceClock();
 assert.equal(clicks.length,4);
 const tap=at=>{ms=at;engine.tapPerformanceClock(at);};
 tap(1000);tap(1490);
 assert.equal(engine.bpm,60);
 assert.equal(engine.readPerformanceClock().tap.bpm,122.45);
 ms=2000;
 const position=engine.performanceBeat;
 tap(ms);assert.equal(engine.bpm,120);assert.equal(engine.performanceBeat,position);
 engine.setPerformanceBpm(60);assert.equal(engine.bpm,120);
 tap(2700);tap(3200);assert.equal(engine.bpm,118.81);
 engine.setPerformanceBpm(90);assert.equal(engine.bpm,90);
 tap(6500);assert.equal(engine.readPerformanceClock().tap.count,1);assert.equal(engine.bpm,90);
 ms=9501;assert.equal(engine.readPerformanceClock().tap,undefined);
 console.log('Tap threshold, four-interval trimmed mean, idle timeout, phase and mapped tempo takeover passed.');
 console.log('Web engine reset, meter, tempo continuity, pending clicks and muted reset passed.');
} finally {mock.restoreAll();}
