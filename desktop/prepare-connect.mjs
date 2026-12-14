import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {mkdir,cp,copyFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

function firstExisting(candidates){
 return candidates.find(p=>p&&existsSync(p));
}

function findHostPython(){
 for(const cmd of [process.env.SG_CONNECT_PYTHON,process.platform==='win32'?'python':'python3','python3','python'].filter(Boolean)){
  try{
   execFileSync(cmd,['--version'],{stdio:'ignore'});
   return cmd;
  }catch{}
 }
 throw Error('Python 3 is required to prepare the bundled Hexblocks Connect runtime (set SG_CONNECT_PYTHON or install python3).');
}

export async function prepareConnect(stage,platform){
 if(process.env.SG_CONNECT_SERVICE){
  const service=resolve(stage,'connect-service');
  await cp(process.env.SG_CONNECT_SERVICE,service,{recursive:true,verbatimSymlinks:true});
  return service;
 }
 const repoRoot=resolve(import.meta.dirname,'..');
 const workspace=resolve(repoRoot,'..');
 const root=firstExisting([
  resolve(repoRoot,'hexconnect'),
  resolve(workspace,'hexblocks_connect'),
 ]);
 if(!root)throw Error('Hexblocks Connect sources not found (expected ./hexconnect or ../hexblocks_connect)');

 const shared=firstExisting([
  resolve(root,'shared/frontend'),
  resolve(workspace,'hexblocks/frontend'),
  resolve(workspace,'Hexblocks/frontend'),
 ]);
 if(!shared)throw Error('Hexblocks shared bridge sources not found (expected ./hexconnect/shared/frontend or ../hexblocks/frontend)');

 const service=resolve(stage,'connect-service');
 await mkdir(resolve(service,'shared/frontend/bridge'),{recursive:true});
 await mkdir(resolve(service,'shared/frontend/css'),{recursive:true});
 for(const file of ['transport.py','serial_io.py','wb_protocol.py','wb_descriptor.py','source_manager.py']){
  await copyFile(resolve(shared,'bridge',file),resolve(service,'shared/frontend/bridge',file));
 }
 await copyFile(resolve(shared,'channel_catalog.json'),resolve(service,'shared/frontend/channel_catalog.json'));
 await copyFile(resolve(shared,'css/theme.css'),resolve(service,'shared/frontend/css/theme.css'));

 if(platform==='darwin'){
  const python=firstExisting([
   process.env.SG_CONNECT_PYTHON,
   resolve(root,'.venv/bin/python'),
   resolve(workspace,'hexblocks_connect/.venv/bin/python'),
  ])||findHostPython();
  execFileSync(python,[
   '-m','PyInstaller','--noconfirm','--clean','--onedir','--name','connect-backend',
   '--distpath',resolve(service,'backend'),
   '--workpath',resolve(stage,'pybuild'),
   '--specpath',stage,
   '--paths',root,
   '--paths',resolve(root,'desktop'),
   '--paths',resolve(shared,'bridge'),
   '--hidden-import','transport',
   '--hidden-import','serial_io',
   '--hidden-import','wb_protocol',
   '--hidden-import','wb_descriptor',
   '--hidden-import','source_manager',
   '--exclude-module','serial',
   '--collect-all','bleak',
   '--add-data',`${resolve(root,'web')}:web`,
   resolve(root,'desktop/launcher.py'),
  ],{cwd:root,stdio:'inherit'});
 }else{
  let winPython=firstExisting([
   process.env.SG_CONNECT_WIN_PYTHON,
   resolve(root,'release/python-win'),
   resolve(workspace,'hexblocks_connect/release/python-win'),
  ]);
  if(!winPython||!existsSync(resolve(winPython,'python.exe'))){
   if(process.platform==='win32'){
    const hostPy=findHostPython();
    execFileSync(hostPy,[resolve(root,'desktop/prepare-windows.py')],{cwd:root,stdio:'inherit'});
    winPython=resolve(root,'release/python-win');
   }else{
    throw Error(`Prepared Windows Python runtime not found at ${resolve(root,'release/python-win')}. Run "python3 hexconnect/desktop/prepare-windows.py" or set SG_CONNECT_WIN_PYTHON.`);
   }
  }
  await cp(winPython,resolve(service,'python'),{recursive:true,dereference:true});
  const {pruneSerialRuntime}=await import(pathToFileURL(resolve(root,'desktop/prune-python.mjs')).href);
  await pruneSerialRuntime(resolve(service,'python'));
  await copyFile(resolve(root,'connect.py'),resolve(service,'connect.py'));
  await cp(resolve(root,'web'),resolve(service,'web'),{recursive:true});
  await mkdir(resolve(service,'desktop'),{recursive:true});
  for(const file of ['launcher.py','smoke.py'])await copyFile(resolve(root,'desktop',file),resolve(service,'desktop',file));
 }
 return service;
}
