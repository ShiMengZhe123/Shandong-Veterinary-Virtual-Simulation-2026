import * as THREE from 'three';
import { GLTFLoader } from '/vendor/addons/loaders/GLTFLoader.js';
import {createProduction} from './production.js';
import {createWayfinding,plan as planRoute} from '/wayfinding.js';
import {clone as cloneSkinned} from '/vendor/addons/utils/SkeletonUtils.js';
import {attachGuideFace} from '/guide-face.js';
import {createRoamingView} from '/roaming-view.js';
import {displayName,displayTerm,displayError,modelLabel,registerModelNames} from '/display-names.js';

const $=id=>document.getElementById(id);
const all=selector=>Array.from(document.querySelectorAll(selector));
const host=$('scene');
const world=new THREE.Scene();
world.background=new THREE.Color('#c2d3d5');
const camera=new THREE.PerspectiveCamera(62,1,.05,85);
camera.rotation.order='YXZ';
const renderer=new THREE.WebGLRenderer({antialias:true});
renderer.setPixelRatio(Math.min(devicePixelRatio,1.65));
renderer.toneMapping=THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure=1.25;
renderer.shadowMap.enabled=true;
renderer.shadowMap.type=THREE.PCFSoftShadowMap;
host.append(renderer.domElement);
const canvas=renderer.domElement;
canvas.setAttribute('aria-label','第一人称虚拟制药工厂');
const roaming=createRoamingView({scene:world,eye:camera,button:$('roaming-view'),canvas,blocked:(x,z)=>!clear(x,z)});
world.add(new THREE.HemisphereLight('#f3ffff','#839991',2.3));
const sun=new THREE.DirectionalLight('#f9f8e9',2.5);
sun.position.set(9,13,5);
sun.castShadow=true;
sun.shadow.mapSize.set(2048,2048);
Object.assign(sun.shadow.camera,{left:-22,right:22,top:21,bottom:-22,far:48});
sun.shadow.normalBias=.025;
world.add(sun);
const studio=new THREE.DirectionalLight('#b5e4e8',1.25);
studio.position.set(-8,4,-10);
world.add(studio);

const loader=new GLTFLoader();
const keys=new Set(),pointerKeys=new Map();
const aliases={ArrowUp:'KeyW',ArrowDown:'KeyS',ArrowLeft:'KeyA',ArrowRight:'KeyD'};
const move=new THREE.Vector3(),up=new THREE.Vector3(0,1,0);
const ray=new THREE.Raycaster();
const targets=new Map(),solids=[];
const inspectionOptions=new Map();
const factory='/pharma/factory.glb';
let courseKit=null;
let course,active='',sceneInfo={},model,drag;
let run=null,mode='study',machine=null,busy=false,loading=false;
let animation=null,inspection=[],partMark,request=0;
let progressSensor='';
let staff=null,workerBase=null,production=null;
let guideActor=null,guideMixer=null,guideFace=null,stationFace=null,guideClips=[],factoryRoute=[];
let arrivedStation=null;
let routeClearance=.22;
const bayTargets=new Map();
const walkBounds=()=>active?[-6,6,-4,5]:[-20,20,-11,17];
const mapPoint=(x,z)=>[(x+20)/40*100,(z+11)/28*100];
function drawFactoryMap(){
 const map=$('factory-map'),ctx=map.getContext('2d');
 ctx.fillStyle='#e7eeeb';ctx.fillRect(0,0,map.width,map.height);
 const pixel=(x,z)=>mapPoint(x,z).map((v,i)=>v/100*(i?map.height:map.width));
 for(const [id,[x,z]] of Object.entries(sceneInfo.bays||{})){
   const [u,v]=pixel(x,z);
   ctx.fillStyle=nav.status().target===id?'#91cbba':'#c1d1cb';
   ctx.fillRect(u-28,v-13,56,26);
   ctx.fillStyle='#153731';ctx.font='12px sans-serif';
   ctx.fillText(displayTerm('pharmaModuleShort',id,'工艺区'),u-23,v+4,46);
 }
 ctx.strokeStyle='#106954';ctx.lineWidth=3;ctx.beginPath();
 factoryRoute.forEach(([x,z],i)=>i?ctx.lineTo(...pixel(x,z)):ctx.moveTo(...pixel(x,z)));
 ctx.stroke();
 ctx.fillStyle='#13343a';ctx.beginPath();ctx.arc(...pixel(camera.position.x,camera.position.z),4,0,Math.PI*2);ctx.fill();
}
const nav=createWayfinding({scene:world,rooms:[],deviceNames:{},blocked:(x,z)=>!clear(x,z,routeClearance),camera,
 retryRoute:()=>{
   if(routeClearance<=.22)return false;
   routeClearance=.22;
   return true;
 },
 bounds:walkBounds,mapScale:mapPoint,planElement:$('factory-guide'),dirty:()=>{},
 onRoute:route=>{factoryRoute=route;drawFactoryMap();},
 message:value=>{
   clearStationArrival();
   $('factory-guide-status').textContent=value;
   $('factory-cancel').disabled=!nav.status().target;
 },
 onArrival:destination=>{
   if(!destination.device)return;
   arrivedStation=destination;
   $('factory-open-station').textContent='进入'+destination.stationName+'工位';
   $('factory-open-station').hidden=false;
 }});
function clearStationArrival(){
 arrivedStation=null;
 $('factory-open-station').hidden=true;
}
function checkStationArrival(){
 if(!arrivedStation)return;
 const [x,,z]=arrivedStation.navigation_position;
 if(Math.hypot(camera.position.x-x,camera.position.z-z)>.6){
   clearStationArrival();
   $('factory-guide-status').textContent='已离开设备操作位，可重新规划路线。';
 }
}
$('factory-open-station').onclick=()=>{
 if(arrivedStation)open(arrivedStation.moduleId,false,arrivedStation.device);
};
function walkTo(module,station,stationName){
 const box=station?bayTargets.get(module.id+'/'+station):null;
 if(station&&!box){nav.cancel('总览中未找到'+stationName+'的操作位。');return false;}
 const bay=sceneInfo.bays?.[module.id];
 if(!bay)return false;
 const center=box?.getCenter(new THREE.Vector3());
 const [x,z]=center?[center.x,box.max.z]:[bay[0],bay[1]-1];
 const candidates=box?[
   ...[0,.45,-.45].flatMap(offset=>[
     [x+offset,1.63,box.max.z+.65],[x+offset,1.63,box.min.z-.65],
     [box.min.x-.65,1.63,center.z+offset],[box.max.x+.65,1.63,center.z+offset],
   ]),
 ]:[0,.55,-.55,1,-1].flatMap(dx=>[1.05,1.55,2.15].map(dz=>[x+dx,1.63,z+dz]));
 let target=null;
 for(const clearance of [.34,.22]){
   const blocked=(u,v)=>!clear(u,v,clearance);
   let best=Infinity;
   for(const point of candidates){
     if(blocked(point[0],point[2]))continue;
     const route=planRoute(camera.position,point,blocked,walkBounds());
     if(route&&route.length<best){target=point;best=route.length;}
   }
   if(target){routeClearance=clearance;break;}
 }
 if(!target){nav.cancel('当前位置无法到达该工位，请移至主通道后重试。');return false;}
 return nav.start({id:station?module.id+'/'+station:module.id,label:station?module.name+' · '+stationName:module.name,
   device:station||null,moduleId:module.id,stationName,navigation_position:target});
}
function welcome(){
 $('factory-guide').open=true;
 $('factory-guide-status').textContent='可查询七个工艺区和工位设备。';
 const clip=guideClips.find(item=>item.name==='Turn');
 if(clip&&guideMixer){
   const action=guideMixer.clipAction(clip);
   action.reset().setLoop(THREE.LoopOnce,1).play();
 }
}
$('factory-cancel').onclick=()=>nav.cancel();
$('factory-speak').onclick=()=>{
 guideFace?.speak($('factory-guide-status').textContent,$('factory-speak'),'播报导览');
};
const FactorySpeechRecognition=window.SpeechRecognition||window.webkitSpeechRecognition;
if(typeof FactorySpeechRecognition?.available==='function'&&'processLocally' in FactorySpeechRecognition.prototype){
 const voice=$('factory-voice');
 FactorySpeechRecognition.available({langs:['zh-CN'],processLocally:true})
   .then(availability=>{voice.hidden=availability!=='available';}).catch(()=>{});
 voice.onclick=()=>{
   if(active)return;
   const recognition=new FactorySpeechRecognition();
   recognition.lang='zh-CN';
   recognition.processLocally=true;
   voice.disabled=true;
   recognition.onresult=event=>{
     $('factory-query').value=event.results[0][0].transcript;
     $('factory-walk').requestSubmit();
   };
   recognition.onerror=()=>{$('factory-guide-status').textContent='未能识别语音，请重试或输入工艺区和设备名称。';};
   recognition.onend=()=>{voice.disabled=false;};
   window.addEventListener('pagehide',()=>recognition.abort(),{once:true});
   try{recognition.start();}catch{voice.disabled=false;}
 };
}
$('factory-destination').onchange=()=>{
 const module=course?.modules.find(item=>item.id===$('factory-destination').value);
 if(module)walkTo(module);
};
let guideSearch=0;
$('factory-walk').onsubmit=async event=>{
 event.preventDefault();
 const query=$('factory-query').value.trim();
 if(!query||active)return;
 const currentRequest=++guideSearch;
 const normalized=query.toLowerCase();
 const module=course.modules.find(item=>item.name===query||item.id===normalized);
 if(module){$('factory-destination').value=module.id;walkTo(module);return;}
 try{
   const entries=await Promise.all(course.modules.map(async item=>({module:item,equipment:(await api('course?module='+item.id)).equipment})));
   if(active||currentRequest!==guideSearch)return;
   const matches=entries.flatMap(({module,equipment})=>Object.entries(equipment)
     .filter(([id,name])=>normalized===module.id+'/'+id||name.includes(query)||query.includes(name))
     .map(([id,name])=>({module,id,name})));
   const exact=matches.filter(item=>item.name===query||normalized===item.module.id+'/'+item.id);
   const found=exact.length?exact:matches;
   if(found.length!==1){
     nav.cancel(found.length?'找到多个匹配工位，请使用完整设备名称或编号 '+found.map(item=>item.module.id+'/'+item.id).join('、')+'。':'未找到匹配的工艺区或设备。');
     return;
   }
   const [{module:destination,id,name}]=found;
   $('factory-destination').value=destination.id;
   walkTo(destination,id,name);
 }catch(error){$('factory-guide-status').textContent=displayError(error);}
};
const m01Actions={
 fill:[['washer_water','liquid']],heating:[['washer_water','pulse']],spray:[['washer_rods','lift']],
 sample:[['washer_rods','lift']],ultrasonic:[['washer_rods','lift']],autowash:[['washer_rods','lift'],['ampoule_','travel']],
 warmup:[['tunnel_air','pulse']],day_mode:[['ampoule_','travel']],transfer:[['ampoule_','travel'],['tunnel_air','pulse']]
};
const modesByStep={
 charge_water:['liquid'],add_material:['liquid'],stir_concentrate:['rotate'],pump_transfer:['rotate','pulse'],
 receive_dilute:['liquid'],add_dilution:['liquid'],stir_dilute:['rotate'],filter_inspect:['pulse'],
 trial_seal:['lift'],set_fill:['lift'],auto_start:['travel','lift'],
 load_cart:['travel'],close_front:['slide'],run_cycle:['pulse'],open_rear:['slide','travel'],
 start_fill:['travel','lift'],transfer_capper:['travel','rotate'],start_capper:['rotate','lift'],
 load_trays:['lift'],close_door:['slide'],power_up:['rotate'],pre_freeze:['rotate'],primary_dry:['rotate'],
 secondary_dry:['rotate'],finish_lyo:['lift'],charge_extract:['liquid'],heat_extract:['pulse'],
 mix_extract:['rotate'],drain_extract:['liquid'],filter_extract:['pulse'],receive_extract:['liquid'],
 feed_evaporator:['liquid'],concentrate:['liquid','rotate']
};
const broadSteps=new Set(['auto_start','start_fill','transfer_capper','open_rear','run_cycle','heat_extract','drain_extract','concentrate']);
const pulse=(t)=>Math.sin(Math.PI*t);
const show=(id,on)=>{$(id).hidden=!on;};
const stopInput=()=>{keys.clear();pointerKeys.clear();};
const modelMeta=result=>result.userData.gltfExtensions||result.userData;
const currentModule=()=>course?.modules.find(m=>m.id===active);
const movementKeys=Object.values(aliases);
function diagnostics(){
 return {module:active,position:camera.position.toArray(),yaw:camera.rotation.y,mode,machine,ready:!!model&&!loading,
   progress:run?.progress||0,saved:Boolean(run?.saved),score:run?.saved?run.score:null,
   equipmentState:run?.equipmentState||null,
   processParts:getMeshes().filter(part=>part.userData.processOrigin).map(part=>
     ({id:part.name,visible:part.visible,position:part.position.toArray(),yaw:part.rotation.y,light:part.userData.indicator?part.material.emissive.getHex():undefined})),animated:!!animation,animatedNodes:animation?.nodes.length||0,colliders:solids.length,
   navigation:nav.status(),guideFace:(guideFace||stationFace)?.diagnostics()||null,roaming:roaming.state(),
   stations:[...targets.keys()],inside:inspection.length>0,
    selectedPart:partMark?.object?{
      id:processPartId(partMark.object),label:modelLabel(partMark.object,{module:active}),
      bounds:new THREE.Box3().setFromObject(partMark.object,true).min.toArray()
        .concat(new THREE.Box3().setFromObject(partMark.object,true).max.toArray())
    }:null,
   doors:Object.fromEntries(doorMeshes.map(({node,origin})=>[node.name,{motion:node.userData.motion,x:node.position.x,origin}])),
   staff:staff?{id:staff.actor.userData.actorId,role:staff.actor.userData.role,position:staff.actor.position.toArray()}:null,
   production:production?.diagnostics()||null,frame:{fps:Math.round(fps),drawCalls:renderer.info.render.calls,
     geometries:renderer.info.memory.geometries,textures:renderer.info.memory.textures},
   heap:performance.memory?.usedJSHeapSize||null};
}
window.pharmaDiagnostics=diagnostics;
async function api(route,body){
 const res=await fetch('/api/pharma/'+route,body===undefined?{}:{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const payload=await res.json();
 if(!res.ok)throw Error(payload.error||'实训服务暂不可用');
 return payload;
}
const identity=fetch('/api/teaching/me').then(response=>response.json()).catch(()=>null);
const agentThreads=new Map();
let agentRequest=null;
let clockReceivedAt=0;
const processSteps=()=>run?.plan||course?.steps||[];
const lessonPlayers=all('#reference video');
for(const player of lessonPlayers){
 player.addEventListener('play',()=>{
   for(const other of lessonPlayers)if(other!==player)other.pause();
 });
}
for(const section of all('#resources > details')){
 section.addEventListener('toggle',()=>{
   if(section.id==='reference'){
     for(const video of lessonPlayers){
       if(section.open)video.preload='metadata';
       else video.pause();
     }
   }
   if(!section.open||section.hidden)return;
   const area=getComputedStyle(section).display==='contents'?$('resources'):section;
   area.scrollIntoView({block:area.offsetHeight>innerHeight?'start':'nearest'});
 });
}
const agentKey=()=>['pharma',active,$('agent-role').value].join(':');
function clearAgent(){
 agentRequest?.abort();
 stationFace?.pause();
 $('agent-speak').hidden=true;
 $('agent-answer').textContent='';
 $('agent-sources').replaceChildren();
 $('agent-resources').replaceChildren();
 $('agent-status').textContent='';
 $('agent-duty').textContent=course?.agents.find(agent=>agent.id===$('agent-role').value)?.responsibility||'';
}
async function teachingRequest(route,body,signal,attempt=0){
 const response=await fetch('/api/teaching/'+route,{
   method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal,
 });
 if(!response.ok){
   const payload=await response.json();
   if(route==='assistant-ask'&&response.status===429&&payload.error==='本机模型正在处理另一个问题，请稍后再试'&&attempt<3){
      $('agent-status').textContent='本机模型正在回答其他问题，将自动重试（'+(attempt+1)+'/3）。';
      await new Promise(resolve=>{
        const timer=setTimeout(resolve,1000*2**attempt);
        signal.addEventListener('abort',()=>{clearTimeout(timer);resolve();},{once:true});
      });
      signal.throwIfAborted();
      return teachingRequest(route,body,signal,attempt+1);
   }
   throw Error(payload.error||'教学助手暂不可用');
 }
 return response;
}
$('agent-speak').onclick=()=>{
  stationFace?.speak($('agent-answer').textContent,$('agent-speak'),'播报回答');
};
$('agent-role').onchange=clearAgent;
$('agent-new').onclick=()=>{agentThreads.delete(agentKey());clearAgent();$('agent-question').focus();};
$('agent-form').onsubmit=async event=>{
 event.preventDefault();
 if(!active||(mode==='assessment'&&!run?.saved)||agentRequest)return;
 const query=$('agent-question').value.trim();
 if(!query)return;
 clearAgent();
 const request=new AbortController();
 agentRequest=request;
 const key=agentKey();
 const runId=run?.id;
 const button=event.currentTarget.querySelector('button[type=submit]');
 button.disabled=true;
 $('agent-status').textContent='正在联系本地模型…';
 try{
   let thread=agentThreads.get(key);
   if(!thread){
     const response=await teachingRequest('assistant-thread',{action:'create',scope:key},request.signal);
     thread=(await response.json()).id;
     agentThreads.set(key,thread);
   }
   const response=await teachingRequest('assistant-ask',{
     thread_id:thread,request_id:crypto.randomUUID(),query,context:runId?{run:runId}:{},
   },request.signal);
   let buffer='', completed=null;
   function accept(line){
     if(!line.trim())return;
     const event=JSON.parse(line);
     if(event.event==='delta')$('agent-answer').textContent+=event.text;
     if(event.event==='sources'){
       for(const source of event.items){
         const item=document.createElement('li');
         item.textContent=[source.title,source.source,source.review_status?displayTerm('reviewStatus',source.review_status,'审核状态待确认'):''].filter(Boolean).join(' · ');
         $('agent-sources').append(item);
       }
     }
     if(event.event==='error')throw Error(event.message);
     if(event.event==='done')completed=event;
   }
   for await(const chunk of response.body.pipeThrough(new TextDecoderStream())){
     buffer+=chunk;
     const lines=buffer.split('\n');
     buffer=lines.pop();
     for(const line of lines)accept(line);
   }
   accept(buffer);
   if(!completed)throw Error('本地模型连接中断');
   if(active){
      const controls=$('agent-resources');
      for(const [label,url] of [['打开课程知识图谱','/portal/?module='+active+'#courses'],['打开本模块知识点','#reference']]){
         const link=document.createElement('a');
         link.href=url;link.textContent=label;
         if(url.startsWith('#'))link.onclick=event=>{
           event.preventDefault();
           $('reference').open=true;
           $('reference').querySelector('summary').focus();
         };
         else {link.target='_blank';link.rel='noopener';}
         controls.append(link);
      }
      const records=document.createElement('button');
      records.type='button';records.textContent='打开本人学习报告';records.onclick=()=>$('reports').click();
      controls.append(records);
   }
   $('agent-speak').hidden=!stationFace||!$('agent-answer').textContent.trim();
   $('agent-status').textContent=completed.metrics?.truncated?'回答达到长度上限，已保存':'回答已保存';
 }catch(error){
   if(!request.signal.aborted)$('agent-status').textContent=displayError(error);
 }finally{
   if(agentRequest===request)agentRequest=null;
   button.disabled=false;
 }
};
function tell(message,error=false){
 $('feedback').textContent=message;
 $('feedback').classList.toggle('error',error);
}
function putCamera(x,y,z,look){
 camera.position.set(x,y,z);
 if(look)camera.lookAt(...look);
 else camera.rotation.set(-.095,0,0);
 camera.fov=62;
 camera.updateProjectionMatrix();
}
function overview(){putCamera(.5,2.23,12.0,[2.7,1.1,-4.2]);}
function reset(){
 stopInput();
 if(!active){putCamera(...(sceneInfo.spawn||[0,1.63,16.15]));return;}
 putCamera(...(sceneInfo.spawn||[0,1.63,3.45]));
}
function restoreInspection(){
 for(const {node,visible} of inspection)node.visible=visible;
 inspection=[];
 $('inspect').setAttribute('aria-pressed','false');
 $('inspect').textContent='查看内部';
 if(partMark){world.remove(partMark);partMark.geometry.dispose();partMark.material.dispose();partMark=null;}
 $('part').hidden=true;
 $('part-operation').hidden=true;
}
function choose(id,focus=false){
 if(!model||!course?.equipment[id]||!targets.has(id))return;
 restoreInspection();machine=id;
 if(focus){
    const box=targets.get(id),center=box.getCenter(new THREE.Vector3());
    const x=THREE.MathUtils.clamp(center.x,-5.35,5.35);
    const aim=[center.x,Math.min(1.38,Math.max(.72,center.y)),center.z];
    const spots=[[x,box.max.z+1.55],[x,box.max.z+.88],[x-.65,box.max.z+1.25],[x+.65,box.max.z+1.25]];
    const spot=spots.find(([cx,cz])=>clear(cx,cz));
    if(spot)putCamera(spot[0],1.63,spot[1],aim);
 }
 $('equipment').textContent=course.equipment[id];
 $('scene-state').textContent=course.equipment[id];
 for(const button of all('[data-machine]'))button.setAttribute('aria-pressed',String(button.dataset.machine===id));
 $('inspect').disabled=!getMeshes().some(node=>node.userData.station===id&&cover(node));
 draw();
}
function cover(node){
 return node.userData.cover||/^washer_window|^washer_hood|^tunnel_door|^tunnel_hood|^tunnel_inspection_window/.test(node.name);
}
const controllers={
 m04:{station:'autoclave_controls',cabinet:'autoclave',start:'run_cycle',front:'cabinet_front'},
 m06:{station:'lyophilizer_controls',cabinet:'lyophilizer',start:'power_up',front:'freeze_door'},
};
const controlLabels={pause:'停止',resume:'继续',reset_cycle:'复位计时',ack:'确认报警'};
let equipmentClock;
let doorMeshes=[];
let lastControlPaint=0;
const equipmentState=()=>run?.equipmentState;
const activeController=()=>controllers[active];

function bindDoorMeshes(){
 doorMeshes=getMeshes().filter(node=>Number.isFinite(node.userData.travelX))
   .map(node=>({node,origin:node.position.x}));
}
function doorAt(motion, moved){
 const parts=doorMeshes.filter(({node})=>node.userData.motion===motion);
 return parts.length>0&&parts.every(({node,origin})=>{
   const offset=moved?node.userData.travelX*(motion==='cabinet_rear'?1:-1):0;
   return Math.abs(node.position.x-origin-offset)<.003;
 });
}
function updateDoors(dt){
 if(mode==='study'&&production?.isPaused())return;
 const state=mode==='study'?production?.demoDoor():equipmentState();
 const controller=activeController();
 const trayInTransfer=active==='m06'&&mode!=='study'&&production?.trayTransferPending();
 const loading=active==='m04'&&mode!=='study'&&production?.sterileLoadingState();
 for(const {node,origin} of doorMeshes){
   const move=node.userData.motion===controller?.front
     ? state?.frontClosed===true&&!trayInTransfer&&!loading?.loading
     : node.userData.motion==='cabinet_rear'&&(state?.rearOpen===true||loading?.unloading);
   const travel=node.userData.travelX;
   const destination=origin+(move?(node.userData.motion==='cabinet_rear'?travel:-travel):0);
   node.position.x=THREE.MathUtils.damp(node.position.x,destination,8,dt);
 }
}
function controlSample(seconds, phase){
 const t=Math.max(0,Math.min(1,seconds/2));
 const strength=({'预冻':34,'一次干燥':67,'再干燥':84,'循环结束':92,'压塞与取出完成':90})[phase]||72;
 return Math.round(strength*(1-Math.exp(-3*t)) + 4*Math.sin(t*4));
}
function paintControls(now){
 const state=equipmentState(),controller=activeController();
 if(!controller||$('equipment-control').hidden)return;
 if(mode==='study'){
   const overview=production?.diagnostics();
   if(overview){
      const door=overview.door;
      $('control-phase').textContent=overview.task;
      $('control-door').textContent=door?.frontClosed?(active==='m04'?'前门关闭':'箱门关闭'):
         (active==='m04'?'前门开启':'箱门开启');
      if(active==='m04')$('control-door').textContent+=' · '+(door?.rearOpen?'后门开启':'后门关闭');
      $('control-lock').textContent=door?.locked?'锁定':'释放';
      $('control-clock').textContent=overview.elapsed.toFixed(1)+' s';
      $('control-signal').textContent='认知演示 ｜ 流转中物料 '+overview.materials;
   }
 }
 const tick=equipmentClock&&equipmentClock.state===state?Math.max(0,(now-equipmentClock.at)/1000):0;
 const elapsed=state?(state.elapsed+(state.running&&!state.paused&&!run.saved?tick:0)):0;
 const duration=state?.cycleDuration||2;
 const bounded=active==='m04'?Math.min(duration,elapsed):elapsed;
 const ready=active==='m04'&&elapsed>=duration&&state?.running&&!state.paused;
 if(mode!=='study'){
   $('control-phase').textContent=ready?'等待确认完成':state?.paused?'已停止 · '+state.phase:state?.phase||'待启动';
   $('control-clock').textContent=bounded.toFixed(1)+' s';
   $('control-signal').textContent='教学模拟负载 '+(state?.running?controlSample(bounded,state.phase):'—')+' / 100';
 }
 const chart=$('control-trend'),ctx=chart.getContext('2d');
 const {width,height}=chart;
 ctx.fillStyle='#102521';ctx.fillRect(0,0,width,height);
 ctx.strokeStyle='#34574e';ctx.lineWidth=1;
 for(const y of [12,32,52]){
   ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(width,y);ctx.stroke();
 }
 if(bounded>0){
   ctx.strokeStyle='#79e1c1';ctx.lineWidth=2;ctx.beginPath();
   for(let i=0;i<=32;i++){
      const time=bounded*i/32, x=(width-6)*time/Math.max(2,bounded)+3;
      const y=height-8-controlSample(time,state.phase)*.56;
      if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
   }
   ctx.stroke();
 }
 if(ready) $('equipment-control').querySelector('[data-control="pause"]').disabled=true;
}
function drawControls(){
 const controller=activeController(), state=equipmentState();
 const visible=Boolean(controller&&(machine===controller.station||machine===controller.cabinet));
 show('equipment-control',visible);
 if(!visible)return;
 if(equipmentClock?.state!==state)equipmentClock={state,at:performance.now()};
 $('control-name').textContent=course.equipment[controller.cabinet];
 $('control-door').textContent=state?.frontClosed
   ? (active==='m04'?'前门关闭':'箱门关闭') : (active==='m04'?'前门开启':'箱门开启');
 if(active==='m04')$('control-door').textContent+=' · '+(state?.rearOpen?'后门开启':'后门关闭');
 $('control-lock').textContent=state?.locked?'锁定':'释放';
 const lastReading=run?.events.findLast(event=>event.ok&&event.reading&&event.equipment===controller.station);
 $('control-profile').textContent=lastReading
    ? lastReading.reading.value+' '+lastReading.reading.unit
    : course.profiles[state?.profile]||'尚未设定';
 $('control-alarm').textContent=state?.alarm||'无活动报警';
 $('control-alarm').classList.toggle('has-alarm',Boolean(state?.alarm));
 const selected=Boolean(run&&!run.saved&&!busy&&machine===controller.station);
 $('control-start').disabled=!selected||run.steps.includes(controller.start);
 const commands={pause:state?.running&&!state.paused&&!state.ready,resume:state?.running&&state.paused,
   reset_cycle:state?.running&&state.paused&&mode==='practice',ack:state?.alarm};
 for(const button of $('equipment-control').querySelectorAll('[data-control]')){
   button.disabled=!selected||!commands[button.dataset.control];
 }
 const log=(run?.events||[]).slice(-6).reverse().map(event=>{
   const row=document.createElement('li');
    const label=controlLabels[event.step]||course.steps.find(step=>step.id===event.step)?.label||event.label||'设备控制操作';
   row.textContent=new Date(event.time*1000).toLocaleTimeString()+' · '+label+(event.ok?'':' · 拒绝');
   return row;
 });
 $('control-log').replaceChildren(...log);
 paintControls(performance.now());
}
$('control-start').onclick=()=>{
 const controller=activeController();
 if(controller)perform(course.steps.find(step=>step.id===controller.start));
};
for(const button of $('equipment-control').querySelectorAll('[data-control]')){
 button.onclick=async()=>{
   if(busy||!run||button.disabled)return;
   const command=button.dataset.control;
   busy=true;draw();
   try{
      run=await api('control',{id:run.id,equipment:machine,action:command});
      if(command==='pause'||command==='reset_cycle')endAnimation();
      tell(controlLabels[command]+'已执行');
   }catch(error){tell(displayError(error),true);}
   finally{busy=false;draw();}
 };
}
function getMeshes(){
 const meshes=[];
 model?.traverse(node=>{if(node.isMesh)meshes.push(node);});
 return meshes;
}
function drawSignals(){
 const simulation=run?.simulation;
 const level=simulation?.levels[machine];
 const signal=simulation?.signals[machine];
 $('station-state').textContent=[signal,level==null?'':'教学液位 '+Math.round(level*100)+'%'].filter(Boolean).join(' · ');
 const rows=(run?.events||[]).filter(e=>e.reading);
 show('readback',!!rows.length);
 if(!rows.length)return;
 const chart=$('reading-history').getContext('2d');
 chart.clearRect(0,0,270,82);
 chart.fillStyle='rgba(22,155,105,.17)';
 chart.fillRect(0,28,270,26);
 chart.strokeStyle='#437781';
 chart.beginPath();chart.moveTo(0,41);chart.lineTo(270,41);chart.stroke();
 const recent=rows.slice(-10);
 $('reading-list').replaceChildren(...recent.map((e,i)=>{
   const spec=processSteps().find(s=>s.id===e.step)?.parameter;
   const li=document.createElement('li');
   li.textContent=(spec?.label||e.label)+' · '+e.reading.value+' '+e.reading.unit+(e.ok?' 已采纳':' 超差或联锁拒绝');
   if(spec){
      const delta=(e.reading.value-spec.target)/(spec.tolerance||1);
      chart.fillStyle=e.ok?'#08785f':'#b74631';
      const offset=THREE.MathUtils.clamp(delta*13,-36,36);
      chart.fillRect(i*26+7,41,16,-offset||2);
   }
   return li;
 }));
}
const gauges=new Map();
function prepareGauges(){
 gauges.clear();
 for(const node of getMeshes()){
   if(node.userData.motion!=='liquid')continue;
   node.geometry.computeBoundingBox();
   const bottom=node.geometry.boundingBox.min.y;
   gauges.set(node,{scale:node.scale.y,y:node.position.y,bottom});
 }
}
function updateGauges(dt){
 if(mode==='study'||!run?.simulation)return;
 for(const [node,base] of gauges){
    const level=run.simulation.levels[node.userData.station]??0;
    const factor=THREE.MathUtils.damp(node.scale.y/base.scale,Math.max(.005,level),6,dt);
    node.scale.y=base.scale*factor;
    node.position.y=base.y+base.bottom*base.scale*(1-factor);
 }
}
$('check-integrity').onclick=async()=>{
 $('check-integrity').disabled=true;
 try{
    const data=await api('records',{integrity:true});
    $('integrity-result').textContent=data.map(row=>{
       const module=course.modules.find(item=>item.id===row.module);
       return module.name+' · '+(row.missing.length?row.missing.join('、'):'模型节点、中文名称及视频文件齐备');
    }).join('。');
 }catch(error){$('integrity-result').textContent=displayError(error);}
 finally{$('check-integrity').disabled=false;}
};
function checkedFor(step){
 return new Set((run?.events||[]).filter(e=>e.ok&&e.step===step.id&&e.part).map(e=>e.part));
}
function nextContact(step){
 return step?.contacts?.find(id=>!checkedFor(step).has(id));
}
function focusContact(step){
 if(!step)return;
 choose(step.equipment,true);
 const part=inspectionOptions.get(nextContact(step)||step.part);
 if(!part)return;
 if(active==='m03'&&machine==='seal_machine'&&!inspection.length)$('inspect').click();
 markPart(part);
 const bounds=new THREE.Box3().setFromObject(part,true);
 const center=bounds.getCenter(new THREE.Vector3());
 if(active==='m03'&&machine==='seal_machine'&&part.userData.anchorMesh==='sealer_base'){
    // Aim at the visible face, not through a hollow collar into the burner.
    center.z=bounds.max.z;
    const front=targets.get(machine).max.z+.32;
    if(clear(center.x,front))camera.position.set(center.x,center.y+.09,front);
 }
 camera.lookAt(center);
 camera.fov=part.userData.anchorMesh==='sealer_base'?54:32;
 camera.updateProjectionMatrix();
 partMark.material.depthTest=false;
 partMark.renderOrder=20;
}
function drawCorrection(expected){
 const event=run?.events.at(-1);
 const guide=event?.guide;
 show('correction',!!expected&&!!guide);
 if(!expected||!guide)return;
 $('correction-detail').textContent=[
   guide.task+' · '+guide.current,'实际操作：'+guide.action+'，'+guide.actual,
   guide.cause,guide.condition,guide.location+' · '+guide.method,guide.retry+'。'+guide.scoring
 ].join('\n');
 $('correct-step').onclick=()=>{$('hint').scrollIntoView({block:'center'});tell(guide.method);};
 $('correct-focus').onclick=()=>focusContact(expected);
 $('correct-retry').onclick=()=>{choose(expected.equipment,true);$('correction').hidden=true;$('check-part').value='';};
 $('correct-ai').onclick=()=>{
    $('agent-panel').open=true;
    $('agent-question').value='针对'+guide.current+'，解释本次错误的原因和复核依据。';
    $('agent-question').focus();
 };
 $('correct-demo').hidden=!(expected.contacts||modesByStep[expected.id]||m01Actions[expected.id]);
 $('correct-demo').onclick=()=>{
    focusContact(expected);
    const node=partMark?.object;
    if(node?.userData.processStep===expected.id){
       const data=node.userData;
       const origin=node.position.clone(),angle=node.rotation.y;
       processMotions.set(node,{from:origin,destination:origin.clone().add(new THREE.Vector3(0,data.travelY||0,data.reject ? .30 : data.travelZ||0)),
          yaw:angle+(data.turn||0),initialYaw:angle,started:performance.now(),duration:1900,lift:data.reject ? .14 : 0,preview:true});
    }else if(expected.contacts){
       tell('请沿高亮轮廓核对部件。演示不计入练习。');
       canvas.animate([{filter:'brightness(1)'},{filter:'brightness(1.35)'},{filter:'brightness(1)'}],900);
    }else animate(expected);
 };
 if(expected.contacts)$('correct-demo').textContent='示范定位';
 else $('correct-demo').textContent='动作演示';
}
let examEnd=0,autoSubmitting=false;
function tickDeadline(){
 const timed=run?.deadline&&!run.saved&&mode==='assessment';
 if(!timed){$('time-left').textContent='';return;}
 const seconds=Math.max(0,Math.ceil((examEnd-performance.now())/1000));
 $('time-left').textContent='考核剩余 '+Math.floor(seconds/60)+' 分 '+seconds%60+' 秒';
 if(!seconds&&!busy&&!autoSubmitting&&!loading){
   autoSubmitting=true;
   submitReport(true).finally(()=>{autoSubmitting=false;});
 }
}
setInterval(tickDeadline,1000);
function draw(){
 const showAgent=Boolean(active)&&(mode!=='assessment'||Boolean(run?.saved));
 show('agent-panel',showAgent);
 if(!showAgent){
   agentRequest?.abort();
   stationFace?.pause();
   $('agent-speak').hidden=true;
 }
 if(!course)return;
 drawDiagnosis();
 show('reference',mode!=='assessment'||!!run?.saved);
 const expected=run&&!run.saved&&mode==='practice'?processSteps()[run.progress]:null;
 $('hint').textContent=mode==='study'?'选择操作台，点击模型查看部件。'
    :run?.saved?'本轮报告已保存。':run&&run.progress<run.total?
      (expected?course.phases[expected.phase]+' · '+expected.label:'按记忆从各操作台选择动作。')
      :'流程已完成，请提交报告。';
 drawCorrection(expected);
 drawSignals();
 const controls=!!run&&!run.saved;
 show('early-submit',controls&&mode==='assessment'&&!!run.deadline&&run.progress<run.total);
 $('early-submit').disabled=busy;
 $('contact-progress').textContent='';
 show('gesture-bar',!!partMark&&controls);
 tickDeadline();
 const pending=controls?processSteps().filter(step=>step.equipment===machine&&!run.steps.includes(step.id)):[];
 const profiles=[...new Set(pending.map(step=>step.profile).filter(key=>course.profiles[key]))];
 const profile=$('profile');
 const stationKey=[active,machine,...profiles].join('/');
 if(profile.dataset.station!==stationKey){
    profile.replaceChildren(...(profiles.length?[new Option('请选择档位',''),
      ...profiles.map(key=>new Option(course.profiles[key],key))]:[]));
    profile.dataset.station=stationKey;
 }
 show('profile-label',profiles.length>0);
 profile.disabled=busy||!profiles.length;
 profile.required=profiles.includes(expected?.profile);
 $('profile-title').textContent=profile.required?course.profiles[expected.profile]:'模拟档位';
 const parameters=pending.filter(step=>step.parameter);
 const readings=$('station-reading');
 const readingKey=[active,machine,...parameters.map(step=>step.id)].join('/');
 if(readings.dataset.station!==readingKey){
    readings.replaceChildren(...parameters.map(({id,parameter})=>
      new Option(parameter.label+'（'+parameter.unit+'）',id)));
    readings.dataset.station=readingKey;
 }
 show('station-parameters',parameters.length>0);
 $('adjust-reading').disabled=busy||!parameters.length;
 $('save').hidden=!controls||run.progress<run.total||Boolean(run.fault&&!run.fault.done);
 $('save').disabled=busy;
 $('progress').max=run?.total||course.steps.length;
 $('progress').value=run?.progress||0;
 $('machine-state').textContent=run?.saved?'已提交':animation?'模拟运行':machine?'就绪':'待选择';
 $('sensor').textContent=progressSensor||'教学模拟 ｜ '+(run?.progress||0)+' / '+(run?.total||course.steps.length);
 $('demo').disabled=mode!=='study'||!production;
 $('demo-restart').disabled=mode!=='study'||!production;
 $('demo-speed').disabled=mode!=='study'||!production;
 drawControls();
 $('steps').replaceChildren();
 const partSelect=$('check-part'),selectedPart=partSelect.dataset.station===machine?partSelect.value:'';
 show('check-part-guide',false);
 show('check-part-label',controls&&Boolean(machine));
 if(!machine)return;
 const parts=getMeshes().filter(node=>(node.userData.station||node.userData.targetStation)===machine
    &&node.userData.part!=='sign'&&node.visible&& !/^(?:foot|support)/.test(node.name));
  inspectionOptions.clear();
  const instances=new Map();
  const names=new Map(parts.map(node=>{
    const id=processPartId(node);
    const count=(instances.get(id)||0)+1;
    instances.set(id,count);
    const key=count===1?id:id+'#'+count;
    inspectionOptions.set(key,node);
    return [key,modelLabel(node,{module:active})];
  }));
 const partKey=JSON.stringify([active,machine,[...names]]);
 if(partSelect.dataset.options!==partKey){
    partSelect.replaceChildren(new Option('请选择检查对象',''),...[...names].map(([key,label])=>{
      const option=new Option(label,key);
      option.dataset.partId=processPartId(inspectionOptions.get(key));
      return option;
    }));
    partSelect.value=names.has(selectedPart)?selectedPart:'';
    partSelect.dataset.station=machine;
    partSelect.dataset.options=partKey;
 }
 const targetId=nextContact(expected)||(expected?.interaction==='inspection'?expected?.part:null);
 const target=expected?.equipment===machine&&targetId?inspectionOptions.get(targetId):null;
 if(target&&expected.contacts){
    $('contact-progress').textContent='本步已核对 '+checkedFor(expected).size+' / '+expected.contactCount+' · '+expected.contacts.map(id=>
      (checkedFor(expected).has(id)?'✓ ':'○ ')+names.get(id)).join('、');
 }
 if(target){
    $('check-part-hint').textContent='建议核对：'+names.get(targetId);
    $('locate-check-part').disabled=busy;
    $('locate-check-part').onclick=()=>focusContact(expected);
    show('check-part-guide',true);
 }
 const steps=processSteps().filter(step=>step.equipment===machine);
 show('check-part-label',controls&&names.size>0);
 $('part-operation').hidden=!partMark||!controls||!pending.length;
 if(partMark&&controls){
    const select=$('part-command');
    const available=steps.filter(step=>!run.steps.includes(step.id));
    if([...select.options].slice(1).map(item=>item.value).join()!==available.map(step=>step.id).join()){
       select.replaceChildren(new Option('请选择设备操作',''),...available.map(step=>new Option(step.label,step.id)));
    }
    $('part-execute').disabled=busy||!select.value;
 }
 for(const step of steps){
    if(mode==='study'){
       const p=document.createElement('p');p.textContent=step.label;$('steps').append(p);continue;
    }
    if(!controls)break;
    const button=document.createElement('button');
    button.dataset.step=step.id;button.textContent=step.label+(step.contactCount?' · '+checkedFor(step).size+'/'+step.contactCount:'');
    button.disabled=busy||run.steps.includes(step.id);
    if(mode==='practice'&&expected?.id===step.id)button.setAttribute('aria-current','step');
    button.onclick=()=>perform(step);
    $('steps').append(button);
 }
}
function endAnimation(){
 if(!animation)return;
 for(const {node,position,rotation,scale} of animation.nodes){
    node.position.copy(position);node.rotation.copy(rotation);node.scale.copy(scale);
 }
 animation=null;
}
function animate(step,loop=false){
 endAnimation();
 const mesh=getMeshes();
 const motions=m01Actions[step?.id]||[];
 const kinds=modesByStep[step?.id]||[];
 const preferred=step?.equipment||machine;
 const selected=[];
 for(const node of mesh){
    const data=node.userData;
    const old=motions.find(([part])=>node.name.startsWith(part)||node.name.startsWith('m01_'+part));
    const kind=old?.[1]||data.motion;
    if(!kind||data.processOrigin||kind==='liquid'&&run?.simulation)continue;
    if(Number.isFinite(data.travelX))continue;
    if(!loop&&!old&&(!kinds.includes(kind)||(!broadSteps.has(step.id)&&data.station!==preferred)))continue;
    if(loop&&machine&&data.station!==machine&&!(/^(?:m01_)?ampoule_/.test(node.name)&&machine==='conveyor'))continue;
    selected.push({node,kind,position:node.position.clone(),rotation:node.rotation.clone(),scale:node.scale.clone()});
 }
 if(!selected.length)return;
 animation={nodes:selected,start:performance.now(),loop,step:step?.id};
}
function askChoice(step){
 const dialog=$('operation-question');
 $('operation-prompt').textContent=step.question;
 return new Promise(resolve=>{
   let choice=null;
   $('operation-options').replaceChildren(...step.options.map(option=>{
     const button=document.createElement('button');
     button.type='button';button.textContent=option;
     button.onclick=()=>{choice=option;dialog.close();};
     return button;
   }));
   dialog.addEventListener('close',()=>resolve(choice),{once:true});
   dialog.showModal();
 });
}
$('adjust-reading').onclick=()=>{
 const selected=processSteps().find(step=>step.id===$('station-reading').value&&step.equipment===machine);
 if(selected?.parameter&&!run.steps.includes(selected.id))perform(selected);
};
function askReading(spec){
 const dialog=$('operation-instrument');
 const form=$('instrument-form'),input=$('instrument-reading'),dial=$('instrument-dial');
 $('instrument-title').textContent=spec.label;
 $('instrument-order').textContent=spec.source+'。目标 '+spec.target+' '+spec.unit+'，允许偏差 ±'+spec.tolerance+' '+spec.unit+'。';
 const last=run?.events.findLast(event=>event.ok&&event.reading?.unit===spec.unit&&event.step===form.dataset.step);
 input.value=last?.reading.value??'';
 input.min=spec.min;input.max=spec.max;
 const update=()=>{dial.textContent=input.value?input.value+' '+spec.unit:'等待读数 · '+spec.unit;};
 const preset=$('instrument-preset');
 preset.replaceChildren();
 show('preset-label',mode==='practice');
 if(mode==='practice'){
    const marks=new Map([[spec.min,'量程下限'],[spec.max,'量程上限'],[spec.target,'工单目标']]);
    preset.add(new Option('手动输入',''));
    for(const [value,label] of [...marks].sort(([a],[b])=>a-b)){
       preset.add(new Option(label+' · '+value+' '+spec.unit,String(value)));
    }
    preset.onchange=()=>{input.value=preset.value;update();input.focus();};
 }
 input.oninput=()=>{preset.value='';update();};update();
 $('instrument-cancel').onclick=()=>dialog.close();
 return new Promise(resolve=>{
   let value=null;
   form.onsubmit=event=>{event.preventDefault();value=input.valueAsNumber;dialog.close();};
   dialog.addEventListener('close',()=>resolve(value),{once:true});
   dialog.showModal();
 });
}
async function perform(step){
 if(!run||busy||!step)return;
 if(active==='m04'){
    const loading=production?.sterileLoadingState();
    const required={
      cart_into_cabinet:['load_cart',doorAt('cabinet_front',false), '请等待前门完全开启。'],
      close_front:['cart_into_cabinet',loading?.position==='chamber', '请等待载架完全进入柜内并停稳。'],
      run_cycle:['spray_time',loading?.position==='chamber'&&doorAt('cabinet_front',true)&&doorAt('cabinet_rear',false),
        '请等待载架停稳，并确认前后门均关严。'],
      unload_cart:['open_rear',doorAt('cabinet_rear',true), '请等待后门完全开启。'],
      inspect_leak:['unload_cart',loading?.position==='rear', '请等待载架完全到达后侧转运车。'],
    }[step.id];
    // The existing backend still scores actions attempted out of sequence.
    if(required&&run.steps.includes(required[0])&&!required[1]){
      tell(required[2],true);
      return;
    }
 }
 if(!step.contactCount&&step.interaction==='inspection'&&!$('check-part').value){
    tell('请在设备部件列表或场景中选定检查对象',true);
    $('check-part').focus();
    return;
 }
 $('instrument-form').dataset.step=step.id;
 const reading=step.parameter?await askReading(step.parameter):null;
 if(step.parameter&&reading===null)return;
 const choice=step.question?await askChoice(step):null;
 if(step.question&&choice===null)return;
 busy=true;draw();
 try{
    const inspected=inspectionOptions.get($('check-part').value);
    run=await api('action',{id:run.id,step:step.id,equipment:machine,profile:step.profile?$('profile').value||null:null,choice,reading,
      part:inspected?processPartId(inspected):null});
    clockReceivedAt=performance.now();
    equipmentClock={state:equipmentState(),at:clockReceivedAt};
    if(run.saved){tell(run.message);return;}
    const ok=run.events.at(-1).ok;
    if(run.events.at(-1).partial){
       if(step.id==='flowmeter')applyProcessGeometry(step,false,run.events.at(-1).part);
       tell(run.message);
       $('check-part').value='';
       return;
    }
    tell(ok?'已记录 '+step.label:run.message,!ok);
    if(ok){
       const handledContact=production?.student(step);
       if(handledContact)endAnimation();else animate(step);
       progressSensor='教学模拟 ｜ '+({charge_water:'低液位',add_dilution:'目标液位',pump_transfer:'输送回路开启',
          run_cycle:'循环运行 · 联锁锁定',cycle_complete:'循环完成',unlock_rear:'后门可释放',
          pre_freeze:'预冻阶段',primary_dry:'一次干燥阶段',secondary_dry:'再干燥阶段',concentrate:'浓缩阶段'}[step.id]||'工艺步骤 '+run.progress);
       if(run.events.at(-1).reading)progressSensor='教学模拟 ｜ '+step.parameter.label+' '+reading+' '+step.parameter.unit;
       if(run.events.at(-1).signal)progressSensor='教学模拟 ｜ '+run.events.at(-1).signal;
       if(!handledContact)applyProcessGeometry(step,false,run.events.at(-1).part);
       $('profile').value='';
    }
 }catch(error){tell(displayError(error),true);}
 finally{busy=false;draw();}
}
function allowLeave(){
 return !run||run.saved||window.confirm('当前实训尚未提交。离开将结束这次操作，是否继续？');
}
for(const button of all('[data-mode]'))button.onclick=async()=>{
 if(busy||!model||!active||!allowLeave())return;
 const next=button.dataset.mode;
 busy=true;draw();
 try{
    if(run&&!run.saved&&next!==mode)await api('abandon',{id:run.id});
    run=next==='study'?null:await api('start',{mode:next,module:active});
    $('diagnosis-result').textContent='';
    $('diagnosis-observation').value='';
    clockReceivedAt=performance.now();
    examEnd=performance.now()+(run?.remaining||0)*1000;
    mode=next;endAnimation();production?.reset();restoreProcessGeometry();progressSensor='';
    if(run?.progress)production?.restoreSterileLoading(run.steps);
    $('demo').setAttribute('aria-pressed','false');
    for(const item of all('[data-mode]'))item.setAttribute('aria-pressed',String(item===button));
    tell(next==='study'?'已进入认知模式':'已开始新一轮');
 }catch(error){tell(displayError(error),true);}
 finally{busy=false;draw();}
};
$('save').onclick=()=>submitReport(false);
$('early-submit').onclick=()=>{
 if(confirm('未完成项将计入扣分，交卷后不能修改。确认提交？'))submitReport(true);
};
async function submitReport(submitIncomplete){
 if(!run||busy||run.saved)return;
 busy=true;draw();
 try{
    run=await api('save',{id:run.id,submitIncomplete});
    tell('报告已保存 · '+run.score+' 分 · '+run.mistakes+' 次错误');
    refreshRecords();
 }catch(error){tell(displayError(error),true);}
 finally{busy=false;draw();}
};
async function refreshRecords(){
 try{
    const reports=await api('records');
    $('completed').textContent=String(reports.length)+' 份报告';
    return reports;
 }catch(error){$('completed').textContent='读取失败';throw error;}
}
function drawDiagnosis(){
 const fault=run?.fault;
 show('diagnosis-panel',Boolean(fault&&!run.saved));
 if(!fault)return;
 $('diagnosis-symptom').textContent=fault.title+'。'+fault.symptom;
 if([...$('diagnosis-choice').options].map(item=>item.value).join('|')!==fault.choices.join('|'))
    $('diagnosis-choice').replaceChildren(...fault.choices.map(item=>new Option(item,item)));
 $('diagnosis-observe').disabled=busy||fault.done;
 $('diagnosis-judge').disabled=busy||!fault.observed||fault.done;
 $('diagnosis-hint').hidden=!fault.hints;
 $('diagnosis-hint').disabled=busy||fault.done||fault.used>=fault.limit;
 $('diagnosis-hint').textContent=fault.limit==null?'启发式提问':'启发式提问 '+fault.used+'/'+fault.limit+' · 每次扣 '+fault.cost+' 分';
}
async function submitDiagnosis(action){
 if(busy||!run?.fault)return;
 busy=true;
 try{
   run=await api('diagnosis',{id:run.id,action,choice:$('diagnosis-choice').value,
      observation:$('diagnosis-observation').value});
   $('diagnosis-result').textContent=run.diagnosisPrompt||run.events.at(-1).error||
      (action==='observe'?'观察已保存':'排查路径已记录');
 }catch(error){$('diagnosis-result').textContent=displayError(error);}
 finally{busy=false;draw();}
}
for(const action of ['hint','observe','judge'])$('diagnosis-'+action).onclick=()=>submitDiagnosis(action);
$('exam-policy').addEventListener('toggle',()=>{
 if($('exam-policy').open)$('policy-status').textContent='配置在该学生下一次开始考核时生效。';
});
$('exam-policy-form').onsubmit=async event=>{
 event.preventDefault();
 try{
   await api('policy',{module:active,minutes:Number($('policy-minutes').value),
      hintLimit:Number($('policy-limit').value),hintCost:Number($('policy-cost').value),
      targets:Object.fromEntries(all('#policy-targets input').map(input=>[input.name,Number(input.value)])),learner:Number($('policy-learner').value),gmp:Number($('policy-gmp').value),
      adsorption:$('policy-adsorption').checked,ph:$('policy-ph').checked,
      fault:$('policy-fault').checked,hints:$('policy-hints').checked});
   $('policy-status').textContent='考核配置已保存';
 }catch(error){$('policy-status').textContent=displayError(error);}
};
function drawCourseLinks(){
 const links=[['课程知识图谱','/portal/?module='+active+'#courses'],['本模块知识点','#reference']];
 $('course-links').replaceChildren();
 for(const [label,url] of links){
   const a=document.createElement('a');a.href=url;a.textContent=label;$('course-links').append(a,document.createTextNode('　'));
 }
 const video=$('course-video');
 video.hidden=!course.video;
 if(course.video)video.src=course.video;
 else video.removeAttribute('src');
 for(const [id,source,captions] of [
   ['lesson-video',course.lessonVideo,course.lessonCaptions],['practice-video',course.practiceVideo,course.practiceCaptions],
 ]){
   const player=$(id);
   player.replaceChildren();player.hidden=!source;
   if(source)player.src=source;else player.removeAttribute('src');
   if(captions){
      const track=document.createElement('track');track.kind='captions';track.label='简体中文';track.srclang='zh-CN';
      track.src=captions;track.default=true;player.append(track);
   }
 }
 $('practice-media').hidden=!course.practiceVideo;
}
const processMotions=new Map();
function restoreProcessGeometry(){
 processMotions.clear();
 model?.traverse(node=>{
   const data=node.userData;
   if(!data.processOrigin)return;
   node.position.fromArray(data.processOrigin);
   node.rotation.y=data.processYaw;
   if(data.indicator)node.material.emissive.setHex(0);
   node.visible=true;
 });
 for(const id of run?.steps||[])applyProcessGeometry({id},true);
 // A suspended assessment may have one verified channel and no completed step yet.
 for(const event of run?.events||[]){
   if(event.ok&&event.partial&&event.step==='flowmeter'&&!run.steps.includes(event.step)){
      applyProcessGeometry({id:event.step},true,event.part);
   }
 }
}
function applyProcessGeometry(step,restore=false,contact=null){
 model?.traverse(node=>{
   const data=node.userData;
   if(!data.processOrigin||!step.id||(data.processStep!==step.id&&data.returnStep!==step.id))return;
   if(contact&&data.contactPart&&data.contactPart!==contact)return;
   if(data.indicator)node.material.emissive.setHex(0xff6611);
   const [x,y,z]=data.processOrigin;
   const returning=data.returnStep===step.id;
   const destination=new THREE.Vector3(x,y+(returning?0:data.travelY||0),
     z+(returning?0:data.reject ? .30 : data.travelZ||0));
   const yaw=data.processYaw+(returning?0:data.turn||0);
   if(restore){
      node.position.copy(destination);node.rotation.y=yaw;
      return;
   }
   processMotions.set(node,{from:node.position.clone(),destination,yaw,initialYaw:node.rotation.y,
                            started:performance.now(),duration:data.reject?1150:740,lift:data.reject ? .14 : 0});
 });
}
function updateProcessGeometry(now){
 for(const [node,motion] of processMotions){
    const elapsed=Math.min(1,(now-motion.started)/motion.duration);
    const t=motion.preview?Math.sin(elapsed*Math.PI):elapsed;
    const travel=motion.lift?THREE.MathUtils.smoothstep(t,.2,.79):t*t*(3-2*t);
    node.position.lerpVectors(motion.from,motion.destination,travel);
    if(motion.lift)node.position.y+=motion.lift*Math.min(1,t/.2,(1-t)/.21);
    node.rotation.y=THREE.MathUtils.lerp(motion.initialYaw,motion.yaw,travel);
    if(elapsed===1)processMotions.delete(node);
 }
}
function mountCourseGeometry(module){
 courseKit?.scene.traverse(source=>{
   const data=source.userData;
   if(!source.isMesh||data.kitModule!==module)return;
   if(module==='m04'&&data.name==='sterilizer_sample_carriage')return;
   const bounds=targets.get(data.targetStation);
   if(!bounds)return;
   const anchor=bounds.getCenter(new THREE.Vector3());
   const node=source.clone();
   node.geometry=source.geometry.clone();
   node.material=source.material.clone();
   const mount=data.anchorMesh&&getMeshes().find(part=>part.userData.station===data.targetStation&&processPartId(part)===data.anchorMesh);
   if(data.anchorMesh&&!mount)throw Error('缺少教学部件安装基准');
   node.position.add(mount?mount.getWorldPosition(new THREE.Vector3()):new THREE.Vector3(anchor.x,bounds.max.y+.025,bounds.max.z-.12));
   node.userData={...data,processOrigin:node.position.toArray(),processYaw:node.rotation.y};
   node.castShadow=true;
   model.add(node);
 });
}
$('reports').disabled=false;
$('reports').onclick=()=>openReports(false);
$('student-reports').onclick=()=>openReports(true);
async function openReports(forStudent){
 $('report-dialog').querySelector('h2').textContent=forStudent?($('policy-learner').selectedOptions[0]?.textContent||'学生')+' · '+course.name:'我的学习报告';
 const list=$('report-rows');list.replaceChildren();
 list.textContent='正在读取报告';
 stopInput();$('report-dialog').showModal();
 try{
    const rows=forStudent?await api('records',{module:active,learner:Number($('policy-learner').value)}):await refreshRecords();
    list.replaceChildren();
    if(!rows.length)list.textContent='暂无已提交报告';
    for(const row of rows){
       const group=document.createElement('details'),title=document.createElement('summary'),events=document.createElement('ol');
       title.textContent=row.moduleName+' · '+(row.mode==='assessment'?'考核':'练习')+' · '+row.score+' 分 · '+new Date(row.saved*1000).toLocaleString();
       for(const event of row.events){
          const item=document.createElement('li');
          const step=course.steps.find(step=>step.id===event.step);
          const eventLabel=event.label||step?.label||'已记录教学操作';
          const part=event.part?displayName(event.part,{context:row.module+'/'+event.equipment,
            label:event.partLabel}):'';
          item.textContent=eventLabel+' · '+new Date(event.time*1000).toLocaleTimeString()+' · '+(event.error||(event.partial?'分项核对':'完成'))+(event.guide?' · '+event.guide.actual+' → '+event.guide.method:'')+
            (part?' · 核对 '+part:'')+(event.reading?' · '+event.reading.value+' '+event.reading.unit:'');
          events.append(item);
       }
       const dimensions=document.createElement('ul'),losses=document.createElement('ul');
       for(const dimension of row.evaluation?.dimensions||[]){
          const item=document.createElement('li');item.textContent=dimension.label+' '+dimension.earned+' / '+dimension.weight+' 分';
          dimensions.append(item);
       }
       for(const loss of row.evaluation?.losses||[]){
          const item=document.createElement('li');item.textContent=loss.step+' · '+loss.reason+' · '+loss.reinforcement;
          losses.append(item);
       }
       const standard=document.createElement('p'),review=document.createElement('a');
       const evaluation=row.evaluation;
       standard.textContent='未完成：'+(evaluation?.incomplete?.join('、')||'无')+
          ' · 完成度追加扣分 '+(evaluation?.completionPenalty||0)+' · 提示扣分 '+(evaluation?.hintCost||0)+
          '。标准顺序：'+row.plan.map(step=>step.label).join(' → ');
       review.href='/pharma/#'+row.module;review.target='_blank';review.rel='noopener';review.textContent='打开对应模块复习';
       group.append(title,dimensions,losses,standard,review,events);list.append(group);
    }
 }catch(error){list.textContent=displayError(error);}
};
$('narrate').onclick=()=>{
 if(!('speechSynthesis' in window)){tell('本机浏览器暂无朗读支持',true);return;}
 const line=new SpeechSynthesisUtterance($('hint').textContent);
 line.lang='zh-CN';window.speechSynthesis.cancel();window.speechSynthesis.speak(line);
};
$('lookup').onsubmit=async event=>{
 event.preventDefault();
 const area=$('matches');area.textContent='正在检索';
 try{
    const entries=await api('knowledge?query='+encodeURIComponent($('query').value.trim()));
    area.replaceChildren();
    for(const item of entries){
       const line=document.createElement('p');line.textContent=item.title+' · '+item.body+'（'+item.source+'）';area.append(line);
    }
    if(!entries.length)area.textContent='未找到匹配说明';
 }catch(error){area.textContent=displayError(error);}
};
$('demo').onclick=()=>{
 if(mode==='study')production?.pause();
};
$('demo-restart').onclick=()=>{if(mode==='study')production?.reset();};
$('demo-speed').onchange=event=>production?.setSpeed(Number(event.target.value));
$('demo-stage').onchange=event=>production?.selectPhase(Number(event.target.value));
$('demo-speak').onclick=()=>{
 const entry=production?.diagnostics();
 if(!entry||!('speechSynthesis' in window))return;
 const utterance=new SpeechSynthesisUtterance(entry.task);
 utterance.lang='zh-CN';speechSynthesis.cancel();speechSynthesis.speak(utterance);
};
function showProduction(state,demo){
 $('production-task').textContent=state.task;
 $('production-actor').textContent=state.actor;
 $('production-machine').textContent=course.equipment[state.station]||'—';
 const loading=state.sterileLoading;
 const dockPosition=loading?.loading?'载架沿前侧轨道入柜':loading?.unloading?'载架沿后侧轨道移出':
    loading?.position==='chamber'?'载架已在柜内':loading?.position==='rear'?'载架已到后侧转运车':'';
 $('production-status').textContent=dockPosition||(state.routeStatus==='blocked'?'路线受阻，正在重试':state.paused?'暂停':state.action==='Walk'?'前往工位':
    state.materials?'物料流转':state.action==='QuietIdle'?'待机':'执行任务');
 $('production-materials').textContent=String(state.materials);
 $('production-progress').value=state.progress;
 $('production-cycle').textContent=demo?`第 ${state.phase} / ${state.total} 阶段 · 已完成 ${state.cycles} 轮`:'由学生操作驱动';
 $('demo-stage').value=String(state.phase-1);
 $('demo').setAttribute('aria-pressed',String(state.paused));
 $('demo').textContent=state.paused?'继续演示':'暂停演示';
 $('demo-stage').disabled=!demo;
}
$('inspect').onclick=()=>{
 if(!machine)return;
 if(inspection.length){restoreInspection();return;}
 inspection=getMeshes().filter(node=>node.userData.station===machine&&cover(node)).map(node=>({node,visible:node.visible}));
 for(const {node} of inspection)node.visible=false;
 $('inspect').setAttribute('aria-pressed','true');
 $('inspect').textContent='恢复外壳';
 const box=targets.get(machine), center=box.getCenter(new THREE.Vector3());
 camera.lookAt(center.x,Math.max(.7,center.y),center.z);
};
$('reset').onclick=()=>{
 if(arrivedStation)nav.cancel('已返回起点。');
 restoreInspection();reset();draw();
};
$('view-outside').onclick=()=>putCamera(12.1,4.6,31.5,[0,1.55,13.1]);
$('home').onclick=()=>open('');
window.addEventListener('keydown',event=>{
 const key=aliases[event.code]||event.code;
 if(!movementKeys.includes(key)||event.target.closest('select,input,textarea,dialog'))return;
 event.preventDefault();keys.add(key);
});
window.addEventListener('keyup',event=>keys.delete(aliases[event.code]||event.code));
window.addEventListener('blur',stopInput);
for(const button of all('[data-key]')){
 button.onpointerdown=event=>{button.setPointerCapture(event.pointerId);pointerKeys.set(event.pointerId,button.dataset.key);};
 button.onpointerup=button.onpointercancel=button.onlostpointercapture=event=>pointerKeys.delete(event.pointerId);
}
canvas.onwheel=event=>{
 if(!active)return;
 event.preventDefault();
 camera.fov=THREE.MathUtils.clamp(camera.fov+event.deltaY*.035,36,76);camera.updateProjectionMatrix();
};
$('drag-operation').onclick=()=>{
 const toggle=$('drag-operation');
 toggle.setAttribute('aria-pressed',String(toggle.getAttribute('aria-pressed')!=='true'));
};
canvas.onpointerdown=event=>{
 if(drag)return;
 canvas.setPointerCapture(event.pointerId);
 drag={id:event.pointerId,x:event.clientX,y:event.clientY,moved:0};
 const node=partMark?.object;
 if(!node||busy||!run||run.saved||inspectionOptions.get($('check-part').value)!==node||$('drag-operation').getAttribute('aria-pressed')!=='true')return;
 const rect=canvas.getBoundingClientRect();
 ray.setFromCamera(new THREE.Vector2((event.clientX-rect.left)*2/rect.width-1,1-(event.clientY-rect.top)*2/rect.height),roaming.view());
 if(!ray.intersectObject(node,false).length)return;
 const step=processSteps().find(item=>item.id===$('part-command').value&&item.equipment===machine);
 if(!step)return;
 Object.assign(drag,{node,step,startX:event.clientX,startY:event.clientY,position:node.position.clone(),yaw:node.rotation.y});
};
function releasePart(){
 if(drag?.node){
    drag.node.position.copy(drag.position);
    drag.node.rotation.y=drag.yaw;
 }
 drag=null;
}
canvas.onpointermove=event=>{
 if(drag?.id!==event.pointerId)return;
 const dx=event.clientX-drag.x,dy=event.clientY-drag.y;drag.x=event.clientX;drag.y=event.clientY;
 drag.moved+=Math.abs(dx)+Math.abs(dy);
 if(drag.node){
    drag.progress=Math.min(1,Math.hypot(event.clientX-drag.startX,event.clientY-drag.startY)/65);
    const data=drag.node.userData;
    if(data.processStep===drag.step.id&&!processMotions.has(drag.node)){
       drag.node.rotation.y=drag.yaw+(data.turn||0)*drag.progress;
       drag.node.position.y=drag.position.y+(data.travelY||0)*drag.progress;
       drag.node.position.z=drag.position.z+(data.travelZ||0)*drag.progress;
    }
    tell('拖动确认 '+Math.round(100*drag.progress)+'% · 松开提交');
    return;
 }
 if(drag.moved<4)return;
 camera.rotation.y-=dx*.004;
 camera.rotation.x=THREE.MathUtils.clamp(camera.rotation.x-dy*.004,-1.12,1.12);
};
canvas.onpointercancel=releasePart;
const processPartId=node=>node.userData.name||node.name;
$('check-part').onchange=()=>{
  const selected=inspectionOptions.get($('check-part').value);
 if(selected)markPart(selected);
 else {restoreInspection();draw();}
};
function markPart(part){
 if(partMark){world.remove(partMark);partMark.geometry.dispose();partMark.material.dispose();}
 partMark=new THREE.BoxHelper(part,'#ffd66c');
 world.add(partMark);
 $('part').hidden=false;
  $('part').textContent=modelLabel(part,{module:active});
 draw();
  const selectedOption=[...inspectionOptions].find(([,node])=>node===part);
  if(selectedOption)$('check-part').value=selectedOption[0];
}
$('part-command').onchange=()=>{$('part-execute').disabled=busy||!$('part-command').value;};
$('part-execute').onclick=()=>{
 const step=processSteps().find(item=>item.id===$('part-command').value&&item.equipment===machine);
 if(step)perform(step);
};
canvas.onpointerup=event=>{
 if(drag?.id!==event.pointerId)return;
 if(drag.node){
    const {progress,step}=drag;
    releasePart();
    if(progress>=1)perform(step);else tell('拖动不足，已复位');
    return;
 }
 const click=drag.moved<4;drag=null;
 if(!model||!click)return;
 const rect=canvas.getBoundingClientRect();
 ray.setFromCamera(new THREE.Vector2((event.clientX-rect.left)*2/rect.width-1,1-(event.clientY-rect.top)*2/rect.height),roaming.view());
 if(guideActor&&ray.intersectObject(guideActor,true).some(item=>item.point.distanceTo(camera.position)<6)){welcome();return;}
 const hit=ray.intersectObject(model,true).find(item=>item.object.visible);
 if(!hit)return;
 const data=hit.object.userData;
 if(!active){
    const id=data.bay||data.station;
    if(course.modules.some(module=>module.id===id))open(id);
 }else if(hit.point.distanceTo(camera.position)<6&&course.equipment[data.station||data.targetStation]){
    const station=data.station||data.targetStation;
    if(machine!==station)choose(station);
    markPart(inspectionOptions.get(data.contactPart)||hit.object);
 }
};
function clear(x,z,margin=.22){
 const [xmin,xmax,zmin,zmax]=sceneInfo.bounds||[-5.62,5.62,-3.62,4.72];
 const exit=!active&&Math.abs(x)<3.0&&z>=zmax&&z<20.7;
 return x>xmin&&x<xmax&&z>zmin&&(z<zmax||exit)&&
    !solids.some(b=>x>b.min.x-margin&&x<b.max.x+margin&&z>b.min.z-margin&&z<b.max.z+margin);
}
function mapScene(result){
 const info=result.userData||{};
 return info.bounds?info:(result.parser.json.extras||modelMeta(result));
}
function labelMesh(node){
 const label=node.userData.label;
 if(!label)return;
 const textureCanvas=document.createElement('canvas');
 textureCanvas.width=768;textureCanvas.height=128;
 const ctx=textureCanvas.getContext('2d');
 ctx.fillStyle='#143e42';ctx.fillRect(0,0,768,128);
 ctx.fillStyle='#e3f7ef';ctx.font='bold 49px Microsoft YaHei, sans-serif';
 ctx.textBaseline='middle';ctx.fillText(label,26,63,710);
 const tex=new THREE.CanvasTexture(textureCanvas);tex.colorSpace=THREE.SRGBColorSpace;
 const sign=new THREE.Mesh(new THREE.PlaneGeometry(3.98,.68),new THREE.MeshBasicMaterial({map:tex,toneMapped:false}));
 sign.position.set(0,0,.052);
 sign.raycast=()=>{};
 node.add(sign);
}
function unload(){
 restoreInspection();endAnimation();
 nav.cancel('');
 if(guideActor){
    guideFace?.dispose();guideFace=null;
   guideMixer.stopAllAction();guideMixer.uncacheRoot(guideActor);world.remove(guideActor);
   guideActor=null;guideMixer=null;
 }
 processMotions.clear();gauges.clear();
 stationFace?.dispose();stationFace=null;
 production?.dispose();production=null;staff=null;
 if(!model)return;
 world.remove(model);
 const materials=new Set(),textures=new Set(),geometries=new Set();
 for(const node of getMeshes()){
    geometries.add(node.geometry);
    for(const material of [node.material].flat())materials.add(material);
 }
 for(const material of materials){
    for(const value of Object.values(material))if(value?.isTexture)textures.add(value);
    material.dispose();
 }
 for(const geometry of geometries)geometry.dispose();
 for(const texture of textures)texture.dispose();
 model=null;
}
async function open(id,force=false,preferredStation=null){
 if((busy||loading)&&!force)return;
 if(!force&&!allowLeave())return;
 if(run&&!run.saved&&mode==='assessment'){
    try{await api('abandon',{id:run.id});}
    catch(error){tell(displayError(error),true);return;}
 }
 const number=++request;
 if(id&&course&&!course.modules.some(module=>module.id===id))id='';
 loading=true;
 nav.cancel('');
 stopInput();unload();targets.clear();bayTargets.clear();solids.length=0;
 run=null;mode='study';machine=null;progressSensor='';
 $('demo').setAttribute('aria-pressed','false');
 $('demo').textContent='动态演示';
 for(const button of all('[data-mode]')){button.disabled=true;button.setAttribute('aria-pressed',String(button.dataset.mode==='study'));}
 try{
    $('scene-state').textContent='正在加载三维场景';
    const requests=[api('course?module='+(id||'m01')),loader.loadAsync(id?'/pharma/'+id+'.glb':factory)];
    if(!workerBase)requests.push(loader.loadAsync('/pharma/production-worker.glb'));
    const [definition,result,loadedWorker]=await Promise.all(requests);
    if(loadedWorker&&!workerBase){
       workerBase=loadedWorker;
       roaming.attach(loadedWorker.scene,loadedWorker.animations);
    }
    if(number!==request)return;
    course=definition;active=id;sceneInfo=mapScene(result);model=result.scene;
    model.updateMatrixWorld(true);
    const footprints=new Map();
    for(const node of getMeshes()){
       const {station,bay,part,solid}=node.userData;
       const box=new THREE.Box3().setFromObject(node,true);
       node.receiveShadow=true;
       node.castShadow=!/floor|wall|light|glass|guide_line|walkway/.test(node.name);
       if(solid)solids.push(box);
       if(!station)continue;
       const key=bay?bay+'/'+station:station;
       if(part==='sign'){labelMesh(node);continue;}
       if(bay){
          if(!bayTargets.has(key))bayTargets.set(key,new THREE.Box3());
          bayTargets.get(key).union(box);
       }
       if(!targets.has(station))targets.set(station,new THREE.Box3());
       targets.get(station).union(box);
       if((bay||active)&&box.min.y<.9&&box.max.y>.08){
          if(!footprints.has(key))footprints.set(key,new THREE.Box3());
          footprints.get(key).union(box);
       }
    }
    solids.push(...footprints.values());
    if(active){
       if(!courseKit)courseKit=await loader.loadAsync('/pharma/course-kit.glb').catch(()=>null);
       mountCourseGeometry(active);
       prepareGauges();
    }
    registerModelNames(model,{module:active});
    world.add(model);
    if(!active&&workerBase){
       guideActor=cloneSkinned(workerBase.scene);
       guideActor.name='工厂接待员';
       guideActor.position.set(2.85,.015,14.3);
       guideActor.rotation.y=0;
       guideClips=workerBase.animations;
       guideMixer=new THREE.AnimationMixer(guideActor);
       const idle=guideClips.find(item=>item.name==='QuietIdle');
       if(idle)guideMixer.clipAction(idle).play();
       world.add(guideActor);
       guideFace=attachGuideFace(guideActor,$('factory-welcome-audio'),'/assets/teaching/pharma-welcome.wav');
    }
    bindDoorMeshes();
    production=createProduction({module:active,model,asset:workerBase,world,clear,placements:course.productionStaff,
       modeInfo:()=>({mode,paused:equipmentState()?.paused}),doorAt,updatePanel:showProduction});
    staff=production?.staff[0]||null;
    if(staff)stationFace=attachGuideFace(staff.actor);
    $('demo-stage').replaceChildren(...(production?.phases||[]).map((label,index)=>new Option(label,index)));
    $('demo-stage').value='0';$('demo-speed').value='1';
    show('production-panel',Boolean(production));
    for(const view of ['intro','directory','view-outside'])show(view,!active);
    for(const view of ['heading','panel'])show(view,!!active);
    $('title').textContent=course.name;
    $('class-demonstration').href='/portal/teach-media'+(active?'?module='+active:'');
    $('career-analysis').href='/portal/careers?subject=pharma'+(active?'&module='+active:'');
    $('process-source').textContent=active?'采购文件第 '+currentModule().procurementPage+' 页 · 工艺实训':'';
    $('count').textContent=String(course.modules.length);
    $('modules').replaceChildren();
    $('factory-destination').replaceChildren(new Option('选择工艺区',''),
       ...course.modules.map(module=>new Option(module.name,module.id)));
    for(const module of course.modules){
       const button=document.createElement('button'),code=document.createElement('em'),main=document.createElement('span');
       const title=document.createElement('strong'),devices=document.createElement('small'),arrow=document.createElement('b');
       button.className='module';button.dataset.module=module.id;code.textContent=module.id.slice(1);
       title.textContent=module.name;devices.textContent=module.equipment;arrow.textContent='↗';
       main.append(title,devices);button.append(code,main,arrow);button.onclick=()=>open(module.id);
       $('modules').append(button);
    }
    $('stations').replaceChildren();
    for(const [key,name] of Object.entries(course.equipment)){
       const button=document.createElement('button');button.dataset.machine=key;button.textContent=name;
       button.onclick=()=>choose(key,true);$('stations').append(button);
    }
    $('knowledge').replaceChildren();
    for(const [title,note] of course.knowledge){
       const term=document.createElement('dt'),desc=document.createElement('dd');term.textContent=title;desc.textContent=note;
       $('knowledge').append(term,desc);
    }
    $('agent-role').replaceChildren(...course.agents.map(agent=>new Option(agent.name,agent.id)));
    $('exam-policy').hidden=!active||!course.teaching?.canConfigure;
    $('policy-status').textContent='';
    $('policy-adsorption').parentElement.hidden=active!=='m02';
    $('policy-ph').parentElement.hidden=active!=='m02';
    $('check-integrity').hidden=!course.teaching?.canInspect;
    $('integrity-result').textContent='';
    const supportsOrder=course.teaching?.version>=4;
    $('student-reports').disabled=!supportsOrder;
    for(const field of ['policy-minutes','policy-cost','policy-limit']){
       $(field).parentElement.hidden=!supportsOrder;
    }
    $('policy-targets').parentElement.hidden=!supportsOrder;
    $('policy-targets').oninput=()=>{
       const fields=new Map(all('#policy-targets input').map(input=>[input.name,input]));
       const charge=fields.get('charge_water');
       const dilution=fields.get('add_dilution');
       const volume=fields.get('make_to_volume');
       if(charge&&dilution)dilution.min=String(Math.max(Number(dilution.dataset.rangeMin||0),Number(charge.value)||0));
       if(dilution&&volume)volume.min=String(Math.max(Number(volume.dataset.rangeMin||0),Number(dilution.value)||0));
    };
    if(active&&course.teaching?.canConfigure){
       $('policy-targets').replaceChildren(...course.steps.filter(item=>item.parameter).map(({parameter,id})=>{
          const label=document.createElement('label');
          const input=document.createElement('input');
          Object.assign(input,{type:'number',min:parameter.min,max:parameter.max,value:parameter.target,name:id,required:true});
          input.dataset.rangeMin=String(parameter.min);
          label.append(parameter.label+'（'+parameter.unit+'）',input);
          return label;
       }));
       $('policy-targets').oninput();
       const learners=await api('policy-learners');
       $('policy-learner').replaceChildren(...learners.map(item=>new Option(item.name,item.id)));
    }
    drawCourseLinks();
    clearAgent();
    $('scene-state').textContent=active?course.name:'虚拟制药工厂 · 中央参观区';
    $('equipment').textContent='选择操作台';
    $('inspect').disabled=true;
    const observer=(await identity)?.user?.role==='reviewer';
    if(number!==request)return;
    for(const btn of all('[data-mode]'))btn.disabled=observer&&btn.dataset.mode!=='study';
    if(observer){
       $('agent-form').querySelector('button[type=submit]').disabled=true;
       $('agent-question').disabled=true;
       $('agent-status').textContent='验收观察模式可浏览智能体职责，提问请使用教师或学生账号。';
       document.querySelector('.notice').textContent='验收观察 · 练习和考核请使用学生账号 · 工艺及评分待审校';
    }
    if(active){
       reset();
       if(preferredStation){
          choose(preferredStation,true);
          if(machine!==preferredStation)tell('本工位设备加载失败，请从设备列表重新选择。',true);
       }
    }else overview();
    history.replaceState(null,'',active?'#'+active:'/pharma/');
    if(!preferredStation||machine===preferredStation)tell('');
    if(!observer){
       let notice='教学模型与模拟工单 · 工艺及评分待审校';
       if(active&&!supportsOrder)notice='当前服务使用旧版教学规则，逐件校验和限时工单待服务更新。';
       else if(active==='m03'&&course.teaching?.version<5)notice='当前服务尚未启用双路流量计逐件核验。';
       document.querySelector('.notice').textContent=notice;
    }
    draw();
 }catch(error){$('scene-state').textContent='三维场景加载失败 · '+displayError(error);console.error(error);tell(displayError(error),true);}
 finally{loading=false;}
}
const input=key=>Number(keys.has(key)||[...pointerKeys.values()].includes(key));
let last=performance.now(),fps=60;
function frame(now){
 fps=fps*.96+Math.min(120,1000/Math.max(1,now-last))*.04;
 const dt=Math.min(.048,(now-last)/1000);last=now;
 if(run?.clock&&!run.saved&&now-lastControlPaint>=100){
    const local=(now-clockReceivedAt)/1000*run.clock.scale;
    $('sensor').textContent='抽检教学时钟 '+(run.clock.minutes+local).toFixed(1)+' 分钟 · 每 15 分钟抽检';
 }
 if(document.visibilityState==='visible')production?.tick(dt,now);
 if(document.visibilityState==='visible'){guideMixer?.update(dt);(guideFace||stationFace)?.update(dt);}
 updateDoors(dt);
 updateProcessGeometry(now);
 updateGauges(dt);
 if(now-lastControlPaint>100){paintControls(now);lastControlPaint=now;}
 if(model&&!$('report-dialog').open){
    const moving=move.set(input('KeyD')-input('KeyA'),0,input('KeyS')-input('KeyW'));
    if(moving.lengthSq()){
       if(camera.position.y>2.5||camera.position.z>20.7)reset();
       if(active==='m03'&&camera.position.y<1.5){
          camera.position.y=1.63;
          camera.fov=62;
          camera.updateProjectionMatrix();
       }
       moving.clampLength(0,1).applyAxisAngle(up,camera.rotation.y).multiplyScalar((active?2.35:4.65)*dt);
       if(clear(camera.position.x+moving.x,camera.position.z))camera.position.x+=moving.x;
       if(clear(camera.position.x,camera.position.z+moving.z))camera.position.z+=moving.z;
    }
 }
 if(!active&&model){
    nav.update(now);
    checkStationArrival();
    if($('factory-guide').open&&now-lastControlPaint<20)drawFactoryMap();
 }
 if(animation){
    const duration=animation.step==='run_cycle'?2000:1300;
    const elapsed=(now-animation.start)/duration;
    const t=animation.loop?elapsed%1:Math.min(elapsed,1);
    for(const {node,kind,position,rotation,scale} of animation.nodes){
       if(kind==='rotate')node.rotation.y=rotation.y+t*Math.PI*2;
       if(kind==='lift')node.position.y=position.y+.14*pulse(t);
       if(kind==='travel')node.position.x=position.x+.43*t;
       if(kind==='slide')node.position.x=position.x+.34*pulse(t);
       if(kind==='liquid')node.scale.y=scale.y*(1+.56*pulse(t));
       if(kind==='pulse')node.scale.y=scale.y*(1+.15*pulse(t));
    }
    if(elapsed>=1&&!animation.loop){endAnimation();draw();}
 }
 partMark?.update();
 renderer.render(world,roaming.view(dt,Boolean(model)&&camera.position.y<4));
 requestAnimationFrame(frame);
}
new ResizeObserver(()=>{
 camera.aspect=Math.max(1,host.clientWidth)/Math.max(1,host.clientHeight);
 camera.updateProjectionMatrix();renderer.setSize(host.clientWidth,host.clientHeight,false);
}).observe(host);
requestAnimationFrame(frame);
const requested=location.hash.slice(1);
open(/^m0[1-7]$/.test(requested)?requested:'',true);
refreshRecords().catch(()=>{});

