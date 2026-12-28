import assert from 'node:assert/strict';
import {chromium} from '../pw/package/index.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
const dir=new URL('.',import.meta.url);
const port=Number(process.argv[3]||8821);
const engine=process.argv[2];
const browser=await chromium.launchPersistentContext(fileURLToPath(new URL('16-motion-'+engine+'-'+process.pid,dir)),{
 executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
 headless:true,args:['--disable-background-networking','--disable-component-update'],
 viewport:{width:1440,height:980},
});
const page=browser.pages()[0],out={engine,mechanismSamples:{},errors:[]};
page.on('pageerror',error=>out.errors.push(error.message));
const diag=()=>page.evaluate(()=>trainingDiagnostics().workbench?.operation);
const until=(from,to)=>page.waitForFunction(([a,b])=>{
 const state=trainingDiagnostics().workbench?.operation;
 return state&&state.position>=a&&state.position<=b;
},[from,to],{timeout:10000,polling:'raf'});
try{
 const base='http://127.0.0.1:'+port;
 await page.goto(base+'/portal/');
 await page.locator('#demo-list .demo-quick').first().click();
 await page.locator('#home-panel:visible').waitFor();
 await page.goto(base+'/portal/enter-hospital');
 await page.getByRole('link',{name:'虚拟医院',exact:true}).click();
 await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:90000});
 const manifest=await page.request.get(new URL('/asset_manifest.json',page.url()).href).then(r=>r.json());
 for(const [roomId,type] of [['canine','A13'],['feline','A13'],['exotic','A13'],['surgery','A19'],['imaging','A31']]){
   const room=manifest.rooms.find(item=>item.id===roomId);
   const index=room.devices.findIndex(item=>item.asset===type);
   const device=room.devices[index];
   await page.locator('#open-map').click();
   await page.locator('#map-rooms button[data-room-id="'+roomId+'"]').click();
   await page.locator('#room-devices button').nth(index).click();
   await page.locator('#lesson-close:visible').waitFor();
   await page.locator('#lesson-restart').click();
   await page.waitForFunction(()=>trainingDiagnostics().workbench?.operation?.nodes.length);
   const parts=manifest.device_practice?.[type]||[];
   if(parts.length){
     if(!await page.locator('#lesson-components').evaluate(el=>el.open))await page.locator('#lesson-components summary').click();
     for(const part of parts){
       const label=typeof part==='string'?part:part.part||part.label;
       if(!label)continue;
       const button=page.locator('#lesson-parts button').filter({hasText:label}).first();
       if(await button.count()){
         await button.click();
         const confirm=page.locator('#lesson-complete:visible');
         if(await confirm.count() && await confirm.isEnabled())await confirm.click();
       }
     }
   }
   out.last={roomId,type,stage:'initial',operation:await diag()};
   const control=async action=>{out.last={roomId,type,stage:action,operation:await diag()};await page.locator('#lesson-operation-buttons [data-command="'+action+'"]').click();};
   const initial=await diag(),samples=[initial];
   await control('forward');
   if(type==='A31'){
      await until(.04,.18);
      await control('stop');
      samples.push(await diag());
      if((await diag()).direction===0)await control('forward');
   }
   const checkpoints=(await diag()).position>.32?[[.52,1],[1,1]]:[[.20,.62],[.55,1],[1,1]];
   for(const [lo,hi] of checkpoints){
      out.last={roomId,type,stage:'sample',range:[lo,hi],operation:await diag()};
      const sample=await page.waitForFunction(([a,b])=>{
        const operation=trainingDiagnostics().workbench?.operation;
        return operation&&operation.position>=a&&operation.position<=b?operation:null;
      },[lo,hi],{timeout:12000});
      samples.push(await sample.jsonValue());
   }
   assert.notDeepEqual(samples.at(-1).nodes.map(node=>node.world),initial.nodes.map(node=>node.world));
   if(type==='A19'){
      await control('tilt');
      const angle=await page.waitForFunction(()=>{
        const sample=trainingDiagnostics().workbench?.operation;
        return sample?.tilt?.moving===false&&sample.tilt.degrees>=2.99?sample:null;
      });
      samples.push(await angle.jsonValue());
      await control('reverse');
      assert.equal((await diag()).position,1);
      await control('level');
      await page.waitForFunction(()=>trainingDiagnostics().workbench?.operation?.tilt?.degrees===0);
      samples.push(await diag());
   }
   await control('reverse');await until(0,0);samples.push(await diag());
   assert.deepEqual(samples.at(-1).nodes.map(node=>node.local),initial.nodes.map(node=>node.local));
   await control('reset');samples.push(await diag());
   out.mechanismSamples[device.id]={asset:type,travel:manifest.device_operations[type].travel,samples};
   await page.screenshot({path:fileURLToPath(new URL('16-'+engine+'-motion-'+type+'.png',dir))});
   await page.locator('#lesson-close').click();
 }
 assert.deepEqual(out.errors,[]);
 console.log(engine+' two runtime mechanisms sampled');
}catch(error){out.failure=error.message;out.lastObserved=await diag().catch(()=>null);throw error;}
finally{
 writeFileSync(new URL('16-mechanics-'+engine+'.json',dir),JSON.stringify(out,null,2));
 await browser.close();
}
