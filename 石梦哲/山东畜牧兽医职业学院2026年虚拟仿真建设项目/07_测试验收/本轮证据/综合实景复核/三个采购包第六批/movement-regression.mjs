import {chromium} from '../pw/package/index.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {join,resolve} from 'node:path';
import {createHash} from 'node:crypto';
const dir=fileURLToPath(new URL('.',import.meta.url));
const engine=process.argv[2]||'chrome';
const stage=process.argv[3]||'current';
const state=JSON.parse(readFileSync(join(dir,'../platform-demo/service.json'),'utf8'));
const address='http://127.0.0.1:'+(process.argv[4]||state.port);
const out={engine,stage,rooms:[],errors:[]};
const browser=await chromium.launchPersistentContext(join(dir,'profile-'+engine+'-'+stage),{
 executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':'C:/Program Files/Google/Chrome/Application/chrome.exe',
 args:['--enable-gpu','--use-gl=angle','--use-angle=d3d11','--disable-background-networking','--disable-component-update','--disk-cache-dir='+join(dir,'cache-'+engine)],
 headless:['15-movement','16-movement'].includes(stage),viewport:{width:1320,height:880}
});
const page=browser.pages()[0];out.version=await page.evaluate(()=>navigator.userAgent);
if(stage==='layout-before'||stage==='original-spawn'){
 const root=resolve(dir,'../../..');
 const manifest=stage==='original-spawn'?'asset_manifest-before-spawn-fix.json':'resume-restore/asset_manifest.json';
 await page.route('**/asset_manifest.json',route=>route.fulfill({path:join(dir,manifest),contentType:'application/json'}));
 await page.route('**/assets/maya/hospital.glb',route=>route.fulfill({
  path:join(root,'07_测试验收/归档回滚/前台通行整改前/01_软件系统/宠物医院漫游虚拟仿真/web/assets/maya/hospital.glb'),
  contentType:'model/gltf-binary'}));
}
page.on('pageerror',e=>out.errors.push(e.message));
const diag=()=>page.evaluate(()=>window.trainingDiagnostics());
const reset=()=>page.locator('#view-reset').click();
async function visit(id){
 await page.locator('#open-map').click();
 await page.locator('#map-rooms button[data-room-id="'+id+'"]').click();
 await page.waitForFunction(room=>window.trainingDiagnostics().room===room,id);
}
async function drag(dx,dy){
 const canvas=await page.locator('#scene canvas').boundingBox();
 const x=canvas.x+canvas.width*.5,y=canvas.y+canvas.height*.50;
 await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x+dx,y+dy,{steps:10});await page.mouse.up();
}
async function lookAt(point){
 const a=await diag(),[x,y,z]=a.position;
 const yaw=Math.atan2(x-point[0],z-point[2]);
 const pitch=Math.atan2(point[1]-y,Math.hypot(point[0]-x,point[2]-z));
 const delta=Math.atan2(Math.sin(a.camera[1]-yaw),Math.cos(a.camera[1]-yaw));
 await drag(delta/.004,(a.camera[0]-pitch)/.004);
}
async function toward(point,timeout=2400,tolerance=.14){
 await lookAt(point);
 await page.keyboard.down('w');
 try{await page.waitForFunction(([x,z,r])=>{
  const p=window.trainingDiagnostics().position;
  return Math.hypot(p[0]-x,p[2]-z)<r;
 },[point[0],point[2],tolerance],{timeout});}
 finally{await page.keyboard.up('w');}
}
async function sample(input,direction,run){
 const a=await diag(); await run(); const b=await diag();
 return {input,direction,start:a.position,end:b.position,distance:Math.hypot(...b.position.map((v,i)=>v-a.position[i])),blocked:b.movement?.blocked||null};
}
const key=async(k,ms=220)=>{await page.keyboard.down(k);try{await page.waitForTimeout(ms);}finally{await page.keyboard.up(k);}};
try{
 await page.goto(address+'/portal/');
 const login=page.locator('#demo-list .demo-quick').first();
 await login.or(page.locator('#home-panel:visible')).first().waitFor();
 if(await login.isVisible())await login.click();
 await page.locator('#home-panel:visible').waitFor();
 await page.goto(address+'/portal/enter-hospital',{waitUntil:'domcontentloaded',timeout:90000});await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:90000});
 if(stage==='clearance'||stage==='verified'){
  const url=new URL(page.url());
  url.searchParams.set('collisionDebug','1');
  await page.goto(url.href);
  await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:90000});
 }
 await page.getByRole('link',{name:'虚拟医院',exact:true}).click();
 if(stage==='clearance'){
  const data=await diag();out.clearance=data.roomClearance;
  console.log(JSON.stringify({url:page.url(),movement:data.movement,clearance:data.roomClearance}));
 }
 if(stage.startsWith('layout-')){
  await visit('reception');await lookAt([6,.75,4.3]);
  out.receptionComparison=await diag();
  await page.screenshot({path:join(dir,stage+'-lab-hall.png')});
  if(stage==='layout-after'){
   const resource=await page.request.get(new URL('/assets/maya/hospital.glb',page.url()).href);
   out.runtimeGLB={url:resource.url(),sha256:createHash('sha256').update(await resource.body()).digest('hex')};
   await visit('reception');await lookAt([-1.08,.38,2.38]);
   await page.screenshot({path:join(dir,'scale-new-position.png')});
   out.scale=[];
   for(const [name,state] of [['scale_platform','selected'],['scale_zero','zeroed'],['scale_platform','weighed']]){
    const data=await diag(),spot=data.hotspots.find(p=>p.name===name);
    await page.mouse.click(spot.x,spot.y);
    await page.waitForFunction(s=>window.trainingDiagnostics().state===s,state,{timeout:7000});
    out.scale.push({part:name,state,position:data.position,spot});
   }
   await page.locator('#save').click();
   await page.waitForFunction(()=>window.trainingDiagnostics().state==='saved',null,{timeout:8000});
   await page.screenshot({path:join(dir,'scale-learning-saved.png')});
   out.scaleSaved=await diag();
   await visit('reception');await page.locator('#open-map').click();
   await page.locator('#hospital-cutaway').click();
   await page.screenshot({path:join(dir,'hospital-cutaway.png')});await reset();
   await visit('ward');
   await page.screenshot({path:join(dir,'ward-upright-screen.png')});
  }
 }
 if(stage==='devices'){
  const manifest=await page.request.get(new URL('/asset_manifest.json',page.url()).href).then(r=>r.json());
  out.devices=[];
  for(const room of manifest.rooms){
   await visit(room.id);
   const buttons=page.locator('#room-devices button');
   for(const [i,device] of room.devices.entries()){
    await buttons.nth(i).click();
    await page.locator('#lesson-close:visible').waitFor({timeout:5000});
    const detail=(await diag()).workbench;
    out.devices.push({room:room.id,id:device.id,label:await buttons.nth(i).textContent(),detail});
    await page.locator('#lesson-close').click();
   }
  }
 }
 if(stage==='doorways'||stage==='exotic-door'){
  const manifest=await page.request.get(new URL('/asset_manifest.json',page.url()).href).then(r=>r.json());
  out.doorways=[];
  for(const room of manifest.rooms.filter(r=>r.door_z!==undefined&&(stage==='doorways'||r.id==='exotic'))){
   await visit(room.id);
   const x=room.navigation_position[0],z=room.door_z,sign=z>0?1:-1;
   const row={id:room.id,entry:null,exit:null};out.doorways.push(row);
   try{
    const aisle=[x,1.64,z-sign*2.05];
    const initial=await diag();
    if(room.id==='surgery')await toward([23.1,1.64,-3.23]);
    if(room.id==='exotic'){
     await toward([11.08,1.64,-6.88]);
     await toward([11.08,1.64,-4.76]);
     await toward([12,1.64,-4.67]);
    }
    await toward(aisle,4200,.23);
    const outside=await diag();row.exit={start:initial.position,end:outside.position,room:outside.room,door:outside.doorState.find(d=>d.id===room.id)};
    if(room.id==='ward'||room.id==='pharmacy'||room.id==='canine'){
     await lookAt([x,1.45,z+sign*3]);
     const data=await diag();
     row.fromHallCharacters=data.characters;
     await page.screenshot({path:join(dir,'from-hall-'+room.id+'.png')});
    }
    await toward([x,1.64,z+sign*.84],4200,.23);
    const inside=await diag();row.entry={start:outside.position,end:inside.position,room:inside.room,door:inside.doorState.find(d=>d.id===room.id)};
   }catch(e){
    const a=await diag();row.issue=e.message;row.final={position:a.position,room:a.room,movement:a.movement};
   }
  }
 }
 if(stage==='outside-doors'){
  out.doorways=[];
  for(const spec of [
   {id:'main-entry',inner:[25.75,1.64,1.35],outer:[29.2,1.64,1.35]},
   {id:'side-entry',inner:[-1.72,1.64,3.2],outer:[-5.15,1.64,3.2]}
  ]){
   await visit('reception');
   await page.locator('#open-map').click();
   await page.locator('#map-rooms button[data-room-id="'+spec.id+'"]').click();
   await page.waitForFunction(()=>window.trainingDiagnostics().room==='outside');
   const row={id:spec.id};out.doorways.push(row);
   try{
    const start=await diag();await toward(spec.inner,4800,.24);
    const inside=await diag();row.entry={start:start.position,end:inside.position,room:inside.room,door:inside.doorState.find(d=>d.id===spec.id)};
    await toward(spec.outer,4800,.24);
    const outside=await diag();row.exit={start:inside.position,end:outside.position,room:outside.room,door:outside.doorState.find(d=>d.id===spec.id)};
   }catch(e){const a=await diag();row.issue=e.message;row.final={position:a.position,movement:a.movement};}
  }
 }
 const all=['reception','canine','feline','exotic','tcm','surgery','pharmacy','lab','imaging','ward','grooming'];
 const ids=['verified','published','resume-baseline','15-movement','16-movement'].includes(stage)?all:stage==='original-spawn'?['pharmacy','imaging','ward','lab']:[];
 for(const id of ids){
  await visit(id);
  const row={id,initial:await diag(),movement:[]};
  out.rooms.push(row);
  for(const k of ['w','s','a','d','ArrowUp','ArrowDown','ArrowLeft','ArrowRight']){
   await reset();
   row.movement.push(await sample(k.length===1?'WASD':'Arrow',k,()=>key(k)));
  }
  for(const [direction,code] of [['forward','KeyW'],['backward','KeyS'],['left','KeyA'],['right','KeyD']]){
   const button=page.locator('.controls button[data-key="'+code+'"]');
   await reset();
   row.movement.push(await sample('click',direction,async()=>{for(let i=0;i<3;i++){await button.click({delay:50});await page.waitForTimeout(20);}}));
   await reset();
   row.movement.push(await sample('hold',direction,async()=>{await button.hover();await page.mouse.down();try{await page.waitForTimeout(350);}finally{await page.mouse.up();}}));
  }
  await reset();
  await drag(95,15);
  row.drag=(await diag()).camera;
  await reset();row.reset=(await diag()).position;
  if(stage==='published'){
   await page.locator('#open-modules').click();
   await page.locator('#modules[open]').waitFor();
   await page.locator('#modules button').first().click();
   row.afterTeaching=await sample('WASD','w',()=>key('w'));
   await reset();
   await page.locator('#view-assistant').click();
   await page.locator('#assistant-panel:visible').waitFor();
   await page.getByRole('link',{name:'虚拟医院',exact:true}).click();
   row.afterAI=await sample('WASD','w',()=>key('w'));
  }
  if(['reception','pharmacy','lab','imaging','ward'].includes(id))await page.screenshot({path:join(dir,stage+'-'+engine+'-'+id+'.png')});
 }
}catch(e){out.failure=e.stack;process.exitCode=1;}
finally{
 writeFileSync(join(dir,stage+'-'+engine+'.json'),JSON.stringify(out,null,2));
 console.log(JSON.stringify({engine,errors:out.errors,failure:out.failure,rooms:out.rooms.map(r=>[r.id,r.initial.position,r.movement.filter(m=>m.distance<.07).map(m=>[m.input,m.direction,Math.round(m.distance*100)/100]),r.drag])}));
 await browser.close();
}
