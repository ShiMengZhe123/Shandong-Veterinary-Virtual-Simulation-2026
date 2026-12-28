import assert from 'node:assert/strict';
import {chromium} from '../pw/package/index.mjs';
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';

const [port='8822',engine='edge',foreignId,encoding='auto']=process.argv.slice(2);
const origin='http://127.0.0.1:'+port;
const report={engine,started:new Date().toISOString(),controls:[],inputs:[],errors:[]};
const suffix=(foreignId?'-isolation':'')+(encoding==='auto'?'':'-'+encoding);
const output=new URL('../phase-current-review/16-final-stream-lesson-'+engine+suffix+'.json',import.meta.url);
const context=await chromium.launchPersistentContext(fileURLToPath(new URL('lesson-'+engine+'-'+process.pid,import.meta.url)),{
  executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
  headless:true,viewport:{width:1200,height:850},hasTouch:true,
  args:['--autoplay-policy=no-user-gesture-required','--disable-background-networking','--disable-component-update'],
});
const page=context.pages()[0];
page.on('pageerror',error=>report.errors.push(error.message));
page.on('response',async response=>{
  if(!response.url().endsWith('/input'))return;
  const row={input:response.request().postDataJSON(),status:response.status()};
  report.inputs.push(row);
  if(!response.ok())row.error=await response.json().catch(()=>null);
});
let id;
const get=(path)=>page.request.get(origin+'/api/remote-render/'+path);
const status=async()=>{
  const response=await get(id+'/status');
  assert.equal(response.status(),200);
  return response.json();
};
async function poll(check,timeout=17000){
  const deadline=Date.now()+timeout;
  let result;
  while(Date.now()<deadline){
    result=await status();
    if(check(result))return result;
    await page.waitForTimeout(150);
  }
  throw Error('Expected remote state was not reached: '+JSON.stringify(result));
}
const action=id=>page.locator('[data-remote-action="'+id+'"]');
try {
  await page.goto(origin+'/portal/');
  if(foreignId){report.unauthenticated=(await get(foreignId+'/status')).status();assert.equal(report.unauthenticated,401);}
  await page.locator('#demo-list .demo-quick').nth(1).click();
  await page.locator('#home-panel:visible').waitFor();
  if(foreignId){
    const denied=await get(foreignId+'/status');
    const deniedClose=await page.request.post(origin+'/api/remote-render/'+foreignId+'/close',{data:{}});
    assert.equal(denied.status(),404);
    assert.equal(deniedClose.status(),404);
    report.foreign={status:denied.status(),close:deniedClose.status()};
  }
  await page.goto(origin+'/portal/remote-render?scene=hospital-imaging');
  await page.locator('#test-audio').check();
  await page.locator('#codec').selectOption(encoding);
  const start=page.waitForResponse(response=>response.url()===origin+'/api/remote-render/start'&&response.ok());
  await page.locator('#start').click();
  id=(await (await start).json()).id;
  const room=await poll(r=>r.room==='imaging'&&r.client?.receiverFrames>0,95000);
  assert.deepEqual(room.resolution,[1280,720]);
  assert.equal(room.codec,encoding==='vp8'?'video/VP8':'video/H264');
  report.session={id,scene:room.scene,workerPid:room.workerPid,codec:room.codec,resolution:room.resolution};
  await page.locator('video').focus();
  await page.keyboard.down('KeyD');
  try{await page.waitForTimeout(350);}finally{await page.keyboard.up('KeyD');}
  const moved=await poll(r=>Math.hypot(...r.position.map((v,i)=>v-room.position[i]))>.04);
  report.walk={before:room.position,after:moved.position};
  const view=await page.locator('#frame').boundingBox();
  await page.mouse.move(view.x+view.width*.4,view.y+view.height*.36);
  await page.mouse.down();
  await page.waitForTimeout(70);
  await page.mouse.move(view.x+view.width*.47,view.y+view.height*.36);
  await page.waitForTimeout(70);
  await page.mouse.up();
  const rotated=await poll(r=>Math.abs(r.yaw-moved.yaw)>.025);
  report.yawDelta=rotated.yaw-moved.yaw;
  await action('2-22.Z09.02').tap();
  const opened=await poll(r=>r.picked==='A31'&&r.captureSource==='lesson');
  assert.match(opened.lesson.title,/CT/);
  report.lesson={asset:opened.picked,title:opened.lesson.title,capture:opened.captureSource,controls:opened.lesson.controls};
  const frame=await page.locator('#frame').evaluate(video=>{
    const canvas=Object.assign(document.createElement('canvas'),{width:64,height:36});
    const ctx=canvas.getContext('2d');
    ctx.drawImage(video,0,0,64,36);
    const samples=new Set();
    const data=ctx.getImageData(0,0,64,36).data;
    for(let i=0;i<data.length;i+=4)samples.add((data[i]>>4)*256+(data[i+1]>>4)*16+(data[i+2]>>4));
    return {colors:samples.size,width:video.videoWidth,height:video.videoHeight};
  });
  assert.ok(frame.colors>8,JSON.stringify(frame));
  report.lesson.frame=frame;
  async function command(name,predicate){
    await action(name).click();
    const current=await poll(r=>r.lesson&&predicate(r.lesson));
    report.controls.push({command:name,step:current.lesson.step,position:current.lesson.position,feedback:current.lesson.feedback});
  }
  await command('restart',lesson=>lesson.step===0);
  for(const [i,part] of ['扫描孔机架','床体滑轨','检查床板'].entries()){
    await action(part).click();
    await command('confirm',lesson=>lesson.step===i+1);
  }
  await command('forward',lesson=>lesson.position>.035);
  await command('stop',lesson=>lesson.step>=5&&lesson.position>0&&lesson.position<1);
  await command('forward',lesson=>lesson.position===1);
  await command('reverse',lesson=>lesson.position===0);
  await command('reset',lesson=>lesson.position===0);
  await page.screenshot({path:fileURLToPath(new URL('../phase-current-review/16-final-stream-lesson-'+engine+suffix+'.png',import.meta.url))});
  await page.locator('#reconnect').click();
  await page.waitForFunction(()=>document.querySelector('video').videoWidth===1280);
  await poll(r=>r.ready&&r.captureSource==='lesson'&&r.picked==='A31');
  report.reconnect={session:id,preservedLesson:true};
  await action('close').click();
  await poll(r=>r.captureSource==='scene'&&!r.lesson);
  await page.locator('#close').click();
  await page.locator('#status').filter({hasText:'服务端资源已释放'}).waitFor();
  report.closedStatus=(await get(id+'/status')).status();
  assert.equal(report.closedStatus,404);
  assert.deepEqual(report.inputs.filter(row=>row.status!==200),[]);
  assert.deepEqual(report.errors,[]);
}catch(error){
  report.failure=error.message;
  report.last=id?await status().catch(()=>null):null;
  process.exitCode=1;
}finally{
  if(id&&!report.closedStatus)await page.request.post(origin+'/api/remote-render/'+id+'/close',{data:{}}).catch(()=>{});
  report.finished=new Date().toISOString();
  writeFileSync(output,JSON.stringify(report,null,2));
  console.log(JSON.stringify(report));
  await context.close();
}
