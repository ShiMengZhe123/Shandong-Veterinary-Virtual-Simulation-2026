import * as THREE from 'three';
import {createEquipmentView,meshPart} from './equipment-view.js';
import {createDeviceOperation} from './device-operation.js';
import {displayTerm} from './display-names.js';
import {displayError} from './display-names.js';

const descriptions={
  A04:'在前台查看叫号器的位置和显示区。',
  A06:'辨认秤台、显示屏与归零键。模拟称重使用独立训练记录。',
  A13:'辨认台面、支撑底座和台缘。观察台面和周围通道的布置。',
  A19:'观察承托台面、底盘和附件轨的相对位置。',
  A20:'观察灯头、悬臂和调节手柄。',
  A21:'观察显示器、控制面板和管线。此处仅用于设备认知。',
  A23:'观察分层存放区、柜侧板和台面的布置。',
  A25:'定位机身、视盖、转子可视区和显示区域。',
  A28:'辨认目镜、物镜、载物台、调焦旋钮和底座。',
  A30:'辨认机架、球管外壳、悬臂、探测器托板及检查台。',
  A31:'观察环形机架、检查床板和滑轨。',
  A32:'观察机架孔口、床板和滑轨。',
  A34:'识别护理站的工作台面、显示区和记录区。',
  A39:'观察洗护槽、背挡板、水嘴和底部柜体。'
};

const stepsByModule={
  clinics:{
    A13:['辨认诊断台的台面和支撑部分','检查台边的活动空间'],
    A06:['找到秤台、显示屏和归零键','使用称重面板完成模拟任务']
  },
  surgery:{
    A19:['辨认承托台面、底盘和附件轨','查看床板部件动画'],
    A20:['辨认灯头、悬臂和手柄','查看灯头位置示意'],
    A21:['辨认屏幕、控制面板和管线','确认设备操作由教师另行示教'],
    A22:['辨认显示区域、移动立柱和脚轮','区分监护显示区与控制区']
  },
  imaging:{
    A30:['辨认球管外壳、探测器托板和检查台','查看托板位置示意'],
    A31:['辨认环形机架与检查床','查看床板沿滑轨移动'],
    A32:['辨认机架孔口与床体滑轨','查看床板沿滑轨移动'],
    A33:['辨认显示器、镜体手柄及软管','区分图像显示端与镜体部分']
  },
  ward:{
    A34:['辨认记录区、台面和显示器','查看护理站与监测设备的摆放关系'],
    A35:['辨认显示区、连接线和移动支架','区分记录区与设备放置区']
  }
};

export function createLearning({manifest,onNavigate,openAnatomy,keys,scene,scale}) {
  const el=id=>document.getElementById(id);
  const panel=el('lesson');
  let view,operation,currentRoom,currentAsset,currentTarget,scaleActive=false,isolated=false,operationBuilt=false;
  let assessment=null;
  let previousFocus;
  const roomDevices=el('room-devices');
  const allModules=el('module-list');
  let runningPreview=null;
  let currentObject=null;
  let moduleId=null;
  const progress=new Map();
  const savedProgress=new Map();
  let progressOwner=null;
  const placements=new Map(manifest.rooms.flatMap(room=>room.devices.map(item=>[item.id,item])));
  const deviceName=asset=>displayTerm('hospitalDevice',asset,manifest.device_names[asset]||'设备名称待完善');
  let currentSteps=[];
  let courseParts=[];
  let selectedPart=null;
  let started=0;
  let lessonKey=null;
  let sequences=[];
  const namedSequences=el("lesson-animations");
  let videoAsset=null,videoViewed=0,videoStarted=null,videoNote=null;
  const video=el('lesson-video');
  window.addEventListener('hospital-account-change',event=>{
    const owner=event.detail.user?.id??null;
    if(owner===progressOwner)return;
    closeLesson(false,false);
    progressOwner=owner;
    progress.clear();
    savedProgress.clear();
    if(moduleId)renderModules();
  });
  window.addEventListener('hospital-progress',event=>{
    const {userId,events=[]}=event.detail||{};
    if(!userId||userId!==progressOwner)return;
    for(const item of events){
      const target=placements.get(item.target);
      const previous=savedProgress.get(item.target);
      const priority={'device':0,'device-practice':1,'device-operation':2};
      if(!target||!Object.hasOwn(priority,item.kind))continue;
      if(previous&&priority[previous.kind]>priority[item.kind])continue;
      savedProgress.set(item.target,{
        elapsed:item.seconds,kind:item.kind,
        summary:deviceName(target.asset)+' · '+({'device':'设备认知','device-practice':'部件实训','device-operation':'设备操作'})[item.kind]
      });
    }
    if(lessonKey){
      const target=lessonKey.split('/')[1];
      const saved=savedProgress.get(target);
      const record=progress.get(lessonKey);
      if(saved&&record&&!record.restarted&&acceptsCompletion(saved)){
        record.next=currentSteps.length;
        record.elapsed=saved.elapsed;
        record.summary=saved.summary;
        record.kind=saved.kind;
        record.saveState='saved';
        renderSteps(record);
      }
    }
    if(moduleId)renderModules();
  });
  const endInterval=()=>{
    if(videoStarted===null)return;
    videoViewed+=performance.now()-videoStarted;
    videoStarted=null;
  };
  video.addEventListener('playing',()=>{videoStarted??=performance.now();});
  for(const event of ['pause','waiting','ended','seeking'])video.addEventListener(event,endInterval);
  video.addEventListener('seeked',()=>{if(!video.paused&&!video.seeking)videoStarted??=performance.now();});

  video.addEventListener('error',()=>{
    if(videoAsset)el('lesson-video-status').textContent='视频加载失败，请联系教师核对资源。';
  });
  video.addEventListener('loadedmetadata',()=>{
    if(videoAsset)el('lesson-video-status').textContent=videoNote||'视频已载入，可播放。';
  });

  function items(room) {return room.devices||[];}
  function makeButton(text,handler) {
    const button=document.createElement('button');
    button.type='button';
    button.textContent=text;
    button.onclick=handler;
    return button;
  }

  function stopPreview() {
    if(!runningPreview)return;
    for(const track of runningPreview.tracks){
      track.node.position.copy(track.position);
      track.node.rotation.copy(track.rotation);
    }
    runningPreview=null;
  }

  const feedback=text=>{el('lesson-feedback').textContent=text;};
  function saveCompletion(record,detail){
    record.event=detail;
    record.saveState=progressOwner===null?'session':'saving';
    renderSaveState(record);
    window.dispatchEvent(new CustomEvent('hospital-learning',{detail}));
  }
  function renderSaveState(record){
    const state=record?.saveState||'none';
    el('lesson-retry-save').hidden=state!=='failed';
    el('lesson-save-state').textContent=assessment?'班级考核记录':({
      none:'尚未提交',saving:'正在保存',saved:'已保存',failed:'保存失败，可重试',
      session:scaleActive?'本次内存演练已保存':'仅本次浏览器会话'
    })[state];
  }
  el('lesson-retry-save').onclick=()=>{
    const record=progress.get(lessonKey);
    if(!record?.event||record.saveState!=='failed')return;
    feedback('正在重新保存学习记录。');
    saveCompletion(record,record.event);
  };
  window.addEventListener('hospital-learning-save',event=>{
    const {userId,eventId,error}=event.detail;
    if(userId!==progressOwner)return;
    for(const [key,record] of progress){
      if(record.event?.event_id!==eventId)continue;
      record.saveState=error?'failed':'saved';
      if(key===lessonKey){
        renderSaveState(record);
        feedback(error?'记录保存失败，可重新保存。':'学习结果已保存。');
      }
      break;
    }
  });
  const operationSteps=()=>operationBuilt?manifest.device_operations[currentAsset].steps:[];
  const acceptsCompletion=row=>!operationBuilt?(!courseParts.length||row.kind!=='device'):row.kind==='device-operation';

  function advance(record){
    if(!record||record.next>=currentSteps.length)return;
    if(record.next<courseParts.length||!operationBuilt){
      selectedPart=null;
      isolated=false;
      refreshPartSelection();
    }
    record.next++;
    feedback(record.next===currentSteps.length?'本次学习已完成。':'本步通过。');
    if(record.next===currentSteps.length){
      record.elapsed=Math.round((performance.now()-started+record.prior)/1000);
      record.summary=el('lesson-title').textContent+' · '+currentRoom.label;
      record.kind=operationBuilt?'device-operation':courseParts.length?'device-practice':'device';
      const detail={kind:record.kind,target:lessonKey.split('/')[1],
        seconds:Math.min(14400,record.elapsed),event_id:crypto.randomUUID()};
      if(courseParts.length)detail.parts=[...courseParts];
      if(operationBuilt){
        detail.actions=operationSteps().map(step=>step.action);
        detail.observations=record.observations;
      }
      saveCompletion(record,detail);
    }
    renderSteps(record);
  }

  function finishStep(){
    const record=progress.get(lessonKey);
    if(!record||record.next>=currentSteps.length)return;
    if(operationBuilt&&record.next>=courseParts.length){
      feedback('请在操作面板执行当前步骤。');
      return;
    }
    if(courseParts.length&&selectedPart!==courseParts[record.next]){
      feedback(selectedPart?'所选部件为「'+selectedPart+'」，请按当前提示重新选择。'
        :'请先点选当前步骤对应的三维部件，或使用部件列表。');
      return;
    }
    if(!courseParts.length&&selectedPart===null&&partPicker.childElementCount>0){
      feedback('请先观察并选择一个模型部件。');
      return;
    }
    advance(record);
  }

  const scaleSteps=['点选秤身或秤台。','点选归零键，将显示值清零。','点选秤台，读取模拟重量。','保存本次称重结果。'];
  const scaleStates=[null,'selected','zeroed','weighed','saved'];
  function renderSteps(record) {
    const next=scaleActive?scaleStates.indexOf(scale.state(currentRoom)):record.next;
    const list=el('lesson-steps');
    list.replaceChildren();
    currentSteps.forEach((step,i)=>{
      const item=document.createElement('li');
      item.textContent=step;
      if(i<next)item.dataset.done='true';
      if(i===next){item.classList.add('active');item.setAttribute('aria-current','step');}
      list.append(item);
    });
    const done=next>=currentSteps.length;
    const actionStep=operationBuilt&&next>=courseParts.length;
    el('lesson-complete').hidden=scaleActive||actionStep&&!done;
    el('lesson-complete').disabled=done;
    el('lesson-complete').textContent=done?'已完成':courseParts.length?'检查所选部件':'确认已观察';
    el('lesson-progress-bar').max=currentSteps.length;
    el('lesson-progress-bar').value=Math.max(0,next);
    el('lesson-completion').textContent=Math.max(0,next)+' / '+currentSteps.length+' 已通过 · '
      +Math.floor(Math.max(0,next)/currentSteps.length*100)+'%';
    if(scaleActive)record.saveState=done?(scale.volatile()?'session':'saved'):'none';
    el('lesson-progress').textContent=done
      ? scaleActive?'称重记录已保存':(operationBuilt?'设备操作已完成':courseParts.length?'部件实训已完成':'设备认知已完成')+' · '+record.elapsed+' 秒'
      : '第 '+(next+1)+' / '+currentSteps.length+' 步';
    el('lesson-mobile-step').textContent=done?el('lesson-progress').textContent:'当前步骤 · '+currentSteps[next];
    renderSaveState(record);
    if(scaleActive){
      el('lesson-position').textContent='模拟重量 · '+scale.read(currentRoom)+' kg';
      el('lesson-restart').disabled=scale.busy(currentRoom);
    }
  }

  function openDevice(room, item, part=null, partMesh=null, assignment=null) {
    const asset=item.asset;
    const name=deviceName(asset);
    const object=scene.getObjectByName(asset==='A06'?room.scale_instance?.id:item.id);
    if(lessonKey)closeLesson(false);
    previousFocus=document.activeElement;
    keys.clear();
    panel.hidden=false;
    currentRoom=room;
    currentTarget=item.id;
    currentAsset=asset;
    assessment=assignment;
    scaleActive=asset==='A06'&&Boolean(room.scale_instance);
    el('lesson-view-help').textContent='拖动旋转 · 滚轮或双指缩放 · 点选部件';
    try{
      view??=createEquipmentView(el('lesson-view'),part=>selectPart(part,true));
      currentObject=view.load(object);
    }catch(error){
      console.warn('设备三维视图无法初始化',error);
      currentObject=null;
    }
    const available=Boolean(currentObject);
    el('lesson-reset-view').disabled=!available;
    if(!available)el('lesson-view-help').textContent='设备模型或三维视图未加载。可返回科室重试。';
    moduleId=manifest.training_modules.find(entry=>entry.rooms.includes(room.id)&&entry.assets.includes(asset))?.id||null;
    lessonKey=room.id+'/'+item.id;
    const lesson=manifest.device_lessons?.[asset];
    const practice=moduleId&&manifest.device_practice?.[asset];
    courseParts=practice?.every(step=>currentObject?.getObjectsByProperty('isMesh',true).some(mesh=>mesh.userData.part===step.part))
      ?practice.map(step=>step.part):[];
    selectedPart=null;
    isolated=false;
    const control=manifest.device_operations?.[asset];
    operation=available&&control?setupOperation(control):null;
    operationBuilt=Boolean(operation);
    if(scaleActive)setupScale();
    else if(!operation)el('lesson-operation').hidden=true;
    currentSteps=scaleActive?[room.scale_context||scaleSteps[0],...scaleSteps.slice(1)]:courseParts.length?practice.map(step=>step.instruction)
      :lesson?.steps||(stepsByModule[moduleId]||{})[asset]
        ||[part?'定位部件 · '+part:'在场景中辨认设备与主要部件','确认设备所在科室和摆放位置'];
    const savedRow=savedProgress.get(item.id);
    if(operationBuilt)currentSteps=[...currentSteps,...operationSteps().map(step=>step.instruction)];
    const saved=savedRow&&acceptsCompletion(savedRow)?savedRow:null;
    const record=progress.get(lessonKey)||(saved
      ?{next:currentSteps.length,prior:0,elapsed:saved.elapsed,summary:saved.summary,kind:saved.kind,saveState:'saved'}
      :{next:0,prior:0});
    progress.set(lessonKey,record);
    started=performance.now();
    el('lesson-room').textContent=room.label+' / 设备实训';
    el('lesson-task-title').textContent=scaleActive?'模拟称重步骤':operationBuilt?'识别与操作':'学习步骤';
    el('lesson-title').textContent=lesson?.title||name;
    el('lesson-content').textContent=room.label+(part?' · '+part:'')+'。'
      +(scaleActive&&room.scale_context?room.scale_context+' ':'')
      +(lesson?.body||descriptions[asset]||'在场景中查看设备外形、部件和放置位置。');
    el('lesson-notice').textContent=(lesson?.review==='reviewed'?'教学内容已审校。':'教学内容待专业审校。')
      +(lesson?.notice?' 注意事项：'+lesson.notice:'');
    el('lesson-text-status').textContent=(lesson?.body||descriptions[asset])
      ?'设备说明已载入 · '+(lesson?.review==='reviewed'?'已审校':'待专业审校')
      :'基础部件说明 · 待专业审校';
    const relevant=manifest.device_references?.[asset],reference=el('lesson-reference');
    reference.hidden=!relevant;
    if(relevant){
      const size=relevant.dimensions_mm;
      const dimensions=size?size.width+' × '+size.depth+' × '+size.height+' mm（宽×深×高）':relevant.dimensions_note;
      el('lesson-reference-text').textContent=relevant.model+' · '+dimensions+'。'+relevant.structure+' 仅作型号参考，待学校核定。';
      const link=el('lesson-reference-link');
      if(/^https:\/\//.test(relevant.source))link.href=relevant.source;
    }
    const file=lesson?.video===0?null:manifest.device_videos?.[asset];
    renderParts(partMesh?meshPart(partMesh):part);
    feedback(scaleActive?'从点选电子秤开始，读数为教学模拟。':
      courseParts.length?'按左侧步骤识别三维部件，再开始操作。':'选择部件查看或阅读设备说明。');
    const notes=el('lesson-authored-steps');
    const authored=courseParts.length?lesson?.steps||[]:[];
    notes.hidden=!authored.length;
    notes.querySelector('ol').replaceChildren(...authored.map(step=>{
      const item=document.createElement('li');
      item.textContent=step;
      return item;
    }));
    video.hidden=!/^\/assets\/[\w/-]+\.(mp4|webm)$/i.test(file||'');
    el('lesson-video-status').textContent=video.hidden
      ?'本工程没有该设备的视频资源。'
      :'已配置视频路径，需检查播放及内容授权。';
    if(!video.hidden){
      videoAsset=asset;
      videoNote=manifest.device_video_labels?.[asset]||null;
      if(videoNote)el('lesson-video-status').textContent=videoNote;
      video.src=file;
      video.load();
    }
    sequences=manifest.motion_sequences?.[asset]||[];
    const animationAvailable=available&&(sequences.length>0||findMovement(currentObject).length>0);
    el('lesson-operation-note').dataset.review=operationBuilt?'pending':'';
    el('lesson-animation-status').textContent=animationAvailable
      ?'已配置模型动作，可播放观察。'
      :'本工程没有该设备的动画资源。';
    namedSequences.replaceChildren();
    for(const [i,sequence] of sequences.entries()){
      const option=document.createElement('option');
      option.value=String(i);
      option.textContent=sequence.label;
      namedSequences.append(option);
    }
    namedSequences.hidden=sequences.length<2;
    el('lesson-preview').hidden=!animationAvailable;
    el('lesson-steps').hidden=false;
    renderSteps(record);
    if(assessment)configureAssessment();
    el('lesson-title').focus({preventScroll:true});
    panel.scrollIntoView({block:'start'});
  }

  const partPicker=el('lesson-parts');
  function refreshPartSelection(){
    view?.select(selectedPart);
    for(const button of partPicker.children)button.setAttribute('aria-pressed',String(button.dataset.part===selectedPart));
    el('lesson-focus').disabled=!selectedPart;
    el('lesson-isolate').disabled=!selectedPart;
    el('lesson-isolate').setAttribute('aria-pressed',String(isolated));
    el('lesson-part-status').textContent=selectedPart?'已选中「'+selectedPart+'」。':'';
    if(assessment)el('lesson-complete').disabled=!selectedPart;
  }

  function selectPart(part,fromCanvas=false){
    if(!part)return;
    selectedPart=part;
    refreshPartSelection();
    if(!assessment&&fromCanvas&&scaleActive&&!scale.busy(currentRoom)){
      const state=scale.state(currentRoom);
      if(part==='归零键')void scaleCommand('zero');
      else if(part==='秤身'||part==='秤台'){
        if(state===null)void scaleCommand('select');
        else if(part==='秤台')void scaleCommand('weigh');
      }
    }
  }

  function renderParts(defaultPart){
    const parts=new Set();
    currentObject?.traverse(mesh=>{if(mesh.isMesh&&meshPart(mesh))parts.add(meshPart(mesh));});
    partPicker.replaceChildren(...[...parts].map(part=>{
      const button=makeButton(part,()=>selectPart(part));
      button.dataset.part=part;
      return button;
    }));
    el('lesson-components').hidden=!parts.size;
    el('lesson-components').open=true;
    selectedPart=parts.has(defaultPart)?defaultPart:null;
    refreshPartSelection();
  }

  function setupOperation(definition){
    const controller=createDeviceOperation({
      definition,model:currentObject,view,selectPart,
      feedback,completed:()=>progress.get(lessonKey)?.next>=currentSteps.length,
      onStep:(action,state)=>{
        const record=progress.get(lessonKey);
        if(!record||expected()!==action)return;
        (record.observations??=[]).push({action,...state});
        advance(record);
      },
      renderState:({position,direction,monitor,paused,tilt})=>{
        el('lesson-position').textContent=monitor?(direction?'教学模拟 · 运行中':paused?'教学模拟 · 已暂停':'教学模拟 · 待启动')
          :Math.round(position*100)+'% · '+(direction?'移动中':position===0?'原位':position===1
            ?(definition.axis==='y'?'上限位':'前限位'):'已停止')+
            (tilt?' · 倾角 '+tilt.degrees.toFixed(1)+'°'+(tilt.moving?' 调节中':''):'');
        el('lesson-position-bar').value=Math.round(position*100);
      }
    });
    if(!controller)return null;
    const expected=()=>{
      const index=progress.get(lessonKey)?.next-courseParts.length;
      return operationSteps()[index]?.action;
    };
    el('lesson-operation').hidden=false;
    el('lesson-operation-title').textContent=definition.label;
    el('lesson-operation-note').textContent=definition.note;
    el('lesson-position-bar').hidden=definition.type==='monitor';
    el('lesson-operation-buttons').replaceChildren(...definition.controls.map(([action,label])=>{
      const button=makeButton(label,()=>{
        if(runningPreview){feedback('请等待部件动画播放结束。');return;}
        const current=progress.get(lessonKey);
        if(action==='reset'){
          controller.reset();
          if(current.next<currentSteps.length){
            current.next=Math.min(current.next,courseParts.length);
            current.observations=[];
          }
          renderSteps(current);
          feedback('设备已复位。未完成的操作段从第一步重做。');
          return;
        }
        controller.command(action,expected());
      });
      button.dataset.command=action;
      return button;
    }));
    return controller;
  }

  function setupScale(){
    el('lesson-operation').hidden=false;
    el('lesson-operation-title').textContent='电子秤模拟称重';
    el('lesson-operation-note').textContent='读数为教学模拟。可在三维视图点选秤台或归零键。';
    el('lesson-position-bar').hidden=true;
    el('lesson-operation-buttons').replaceChildren(...[['select','点选秤台'],['zero','归零'],['weigh','模拟称重'],['save','保存记录']].map(([action,label])=>{
      const button=makeButton(label,()=>void scaleCommand(action));
      button.dataset.command=action;
      return button;
    }));
  }

  async function scaleCommand(action){
    if(!scaleActive||scale.busy(currentRoom))return;
    const room=currentRoom;
    const key=lessonKey;
    const index=scaleStates.indexOf(scale.state(room));
    if(['select','zero','weigh','save'][index]!==action){
      feedback('请按当前称重步骤操作。');
      return;
    }
    if(!scale.writable()){
      feedback('登录教学平台或启动内存演练后可保存模拟称重。');
      return;
    }
    try{
      await scale.action(action,room);
      if(key!==lessonKey)return;
      if(action==='save'){
        const record=progress.get(key);
        record.next=currentSteps.length;
        record.elapsed=Math.max(0,Math.round((performance.now()-started+record.prior)/1000));
        record.kind='device';
        record.summary=room.label+' · 称重练习';
        window.dispatchEvent(new CustomEvent('hospital-learning',{detail:{kind:'device',
          target:key.split('/')[1],seconds:Math.min(14400,record.elapsed),event_id:crypto.randomUUID()}}));
        feedback('模拟重量已保存，可在学习记录查看。');
      }else feedback('操作成功。');
    }catch(error){if(key===lessonKey)feedback(displayError(error));}
    if(key===lessonKey){renderSteps(progress.get(key));view.render();}
  }

  el('lesson-focus').onclick=()=>view?.focus();
  el('lesson-isolate').onclick=()=>{
    isolated=!isolated;
    view?.setIsolation(isolated);
    refreshPartSelection();
  };
  el('lesson-restore').onclick=()=>{
    isolated=false;
    view?.setIsolation(false);
    refreshPartSelection();
  };
  el('lesson-reset-view').onclick=()=>{
    isolated=false;
    view?.reset();
    refreshPartSelection();
  };

  function findMovement(object){
    const targets=[];
    object?.traverse(node=>{if(node.userData.motion)targets.push(node);});
    return targets;
  }

  el('lesson-preview').onclick=()=>{
    stopPreview();
    if(operation?.state().direction||operation?.state().position){
      feedback('请将设备复位到原位后再观察部件动画。');
      return;
    }
    const moves=[];
    const selected=sequences[Number(namedSequences.value)||0];
    if(selected){
      currentObject?.traverse(node=>{
        if(!node.isMesh)return;
        const motion=selected.tracks.find(track=>track.prefixes.some(prefix=>node.name.startsWith(prefix)));
        if(motion)moves.push({node,motion});
      });
    }else{
      moves.push(...findMovement(currentObject).map(node=>({node,motion:node.userData.motion})));
    }
    if(!moves.length){el('lesson-feedback').textContent='模型动画缺少匹配的部件。';return;}
    const tracks=moves.map(({node,motion})=>({
      node,motion,position:node.position.clone(),rotation:node.rotation.clone(),quaternion:node.quaternion.clone()
    }));
    runningPreview={tracks,start:performance.now()};
    feedback('正在播放部件动画。');
  };

  function configureAssessment(){
    el('lesson-task-title').textContent=assessment.mode==='exam'?'教师考核':'班级练习';
    el('lesson-complete').hidden=false;
    el('lesson-complete').textContent='提交所选部件';
    el('lesson-complete').disabled=!selectedPart;
    el('lesson-restart').hidden=true;
    el('lesson-preview').hidden=true;
    namedSequences.hidden=true;
    el('lesson-operation').hidden=true;
    el('lesson-modules').hidden=true;
    el('lesson-progress').textContent='第 '+(assessment.step+1)+' / '+assessment.total+' 步';
    el('lesson-progress-bar').max=assessment.total;
    el('lesson-progress-bar').value=assessment.step;
    el('lesson-completion').textContent=assessment.step+' / '+assessment.total+' 已通过';
    renderSaveState(null);
    el('lesson-steps').replaceChildren();
    const hint=assessment.hint?'本步选择「'+assessment.hint+'」。':'按教师要求点选模型部件并提交。';
    const step=document.createElement('li');
    step.textContent=hint;
    el('lesson-steps').append(step);
    el('lesson-mobile-step').textContent=hint;
    feedback('点选三维部件或使用部件列表。');
  }
  el('lesson-complete').onclick=()=>{
    if(!assessment){finishStep();return;}
    if(!selectedPart)return;
    el('lesson-complete').disabled=true;
    window.dispatchEvent(new CustomEvent('hospital-part',{cancelable:true,
      detail:{target:assessment.target,part:selectedPart}}));
  };
  window.addEventListener('hospital-device-feedback',event=>{
    if(!assessment||panel.hidden)return;
    if(event.detail.finished){closeLesson(false);return;}
    const {message,...result}=event.detail;
    assessment={...assessment,...result,hint:result.hint};
    configureAssessment();
    feedback(message);
  });
  el('lesson-restart').onclick=()=>{
    if(!lessonKey)return;
    if(scaleActive)scale.reset(currentRoom);
    stopPreview();
    operation?.reset();
    progress.set(lessonKey,{next:0,prior:0,restarted:true});
    selectedPart=null;
    isolated=false;
    view?.reset();
    refreshPartSelection();
    feedback('已从第一步重新开始。');
    started=performance.now();
    renderSteps(progress.get(lessonKey));
  };

  function closeLesson(restoreFocus=true,recordVideo=true) {
    if(!lessonKey)return;
    stopPreview();
    operation?.dispose();
    operation=null;
    if(video.hasAttribute('src')){
      endInterval();
      video.pause();
      video.removeAttribute('src');
      video.load();
    }
    if(recordVideo&&videoAsset&&videoViewed>=1000)window.dispatchEvent(new CustomEvent('hospital-learning',{detail:{
      kind:'video',target:videoAsset,seconds:Math.min(14400,Math.round(videoViewed/1000)),event_id:crypto.randomUUID()}}));
    videoAsset=null;
    videoNote=null;
    videoViewed=0;
    const record=progress.get(lessonKey);
    if(record&&record.next<currentSteps.length){
      record.prior+=performance.now()-started;
      if(operationBuilt){
        record.next=Math.min(record.next,courseParts.length);
        record.observations=[];
      }
    }
    lessonKey=null;
    assessment=null;
    el('lesson-restart').hidden=false;
    el('lesson-modules').hidden=false;
    currentObject=null;
    view?.clear();
    panel.hidden=true;
    if(restoreFocus)(previousFocus?.isConnected?previousFocus:el('open-modules')).focus({preventScroll:true});
  }
  el('lesson-close').onclick=()=>closeLesson();
  el('lesson-modules').onclick=()=>openModuleList(moduleId);
  el('lesson-records').onclick=()=>el('records').click();
  window.addEventListener('hospital-page-change',event=>{
    if(event.detail!=='hospital')closeLesson(false);
  });
  window.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&!panel.hidden&&!document.querySelector('dialog[open]'))closeLesson();
  });

  function renderModules() {
    allModules.replaceChildren();
    for(const module of manifest.training_modules){
      const details=document.createElement('details');
      details.open=module.id===moduleId;
      const summary=document.createElement('summary');
      const targets=manifest.rooms.filter(room=>module.rooms.includes(room.id)).flatMap(room=>
        items(room).filter(item=>module.assets.includes(item.asset)).map(item=>({room,item})));
      const completed=targets.filter(({room,item})=>{
        const record=progress.get(room.id+'/'+item.id);
        const saved=savedProgress.get(item.id);
        const expected=manifest.device_operations?.[item.asset]?'device-operation'
          :manifest.device_practice?.[item.asset]?'device-practice':'device';
        return saved?.kind===expected||Boolean(record?.summary&&record.kind===expected);
      }).length;
      summary.textContent=module.title+' · 学习进度 '+completed+'/'+targets.length;
      details.append(summary);
      const list=document.createElement('div');
      list.className='module-targets';
      for(const {room,item} of targets){
        list.append(makeButton(room.label+' · '+deviceName(item.asset),()=>{
          moduleId=module.id;
          keys.clear();
          el('modules').close();
          onNavigate(room);
          openDevice(room,item);
        }));
      }
      details.append(list);
      allModules.append(details);
    }
  }

  function openModuleList(id=null){
    moduleId=id;
    keys.clear();
    renderModules();
    if(!el('modules').open)el('modules').showModal();
  }
  el('open-modules').onclick=()=>openModuleList();

  function renderRoom(room) {
    roomDevices.replaceChildren();
    for(const item of items(room)){
      roomDevices.append(makeButton(deviceName(item.asset),()=>openDevice(room,item)));
    }
    const species=room.id==='canine'?'犬':room.id==='feline'?'猫':null;
    const entry=el('anatomy-entry');
    entry.hidden=!species;
    entry.onclick=species?()=>openAnatomy(room.id,species+'完整解剖'):null;
    if(species)entry.textContent=species+'完整解剖';
  }
  function animate(now) {
    operation?.tick(now);
    if(!runningPreview)return;
    const t=(now-runningPreview.start)/1800;
    if(t>=1){stopPreview();view.render();feedback('部件动画已结束。');return;}
    const travel=Math.sin(Math.PI*t);
    for(const {node,position,rotation,quaternion,motion} of runningPreview.tracks){
      const {axis,distance,pivot,kind}=motion;
      if(kind==='rotation'&&pivot){
        const basis=new THREE.Vector3();
        basis[axis]=1;
        const center=new THREE.Vector3(...pivot);
        const swing=new THREE.Quaternion().setFromAxisAngle(basis,travel*distance);
        node.position.copy(position).sub(center).applyQuaternion(swing).add(center);
        node.quaternion.copy(quaternion).premultiply(swing);
      }else if(kind==='rotation')node.rotation[axis]=rotation[axis]+travel*distance;
      else node.position[axis]=position[axis]+travel*distance;
    }
    view.render();
  }

  function completedLessons() {
    const saved=Array.from(savedProgress.values()).map(record=>record.summary+' · '+record.elapsed+' 秒');
    const current=Array.from(progress).filter(([key,record])=>record.summary&&!savedProgress.has(key.split('/')[1]))
      .map(([,record])=>record.summary+' · '+record.elapsed+' 秒 · 本次学习记录');
    return [...saved,...current];
  }

  return {openDevice,openModuleList,renderRoom,animate,completedLessons,
    isOpen:()=>!panel.hidden,
    assistantContext:()=>panel.hidden?null:{room:currentRoom.id,target:currentTarget,step:Number(el("lesson-progress-bar").value)+1},
    diagnostics:()=>panel.hidden?null:{asset:currentAsset,view:view?.diagnostics(),operation:operation?.diagnostics(),
      teaching:{steps:currentSteps.length,passed:el('lesson-progress-bar').value,saveState:progress.get(lessonKey)?.saveState||'none'}}
  };
}
