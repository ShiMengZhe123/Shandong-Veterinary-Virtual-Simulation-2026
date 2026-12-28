
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {randomUUID} from 'node:crypto';
import {chromium} from '../.work/pw/package/index.mjs';

const source=resolve('01_软件系统/宠物医院漫游虚拟仿真');
const out=resolve('07_测试验收/本轮证据');
const run=resolve(out,'browser-local');
mkdirSync(run,{recursive:true});
const browserTemp=resolve(run,'temp');
mkdirSync(browserTemp,{recursive:true});
const env={...process.env,TEMP:browserTemp,TMP:browserTemp,LOCALAPPDATA:run,APPDATA:run,PYTHONUTF8:'1',PYTHONDONTWRITEBYTECODE:'1'};
const timeout=ms=>new Promise(r=>setTimeout(r,ms));
const result={date:new Date().toISOString(),checks:[],errors:[]};
const pass=(name,evidence)=>result.checks.push({name,evidence});
const base='http://127.0.0.1:18966';
const assets=JSON.parse(readFileSync(source+'/web/asset_manifest.json','utf8'));
const options={env,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',args:[
 '--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader',
 '--disable-background-networking','--disable-breakpad','--disable-crash-reporter',
 '--disk-cache-dir='+resolve(run,'cache')
]};
let browser;
function track(page){
 page.on('pageerror',e=>result.errors.push(e.message));
 page.on('response',r=>{if(r.status()>=400 && !r.url().includes('/api/') && !r.url().endsWith('favicon.ico')) result.errors.push(r.status()+' '+r.url());});
}
async function prepare(page,suffix=''){
 track(page);
 await page.goto(base+suffix+'#hospital');
 await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:22000});
}
async function post(body){
 const r=await fetch(base+'/api/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 return [r.status,await r.json()];
}
try{
 const mode = await fetch(base+'/api/mode');
 assert.deepEqual(await mode.json(),{writable:true,volatile:true});
 pass('Python 内存模式',200);
 for(const [name,executablePath] of Object.entries({Chrome:options.executablePath,Edge:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'})){
   browser=await chromium.launch({...options,executablePath});
   const page=await browser.newPage({viewport:{width:1360,height:900}});
   await prepare(page,name==='Edge'?'/?model=local':'');
   const version=browser.version();
   const data=await page.evaluate(()=>window.trainingDiagnostics());
   assert.equal(data.variant,name==='Edge'?'local':'cc0');
   assert.equal(await page.locator('#room').textContent(),'候诊前台');
   await page.screenshot({path:resolve(out,name+'-候诊前台.png')});
   pass(name+' 渲染、模型变体', {version,variant:data.variant});
   for(const room of assets.rooms){
      await page.locator('#open-map').click();
      await page.locator('#map-rooms button[data-room-id="'+room.id+'"]').click();
      await page.waitForFunction(label=>document.querySelector('#room').textContent===label,room.label);
   }
   pass(name+' 导航逐区显示',assets.rooms.map(r=>r.label));
   if(name==='Chrome'){
     for(const room of assets.rooms.filter(room=>room.scale_instance)){
       await page.locator('#navigation').selectOption(room.id);
       await page.waitForFunction(label=>document.querySelector('#room').textContent===label,room.label);
       const run_id=randomUUID();
       const body={run_id,room_id:room.id,asset_id:assets.asset_id,instance_id:room.scale_instance.id};
       for(const action of ['select','zero','weigh','save']){
         const [code,row]=await post({...body,action});
         assert.equal(code,200);
         if(action==='weigh')assert.equal(row.weight_grams,12600);
       }
       const retries=await Promise.all(Array.from({length:8},()=>post({...body,action:'save'})));
       assert(retries.every(([status,row])=>status===200&&row.id===run_id));
     }
     const stored=await(await fetch(base+'/api/records')).json();
     assert.equal(stored.length,assets.rooms.filter(r=>r.scale_instance).length);
     await page.locator('#records').click();
     await page.waitForSelector('dialog[open] .record');
     assert.equal(await page.locator('dialog[open] .record').count(),stored.length);
     pass('称重服务端状态机、并发重复保存、页面学习记录',{rows:stored.length,grams:stored.map(r=>r.weight_grams)});
     await page.locator('#hospital-panel button', {hasText:'学习记录'}).count();
     await page.keyboard.press('Escape');
     const canine=assets.rooms.find(r=>r.id==='canine');
     await page.locator('#open-map').click();
     await page.locator('#map-rooms button[data-room-id="'+canine.id+'"]').click();
     await page.waitForFunction(()=>window.trainingDiagnostics().room==='canine');
     async function clickPart(name){
       const item=(await page.evaluate(()=>window.trainingDiagnostics())).hotspots.find(h=>h.name===name);
       assert(item);
       await page.mouse.click(item.x,item.y);
     }
     await clickPart('scale_platform');
     await page.waitForFunction(()=>window.trainingDiagnostics().state==='selected',null,{timeout:5000});
     await clickPart('scale_zero');
     await page.waitForFunction(()=>window.trainingDiagnostics().state==='zeroed',null,{timeout:5000});
     await clickPart('scale_platform');
     await page.waitForFunction(()=>window.trainingDiagnostics().state==='weighed',null,{timeout:5000});
     await page.locator('#save').click();
     await page.waitForFunction(()=>window.trainingDiagnostics().state==='saved',null,{timeout:5000});
     await page.screenshot({path:resolve(out,'Chrome-实际点选称重.png')});
     pass('Chrome 犬科通过三维部件完成点选、归零、称重和保存',12600);
     const mobile=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
     await prepare(mobile);
     await mobile.locator('#open-map').tap();
     assert(await mobile.locator('dialog[open]').isVisible());
     await mobile.screenshot({path:resolve(out,'Chrome-移动视口地图.png')});
     pass('Chrome 移动视口、触控打开地图',[390,844]);
   }
   await browser.close();browser=null;
 }
 assert.deepEqual(result.errors,[]);
}catch(e){result.failure={message:e.message,cause:e.cause?.message,stack:e.stack};process.exitCode=1;}
finally{
 if(browser)await browser.close();
 writeFileSync(resolve(out,'浏览器回归.json'),JSON.stringify(result,null,2));
 console.log(JSON.stringify(result,null,2));
}
