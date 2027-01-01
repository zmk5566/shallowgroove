import {useRef,useState} from 'react';

type TestResult={
 ok:boolean;
 reason?:'invalid'|'auth'|'network';
 error?:string;
 normalizedUrl?:string;
 serverName?:string;
 serverVersion?:string;
 protocolVersion?:string;
 toolCount?:number;
};

export function ComputeSettings({zh,welcome=false}:{zh:boolean;welcome?:boolean}){
 const dialog=useRef<HTMLDialogElement>(null);
 const [url,setUrl]=useState('');
 const [tokenInput,setTokenInput]=useState('');
 const [clearToken,setClearToken]=useState(false);
 const [savedUrl,setSavedUrl]=useState('');
 const [hasToken,setHasToken]=useState(false);
 const [source,setSource]=useState<'user'|'environment'|'none'>('none');
 const [clientToken,setClientToken]=useState('');
 const [busy,setBusy]=useState(false);
 const [statusText,setStatusText]=useState('');
 const [probe,setProbe]=useState<TestResult|null>(null);

 async function loadStatus(){
  const res=await fetch('/api/assistant/status');
  if(!res.ok)throw Error('HTTP '+res.status);
  const data=await res.json();
  setClientToken(data.token??'');
  setSavedUrl(data.computeUrl??'');
  setUrl(data.computeUrl??'');
  setHasToken(Boolean(data.computeHasToken));
  setSource(data.computeSource??'none');
  setTokenInput('');
  setClearToken(false);
  return data;
 }

 async function open(){
  setStatusText('');
  setProbe(null);
  dialog.current?.showModal();
  try{
   await loadStatus();
  }catch(e){
   setStatusText((zh?'无法读取远程服务状态：':'Could not read remote server status: ')+String(e));
  }
 }

 async function runTest(targetUrl:string):Promise<TestResult>{
  const useSavedToken=!tokenInput.trim()&&!clearToken&&hasToken;
  const res=await fetch('/api/assistant/compute-test',{
   method:'POST',
   headers:{'Content-Type':'application/json','X-Shallowgroove-Token':clientToken},
   body:JSON.stringify({url:targetUrl,token:clearToken?'':tokenInput.trim(),useSavedToken}),
  });
  const data:TestResult=await res.json();
  setProbe(data);
  if(!data.ok){
   setStatusText(data.error??(zh?'连接测试失败':'Connection test failed'));
  }else{
   const ver=data.serverVersion?` v${data.serverVersion}`:'';
   const count=typeof data.toolCount==='number'?data.toolCount:0;
   setStatusText(
    zh
     ?`连接成功 · ${data.serverName??'MCP 服务'}${ver} · 已发现 ${count} 个远程工具`
     :`Connected · ${data.serverName??'MCP Server'}${ver} · ${count} remote tools discovered`
   );
  }
  return data;
 }

 async function handleTest(){
  setBusy(true);setStatusText('');
  try{
   await runTest(url.trim());
  }catch(e){
   setStatusText(String(e));
  }finally{setBusy(false);}
 }

 async function handleSave(){
  const trimmed=url.trim();
  if(!trimmed)return;
  setBusy(true);setStatusText('');
  try{
   const tested=await runTest(trimmed);
   if(!tested.ok)return;
   const keepExistingToken=!tokenInput.trim()&&!clearToken&&hasToken;
   const saveRes=await fetch('/api/assistant/compute-config',{
    method:'POST',
    headers:{'Content-Type':'application/json','X-Shallowgroove-Token':clientToken},
    body:JSON.stringify({
     url:tested.normalizedUrl??trimmed,
     token:clearToken?'':tokenInput.trim(),
     keepExistingToken,
    }),
   });
   const saved=await saveRes.json();
   if(!saveRes.ok||!saved.ok)throw Error(saved.error??`HTTP ${saveRes.status}`);
   setSavedUrl(saved.computeUrl??'');
   setUrl(saved.computeUrl??'');
   setHasToken(Boolean(saved.computeHasToken));
   setSource(saved.computeSource??'user');
   setTokenInput('');
   setClearToken(false);
   setStatusText(zh?'已验证并保存，下一条对话自动加载远程工具。':'Verified and saved. Remote tools load automatically on the next message.');
   window.dispatchEvent(new Event('shallowgroove-key-changed'));
  }catch(e){
   setStatusText(String(e));
  }finally{setBusy(false);}
 }

 async function handleRemove(){
  setBusy(true);setStatusText('');setProbe(null);
  try{
   const res=await fetch('/api/assistant/compute-config',{
    method:'POST',
    headers:{'Content-Type':'application/json','X-Shallowgroove-Token':clientToken},
    body:JSON.stringify({url:null}),
   });
   const data=await res.json();
   if(!res.ok||!data.ok)throw Error(data.error??`HTTP ${res.status}`);
   setSavedUrl(data.computeUrl??'');
   setUrl(data.computeUrl??'');
   setHasToken(Boolean(data.computeHasToken));
   setSource(data.computeSource??'none');
   setTokenInput('');
   setClearToken(false);
   setStatusText(zh?'已移除保存的远程服务配置。':'Removed saved remote server settings.');
   window.dispatchEvent(new Event('shallowgroove-key-changed'));
  }catch(e){
   setStatusText(String(e));
  }finally{setBusy(false);}
 }

 return <>
  <button type="button" onClick={()=>void open()} title={savedUrl||(zh?'配置远程音频 MCP 服务地址':'Configure remote audio MCP server')}>
   {welcome?(zh?'远程算力（可选）':'Remote MCP (optional)'):(zh?'远程算力':'Remote MCP')}
  </button>
  <dialog ref={dialog} className="project-dialog deepseek-settings" aria-label={zh?'远程音频 MCP 服务设置':'Remote audio MCP settings'} onCancel={e=>{if(busy)e.preventDefault();}}>
   <h2>{zh?'远程音频算力服务（MCP）':'Remote Audio Compute (MCP)'}</h2>
   <p>
    {source==='user'
     ?(zh?`当前已连接（个人配置）：${savedUrl}`:`Connected (saved): ${savedUrl}`)
     :source==='environment'
      ?(zh?`当前使用环境变量配置：${savedUrl}`:`Using environment config: ${savedUrl}`)
      :(zh?'填写支持 Streamable HTTP 的远程音频 MCP 服务地址与可选口令，连接后助手将自动发现服务端工具。':'Enter a Streamable HTTP remote audio MCP server URL and optional Bearer token. Connected tools are discovered automatically.')}
   </p>
   <form onSubmit={e=>{e.preventDefault();void handleSave();}}>
    <label>
     {zh?'服务地址（URL）':'Server URL'}
     <input
      type="url"
      value={url}
      placeholder="https://audio.example.com/mcp"
      autoComplete="off"
      spellCheck={false}
      disabled={busy}
      maxLength={512}
      onChange={e=>setUrl(e.target.value)}
     />
    </label>
    <label>
     {zh?'访问口令（Bearer Token，可选）':'Bearer Token (optional)'}
     <input
      type="password"
      value={tokenInput}
      placeholder={hasToken&&!clearToken?(zh?'已保存口令（留空保持不变）':'Saved token (leave blank to keep)'):(zh?'若服务端未设口令可留空':'Leave blank if server has no token')}
      autoComplete="off"
      spellCheck={false}
      disabled={busy}
      maxLength={512}
      onChange={e=>{setTokenInput(e.target.value);if(e.target.value)setClearToken(false);}}
     />
    </label>
    {hasToken&&(
     <label style={{display:'flex',alignItems:'center',gap:'6px',fontSize:'0.85em'}}>
      <input type="checkbox" checked={clearToken} disabled={busy} onChange={e=>{setClearToken(e.target.checked);if(e.target.checked)setTokenInput('');}}/>
      {zh?'清除已保存的口令':'Clear saved token'}
     </label>
    )}
    {statusText&&<p role="status">{statusText}</p>}
    {probe?.ok&&probe.protocolVersion&&(
     <small style={{display:'block',opacity:0.8,marginBottom:'8px'}}>
      MCP {probe.protocolVersion} · {probe.normalizedUrl}
     </small>
    )}
    <div className="project-dialog-actions">
     <button type="button" disabled={busy||!url.trim()} onClick={()=>void handleTest()}>{zh?'测试连接':'Test'}</button>
     {source==='user'&&<button type="button" disabled={busy} onClick={()=>void handleRemove()}>{zh?'移除配置':'Remove'}</button>}
     <button type="button" disabled={busy} onClick={()=>dialog.current?.close()}>{zh?'关闭':'Close'}</button>
     <button className="primary" disabled={busy||!url.trim()}>{busy?(zh?'连接中…':'Testing…'):(zh?'测试并保存':'Test and save')}</button>
    </div>
   </form>
  </dialog>
 </>;
}
