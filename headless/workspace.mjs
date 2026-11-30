import {basename,dirname,extname,isAbsolute,join,relative,resolve,sep} from 'node:path';
import {link,mkdtemp,readFile,readdir,realpath,rm,stat,writeFile} from 'node:fs/promises';
import Ajv from 'ajv';
import {emptyProject,readDocument} from '../src/model/project-files.ts';
import {packFile,validateSession} from '../src/model/session.ts';
import {meterMap,barRange} from '../src/model/meter.ts';
import {inspectNotes} from '../src/model/notes.ts';
import {applyEdit,editSchemas} from './edits.mjs';

const pathField={type:'string',minLength:1,description:'Path within the configured music workspace.'};
const integer={type:'integer',minimum:0};
function tool(name,description,properties,required){
 return {name,description,inputSchema:{type:'object',properties,required,additionalProperties:false}};
}
export const tools=[
 tool('list_files','List a workspace directory to find project folders, project JSON and WAV files.',{directory:pathField},[]),
 tool('create_project','Create a desktop-compatible project with one synth track at a new JSON path.',{output:pathField,name:{type:'string',minLength:1,maxLength:200}},['output','name']),
 tool('inspect_project','Open a saved project JSON or project folder. Read track IDs, audio clips, meter, and optional bar bounds or MIDI notes.',{project:pathField,bar:{type:'integer',minimum:1},trackId:{type:'string'},offset:integer,limit:{type:'integer',minimum:1,maximum:512}},['project']),
 tool('edit_project','Apply an ordered batch atomically and save as a new JSON file. Use returned path for subsequent edits. Ticks are absolute and zero-based. Inspect a one-based bar to get its tick range.',{project:pathField,output:pathField,edits:{type:'array',minItems:1,items:{oneOf:editSchemas}}},['project','output','edits']),
 tool('render_wav','Render saved arrangement, audio, MIDI, effects and automation to a new stereo WAV.',{project:pathField,output:pathField,sampleRate:{type:'integer',minimum:8000,maximum:384000},bitDepth:{enum:[16,24]}},['project','output'])
];
const ajv=new Ajv({strict:false});
const validators=new Map(tools.map(t=>[t.name,ajv.compile(t.inputSchema)]));
function overview(session){
 const p=session.project;
 return {title:p.title,timing:p.timing,meter:meterMap(p),tracks:p.tracks.map(t=>({id:t.id,name:t.name,kind:t.kind??'synth',gain:t.gain,mute:t.mute,solo:t.solo,pan:t.pan,audioClips:t.audioClips??[],clipRefs:t.clipRefs??[]}))};
}
export async function createWorkspace(directory){
 const root=await realpath(directory);
 if(!(await stat(root)).isDirectory())throw Error('Workspace must be a directory');
 function inside(path){
  const rel=relative(root,path);
  if(isAbsolute(rel)||rel==='..'||rel.startsWith('..'+sep))throw Error('Path is outside the music workspace');
  return path;
 }
 const existing=async path=>inside(await realpath(inside(resolve(root,path))));
 async function read(path){
  let file=await existing(path);
  if((await stat(file)).isDirectory())file=await existing(join(file,'project.json'));
  const text=await readFile(file,'utf8');
  return {text,...readDocument(text)};
 }
 async function publish(path,extension,produce){
  const target=inside(resolve(root,path));
  if(extname(target).toLowerCase()!==extension)throw Error('Output must end in '+extension);
  const parent=await existing(dirname(target)),out=join(parent,basename(target));
  const dir=await mkdtemp(join(parent,'.sg-output-'));
  try{
   const tmp=join(dir,'output'+extension);
   const result=await produce(tmp);
   // Only publish complete output; two simultaneous writers cannot overwrite each other.
   await link(tmp,out);
   return {...result,path:relative(root,out)};
  }finally{await rm(dir,{recursive:true,force:true});}
 }
 return async function call(name,args={}){
  const validate=validators.get(name);
  if(!validate)throw Error('Unknown tool '+name);
  if(!validate(args))throw Error(ajv.errorsText(validate.errors));
  if(name==='list_files'){
   const dir=await existing(args.directory??'.');
   return {directory:relative(root,dir)||'.',entries:(await readdir(dir,{withFileTypes:true})).filter(e=>!e.name.startsWith('.')&&(e.isDirectory()||e.isFile()&&/\.(wav|json)$/i.test(e.name))).map(e=>({name:e.name,type:e.isDirectory()?'directory':'file'}))};
  }
  if(name==='create_project'){
   const project=emptyProject();project.title=args.name.trim();
   if(!project.title)throw Error('Provide a project name');
   const code=await readFile(new URL('../src/audio/synth.dsp',import.meta.url),'utf8');
   const session={project,voices:[{code,values:{},basePan:0,trim:1}],chains:[[],[],[],[]],sends:[{delay:0,reverb:0}],buses:Array.from({length:3},()=>({level:1,muted:false}))};
   return publish(args.output,'.json',async tmp=>{validateSession(session);await writeFile(tmp,JSON.stringify({...packFile(session),name:project.title}));return overview(session);});
  }
  const {text,session,history}=await read(args.project);
  if(name==='inspect_project'){
   const p=session.project,result=overview(session);
   if(args.bar)result.range=barRange(p,args.bar);
   if(args.trackId!==undefined){
    const i=p.tracks.findIndex(t=>t.id===args.trackId);
    if(i<0)throw Error('Unknown track ID');
    if(p.tracks[i].kind!=='audio')result.midi=inspectNotes(p,i,args);
   }
   return result;
  }
  if(name==='render_wav'){
   const {renderSession}=await import('./render.mjs');
   return publish(args.output,'.wav',async path=>{
    const rendered=await renderSession(session,{path,sampleRate:args.sampleRate??48000,bitDepth:args.bitDepth??24});
    return {backend:rendered.backend,frames:rendered.frames,sampleRate:args.sampleRate??48000,bitDepth:args.bitDepth??24};
   });
  }
  let draft=structuredClone(session);
  for(const edit of args.edits){
   const command=edit.action==='import_audio'?{...edit,path:await existing(edit.path)}:edit;
   draft=await applyEdit(draft,command);
  }
  validateSession(draft);
  history.push(session,draft,'Headless · '+args.edits.map(e=>e.action).join(', '),'assistant');
  const {name:projectName,editor,conversation,sharedConversation,versionSource}=JSON.parse(text);
  const encoded=JSON.stringify({...packFile(draft,history,conversation),name:projectName,editor,sharedConversation,versionSource});
  return publish(args.output,'.json',async tmp=>{await writeFile(tmp,encoded);return overview(draft);});
 };
}
