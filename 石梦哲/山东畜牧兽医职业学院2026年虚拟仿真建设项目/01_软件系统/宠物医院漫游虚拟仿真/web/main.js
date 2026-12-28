import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import {installMayaHospital, contactShadowMaterial, outsideWalkable, PLAN} from './hospital.js';
import {createLearning} from './learning.js';
import {createAnatomy} from './anatomy.js';
import {createWayfinding} from './wayfinding.js';
import {loadSceneCharacters} from './scene-characters.js';
import {attachGuideFace} from './guide-face.js';
import {createRoamingView} from './roaming-view.js';
import {displayName,displayTerm,displayError} from './display-names.js';

const $ = id => document.getElementById(id);
const canvasHost = $('scene');
const status = text => { $('status').textContent = text?displayError(text):''; };
const scene = new THREE.Scene();
scene.background = new THREE.Color('#c5d4ca');
const camera = new THREE.PerspectiveCamera(65, 1, .05, 100);
camera.rotation.order = 'YXZ';
const remoteRender=window.__smartEduRemoteProfile;
const renderer = new THREE.WebGLRenderer({antialias:!remoteRender,preserveDrawingBuffer:Boolean(remoteRender)});
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.8));
renderer.shadowMap.enabled = true;
canvasHost.append(renderer.domElement);
const canvas = renderer.domElement;
const roaming=createRoamingView({scene,eye:camera,button:$('roaming-view'),canvas,
  blocked:(x,z)=>Boolean(movementBlocker(x,z)),changed:()=>{sceneDirty=true;}});
const shadowMaterial=contactShadowMaterial();
const shadowPlane=new THREE.PlaneGeometry(1,1);
const shadowGroups=new Map();
const shadowInstances=[];
const shadowPlacement=new THREE.Object3D();
shadowPlacement.rotation.x=-Math.PI/2;

function addContact(bounds,roomId) {
  if(bounds.isEmpty())return;
  const center=bounds.getCenter(new THREE.Vector3());
  const size=bounds.getSize(new THREE.Vector3());
  if(size.x<.31||size.z<.21)return;
  shadowPlacement.scale.set(size.x*1.38,size.z*1.46,1);
  shadowPlacement.position.set(center.x,.007,center.z);
  shadowPlacement.updateMatrix();
  if(!shadowGroups.has(roomId))shadowGroups.set(roomId,[]);
  shadowGroups.get(roomId).push(shadowPlacement.matrix.clone());
}
function installContactShadows(){
  for(const [roomId,matrices] of shadowGroups){
    const mesh=new THREE.InstancedMesh(shadowPlane,shadowMaterial,matrices.length);
    mesh.name='floor_contact_shadows';
    matrices.forEach((matrix,index)=>mesh.setMatrixAt(index,matrix));
    mesh.computeBoundingBox();
    mesh.raycast=()=>{};
    shadowInstances.push({mesh,room:roomId,bounds:mesh.boundingBox});
    scene.add(mesh);
  }
  shadowGroups.clear();
}
scene.add(new THREE.HemisphereLight(0xfff9ef,0xa8a8a2,2.05));
const sun = new THREE.DirectionalLight(0xfff9ef,1.75);
sun.position.set(4,8,4);
scene.add(sun);

const walls = [], solids = [];
const roomEquipment = [];
const roofBatches = [], overviewLabels = [];
const environmentScreens=[], environmentParts=[], environmentClocks=new Map();
let sceneCharacters={entries:[],skipped:[]};
let guideFace=null;
let receptionistNearby=false;
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
let environmentMotionPaused=false;
const equipmentBounds=new WeakMap();
const move=new THREE.Vector3(), verticalAxis=new THREE.Vector3(0,1,0);
function label(text, position, w=1.6, h=.42, bg='#23644f') {
  const surface=document.createElement('canvas');
  surface.width=512;
  surface.height=150;
  const ctx=surface.getContext('2d');
  ctx.fillStyle=bg;
  ctx.fillRect(0,0,512,150);
  ctx.font='bold 48px Microsoft YaHei, sans-serif';
  ctx.fillStyle='#ffffff';
  ctx.textAlign='center';
  ctx.textBaseline='middle';
  ctx.fillText(text,256,75,490);
  const tex=new THREE.CanvasTexture(surface);
  tex.colorSpace=THREE.SRGBColorSpace;
  const mesh=new THREE.Mesh(new THREE.PlaneGeometry(w,h),new THREE.MeshBasicMaterial({map:tex,side:THREE.DoubleSide}));
  mesh.position.set(...position);
  scene.add(mesh);
  return mesh;
}
function collider(mesh,id=mesh.name) {
  mesh.updateWorldMatrix(true,false);
  const bounds=new THREE.Box3().setFromObject(mesh);
  bounds.collisionId=id;
  solids.push(bounds);
  return bounds;
}
const loader=new GLTFLoader();
const manifest=await fetch('/asset_manifest.json').then(r=>r.json());
const rooms=manifest.rooms;
const reception=rooms.find(room=>room.id==='reception');
const departments=rooms.filter(room=>room.bounds);
const doorByRoom=new Map(departments.map(room=>[room.id,{x:room.navigation_position[0],z:room.door_z}]));
const weighingRooms=rooms.filter(room=>room.scale_instance);
const outside={id:'outside',label:'医院外广场'};
const grounds=manifest.entry_points;
const highlight=new THREE.Box3Helper(new THREE.Box3(),0x36b986);
highlight.visible=false;
highlight.raycast=()=>{};
scene.add(highlight);
function setHighlight(object, part=null) {
  highlight.visible=Boolean(object);
  sceneDirty=true;
  if(object)highlight.box.setFromObject(part||object);
}
const roomNames=new Map(rooms.map(room=>[room.id,room.label]));
const roomName=id=>roomNames.get(id)||displayTerm('hospitalRoom',id,'科室名称待完善');
const deviceName=id=>displayTerm('hospitalDevice',id,manifest.device_names[id]||'设备名称待完善');
const localizedDeviceNames=Object.fromEntries(Object.keys(manifest.device_names).map(id=>[id,deviceName(id)]));
const useLocal=new URLSearchParams(location.search).get('model')==='local';
const variant=manifest.variants.find(model=>model.id===(useLocal?'local':'cc0'));

let ready=false, writable=false, volatile=false, platform=false;
let pendingPortalAction;
let activeRoom=reception;
let overviewReturn=null;
const training=new Map();
const displays=new Set();
const scaleOwners=new WeakMap();
let sceneDirty=true,doors;
const inspectCollisions=new URLSearchParams(location.search).get('collisionDebug')==='1';
const lastMove={blocked:[],direction:[0,0]};
let collisionOverlay,collisionMarker,collisionArrow;
const renderedPose=new THREE.Matrix4();
const states=[null,'selected','zeroed','weighed','saved'];
for(const room of weighingRooms) {
  training.set(room.id,{id:crypto.randomUUID(),row:null,busy:false,part:null});
}

function addScale(room, modelScene) {
  const {id,position}=room.scale_instance;
  const scaleRoot=new THREE.Group();
  scaleRoot.name=id;
  scaleRoot.position.set(...position);
  scaleRoot.add(modelScene.clone(true));
  scene.add(scaleRoot);
  scaleRoot.userData.roomId=room.id;
  roomEquipment.push(scaleRoot);
  equipmentBounds.set(scaleRoot,new THREE.Box3().setFromObject(scaleRoot));
  scaleRoot.userData.placement=room.devices.find(item=>item.asset==='A06');
  room.parts=variant.parts.map(part=>{
    const node=scaleRoot.getObjectByName(part.node_name);
    if(!node)throw Error('电子秤模型缺少'+displayName(part.node_name,{scope:'hospital',context:'A06',fallback:'所需部件'})+'，请重新加载模型。');
    node.userData.action=part.action_id;
    node.userData.roomId=room.id;
    node.userData.hotspot_id=part.hotspot_id;
    scaleOwners.set(node,scaleRoot);
    return node;
  });
  room.display=label('— kg',[position[0]-.35,1.10,position[2]-.06],.33,.105,'#143d33');
  displays.add(room.display);
  if(useLocal)collider(scaleRoot);
  else for(const name of ['scale_body','scale_platform','scale_display','scale_zero'])collider(scaleRoot.getObjectByName(name),id+':'+name);
}

function leaveOverview() {
  if(!overviewReturn)return;
  camera.position.copy(overviewReturn.position);
  camera.quaternion.copy(overviewReturn.rotation);
  camera.fov=overviewReturn.fov;
  camera.updateProjectionMatrix();
  overviewReturn=null;
  for(const roof of roofBatches)roof.visible=true;
  for(const caption of overviewLabels)caption.visible=false;
  $('view-reset').textContent='复位视角';
  refresh();
  instruction();
  sceneDirty=true;
}
function showOverview(cutaway) {
  if(!ready)return;
  if(!overviewReturn)overviewReturn={
    position:camera.position.clone(),rotation:camera.quaternion.clone(),fov:camera.fov
  };
  $('hospital-map').close();
  keys.clear();
  setHighlight(null);
  for(const roof of roofBatches)roof.visible=!cutaway;
  if(cutaway&&!overviewLabels.length){
    for(const room of rooms){
      const [x,,z]=room.navigation_position;
      const caption=label(room.label,[x,3.48,z],3.4,.86);
      caption.rotation.x=-Math.PI/2;
      caption.raycast=()=>{};
      overviewLabels.push(caption);
    }
  }
  for(const caption of overviewLabels)caption.visible=cutaway;
  camera.position.set(...(cutaway?[12,35,10]:[35,26,26]));
  camera.lookAt(12,0,2);
  camera.fov=cutaway?57:55;
  camera.updateProjectionMatrix();
  $('room').textContent=cutaway?'医院屋顶剖视':'医院建筑总览';
  $('view-reset').textContent='返回漫游';
  doorControl.hidden=true;
  status('在医院地图中可直接前往科室或入口。');
  sceneDirty=true;
}
function positionCamera(room) {
  leaveOverview();
  lastMove.blocked=[];
  lastMove.direction=[0,0];
  camera.position.set(...(room.view_position||room.navigation_position));
  camera.rotation.set(-.14,room.yaw||0,0);
  if(room.view_target)camera.lookAt(...room.view_target);
  camera.fov=room.view_fov||65;
  camera.updateProjectionMatrix();
  sceneDirty=true;
}
positionCamera(reception);
$('reset').onclick=()=>positionCamera(reception);
$('view-reset').onclick=()=>overviewReturn?leaveOverview():positionCamera(activeRoom===outside?(grounds.find(entry=>entry.id===$('navigation').value)||reception):activeRoom);
const targets=rooms.concat(grounds);
for(const room of targets){
  const option=document.createElement('option');
  option.value=room.id;
  option.textContent=room.label;
  $('navigation').append(option);
}
$('navigation').onchange=()=>{
  const target=targets.find(room=>room.id===$('navigation').value);
  if(target)positionCamera(target);
};

const keys=new Set();
const roomMap=$('map-rooms');
const minimap=$('minimap');
const minimapPlan=minimap.querySelector('.minimap-plan');
const minimapMarker=$('minimap-marker');
const mapScale=(x,z)=>[(x+3)/30*100,(z+8)/20*100];
const walkStatus=document.createElement('div');
walkStatus.className='walk-route-status';
walkStatus.hidden=true;
const walkMessage=document.createElement('span');
walkMessage.setAttribute('role','status');
const walkCancel=document.createElement('button');
walkCancel.type='button';
walkCancel.textContent='取消';
const walkDevice=document.createElement('button');
walkDevice.type='button';walkDevice.textContent='打开设备';walkDevice.hidden=true;
walkStatus.append(walkMessage,walkCancel,walkDevice);
canvasHost.append(walkStatus);
const wayfinding=createWayfinding({scene,rooms,deviceNames:localizedDeviceNames,blocked:staticBlocked,
  camera,mapScale,planElement:minimapPlan,deviceApproaches,onArrival:arriveAtDevice,dirty:()=>{sceneDirty=true;},
  message:text=>{
    walkMessage.textContent=text;
    walkStatus.hidden=false;
    walkDevice.hidden=true;
    walkCancel.hidden=!wayfinding.status().target;
    for(const button of roomMap.querySelectorAll('button[data-room-id]')){
      button.classList.toggle('walk-map-selected',button.dataset.roomId===wayfinding.status().target);
    }
  }});
walkCancel.onclick=()=>wayfinding.cancel();
for(const room of rooms){
  const [left,right,back,front]=room.bounds||[-3,3,-2,5];
  const [x,y]=mapScale(left,back);
  const [endX,endY]=mapScale(right,front);
  const shape=document.createElement('span');
  shape.className='minimap-room';
  shape.dataset.roomId=room.id;
  Object.assign(shape.style,{left:x+'%',top:y+'%',width:(endX-x)+'%',height:(endY-y)+'%'});
  minimapPlan.prepend(shape);
}
minimap.onclick=()=>$('open-map').click();
const mapGroups=[
  ['候诊与入口',[reception,...grounds]],
  ['诊室与手术区',rooms.filter(room=>room.door_z===PLAN.hallRear)],
  ['医技、护理与美容',rooms.filter(room=>room.door_z===PLAN.hallFront)]
];
for(const [title,entries] of mapGroups){
  const group=document.createElement('section');
  const heading=document.createElement('h3');
  heading.textContent=title;
  const row=document.createElement('div');
  row.className='map-departments';
  for(const target of entries){
    const button=document.createElement('button');
    button.type='button';
    button.textContent=target.label;
    button.dataset.roomId=target.id;
    button.onclick=()=>{$('hospital-map').close();positionCamera(target);};
    row.append(button);
  }
  group.append(heading,row);
  roomMap.append(group);
}
$('open-map').onclick=()=>{
  keys.clear();
  $('hospital-map').showModal();
};
$('hospital-overview').onclick=()=>showOverview(false);
$('hospital-cutaway').onclick=()=>showOverview(true);
function showReceptionGuide() {
  if(!ready)return;
  keys.clear();
  $('walk-answer').textContent='您好。可查询十一科室、教学设备或实训入口。';
  $('reception-dialog').showModal();
}
$('reception-guide').onclick=showReceptionGuide;
let receptionistThread=null, receptionistRequest=null;
$('reception-dialog').addEventListener('close',()=>{
  guideFace?.pause();
  receptionistRequest?.abort();
});
async function receptionistAPI(route,payload,signal){
  const response=await fetch('/api/teaching/'+route,{
    method:'POST',headers:{'Content-Type':'application/json'},signal,body:JSON.stringify(payload),
  });
  if(!response.ok)throw Error((await response.json()).error||'医院教学问答暂不可用');
  return response;
}
$('reception-question').onsubmit=async event=>{
  event.preventDefault();
  if(receptionistRequest)return;
  const text=new FormData(event.currentTarget).get('query').trim();
  if(!text)return;
  const control=event.currentTarget.querySelector('button[type=submit]');
  const status=$('reception-ai-status'), answer=$('reception-ai-answer'), sources=$('reception-ai-sources');
  const speak=$('reception-ai-speak');
  const request=new AbortController();
  receptionistRequest=request;
  control.disabled=true;
  speak.hidden=true;
  guideFace?.pause();
  status.textContent='正在检索并生成回答…';
  answer.textContent='';
  sources.replaceChildren();
  try{
    if(!receptionistThread){
      const thread=await receptionistAPI('assistant-thread',{action:'create',scope:'engineering'},request.signal);
      receptionistThread=(await thread.json()).id;
    }
    const response=await receptionistAPI('assistant-ask',{
      thread_id:receptionistThread,request_id:crypto.randomUUID(),query:text,context:{room:activeRoom.id},
    },request.signal);
    let rest='',completed=false;
    function accept(line){
      if(!line.trim())return;
      const value=JSON.parse(line);
      if(value.event==='delta')answer.textContent+=value.text;
      if(value.event==='error')throw Error(value.message);
      if(value.event==='sources'){
        sources.replaceChildren(...value.items.map(item=>{
          const node=document.createElement('li');
          node.textContent=[item.title,item.source].filter(Boolean).join(' · ');
          return node;
        }));
      }
      if(value.event==='done')completed=true;
    }
    for await(const chunk of response.body.pipeThrough(new TextDecoderStream())){
      const lines=(rest+chunk).split('\n');
      rest=lines.pop();
      for(const line of lines)accept(line);
    }
    accept(rest);
    if(!completed)throw Error('回答生成中断，请重试');
    status.textContent='回答已保存';
    speak.hidden=!answer.textContent.trim()||!guideFace;
  }catch(error){
    status.textContent=request.signal.aborted?'已取消问答':displayError(error);
  }finally{
    receptionistRequest=null;
    control.disabled=false;
  }
};
$('reception-ai-speak').onclick=()=>{
  guideFace?.speak($('reception-ai-answer').textContent,$('reception-ai-speak'),'播报回答');
};
let routeDestination=null;
$('walk-query').onsubmit=event=>{
  event.preventDefault();
  const result=wayfinding.resolve($('walk-search').value);
  $('walk-answer').textContent=result.message;
  routeDestination=result.room||null;
  $('walk-start').disabled=!routeDestination;
};
$('walk-search').oninput=()=>{
  routeDestination=null;
  $('walk-start').disabled=true;
};
$('walk-start').onclick=()=>{
  if(routeDestination&&wayfinding.start(routeDestination))$('reception-dialog').close();
};
$('walk-ai').onclick=()=>$('reception-dialog').close();
$('walk-speak').onclick=()=>{
  guideFace?.speak($('walk-answer').textContent,$('walk-speak'),'播报导览');
};
const GuideSpeechRecognition=window.SpeechRecognition||window.webkitSpeechRecognition;
if(typeof GuideSpeechRecognition?.available==='function'&&'processLocally' in GuideSpeechRecognition.prototype){
  const voice=$('walk-voice');
  GuideSpeechRecognition.available({langs:['zh-CN'],processLocally:true})
    .then(availability=>{voice.hidden=availability!=='available';}).catch(()=>{});
  voice.onclick=()=>{
    const recognition=new GuideSpeechRecognition();
    recognition.lang='zh-CN';
    recognition.processLocally=true;
    voice.disabled=true;
    recognition.onresult=event=>{
      $('walk-search').value=event.results[0][0].transcript;
      $('walk-query').requestSubmit();
    };
    recognition.onerror=()=>{$('walk-answer').textContent='未能识别语音，请重试或输入科室和设备名称。';};
    recognition.onend=()=>{voice.disabled=false;};
    $('reception-dialog').addEventListener('close',()=>recognition.abort(),{once:true});
    try{recognition.start();}catch{voice.disabled=false;}
  };
}
$('guide-map').onclick=()=>{
  $('reception-dialog').close();
  $('open-map').click();
};
const guidedRooms={
  canine:'在诊室区观察诊断台、电子秤和检查器具，再通过实训模块选择目标部件。',
  surgery:'从手术台、无影灯、麻醉机和监护仪中选择设备，先辨认结构，临床操作按教师审校任务执行。',
  imaging:'观察影像设备与工作区，打开设备教学识别检查床、机架和控制部件。',
  ward:'先了解护理站和监测设备的位置，再按班级任务查看相关部件。'
};
function showRoomGuide(){
  const content=guidedRooms[activeRoom.id];
  if(!ready||!content)return;
  keys.clear();
  $('room-guide-title').textContent=activeRoom.label+'学习导览';
  $('room-guide-content').textContent=content;
  $('room-guide-dialog').showModal();
}
$('room-guide').onclick=showRoomGuide;
$('room-guide-module').onclick=()=>{
  const room=activeRoom.id;
  $('room-guide-dialog').close();
  learning.openModuleList(manifest.training_modules.find(module=>module.rooms.includes(room))?.id);
};
const openAnatomy=createAnatomy(manifest,keys);
function equipmentInstance(placement){
  return roomEquipment.find(item=>item.userData.placement?.id===placement.id);
}
function deviceApproaches(room,placement){
  const node=equipmentInstance(placement);
  const box=node&&equipmentBounds.get(node);
  if(!box||box.isEmpty())return [];
  const [left,right,back,front]=room.bounds||[-3,3,-2,5];
  const [cx,,cz]=room.navigation_position;
  const points=[];
  for(const gap of [.60,.85,1.1]){
    for(const fraction of [.5,.24,.76]){
      const x=THREE.MathUtils.lerp(box.min.x,box.max.x,fraction);
      const z=THREE.MathUtils.lerp(box.min.z,box.max.z,fraction);
      points.push([x,box.min.z-gap],[x,box.max.z+gap],[box.min.x-gap,z],[box.max.x+gap,z]);
    }
  }
  return points.filter(([x,z])=>x>left+.3&&x<right-.3&&z>back+.3&&z<front-.3&&!staticBlocked(x,z))
    .sort((a,b)=>Math.hypot(a[0]-cx,a[1]-cz)-Math.hypot(b[0]-cx,b[1]-cz))
    .map(([x,z])=>[x,camera.position.y,z]);
}
function arriveAtDevice(target){
  if(!target.device)return;
  const room=rooms.find(item=>item.id===target.roomId);
  const node=equipmentInstance(target.device);
  if(!room||!node)return;
  focusEquipment(node);
  sceneDirty=true;
  walkDevice.hidden=false;
  walkDevice.onclick=()=>learning.openDevice(room,target.device);
}
function focusEquipment(object) {
  camera.lookAt(new THREE.Box3().setFromObject(object).getCenter(new THREE.Vector3()));
  camera.updateMatrixWorld();
}
const learning=createLearning({manifest,onNavigate:positionCamera,openAnatomy,keys,scene,scale:{
  state:room=>training.get(room.id)?.row?.state||null,
  read:room=>weightText(training.get(room.id)?.row),
  busy:room=>training.get(room.id)?.busy,
  writable:()=>writable,
  volatile:()=>volatile,
  action:(action,room)=>perform(action,room,true),
  reset:resetScale
}});
function openPortalTarget(detail) {
  const room=rooms.find(item=>item.id===detail.room);
  if(detail.anatomy&&room){
    // 解剖有独立视口及模型，先显示目标层，保留考核上下文。
    pendingPortalAction=null;
    positionCamera(room);
    openAnatomy(room.id,room.id==='canine'?'犬科解剖':'猫科解剖',detail);
    return;
  }
  if(!ready){pendingPortalAction=detail;return;}
  if(room)positionCamera(room);
  if(detail.target&&room){
    const placement=room.devices.find(item=>item.id===detail.target);
    if(placement&&(detail.assignment||detail.practice)){
      learning.openDevice(room,placement,null,null,detail.assignment);
      return;
    }
    const node=scene.getObjectByName(placement?.asset==='A06'?room.scale_instance.id:detail.target);
    if(node){
      const center=new THREE.Box3().setFromObject(node).getCenter(new THREE.Vector3());
      const delta=center.clone().sub(camera.position);
      delta.y=0;
      if(delta.length()>2.7){
        const approach=delta.clone().setLength(delta.length()-2.7);
        const x=camera.position.x+approach.x, z=camera.position.z+approach.z;
        if(!blocked(x,z))camera.position.set(x,camera.position.y,z);
      }
      focusEquipment(node);
    }
  }
  if(detail.module)learning.openModuleList(detail.module);
  if(detail.map)$('open-map').click();
}
window.addEventListener('hospital-open',event=>openPortalTarget(event.detail));
const assistantContext=()=>learning.assistantContext()||{room:activeRoom.id};
for(const id of ['room-assistant','lesson-assistant','view-assistant']){
  $(id).onclick=()=>window.dispatchEvent(new CustomEvent('hospital-ask',{detail:assistantContext()}));
}
for(const room of rooms){
  const button=document.createElement('button');
  button.type='button';button.textContent=room.label;button.dataset.roomId=room.id;
  button.onclick=()=>positionCamera(room);
  $('department-links').append(button);
}
$('view-quality').onchange=()=>{
  const cap={low:.8,standard:1.25,high:1.8}[$('view-quality').value];
  renderer.setPixelRatio(Math.min(devicePixelRatio,cap));
  sceneDirty=true;
};
$('view-fullscreen').onclick=async()=>{
  try{
    if(document.fullscreenElement)await document.exitFullscreen();
    else await canvasHost.closest('.viewport').requestFullscreen();
  }catch{status('当前设备无法进入三维全屏');}
};
document.addEventListener('fullscreenchange',()=>{
  const fullscreen=document.fullscreenElement===canvasHost.closest('.viewport');
  $('view-fullscreen').textContent=fullscreen?'退出全屏':'全屏';
});
for(const selector of ['departments','inspector']){
  const button=$('toggle-'+selector);
  button.onclick=()=>{
    const panel=$('hospital-panel');
    const name=selector+'Collapsed';
    const hidden=panel.dataset[name]!=='true';
    panel.dataset[name]=String(hidden);
    button.setAttribute('aria-expanded',String(!hidden));
  };
}

$('room-extensions').onclick=()=>{
  keys.clear();
  window.dispatchEvent(new CustomEvent('hospital-extension-list',{detail:{room:activeRoom.id,title:activeRoom.label}}));
};
window.addEventListener('hospital-account-change',event=>{
  $('room-extensions').hidden=!event.detail.user;
});

window.addEventListener('hospital-account-change',async event=>{
  const mode=await fetch('/api/mode').then(r=>r.json()).catch(()=>({}));
  if(!mode.platform)return;
  writable=mode.writable;
  for(const room of weighingRooms){
    training.set(room.id,{id:crypto.randomUUID(),row:null,busy:false,part:null});
    updateDisplay(room);
  }
  refresh();
  instruction();
});
canvasHost.dataset.learningReady='true';
window.dispatchEvent(new Event('hospital-learning-ready'));
const stick=$('move-stick'), stickKnob=stick.children[0];
const stickMotion=new THREE.Vector2();
let stickPointer=null;
function updateStick(event) {
  const bounds=stick.getBoundingClientRect();
  const radius=bounds.width*.30;
  stickMotion.set((event.clientX-bounds.left-bounds.width/2)/radius,
    (event.clientY-bounds.top-bounds.height/2)/radius).clampLength(0,1);
  if(stickMotion.length()<.12)stickMotion.set(0,0);
  stickKnob.style.transform='translate('+stickMotion.x*radius+'px,'+stickMotion.y*radius+'px)';
}
function releaseStick() {
  stickPointer=null;
  stickMotion.set(0,0);
  stickKnob.style.transform='';
}
stick.onpointerdown=event=>{
  if(stickPointer!==null)return;
  stickPointer=event.pointerId;
  stick.setPointerCapture(stickPointer);
  updateStick(event);
};
stick.onpointermove=event=>{if(event.pointerId===stickPointer)updateStick(event);};
stick.onpointerup=stick.onpointercancel=stick.onlostpointercapture=releaseStick;
const normalizeKey=e=>({ArrowUp:'KeyW',ArrowDown:'KeyS',ArrowLeft:'KeyA',ArrowRight:'KeyD'}[e.code]||e.code);
window.addEventListener('keydown',e=>{
  if(document.body.dataset.page==='hospital'&&!e.target?.closest?.('input, textarea, select, [contenteditable]')
      &&['KeyW','KeyA','KeyS','KeyD'].includes(normalizeKey(e))&&!document.querySelector('dialog[open]')){
    keys.add(normalizeKey(e));
    e.preventDefault();
  }
});
window.addEventListener('keyup',e=>keys.delete(normalizeKey(e)));
window.addEventListener('blur',()=>{keys.clear();releaseStick();});
document.querySelectorAll('[data-key]').forEach(button=>{
  button.onpointerdown=e=>{
    e.preventDefault();
    button.setPointerCapture(e.pointerId);
    keys.add(button.dataset.key);
  };
  button.onpointerup=button.onpointercancel=button.onlostpointercapture=()=>keys.delete(button.dataset.key);
});

let drag=null, pinchDistance=0;
const touches=new Map();
function zoomBy(amount) {
  sceneDirty=true;
  camera.fov=THREE.MathUtils.clamp(camera.fov+amount,35,85);
  camera.updateProjectionMatrix();
}
function separation() {
  const [first,second]=touches.values();
  return Math.hypot(second.x-first.x,second.y-first.y);
}
const ray=new THREE.Raycaster(), pointer=new THREE.Vector2();
canvas.addEventListener('pointerdown',e=>{
  canvas.setPointerCapture(e.pointerId);
  if(e.pointerType==='touch'){
    touches.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(touches.size>=2){
      pinchDistance=separation();
      drag=null;
      return;
    }
  }
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,dist:0};
});
canvas.addEventListener('pointermove',e=>{
  if(touches.has(e.pointerId))touches.set(e.pointerId,{x:e.clientX,y:e.clientY});
  if(touches.size>=2){
    const distance=separation();
    zoomBy((pinchDistance-distance)*.12);
    pinchDistance=distance;
    return;
  }
  if(drag?.id!==e.pointerId)return;
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  drag.dist+=Math.hypot(dx,dy);
  drag.x=e.clientX;
  drag.y=e.clientY;
  if(drag.dist>4){
    camera.rotation.y-=dx*.004;
    camera.rotation.x=THREE.MathUtils.clamp(camera.rotation.x-dy*.004,-1.2,1.2);
  }
});
canvas.addEventListener('pointercancel',e=>{
  touches.delete(e.pointerId);
  if(drag?.id===e.pointerId)drag=null;
});
canvas.addEventListener('pointerup',e=>{
  touches.delete(e.pointerId);
  if(!overviewReturn&&document.body.dataset.page==='hospital'&&drag?.id===e.pointerId&&drag.dist<=4&&ready){
    const r=canvas.getBoundingClientRect();
    pointer.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);
    ray.setFromCamera(pointer,roaming.view(0,!overviewReturn));
    const hit=ray.intersectObjects(scene.children,true).find(item=>{
      if(displays.has(item.object)||roaming.owns(item.object))return false;
      for(let node=item.object;node;node=node.parent)if(!node.visible)return false;
      return true;
    });
    let node=hit?.object;
    if(node?.userData.doorId&&hit.point.distanceTo(camera.position)<2.65){
      openNearbyDoor(node.userData.doorId);
      drag=null;
      return;
    }
    const part=node;
    while(node&&!node.userData.action&&!node.userData.placement)node=node.parent;
    if(node&&hit.point.distanceTo(camera.position)<4&&node.userData.roomId===activeRoom.id) {
      const action=node.userData.action;
      const scaleNames={scale_body:'秤身',scale_display:'显示屏',scale_zero:'归零键',scale_platform:'秤台'};
      const scaleRoot=scaleOwners.get(node);
      const placement=node.userData.placement||scaleRoot?.userData.placement;
      if(placement&&!window.dispatchEvent(new CustomEvent('hospital-part',{cancelable:true,
        detail:{target:placement.id,part:scaleRoot?scaleNames[node.name]:part?.userData.part}}))){
        setHighlight(scaleRoot||node,part);
        drag=null;
        return;
      }
      if(action==='reception-guide') {
        showReceptionGuide();
      }else if(action==='room-guide'){
        showRoomGuide();
      }else if(node.userData.placement) {
        learning.openDevice(activeRoom,node.userData.placement,part?.userData.part,part);
      } else {
        const run=training.get(activeRoom.id);
        run.part=node.name;
        setHighlight(scaleRoot,node);
        if(!writable){instruction();if(platform)window.dispatchEvent(new Event('hospital-signin'));}
        else if(!run.row) perform('select');
        else if(action==='inspect') status('显示屏 · '+weightText(run.row)+' kg');
        else if(action!=='select') perform(action);
        else status('已点选电子秤，请按顺序继续。');
      }
    }
  }
  drag=null;
});
canvas.addEventListener('wheel',e=>{
  e.preventDefault();
  zoomBy(e.deltaY*.035);
},{passive:false});

function weightText(row) {
  if(!row||row.state==='selected')return '—';
  return row.state==='zeroed'?'0.00':(row.weight_grams/1000).toFixed(2);
}
function updateDisplay(room) {
  if(!room.display)return;
  const map=room.display.material.map;
  const ctx=map.image.getContext('2d');
  ctx.fillStyle='#143d33';
  ctx.fillRect(0,0,512,150);
  ctx.fillStyle='white';
  ctx.font='bold 64px monospace';
  ctx.textAlign='center';
  ctx.textBaseline='middle';
  ctx.fillText(weightText(training.get(room.id).row)+' kg',256,75);
  map.needsUpdate=true;
  sceneDirty=true;
}
function refresh() {
  const run=training.get(activeRoom.id);
  const state=run?.row?.state||null;
  $('room').textContent=activeRoom.label;
  for(const item of $('department-links').children){
    if(item.dataset.roomId===activeRoom.id)item.setAttribute('aria-current','true');
    else item.removeAttribute('aria-current');
  }
  $('training-room').textContent=activeRoom.label;
  $('scale-panel').querySelector('h2').textContent=activeRoom.label+' · 体重秤模拟称重';
  $('steps').firstElementChild.textContent=activeRoom.scale_context||'在本科室点选体重秤。';
  $('weight').value=weightText(run?.row);
  $('save').disabled=!writable||run?.busy||state!=='weighed';
  $('again').hidden=state!=='saved';
  $('scale-panel').hidden=!run;
  $('room-learning').hidden=!ready||!activeRoom.devices?.length;
  $('reception-guide').hidden=!ready;
  $('reception-guide').textContent='院内导览';
  $('room-guide').hidden=!guidedRooms[activeRoom.id];
  $('room-jobs-window').href='#jobs?room='+encodeURIComponent(activeRoom.id);
  if(activeRoom!==outside)$('navigation').value=activeRoom.id;
  for(const button of roomMap.querySelectorAll('button[data-room-id]')) {
    if(button.dataset.roomId===activeRoom.id)button.setAttribute('aria-current','location');
    else button.removeAttribute('aria-current');
  }
  [...$('steps').children].forEach((li,i)=>li.classList.toggle('active',states.indexOf(state)===i));
}
function instruction() {
  if(!ready)return;
  if(!writable){
    status(platform?'请先登录后保存称重和实训记录。':'只读模式可漫游和查记录，内存演练模式支持称重。');
    return;
  }
  const run=training.get(activeRoom.id);
  const messages={
    selected:'已点选电子秤。请点绿色归零键。',
    zeroed:'已归零。点选秤台进行模拟称重。',
    weighed:'模拟称重完成，请保存。',
    saved:volatile?'已保存至内存，可在本次运行的学习记录中查看。':'已保存，可打开学习记录查看。'
  };
  status(run ? (messages[run.row?.state]||'靠近电子秤，点选秤身或秤台。')
    : activeRoom===outside?'沿入口进入医院，或使用科室导航。':'选择设备了解部件，或打开实训任务。');
}
async function perform(action,room=activeRoom,reportError=false) {
  const run=training.get(room.id);
  if(!ready||!writable||!run||run.busy)return;
  run.busy=true;
  refresh();
  try{
    const res=await fetch('/api/action',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({room_id:room.id,asset_id:manifest.asset_id,
        instance_id:room.scale_instance.id,run_id:run.id,action})
    });
    const row=await res.json();
    if(!res.ok)throw Error(row.error);
    run.row=row;
    updateDisplay(room);
    if(activeRoom===room)instruction();
  }catch(e){
    if(activeRoom===room)status(e.message);
    if(reportError)throw e;
  }finally{
    run.busy=false;
    if(activeRoom===room)refresh();
  }
}
$('save').onclick=()=>perform('save');
function resetScale(room){
  if(!training.has(room.id)||training.get(room.id).busy)return;
  training.set(room.id,{id:crypto.randomUUID(),row:null,busy:false,part:null});
  updateDisplay(room);
  if(activeRoom===room){refresh();instruction();}
}
$('again').onclick=()=>resetScale(activeRoom);
$('records').onclick=async()=>{
  try{
    const response=await fetch('/api/records');
    if(!response.ok)throw Error('学习记录读取失败');
    const records=await response.json();
    const entries=$('entries');
    entries.replaceChildren();
    for(const row of records){
      const item=document.createElement('p');
      item.className='record';
      item.textContent=roomName(row.room)+' · '+(row.asset===manifest.asset_id?'电子秤':deviceName(row.asset))
        +' · '+weightText(row)+' kg · '+new Date(row.saved_at).toLocaleString();
      entries.append(item);
    }
    for(const summary of learning.completedLessons()){
      const item=document.createElement('p');
      item.className='record';
      item.textContent=summary;
      entries.append(item);
    }
    if(!entries.children.length)entries.textContent='暂无已保存记录';
    keys.clear();
    const dialog=$('history');
    if(!dialog.open)dialog.showModal();
  }catch(e){status(e.message);}
};
const doorControl=$('door-control');
const doorDirection=new THREE.Vector3();
function openNearbyDoor(id){
  if(overviewReturn)return;
  camera.getWorldDirection(doorDirection);
  const nearby=id||doors?.nearest(camera.position,doorDirection)?.door.id;
  if(!nearby)return;
  const door=doors?.requestOpen(nearby,camera.position);
  if(door)status(door.label+(door.position===1?' · 已开启':' · 正在开启'));
}
doorControl.onclick=()=>openNearbyDoor();
const environmentButton=$('environment-motion');
environmentButton.onclick=()=>{
  environmentMotionPaused=!environmentMotionPaused;
  environmentButton.textContent=environmentMotionPaused?'恢复环境动效':'暂停环境动效';
  environmentButton.setAttribute('aria-pressed',String(environmentMotionPaused));
  sceneDirty=true;
};
window.addEventListener('keydown',event=>{
  if(event.code==='KeyE'&&!event.repeat&&document.body.dataset.page==='hospital'&&!learning.isOpen()&&
     !event.target.closest?.('input,textarea,select,button,[contenteditable]')&&!document.querySelector('dialog[open]')){
    openNearbyDoor();
  }
});
// Inside the corridor, a device in a suite can only be seen through its doorway.
function seenThroughDoor(bounds,roomId){
  const door=doorByRoom.get(roomId);
  const {x,z}=camera.position;
  if(!bounds||!door||z<=PLAN.hallRear+.35||z>=PLAN.hallFront-.35)return true;
  if(door.z===PLAN.hallRear?bounds.max.z>=door.z:bounds.min.z<=door.z)return true;
  let min=Infinity,max=-Infinity;
  for(const edgeZ of [bounds.min.z,bounds.max.z]){
    const t=(door.z-z)/(edgeZ-z);
    min=Math.min(min,x+(bounds.min.x-x)*t);
    max=Math.max(max,x+(bounds.max.x-x)*t);
  }
  return min<=door.x+1.01&&max>=door.x-1.01;
}
function updateVisibleEquipment(){
  const drawRange=activeRoom===reception?13:10.5;
  for(const item of roomEquipment){
    const roomId=item.userData.roomId;
    const inRange=roomId===activeRoom.id||
      (Math.abs(item.position.x-camera.position.x)<drawRange&&Math.abs(item.position.z-camera.position.z)<11);
    item.visible=Boolean(overviewReturn)||inRange&&seenThroughDoor(equipmentBounds.get(item),roomId);
  }
  for(const {mesh,room,bounds} of shadowInstances)mesh.visible=seenThroughDoor(bounds,room);
}
function staticBlocker(x,z){
  const radius=.25;
  if(!outsideWalkable(x,z))return 'hospital-boundary';
  for(const bounds of [walls,solids]){
    const hit=bounds.find(b=>x+radius>b.min.x&&x-radius<b.max.x&&z+radius>b.min.z&&z-radius<b.max.z);
    if(hit)return hit.collisionId;
  }
  return null;
}
function staticBlocked(x,z){
  return Boolean(staticBlocker(x,z));
}
function movementBlocker(x,z){
  return staticBlocker(x,z)||doors?.movementBlocker(x,z)||null;
}
function blocked(x,z){
  return Boolean(movementBlocker(x,z));
}
function installCollisionOverlay(){
  const showBox=(box,color,parent=scene)=>{
    const helper=new THREE.Box3Helper(box,color);
    helper.raycast=()=>{};
    parent.add(helper);
  };
  for(const box of walls)showBox(box,0xec9051);
  for(const box of solids)showBox(box,0x50def0);
  for(const {node,center:[x,z],size:[width,depth]} of doors.collisionLeaves()){
    showBox(new THREE.Box3(new THREE.Vector3(x-width/2,0,z-depth/2),
      new THREE.Vector3(x+width/2,2.3,z+depth/2)),0xff6979,node);
  }
  for(const {bounds:[left,right,back,front]} of departments){
    showBox(new THREE.Box3(new THREE.Vector3(left,.02,back),new THREE.Vector3(right,.04,front)),0xe7e05e);
  }
  const markerBox=new THREE.Box3(new THREE.Vector3(-.25,0,-.25),new THREE.Vector3(.25,.12,.25));
  for(const room of rooms){
    const [x,,z]=room.view_position||room.navigation_position;
    showBox(markerBox.clone().translate(new THREE.Vector3(x,.015,z)),0x65ee91);
  }
  for(const {actor} of sceneCharacters.entries)showBox(new THREE.Box3().setFromObject(actor),0xb18cff);
  collisionMarker=new THREE.Box3Helper(markerBox.clone(),0xffffff);
  collisionArrow=new THREE.ArrowHelper(new THREE.Vector3(0,0,-1),new THREE.Vector3(),.7,0xffffff);
  collisionMarker.raycast=()=>{};
  collisionArrow.traverse(object=>{object.raycast=()=>{};});
  scene.add(collisionMarker,collisionArrow);
  collisionOverlay=document.createElement('div');
  Object.assign(collisionOverlay.style,{position:'absolute',left:'.75rem',bottom:'.75rem',padding:'.35rem .55rem',
    color:'white',background:'#173039',font:'12px monospace',pointerEvents:'none'});
  canvasHost.append(collisionOverlay);
}
const environmentTitles={
  'pharmacy-cold':'冷藏柜温度',
  'pharmacy-desk':'药房工作终端',
  'lab-analyzer':'样品分析演示',
  'lab-desk':'样品准备台',
  'tcm-demo':'理疗仪演示',
  'surgery-wall':'手术教学计时',
  'surgery-monitor':'监护波形',
  'surgery-breath':'呼吸波形',
  'ward-board':'住院观察位',
  'ward-monitor':'住院监测'
};
function paintEnvironmentScreen(item, seconds){
  const {ctx,map,key}=item;
  const progress=(seconds%8)/8;
  const minute=String(Math.floor(seconds/60)%60).padStart(2,'0');
  const second=String(Math.floor(seconds)%60).padStart(2,'0');
  ctx.fillStyle='#123338';ctx.fillRect(0,0,512,224);
  ctx.fillStyle='#eef8f4';ctx.font='bold 40px Microsoft YaHei, sans-serif';
  ctx.fillText(environmentTitles[key],24,52);
  ctx.fillStyle='#b5f6df';ctx.font='30px Microsoft YaHei, sans-serif';
  ctx.fillText('教学模拟数据',24,96);
  ctx.strokeStyle='#183f45';ctx.lineWidth=2;
  for(let x=24;x<502;x+=32){ctx.beginPath();ctx.moveTo(x,113);ctx.lineTo(x,218);ctx.stroke();}
  for(let y=113;y<218;y+=24){ctx.beginPath();ctx.moveTo(24,y);ctx.lineTo(488,y);ctx.stroke();}
  ctx.fillStyle='#e1fff6';ctx.font='bold 47px Microsoft YaHei, sans-serif';
  if(key==='pharmacy-cold'||key==='surgery-wall'){
    const reading=key==='pharmacy-cold'?(4.5+.35*Math.sin(seconds*.48)).toFixed(1)+' °C':minute+':'+second;
    ctx.fillText(reading,24,183);
  }else if(key==='ward-board'){
    const bed=Math.floor(seconds/4)%3+1;
    ctx.font='bold 36px Microsoft YaHei, sans-serif';
    ctx.fillText('观察位 '+String(bed).padStart(2,'0')+'   '+minute+':'+second,24,172);
  }else if(key==='pharmacy-desk'||key==='lab-desk'||key==='lab-analyzer'){
    const stages=key==='pharmacy-desk'?['分类核对','记录整理','等待配药']:['准备样品','模拟分析','等待复核'];
    ctx.font='bold 36px Microsoft YaHei, sans-serif';
    ctx.fillText(stages[Math.floor(seconds/8)%stages.length],24,156);
    ctx.fillStyle='#3f9c8a';ctx.fillRect(24,177,460,15);
    ctx.fillStyle='#83e7bd';ctx.fillRect(24,177,460*progress,15);
  }else{
    ctx.strokeStyle='#83e7bd';ctx.lineWidth=4;ctx.beginPath();
    for(let x=24;x<=488;x+=4){
      const phase=((x-24)/155+seconds*.85)%1;
      const peak=(center,width)=>Math.max(0,1-Math.abs(phase-center)/width);
      const rhythm=key==='surgery-monitor'||key==='ward-monitor'
        ?peak(.29,.075)*8-peak(.43,.033)*15+peak(.49,.034)*42-peak(.56,.055)*13+peak(.78,.12)*13
        :Math.sin(phase*Math.PI*2)*(key==='surgery-breath'?20:12);
      if(x===24)ctx.moveTo(x,168-rhythm);else ctx.lineTo(x,168-rhythm);
    }
    ctx.stroke();
  }
  const on=Math.floor(seconds*2)%2===0;
  ctx.fillStyle=on?'#8cf3b5':'#37635f';
  ctx.beginPath();ctx.arc(475,44,9,0,2*Math.PI);ctx.fill();
  map.needsUpdate=true;
}
function addEnvironmentScreen(mesh,key,room,{flipY=true}={}){
  const canvas=document.createElement('canvas');
  canvas.width=512;canvas.height=224;
  const map=new THREE.CanvasTexture(canvas);
  map.flipY=flipY;
  map.colorSpace=THREE.SRGBColorSpace;
  mesh.material.map=map;
  mesh.material.needsUpdate=true;
  const screen={mesh,key,room,ctx:canvas.getContext('2d'),map};
  environmentScreens.push(screen);
  paintEnvironmentScreen(screen,0);
}
function initializeEnvironmentDisplays(assets){
  // Maya's glTF export maps the top of each authored screen to V=0.
  for(const {mesh,key} of assets.screens)addEnvironmentScreen(mesh,key,key.split('-')[0],{flipY:false});
  for(const {mesh,key,baseY} of assets.motionParts){
    if(key==='iv-drop'||key==='ward-iv-drop')environmentParts.push({room:key==='iv-drop'?'surgery':'ward',apply:seconds=>{
      const phase=(seconds%1.2)/1.2;
      mesh.position.y=baseY-phase*.107;
      mesh.scale.setScalar(Math.min(1,phase*15,(1-phase)*15));
    }});
  }
}
function addEquipmentIndicators(equipment,room){
  equipment.traverse(node=>{
    if(!node.isMesh||!/indicator|power_switch/i.test(node.name))return;
    const source=Array.isArray(node.material)?node.material:[node.material];
    const materials=source.map(material=>material.clone());
    node.material=Array.isArray(node.material)?materials:materials[0];
    environmentParts.push({room,apply:seconds=>{
      const level=.16+.84*(.5+.5*Math.sin(seconds*7.4+node.id*.61));
      for(const material of materials){
        if(material.emissive)material.emissive.setRGB(.08,level*.48,level*.34);
        if('emissiveIntensity' in material)material.emissiveIntensity=level;
      }
    }});
  });
}
function configureEquipmentEnvironment(equipment,asset,room){
  addEquipmentIndicators(equipment,room);
  const bindings={
    A21:['dashboard_glass','surgery-breath'],
    A22:['fascia','surgery-monitor'],
    A35:['fascia','ward-monitor'],
    A26:['console_glass','lab-analyzer'],
    A29:['console_glass','lab-analyzer']
  };
  const screen=bindings[asset];
  if(screen){
    const [node,key]=screen;
    const panel=equipment.getObjectByName(node);
    if(panel?.isMesh){
      panel.geometry.computeBoundingBox();
      const bounds=panel.geometry.boundingBox;
      const size=bounds.getSize(new THREE.Vector3());
      const center=bounds.getCenter(new THREE.Vector3());
      const mesh=new THREE.Mesh(new THREE.PlaneGeometry(size.x*.9,size.y*.89),new THREE.MeshBasicMaterial({toneMapped:false}));
      mesh.name='教学模拟数据';
      mesh.position.set(center.x,center.y,bounds.max.z+.0015);
      panel.add(mesh);
      addEnvironmentScreen(mesh,key,room);
    }
  }
  if(asset==='A25'){
    const rotor=equipment.getObjectByName('rotor');
    const lid=equipment.getObjectByName('visor');
    const moving=equipment.children.filter(node=>node===rotor||/^slot_\d+$/.test(node.name));
    if(rotor&&lid&&moving.length){
      const axis=new THREE.Group();
      axis.name='离心机闭盖模拟转轴';
      axis.position.y=-.026;
      equipment.add(axis);
      for(const node of moving)axis.add(node);
      environmentParts.push({room,apply:seconds=>{axis.rotation.y=seconds*Math.PI;}});
    }
  }
  if(asset==='A21'){
    const reservoir=equipment.getObjectByName('reservoir');
    if(reservoir){
      reservoir.geometry.computeBoundingBox();
      const center=reservoir.geometry.boundingBox.getCenter(new THREE.Vector3());
      const mount=new THREE.Group();
      mount.position.copy(center);
      reservoir.parent.add(mount);
      mount.add(reservoir);
      reservoir.position.sub(center);
      environmentParts.push({room,apply:seconds=>{
        const amount=1+.065*Math.sin(seconds*Math.PI);
        mount.scale.set(amount,1,amount);
      }});
    }
  }
}
function updateEnvironmentMotion(dt){
  const room=activeRoom.id;
  if(environmentMotionPaused||reducedMotion.matches||document.hidden||overviewReturn||
     document.body.dataset.page!=='hospital'||learning.isOpen()||!environmentScreens.some(screen=>screen.room===room))return;
  if(!environmentClocks.has(room))environmentClocks.set(room,{seconds:0,painted:-1});
  const clock=environmentClocks.get(room);
  clock.seconds+=dt;
  const tick=Math.floor(clock.seconds*8);
  if(tick!==clock.painted){
    for(const screen of environmentScreens)if(screen.room===room)paintEnvironmentScreen(screen,clock.seconds);
    clock.painted=tick;
    sceneDirty=true;
  }
  for(const item of environmentParts){
    if(item.room!==room)continue;
    item.apply(clock.seconds);
    sceneDirty=true;
  }
}
let last=performance.now(),lastCaptureDraw=-Infinity;
function frame(now){
  const dt=Math.min(.05,(now-last)/1000);
  last=now;
  move.set(Number(keys.has('KeyD'))-Number(keys.has('KeyA'))+stickMotion.x,0,
    Number(keys.has('KeyS'))-Number(keys.has('KeyW'))+stickMotion.y);
  if(!overviewReturn&&!learning.isOpen()&&move.lengthSq()&&document.body.dataset.page==='hospital'&&!document.querySelector('dialog[open]')){
    move.clampLength(0,1).applyAxisAngle(verticalAxis,camera.rotation.y).multiplyScalar(2.3*dt);
    const {x,z}=camera.position;
    const blockX=Math.abs(move.x)>1e-8?movementBlocker(x+move.x,z):null;
    if(!blockX)camera.position.x+=move.x;
    const blockZ=Math.abs(move.z)>1e-8?movementBlocker(camera.position.x,z+move.z):null;
    if(!blockZ)camera.position.z+=move.z;
    lastMove.blocked=[...new Set([blockX,blockZ].filter(Boolean))];
    lastMove.direction=[move.x,move.z];
  }
  if(!overviewReturn&&doors&&document.body.dataset.page==='hospital'&&!learning.isOpen()){
    const state=doors.update(dt,camera.position);
    if(state.moved)sceneDirty=true;
    if(state.blocked)status(state.blocked+' · 有人位于门扇行程内，门扇已返回');
    const door=doors.nearest(camera.position)?.door;
    doorControl.hidden=!door;
    if(door){
      const data=doors.status(door.id),text='自动感应门 · '+data.label+' · '+data.mode;
      if(doorControl.textContent!==text){
        doorControl.textContent=text;
        doorControl.setAttribute('aria-label',text+'，按 E 辅助开门');
      }
    }
  }else doorControl.hidden=true;
  const {x,z}=camera.position;
  const room=departments.find(({bounds:[left,right,back,front]})=>x>=left&&x<right&&z>back&&z<front)
    ||(x<PLAN.left||x>PLAN.right||z<PLAN.rear||z>PLAN.front?outside:reception);
  if(!overviewReturn&&room!==activeRoom){
    activeRoom=room;
    if(!learning.isOpen())setHighlight(null);
    learning.renderRoom(room);
    refresh();
    instruction();
  }
  updateEnvironmentMotion(dt);
  if(!overviewReturn&&document.body.dataset.page==='hospital')wayfinding.update(now);
  for(const character of sceneCharacters.entries){
    if(character.room===activeRoom.id&&document.body.dataset.page==='hospital'&&!overviewReturn&&
       !learning.isOpen()&&!document.hidden&&!reducedMotion.matches){
      character.mixer.update(dt);
      sceneDirty=true;
    }
  }
  if(activeRoom===reception)guideFace?.update(dt);
  const receptionist=sceneCharacters.entries.find(c=>c.actor.userData.action==='reception-guide')?.actor;
  const near=Boolean(receptionist&&activeRoom===reception&&
    Math.hypot(x-receptionist.position.x,z-receptionist.position.z)<2.4&&document.body.dataset.page==='hospital');
  if(near&&!receptionistNearby&&!wayfinding.status().target)status('前台接待员 · 可点击咨询，或打开院内导览。');
  receptionistNearby=near;
  if(document.body.dataset.page!=='hospital'||learning.isOpen()){
    learning.animate(now);
    requestAnimationFrame(frame);
    return;
  }
  const w=Math.max(1,canvasHost.clientWidth),h=Math.max(1,canvasHost.clientHeight);
  if(canvas.width!==Math.floor(w*renderer.getPixelRatio())||canvas.height!==Math.floor(h*renderer.getPixelRatio())){
    renderer.setSize(w,h,false);
    sceneDirty=true;
    camera.aspect=w/h;
    camera.updateProjectionMatrix();
  }
  learning.animate(now);
  camera.updateMatrixWorld();
  const captureDue=remoteRender&&now-lastCaptureDraw>=1000/remoteRender.fps-2;
  const view=roaming.view(dt,!overviewReturn);
  const needsDraw=sceneDirty||!renderedPose.equals(view.matrixWorld)||roaming.visible();
  if(remoteRender?captureDue:needsDraw){
    updateVisibleEquipment();
    if(collisionOverlay){
      collisionMarker.box.min.set(x-.25,.02,z-.25);
      collisionMarker.box.max.set(x+.25,.14,z+.25);
      collisionArrow.position.set(x,.18,z);
      const [dx,dz]=lastMove.direction;
      const direction=new THREE.Vector3(dx,0,dz);
      collisionArrow.visible=direction.lengthSq()>0;
      if(collisionArrow.visible)collisionArrow.setDirection(direction.normalize());
      collisionOverlay.textContent=`${activeRoom.label} x=${x.toFixed(2)} z=${z.toFixed(2)} | 阻挡 ${lastMove.blocked.join(', ')||'—'}`;
    }
    const [mapX,mapY]=mapScale(camera.position.x,camera.position.z);
    minimapMarker.style.left=Math.min(100,Math.max(0,mapX))+'%';
    minimapMarker.style.top=Math.min(100,Math.max(0,mapY))+'%';
    minimapMarker.hidden=mapX<0||mapX>100||mapY<0||mapY>100;
    renderer.render(scene,view);
    lastCaptureDraw=now;

    renderedPose.copy(view.matrixWorld);
    sceneDirty=false;
  }
  requestAnimationFrame(frame);
}
refresh();
requestAnimationFrame(frame);

// The exporter reuses these exact project textures in several independent GLBs.
const sharedFinishTextures=new Map();
function reuseFinishTextures(model){
  model.traverse(node=>{
    if(!node.isMesh||Array.isArray(node.material))return;
    for(const field of ['map','normalMap','roughnessMap','metalnessMap']){
      const texture=node.material[field];
      if(!texture?.name.startsWith('brushed_'))continue;
      const key=[texture.name,texture.colorSpace,texture.wrapS,texture.wrapT,texture.channel].join('/');
      const existing=sharedFinishTextures.get(key);
      if(existing&&existing!==texture){
        node.material[field]=existing;
        texture.dispose();
      }else sharedFinishTextures.set(key,texture);
    }
  });
}
try {
  // 直接进入图谱、教学管理或帮助时，避免全院大模型占用首屏带宽。
  if(!remoteRender&&['#study','#teaching','#help','#login','#assistant','#training','#anatomy-hub'].includes(location.hash)){
    await new Promise(resolve=>{
      function onPage({detail}){
        if(detail!=='hospital'&&detail!=='home')return;
        window.removeEventListener('hospital-page-change',onPage);
        resolve();
      }
      window.addEventListener('hospital-page-change',onPage);
    });
  }
  status('正在加载医院建筑及称重设备…');
  const [model,architecture,mode]=await Promise.all([
    loader.loadAsync(useLocal?variant.file:manifest.maya_hospital.scale),
    loader.loadAsync(manifest.maya_hospital.file,event=>{
      const amount=event.lengthComputable?Math.floor(event.loaded/event.total*100)+'%':(event.loaded/1048576).toFixed(1)+' MB';
      status('正在加载医院建筑 · '+amount);
    }),
    fetch('/api/mode').then(response=>{
      if(!response.ok)throw Error('读取演练模式失败');
      return response.json();
    })
  ]);
  doors=installMayaHospital(scene,architecture,{walls,solids,roofBatches});
  initializeEnvironmentDisplays(doors.environmentAssets);
  const refined=new Map();
  let loadedModels=0;
  const models=Object.entries(manifest.device_models||{});
  for(let offset=0;offset<models.length;offset+=6)await Promise.all(models.slice(offset,offset+6).map(async ([asset,definition])=>{
    try{
      if(!definition.maya_glb)throw Error('资产未登记');
      const imported=(await loader.loadAsync(definition.maya_glb)).scene;
      reuseFinishTextures(imported);
      refined.set(asset,imported);
    }catch(error){
      throw Error('设备模型未载入 · '+deviceName(asset),{cause:error});
    }
    finally{status('正在加载设备模型 · '+(++loadedModels)+' / '+models.length);}
  }));
  for(const room of rooms){
    if(room.scale_instance)addScale(room,model.scene);
    for(const placement of room.devices){
      if(placement.asset==='A06')continue;
      const yaw=placement.yaw??(room.id==='reception'&&['A02','A03'].includes(placement.asset)?Math.PI:0);
      const baseModel=refined.get(placement.asset);
      if(!baseModel)throw Error('缺少设备母件 · '+deviceName(placement.asset));
      const equipment=baseModel.clone(true);
      equipment.name=placement.id;
      equipment.position.set(...placement.position);
      equipment.rotation.y=yaw;
      equipment.userData.roomId=room.id;
      equipment.userData.placement=placement;
      scene.add(equipment);
      roomEquipment.push(equipment);
      const bounds=placement.position[1]<.05?collider(equipment):new THREE.Box3().setFromObject(equipment);
      equipmentBounds.set(equipment,bounds);
      configureEquipmentEnvironment(equipment,placement.asset,room.id);
      if(placement.position[1]<.05)addContact(bounds,room.id);
    }
  }
  status('正在加载医护人员和动物模型…');
  sceneCharacters=await loadSceneCharacters({loader,scene,placements:manifest.scene_characters});
  loader.loadAsync('/assets/maya/care-worker.glb').then(({scene:model,animations})=>roaming.attach(model,animations))
    .catch(error=>{$('roaming-view').textContent='第三人称角色加载失败'; console.error(error);});
  const guide=sceneCharacters.entries.find(entry=>entry.actor.userData.action==='reception-guide')?.actor;
  if(guide)guideFace=attachGuideFace(guide,$('walk-welcome-audio'),'/assets/teaching/hospital-welcome.wav',()=>{sceneDirty=true;});
  if(inspectCollisions)installCollisionOverlay();
  learning.renderRoom(activeRoom);
  platform=mode.platform===true;
  writable=mode.writable;
  volatile=mode.volatile;
  ready=true;
  $('hospital-overview').disabled=false;
  $('hospital-cutaway').disabled=false;
  sceneDirty=true;
  $('open-modules').disabled=false;
  if(pendingPortalAction){
    openPortalTarget(pendingPortalAction);
    pendingPortalAction=null;
  }
  refresh();
  instruction();
}catch(error){status(error.message);console.error(error);}

if(remoteRender){
  window.__smartEduRemoteHospital={
    devices:()=>activeRoom?.devices?.map(device=>({id:device.id,label:deviceName(device.asset)}))||[],
    open(id){
      const device=activeRoom?.devices?.find(item=>item.id===id);
      if(!ready||!device||overviewReturn||document.body.dataset.page!=='hospital'||learning.isOpen())return false;
      learning.openDevice(activeRoom,device);
      return learning.isOpen();
    },
  };
}

// Read-only positions for ray-picking and navigation checks.
window.trainingDiagnostics=()=>{
  const run=training.get(activeRoom.id);
  return {ready,writable,variant:variant.id,room:activeRoom.id,position:camera.position.toArray(),wayfinding:wayfinding.status(),
    characters:sceneCharacters.entries.map(({actor,action})=>({id:actor.name,visible:actor.visible,phase:action.time})),
    characterLoadErrors:sceneCharacters.skipped,guideFace:guideFace?.diagnostics()||null,roaming:roaming.state(),
    movement:{...lastMove,atPosition:movementBlocker(camera.position.x,camera.position.z)},
    ...(inspectCollisions&&{roomClearance:rooms.map(({id,navigation_position,view_position})=>({
      id,navigation:movementBlocker(navigation_position[0],navigation_position[2]),
      view:view_position?movementBlocker(view_position[0],view_position[2]):null
    }))}),
    state:run?.row?.state||null,instance:activeRoom.scale_instance?.id||null,picked:run?.part||null,
    workbench:learning.diagnostics(),
    camera:[camera.rotation.x,camera.rotation.y,camera.fov],
    drawCalls:renderer.info.render.calls,triangles:renderer.info.render.triangles,
    doorState:doors?.state(),
    environment:{paused:environmentMotionPaused||reducedMotion.matches,
      seconds:environmentClocks.get(activeRoom.id)?.seconds||0,
      screens:environmentScreens.filter(screen=>screen.room===activeRoom.id).length},
    gpuMemory:{...renderer.info.memory},
    hotspots:(activeRoom.parts||[]).map(mesh=>{
      const point=new THREE.Box3().setFromObject(mesh).getCenter(new THREE.Vector3()).project(camera);
      const rect=canvas.getBoundingClientRect();
      return {name:mesh.name,x:rect.left+(point.x+1)*rect.width/2,y:rect.top+(1-point.y)*rect.height/2};
    })};
};
