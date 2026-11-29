import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createRequire} from 'node:module';
import {editAudioClips,insertAudioAsset,audioClipEndTick,pcm16Samples,validateAudioTracks} from '../src/model/audio-clips.ts';
import {emptyProject,readDocument,zipDocument,unzipDocument} from '../src/model/project-files.ts';
import {History, packFile, type Session} from '../src/model/session.ts';
import {withTempo} from '../src/model/tempo.ts';
import {tickToSeconds} from '../src/model/project.ts';
import type {AudioAsset} from '../src/model/project.ts';

const tree=createRequire(import.meta.url)('../desktop/music-tree.cjs');
const rate=8000;
function fixture(){
 const project=emptyProject(), track=project.tracks[0];
 track.kind='audio';project.timing.end_tick=1;
 const src=new Int16Array(rate*2);
 for(let i=0;i<src.length;i++)src[i]=i-8000;
 const asset:AudioAsset={name:'ramp.wav',channels:1,frames:src.length,sampleRate:rate,pcm:Buffer.from(src.buffer).toString('base64')};
 const clip=insertAudioAsset(project,track.id,asset,0);
 return {project,track,clip,asset,edit:(e:Parameters<typeof editAudioClips>[2])=>editAudioClips(project,track.id,e)};
}
test('selection cuts retain source offsets and ripple only moves following clips',()=>{
 const {project,track,edit}=fixture();
 assert.equal(project.timing.end_tick,1920);
 edit({op:'ripple',startTick:480,endTick:960});
 assert.deepEqual(track.audioClips!.map(c=>[c.startTick,c.offset,c.duration]),[[0,0,.5],[480,1,1]]);
 edit({op:'mute',startTick:720,endTick:960});
 assert.deepEqual(track.audioClips!.filter(c=>c.muted).map(c=>[c.offset,c.duration]),[[1.25,.25]]);
 edit({op:'join',startTick:0,endTick:1440});
 assert.equal(track.audioClips?.length,1);
 const joined=Object.values(project.audioAssets!);assert.equal(joined.length,1);
 const pcm=pcm16Samples(joined[0]);assert.equal(pcm.length,12000);
 assert.equal(pcm[3999],-4001);assert.equal(pcm[4000],0);
 assert.equal(pcm[5000],1000);assert.equal(pcm[7000],0);assert.equal(pcm[9000],5000);
 validateAudioTracks(project);
});
test('split across tempo change is lossless and original files are shared across tracks',()=>{
 const {project,clip,edit,track,asset}=fixture();
 project.global_events.push({tick:480,order:1,kind:'meta',type:81,data:[15,66,64]});
 edit({op:'split',clipId:clip.id,tick:720});
 assert.equal(track.audioClips![1].offset,1);
 assert.equal(audioClipEndTick(project,track.audioClips![1]),1200);
 const second={...track,audioClips:[],id:'other'};project.tracks.push(second);
 insertAudioAsset(project,second.id,asset,2400);
 assert.equal(Object.keys(project.audioAssets!).length,1);
 edit({op:'delete',startTick:0,endTick:1200});assert.equal(track.audioClips!.length,0);assert.equal(Object.keys(project.audioAssets!).length,1);
});
test('ZIP, split Git source and history retain PCM once and reject missing assets',()=>{
 const {project,track,clip,edit}=fixture();
 const session:Session={project,voices:[{code:'process=0;',basePan:0,trim:1,values:{}}],buses:Array(3).fill({level:1,muted:false}),sends:[{delay:0,reverb:0}],chains:[[],[],[],[]]};
 const before=structuredClone(session),h=new History();
 edit({op:'toggleMute',clipId:clip.id});h.push(before,session,'Mute','user');
 const doc=packFile(session,h);assert.equal(doc.audioPcm!.length,1);
 const text=JSON.stringify(doc);
 assert.deepEqual(readDocument(unzipDocument(zipDocument(text))).session,session);
 const files=tree.split(text);assert.equal([...files.keys()].filter(k=>k.startsWith('music/audio/')).length,1);
 assert.equal(files.get('music/project.json').includes('"pcm"'),false);
 assert.deepEqual(readDocument(tree.join(files)).session,session);
 track.audioClips![0].assetId='missing';assert.throws(()=>validateAudioTracks(project));
});

test('malformed assistant edits leave every clip and sample untouched',()=>{
 const {project,track,clip}=fixture(),before=structuredClone(project);
 for(const edit of [{op:'typo',startTick:0,endTick:1920},{op:'remove',startTick:0,endTick:1920},
   {op:'split',clipId:clip.id},{op:'delete',clipId:clip.id},{op:'delete',startTick:0},null]){
  assert.throws(()=>editAudioClips(project,track.id,edit as never));
  assert.deepEqual(project,before);
 }
});

test('faster global BPM keeps the entire audio take on the timeline',()=>{
 const {project,track,clip}=fixture();
 track.audioClips=[{...clip,startTick:480}];
 const fast=withTempo(project,240);
 assert.equal(fast.timing.end_tick,4320);
 assert.equal(tickToSeconds(fast,fast.timing.end_tick),.25+clip.duration);
 assert.equal(project.timing.end_tick,1920);
 const originalTempo=withTempo(fast,null);
 assert.equal(originalTempo.tracks[0].audioClips![0].duration,2);
 assert.ok(originalTempo.timing.end_tick>=audioClipEndTick(originalTempo,clip));
});

test('moving a trimmed audio clip keeps its identity, source range and length',()=>{
 const {project,track,clip,edit}=fixture();
 edit({op:'split',clipId:clip.id,tick:480});
 const tail=track.audioClips![1];
 edit({op:'move',clipId:tail.id,tick:2400});
 assert.deepEqual(track.audioClips![1],{...tail,startTick:2400});
 assert.equal(project.timing.end_tick,3840);
 edit({op:'move',clipId:tail.id,tick:0});
 assert.equal(track.audioClips![1].offset,.5);
 assert.throws(()=>edit({op:'move',clipId:tail.id,tick:-1}));
 assert.equal(track.audioClips![1].startTick,0);
});
