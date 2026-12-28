
import assert from 'node:assert/strict';
import {chromium} from '../../.work/pw/package/index.mjs';
const base='http://127.0.0.1:18967';
const out='07_测试验收/本轮证据/阶段二';
const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking','--disable-breakpad']});
const context=await browser.newContext({viewport:{width:1440,height:900}});
const page=await context.newPage();
const errors=[];
page.on('pageerror',error=>errors.push(error.message));

try {
 await page.goto(base+'/#hospital');
 await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:25000});
 await page.locator('#account-button').click();
 await page.locator('#account-body input[name=username]').fill('audit-student');
 await page.locator('#account-body input[name=password]').fill('student-pass-2026');
 await page.locator('#account-body button[type=submit]').click();
 await page.waitForFunction(()=>document.querySelector('#account-button').textContent==='阶段二学生');
 await page.waitForSelector('#account-dialog:not([open])',{state:'attached'});
 async function navigate(roomId){
   await page.locator('#open-map').click();
   await page.locator('#map-rooms button[data-room-id="'+roomId+'"]').click();
   await page.waitForFunction(room=>window.trainingDiagnostics().room===room,roomId);
 }
 async function listing(){
   await page.locator('#room-extensions').click();
   await page.waitForSelector('#resource-dialog[open]');
 }
 await navigate('canine');
 await listing();
 await page.locator('#resource-body').getByText('本室暂无已登记的软件。').waitFor();
 await page.locator('#resource-dialog form button').click();
 // The runner registers and deploys the fixture after the browser passes the empty state.
 const marker=process.env.HOSPITAL_TEST_MARKER;
 const {writeFileSync,existsSync}=await import('node:fs');
 writeFileSync(marker,'ready');
 for(let attempt=0;!existsSync(marker+'.registered');attempt++){
   if(attempt===120)throw Error('fixture registration timed out');
   await new Promise(resolve=>setTimeout(resolve,100));
 }
 await listing();
 await page.locator('#resource-body').getByRole('button',{name:'设备目录测试模块',exact:true}).click();
 const frame=page.frameLocator('#resource-dialog iframe');
 assert.match(await frame.locator('h1').innerText(),/扩展页面已打开/);
 assert.equal(await page.locator('#resource-dialog iframe').getAttribute('sandbox'),'allow-scripts');
 await page.locator('#resource-dialog form button').click();
 await navigate('feline');
 await listing();
 await page.locator('#resource-body').getByText('本室暂无已登记的软件。').waitFor();
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({account:'student',initialEmpty:true,dynamicRegistrationWithoutReload:true,canineLaunch:true,felineScope:true,errors},null,2));
} finally{ await browser.close(); }
