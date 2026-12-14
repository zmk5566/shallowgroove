import {readdir,rm} from 'node:fs/promises';
import {join} from 'node:path';

// Prepared runtimes from earlier versions may still contain pyserial.
// Only trim the build's copied runtime; never mutate the developer environment.
export async function pruneSerialRuntime(runtime){
 const packages=join(runtime,'Lib/site-packages');
 for(const name of await readdir(packages)){
  if(name==='serial'||/^pyserial-.*\.dist-info$/.test(name))await rm(join(packages,name),{recursive:true,force:true});
 }
 for(const name of ['pyserial-miniterm.exe','pyserial-ports.exe'])await rm(join(runtime,'Scripts',name),{force:true});
}
