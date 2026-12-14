import {pruneSerialRuntime} from './prune-python.mjs';
import {packager} from '@electron/packager';
import {build,Platform,Arch} from 'electron-builder';
import {execFileSync} from 'node:child_process';
import {mkdir,cp,copyFile,writeFile,rm} from 'node:fs/promises';
import {resolve} from 'node:path';
import {existsSync} from 'node:fs';
const root=resolve(import.meta.dirname,'..');
const platform=process.argv[2];if(!['darwin','win32'].includes(platform))throw Error('Specify darwin or win32');
const stage=resolve(root,'release/stage-'+platform),app=resolve(stage,'app'),service=resolve(stage,'service');
await mkdir(resolve(app,'desktop'),{recursive:true});await mkdir(resolve(service,'shared/frontend/bridge'),{recursive:true});await mkdir(resolve(service,'shared/frontend/css'),{recursive:true});
await writeFile(resolve(app,'package.json'),JSON.stringify({name:'hexblocks-connect',version:'0.1.0',main:'desktop/main.cjs'}));
await copyFile(resolve(root,'desktop/main.cjs'),resolve(app,'desktop/main.cjs'));
const sharedCandidates=[resolve(root,'shared/frontend'),resolve(root,'../hexblocks/frontend'),resolve(root,'../Hexblocks/frontend'),resolve(root,'../../hexblocks/frontend'),resolve(root,'../../Hexblocks/frontend')];
const shared=sharedCandidates.find(dir=>existsSync(resolve(dir,'bridge/wb_protocol.py')));
if(!shared)throw Error(`Hexblocks shared frontend not found in: ${sharedCandidates.join(', ')}`);
for(const file of ['transport.py','serial_io.py','wb_protocol.py','wb_descriptor.py','source_manager.py'])await copyFile(resolve(shared,'bridge',file),resolve(service,'shared/frontend/bridge',file));
await copyFile(resolve(shared,'channel_catalog.json'),resolve(service,'shared/frontend/channel_catalog.json'));
await copyFile(resolve(shared,'css/theme.css'),resolve(service,'shared/frontend/css/theme.css'));
if(platform==='darwin'){
 execFileSync(resolve(root,'.venv/bin/python'),['-m','PyInstaller','--noconfirm','--clean','--onedir','--name','connect-backend','--distpath',resolve(service,'backend'),'--workpath',resolve(stage,'pybuild'),'--specpath',stage,'--paths',root,'--paths',resolve(root,'desktop'),'--paths',resolve(shared,'bridge'),'--hidden-import','transport','--hidden-import','serial_io','--hidden-import','wb_protocol','--hidden-import','wb_descriptor','--hidden-import','source_manager','--exclude-module','serial','--collect-all','bleak','--add-data',`${resolve(root,'web')}:web`,resolve(root,'desktop/launcher.py')],{cwd:root,stdio:'inherit'});
}else{
 await cp(resolve(root,'release/python-win'),resolve(service,'python'),{recursive:true,dereference:true});
 await pruneSerialRuntime(resolve(service,'python'));
 await copyFile(resolve(root,'connect.py'),resolve(service,'connect.py'));
 await cp(resolve(root,'web'),resolve(service,'web'),{recursive:true});
 await mkdir(resolve(service,'desktop'),{recursive:true});
 for(const file of ['launcher.py','smoke.py'])await copyFile(resolve(root,'desktop',file),resolve(service,'desktop',file));
}
const paths=await packager({dir:app,out:resolve(root,'release/apps'),name:'Hexblocks Connect',platform,arch:platform==='darwin'?'arm64':'x64',electronVersion:'45.2.3',appBundleId:'local.hexblocks.connect',asar:false,overwrite:true,prune:false,extraResource:[service],extendInfo:{NSBluetoothAlwaysUsageDescription:'Hexblocks Connect uses Bluetooth to connect your Hexblocks Hub.',NSBluetoothPeripheralUsageDescription:'Hexblocks Connect uses Bluetooth to connect your Hexblocks Hub.'}});
if(platform==='darwin'){
 const bundle=resolve(paths[0],'Hexblocks Connect.app');
 const bundledService=resolve(bundle,'Contents/Resources/service');
 await rm(bundledService,{recursive:true,force:true});
 await cp(service,bundledService,{recursive:true,verbatimSymlinks:true});
 execFileSync('/usr/bin/codesign',['--force','--deep','--sign','-',bundle]);
 execFileSync('/usr/bin/codesign',['--verify','--deep','--strict',bundle]);
 const zip=resolve(root,'release/HexblocksConnect-macOS-arm64.zip');
 execFileSync('/usr/bin/ditto',['-c','-k','--sequesterRsrc','--keepParent',bundle,zip]);console.log(zip);
}else if(!process.argv.includes('--portable')){
 await writeFile(resolve(paths[0],'使用说明.txt'),'请先完整解压到较短目录，例如 C:\\HexblocksConnect，然后双击 Hexblocks Connect.exe。不要只移动 exe；无需安装 Python。\r\n默认连接 ws://127.0.0.1:5198/hexblocks/ws。\r\n');
 execFileSync(resolve(root,'.venv/bin/python'),[resolve(root,'desktop/zip-windows.py'),paths[0],resolve(root,'release/HexblocksConnect-Windows-x64.zip')],{stdio:'inherit'});
}else{
 process.env.ELECTRON_BUILDER_COMPRESSION_LEVEL??='5';
 const artifacts=await build({projectDir:root,prepackaged:paths[0],targets:Platform.WINDOWS.createTarget(['portable'],Arch.x64),publish:'never',config:{appId:'local.hexblocks.connect',productName:'Hexblocks Connect',directories:{output:'release/portable'},win:{target:['portable'],signAndEditExecutable:false},portable:{artifactName:'HexblocksConnect-Portable.exe',requestExecutionLevel:'user',unpackDirName:true}}});
 for(const artifact of artifacts)console.log(artifact);
}
