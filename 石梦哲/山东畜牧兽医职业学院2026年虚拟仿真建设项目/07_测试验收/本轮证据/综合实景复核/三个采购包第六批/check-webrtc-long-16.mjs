import assert from 'node:assert/strict';
import {chromium} from '../pw/package/index.mjs';
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
const [port,secondsArg,scene='factory',engine='chrome',name='long']=process.argv.slice(2);
const seconds=Number(secondsArg),base='http://127.0.0.1:'+port;
const file=extension=>new URL('../phase-current-review/15-webrtc-'+name+extension,import.meta.url);
const date=()=>new Date().toISOString();
const path=new URL(name+'-'+process.pid,import.meta.url);
const browser=await chromium.launchPersistentContext(fileURLToPath(path),{
  executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
  headless:true,viewport:{width:1280,height:900},args:['--autoplay-policy=no-user-gesture-required',
    '--disable-background-networking','--disable-component-update'],
});
const page=browser.pages()[0];
const report={engine,scene,requestedSeconds:seconds,started:date(),errors:[],samples:[]};
const save=()=>writeFileSync(file('.json'),JSON.stringify(report,null,2));
async function status(){
  const response=await page.request.get(base+'/api/remote-render/'+report.session+'/status');
  assert.equal(response.status(),200);
  return response.json();
}
page.on('pageerror',error=>report.errors.push(error.message));
page.on('response',response=>{
  if(response.url()===base+'/api/remote-render/start'&&response.ok())
    response.json().then(value=>report.session=value.id);
});
try{
  await page.goto(base+'/portal/');
  await page.locator('#demo-list .demo-quick').nth(Number(process.env.STREAM_DEMO_INDEX||0)).click();
  await page.locator('#home-panel:visible').waitFor();
  await page.goto(base+'/portal/remote-render?scene='+scene);
  await page.locator('#test-audio').check();
  if(process.env.STREAM_H264==='1')await page.locator('#codec').selectOption('h264');
  await page.locator('#start').click();
  await page.waitForFunction(()=>document.querySelector('video').videoWidth>0||!document.querySelector('#start').disabled,null,{timeout:115000});
  assert.ok(await page.locator('#close').isEnabled(),await page.locator('#status').innerText());
  await page.waitForFunction(()=>document.querySelector('#metrics').textContent.includes('1280×720'));
  const video=await page.locator('video').evaluate(v=>({width:v.videoWidth,height:v.videoHeight,tracks:v.srcObject.getTracks().map(t=>t.kind).sort()}));
  assert.deepEqual(video,{width:1280,height:720,tracks:['audio','video']});
  report.video=video;
  await page.screenshot({path:fileURLToPath(file('.png'))});
  const start=performance.now();
  report.mediaStarted=date();
  do{
    const current=await status();
    report.samples.push({elapsedMs:Math.round(performance.now()-start),...current});
    save();
    assert.equal(current.ready,true);
    assert.deepEqual(current.resolution,[1280,720]);
    assert.ok(current.frames>0);
    if(process.env.STREAM_H264==='1')assert.equal(current.codec,'video/H264');
    await page.waitForTimeout(Math.min(15000,Math.max(50,seconds*1000-(performance.now()-start))));
  }while(performance.now()-start<seconds*1000-15);
  const end=await status();
  report.durationSeconds=(performance.now()-start)/1000;
  report.samples.push({elapsedMs:report.durationSeconds*1000,...end});
  assert.ok(end.client.audioPackets>0,end.audioSource);
  assert.deepEqual(report.errors,[]);
  await page.locator('#close').click();
  await page.locator('#status').filter({hasText:'服务端资源已释放'}).waitFor();
  report.closedStatus=(await page.request.get(base+'/api/remote-render/'+report.session+'/status')).status();
  assert.equal(report.closedStatus,404);
}catch(error){
  report.failure=String(error.message).split(String.fromCharCode(10))[0];
  report.lastStatus=await page.locator('#status').textContent().catch(()=>null);
  throw error;
}finally{
  if(report.session && !report.closedStatus) await page.request.post(base+'/api/remote-render/'+report.session+'/close',{data:{}}).catch(()=>{});
  report.finished=date();
  save();
  await browser.close();
}
