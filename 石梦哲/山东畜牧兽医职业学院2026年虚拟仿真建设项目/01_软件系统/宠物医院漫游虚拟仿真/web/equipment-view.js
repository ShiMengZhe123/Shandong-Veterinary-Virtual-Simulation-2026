import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';

const partNames={scale_platform:'秤台',scale_zero:'归零键',scale_body:'秤身',scale_display:'显示屏'};
export function meshPart(node){
  return node.userData.part||partNames[node.name]||null;
}

export function createEquipmentView(host, onSelection) {
  const scene=new THREE.Scene();
  scene.background=new THREE.Color('#d3dbdf');
  scene.fog=new THREE.FogExp2('#d3dbdf',.091);
  scene.add(new THREE.HemisphereLight('#ffffff','#7e8796',1.25));
  const key=new THREE.DirectionalLight('#fff9ef',2.5);
  key.position.set(3,5,4);
  scene.add(key);
  const fill=new THREE.DirectionalLight('#e0edff',.95);
  fill.position.set(-4,2,-3);
  scene.add(fill);
  const floor=new THREE.Mesh(new THREE.PlaneGeometry(34,34),
    new THREE.MeshStandardMaterial({color:'#bfcad0',roughness:.92}));
  floor.rotation.x=-Math.PI/2;
  floor.position.y=-.012;
  scene.add(floor);
  const grid=new THREE.GridHelper(10,20,'#79949a','#9cabb1');
  grid.position.y=-.009;
  grid.material.transparent=true;
  grid.material.opacity=.46;
  grid.material.depthWrite=false;
  grid.visible=false;
  scene.add(grid);
  const gridButton=document.getElementById('lesson-grid');
  gridButton.onclick=()=>{
    grid.visible=!grid.visible;
    gridButton.setAttribute('aria-pressed',String(grid.visible));
    gridButton.textContent=grid.visible?'隐藏网格':'观察网格';
    render();
  };
  const shadowMap=document.createElement('canvas');
  shadowMap.width=shadowMap.height=64;
  const shadowCtx=shadowMap.getContext('2d');
  const gradient=shadowCtx.createRadialGradient(32,32,7,32,32,32);
  gradient.addColorStop(0,'rgba(35,52,67,.31)');
  gradient.addColorStop(1,'rgba(35,52,67,0)');
  shadowCtx.fillStyle=gradient;
  shadowCtx.fillRect(0,0,64,64);
  const shadow=new THREE.Mesh(new THREE.PlaneGeometry(),
    new THREE.MeshBasicMaterial({map:new THREE.CanvasTexture(shadowMap),transparent:true,depthWrite:false}));
  shadow.rotation.x=-Math.PI/2;
  shadow.position.y=-.01;
  scene.add(shadow);
  const camera=new THREE.PerspectiveCamera(38,1,.005,80);
  const remoteRender=window.__smartEduRemoteProfile;
  const renderer=new THREE.WebGLRenderer({antialias:!remoteRender,preserveDrawingBuffer:Boolean(remoteRender)});
  renderer.toneMapping=THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure=1.08;
  const fullscreen=document.getElementById('lesson-fullscreen');
  fullscreen.onclick=async()=>{
    try{
      if(document.fullscreenElement)await document.exitFullscreen();
      else await host.requestFullscreen();
    }catch{
      canvas.focus();
    }
  };
  renderer.setPixelRatio(Math.min(window.devicePixelRatio,1.5));
  const canvas=renderer.domElement;
  canvas.setAttribute('aria-label','三维设备。可拖动、缩放或点选部件。');
  host.append(canvas);
  const controls=new OrbitControls(camera,canvas);
  controls.maxPolarAngle=Math.PI*.49;
  controls.minPolarAngle=.14;
  controls.enablePan=false;
  controls.enableDamping=false;

  const ray=new THREE.Raycaster();
  const pointer=new THREE.Vector2();
  const helper=new THREE.Box3Helper(new THREE.Box3(),'#1774a4');
  helper.visible=false;
  scene.add(helper);
  const parts=new Map();
  let model=null, selected=null, isolated=false, down=null;
  const initialVisibility=new WeakMap();
  let pendingFrame=0;
  let renderWidth=0,renderHeight=0;

  function render(){
    if(pendingFrame)return;
    pendingFrame=requestAnimationFrame(()=>{
      pendingFrame=0;
      const {clientWidth:width,clientHeight:height}=host;
      if(!width||!height||!model)return;
      if(width!==renderWidth||height!==renderHeight){
        renderWidth=width;
        renderHeight=height;
        camera.aspect=width/height;
        camera.updateProjectionMatrix();
        renderer.setSize(width,height,false);
      }
      refreshHighlight();
      renderer.render(scene,camera);
    });
  }
  controls.addEventListener('change',render);
  new ResizeObserver(render).observe(host);

  function frame(bounds){
    if(bounds.isEmpty())return;
    const center=bounds.getCenter(new THREE.Vector3());
    const size=bounds.getSize(new THREE.Vector3()).length();
    const aspect=Math.min(1,host.clientWidth/Math.max(1,host.clientHeight));
    const distance=size/(2*Math.tan(THREE.MathUtils.degToRad(camera.fov/2))*Math.max(.42,aspect))*1.2;
    controls.target.copy(center);
    camera.position.copy(center).addScaledVector(new THREE.Vector3(.68,.46,1).normalize(),distance);
    controls.minDistance=Math.max(.02,size*.19);
    controls.maxDistance=Math.max(distance*4,.7);
    controls.update();
    render();
  }

  function refreshHighlight(){
    helper.visible=false;
    if(!selected)return;
    helper.box.makeEmpty();
    for(const mesh of parts.get(selected)){
      if(mesh.visible)helper.box.expandByObject(mesh,true);
    }
    helper.visible=!helper.box.isEmpty();
  }

  function clear(){
    if(model)scene.remove(model);
    if(document.fullscreenElement===host)void document.exitFullscreen().catch(()=>{});
    model=null;selected=null;isolated=false;
    parts.clear();
    helper.visible=false;
    if(pendingFrame){cancelAnimationFrame(pendingFrame);pendingFrame=0;}
    renderer.renderLists.dispose();
    renderer.clear();
  }

  function load(object){
    clear();
    if(!object)return null;
    model=object.clone(true);
    model.position.set(0,0,0);
    model.rotation.set(0,0,0);
    scene.add(model);
    model.traverse(node=>{
      if(!node.isMesh)return;
      initialVisibility.set(node,node.visible);
      const label=meshPart(node);
      if(!label)return;
      if(!parts.has(label))parts.set(label,[]);
      parts.get(label).push(node);
    });
    const bounds=new THREE.Box3().setFromObject(model,true);
    const center=bounds.getCenter(new THREE.Vector3());
    const size=bounds.getSize(new THREE.Vector3());
    floor.position.y=bounds.min.y-.012;
    shadow.scale.set(size.x*1.52,size.z*1.52,1);
    shadow.position.set(center.x,bounds.min.y-.009,center.z);
    frame(bounds);
    return model;
  }

  function select(part){
    selected=parts.has(part)?part:null;
    setIsolation(isolated&&Boolean(selected));
  }

  function setIsolation(active){
    isolated=active&&Boolean(selected);
    const visible=new Set(parts.get(selected)||[]);
    model?.traverse(node=>{
      if(node.isMesh)node.visible=initialVisibility.get(node)&&(!isolated||visible.has(node));
    });
    render();
  }

  function focus(){
    const bounds=new THREE.Box3();
    for(const mesh of parts.get(selected)||[])bounds.expandByObject(mesh,true);
    frame(bounds);
  }

  function reset(){
    setIsolation(false);
    if(model)frame(new THREE.Box3().setFromObject(model,true));
  }

  canvas.addEventListener('pointerdown',event=>{
    if(event.isPrimary)down={x:event.clientX,y:event.clientY,id:event.pointerId};
    else down=null;
  });
  canvas.addEventListener('pointercancel',()=>{down=null;});
  canvas.addEventListener('pointerup',event=>{
    if(!down||down.id!==event.pointerId)return;
    const distance=Math.hypot(event.clientX-down.x,event.clientY-down.y);
    down=null;
    if(distance>5||!model)return;
    const bounds=canvas.getBoundingClientRect();
    pointer.set((event.clientX-bounds.left)/bounds.width*2-1,1-(event.clientY-bounds.top)/bounds.height*2);
    ray.setFromCamera(pointer,camera);
    const hit=ray.intersectObject(model,true).find(item=>item.object.visible);
    if(hit)onSelection(meshPart(hit.object));
  });

  function diagnostics(){
    if(!model)return null;
    const nodes={};
    const projected={};
    const objectBounds={};
    const bounds=canvas.getBoundingClientRect();
    model.traverse(node=>{
      if(!node.isMesh)return;
      nodes[node.name]=node.position.toArray();
      const box=new THREE.Box3().setFromObject(node,true);
      objectBounds[node.name]=[box.min.toArray(),box.max.toArray()];
      const point=box.getCenter(new THREE.Vector3()).project(camera);
      projected[node.name]=[bounds.left+(point.x+1)*bounds.width/2,bounds.top+(1-point.y)*bounds.height/2];
    });
    return {selected,isolated,nodes,projected,objectBounds,camera:camera.position.toArray(),width:canvas.clientWidth,height:canvas.clientHeight,
      gpuMemory:{...renderer.info.memory},gridVisible:grid.visible,highlighted:helper.visible,visibleParts:[...parts].filter(([,meshes])=>meshes.some(mesh=>mesh.visible)).map(([label])=>label)};
  }

  return {load,clear,select,setIsolation,focus,reset,render,diagnostics};
}
