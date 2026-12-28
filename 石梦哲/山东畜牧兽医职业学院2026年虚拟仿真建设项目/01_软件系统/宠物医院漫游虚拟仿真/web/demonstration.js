import {displayError} from './display-names.js';
import {mountArchive} from './demo-archive.js';

const MAX_RECORD_MS=5*60*1000;
const MAX_RECORD_BYTES=120*1024*1024;

function button(label,action,disabled=false){
  const node=document.createElement('button');
  node.type='button';
  node.textContent=label;
  node.disabled=disabled;
  node.onclick=action;
  return node;
}
function saveBlob(blob,name){
  const link=document.createElement('a');
  const url=URL.createObjectURL(blob);
  link.download=name;
  link.href=url;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}


function comparisons(body,primary,dialog,notice){
  const stage=document.createElement('div');
  stage.className='demo-stage';
  const slot=document.createElement('div');
  const secondary=document.createElement('div');
  const secondaryMedia=document.createElement('div');
  secondary.append(secondaryMedia);
  slot.className=secondary.className='demo-slot';
  secondary.hidden=true;
  stage.append(slot,secondary);
  slot.append(primary);
  const toolbar=document.createElement('div');
  toolbar.className='action-row';
  const imageFile=document.createElement('input');
  imageFile.type='file';
  imageFile.accept='image/*,video/*';
  imageFile.setAttribute('aria-label','本地对照图片或视频');
  let mediaURL,otherStream,selectedCamera,other;
  const resolution=document.createElement('select');
  resolution.setAttribute('aria-label','第二路分辨率');
  for(const [v,l] of [['720','第二路 720p'],['1080','第二路 1080p'],['480','第二路 480p']]){
    const option=document.createElement('option');option.value=v;option.textContent=l;resolution.append(option);
  }
  const transform=document.createElement('select');
  transform.setAttribute('aria-label','第二路画面变换');
  for(const [v,l] of [['1,1','第二路原始'],['-1,1','第二路水平镜像'],['1,-1','第二路垂直镜像'],['-1,-1','第二路旋转180°']]){
    const option=document.createElement('option');option.value=v;option.textContent=l;transform.append(option);
  }
  transform.onchange=()=>{if(other)other.style.transform='scale('+transform.value+')';};
  resolution.onchange=async()=>{
    const track=otherStream?.getVideoTracks()[0];
    if(!track)return;
    const [width,height]=({'720':[1280,720],'1080':[1920,1080],'480':[640,480]})[resolution.value];
    try{await track.applyConstraints({width:{ideal:width},height:{ideal:height}});}
    catch(error){notice.textContent='第二路分辨率调整失败：'+displayError(error);}
  };
  const hide=button('收起或恢复次画面',()=>{
    if(!other)return;
    secondary.hidden=!secondary.hidden;
    stage.classList.toggle('has-comparison',!secondary.hidden);
  });
  function reset(){
    otherStream?.getTracks().forEach(track=>track.stop());
    otherStream=null;
    if(other instanceof HTMLMediaElement){other.pause();other.srcObject=null;other.removeAttribute('src');other.load();}
    if(mediaURL)URL.revokeObjectURL(mediaURL);
    mediaURL=null;
    other=null;
    secondaryMedia.replaceChildren();
    secondary.hidden=true;
    stage.classList.remove('has-comparison');
  }
  function display(node){
    other=node;
    transform.onchange();
    secondaryMedia.replaceChildren(node);
    secondary.hidden=false;
    stage.classList.add('has-comparison');
  }
  imageFile.onchange=()=>{
    const file=imageFile.files[0];
    if(!file)return;
    imageFile.value='';
    if(!/^image\/(jpeg|png|webp|gif)$|^video\/(mp4|webm|quicktime)$/i.test(file.type)){
      notice.textContent='请选择 JPG、PNG、WebP、GIF 或 MP4、WebM、MOV。';return;
    }
    reset();
    mediaURL=URL.createObjectURL(file);
    const node=document.createElement(file.type.startsWith('image/')?'img':'video');
    if(node instanceof HTMLVideoElement){node.controls=true;node.playsInline=true;}
    else node.alt='本地对照图片';
    node.onerror=()=>{notice.textContent='浏览器无法解码选中的对照资料。';};
    node.src=mediaURL;
    display(node);
  };
  const pick=document.createElement('select');
  pick.setAttribute('aria-label','第二路摄像头');
  async function refresh(primaryId){
    selectedCamera=primaryId;
    try{
      const rows=await navigator.mediaDevices.enumerateDevices();
      pick.replaceChildren();
      for(const [i,row] of rows.filter(row=>row.kind==='videoinput'&&row.deviceId&&row.deviceId!==selectedCamera).entries()){
        const item=document.createElement('option');item.value=row.deviceId;item.textContent=row.label||'摄像头 '+(i+1);pick.append(item);
      }
      start.disabled=!pick.options.length;
    }catch{start.disabled=true;}
  }
  let generation=0;
  const start=button('开启第二路',async()=>{
    if(!pick.value)return;
    const id=++generation;
    start.disabled=true;
    reset();
    try{
      const [width,height]=({'720':[1280,720],'1080':[1920,1080],'480':[640,480]})[resolution.value];
      const actual=await navigator.mediaDevices.getUserMedia({video:{deviceId:{exact:pick.value},
        width:{ideal:width},height:{ideal:height}},audio:false});
      if(!dialog.open||id!==generation){actual.getTracks().forEach(t=>t.stop());return;}
      otherStream=actual;
      const node=document.createElement('video');
      node.playsInline=node.autoplay=node.muted=true;
      node.srcObject=actual;
      display(node);
      await node.play();
    }catch(error){if(id===generation){reset();notice.textContent='第二路未开启：'+displayError(error);}}
    finally{if(id===generation)start.disabled=!pick.options.length;}
  },true);
  const side=document.createElement('select');
  side.setAttribute('aria-label','主画面位置');
  for(const [v,l] of [['left','主画面在左'],['center','主画面居中'],['right','主画面在右']]){
    const option=document.createElement('option');option.value=v;option.textContent=l;side.append(option);
  }
  side.onchange=()=>{stage.dataset.side=side.value;};
  const fullOther=button('对照画面全屏',()=>{
    if(other)secondary.requestFullscreen().catch(error=>{notice.textContent=displayError(error);});
  });
  toolbar.append(imageFile,pick,resolution,transform,start,side,hide,fullOther,button('关闭对照',()=>{generation++;reset();start.disabled=!pick.options.length;}));
  dialog.addEventListener('close',()=>{generation++;reset();},{once:true});
  body.append(toolbar,stage);
  return {stage,slot,secondary,refresh,secondarySource:()=>other,secondaryTransform:()=>transform.value.split(',').map(Number)};
}

function annotation(layer,source,dialog,notice,output){
  const canvas=document.createElement('canvas');
  canvas.className='demo-annotation';
  canvas.width=960;canvas.height=540;
  canvas.hidden=true;
  layer.append(canvas);
  const context=canvas.getContext('2d');
  const tools=document.createElement('div');
  tools.className='action-row';
  const mode=document.createElement('select');
  mode.setAttribute('aria-label','批注工具');
  for(const [key,name] of [['pen','画笔'],['marker','荧光笔'],['rect','矩形'],['oval','椭圆'],
    ['arrow','箭头'],['text','文字'],['blur','局部虚化'],['erase','橡皮']]){
    const opt=document.createElement('option');opt.value=key;opt.textContent=name;mode.append(opt);
  }
  const color=document.createElement('input');
  color.type='color';color.value='#d32f2f';color.setAttribute('aria-label','批注颜色');
  const width=document.createElement('input');
  width.type='range';width.min='2';width.max='22';width.value='5';width.setAttribute('aria-label','笔迹粗细');
  const label=document.createElement('input');
  label.maxLength=60;label.placeholder='文字批注内容';label.setAttribute('aria-label','文字批注');
  let strokes=[],active=null,frozen;
  function point(e){
    const bounds=canvas.getBoundingClientRect();
    return [(e.clientX-bounds.left)*canvas.width/bounds.width,(e.clientY-bounds.top)*canvas.height/bounds.height];
  }
  function draw(ctx,w,h){
    ctx.save();
    ctx.scale(w/canvas.width,h/canvas.height);
    for(const stroke of [...strokes,...(active?[active]:[])]){
      const [x,y]=stroke.start,[a,b]=stroke.end;
      ctx.save();
      ctx.strokeStyle=ctx.fillStyle=stroke.color;
      ctx.lineWidth=stroke.width;
      ctx.lineCap='round';
      ctx.globalAlpha=stroke.tool==='marker'?.38:1;
      if(stroke.tool==='erase')ctx.globalCompositeOperation='destination-out';
      ctx.beginPath();
      if(stroke.tool==='blur'){
        const image=frozen||source();
        if(image&&(image.videoWidth||image.naturalWidth||image.width)){
          ctx.rect(Math.min(x,a),Math.min(y,b),Math.abs(a-x),Math.abs(b-y));
          ctx.clip();
          ctx.filter='blur('+Math.max(5,stroke.width+3)+'px)';
          ctx.drawImage(image,0,0,canvas.width,canvas.height);
        }
        ctx.restore();continue;
      }
      if(stroke.tool==='rect')ctx.rect(x,y,a-x,b-y);
      else if(stroke.tool==='oval')ctx.ellipse((x+a)/2,(y+b)/2,Math.abs(a-x)/2,Math.abs(b-y)/2,0,0,Math.PI*2);
      else if(stroke.tool==='text'){
        ctx.font=Math.max(16,stroke.width*5)+'px sans-serif';ctx.fillText(stroke.text,x,y);ctx.restore();continue;
      }else{
        ctx.moveTo(x,y);
        for(const [sx,sy] of stroke.history)ctx.lineTo(sx,sy);
        ctx.lineTo(a,b);
        if(stroke.tool==='arrow'){
          const angle=Math.atan2(b-y,a-x);
          for(const turn of [-.6,.6]){
            ctx.moveTo(a,b);ctx.lineTo(a-19*Math.cos(angle+turn),b-19*Math.sin(angle+turn));
          }
        }
      }
      ctx.stroke();ctx.restore();
    }
    ctx.restore();
  }
  function repaint(){
    context.clearRect(0,0,canvas.width,canvas.height);
    draw(context,canvas.width,canvas.height);
  }
  canvas.onpointerdown=e=>{
    if(strokes.length>=250){notice.textContent='已达到 250 笔，可撤回或清空后继续。';return;}
    const at=point(e);
    active={start:at,end:at,history:[],tool:mode.value,color:color.value,width:Number(width.value),text:label.value};
    canvas.setPointerCapture(e.pointerId);
    repaint();
  };
  canvas.onpointermove=e=>{
    if(!active)return;
    active.end=point(e);
    if(['pen','marker','erase'].includes(active.tool)&&active.history.length<850)active.history.push(active.end);
    repaint();
  };
  canvas.onpointerup=()=>{
    if(!active)return;
    strokes.push(active);active=null;repaint();
  };
  canvas.onpointercancel=()=>{active=null;repaint();};
  const redraw=setInterval(()=>{
    if(!canvas.hidden&&!frozen&&(active?.tool==='blur'||strokes.some(stroke=>stroke.tool==='blur')))
      repaint();
  },120);
  dialog.addEventListener('close',()=>clearInterval(redraw),{once:true});
  const drawing=button('开启批注',()=>{
    canvas.hidden=!canvas.hidden;
    drawing.textContent=canvas.hidden?'开启批注':'关闭批注';
  });
  function mediaDimensions(){
    const media=source();
    return {media,w:media?.videoWidth||media?.naturalWidth,h:media?.videoHeight||media?.naturalHeight};
  }
  const freeze=button('定格画面',()=>{
    const {media,w,h}=mediaDimensions();
    if(!w||!h)return;
    if(frozen){frozen.remove();frozen=null;freeze.textContent='定格画面';repaint();return;}
    frozen=document.createElement('canvas');
    frozen.className='demo-frozen';
    frozen.width=w;frozen.height=h;
    frozen.getContext('2d').drawImage(media,0,0);
    layer.insertBefore(frozen,canvas);
    freeze.textContent='恢复实时画面';
    repaint();
  });
  function annotatedFrame(){
    const {media,w,h}=mediaDimensions();
    if(!w||!h)return;
    const frame=document.createElement('canvas');
    frame.width=w;frame.height=h;
    const ctx=frame.getContext('2d');
    ctx.drawImage(frozen||media,0,0,frame.width,frame.height);
    repaint();
    ctx.drawImage(canvas,0,0,frame.width,frame.height);
    frame.toBlob(blob=>{if(blob&&dialog.open)output(blob,'批注截图.jpg');},'image/jpeg',.9);
  }
  tools.classList.add('demo-toolbox');
  const handle=button('拖动工具栏',()=>{});
  const restore=button('工具栏复位',()=>{position=[0,0];tools.style.transform='';});
  let position=[0,0],moving;
  handle.onpointerdown=event=>{
    moving={x:event.clientX,y:event.clientY,start:[...position]};
    handle.setPointerCapture(event.pointerId);
  };
  handle.onpointermove=event=>{
    if(!moving)return;
    const bounds=dialog.getBoundingClientRect();
    const box=tools.getBoundingClientRect();
    const clamp=(value,min,max)=>Math.max(min,Math.min(Math.max(min,max),value));
    position=[
      clamp(moving.start[0]+event.clientX-moving.x,bounds.left-box.left+position[0]+5,bounds.right-box.right+position[0]-5),
      clamp(moving.start[1]+event.clientY-moving.y,bounds.top-box.top+position[1]+5,bounds.bottom-box.bottom+position[1]-5)
    ];
    tools.style.transform='translate('+position[0]+'px,'+position[1]+'px)';
  };
  handle.onpointerup=handle.onpointercancel=()=>{moving=null;};
  tools.append(handle,restore,drawing,mode,color,width,label,freeze,button('撤回一笔',()=>{strokes.pop();repaint();}),
    button('清空批注',()=>{strokes=[];repaint();}),button('保存批注画面',annotatedFrame));
  return tools;
}

export function mountDemonstration(dialog,body,owner,boot={}){
  if(boot.title){
    const screen=document.createElement('section');
    screen.className='demo-boot';
    screen.dataset.theme=boot.theme;
    const title=document.createElement('h3'),caption=document.createElement('p');
    title.textContent=boot.title;caption.textContent=boot.caption;
    screen.append(title,caption);
    body.append(screen);
  }
  const video=document.createElement('video');
  video.playsInline=true;
  video.autoplay=true;
  video.muted=true;
  const live=document.createElement('p');
  live.setAttribute('role','status');
  live.textContent='选择开启摄像头，画面与录制在本机处理。';
  const settings=document.createElement('div');
  settings.className='action-row';
  function menu(title,options) {
    const label=document.createElement('label');
    const select=document.createElement('select');
    label.append(title+' ',select);
    for(const [value,text] of options){
      const option=document.createElement('option');
      option.value=value;option.textContent=text;
      select.append(option);
    }
    settings.append(label);
    return select;
  }
  const camera=menu('视频源',[['','系统默认摄像头']]);
  const resolution=menu('目标分辨率',[['720','1280 × 720'],['1080','1920 × 1080'],['480','640 × 480']]);
  const flip=menu('画面', [['none','原始'],['mirror-x','水平镜像'],['mirror-y','垂直镜像'],['rotate','旋转 180°']]);
  const crop=menu('截图范围',[['full','全画面'],['center','中央区域'],['custom','自定义范围']]);
  const cropEditor=document.createElement('div');
  cropEditor.className='action-row';
  cropEditor.hidden=true;
  const cropValues=[['左边界（%）',20],['上边界（%）',20],['宽度（%）',60],['高度（%）',60]].map(([name,value])=>{
    const caption=document.createElement('label');
    const input=document.createElement('input');
    input.type='number';input.min='0';input.max='100';input.value=value;
    caption.append(name,input);cropEditor.append(caption);
    return input;
  });
  crop.onchange=()=>{cropEditor.hidden=crop.value!=='custom';};
  settings.append(cropEditor);
  const zoom=menu('预览放大',[['1','100%'],['1.5','150%'],['2','200%'],['3','300%']]);
  let offset=[0,0],drag=null;
  zoom.onchange=()=>{offset=[0,0];applyTransform();};
  function applyTransform(){
    const [x,y]=transform();
    const size=Number(zoom.value);
    video.style.transform='translate('+offset[0]+'px,'+offset[1]+'px) scale('+x*size+','+y*size+')';
  }
  video.onpointerdown=event=>{
    if(Number(zoom.value)<=1)return;
    drag={x:event.clientX,y:event.clientY};
    video.setPointerCapture(event.pointerId);
  };
  video.onpointermove=event=>{
    if(!drag)return;
    const width=video.clientWidth,height=video.clientHeight;
    const limit=(Number(zoom.value)-1)*.5;
    offset=[Math.max(-width*limit,Math.min(width*limit,offset[0]+event.clientX-drag.x)),
      Math.max(-height*limit,Math.min(height*limit,offset[1]+event.clientY-drag.y))];
    drag={x:event.clientX,y:event.clientY};
    applyTransform();
  };
  video.onpointerup=video.onpointercancel=()=>{drag=null;};
  function sourceList(devices) {
    const selected=camera.value;
    while(camera.options.length>1)camera.remove(1);
    for(const [index,item] of devices.filter(item=>item.kind==='videoinput'&&item.deviceId).entries()){
      const option=document.createElement('option');
      option.value=item.deviceId;
      option.textContent=item.label||'摄像头 '+(index+1);
      camera.append(option);
    }
    if([...camera.options].some(option=>option.value===selected))camera.value=selected;
  }
  async function refreshDevices(){
    try{sourceList(await navigator.mediaDevices.enumerateDevices());}
    catch{live.textContent='暂时无法读取摄像头列表。';}
  }
  const transform=()=>({none:[1,1],'mirror-x':[-1,1],'mirror-y':[1,-1],rotate:[-1,-1]})[flip.value];
  flip.onchange=applyTransform;
  resolution.onchange=async()=>{
    const track=stream?.getVideoTracks()[0];
    if(!track)return;
    const [width,height]=({'480':[640,480],'720':[1280,720],'1080':[1920,1080]})[resolution.value];
    try{
      await track.applyConstraints({width:{ideal:width},height:{ideal:height}});
      const actual=track.getSettings();
      live.textContent='主画面实际分辨率 '+actual.width+' × '+actual.height;
    }catch(error){live.textContent='主画面分辨率调整失败：'+displayError(error);}
  };
  const controls=document.createElement('div');
  controls.className='action-row';
  let stream,recorder,recording,limit,closed=false,sequence=0,releaseRecording=()=>{},opening=false;
  let localVideoURL=null, sourceChange=0;
  const archives=document.createElement('ol');
  const archiveRoot=document.createElement('div');
  const persist=mountArchive(archiveRoot,live,owner);
  const keep=(blob,name,kind=blob.type.startsWith('image/')?'image':'video')=>{
    const number=++sequence;
    persist(blob,name,kind).catch(error=>{live.textContent='无法保存在本机：'+displayError(error)+'，可从本次采集下载。';});
    const row=document.createElement('li');
    row.append(new Date().toLocaleTimeString('zh-CN')+' · ',button(name,()=>saveBlob(blob,'示教-'+number+'-'+name)));
    archives.prepend(row);
    while(archives.children.length>5)archives.lastElementChild.remove();
  };
  body.append(settings,live);
  const primarySource=document.createElement('label');
  primarySource.textContent='主画面本地视频';
  body.append(primarySource);
  const view=comparisons(body,video,dialog,live);
  const tools=annotation(view.slot,()=>video,dialog,live,keep);
  const comparisonTools=annotation(view.secondary,view.secondarySource,dialog,live,keep);
  comparisonTools.classList.add('demo-comparison-tools');
  function stopRecording(){
    if(recorder?.state==='recording')recorder.stop();
  }
  function stopCamera(){
    sourceChange++;
    stopRecording();
    if(localVideoURL){
      video.pause();
      video.removeAttribute('src');
      URL.revokeObjectURL(localVideoURL);
      localVideoURL=null;
      video.controls=false;
      video.muted=true;
      video.autoplay=true;
      video.load();
    }
    stream?.getTracks().forEach(track=>track.stop());
    stream=null;
    video.onloadeddata=null;
    video.onerror=null;
    video.srcObject=null;
    open.disabled=false;
    camera.disabled=false;
    resolution.disabled=false;
    close.disabled=true;
    snap.disabled=true;
    start.disabled=true;
    assignment.disabled=true;
  }
  const open=button('开启摄像头',async()=>{
    open.disabled=true;
    const request=++sourceChange;
    try{
      if(!navigator.mediaDevices?.getUserMedia)throw Error('当前浏览器环境无法访问摄像头。');
      const sizes={'480':[640,480],'720':[1280,720],'1080':[1920,1080]};
      const [width,height]=sizes[resolution.value];
      const selected=camera.value;
      camera.disabled=true;
      resolution.disabled=true;
      const filter={width:{ideal:width},height:{ideal:height},...(selected?{deviceId:{exact:selected}}:{})};
      const device=await navigator.mediaDevices.getUserMedia({video:filter,audio:false});
      if(closed||request!==sourceChange){device.getTracks().forEach(track=>track.stop());return;}
      stream=device;
      video.srcObject=stream;
      close.disabled=false;
      for(const track of stream.getVideoTracks())track.addEventListener('ended',()=>{
        stopCamera();
        live.textContent='摄像头连接已结束。';
      },{once:true});
      await video.play();
      if(closed||stream!==device)return;
      snap.disabled=false;
      resolution.disabled=false;
      start.disabled=assignment.disabled=!window.MediaRecorder;
      const source=device.getVideoTracks()[0];
      const chosen=source?.getSettings?.();
      live.textContent='摄像头已开启'+(chosen?.width?' · '+chosen.width+' × '+chosen.height:'')+'。';
      void refreshDevices();
      void view.refresh(chosen?.deviceId);
    }catch(error){
      if(request===sourceChange){
        stopCamera();
        if(!closed)live.textContent=displayError(error);
      }
    }
  });
  const close=button('关闭摄像头或本地视频',()=>{stopCamera();live.textContent='主画面已关闭。';},true);
  const primaryFile=document.createElement('input');
  primaryFile.type='file';primaryFile.accept='video/mp4,video/webm,video/quicktime';
  primaryFile.setAttribute('aria-label','主画面本地视频');
  primaryFile.onchange=()=>{
    const file=primaryFile.files[0];
    primaryFile.value='';
    if(!file)return;
    if(!/^video\/(mp4|webm|quicktime)$/i.test(file.type)){
      live.textContent='主画面请选择 MP4、WebM 或 MOV。';return;
    }
    stopCamera();
    const request=sourceChange;
    localVideoURL=URL.createObjectURL(file);
    open.disabled=true;close.disabled=false;
    video.controls=true;video.autoplay=false;video.muted=false;
    video.onloadeddata=()=>{
      if(request!==sourceChange)return;
      snap.disabled=false;
      live.textContent='主画面已载入 '+file.name;
    };
    video.onerror=()=>{
      if(request!==sourceChange)return;
      stopCamera();
      live.textContent='浏览器无法解码主画面视频。';
    };
    video.src=localVideoURL;
    video.load();
  };
  primarySource.append(primaryFile);
  const snap=button('截图 JPG',()=>{
    if(!video.videoWidth||!video.videoHeight)return;
    const canvas=document.createElement('canvas');
    const fullWidth=video.videoWidth,fullHeight=video.videoHeight;
    const [left,top,w,h]=crop.value==='custom'?cropValues.map(input=>Number(input.value)/100):
      crop.value==='center'?[.2,.2,.6,.6]:[0,0,1,1];
    if(![left,top,w,h].every(Number.isFinite)||left<0||top<0||w<=0||h<=0||left+w>1.00001||top+h>1.00001){
      live.textContent='截图范围需位于完整画面内。';return;
    }
    canvas.width=Math.max(1,Math.floor(fullWidth*w));
    canvas.height=Math.max(1,Math.floor(fullHeight*h));
    const painter=canvas.getContext('2d');
    painter.translate(canvas.width/2,canvas.height/2);
    painter.scale(...transform());
    painter.drawImage(video,Math.floor(fullWidth*left),Math.floor(fullHeight*top),
      canvas.width,canvas.height,-canvas.width/2,-canvas.height/2,canvas.width,canvas.height);
    canvas.toBlob(blob=>{if(blob&&!closed)keep(blob,'示教截图.jpg');},'image/jpeg',.90);
  },true);
  const channels=menu('录制源数',[['1','仅主画面'],['2','主画面和对照画面']]);
  const seconds=document.createElement('input');
  seconds.type='number';seconds.min='5';seconds.max='300';seconds.value='30';
  seconds.setAttribute('aria-label','自动停止秒数');
  const durationLabel=document.createElement('label');
  durationLabel.append('时长（秒） ',seconds);
  const audio=document.createElement('input');
  audio.type='checkbox';
  const audioLabel=document.createElement('label');
  audioLabel.append(audio,' 同时录制麦克风');
  settings.append(durationLabel,audioLabel);
  async function capture(category){
    if(!stream||recorder||opening||!video.videoWidth)return;
    const count=Number(channels.value);
    const duration=Number(seconds.value);
    if(!Number.isInteger(duration)||duration<5||duration>300){live.textContent='录制时长须为 5～300 秒。';return;}
    if(count===2&&!view.secondarySource()){live.textContent='请先打开第二路摄像头或本地对照资料。';return;}
    opening=true;
    const source=stream;
    let microphone,composite,frame;
    releaseRecording=()=>{
      cancelAnimationFrame(frame);
      microphone?.getTracks().forEach(track=>track.stop());
      composite?.getTracks().forEach(track=>track.stop());
    };
    try{
      if(audio.checked)microphone=await navigator.mediaDevices.getUserMedia({video:false,audio:true});
      if(closed||stream!==source){releaseRecording();return;}
      const canvas=document.createElement('canvas');
      canvas.width=count===2?1280:960;canvas.height=count===2?720:540;
      const ctx=canvas.getContext('2d');
      function paint(media,x,width,[sx,sy]){
        const w=media?.videoWidth||media?.naturalWidth,h=media?.videoHeight||media?.naturalHeight;
        if(!w||!h)return;
        const zoom=Math.min(width/w,canvas.height/h);
        ctx.save();ctx.translate(x+width/2,canvas.height/2);ctx.scale(sx,sy);
        ctx.drawImage(media,-w*zoom/2,-h*zoom/2,w*zoom,h*zoom);ctx.restore();
      }
      function compose(){
        ctx.fillStyle='#172b32';ctx.fillRect(0,0,canvas.width,canvas.height);
        const width=canvas.width/count;
        try{
          paint(video,0,width,transform());
          if(count===2)paint(view.secondarySource(),width,width,view.secondaryTransform());
        }catch{ /* The camera may be transitioning to another frame. */ }
        frame=requestAnimationFrame(compose);
      }
      compose();
      composite=canvas.captureStream(24);
      for(const track of microphone?.getAudioTracks()||[])composite.addTrack(track);
      const mimeType=['video/mp4','video/webm;codecs=vp8','video/webm'].find(type=>MediaRecorder.isTypeSupported(type));
      const target=new MediaRecorder(composite,{...(mimeType?{mimeType}:{}),videoBitsPerSecond:2300000});
      const chunks=[];
      let bytes=0,failed=false;
      target.ondataavailable=event=>{
        if(event.data.size){chunks.push(event.data);bytes+=event.data.size;}
        if(bytes>=MAX_RECORD_BYTES)stopRecording();
      };
      target.onerror=()=>{failed=true;if(!closed)live.textContent='录制中断。';};
      target.onstop=()=>{
        clearTimeout(limit);releaseRecording();recorder=null;
        start.disabled=!stream;assignment.disabled=!stream;stop.disabled=true;
        if(closed)return;
        if(bytes){
          recording=new Blob(chunks,{type:target.mimeType||chunks[0].type});
          download.disabled=false;
          const name=(category==='assignment'?'实训作业-':'示教合成-')+Date.now()+
            (recording.type.includes('mp4')?'.mp4':'.webm');
          keep(recording,name,category);
        }
        if(!failed)live.textContent=bytes?'录制完成，已提交本机归档。':'本次录制没有视频数据。';
      };
      target.start(1000);
      recorder=target;
      limit=setTimeout(stopRecording,Math.min(MAX_RECORD_MS,duration*1000));
      start.disabled=true;assignment.disabled=true;stop.disabled=false;
      live.textContent='正在合成录制，'+duration+' 秒后停止。';
    }catch(error){releaseRecording();live.textContent=displayError(error);}
    finally{opening=false;}
  }
  const start=button('合成录像',()=>capture('video'),true);
  const assignment=button('编号收作业',()=>capture('assignment'),true);
  const stop=button('停止录像',stopRecording,true);
  const download=button('下载录像',()=>{
    if(recording)saveBlob(recording,recording.type.includes('mp4')?'示教录像.mp4':'示教录像.webm');
  },true);
  controls.append(button('刷新设备',refreshDevices),open,close,snap,start,assignment,stop,download);
  const full=button('画面全屏',()=>video.requestFullscreen?.().catch(error=>{live.textContent=displayError(error);}));
  controls.append(full);
  const note=document.createElement('p');
  note.textContent='录像包含所选画面与可选麦克风，画面镜像同步进入合成视频。仅使用当前浏览器许可的来源。';
  const archiveTitle=document.createElement('p');
  archiveTitle.textContent='本次示教采集（保留最近 5 项，点击下载）';
  body.append(controls,tools,comparisonTools,note,archiveTitle,archives,archiveRoot);
  video.style.touchAction='none';
  dialog.addEventListener('close',()=>{
    closed=true;
    stopCamera();
    clearTimeout(limit);
    releaseRecording();
    recording=null;
  },{once:true});
}
