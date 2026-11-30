import assert from 'node:assert/strict';
import {test} from 'node:test';
import {mkdtemp,readFile,writeFile,rm,symlink,stat} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Client} from '@modelcontextprotocol/client';
import {StdioClientTransport} from '@modelcontextprotocol/client/stdio';
import {readDocument} from '../src/model/project-files.ts';

test('external MCP client edits, saves, reopens and renders an arrangement without Electron',async t=>{
 const dir=await mkdtemp(join(tmpdir(),'sg-headless-'));
 t.after(()=>rm(dir,{recursive:true,force:true}));
 const client=new Client({name:'external-agent',version:'1'});
 await client.connect(new StdioClientTransport({command:process.execPath,args:['headless/cli.mjs','--workspace',dir,'mcp']}));
 t.after(()=>client.close());
 async function run(name:string,args:Record<string,unknown>){
  const r=await client.callTool({name,arguments:args});
  const text=(r.content as {text:string}[])[0].text;
  if(r.isError)throw Error(text);
  return JSON.parse(text);
 }
 assert.ok((await client.listTools()).tools.some(tool=>tool.name==='edit_project'));
 const empty=await run('create_project',{name:'Test',output:'source.json'});
 const {range}=await run('inspect_project',{project:empty.path,bar:9});
 assert.equal(range.startTick,15360);
 const wav=Buffer.alloc(44+8000*2*2);
 wav.write('RIFF');wav.writeUInt32LE(wav.length-8,4);wav.write('WAVEfmt ',8);wav.writeUInt32LE(16,16);
 wav.writeUInt16LE(1,20);wav.writeUInt16LE(1,22);wav.writeUInt32LE(8000,24);wav.writeUInt32LE(16000,28);wav.writeUInt16LE(2,32);wav.writeUInt16LE(16,34);
 wav.write('data',36);wav.writeUInt32LE(wav.length-44,40);
 for(let i=44;i<wav.length;i+=2)wav.writeInt16LE(8192,i);
 await writeFile(join(dir,'take.wav'),wav);
 const edits=[
  {action:'add_track',trackId:'recording',trackType:'audio'},
  {action:'import_audio',trackId:'recording',path:'take.wav',startTick:range.startTick},
  {action:'edit_audio',trackId:'recording',edit:{op:'mute',startTick:range.startTick,endTick:range.startTick+960}},
  {action:'add_notes',trackId:empty.tracks[0].id,notes:[{pitch:60,velocity:90,startTick:0,durationTicks:240}]}
 ];
 await run('edit_project',{project:empty.path,output:'song.json',edits});
 const reopened=readDocument(await readFile(join(dir,'song.json'),'utf8'));
 assert.equal(reopened.history.entries.length,1);
 assert.equal(reopened.session.project.tracks[1].audioClips![0].muted,true);
 assert.equal((await run('inspect_project',{project:'song.json',trackId:empty.tracks[0].id})).midi.total,1);
 const out=await run('render_wav',{project:'song.json',output:'mix.wav',sampleRate:8000,bitDepth:16});
 const data=await readFile(join(dir,out.path));
 assert.equal(data.toString('ascii',8,12),'WAVE');
 const at=(s:number)=>data.readInt16LE(44+Math.round(s*8000)*4);
 assert.equal(at(16.5),0);
 assert.ok(at(17.5)>1000);
 assert.ok(data.subarray(44,44+8000).some(n=>n!==0),'synth note is audible');
 await assert.rejects(run('edit_project',{project:empty.path,output:empty.path,edits}),/exist/i);
 await assert.rejects(run('edit_project',{project:empty.path,output:'bad.json',edits:[edits[0],{...edits[1],trackId:'missing'}]}));
 await assert.rejects(stat(join(dir,'bad.json')), {code:'ENOENT'});
 await assert.rejects(run('inspect_project',{project:'../outside.json'}),/outside/);
 if(process.platform!=='win32'){
  await symlink(tmpdir(),join(dir,'other'));
  await assert.rejects(run('create_project',{name:'Escape',output:'other/escape.json'}),/outside/);
 }
});
