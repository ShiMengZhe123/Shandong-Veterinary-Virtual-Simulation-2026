import {chromium} from '../pw/package/index.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
const dir=fileURLToPath(new URL('.',import.meta.url));
const phase=process.argv[2]||'before';
const baseline=phase==='before';
const port=JSON.parse(readFileSync(join(dir,'../platform-demo/service.json'),'utf8')).port;
const portal='http://127.0.0.1:'+port;
const browser=await chromium.launchPersistentContext(join(dir,'space-'+phase+'-'+process.pid),{
 executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',
 args:['--enable-gpu','--use-gl=angle','--use-angle=d3d11','--disable-background-networking','--disable-component-update'],
 viewport:{width:1536,height:960}
});
const page=browser.pages()[0];
const out={phase,errors:[]};
page.on('pageerror',e=>out.errors.push(e.message));
try{
 if(baseline)await page.route('**/asset_manifest.json',route=>route.fulfill({
  path:join(dir,'spatial-before-asset_manifest.json'),contentType:'application/json'}));
 await page.route('**/main.js',async route=>{
  const res=await route.fetch();
  await route.fulfill({response:res,body:await res.text()+`
  window.spaceAudit={get rows(){return sceneCharacters.entries;},scene,camera,walls,solids,THREE,rooms,
   locate(eye,target){camera.position.set(...eye);camera.lookAt(...target);camera.fov=61;camera.updateProjectionMatrix();sceneDirty=true;},
   pose(time){for(const r of sceneCharacters.entries)r.mixer.setTime(time);sceneDirty=true;}
  };`});
 });
 await page.goto(portal+'/portal/');
 const login=page.locator('#demo-list .demo-quick').first();
 await login.or(page.locator('#home-panel:visible')).first().waitFor();
 if(await login.isVisible())await login.click();
 await page.locator('#home-panel:visible').waitFor();
 await page.goto(portal+'/portal/enter-hospital');
 await page.getByRole('link',{name:'虚拟医院',exact:true}).click();
 await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:90000});
 await page.emulateMedia({reducedMotion:'reduce'});
 const base=new URL(page.url());
 const manifest=await page.request.get(new URL('/asset_manifest.json',base).href);
 const manifestContents=baseline?readFileSync(join(dir,'spatial-before-asset_manifest.json')):await manifest.body();
 out.manifestActors=JSON.parse(manifestContents).scene_characters;
 const resources=new Set(['/assets/maya/hospital.glb',...out.manifestActors.map(row=>row.file)]);
 out.hashes={'/asset_manifest.json':createHash('sha256').update(manifestContents).digest('hex')};
 for(const asset of resources){
  const response=await page.request.get(new URL(asset,base).href);
  if(!response.ok())throw Error(asset+': '+response.status());
  out.hashes[asset]=createHash('sha256').update(await response.body()).digest('hex');
 }
 out.actors=await page.evaluate(()=>{
  const {rows,THREE,walls,solids,rooms}=window.spaceAudit;
  const out={};
  const boxes=[...walls,...solids];
  function rounded(v){return v.toArray().map(n=>Math.round(n*1000)/1000);}
  for(const {actor,room,mixer} of rows){
   const bounds=new THREE.Box3().setFromObject(actor,true);
   const record={p:rounded(actor.position),bounds:[rounded(bounds.min),rounded(bounds.max)],samples:[],candidates:[]};
   const orig=actor.position.clone();
   const specs=rooms.find(r=>r.id===room);
   for(const time of [0,.25,.5,.75,1,1.25,1.5,1.75,1.999]){
    mixer.setTime(time);
    const box=new THREE.Box3().setFromObject(actor,true);
    record.samples.push({time,foot:box.min.y,body:[rounded(box.min),rounded(box.max)],
      intersections:boxes.filter(b=>b.clone().intersect(box).getSize(new THREE.Vector3()).toArray().every(n=>n>.008)).map(b=>b.collisionId)});
   }
   const base=new THREE.Box3().setFromObject(actor,true);
   const loc=specs.bounds||[-3,6,-1.9,5];
   for(let dx=-1.5;dx<=1.5;dx+=.15)for(let dz=-1.5;dz<=1.5;dz+=.15){
    let x=orig.x+dx,z=orig.z+dz;
    if(x<loc[0]+.32||x>loc[1]-.32||z<loc[2]+.40||z>loc[3]-.40)continue;
    if(specs.door_z!==undefined && Math.abs(z-specs.door_z)<2.15 && Math.abs(x-specs.navigation_position[0])<1.15)continue;
    const b=base.clone().translate(new THREE.Vector3(dx,0,dz)).expandByScalar(.09);
    if(boxes.some(o=>o.intersectsBox(b)))continue;
    if(rows.some(r=>r.actor!==actor&&r.room===room&&new THREE.Box3().setFromObject(r.actor,true).intersectsBox(b)))continue;
    record.candidates.push([Math.round(x*100)/100,orig.y,Math.round(z*100)/100,Math.hypot(dx,dz)]);
   }
   record.candidates.sort((a,b)=>a[3]-b[3]);record.candidates=record.candidates.slice(0,10);
   out[actor.name]=record;
  }
  return out;
 });
 const angles={
  canine:{main:[[.48,1.42,-4.46],[1.39,.38,-6.43]],side:[[.15,.7,-6.63],[1.55,.44,-6.57]],top:[[1.5,2.89,-6.35],[1.5,0,-6.55]]},
  lab:{main:[[5.70,1.6,8.45],[8.1,.94,8.58]],side:[[6.12,1.1,9.35],[8.2,.96,8.46]],rear:[[7.16,1.5,11.15],[8.15,.95,8.5]],top:[[8.1,2.90,8.48],[8.1,0,8.52]]}
 };
 for(const [room,views] of Object.entries(angles)){
  for(const [view,[eye,target]] of Object.entries(views)){
   await page.evaluate(([e,t])=>{spaceAudit.pose(0);spaceAudit.locate(e,t);},[eye,target]);
   await page.waitForTimeout(180);
   await page.screenshot({path:join(dir,'space-'+phase+'-'+room+'-'+view+'.png')});
  }
  if(phase==='after')for(let i=0;i<5;i++){
   await page.evaluate(([time,e,t])=>{spaceAudit.pose(time);spaceAudit.locate(e,t);},[Math.min(i*.5,1.999),...views.main]);
   await page.waitForTimeout(140);
   await page.locator('#scene canvas').screenshot({path:join(dir,'space-after-'+room+'-frame'+i+'.png')});
  }
 }
}catch(e){out.failure=e.stack;process.exitCode=1;}
finally{writeFileSync(join(dir,'space-runtime-'+phase+'.json'),JSON.stringify(out,null,2));console.log(JSON.stringify({errors:out.errors,failure:out.failure,actors:Object.keys(out.actors||{}).length}));await browser.close();}

