import {test} from 'node:test';
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
test('Connect has a loadable translation module',async()=>{
 assert.ok(existsSync(new URL('../web/i18n.js',import.meta.url)),'missing translation module');
 const {resolveLocale,translate}=await import('../web/i18n.js');
 assert.equal(resolveLocale('en','zh-CN',['zh-CN']),'en');
 assert.equal(resolveLocale('unsupported','zh-CN',['en']),'zh-CN');
 assert.equal(resolveLocale(null,null,['de-DE','zh-TW']),'zh-CN');
 assert.equal(resolveLocale(null,null,['de-DE']),'en');
 assert.equal(translate('en','connectDevices'),'Connect devices');
 assert.equal(translate('zh-CN','connectDevices'),'连接设备');
 assert.equal(translate('en','moduleCount',{count:2}),'2 modules · Click a hexagon to view channel data');
});

test('locale changes persist, translate accessible text and tolerate blocked storage',async()=>{
 const {setLocale,initI18n,t}=await import('../web/i18n.js');
 const values=new Map(),label={dataset:{i18n:'connectDevices'},textContent:''};
 const accessible={dataset:{i18nAria:'theme'},setAttribute(key,value){this[key]=value;}};
 const selector={value:''},events=new EventTarget();let changes=0;
 events.addEventListener('localechange',()=>changes++);
 const originals=new Map(['document','localStorage','location','history'].map(key=>[key,Object.getOwnPropertyDescriptor(globalThis,key)]));
 try {
  globalThis.document={documentElement:{lang:''},getElementById:()=>selector,querySelectorAll:s=>s==='[data-i18n]'?[label]:[accessible],dispatchEvent:e=>events.dispatchEvent(e)};
  globalThis.localStorage={getItem:key=>values.get(key),setItem:(key,value)=>values.set(key,value)};
  globalThis.location={href:'http://localhost:8766/?locale=en'};
  globalThis.history={state:null,replaceState:(_state,_title,url)=>{location.href=String(url);}};
  initI18n();
  assert.equal(label.textContent,'Connect devices');assert.equal(accessible['aria-label'],'Toggle light/dark theme');
  assert.equal(document.documentElement.lang,'en');assert.equal(selector.value,'en');
  assert.equal(location.href,'http://localhost:8766/');
  setLocale('zh-CN');assert.equal(values.get('hexblocks-connect.locale'),'zh-CN');
  initI18n();assert.equal(t('connectDevices'),'连接设备');
  const before=changes;assert.equal(setLocale('invalid'),false);assert.equal(changes,before);
  Object.defineProperty(globalThis,'localStorage',{configurable:true,get(){throw Error('blocked');}});
  assert.equal(setLocale('en'),true);assert.equal(label.textContent,'Connect devices');
 } finally {for(const [key,descriptor] of originals){if(descriptor)Object.defineProperty(globalThis,key,descriptor);else delete globalThis[key];}}
});
