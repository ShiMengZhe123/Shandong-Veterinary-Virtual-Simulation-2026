import {displayError} from '/display-names.js';
const $=id=>document.getElementById(id);
const video=$('frame');
const controls=['scene','codec','test-audio','start'];
const keys=new Map([['KeyW','w'],['KeyA','a'],['KeyS','s'],['KeyD','d'],
  ['ArrowUp','ArrowUp'],['ArrowDown','ArrowDown'],['ArrowLeft','ArrowLeft'],['ArrowRight','ArrowRight']]);
const held=new Set();
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const report=value=>{$('status').textContent=value;};
let session,peer,channel,reconnectTimer,submitting=false,generation=0,retries=0,activePointer=null;
let pointerQueue=Promise.resolve(),previousReceive=null,presentation=null,frameCallback=null;
let lastMonitor=null,lastMove=0,remoteActionsKey='';

async function api(path,method='GET',body){
  const response=await fetch('/api/remote-render/'+path,{method,signal:AbortSignal.timeout(100000),
    ...(body===undefined?{}:{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});
  const data=await response.json().catch(()=>({}));
  if(!response.ok)throw Object.assign(Error(data.error||'服务端渲染请求失败'),{status:response.status});
  return data;
}

function setControls(){
  for(const id of controls)$(id).disabled=submitting||Boolean(session);
  $('close').disabled=!session;
  $('reconnect').disabled=!session;
}

function send(data){
  if(channel?.readyState!=='open'||channel.bufferedAmount>32768)return false;
  channel.send(JSON.stringify(data));
  return true;
}

function sendKey(key,down){
  if(down&&!held.has(key)&&send({type:'key',key,action:'down'}))held.add(key);
  if(!down&&held.delete(key))send({type:'key',key,action:'up'});
}

function releaseKeys(){
  for(const key of [...held])sendKey(key,false);
}

function releaseMedia(){
  releaseKeys();
  activePointer=null;
  lastMove=0;
  if(frameCallback!==null)video.cancelVideoFrameCallback(frameCallback);
  frameCallback=null;
  if(peer)peer.onconnectionstatechange=null;
  if(channel)channel.onclose=null;
  channel?.close();
  peer?.close();
  peer=null;
  channel=null;
  video.srcObject=null;
  previousReceive=null;
  presentation=null;
  lastMonitor=null;
}

for(const [eventName,down] of [['keydown',true],['keyup',false]]){
  window.addEventListener(eventName,event=>{
    if(!session||!keys.has(event.code)||event.target.closest?.('input,select,textarea,[contenteditable]'))return;
    event.preventDefault();
    sendKey(keys.get(event.code),down);
  });
}
window.addEventListener('blur',releaseKeys);
document.addEventListener('visibilitychange',()=>{if(document.hidden)releaseKeys();});

function queueInput(id,data){
  const currentPeer=peer;
  pointerQueue=pointerQueue.then(()=>session?.id===id&&peer===currentPeer&&api(id+'/input','POST',data))
    .catch(error=>{if(session?.id===id&&peer===currentPeer)report(displayError(error));});
  return pointerQueue;
}
function pointer(event,type){
  if(!session||channel?.readyState!=='open'||!video.videoWidth)return;
  const bounds=video.getBoundingClientRect();
  const scale=Math.min(bounds.width/video.videoWidth,bounds.height/video.videoHeight);
  const width=video.videoWidth*scale,height=video.videoHeight*scale;
  const originX=bounds.left+(bounds.width-width)/2,originY=bounds.top+(bounds.height-height)/2;
  const x=(event.clientX-originX)/width,y=(event.clientY-originY)/height;
  if(type==='pointerdown'&&(x<0||x>1||y<0||y>1))return false;
  const normalized=value=>Math.min(1,Math.max(0,value));
  const id=session.id;
  const data={type,x:normalized(x),y:normalized(y)};
  queueInput(id,data);
  return true;
}

video.onpointerdown=event=>{
  if(activePointer!==null||!event.isPrimary||event.button!==0)return;
  if(!pointer(event,'pointerdown'))return;
  activePointer=event.pointerId;
  if(!event.target.closest('button'))video.focus({preventScroll:true});
  video.setPointerCapture(event.pointerId);
};
video.onpointermove=event=>{
  if(event.pointerId===activePointer&&performance.now()-lastMove>=55){
    lastMove=performance.now();
    pointer(event,'pointermove');
  }
};
function endPointer(event,action){
  if(event.pointerId!==activePointer)return;
  activePointer=null;
  pointer(event,action);
}
video.onpointerup=event=>endPointer(event,'pointerup');
video.onpointercancel=video.onlostpointercapture=event=>endPointer(event,'pointercancel');
for(const button of document.querySelectorAll('[data-key]')){
  button.onpointerdown=event=>{
    button.setPointerCapture(event.pointerId);
    sendKey(button.dataset.key,true);
  };
  button.onpointerup=button.onpointercancel=button.onlostpointercapture=()=>sendKey(button.dataset.key,false);
}

function observePresentation(){
  if(!video.requestVideoFrameCallback)return;
  const observe=(now,frame)=>{
    presentation=Number.isFinite(frame.captureTime)&&Number.isFinite(frame.expectedDisplayTime)
      ?Math.max(0,frame.expectedDisplayTime-frame.captureTime):null;
    frameCallback=video.requestVideoFrameCallback(observe);
  };
  frameCallback=video.requestVideoFrameCallback(observe);
}

async function negotiate(current,token){
  const connection=peer=new RTCPeerConnection({iceServers:[],bundlePolicy:'max-bundle'});
  const media=new MediaStream();
  const input=channel=connection.createDataChannel('student-input',{ordered:true});
  input.onclose=()=>{if(peer===connection&&session===current)scheduleReconnect(token);};
  const mediaDeadline=setTimeout(()=>{
    if(peer===connection&&video.readyState<2)scheduleReconnect(token);
  },28000);
  video.addEventListener('loadeddata',()=>clearTimeout(mediaDeadline),{once:true});
  connection.ontrack=event=>{
    if(peer!==connection)return;
    media.addTrack(event.track);
    if(video.srcObject!==media)video.srcObject=media;
    video.play().catch(()=>{video.controls=true;});
  };
  connection.onconnectionstatechange=()=>{
    if(peer!==connection||session!==current)return;
    if(connection.connectionState==='connected')report('已连接 · '+$('scene').selectedOptions[0].textContent);
    if(['failed','disconnected'].includes(connection.connectionState))scheduleReconnect(token);
  };
  const transceiver=connection.addTransceiver('video',{direction:'recvonly'});
  const encoding=$('codec').value;
  const codecs=RTCRtpReceiver.getCapabilities('video')?.codecs||[];
  const preferred=codecs.filter(codec=>codec.mimeType.toLowerCase()==='video/'+(encoding==='auto'?'h264':encoding));
  if(encoding!=='auto'&&!preferred.length)throw Error('当前客户端未提供所选的 WebRTC 解码，请选择自动。');
  if(preferred.length)transceiver.setCodecPreferences(encoding==='auto'
    ?[...preferred,...codecs.filter(codec=>!preferred.includes(codec))]
    :preferred);
  connection.addTransceiver('audio',{direction:'recvonly'});
  await connection.setLocalDescription(await connection.createOffer());
  const until=performance.now()+7000;
  while(connection.iceGatheringState!=='complete'&&performance.now()<until){
    await delay(75);
  }
  if(!connection.localDescription.sdp.includes('a=candidate:'))throw Error('客户端未取得 ICE 候选');
  const answer=await api(current.id+'/signal','POST',{
    ...connection.localDescription.toJSON(),testAudio:$('test-audio').checked
  });
  if(peer!==connection||token!==generation)return;
  await connection.setRemoteDescription(answer);
  observePresentation();
}

function scheduleReconnect(token){
  if(reconnectTimer||!session||token!==generation)return;
  if(++retries>5){
    finish('连续重连失败，请重新连接。');
    return;
  }
  report('连接中断，正在重新协商第 '+retries+' 次…');
  reconnectTimer=setTimeout(()=>{
    reconnectTimer=null;
    if(session&&token===generation)reconnect(token);
  },Math.min(8000,600*2**(retries-1)));
}

async function reconnect(token){
  if(!session||token!==generation)return;
  releaseMedia();
  await pointerQueue;
  try{
    try{
      await negotiate(session,token);
    }catch(error){
      if(error.status!==404||!session||generation!==token)throw error;
      const replacement=await api('start','POST',{scene:session.scene});
      if(generation!==token){
        await api(replacement.id+'/close','POST',{}).catch(()=>{});
        return;
      }
      session=replacement;
      await negotiate(replacement,token);
    }
  }catch(error){
    if(token!==generation)return;
    report('重连失败 · '+displayError(error));
    scheduleReconnect(token);
  }
}

const courseAudio=$('course-audio');
const sceneAudio=$('scene-audio');
let pharmaControlsKey='';
const controlPharma=(control,value='')=>{if(session)queueInput(session.id,{type:'pharma-control',control,value});};
$('pharma-reading').onsubmit=event=>{
  event.preventDefault();
  controlPharma('reading',event.currentTarget.querySelector('input').value);
};
const observation=$('pharma-observation');
const judgment=$('pharma-judgment');
const diagnosisHint=$('pharma-diagnosis-hint');
observation.onsubmit=event=>{
  event.preventDefault();
  controlPharma('observe',observation.querySelector('textarea').value.trim());
};
judgment.onsubmit=event=>{
  event.preventDefault();
  controlPharma('judge',judgment.querySelector('select').value);
};
diagnosisHint.onclick=()=>controlPharma('hint');

function renderDiagnosis(diagnosis,blocked){
  const panel=$('pharma-diagnosis');
  panel.hidden=!diagnosis;
  if(!diagnosis){panel.open=false;observation.reset();judgment.reset();return;}
  $('pharma-diagnosis-symptom').textContent=diagnosis.symptom;
  $('pharma-diagnosis-feedback').textContent=diagnosis.feedback;
  const choices=judgment.querySelector('select');
  if(JSON.stringify([...choices.options].map(item=>item.value))!==JSON.stringify(diagnosis.options.map(item=>item.id))){
    choices.replaceChildren(...diagnosis.options.map(item=>new Option(item.label,item.id)));
  }
  observation.querySelector('button').disabled=blocked||!diagnosis.observe;
  judgment.querySelector('button').disabled=blocked||!diagnosis.judge;
  diagnosisHint.hidden=!diagnosis.hint;
  diagnosisHint.disabled=blocked;
}

function renderPharma(pharma){
  $('remote-pharma').hidden=!pharma;
  renderDiagnosis(pharma?.diagnosis,Boolean(pharma?.prompt||pharma?.reading));
  if(!pharma){pharmaControlsKey='';return;}
  const modeLabels={study:'认知',practice:'练习',assessment:'独立考核'};
  const result=pharma.saved?'报告已保存 · '+pharma.score+' 分':pharma.progress+' 步';
  const rack=pharma.sterilizer;
  const rackStatus=rack?.loading?'载架正在入柜':rack?.unloading?'载架正在出柜':
    rack?.position==='chamber'?'载架已在柜内':rack?.position==='rear'?'载架已到后侧转运位':'';
    $('pharma-feedback').textContent=[(modeLabels[pharma.mode]||'实训模式')+' · '+result,pharma.feedback,rackStatus].filter(Boolean).join(' · ');
  $('pharma-prompt').textContent=pharma.prompt;
  const reading=$('pharma-reading');
  reading.hidden=!pharma.reading;
  const key=JSON.stringify([pharma.mode,pharma.machine,pharma.reading,pharma.choices,pharma.prompt,
    pharma.modes,pharma.stations,pharma.parts,pharma.profiles,pharma.part,pharma.profile,pharma.steps,pharma.equipment,pharma.save]);
  if(key===pharmaControlsKey)return;
  pharmaControlsKey=key;
  if(pharma.reading){
    const input=reading.querySelector('input');
    Object.assign(input,pharma.reading);input.value='';
  }
  const button=(control,item)=>{
    const element=document.createElement('button');
    element.type='button';element.textContent=item.label;
    element.dataset.pharmaControl=control;element.dataset.value=item.id;
    if(control==='station')element.setAttribute('aria-pressed',String(pharma.machine===item.id));
    element.onclick=()=>controlPharma(control,item.id);
    return element;
  };
  const select=(control,label,items,current)=>{
    const element=document.createElement('label'),field=document.createElement('select');
    field.setAttribute('aria-label',label);
    field.append(new Option(label,''),...items.map(item=>new Option(item.label,item.id)));
    field.value=current;
    field.onchange=()=>controlPharma(control,field.value);
    element.append(label,field);
    return element;
  };
  const items=[];
  if(pharma.prompt||pharma.reading){
    items.push(...pharma.choices.map(item=>button('choice',item)),button('cancel',{id:'',label:'取消当前操作'}));
  }else{
    const modes={study:'认知',practice:'练习',assessment:'独立考核'};
    items.push(...pharma.modes.filter(item=>item.id!==pharma.mode)
      .map(item=>button('mode',{...item,label:modes[item.id]||item.label})));
    items.push(...pharma.stations.map(item=>button('station',item)));
    if(pharma.parts.length)items.push(select('part','选择检查部件',pharma.parts,pharma.part));
    if(pharma.profiles.length)items.push(select('profile','选择模拟档位',pharma.profiles,pharma.profile));
    items.push(...pharma.steps.map(item=>button('step',item)),...pharma.equipment.map(item=>button('equipment',item)));
    if(pharma.save)items.push(button('save',{id:'',label:'提交并保存报告'}));
  }
  $('pharma-controls').replaceChildren(...items);
}
courseAudio.onclick=()=>{
  if(session)queueInput(session.id,{type:'course-audio',command:courseAudio.getAttribute('aria-pressed')==='true'?'pause':'play'});
};
sceneAudio.onclick=()=>{
  if(session)queueInput(session.id,{type:'scene-audio',command:sceneAudio.getAttribute('aria-pressed')==='true'?'pause':'play'});
};
function remoteActions(worker){
  renderPharma(worker.pharma);
  const sceneSpeaking=worker.sceneAudio?.paused===false;
  sceneAudio.hidden=!worker.sceneAudio;
  sceneAudio.textContent=sceneSpeaking?'暂停场景导览语音':'播放场景导览语音';
  sceneAudio.setAttribute('aria-pressed',String(sceneSpeaking));
  const speaking=worker.courseAudio?.paused===false;
  courseAudio.hidden=!worker.courseAudio;
  courseAudio.textContent=speaking?'暂停课程旁白':'播放课程旁白';
  courseAudio.setAttribute('aria-pressed',String(speaking));
  const devices=worker.devices||[];
  const lesson=worker.lesson;
  $('remote-devices').hidden=!devices.length;
  $('remote-lesson').hidden=!lesson;
  $('remote-lesson-status').textContent=lesson?[lesson.title,lesson.feedback].filter(Boolean).join(' · '):'';
  const key=JSON.stringify([devices,lesson?.parts,lesson?.controls,worker.captureSource]);
  if(key===remoteActionsKey)return;
  remoteActionsKey=key;
  const build=(item,data)=>{
    const button=document.createElement('button');
    button.type='button';
    button.textContent=item.label;
    button.dataset.remoteAction=item.id;
    button.onclick=()=>{if(session)queueInput(session.id,data);};
    return button;
  };
  $('remote-devices').replaceChildren(...devices.map(item=>build(item,{type:'device',id:item.id})));
  $('remote-parts').replaceChildren(...(lesson?.parts||[]).map(item=>build(item,{type:'part',part:item.id})));
  $('remote-lesson-actions').replaceChildren(...(lesson?.controls||[])
    .map(item=>build(item,{type:'lesson',command:item.id})));
}
function mediaStats(stats){
  const rows=[...stats.values()];
  const receive=rows.find(row=>row.type==='inbound-rtp'&&row.kind==='video');
  const audio=rows.find(row=>row.type==='inbound-rtp'&&row.kind==='audio');
  const pair=rows.find(row=>row.type==='candidate-pair'&&row.state==='succeeded'&&row.nominated);
  const codec=receive?.codecId?stats.get(receive.codecId)?.mimeType:null;
  const duration=(receive?.timestamp-(previousReceive?.timestamp??0))/1000;
  const delta=(key,scale)=>previousReceive&&duration>0?(receive[key]-previousReceive[key])*scale/duration:null;
  const result={receiverFps:delta('framesDecoded',1)??receive?.framesPerSecond??null,receiverFrames:receive?.framesDecoded??0,
    bitrateKbps:delta('bytesReceived',.008),width:video.videoWidth,height:video.videoHeight,codec,
    rttMs:pair?.currentRoundTripTime==null?null:pair.currentRoundTripTime*1000,
    captureToPresentationMs:presentation,jitterMs:receive?.jitter==null?null:receive.jitter*1000,
    droppedFrames:receive?.framesDropped??0,audioPackets:audio?.packetsReceived??null};
  previousReceive=receive;
  return result;
}

const rounded=value=>Number.isFinite(value)?value.toFixed(1):'—';
async function monitor(token){
  while(session&&token===generation){
    const current=session;
    const connection=peer;
    try{
      if(connection){
        const stats=mediaStats(await connection.getStats());
        const worker=await api(current.id+'/status');
        if(token!==generation||peer!==connection)continue;
        if(worker.error)throw Error(worker.error);
        if(worker.ready&&stats.receiverFrames>0){
          if(lastMonitor!==null&&stats.receiverFrames>lastMonitor)retries=0;
          lastMonitor=stats.receiverFrames;
          const gpu=worker.gpu;
          remoteActions(worker);
          $('metrics').textContent=
            (stats.codec||'视频')+' · '+stats.width+'×'+stats.height+
            ' · 接收 '+rounded(stats.receiverFps)+' FPS · 编码 '+rounded(worker.encodedFps??worker.fps)+
            ' FPS · RTT '+rounded(stats.rttMs)+' ms · 采集到呈现 '+rounded(stats.captureToPresentationMs)+
            ' ms · '+rounded(stats.bitrateKbps)+' kbps · 丢帧 '+stats.droppedFrames+
            (worker.audioSource?' · '+(({'course-narration':'课程旁白 ','scene-welcome':'场景导览语音 ','synthetic-test-tone':'测试音 '}[worker.audioSource]||'音频 '))+(stats.audioPackets??0)+' 包':'');
          $('gpu-status').textContent=(gpu?.available?gpu.name+' · ':'')+'编码器 '+(worker.encoder||'浏览器未报告')+
            ' · 节能编码 '+(worker.powerEfficientEncoder==null?'未报告':worker.powerEfficientEncoder?'是':'否');
        }
        await api(current.id+'/client-stats','POST',stats);
      }
    }catch(error){
      if(token===generation&&session===current){
        report('流统计中断 · '+displayError(error));
        if(error.status===404||error.status===400)scheduleReconnect(token);
      }
    }
    await delay(1000);
  }
}

async function finish(message){
  const current=session;
  session=null;
  generation++;
  clearTimeout(reconnectTimer);
  reconnectTimer=null;
  releaseMedia();
  $('metrics').textContent='';
  $('gpu-status').textContent='';
  remoteActions({});
  if(current){
    submitting=true;
    setControls();
    try{
      await api(current.id+'/close','POST',{});
    }catch(error){
      if(error.status!==404)message='本地画面已关闭 · 服务端关闭确认失败 · '+displayError(error);
    }
    submitting=false;
  }
  report(message);
  setControls();
}

$('start').onclick=async()=>{
  submitting=true;
  setControls();
  const token=++generation;
  report('正在启动独立 Chromium 渲染进程…');
  try{
    session=await api('start','POST',{scene:$('scene').value});
    retries=0;
    monitor(token);
    await negotiate(session,token);
  }catch(error){
    if(session){
      report(displayError(error));
      scheduleReconnect(token);
    }else{
      await finish(displayError(error));
    }
  }finally{
    submitting=false;
    setControls();
  }
};
$('reconnect').onclick=()=>{
  clearTimeout(reconnectTimer);
  reconnectTimer=null;
  report('正在重连…');
  reconnect(generation);
};
$('close').onclick=()=>finish('远程会话已断开，服务端资源已释放。');
$('fullscreen').onclick=()=>document.fullscreenElement?document.exitFullscreen():video.parentElement.requestFullscreen();
$('scene').onchange=()=>history.replaceState(null,'',
  $('scene').value==='factory'?location.pathname:location.pathname+'?scene='+encodeURIComponent($('scene').value));
window.addEventListener('pagehide',()=>{
  const current=session;
  session=null;
  generation++;
  releaseMedia();
  if(current)navigator.sendBeacon('/api/remote-render/'+current.id+'/close',
    new Blob(['{}'],{type:'application/json'}));
});
const requested=new URLSearchParams(location.search).get('scene');
if([...$('scene').options].some(option=>option.value===requested))$('scene').value=requested;
