
import assert from 'node:assert/strict';
import {chromium} from '../.work/pw/package/index.mjs';
const base='http://127.0.0.1:18966';
const out='07_测试验收/本轮证据/阶段二基线';
const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking','--disable-breakpad']});
const page=await browser.newPage({viewport:{width:1440,height:960}});
const errors=[];
page.on('pageerror',e=>errors.push(e.message));
await page.goto(base+'/#home');
await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:30000});
await page.screenshot({path:out+'/home.png',fullPage:true});
const findings=[];
for(const hash of ['#hospital','#study','#teaching','#help']){
 await page.goto(base+'/'+hash);
 await page.waitForFunction(()=>document.readyState==='complete');
 findings.push({hash,activePage:await page.locator('body').getAttribute('data-page'),
   visibleHeadings:await page.locator('main:visible h1,section:visible h1,section:visible h2').allTextContents(),
   enabledButtons:await page.locator('button:visible:not([disabled])').count(),
   emptyButtons:await page.locator('button:visible:not([disabled])').evaluateAll(xs=>xs.filter(x=>!x.textContent.trim()&&!x.getAttribute('aria-label')).length)});
 await page.screenshot({path:out+'/'+hash.slice(1)+'.png',fullPage:true});
}
await page.goto(base+'/#hospital');
await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:30000});
await page.locator('#open-map').click();
await page.locator('#map-rooms button[data-room-id="feline"]').click();
await page.waitForFunction(()=>window.trainingDiagnostics().room==='feline');
await page.locator('#anatomy-entry').click();
await page.waitForSelector('#anatomy[open]');
findings.push({anatomyStatus:await page.locator('#anatomy-status').textContent(),visibleViewport:await page.locator('#anatomy-viewport').isVisible(),layerOptions:await page.locator('#anatomy-layers option').allTextContents()});
await page.screenshot({path:out+'/anatomy-missing-layer.png',fullPage:true});
assert.deepEqual(errors,[]);
await browser.close();
console.log(JSON.stringify({findings,errors},null,2));
