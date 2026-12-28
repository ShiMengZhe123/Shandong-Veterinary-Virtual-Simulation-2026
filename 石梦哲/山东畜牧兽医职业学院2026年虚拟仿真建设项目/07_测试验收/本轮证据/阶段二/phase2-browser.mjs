import assert from 'node:assert/strict';
import {chromium} from '../../.work/pw/package/index.mjs';
import {writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
const origin='http://127.0.0.1:18966';
const output=resolve('07_测试验收/本轮证据/阶段二');
const result={checks:[],errors:[]};
const browser=await chromium.launch({
 executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',
 args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking','--disable-breakpad','--disk-cache-dir='+resolve(output,'isolated-platform','cache')]
});
const shot=(page,name)=>page.screenshot({path:resolve(output,name+'.png')});
try{
 const page=await browser.newPage({viewport:{width:1440,height:960}});
 page.on('pageerror',error=>result.errors.push(error.message));
 await page.goto(origin+'/#home');
 await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:30000});
 const manifest=await (await page.request.get(origin+'/asset_manifest.json')).json();
 assert.match(await page.locator('.brand').innerText(),/山东畜牧兽医职业学院/);
 assert.equal(await page.locator('#home-modules .module-card').count(),4);
 await shot(page,'首页');
 for(const name of ['study','teaching','help']){
  await page.goto(origin+'/#'+name);
  await page.waitForFunction(value=>document.body.dataset.page===value,name);
  assert(await page.locator('#'+name+'-panel h1').isVisible());
 }
 await page.goto(origin+'/#hospital');
 await page.waitForFunction(()=>document.body.dataset.page==='hospital');
 await page.locator('#reset').click();
 const original=await page.evaluate(()=>window.trainingDiagnostics().position);
 await page.keyboard.down('w');
 await page.waitForFunction(before=>window.trainingDiagnostics().position[2]<before[2]-.65,original);
 await page.keyboard.up('w');
 result.checks.push({keyboardMovement:true,homeModules:4,pages:['home','hospital','study','teaching','help']});
 const placementChecks=[];
 async function navigate(room){
  await page.locator('#open-map').click();
  await page.locator('#map-rooms button[data-room-id="'+room+'"]').click();
  await page.waitForFunction(value=>window.trainingDiagnostics().room===value,room);
 }
 for(const room of manifest.rooms){
  await navigate(room.id);
  const buttons=page.locator('#room-devices > button');
  await buttons.first().waitFor();
  assert.equal(await buttons.count(),room.devices.length,room.id);
  const bbox=await page.locator('#scene canvas').boundingBox();
  assert(bbox.width>800&&bbox.height>400);
  for(let i=0;i<room.devices.length;i++){
   const device=room.devices[i];
   await buttons.nth(i).click();
   await page.waitForSelector('#lesson[open]');
   assert.match(await page.locator('#lesson-content').innerText(),new RegExp(room.label));
   assert((await page.locator('#lesson-title').textContent()).trim());
   assert((await page.locator('#lesson-video-status').textContent()).trim());
   await page.locator('#lesson form button').click();
   placementChecks.push(device.id);
  }
 }
 result.checks.push({rooms:manifest.rooms.length,deviceEntries:placementChecks.length});
 for(const [roomId,asset] of [['canine','A13'],['surgery','A19'],['imaging','A31'],['ward','A35']]){
  await navigate(roomId);
  await page.locator('#room-devices').getByRole('button',{name:manifest.device_names[asset],exact:true}).click();
  await page.locator('#lesson-complete').click();
  assert.match(await page.locator('#lesson-feedback').innerText(),/请先/);
  const step=manifest.device_practice[asset];
  await page.locator('#lesson-parts').getByRole('button',{name:step[1].part,exact:true}).click();
  await page.locator('#lesson-complete').click();
  assert.match(await page.locator('#lesson-feedback').innerText(),/重新选择/);
  for(const {part} of step){
   await page.locator('#lesson-parts').getByRole('button',{name:part,exact:true}).click();
   await page.locator('#lesson-complete').click();
  }
  assert.match(await page.locator('#lesson-progress').innerText(),/部件实训已完成/);
  if(asset==='A31')await shot(page,'CT部件识别');
  await page.locator('#lesson form button').click();
  result.checks.push({practice:asset,steps:step.length,wrongAndMissingRejected:true});
 }
 for(const room of ['canine','feline']){
  await navigate(room);
  await page.locator('#anatomy-entry').click();
  await page.waitForSelector('#anatomy-viewport canvas:visible');
  assert.equal(await page.locator('#anatomy-layers').inputValue(),'organs');
  assert.match(await page.locator('#anatomy-layer-scope').innerText(),/局部/);
  const layer=manifest.anatomy[room].find(layer=>layer.id==='organs');
  const second=layer.parts[1].label,first=layer.parts[0].label;
  await page.locator('#anatomy-parts').getByRole('button',{name:second,exact:true}).click();
  await page.locator('#anatomy-confirm').click();
  assert.match(await page.locator('#anatomy-status').innerText(),/不同/);
  await page.locator('#anatomy-parts').getByRole('button',{name:first,exact:true}).click();
  await page.locator('#anatomy-isolate').check();
  await page.locator('#anatomy-zoom-in').click();
  await page.locator('#anatomy-zoom-out').click();
  await page.locator('#anatomy-confirm').click();
  assert.match(await page.locator('#anatomy-task-target').innerText(),/已完成/);
  if(room==='feline')await shot(page,'猫局部解剖');
  await page.locator('#anatomy-layers').selectOption('skeleton');
  assert.match(await page.locator('#anatomy-status').innerText(),/骨骼模型待接入/);
  assert(await page.locator('#anatomy-zoom-in').isDisabled());
  await page.locator('#anatomy form button').click();
  result.checks.push({anatomy:room,parts:layer.parts.length,practice:true,missingLayer:true});
 }
 const mobile=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 await mobile.goto(origin+'/#hospital');
 await mobile.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:30000});
 await mobile.locator('#open-map').tap();
 await mobile.locator('#map-rooms button[data-room-id="imaging"]').tap();
 await mobile.waitForFunction(()=>window.trainingDiagnostics().room==='imaging');
 await mobile.locator('#room-devices').getByRole('button',{name:'CT',exact:true}).tap();
 assert(await mobile.locator('#lesson-complete').isVisible());
 assert(await mobile.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await shot(mobile,'移动端设备实训');
 result.checks.push({mobileViewport:[390,844],touchNavigation:true,bodyHorizontalOverflow:false});
 assert.deepEqual(result.errors,[]);
} catch(error){
 result.failure=error.stack;
 process.exitCode=1;
} finally{
 await browser.close();
 writeFileSync(resolve(output,'交互回归.json'),JSON.stringify(result,null,2));
 console.log(JSON.stringify(result,null,2));
}
