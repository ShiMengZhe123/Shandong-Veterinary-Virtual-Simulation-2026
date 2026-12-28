import * as THREE from 'three';
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {displayError} from './display-names.js';

export function createAnatomy(manifest, keys) {
  const el=id=>document.getElementById(id);
  const dialog=el('anatomy');
  const stage=el('anatomy-viewport');
  const catalog=el('anatomy-parts');
  const media=el('anatomy-media'),video=el('anatomy-video');
  const layerSelect=el('anatomy-layers');
  const query=el('anatomy-search');
  const isolate=el('anatomy-isolate');
  const opacity=el('anatomy-opacity');
  const explode=el('anatomy-explode');
  const toggle=el('anatomy-toggle');
  const task=el('anatomy-task'),confirm=el('anatomy-confirm');
  let targetPart=null, assessment=null;
  const hiddenParts=new Set();
  const status=el('anatomy-status');
  const scope=el('anatomy-layer-scope');
  const zoomIn=el('anatomy-zoom-in'),zoomOut=el('anatomy-zoom-out'),resetView=el('anatomy-reset');
  const restore=el('anatomy-restore'), empty=el('anatomy-empty'),description=el('anatomy-part-description');
  const modelControls=[query,opacity,zoomIn,zoomOut,resetView,restore];
  const loader=new GLTFLoader();
  const ray=new THREE.Raycaster();
  const pointer=new THREE.Vector2();
  let scene,camera,renderer,root,helper,home;
  let parts=[],selected=null,drag=null,version=0;
  let viewedRoom,loadedLayer=null,loadedAt=0;
  function recordView(){
    if(!loadedLayer)return;
    const seconds=Math.min(14400,Math.round((performance.now()-loadedAt)/1000));
    if(seconds>0)window.dispatchEvent(new CustomEvent('hospital-learning',{detail:{kind:'anatomy',
      target:viewedRoom+'/'+loadedLayer,seconds,event_id:crypto.randomUUID()}}));
    loadedLayer=null;
  }

  function release(model) {
    const materials=new Set(), geometries=new Set(), textures=new Set();
    model?.traverse(node=>{
      if(!node.isMesh)return;
      geometries.add(node.geometry);
      for(const material of Array.isArray(node.material)?node.material:[node.material]){
        materials.add(material);
        for(const value of Object.values(material))if(value?.isTexture)textures.add(value);
      }
    });
    for(const geometry of geometries)geometry.dispose();
    for(const texture of textures)texture.dispose();
    for(const material of materials)material.dispose();
  }

  function clearLayer() {
    media.hidden=true;
    media.open=false;
    if(video.hasAttribute('src')){
      video.pause();
      video.removeAttribute('src');
      video.load();
    }
    recordView();
    if(root){
      scene.remove(root);
      release(root);
    }
    root=null;
    parts=[];
    selected=null;
    targetPart=null;
    task.hidden=true;
    confirm.disabled=true;
    hiddenParts.clear();
    toggle.disabled=true;
    opacity.value=100;
    explode.value=0;
    explode.disabled=true;
    modelControls.forEach(control=>{control.disabled=true;});
    catalog.replaceChildren();
    description.textContent='';
    isolate.checked=false;
    isolate.disabled=true;
    if(helper)helper.visible=false;
  }

  function draw() {
    if(!renderer||stage.hidden)return;
    const {clientWidth:w,clientHeight:h}=stage;
    if(!w||!h)return;
    camera.aspect=w/h;
    camera.updateProjectionMatrix();
    renderer.setSize(w,h,false);
    renderer.render(scene,camera);
  }

  function zoom(multiplier){
    if(!root||!home)return;
    const distance=THREE.MathUtils.clamp(camera.position.length()*multiplier,home.length()*.26,home.length()*3);
    camera.position.setLength(distance);
    draw();
  }
  function reset() {
    if(!root||!home)return;
    const center=new THREE.Vector3();
    root.rotation.set(0,0,0);
    root.position.set(0,0,0);
    camera.position.copy(home);
    camera.lookAt(center);
    explode.value=0;
    applyExplodedView();
  }

  function applyExplodedView(){
    const fraction=Number(explode.value)/100;
    for(const part of parts){
      if(part.offset)part.node.position.copy(part.origin).addScaledVector(part.offset,fraction);
    }
    applySelection();
  }

  function applySelection() {
    for(const part of parts)part.node.visible=!hiddenParts.has(part)&&(!isolate.checked||part===selected);
    helper.visible=Boolean(selected?.node.visible);
    if(selected)helper.box.setFromObject(selected.node);
    draw();
  }

  function select(part) {
    selected=part;
    isolate.disabled=!part;
    toggle.disabled=!part;
    toggle.textContent=hiddenParts.has(part)?'显示所选':'隐藏所选';
    if(!part)isolate.checked=false;
    status.textContent=part?part.label:'请选择解剖结构';
    description.textContent=part?(part.description||'已定位该结构。详细教学说明待专业审校。'):'';
    confirm.disabled=!part||hiddenParts.has(part)||(!targetPart&&!assessment);
    fillParts();
    applySelection();
  }

  function fillParts() {
    const term=query.value.trim().toLowerCase();
    catalog.replaceChildren();
    for(const part of parts.filter(part=>part.label.toLowerCase().includes(term))){
      const button=document.createElement('button');
      button.type='button';
      button.textContent=part.label;
      button.setAttribute('aria-pressed',String(part===selected));
      button.onclick=()=>select(part);
      catalog.append(button);
    }
    if(!catalog.children.length&&parts.length)catalog.textContent='没有匹配的结构';
  }

  function init() {
    if(renderer)return;
    scene=new THREE.Scene();
    scene.background=new THREE.Color(0xdde9e4);
    camera=new THREE.PerspectiveCamera(45,1,.01,100);
    scene.add(new THREE.HemisphereLight(0xffffff,0x8f9c9a,2));
    const fill=new THREE.DirectionalLight(0xffffff,2);
    fill.position.set(4,6,3);
    scene.add(fill);
    helper=new THREE.Box3Helper(new THREE.Box3(),0x237f62);
    helper.visible=false;
    scene.add(helper);
    renderer=new THREE.WebGLRenderer({antialias:true});
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));
    stage.append(renderer.domElement);
    const canvas=renderer.domElement;
    new ResizeObserver(draw).observe(stage);
    canvas.onpointerdown=e=>{
      if(!root)return;
      canvas.setPointerCapture(e.pointerId);
      drag={x:e.clientX,y:e.clientY,distance:0,pan:e.shiftKey||e.button===2};
    };
    canvas.oncontextmenu=e=>e.preventDefault();
    canvas.onpointermove=e=>{
      if(!drag)return;
      const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
      drag.distance+=Math.hypot(dx,dy);
      drag.x=e.clientX;
      drag.y=e.clientY;
      if(drag.distance<4)return;
      if(drag.pan){
        root.position.x+=dx*home.length()*.0019;
        root.position.y-=dy*home.length()*.0019;
      }else{
        root.rotation.y+=dx*.009;
        root.rotation.x+=dy*.009;
      }
      applySelection();
    };
    canvas.onpointercancel=()=>{drag=null;};
    canvas.onpointerup=e=>{
      const click=drag&&drag.distance<4;
      drag=null;
      if(!click||!root)return;
      const rect=canvas.getBoundingClientRect();
      pointer.set((e.clientX-rect.left)/rect.width*2-1,-(e.clientY-rect.top)/rect.height*2+1);
      ray.setFromCamera(pointer,camera);
      const visible=parts.filter(part=>part.node.visible).map(part=>part.node);
      let node=ray.intersectObjects(visible,true)[0]?.object;
      while(node&&node!==root){
        const part=parts.find(item=>item.node===node);
        if(part){select(part);return;}
        node=node.parent;
      }
    };
    canvas.addEventListener('wheel',e=>{
      if(!root)return;
      e.preventDefault();
      zoom(Math.exp(e.deltaY*.001));
    },{passive:false});
  }

  async function loadLayer(layer) {
    const request=++version;
    clearLayer();
    stage.hidden=true;
    empty.hidden=false;
    query.value='';
    el('anatomy-provenance').textContent='';
    scope.textContent='';
    empty.textContent='当前层没有可观察的模型。';
    if(!layer?.file){
      status.textContent=(layer?.label||'本层')+'模型待接入。';
      scope.textContent='需要有交付授权的模型以及兽医专业审校。';
      return;
    }
    if(!/^\/assets\/[\w/-]+\.glb$/i.test(layer.file)){
      status.textContent='模型资源路径无效。';
      stage.hidden=true;
      return;
    }
    let model;
    status.textContent='正在加载模型';
    empty.textContent='正在读取三维模型…';
    try{
      init();
      model=(await loader.loadAsync(layer.file)).scene;
      if(request!==version){release(model);return;}
      const named=new Map();
      const ambiguous=new Set();
      model.traverse(node=>{
        if(!node.name)return;
        if(named.has(node.name))ambiguous.add(node.name);
        named.set(node.name,node);
      });
      parts=(layer.parts||[]).map(({node,label,description})=>{
        const key=named.has(node)?node:THREE.PropertyBinding.sanitizeNodeName(node);
        const object=named.get(key);
        if(!object||ambiguous.has(key)||!label)throw Error('模型结构缺失、重名或未配置中文名称。');
        return {node:object,label,description};
      });
      const envelope=new THREE.Box3().setFromObject(model);
      if(envelope.isEmpty())throw Error('模型缺少可见几何。');
      const framing=layer.framing?.length===2?new THREE.Box3(
        new THREE.Vector3(...layer.framing[0]),new THREE.Vector3(...layer.framing[1])):envelope;
      const center=framing.getCenter(new THREE.Vector3());
      const scale=Math.max(...framing.getSize(new THREE.Vector3()).toArray());
      const nodes=new Set(parts.map(part=>part.node));
      for(const part of parts){
        // Moving an ancestor already moves its descendants.
        let parent=part.node.parent;
        while(parent&&!nodes.has(parent))parent=parent.parent;
        if(parent||!part.node.parent)continue;
        const focus=new THREE.Box3().setFromObject(part.node).getCenter(new THREE.Vector3());
        const direction=focus.clone().sub(center);
        if(direction.lengthSq()===0)continue;
        part.origin=part.node.position.clone();
        const expanded=focus.clone().add(direction.normalize().multiplyScalar(scale*.28));
        part.offset=part.node.parent.worldToLocal(expanded).sub(part.node.parent.worldToLocal(focus));
      }
      home=new THREE.Vector3(0,scale*.34,scale*1.85);
      root=new THREE.Group();
      model.position.sub(center);
      root.add(model);
      scene.add(root);
      stage.hidden=false;
      empty.hidden=true;
      modelControls.forEach(control=>{control.disabled=false;});
      explode.disabled=parts.filter(part=>part.offset).length<2;
      if(!assessment&&/^\/assets\/teaching\/[\w-]+\.webm$/.test(layer.video||'')){
        video.src=layer.video;
        media.hidden=false;
      }
      loadedLayer=layer.id;
      loadedAt=performance.now();
      if(parts.length&&assessment){
        task.hidden=false;
        el('anatomy-task-target').textContent=assessment.assessmentLabel;
      }else if(parts.length){
        targetPart=parts[0];
        task.hidden=false;
        el('anatomy-task-target').textContent='结构认知 · 找到「'+targetPart.label+'」';
      }
      status.textContent=parts.length?'点击模型或在列表中选择部位。':'本层具名结构待配置。';
      scope.textContent=layer.scope||(layer.reviewed?'':'待兽医专业审核。');
      el('anatomy-provenance').textContent=[layer.author,layer.license,layer.source].filter(Boolean).join(' · ');
      reset();
      fillParts();
    }catch(error){
      if(request===version){
        if(!root&&model)release(model);
        clearLayer();
        stage.hidden=true;
        status.textContent='模型加载失败。'+displayError(error);
        empty.textContent='模型无法显示。';
      }
    }
  }

  dialog.addEventListener('close',()=>{
    version++;
    drag=null;
    clearLayer();
    stage.hidden=true;
    el('anatomy-provenance').textContent='';
  });
  confirm.onclick=()=>{
    if(!selected||hiddenParts.has(selected))return;
    if(assessment&&selected&&loadedLayer){
      confirm.disabled=true;
      window.dispatchEvent(new CustomEvent('hospital-part',{cancelable:true,
        detail:{target:viewedRoom+'/'+loadedLayer,part:selected.label}}));
      return;
    }
    if(!targetPart||!selected)return;
    if(selected!==targetPart){status.textContent='当前选择与目标结构不同。';return;}
    const seconds=Math.min(14400,Math.round((performance.now()-loadedAt)/1000));
    window.dispatchEvent(new CustomEvent('hospital-learning',{detail:{kind:'anatomy-task',
      target:viewedRoom+'/'+loadedLayer,seconds,event_id:crypto.randomUUID()}}));
    targetPart=null;
    confirm.disabled=true;
    el('anatomy-task-target').textContent='本层结构认知任务已完成。';
  };
  window.addEventListener('hospital-anatomy-feedback',event=>{
    if(!assessment||!dialog.open)return;
    const result=event.detail;
    if(result.finished){dialog.close();return;}
    confirm.disabled=!selected;
    status.textContent=result.error||(result.correct?'结构选对了。':'结构不符，已记录错步。');
    if(result.hint)el('anatomy-task-target').textContent='下一步 · '+result.hint;
    else if(result.step!==undefined)el('anatomy-task-target').textContent='第 '+(result.step+1)+' / '+result.total+' 步';
  });
  query.oninput=fillParts;
  toggle.onclick=()=>{
    if(!selected)return;
    if(hiddenParts.has(selected))hiddenParts.delete(selected);
    else hiddenParts.add(selected);
    select(selected);
  };
  opacity.oninput=()=>{
    const alpha=Number(opacity.value)/100;
    root?.traverse(node=>{
      if(!node.isMesh)return;
      for(const material of Array.isArray(node.material)?node.material:[node.material]){
        if(material.userData.originalAlpha===undefined){
          material.userData.originalAlpha=material.opacity;
          material.userData.originalTransparent=material.transparent;
          material.userData.originalDepthWrite=material.depthWrite;
        }
        material.opacity=alpha*material.userData.originalAlpha;
        material.transparent=alpha<1||material.userData.originalTransparent;
        material.depthWrite=alpha===1&&material.userData.originalDepthWrite;
        material.needsUpdate=true;
      }
    });
    draw();
  };
  isolate.onchange=applySelection;
  explode.oninput=applyExplodedView;
  restore.onclick=()=>{
    hiddenParts.clear();
    isolate.checked=false;
    select(selected);
  };
  resetView.onclick=reset;
  zoomIn.onclick=()=>zoom(.8);
  zoomOut.onclick=()=>zoom(1.25);
  window.addEventListener('resize',draw);

  return function open(roomId, title, options={}) {
    const layers=manifest.anatomy[roomId];
    if(!layers?.length)return;
    clearLayer();
    viewedRoom=roomId;
    assessment=options.assessment?options:null;
    keys.clear();
    el('anatomy-title').textContent=title;
    query.value='';
    layerSelect.replaceChildren();
    const complete=document.createElement('optgroup');
    complete.label='全身解剖层级';
    const regional=document.createElement('optgroup');
    regional.label='局部神经解剖资源';
    for(const layer of layers){
      const option=document.createElement('option');
      option.value=layer.id;
      option.textContent=layer.label+(layer.file?'':' · 待接入');
      (layer.regional?regional:complete).append(option);
    }
    layerSelect.append(complete,regional);
    layerSelect.onchange=()=>loadLayer(layers.find(layer=>layer.id===layerSelect.value));
    const current=layers.find(layer=>layer.id===options.layer)||layers.find(layer=>layer.file&&!layer.regional)||layers[0];
    layerSelect.value=current.id;
    layerSelect.disabled=Boolean(assessment);
    if(!dialog.open)dialog.showModal();
    loadLayer(current);
  };
}
