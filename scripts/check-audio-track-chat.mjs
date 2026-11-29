import assert from 'node:assert/strict';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {chromium,expect} from '@playwright/test';
import {createServer} from 'vite';

const dir=await mkdtemp(join(tmpdir(),'sg-audio-track-'));
process.env.SHALLOWGROOVE_DATA_DIR=dir;
const vite=await createServer({server:{host:'127.0.0.1',port:0}});
let browser;
try{
 await vite.listen();
 browser=await chromium.launch({channel:'chrome',args:['--autoplay-policy=no-user-gesture-required']});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[],acks=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/api/assistant/status',async route=>{
  const status=await route.fetch();
  await route.fulfill({json:{...await status.json(),configured:true}});
 });
 await page.route('**/api/assistant/turn',async route=>{
  const {attachments,context}=route.request().postDataJSON();
  let command;
  if(attachments.length){
   assert.equal(attachments[0].localAudio,undefined);
   const {attachmentId,durationSeconds}=JSON.parse(attachments[0].content);
   assert.equal(durationSeconds,1);
   command={action:'import_audio',attachmentId,startTick:480};
  }else{
   const clip=context.audioArrangement[0];
   command={action:'edit_audio',channel:clip.trackId,audioEdit:{op:'toggleMute',clipId:clip.id}};
  }
  await route.fulfill({contentType:'application/x-ndjson',body:JSON.stringify({type:'tool',id:'audio',command})+'\n'+JSON.stringify({type:'reply',text:'Done'})+'\n'});
 });
 await page.route('**/api/assistant/result',async route=>{
  acks.push(route.request().postDataJSON());await route.fulfill({json:{ok:true}});
 });
 await page.goto(vite.resolvedUrls.local[0]);
 await page.locator('.welcome-create').click();
 await page.locator('.add-track').click();
 await page.getByLabel('Track type').selectOption('audio');
 const dialog=page.locator('dialog[open]').filter({has:page.getByLabel('Track type')});
 await dialog.getByLabel('New track name').fill('Field recording');
 await dialog.getByRole('button').first().click();
 await expect(page.getByRole('group',{name:'Audio · Field recording'})).toBeVisible({timeout:90000});
 const wav=Buffer.alloc(44+16000);
 wav.write('RIFF');wav.writeUInt32LE(wav.length-8,4);wav.write('WAVEfmt ',8);wav.writeUInt32LE(16,16);
 wav.writeUInt16LE(1,20);wav.writeUInt16LE(1,22);wav.writeUInt32LE(8000,24);wav.writeUInt32LE(16000,28);
 wav.writeUInt16LE(2,32);wav.writeUInt16LE(16,34);wav.write('data',36);wav.writeUInt32LE(16000,40);
 for(let i=0;i<8000;i++)wav.writeInt16LE(Math.round(12000*Math.sin(i*2*Math.PI*220/8000)),44+2*i);
 await page.locator('.assistant-composer input[type=file]').setInputFiles({name:'tone.wav',mimeType:'audio/wav',buffer:wav});
 await expect(page.locator('.assistant-attachments')).toContainText('tone.wav');
 const send=page.locator('.assistant-composer button[type=submit]');
 await send.click();
 await expect.poll(()=>acks.length,{timeout:90000}).toBe(1);assert.ok(!acks[0].error,JSON.stringify(acks[0]));
 await expect(page.locator('[data-audio-clip]')).toHaveCount(1);
 await page.getByLabel('Message assistant').fill('Mute the tone clip');await send.click();
 await expect.poll(()=>acks.length,{timeout:90000}).toBe(2);assert.ok(!acks[1].error,JSON.stringify(acks[1]));
 await expect(page.locator('[data-audio-clip].muted')).toHaveCount(1);
 await page.getByLabel('Undo',{exact:true}).click();
 await expect(page.locator('[data-audio-clip]:not(.muted)')).toHaveCount(1,{timeout:60000});
 assert.deepEqual(errors,[]);console.log('Create audio track, WAV attachment, assistant import, mute and undo passed');
}finally{await browser?.close();await vite.close();await rm(dir,{recursive:true,force:true});}
