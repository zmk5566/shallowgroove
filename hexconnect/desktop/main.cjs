const {app,BrowserWindow,dialog}=require('electron');
const {spawn}=require('node:child_process');
const {join}=require('node:path');
let backend,window,stopping=false;
const smoke=process.env.HEXBLOCKS_SMOKE==='1';
if(smoke)app.setPath('userData',join(app.getPath('temp'),'hexblocks-smoke-'+process.pid));
if(!app.requestSingleInstanceLock())app.quit();
else{
 app.on('second-instance',()=>{window?.show();window?.focus();});
 app.whenReady().then(()=>{
  const service=join(process.resourcesPath,'service');
  const windows=process.platform==='win32';
  const executable=windows?join(service,'python/python.exe'):join(service,'backend/connect-backend/connect-backend');
  const args=[...(windows?[join(service,'desktop/launcher.py')]:[]),'--hexblocks-source',join(service,'shared/frontend/bridge')];
  if(smoke)args.push('--sim','--server','');
  backend=spawn(executable,args,{cwd:service,windowsHide:true,env:{...process.env,PYTHONUNBUFFERED:'1',PYTHONUTF8:'1'},stdio:['pipe','pipe','pipe']});
  let output='',errors='',ready=false;
  const timer=setTimeout(()=>{dialog.showErrorBox('Hexblocks Connect','启动超时');app.quit();},30000);
  backend.stderr.on('data',data=>{errors=(errors+data).slice(-3000);});
  backend.once('error',error=>{clearTimeout(timer);dialog.showErrorBox('Hexblocks Connect',error.message);app.quit();});
  backend.once('exit',code=>{clearTimeout(timer);if(!stopping){dialog.showErrorBox('Hexblocks Connect',`后台服务退出 (${code})\n${errors}`);app.quit();}});
  backend.stdout.on('data',async data=>{
   output+=data.toString();let index;
   while((index=output.indexOf('\n'))>=0){
    const line=output.slice(0,index).trim();output=output.slice(index+1);
    if(ready||!line.startsWith('HEXBLOCKS_READY '))continue;
    ready=true;clearTimeout(timer);
    try{
     const {port}=JSON.parse(line.slice('HEXBLOCKS_READY '.length));
     const origin=`http://127.0.0.1:${port}`;
     window=new BrowserWindow({title:'Hexblocks Connect',width:1280,height:820,minWidth:960,minHeight:640,webPreferences:{nodeIntegration:false,contextIsolation:true,sandbox:true}});
     window.webContents.setWindowOpenHandler(()=>({action:'deny'}));
     window.webContents.on('will-navigate',(event,url)=>{if(new URL(url).origin!==origin)event.preventDefault();});
     await window.loadURL(origin);
     if(smoke){
      const result=await window.webContents.executeJavaScript(`(async()=>{await new Promise(r=>setTimeout(r,700));const state=await fetch('/api/state').then(r=>r.json());return {port:location.port,modules:state.modules.length,sim:state.transport.kind,text:document.body.innerText.slice(0,300),theme:(await fetch('/theme.css')).status};})()`);
      require('node:fs').writeFileSync(process.env.HEXBLOCKS_SMOKE_OUTPUT,JSON.stringify({...result,backendPid:backend.pid}));app.quit();
     }
    }catch(error){dialog.showErrorBox('Hexblocks Connect',String(error));app.quit();}
   }
  });
 });
 app.on('window-all-closed',()=>app.quit());
 app.on('before-quit',event=>{
  if(backend?.pid&&backend.exitCode===null&&!stopping){
   event.preventDefault();stopping=true;
   backend.stdin.end();
   const timer=setTimeout(()=>{backend.kill();app.exit();},4000);
   backend.once('exit',()=>{clearTimeout(timer);app.exit();});
  }
 });
}
