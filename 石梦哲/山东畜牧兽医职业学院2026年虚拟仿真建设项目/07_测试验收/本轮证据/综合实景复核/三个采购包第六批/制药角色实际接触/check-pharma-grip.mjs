import assert from 'node:assert/strict';
import {chromium} from '../../../../.work/pw/package/index.mjs';
import {mkdirSync,writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
const dir=new URL('../../../../.work/phase-current-review/pharma-grip-test/',import.meta.url);
mkdirSync(dir,{recursive:true});
const engine=process.argv[2]||'chrome', base='http://127.0.0.1:'+(process.argv[4]||'8851');
const earlyClose=process.argv.includes('--early-close');
const meshAudit=process.argv.includes('--mesh-audit');
const modules=process.argv[3]?.split(',')||['m01','m02','m03','m04','m05','m06','m07'];
const ctx=await chromium.launchPersistentContext(fileURLToPath(new URL(engine+'-'+process.pid,dir)),{
 executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':'C:/Program Files/Google/Chrome/Application/chrome.exe',
 headless:true,viewport:{width:1280,height:880},args:['--disable-background-networking','--disable-component-update'],
});
const page=ctx.pages()[0],report={engine,modules:{},errors:[]};
const checkList={m01:['install_filter','spray_valve'],m02:['transfer_valve'],m03:['reject_ampoules'],m04:['load_cart','cart_into_cabinet','cabinet_power','run_cycle','unload_cart','leak_reject'],m05:['start_fill','oral_reject'],m06:['load_trays','power_up','finish_lyo','aseptic_transfer'],m07:['extract_repeat_heat','drain_condensate']};
const pieces={m01:['washer_filter_insert'],m03:['ampoule_burnt_body','ampoule_burnt_tip'],m04:['sterilizer_sample_carriage'],m05:['oral_reject_sample'],m06:['freeze_training_tray'],m07:['extract_condensate_valve']};
const answers={gmp_gown:'补核资格后再入区',gmp_clearance:'先隔离并完成清场',gmp_quality:'记录批次、观察与处置',
 verify_fill:'关闭入槽阀',wash_sample_result:'继续自动操作',charge_temperature:'等待达标后再投料',adsorption_choice:'执行',ph_decision:'执行',concentration:'2',
 trial_defect:'泡头',reject_ampoules:'四件缺陷样本',leak_reject:'隔离并记录',oral_reject:'单独隔离并记录',
 evaluate_freeze:'维持当前阶段并复核',transition_curve:'继续观察一次干燥',collapse_fault:'分别记录现象和曲线证据',
 final_condensate:'按教学卡完成结束排放并记录'};
page.on('pageerror',error=>report.errors.push(error.message));
page.on('dialog',dialog=>dialog.accept());
page.setDefaultTimeout(14000);
const pending=path=>page.waitForResponse(reply=>new URL(reply.url()).pathname==='/api/pharma/'+path);
const grab=()=>page.evaluate(()=>pharmaDiagnostics());
const evidenceDirectory=meshAudit?new URL('./',import.meta.url):dir;
const save=()=>writeFileSync(new URL(engine+(meshAudit?'-mesh-audit':earlyClose?'-freeze-door':modules.length===1&&modules[0]==='m06'?'-freeze':'-grip')+'.json',evidenceDirectory),JSON.stringify(report,null,2));
function installMeshAudit(){
  const records={};
  window.meshContact=records;
  const hullCache=new WeakMap();
  const raw=(geometry,i)=>{
    const p=geometry.attributes.position;
    return [p.getX(i),p.getY(i),p.getZ(i)];
  };
  const clip=(polygon,normal,edge)=>{
    const result=[];
    for(let i=0;i<polygon.length;i++){
      const a=polygon[(i+polygon.length-1)%polygon.length],b=polygon[i];
      const product=p=>normal[0]*p[0]+normal[1]*p[1]+normal[2]*p[2];
      const da=edge-product(a),db=edge-product(b);
      if((da>=0)!==(db>=0)){
        const u=da/(da-db);
        result.push(a.map((v,k)=>v+(b[k]-v)*u));
      }
      if(db>=0)result.push(b);
    }
    return result;
  };
  const broad=(a,b,padding=0)=>[0,1,2].every(i=>a[i]<b[i+3]+padding&&a[i+3]>b[i]-padding);
  const extent=points=>[0,1,2].map(i=>Math.min(...points.map(p=>p[i])))
      .concat([0,1,2].map(i=>Math.max(...points.map(p=>p[i]))));
  const array=v=>[v.x,v.y,v.z];
  function inspectMesh(mesh,meshId,prop,limit,bounds,faces,THREE){
    if(!mesh.visible||mesh===prop)return null;
    const geometry=mesh.geometry,index=geometry.index,position=geometry.attributes.position;
    const holder=new THREE.Vector3();
    const meshCandidates=[];
    if(mesh.isSkinnedMesh)mesh.skeleton.update();
    else {
      if(!geometry.boundingBox)geometry.computeBoundingBox();
      const world=geometry.boundingBox.clone().applyMatrix4(mesh.matrixWorld);
      if(!broad(array(world.min).concat(array(world.max)),bounds,.0002))return null;
    }
    const pose=Array.from({length:position.count},(_,i)=>{
      mesh.getVertexPosition(i,holder).applyMatrix4(mesh.matrixWorld);
      prop.worldToLocal(holder);
      return array(holder);
    });
    for(let i=0;i<(index?.count??pose.length);i+=3){
      const triangle=[0,1,2].map(offset=>pose[index?index.getX(i+offset):i+offset]);
      if(!broad(extent(triangle),limit,.00015))continue;
      let inside=triangle;
      for(const [normal,edge] of faces){
        if(!inside.length)break;
        inside=clip(inside,normal,edge);
      }
      if(!inside.length)continue;
      const center=inside.reduce((sum,p)=>sum.map((v,k)=>v+p[k]/inside.length),[0,0,0]);
      const depth=Math.min(...faces.map(([n,edge])=>edge-(n[0]*center[0]+n[1]*center[1]+n[2]*center[2])));
      if(depth>.00010){
        meshCandidates.push({triangle:i/3,point:center,depthMm:depth*1000});
      }
    }
    if(!meshCandidates.length)return null;
    meshCandidates.sort((a,b)=>b.depthMm-a.depthMm);
    return {mesh:meshId,triangles:meshCandidates.length,...meshCandidates[0]};
  }
  window.auditPharmaMesh=(state,staff,model,THREE)=>{
    const {item}=state||{}, step=item?.step;
    if(!['load_trays','finish_lyo','aseptic_transfer'].includes(step)||!item.items[0])return;
    const record=records[step]??={tested:[],meshes:[],prop:null};
    const progress=state.auditProgress;
    if(!Number.isFinite(progress))return;
    const tick=Math.floor(progress*40);
    if(record.tested.some(frame=>frame.tick===tick))return;
    const prop=item.items[0];
    if(!prop.geometry.boundingBox)prop.geometry.computeBoundingBox();
    const local=prop.geometry.boundingBox;
    const localBox=array(local.min).concat(array(local.max));
    if(!record.prop){
      const {geometry}=prop;
      const vertices=Array.from({length:geometry.attributes.position.count},(_,i)=>raw(geometry,i));
      const idx=geometry.index;
      const points=vertices.map(v=>new THREE.Vector3(...v));
      const center=local.getCenter(new THREE.Vector3());
      const faces=new Map();
      for(let i=0;i<(idx?.count??vertices.length);i+=3){
        const [a,b,c]=[0,1,2].map(j=>points[idx?idx.getX(i+j):i+j]);
        const n=b.clone().sub(a).cross(c.clone().sub(a)).normalize();
        if(n.lengthSq()<.9)continue;
        let edge=n.dot(a);
        if(n.dot(center)>edge){n.negate();edge=-edge;}
        const face=[...n.toArray(),edge].map(value=>Math.round(value*100000)).join(',');
        faces.set(face,[n.toArray(),edge]);
        if(points.some(v=>n.dot(v)>edge+.000015))throw Error('The parcel has a non-convex face');
      }
      const hull=[...faces.values()];
      hullCache.set(prop,hull);
      record.prop={name:prop.name,localBox,vertices:vertices.length,hullFaces:hull.length,
        totalTriangles:(idx?.count??vertices.length)/3,convex:true};
    }
    prop.updateWorldMatrix(true,false);
    const world=local.clone().applyMatrix4(prop.matrixWorld);
    const bounds=array(world.min).concat(array(world.max));
    const frame={tick,progress,stage:state.stage,propBoundsM:bounds,intersections:[]};
    const targets=[];
    model.updateMatrixWorld(true);
    model.traverse(mesh=>{
      if(mesh.isMesh&&mesh!==prop&&/lyophilizer|shelf_stack/.test(mesh.userData.station||mesh.userData.targetStation||'')){
        targets.push([mesh,mesh.name]);
      }
    });
    for(const worker of staff){
      worker.actor.updateMatrixWorld(true);
      worker.model.traverse(mesh=>{
        if(mesh.isMesh)targets.push([mesh,worker.actor.userData.actorId+'/'+mesh.name]);
      });
    }
    if(!record.meshes.length)record.meshes=targets.map(([,id])=>id);
    for(const [mesh,id] of targets){
      const intrusion=inspectMesh(mesh,id,prop,localBox,bounds,hullCache.get(prop),THREE);
      if(intrusion)frame.intersections.push(intrusion);
    }
    record.tested.push(frame);
  };
}
if(meshAudit){
  await page.addInitScript(installMeshAudit);
  await page.route('**/pharma/production.js',async handler=>{
    const response=await handler.fetch();
    const use=await response.text();
    const marks=[
      ["    const t=clamp01((action.elapsed-approach)/2.1);","    action.auditProgress=t;"],
      ["    const t=clamp01((elapsed-routeDuration)/1.68);","    action.auditProgress=t;"],
      ["    const activeActor=activeContact?.person||(phase?staff[phase.actor]:null);",
        "    window.auditPharmaMesh?.(activeContact,staff,model,THREE);"],
    ];
    const modified=marks.reduce((source,[anchor,extra])=>{
      assert(source.includes(anchor),'Live audit hook location mismatched');
      return source.replace(anchor,anchor+'\n'+extra);
    },use);
    await handler.fulfill({response,body:modified});
  });
}
try{
 await page.goto(base+'/portal/');
 await page.locator('#demo-list .demo-quick').nth(engine==='edge'?1:0).click();
 await page.locator('#home-panel:visible').waitFor();
 for(const module of modules){
  const outcomes={contacts:{},errors:[],checkedPieces:pieces[module]||[]};
  report.modules[module]=outcomes;
  await page.goto(base+'/pharma/?grip='+module+'#'+module,{waitUntil:'domcontentloaded'});
  await page.waitForFunction(id=>pharmaDiagnostics()?.module===id&&pharmaDiagnostics()?.production?.ready,module);
  if(module==='m06')await page.evaluate(()=>{
    window.traySweep={};
    window.handoffFrames=[];
    function capture(){
      const frame=pharmaDiagnostics().production.handContact;
      if(frame?.chamber&&frame.samples>0){
        const frames=window.traySweep[frame.step]??=[];
        if(!frames.length||frames.at(-1).samples!==frame.samples||frames.at(-1).stage!==frame.stage)
          frames.push({...frame,doors:pharmaDiagnostics().doors,frontClosed:pharmaDiagnostics().equipmentState?.frontClosed});
      }
      if(frame?.kind==='handoff'&&frame.hands){
        const last=window.handoffFrames.at(-1);
        if(last?.progress!==frame.progress)window.handoffFrames.push(frame);
        if(frame.hands.filter(hand=>hand.holding).length===2)document.documentElement.dataset.handoffHold='2';
      }
      requestAnimationFrame(capture);
    }
    requestAnimationFrame(capture);
  });
  const start=pending('start');
  await page.locator('[data-mode="practice"]').click();
  let run=await (await start).json();
  for(const step of run.plan){
    if((await grab()).machine!==step.equipment)await page.locator('[data-machine="'+step.equipment+'"]').click();
    if(step.profile)await page.locator('#profile').selectOption(step.profile);
    if(step.interaction==='inspection')await page.locator('#check-part').selectOption(step.part||{index:1});
    if(step.id==='cycle_complete')await page.waitForTimeout(run.equipmentState.cycleDuration*1000+250);
    if(['sample_clock','sample_second'].includes(step.id))await page.waitForTimeout(3150);
    const reply=pending('action');
    await page.locator('#steps button[data-step="'+step.id+'"]').click();
    if(step.parameter){
      await page.locator('#instrument-reading').fill(String(step.parameter.target));
      await page.locator('#instrument-form button[type=submit]').click();
    }else if(step.question){
      await page.locator('#operation-options').getByRole('button',{name:answers[step.id]||step.options[0],exact:true}).click();
    }
    const response=await reply;
    run=await response.json();
    assert.equal(response.status(),200,JSON.stringify(run));
    assert.equal(run.events.at(-1).ok,true,step.id+' '+run.message);
    if(earlyClose&&module==='m06'){
      if(step.id==='load_trays')continue;
      if(step.id==='close_door'){
        assert.equal(run.equipmentState.frontClosed,true);
        await page.waitForFunction(()=>{
          const state=pharmaDiagnostics();
          return state.production.completedContact?.step==='load_trays'&&
            Math.abs(state.doors.door_front_frame.x-state.doors.door_front_frame.origin)>1.60;
        },{},{timeout:21000});
        outcomes.earlyClose={doorAfterRelease:(await grab()).doors,frames:await page.evaluate(()=>window.traySweep.load_trays)};
        assert(outcomes.earlyClose.frames.some(frame=>frame.stage==='holding'&&frame.frontClosed));
        for(const frame of outcomes.earlyClose.frames.filter(frame=>frame.stage==='holding')){
          for(const door of Object.values(frame.doors))assert(Math.abs(door.x-door.origin)<.003);
        }
        break;
      }
    }
    if(checkList[module].includes(step.id)){
      const observations=[];
      try{
        await page.waitForFunction(id=>{
          const state=pharmaDiagnostics().production;
          return state.handContact?.step===id&&['holding','blocked'].includes(state.handContact.stage);
        },step.id,{timeout:18500});
        for(let index=0;index<6;index++){
          const current=await page.evaluate(()=>{
            const contact=pharmaDiagnostics().production.handContact;
            return contact&&{...contact,panel:{
              task:document.querySelector('#production-task').textContent,
              actor:document.querySelector('#production-actor').textContent,
              status:document.querySelector('#production-status').textContent
            }};
          });
          if(current?.step===step.id)observations.push(current);
          if(index===2&&['install_filter','load_cart','load_trays','oral_reject'].includes(step.id))
            await page.screenshot({path:fileURLToPath(new URL(engine+'-'+step.id+'.png',dir))});
          if(step.id==='aseptic_transfer'&&index===4){
            await page.waitForFunction(()=>document.documentElement.dataset.handoffHold==='2');
            await page.screenshot({path:fileURLToPath(new URL(engine+'-aseptic_transfer.png',dir))});
          }
          await page.waitForTimeout(100);
        }
        await page.waitForFunction(id=>{
          const state=pharmaDiagnostics().production;
          return state.completedContact?.step===id&&state.queuedContacts===0;
        },step.id,{timeout:17000});
        const state=(await grab()).production;
        outcomes.contacts[step.id]={samples:observations,completion:state.completedContact};
        console.log(engine,module,step.id,state.completedContact.maxWhileHeld,state.completedContact.travel);
      }catch(error){
        outcomes.errors.push({step:step.id,message:String(error).split('\n')[0],latest:(await grab()).production});
        console.log(engine,module,step.id,String(error).split('\n')[0]);
      }
      if(step.id==='aseptic_transfer'){
        outcomes.handoff=await page.evaluate(()=>window.handoffFrames);
        const stages=outcomes.handoff.map(frame=>frame.hands.filter(hand=>hand.holding).map(hand=>hand.actor));
        assert(stages.some(actors=>actors.length===2),'Both participants never held the item together');
        assert(stages.some(actors=>actors.length===1&&actors[0].endsWith('-qc')),'Giver had no exclusive hold');
        assert(stages.some(actors=>actors.length===1&&!actors[0].endsWith('-qc')),'Receiver had no exclusive hold');
        assert.equal(stages.at(-1).length,0,'Sample was not released');
        assert(outcomes.handoff.at(-1).parts[0].visible,'Sample is hidden after release');
      }
      save();
    }
    if(step.id===checkList[module].at(-1)){
      if(module==='m06'){
        outcomes.traySweep=await page.evaluate(()=>window.traySweep);
        if(meshAudit)outcomes.meshAudit=await page.evaluate(()=>window.meshContact);
        for(const id of ['load_trays','finish_lyo']){
          for(const frame of outcomes.traySweep[id].filter(sample=>sample.stage==='holding')){
            for(const door of Object.values(frame.doors))assert(Math.abs(door.x-door.origin)<.003);
          }
        }
      }
      break;
    }
  }
 }
}finally{
 save();
 await ctx.close();
}
