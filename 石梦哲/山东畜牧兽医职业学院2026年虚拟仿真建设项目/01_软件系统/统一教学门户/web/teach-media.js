import {displayError} from '/display-names.js';
const $=id=>document.getElementById(id);
const canvas=$('display'),ctx=canvas.getContext('2d');
const emptySlot=()=>({media:null,label:'尚未选择视频源',url:null,stream:null,angle:0,mirror:false,flip:false,
  zoom:1,x:0,y:0,strokes:[],undo:[],frozen:null});
const slots=Array.from({length:8},emptySlot);
const sourceLabels=['主画面','次画面',...Array.from({length:6},(_,i)=>'单目 '+(i+1))];
for(let i=2;i<8;i++)$('active').add(new Option(sourceLabels[i],String(i)));
const mosaic=()=>Number($('mosaic').value);
let focused=false;
let welcome='';
const welcomeKey='teach-media-welcome';
try{welcome=localStorage.getItem(welcomeKey)||'';}catch{}
$('welcome-text').value=welcome;
$('save-welcome').onclick=()=>{
  welcome=$('welcome-text').value.trim();
  try{localStorage.setItem(welcomeKey,welcome);say('已保存本机起始画面');}
  catch{say('浏览器未允许保存，标题仅在本窗口使用');}
};
$('preview-light').oninput=()=>{canvas.style.filter='brightness('+$('preview-light').value+'%)';};
$('playback-volume').oninput=()=>{
  const {media,stream}=selected();
  if(media?.tagName!=='VIDEO'||stream)return;
  media.volume=Number($('playback-volume').value)/100;
  media.muted=!media.volume;
};
let split=false,stroke=null,crop=null,cropping=false,recording=null,archive=[];
let sourceRequests=0;
let desktopShare=null;
const selected=()=>slots[Number($('active').value)];
const say=message=>{$('status').textContent=message;};
const visibleSlots=()=>focused?[Number($('active').value)]:mosaic()?slots.slice(0,mosaic()).map((_,i)=>i):split&&!$('hide-secondary').checked?[0,1]:[split?0:Number($('active').value)];
function box(index){
  const {width:w,height:h}=canvas;
  if(focused)return {x:0,y:0,w,h};
  if(mosaic()){
    const columns=mosaic()<=4?2:3,rows=Math.ceil(mosaic()/columns);
    const width=Math.floor(w/columns/2)*2,height=Math.floor(h/rows/2)*2;
    return {x:index%columns*width,y:Math.floor(index/columns)*height,w:width,h:height};
  }
  if(!split||$('hide-secondary').checked)return {x:0,y:0,w,h};
  const layout=$('view-layout').value;
  if(layout==='equal')return {x:w/2*index,y:0,w:w/2,h};
  const wide=Math.round(w*.7);
  const narrow=w-wide;
  if(layout==='center'){
    const lower=Math.round(h*.31);
    return index===0?{x:narrow/2,y:0,w:wide,h:h-lower}
      :{x:w-narrow,y:h-lower,w:narrow,h:lower};
  }
  const first=layout==='left'?0:1;
  return {x:index===first?0:first===0?wide:narrow,y:0,w:index===0?wide:narrow,h};
}

function detach(slot){
  slot.media?.pause?.();
  slot.stream?.getTracks().forEach(track=>track.stop());
  if(slot.url)URL.revokeObjectURL(slot.url);
}
async function mediaSource(source,label,type,stream=null,slot=selected()){
  if(desktopShare?.screen===slot){
    slot=desktopShare.prior;
    restoreDesktopSource();
  }
  const version=++sourceRequests;
  slot.sourceVersion=version;
  const media=document.createElement(type);
  const url=source instanceof Blob?URL.createObjectURL(source):null;
  try{
    if(type==='video'){
      media.playsInline=true;
      media.muted=true;
      media.loop=!stream;
      if(stream)media.srcObject=stream;else media.src=url||source;
      await media.play();
    }else{
      media.src=url||source;
      await media.decode();
    }
  }catch(error){
    if(url)URL.revokeObjectURL(url);
    stream?.getTracks().forEach(track=>track.stop());
    throw error;
  }
  if(slot.sourceVersion!==version){
    detach({media,url,stream});
    return;
  }
  detach(slot);
  Object.assign(slot,{media,label,url,stream,angle:0,mirror:false,flip:false,zoom:1,x:0,y:0,
    strokes:[],undo:[],frozen:null,resolution:null});
  stream?.getVideoTracks().forEach(track=>track.addEventListener('ended',()=>{
    if(slot.stream!==stream)return;
    say(label+'已断开，可以重新选择设备。');
  },{once:true}));
  for(const event of ['play','pause','durationchange','timeupdate'])media.addEventListener(event,()=>{
    if(slot===selected()&&slot.media===media)playbackControls();
  });
  media.addEventListener('resize',()=>{if(slot===selected()&&slot.media===media)updateResolution();});
  controls();
  say(label+'已就绪');
}
function playbackControls(){
  const {media,stream}=selected();
  const seek=$('seek-source');
  const playable=media?.tagName==='VIDEO'&&!stream;
  const duration=playable&&Number.isFinite(media.duration)?media.duration:0;
  seek.max=duration;
  seek.value=duration?media.currentTime:0;
  seek.disabled=!duration;
  $('playback-volume').disabled=!playable;
  $('playback-volume').value=playable&&!media.muted?Math.round(media.volume*100):0;
  $('play-source').disabled=!playable;
  $('play-source').textContent=media?.paused?'播放当前视频':'暂停当前视频';
}
function controls(){
  const slot=selected();
  $('source-name').disabled=!slot.media;
  $('source-name').value=slot.media?slot.label:'';
  $('rename-source').querySelector('button').disabled=!slot.media;
  $('zoom').value=slot.zoom;
  $('mirror').setAttribute('aria-pressed',slot.mirror);
  $('flip').setAttribute('aria-pressed',slot.flip);
  $('rotate').setAttribute('aria-pressed',slot.angle!==0);
  const video=slot.stream?.getVideoTracks()[0];
  $('resolution').disabled=!video?.applyConstraints;
  $('resolution').value=slot.resolution||'';
  updateResolution();
  playbackControls();
  $('freeze').textContent=slot.frozen?'恢复实时画面':'定格批注';
  $('sources').replaceChildren(...slots.map((entry,index)=>{
    const li=document.createElement('li');
    li.hidden=index>=Math.max(2,mosaic())&&!entry.media;
    li.textContent=sourceLabels[index]+' · '+entry.label;
    return li;
  }));
}
function restoreDesktopSource(){
  if(!desktopShare)return;
  const {prior,screen}=desktopShare;
  desktopShare=null;
  const index=slots.indexOf(screen);
  if(index>=0)slots[index]=prior;
  detach(screen);
  $('desktop-share').textContent='切换到电脑桌面';
  $('desktop-share').setAttribute('aria-pressed','false');
  controls();
  say('已返回原示教画面。');
}
$('rename-source').onsubmit=event=>{
  event.preventDefault();
  const name=$('source-name').value.trim();
  if(!selected().media||!name)return;
  selected().label=name;
  controls();
  say('画面名称已保存：'+name);
};
function transform(slot,b){
  ctx.translate(b.x+b.w/2+slot.x,b.y+b.h/2+slot.y);
  ctx.rotate(slot.angle*Math.PI/180);
  ctx.scale(slot.zoom*(slot.mirror?-1:1),slot.zoom*(slot.flip?-1:1));
}
const dragTools=new Set(['rectangle','ellipse','arrow','blur']);
function updateResolution(){
  const width=selected().media?.videoWidth,height=selected().media?.videoHeight;
  $('resolution-status').textContent=width&&height?width+' × '+height:'';
}
function mark(line,b){
  const points=line.points;
  if(!points.length)return;
  const x=line.follow?0:b.x+b.w/2,y=line.follow?0:b.h/2;
  const [startX,startY]=points[0];
  const [endX,endY]=points.at(-1);
  ctx.save();
  ctx.strokeStyle=line.color;
  ctx.fillStyle=line.color;
  ctx.globalAlpha=line.kind==='highlight'?.42:1;
  ctx.lineWidth=line.kind==='highlight'?line.width*4:line.width;
  ctx.lineCap='round';ctx.lineJoin='round';
  ctx.beginPath();
  ctx.moveTo(startX+x,startY+y);
  if(line.kind==='text'){
    ctx.font=Math.max(16,line.width*4+10)+'px sans-serif';
    ctx.fillText(line.text,startX+x,startY+y,b.w-20);
  }else if(line.kind==='blur'){
    ctx.rect(startX+x,startY+y,endX-startX,endY-startY);
    ctx.clip();
    ctx.resetTransform();
    ctx.filter='blur(8px)';
    ctx.drawImage(canvas,0,0);
  }else if(line.kind==='ellipse'){
    ctx.beginPath();
    ctx.ellipse((startX+endX)/2+x,(startY+endY)/2+y,Math.abs(endX-startX)/2,Math.abs(endY-startY)/2,0,0,2*Math.PI);
    ctx.stroke();
  }else if(line.kind==='arrow'){
    const angle=Math.atan2(endY-startY,endX-startX);
    const head=Math.min(Math.hypot(endX-startX,endY-startY)/2,Math.max(12,line.width*4));
    ctx.lineTo(endX+x,endY+y);
    for(const side of [-1,1]){
      ctx.moveTo(endX+x,endY+y);
      ctx.lineTo(endX+x-head*Math.cos(angle+side*.48),endY+y-head*Math.sin(angle+side*.48));
    }
    ctx.stroke();
  }else if(line.kind==='rectangle'){
    ctx.rect(startX+x,startY+y,endX-startX,endY-startY);
    ctx.stroke();
  }else{
    for(const point of points.slice(1))ctx.lineTo(point[0]+x,point[1]+y);
    if(points.length===1)ctx.lineTo(points[0][0]+x+.01,points[0][1]+y);
    ctx.stroke();
  }
  ctx.restore();
}
function paint(){
  ctx.fillStyle='#08141d';ctx.fillRect(0,0,canvas.width,canvas.height);
  for(const index of visibleSlots()){
    const slot=slots[index],b=box(index);
    const media=slot.frozen||slot.media;
    ctx.save();ctx.beginPath();ctx.rect(b.x,b.y,b.w,b.h);ctx.clip();
    ctx.save();transform(slot,b);
    const width=media?.videoWidth||media?.naturalWidth||media?.width;
    const height=media?.videoHeight||media?.naturalHeight||media?.height;
    if(width&&height){
      const fit=Math.min(b.w/width,b.h/height);
      ctx.drawImage(media,-width*fit/2,-height*fit/2,width*fit,height*fit);
    }
    if(!media&&welcome){
      ctx.save();ctx.fillStyle='#e9f4fb';ctx.font='bold 34px sans-serif';ctx.textAlign='center';
      ctx.fillText(welcome,0,0,b.w*.85);ctx.restore();
    }
    slot.strokes.filter(line=>line.follow).forEach(line=>mark(line,b));
    ctx.restore();
    slot.strokes.filter(line=>!line.follow).forEach(line=>mark(line,b));
    if(!media||visibleSlots().length>1){
      ctx.fillStyle='#0a1824ee';ctx.fillRect(b.x+8,b.y+8,Math.min(b.w-16,260),30);
      ctx.fillStyle='#edf8fb';ctx.font='16px sans-serif';
      ctx.fillText(slot.label,b.x+17,b.y+29,Math.min(b.w-36,239));
    }
    ctx.restore();
  }
  if(crop&&cropping){
    ctx.strokeStyle='#ffda73'; ctx.lineWidth=2;
    ctx.strokeRect(crop.x,crop.y,crop.dx,crop.dy);
  }
}
function frame(){
  paint();
  for(const job of collection||[]){
    const b=job.bounds;
    job.copy.getContext('2d').drawImage(canvas,b.x,b.y,b.w,b.h,0,0,b.w,b.h);
  }
  if(recording){
    if(recording.copy){
      const b=recording.crop;
      recording.copy.getContext('2d').drawImage(canvas,b.x,b.y,b.w,b.h,0,0,b.w,b.h);
    }
    $('clock').textContent=Math.floor((performance.now()-recording.started)/1000)+' 秒';
  }
  requestAnimationFrame(frame);
}
function canvasPoint(event){
  const rect=canvas.getBoundingClientRect();
  return [(event.clientX-rect.left)*canvas.width/rect.width,(event.clientY-rect.top)*canvas.height/rect.height];
}
function point(event,slot,index,follow){
  const b=box(index);
  let [x,y]=canvasPoint(event);
  x-=b.x+b.w/2;y-=b.y+b.h/2;
  if(follow){
    x-=slot.x;y-=slot.y;
    const angle=-slot.angle*Math.PI/180;
    [x,y]=[(x*Math.cos(angle)-y*Math.sin(angle))/slot.zoom*(slot.mirror?-1:1),
      (x*Math.sin(angle)+y*Math.cos(angle))/slot.zoom*(slot.flip?-1:1)];
  }
  return [x,y];
}
const remember=slot=>{slot.undo.push(structuredClone(slot.strokes));if(slot.undo.length>25)slot.undo.shift();};
canvas.onpointerdown=event=>{
  const [x,y]=canvasPoint(event);
  if(cropping){
    canvas.setPointerCapture(event.pointerId);
    crop={x,y,dx:0,dy:0};
    return;
  }
  const index=visibleSlots().reverse().find(index=>{
    const b=box(index);
    return x>=b.x&&y>=b.y&&x<b.x+b.w&&y<b.y+b.h;
  });
  if(index===undefined)return;
  canvas.setPointerCapture(event.pointerId);
  $('active').value=index;controls();
  const slot=slots[index],kind=$('tool').value,follow=$('through').checked;
  const here=point(event,slot,index,follow);
  const text=$('caption').value.trim();
  if(kind==='text'&&!text){say('请输入批注文字。');$('caption').focus();return;}
  const line={kind,follow,color:$('ink').value,width:Number($('line-width').value),points:[here],text};
  stroke={slot,index,...line,px:event.clientX,py:event.clientY};
  if(kind==='move')return;
  remember(slot);
  if(kind==='erase')erase(event);else slot.strokes.push(line);
};
function erase(event){
  const {slot,index}=stroke;
  slot.strokes=slot.strokes.filter(line=>{
    const [x,y]=point(event,slot,index,line.follow);
    const [u,v]=line.points[0];
    const [a,b]=line.points.at(-1);
    const radius=25;
    if(line.kind==='text'){
      ctx.font=Math.max(16,line.width*4+10)+'px sans-serif';
      const width=ctx.measureText(line.text).width;
      return x<u-radius||x>u+width+radius||y>v+radius||y<v-radius-line.width*4;
    }
    if(dragTools.has(line.kind)&&line.kind!=='arrow'){
      return x<Math.min(u,a)-radius||x>Math.max(u,a)+radius||y<Math.min(v,b)-radius||y>Math.max(v,b)+radius;
    }
    return !line.points.some(([endX,endY],i)=>{
      const [startX,startY]=line.points[Math.max(i-1,0)];
      const dx=endX-startX,dy=endY-startY,length=dx*dx+dy*dy;
      const along=length?Math.min(1,Math.max(0,((x-startX)*dx+(y-startY)*dy)/length)):0;
      return Math.hypot(x-startX-along*dx,y-startY-along*dy)<radius;
    });
  });
}
canvas.onpointermove=event=>{
  if(crop&&cropping){
    const [x,y]=canvasPoint(event);
    crop.dx=x-crop.x;
    crop.dy=y-crop.y;
    return;
  }
  if(!stroke)return;
  const {slot,index,kind}=stroke;
  if(kind==='move'){
    const scale=canvas.width/canvas.clientWidth;
    slot.x+=(event.clientX-stroke.px)*scale;slot.y+=(event.clientY-stroke.py)*scale;
    stroke.px=event.clientX;stroke.py=event.clientY;
  }else if(kind==='erase')erase(event);
  else if(kind!=='text'){
    const here=point(event,slot,index,stroke.follow);
    if(dragTools.has(kind))stroke.points[1]=here;else stroke.points.push(here);
  }
};
canvas.onpointerup=()=>{
  stroke=null;
  if(cropping&&crop){
    cropping=false;
    const {x,y,dx,dy}=crop;crop=null;
    const left=Math.max(0,Math.floor(Math.min(x,x+dx))),top=Math.max(0,Math.floor(Math.min(y,y+dy)));
    const bounds={x:left,y:top,w:Math.min(canvas.width,Math.ceil(Math.max(x,x+dx)))-left,
      h:Math.min(canvas.height,Math.ceil(Math.max(y,y+dy)))-top};
    if(bounds.w>=10&&bounds.h>=10)snapshot(bounds).catch(error=>say(displayError(error)));
    else say('区域太小，请重新选择。');
  }
};
canvas.onpointercancel=()=>{stroke=null;crop=null;cropping=false;};
async function request(url,options={}){
  const response=await fetch('/api/teach-media/'+url,options);
  const data=await response.json();
  if(response.status===401){location.assign('/portal/');throw new Error('请登录统一门户');}
  if(!response.ok)throw new Error(data.error||'资源操作失败');
  return data;
}
const mediaLimit=64*1024*1024;
let pendingRecording=null, archivingRecording=false;
function archiveDetails(name){
  return {title:$('title').value.trim()||name+' '+new Date().toLocaleString('zh-CN'),category:$('category').value};
}
async function save(blob,name,details=archiveDetails(name)){
  if(!blob)throw new Error('无法生成媒体');
  if(blob.size<12)throw new Error('未采集到有效媒体，请确认画面已播放后重试。');
  if(blob.size>mediaLimit)throw new Error('文件超过 64 MiB，请缩短录制时长或上传较小文件。');
  const args=new URLSearchParams(details);
  const row=await request('upload?'+args,{method:'POST',body:blob,headers:{'Content-Type':blob.type.split(';')[0]}});
  say('已归档 '+row.title+' · '+Math.ceil(row.bytes/1024)+' KB');
  refresh().catch(()=>say('已归档 '+row.title+'，列表刷新失败。'));
  return row;
}
async function archiveRecording(){
  if(!pendingRecording||archivingRecording)return;
  archivingRecording=true;
  $('retry-recording').disabled=true;
  $('record').disabled=true;
  try{
    await save(pendingRecording.blob,'示教录像',pendingRecording.details);
    pendingRecording=null;
    $('retry-recording').hidden=true;
    $('download-recording').hidden=true;
  }catch(error){
    $('retry-recording').hidden=false;
    $('download-recording').hidden=false;
    say('录像已保留在当前页面。归档失败：'+displayError(error));
  }finally{
    archivingRecording=false;
    $('retry-recording').disabled=false;
    $('record').disabled=false;
  }
}
$('retry-recording').onclick=archiveRecording;
$('download-recording').onclick=()=>{
  if(!pendingRecording)return;
  const {blob,details}=pendingRecording;
  const url=URL.createObjectURL(blob);
  const link=document.createElement('a');
  link.href=url;link.download=details.title.replace(/[\\/:*?"<>|]/g,'-')+(blob.type==='video/mp4'?'.mp4':'.webm');
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),3000);
};
let liveRoom=null;
function configureLive(classes,teacher){
  if(!classes?.length){
    if(liveRoom)stopLive('班级访问已变更');
    $('class-live').hidden=true;
    return;
  }
  const select=$('live-class'),previous=select.value;
  select.replaceChildren(...classes.map(row=>new Option(row.title+' · '+row.course,row.id)));
  if(classes.some(row=>String(row.id)===previous)){
    select.value=previous;
  }else if(/^m0[1-7]$/.test(new URLSearchParams(location.search).get('module'))){
    const pharmacy=classes.find(row=>/药物制剂|制药/.test(row.course));
    if(pharmacy)select.value=String(pharmacy.id);
    else select.insertBefore(new Option('请选择授课班级','',true,true),select.firstChild);
  }
  if(liveRoom&&select.value!==liveRoom.id)stopLive('班级访问已变更');
  $('class-live').hidden=false;
  if(liveRoom)return;
  $('live-toggle').textContent=teacher?'共享当前示教画面':'观看本班示教';
  $('live-status').textContent=teacher?'本班学生可观看当前分屏及批注，仅转播画面。':'教师开始共享后即可加入。';
  $('live-toggle').onclick=()=>startLive(teacher);
}
function stopLive(message){
  const room=liveRoom;
  if(!room)return;
  liveRoom=null;
  clearTimeout(room.timer);
  room.controller.abort();
  if(room.stream){
    fetch('/api/teach-media/live/stop?class='+room.id,{
      method:'POST',headers:{'X-Class-Stream':room.stream},keepalive:true
    }).then(response=>{
      if(!response.ok&&response.status!==404)throw Error();
    }).catch(()=>{
      if(!liveRoom)$('live-status').textContent='已停止发送，服务器将在最后一帧后 12 秒内清除画面。';
    });
  }
  if($('live-view').open)$('live-view').close();
  $('live-picture').getContext('2d').clearRect(0,0,canvas.width,canvas.height);
  $('live-toggle').textContent=room.label;
  $('live-toggle').disabled=false;
  $('live-toggle').onclick=()=>startLive(room.teacher);
  $('live-class').disabled=false;
  $('live-status').textContent=message;
}
async function shareFrame(room){
  const signal=room.controller.signal;
  const route='live/frame?class='+room.id;
  try{
    if(room.teacher){
      const frame=await toBlob(canvas,'image/jpeg',.74);
      if(!frame)throw Error('未能采集示教画面');
      await request(route,{method:'POST',body:frame,signal,headers:{'X-Class-Stream':room.stream}});
      if(liveRoom===room)$('live-status').textContent='正在共享分屏及批注，仅本班可见。';
    }else{
      const response=await fetch('/api/teach-media/'+route,{cache:'no-store',signal});
      if(!response.ok)throw Error((await response.json()).error||'示教画面暂不可用');
      const image=await createImageBitmap(await response.blob());
      try{
        if(liveRoom!==room)return;
        const picture=$('live-picture');
        picture.getContext('2d').drawImage(image,0,0);
        picture.dataset.frame=response.headers.get('X-Frame-Number');
        if(!$('live-view').open)$('live-view').showModal();
      }finally{image.close();}
    }
    if(liveRoom===room)room.timer=setTimeout(()=>shareFrame(room),200);
  }catch(error){
    if(liveRoom===room)stopLive(error.message||'画面连接中断，请重新加入');
  }
}
async function startLive(teacher){
  if(liveRoom||collection)return;
  if(teacher&&!visibleSlots().some(i=>slots[i].media)){
    $('live-status').textContent='请先打开示教视频、图片或摄像头。';
    return;
  }
  const select=$('live-class'),button=$('live-toggle');
  if(!select.value){
    $('live-status').textContent='请先选择本次示教班级。';
    return;
  }
  const room={teacher,id:select.value,label:button.textContent,controller:new AbortController()};
  liveRoom=room;
  select.disabled=true;
  button.disabled=true;
  $('live-status').textContent='正在连接本班示教…';
  try{
    if(teacher){
      const info=await request('live/start?class='+room.id,{method:'POST',signal:room.controller.signal});
      room.stream=info.stream;
    }else{
      $('live-title').textContent=select.selectedOptions[0].text;
      $('live-status').textContent='正在观看本班示教';
    }
    if(liveRoom!==room)return;
    button.textContent=teacher?'停止共享':'退出观看';
    button.disabled=false;
    button.onclick=()=>stopLive(teacher?'已停止共享':'已退出观看');
    await shareFrame(room);
  }catch(error){
    if(liveRoom===room)stopLive(error.message);
  }
}
$('live-close').onclick=()=>stopLive('已退出观看');
$('live-view').oncancel=()=>stopLive('已退出观看');
async function refresh(){
  const trash=$('archive-trash').checked;
  const {items,assignmentInbox,canMonitor,classrooms}=await request(trash?'catalog?trash=1':'catalog');
  if($('archive-trash').checked!==trash)return;
  configureLive(classrooms,assignmentInbox);
  $('collect-panel').hidden=!assignmentInbox||!classrooms?.length;
  archive=items;
  $('runtime-monitor').hidden=!canMonitor;
  $('submitter-filter').hidden=!assignmentInbox||trash;
  const picker=$('submitter'), prior=picker.value;
  const submitters=new Map(items.filter(row=>row.submitter).map(row=>[row.owner,row.submitter]));
  picker.replaceChildren(new Option('全部学生',''),...[...submitters.entries()].map(([id,name])=>new Option(name,id)));
  if(submitters.has(Number(prior)))picker.value=prior;
  renderArchive();
}
const runtime=$('runtime-monitor'),runtimeValues=$('runtime-values');
let runtimeTimer, runtimeReading=false;
async function readRuntime(){
  if(!runtime.open||runtimeReading)return;
  runtimeReading=true;
  try{
    const response=await fetch('/api/teaching/runtime-status',{cache:'no-store'});
    const state=await response.json();
    if(!response.ok)throw new Error(state.error||'无法读取平台状态');
    const gib=value=>(value/1024**3).toFixed(1);
    const percent=(used,total)=>Math.round(used/total*100)+'%';
    const warn=state.disk_free<Number($('disk-limit').value)*1024**3;
    const memory=state.memory_total?' · 系统内存 '+percent(state.memory_used,state.memory_total):'';
    runtimeValues.textContent='平台进程 CPU '+state.cpu_process_percent+'%'+memory+
      ' · 项目磁盘可用 '+gib(state.disk_free)+' / '+gib(state.disk_total)+' GiB'+(warn?' · 低于空间告警阈值':'');
    runtimeValues.dataset.warning=String(warn);
  }catch(error){
    runtimeValues.textContent=displayError(error);
    runtimeValues.dataset.warning='false';
  }finally{
    runtimeReading=false;
  }
}
runtime.ontoggle=()=>{
  clearInterval(runtimeTimer);
  if(runtime.open){readRuntime();runtimeTimer=setInterval(readRuntime,5000);}
};
$('disk-limit').onchange=readRuntime;
function renderArchive(){
  const list=$('archive-list'),term=$('search').value.trim().toLowerCase();
  const kind=$('archive-kind').value,trash=$('archive-trash').checked;
  const categories={lecture:'课堂资源',practice:'实训资料',assignment:'作业提交'};
  list.replaceChildren();
  const submitter=$('submitter').value;
  let lastDate='';
  for(const row of archive.filter(row=>(!submitter||String(row.owner)===submitter)
    &&(!kind||row.mime.startsWith(kind+'/'))
    &&[row.title,row.category,row.submitter||''].join(' ').toLowerCase().includes(term))){
    const date=new Date(row.created).toLocaleDateString('zh-CN');
    if(date!==lastDate){
      const heading=document.createElement('li');
      heading.className='archive-date';
      heading.textContent=date;
      list.append(heading);
      lastDate=date;
    }
    const item=document.createElement('li'),label=document.createElement('span');
    const isImage=row.mime.startsWith('image/');
    label.className='archive-label';
    label.textContent=[row.title,categories[row.category],isImage?'图片':'视频',row.submitter].filter(Boolean).join(' · ');
    item.append(label);
    const addButton=(title,action)=>{
      const button=document.createElement('button');
      button.textContent=title;
      button.onclick=handled(action);
      item.append(button);
    };
    if(trash)addButton('还原',()=>manageArchive(row,{action:'restore'},'已还原'));
    else{
      addButton('在当前画面打开',()=>mediaSource('/api/teach-media/file/'+row.id,row.title,isImage?'img':'video'));
      const download=document.createElement('a');
      download.href='/api/teach-media/download/'+row.id;
      download.textContent='下载';
      item.append(download);
      if(row.editable){
        addButton('改名 / 移动分类',()=>openArchiveForm(row,'edit'));
        addButton('复制',()=>openArchiveForm(row,'copy'));
        addButton('移入回收站',()=>manageArchive(row,{action:'trash'},'已移入回收站'));
      }
    }
    list.append(item);
  }
  if(!list.childElementCount){
    const empty=document.createElement('li');
    empty.textContent=trash?'回收站暂无匹配资源':'暂无匹配资源';
    list.append(empty);
  }
}
let editingArchive;
function openArchiveForm(row,action){
  const copying=action==='copy';
  editingArchive={row,action};
  $('archive-edit-title').textContent=copying?'复制归档':'改名或移动分类';
  $('archive-title').value=copying?row.title.slice(0,97)+' 副本':row.title;
  $('archive-category').value=row.category;
  $('archive-error').textContent='';
  $('archive-edit').showModal();
}
async function manageArchive(row,details,label){
  const result=await request('manage/'+row.id,{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(details)
  });
  say(label+' · '+result.title);
  await refresh();
}
$('archive-form').onsubmit=async event=>{
  event.preventDefault();
  const {row,action}=editingArchive;
  $('archive-save').disabled=true;
  try{
    await manageArchive(row,{action,title:$('archive-title').value,category:$('archive-category').value},
      action==='copy'?'已复制':'已保存');
    $('archive-edit').close();
  }catch(error){
    $('archive-error').textContent=displayError(error);
  }finally{
    $('archive-save').disabled=false;
  }
};
$('archive-cancel').onclick=()=>$('archive-edit').close();
$('archive-trash').onchange=handled(()=>refresh());
$('archive-kind').onchange=renderArchive;
const toBlob=(target,type)=>new Promise(resolve=>target.toBlob(resolve,type,.90));
async function snapshot(bounds){
  paint();
  const target=document.createElement('canvas');
  target.width=bounds.w;target.height=bounds.h;
  target.getContext('2d').drawImage(canvas,bounds.x,bounds.y,bounds.w,bounds.h,0,0,bounds.w,bounds.h);
  await save(await toBlob(target,'image/jpeg'),'示教截图');
}
function recordingType(){
  if(typeof MediaRecorder==='undefined')throw new Error('浏览器无法录制');
  const candidates=['video/mp4;codecs=avc1.42001E,mp4a.40.2','video/mp4','video/webm'];
  const mimeType=candidates.find(type=>MediaRecorder.isTypeSupported(type));
  if(!mimeType)throw new Error('浏览器缺少可用的录像格式');
  return mimeType;
}
let collection=null;
const collectedClips=[];
function showCollectionSources(){
  const choices=$('collect-sources');
  const selectedIds=new Set([...choices.querySelectorAll('input:checked')].map(node=>node.value));
  const options=[];
  for(const index of visibleSlots()){
    const slot=slots[index];
    if(slot.media?.tagName!=='VIDEO')continue;
    const label=document.createElement('label'),input=document.createElement('input');
    input.type='checkbox';
    input.value=String(index);
    input.checked=!selectedIds.size||selectedIds.has(input.value);
    label.append(input,sourceLabels[index]+' · '+slot.label);
    options.push(label);
  }
  choices.replaceChildren(...options);
  if(!options.length)choices.textContent='请先打开视频源，多路收取请先选择双路对比或多路布局。';
}
async function submitCollection(){
  const pending=collectedClips.filter(item=>!item.saved);
  for(const item of pending){
    try{
      const row=await save(item.blob,'实训作业',item.details);
      item.saved=true;
      item.blob=null;
      item.label.textContent=row.title+' · 已归档';
    }catch(error){
      item.label.textContent=item.details.title+' · 归档失败，'+displayError(error);
    }
  }
  const failed=collectedClips.filter(item=>!item.saved).length;
  $('collect-retry').hidden=!failed;
  $('collect-start').disabled=!!failed;
  if(failed)$('collect-status').textContent=failed+' 路未归档，请在离开页面前重试。';
}
async function collectWork(){
  if(collection||collectedClips.some(item=>!item.saved))return;
  if(recording||archivingRecording||liveRoom)throw Error('请先结束当前录像或课堂共享。');
  const seconds=Number($('collect-duration').value);
  const indexes=[...$('collect-sources').querySelectorAll('input:checked')].map(node=>Number(node.value));
  const group=$('live-class');
  if(!group.value)throw Error('请先选择收取作业的班级。');
  if(pendingRecording)throw Error('请先完成上一段录像的归档。');
  if(!Number.isInteger(seconds)||seconds<1||seconds>180)throw Error('请设置 1 至 180 秒的录制时长。');
  if(!indexes.length||indexes.some(i=>!visibleSlots().includes(i)||slots[i].media?.tagName!=='VIDEO')){
    showCollectionSources();
    throw Error('请勾选当前可见的视频源。');
  }
  const mimeType=recordingType();
  const batch=crypto.randomUUID().replaceAll('-','');
  const results=$('collect-results');
  results.replaceChildren();
  collectedClips.length=0;
  const jobs=[];
  $('collect-start').disabled=true;
  $('collect-stop').hidden=false;
  $('collect-fields').disabled=true;
  $('record').disabled=true;
  $('live-class').disabled=true;
  document.querySelector('.sources').inert=true;
  lockLayout(true);
  let timer;
  function finish(){
    for(const job of jobs)if(job.rec.state!=='inactive')job.rec.stop();
  }
  try{
    for(const index of indexes){
      const bounds=box(index);
      const copy=document.createElement('canvas');
      copy.width=bounds.w;
      copy.height=bounds.h;
      const stream=copy.captureStream(15);
      const job={bounds,copy,stream,slot:slots[index],video:slots[index].media};
      jobs.push(job);
      const rec=new MediaRecorder(stream,{mimeType,videoBitsPerSecond:1000000});
      job.rec=rec;
      const label=document.createElement('li');
      results.append(label);
      const title=group.selectedOptions[0].text.split(' · ')[0].slice(0,20)+' · '+sourceLabels[index]+' · '+job.slot.label.slice(0,36);
      label.textContent=title+' · 正在录制';
      const chunks=[];
      job.done=new Promise(resolve=>{
        rec.ondataavailable=event=>{if(event.data.size)chunks.push(event.data);};
        rec.onerror=()=>{job.failed=true;};
        rec.onstop=()=>{
          const blob=new Blob(chunks,{type:mimeType.split(';')[0]});
          if(job.failed||job.slot.media!==job.video||blob.size<12){
            label.textContent=title+' · 视频源中断或编码失败，请重新收取';
          }else{
            const details={category:'assignment',title,collection:batch,class_id:group.value,
              channel:String(index+1),upload_token:crypto.randomUUID().replaceAll('-','')};
            collectedClips.push({details,blob,label});
          }
          resolve();
        };
      });
    }
    collection=jobs;
    for(const job of jobs)job.rec.start(1000);
    $('collect-status').textContent='正在收取 '+jobs.length+' 路画面，最长 '+seconds+' 秒。';
    $('collect-stop').onclick=finish;
    timer=setTimeout(finish,seconds*1000);
    await Promise.all(jobs.map(job=>job.done));
    $('collect-stop').hidden=true;
    $('collect-status').textContent='已录制 '+collectedClips.length+' / '+jobs.length+' 路。';
    await submitCollection();
  }finally{
    clearTimeout(timer);
    for(const job of jobs){
      if(job.rec?.state==='recording')job.rec.stop();
      job.stream.getTracks().forEach(track=>track.stop());
    }
    collection=null;
    $('collect-fields').disabled=false;
    $('collect-start').disabled=collectedClips.some(item=>!item.saved);
    $('collect-stop').hidden=true;
    $('record').disabled=false;
    $('live-class').disabled=!!liveRoom;
    document.querySelector('.sources').inert=false;
    lockLayout(false);
  }
}
$('collect-panel').ontoggle=()=>{if(!collection)showCollectionSources();};
$('collect-update').onclick=showCollectionSources;
$('collect-start').onclick=async()=>{
  try{await collectWork();}catch(error){$('collect-status').textContent=error.message;}
};
$('collect-retry').onclick=async()=>{
  $('collect-retry').disabled=true;
  try{
    await submitCollection();
    if($('collect-retry').hidden)$('collect-status').textContent='重试完成，已归档全部可用录像。';
  }finally{$('collect-retry').disabled=false;}
};
async function record(){
  if(collection)return;
  if(archivingRecording)return;
  if(recording){recording.rec.stop();return;}
  if(pendingRecording){
    if(!window.confirm('当前录像尚未归档。是否放弃该录像并开始新的录制？'))return;
    pendingRecording=null;
    $('retry-recording').hidden=true;
    $('download-recording').hidden=true;
  }
  const seconds=Number($('duration').value);
  if(!Number.isInteger(seconds)||seconds<1||seconds>180)throw new Error('请输入 1 至 180 秒的录制时长');
  const mimeType=recordingType();
  const visible=visibleSlots();
  const one=$('tracks').value==='one'||visible.length===1;
  const index=visible.includes(Number($('active').value))?Number($('active').value):visible[0];
  const sourceBox=box(index);
  const copy=one&&visible.length>1?Object.assign(document.createElement('canvas'),{width:sourceBox.w,height:sourceBox.h}):null;
  const stream=(copy||canvas).captureStream(20);
  const sources=(one?[index]:visible).map(index=>slots[index]);
  const audioTracks=[...new Set(sources.flatMap(slot=>slot.stream?.getAudioTracks()||[]))];
  const captures=[];
  function releaseRecording(){
    stream.getTracks().forEach(track=>track.stop());
    captures.forEach(source=>source.getTracks().forEach(track=>track.stop()));
    audioContext?.close().catch(()=>{});
  }
  const token=Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join('');
  const details={...archiveDetails('示教录像'),upload_token:token};
  let audioContext,rec;
  try{
    for(const {media,stream:camera} of sources){
      if(camera||media?.tagName!=='VIDEO'||media.muted||!media.volume)continue;
      if(!media.captureStream)throw Error('当前浏览器无法收录本地视频原声，请静音或更换浏览器。');
      const capture=media.captureStream();
      captures.push(capture);
      capture.getVideoTracks().forEach(track=>track.stop());
      audioTracks.push(...capture.getAudioTracks());
    }
    if(audioTracks.length>1||(captures.length&&audioTracks.length)){
      audioContext=new AudioContext({sampleRate:48000});
      const mixed=audioContext.createMediaStreamDestination();
      for(const track of audioTracks){
        const input=audioContext.createMediaStreamSource(new MediaStream([track]));
        const gain=audioContext.createGain();
        gain.gain.value=1/audioTracks.length;
        input.connect(gain).connect(mixed);
      }
      await audioContext.resume();
      stream.addTrack(mixed.stream.getAudioTracks()[0]);
    }else if(audioTracks.length)stream.addTrack(audioTracks[0].clone());
    rec=new MediaRecorder(stream,{mimeType,videoBitsPerSecond:1400000});
  }catch(error){
    releaseRecording();
    throw error;
  }
  const chunks=[];
  let timer,encodingError;
  recording={rec,copy,crop:sourceBox,started:performance.now()};
  $('record').textContent='停止并保存';lockLayout(true);
  rec.ondataavailable=event=>{if(event.data.size)chunks.push(event.data);};
  rec.onstop=()=>{
    clearTimeout(timer);
    releaseRecording();
    recording=null;$('record').textContent='开始录像';$('clock').textContent='';
    lockLayout(false);
    if(encodingError){say(encodingError);return;}
    const type=(chunks[0]?.type||rec.mimeType||mimeType).split(';')[0].trim().toLowerCase();
    const blob=new Blob(chunks,{type});
    if(blob.size<12){say('浏览器未生成可归档的视频，请确认视频源正在播放后再录制。');return;}
    pendingRecording={blob,details};
    archiveRecording();
  };
  rec.onerror=event=>{
    encodingError='录像编码失败，请检查音视频源。'+(event.error?.message||'');
    say(encodingError);
  };
  try{rec.start(1000);}
  catch(error){
    releaseRecording();
    recording=null;$('record').textContent='开始录像';
    lockLayout(false);
    throw error;
  }
  timer=setTimeout(()=>{if(rec.state==='recording')rec.stop();},seconds*1000);
  const format=mimeType.startsWith('video/mp4')?'MP4 视频':'WebM 视频';
  say('正在录制 · '+format+(audioTracks.length?' · 收录 '+audioTracks.length+' 路声音':' · 无声画面'));
}
function handled(fn){
  return async event=>{try{await fn(event);}catch(error){say(displayError(error));}};
}
function lockLayout(locked){
  for(const id of ['active','mosaic','focus-source'])$(id).disabled=locked;
  for(const id of ['layout','view-layout','hide-secondary'])$(id).disabled=locked||!!mosaic()||focused;
  $('swap-views').disabled=locked||!split||!!mosaic()||focused;
}
async function loadPharmaSources(){
  const module=new URLSearchParams(location.search).get('module');
  if(!/^m0[1-7]$/.test(module))return;
  $('pharma-source').hidden=false;
  $('pharma-course').textContent='正在加载本课资源…';
  try{
    const response=await fetch('/api/pharma/course?module='+module);
    const course=await response.json();
    if(!response.ok)throw Error(course.error||'本课资料暂不可用');
    $('pharma-course').textContent=course.name;
    for(const [id,src] of [['pharma-lesson',course.lessonVideo],['pharma-practice',course.practiceVideo]]){
      const button=$(id);
      if(!src){
        button.textContent+='（缺少资源）';
        continue;
      }
      button.disabled=false;
      button.onclick=handled(()=>mediaSource(src,course.name+' · '+button.textContent.slice(2),'video'));
    }
  }catch(error){
    $('pharma-course').textContent='课程载入失败，请刷新重试。';
    say(displayError(error));
  }
}
loadPharmaSources();
$('sample').onclick=handled(()=>mediaSource('/assets/teaching/ct-simulation.webm','本地 CT 示教视频','video'));
$('mri-sample').onclick=handled(()=>mediaSource('/assets/teaching/mri-observation.webm','本地 MRI 示教视频','video'));
$('disconnect').onclick=()=>{
  if(desktopShare?.screen===selected()){restoreDesktopSource();return;}
  const slot=selected();
  slot.sourceVersion=++sourceRequests;
  detach(slot);
  Object.assign(slot,{media:null,label:'尚未选择视频源',url:null,stream:null,frozen:null,strokes:[],undo:[]});
  controls();
  say('所选视频源已断开。');
};
async function captureDevices(){
  const api=navigator.mediaDevices;
  if(!api?.enumerateDevices)return;
  const input=$('capture-device'),old=input.value;
  const devices=(await api.enumerateDevices()).filter(device=>device.kind==='videoinput'&&device.deviceId);
  input.replaceChildren(new Option('系统默认摄像头',''),...devices.map((device,index)=>
    new Option(device.label||'摄像头 '+(index+1),device.deviceId)));
  if(devices.some(device=>device.deviceId===old))input.value=old;
}
$('camera').onclick=handled(async()=>{
  if(!navigator.mediaDevices?.getUserMedia)throw new Error('摄像头需要可用的安全访问地址。');
  const slot=selected(),id=$('capture-device').value;
  const stream=await navigator.mediaDevices.getUserMedia({video:id?{deviceId:{exact:id}}:true,audio:true});
  await mediaSource(null,stream.getVideoTracks()[0]?.label||'本机摄像头','video',stream,slot);
  await captureDevices();
});
$('desktop-share').onclick=handled(async()=>{
  if(desktopShare){restoreDesktopSource();return;}
  if(!navigator.mediaDevices?.getDisplayMedia)throw new Error('此浏览器不支持桌面采集。');
  const button=$('desktop-share');
  const prior=selected(),version=prior.sourceVersion;
  button.disabled=true;
  try{
    const stream=await navigator.mediaDevices.getDisplayMedia({video:true,audio:true});
    if(!slots.includes(prior)||prior.sourceVersion!==version){
      stream.getTracks().forEach(track=>track.stop());
      throw new Error('原示教画面已切换，请重新选择共享画面。');
    }
    const screen=emptySlot();
    await mediaSource(null,'电脑桌面共享','video',stream,screen);
    const position=slots.indexOf(prior);
    if(position<0||prior.sourceVersion!==version){detach(screen);return;}
    slots[position]=screen;
    desktopShare={prior,screen};
    const track=stream.getVideoTracks()[0];
    track.addEventListener('ended',()=>{if(desktopShare?.screen===screen)restoreDesktopSource();},{once:true});
    if(track.readyState!=='live'){restoreDesktopSource();return;}
    button.textContent='返回示教画面';
    button.setAttribute('aria-pressed','true');
    controls();
  }finally{button.disabled=false;}
});
$('play-source').onclick=handled(async()=>{
  const {media}=selected();
  if(media.paused)await media.play();else media.pause();
});
$('seek-source').oninput=event=>{selected().media.currentTime=Number(event.target.value);};
$('local').onchange=handled(event=>{
  const file=event.target.files[0];
  if(file)return mediaSource(file,file.name,file.type.startsWith('image')?'img':'video');
});
$('upload').onchange=handled(async event=>{
  const file=event.target.files[0];
  try{if(file)await save(file,file.name);}finally{event.target.value='';}
});
$('search').oninput=renderArchive;$('submitter').onchange=renderArchive;
function gridChanged(){
  const count=mosaic()||2;
  for(const option of $('active').options)option.disabled=Number(option.value)>=count;
  if(Number($('active').value)>=count)$('active').value='0';
  $('focus-source').textContent=focused?'恢复原布局':'单独查看当前画面';
  if(!mosaic()&&split&&$('hide-secondary').checked&&!focused)$('active').value='0';
  lockLayout(false);
  controls();
}
$('mosaic').onchange=()=>{focused=false;gridChanged();};
$('focus-source').onclick=()=>{focused=!focused;gridChanged();};
$('layout').onclick=()=>{
  split=!split;
  $('layout').textContent=split?'返回单路':'双路对比';
  $('swap-views').disabled=!split;
  if(split&&$('hide-secondary').checked){$('active').value='0';controls();}
};
$('swap-views').onclick=()=>{
  [slots[0],slots[1]]=[slots[1],slots[0]];
  controls();
};
const preview=$('preview');
function expandedPreview(){
  return document.fullscreenElement===preview||preview.classList.contains('expanded');
}
function fullscreenControls(){
  $('preview-exit').hidden=!expandedPreview();
  if(expandedPreview()||annotationPanel.classList.contains('floating'))floatAnnotations(true);
}
async function toggleFullscreen(){
  if(document.fullscreenElement===preview){
    await document.exitFullscreen();
  }else if(preview.classList.contains('expanded')){
    preview.classList.remove('expanded');
    $('fullscreen').focus();
    fullscreenControls();
  }else{
    try{
      await preview.requestFullscreen();
    }catch{
      preview.classList.add('expanded');
      fullscreenControls();
      $('preview-exit').focus();
    }
  }
}
$('fullscreen').onclick=handled(toggleFullscreen);
$('preview-exit').onclick=handled(toggleFullscreen);
$('undo').onclick=()=>{const slot=selected();if(slot.undo.length)slot.strokes=slot.undo.pop();};
$('clear').onclick=()=>{const slot=selected();remember(slot);slot.strokes=[];};
$('hide-secondary').onchange=()=>{
  if(split&&$('hide-secondary').checked){$('active').value='0';controls();}
};
$('active').onchange=()=>{
  if(!mosaic()&&split&&$('active').value==='1')$('hide-secondary').checked=false;
  controls();
};
$('tool').onchange=()=>{$('caption-field').hidden=$('tool').value!=='text';};
const annotationPanel=$('annotations'),annotationHome=annotationPanel.parentElement;
const annotationHandle=$('move-annotations');
let panelDrag;
function moveAnnotations(x,y){
  const {width,height}=annotationPanel.getBoundingClientRect();
  annotationPanel.style.left=Math.max(0,Math.min(x,window.innerWidth-width))+'px';
  annotationPanel.style.top=Math.max(0,Math.min(y,window.innerHeight-height))+'px';
}
function floatAnnotations(floating){
  const {left,top}=annotationPanel.getBoundingClientRect();
  annotationPanel.classList.toggle('floating',floating);
  $('float-annotations').textContent=floating?'停靠':'悬浮';
  $('float-annotations').setAttribute('aria-pressed',floating);
  annotationHandle.hidden=!floating;
  if(floating){
    (expandedPreview()?preview:document.body).append(annotationPanel);
    moveAnnotations(left,top);
  }else{
    annotationHome.append(annotationPanel);
    annotationPanel.style.removeProperty('left');
    annotationPanel.style.removeProperty('top');
  }
}
$('float-annotations').onclick=()=>{
  floatAnnotations(!annotationPanel.classList.contains('floating'));
  $('float-annotations').focus();
};
annotationHandle.onpointerdown=event=>{
  if(event.button!==0)return;
  const {left,top}=annotationPanel.getBoundingClientRect();
  panelDrag={x:event.clientX-left,y:event.clientY-top};
  annotationHandle.setPointerCapture(event.pointerId);
};
annotationHandle.onpointermove=event=>{
  if(panelDrag)moveAnnotations(event.clientX-panelDrag.x,event.clientY-panelDrag.y);
};
annotationHandle.onlostpointercapture=()=>{panelDrag=null;};
annotationHandle.onkeydown=event=>{
  const delta={ArrowLeft:[-20,0],ArrowRight:[20,0],ArrowUp:[0,-20],ArrowDown:[0,20]}[event.key];
  if(!delta)return;
  event.preventDefault();
  const {left,top}=annotationPanel.getBoundingClientRect();
  moveAnnotations(left+delta[0],top+delta[1]);
};
document.addEventListener('fullscreenchange',fullscreenControls);
document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&preview.classList.contains('expanded'))toggleFullscreen();
});
window.addEventListener('resize',()=>{
  if(!annotationPanel.classList.contains('floating'))return;
  const {left,top}=annotationPanel.getBoundingClientRect();
  moveAnnotations(left,top);
});
$('mirror').onclick=()=>{const slot=selected();slot.mirror=!slot.mirror;controls();};
$('flip').onclick=()=>{const slot=selected();slot.flip=!slot.flip;controls();};
$('rotate').onclick=()=>{const slot=selected();slot.angle=(slot.angle+180)%360;controls();};
$('resolution').onchange=handled(async event=>{
  const slot=selected();
  const track=slot.stream?.getVideoTracks()[0];
  if(!track)return;
  const height=Number(event.target.value);
  try{
    await track.applyConstraints(height?{width:{ideal:Math.round(height*16/9)},height:{ideal:height}}:{});
    slot.resolution=height?String(height):null;
    const settings=track.getSettings();
    const actual=settings.width+' × '+settings.height;
    say(height&&settings.height!==height?'当前设备返回 '+actual+'，所选 '+height+'p 未生效。'
      :'摄像头当前分辨率 '+actual);
  }finally{controls();}
});
$('zoom').oninput=event=>{
  const slot=selected();
  slot.zoom=Number(event.target.value);
  if(slot.zoom===1)slot.x=slot.y=0;
};
$('freeze').onclick=()=>{
  const slot=selected();
  if(slot.frozen)slot.frozen=null;
  else if(slot.media){
    const source=slot.media;
    const still=document.createElement('canvas');
    still.width=source.videoWidth||source.naturalWidth;
    still.height=source.videoHeight||source.naturalHeight;
    if(still.width&&still.height){still.getContext('2d').drawImage(source,0,0);slot.frozen=still;}
  }
  controls();
};
$('snapshot').onclick=handled(()=>{
  const visible=visibleSlots(),index=Number($('active').value);
  return snapshot(box(visible.includes(index)?index:visible[0]));
});
$('region').onclick=()=>{cropping=true;crop=null;say('在画面上拖动选择截图区域');};
$('record').onclick=handled(async()=>{
  const button=$('record');button.disabled=true;
  try{await record();}finally{button.disabled=false;}
});
window.addEventListener('pagehide',()=>{
  stopLive('已离开示教');
  if(desktopShare)detach(desktopShare.prior);
  slots.forEach(detach);
});
navigator.mediaDevices?.addEventListener('devicechange',()=>captureDevices().catch(error=>say(displayError(error))));
captureDevices().catch(()=>{});
gridChanged();
const workspace=document.querySelector('main');
workspace.inert=false;
workspace.setAttribute('aria-busy','false');
say('请选择教学视频或摄像头。');
refresh().catch(error=>say(displayError(error)));
requestAnimationFrame(frame);
