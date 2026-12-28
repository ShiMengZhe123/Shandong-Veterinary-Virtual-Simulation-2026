import assert from 'node:assert/strict';
import {chromium} from '../pw/package/index.mjs';
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
const dir=new URL('.',import.meta.url);
const engine=process.argv[2]||'chrome';
const base='http://127.0.0.1:'+(process.argv[3]||8832);
const context=await chromium.launchPersistentContext(fileURLToPath(new URL('16-lessons-'+engine+'-'+process.pid,dir)),{
 executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':'C:/Program Files/Google/Chrome/Application/chrome.exe',
 headless:true,viewport:{width:1250,height:850},args:['--disable-background-networking','--disable-component-update'],
});
const page=context.pages()[0], report={engine,lessons:[],errors:[]};
page.on('pageerror',error=>report.errors.push(error.message));
try{
 await page.goto(base+'/portal/');
 await page.locator('#demo-list .demo-quick').first().click();
 await page.locator('#home-panel:visible').waitFor();
 for(let index=1;index<=7;index++){
   const module='m0'+index;
   await page.goto(base+'/pharma/?lesson='+module+'#'+module,{waitUntil:'domcontentloaded'});
   await page.waitForFunction(key=>window.pharmaDiagnostics?.().ready&&pharmaDiagnostics().module===key,module,{timeout:65000});
   await page.locator('#reference summary').click();
   const lesson=page.locator('#lesson-video:visible');
   await lesson.waitFor();
   await lesson.evaluate(video=>{video.muted=true;return video.play();});
   await page.waitForFunction(()=>document.querySelector('#lesson-video').currentTime>.33);
   const state=await lesson.evaluate(video=>({
      width:video.videoWidth,height:video.videoHeight,duration:video.duration,
      decodedAudio:video.webkitAudioDecodedByteCount||0,
      time:video.currentTime,
      track:[...video.querySelectorAll('track')].map(element=>({state:element.readyState,
              language:element.srclang,cues:element.track.cues?.length||0})),
   }));
   assert.equal(state.width,960);
   assert.equal(state.height,540);
   assert.ok(state.duration>60);
   await page.waitForFunction(()=>document.querySelector('#lesson-video track').track.cues?.length);
   const cues=await lesson.evaluate(video=>video.querySelector('track').track.cues.length);
   assert.ok(cues>=10);
   const range=await page.request.get(base+'/pharma/'+module+'-lesson.mp4',{headers:{Range:'bytes=0-11'}});
   assert.equal(range.status(),206);
   assert.equal((await range.body()).subarray(4,8).toString(),'ftyp');
   assert.ok(await page.locator('#course-video:visible').isVisible());
   report.lessons.push({module,...state,cues,range:range.status(),shortClipAvailable:true});
   console.log(engine,module,state.duration,cues);
 }
 assert.equal(report.lessons.length,7);
 assert.deepEqual(report.errors,[]);
}catch(error){report.failure=error.message;process.exitCode=1;}
finally{writeFileSync(new URL('16-pharma-lessons-playback-'+engine+'.json',dir),JSON.stringify(report,null,2));await context.close();}
