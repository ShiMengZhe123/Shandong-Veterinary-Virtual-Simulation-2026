import {createInterface} from 'node:readline';
import {createServer} from 'node:http';
import {existsSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';

const [library,directory,portalPort]=process.argv.slice(2);
const stdin=createInterface({input:process.stdin});
const startup=await new Promise(resolve=>stdin.once('line',line=>resolve(JSON.parse(line))));
const {cookie,token,scene}=startup;
const profile={width:1280,height:720,fps:30};
const origin='http://127.0.0.1:'+portalPort;
const ownToken=token;
const {chromium}=await import(pathToFileURL(library));
const candidates=['C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'];
const executablePath=candidates.find(path=>existsSync(path));
let context,page,closed=false,lastInput=null,clientStats={},pointerDown=false;
const hospital=scene.startsWith('hospital-');
let previousEncode=null,renderFps=null;
let negotiation=Promise.resolve();
const started=performance.now();
const send=message=>process.stdout.write(JSON.stringify(message)+'\n');
const respond=(res,status,data)=>{
  const body=status===204?'':JSON.stringify(data);
  res.writeHead(status,{'Content-Type':'application/json','Content-Length':Buffer.byteLength(body),
    'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Methods':'GET,POST,OPTIONS',
    'Access-Control-Allow-Headers':'Content-Type,X-Render-Token','Cache-Control':'no-store'});
  res.end(body);
};

process.on('uncaughtException',error=>{
  send({error:error.message});
  process.stderr.write(String(error.stack||error)+'\\n');
  shutdown();
});
if(!executablePath){send({error:'未找到 Chromium 浏览器'});process.exit(1);}
const server=createServer(async(req,res)=>{
  if(!['127.0.0.1','::ffff:127.0.0.1','::1'].includes(req.socket.remoteAddress)){
    respond(res,403,{error:'渲染端点仅绑定回环网络'});return;
  }
  if(req.method==='OPTIONS'){respond(res,204,{});return;}
  if(req.headers['x-render-token']!==ownToken){respond(res,403,{error:'渲染端点令牌无效'});return;}
  try{
    if(req.method==='POST'&&req.url==='/offer'){
      let raw='';for await(const chunk of req){raw+=chunk;if(raw.length>150000)throw Error('SDP 超出长度限制');}
      const offer=JSON.parse(raw);
      const previous=negotiation;
      let finish;
      negotiation=new Promise(resolve=>{finish=resolve;});
      await previous;
      try{
        if(pointerDown){await page.mouse.up();pointerDown=false;}
        previousEncode=null;renderFps=null;
        const answer=await page.evaluate(async ({description,profile,testAudio})=>{
          const canvas=document.querySelector('#scene canvas');
          const source=document.querySelector('#lesson:not([hidden]) #lesson-view canvas')||canvas;
          if(!source||source.width!==profile.width||source.height!==profile.height)throw Error('场景画布与 720p 配置不一致');
          window.__releaseRemoteKeys?.();
          window.__remotePeer?.close();
          window.__remoteMedia?.getTracks().forEach(track=>track.stop());
          await window.__remoteAudio?.close();
          window.__remoteAudio=null;
          window.__remoteAudioKind=null;
          window.__remoteSceneAudio=null;
          window.__remoteVideoSender=null;
          const peer=window.__remotePeer=new RTCPeerConnection({iceServers:[],bundlePolicy:'max-bundle'});
          let media;
          if(window.__smartEduRemoteHospital){
            const output=document.createElement('canvas');
            output.width=profile.width;
            output.height=profile.height;
            const context=output.getContext('2d',{alpha:false});
            media=output.captureStream(0);
            const track=media.getVideoTracks()[0];
            let last=-Infinity;
            const frame=now=>{
              if(window.__remotePeer!==peer||track.readyState!=='live')return;
              if(now-last>=1000/profile.fps-2){
                const current=document.querySelector('#lesson:not([hidden]) #lesson-view canvas')||canvas;
                if(current.width&&current.height){
                  context.drawImage(current,0,0,profile.width,profile.height);
                  track.requestFrame();
                  window.__remoteVideoSource=current;
                  last=now;
                }
              }
              requestAnimationFrame(frame);
            };
            requestAnimationFrame(frame);
          }else{
            media=source.captureStream(profile.fps);
          }
          window.__remoteMedia=media;
          window.__remoteVideoSource=source;
          await peer.setRemoteDescription({type:description.type,sdp:description.sdp});
          const video=peer.getTransceivers().find(item=>item.receiver.track.kind==='video');
          if(!video)throw Error('缺少视频接收信道');
          await video.sender.replaceTrack(media.getVideoTracks()[0]);
          video.sender.setStreams(media);
          video.direction='sendonly';
          const codecs=RTCRtpSender.getCapabilities('video')?.codecs||[];
          const preferred=codecs.filter(codec=>/\/H264$/i.test(codec.mimeType));
          if(preferred.length)video.setCodecPreferences([...preferred,...codecs.filter(codec=>!preferred.includes(codec))]);
          const limits=video.sender.getParameters();
          if(limits.encodings.length){
            limits.encodings[0].maxFramerate=profile.fps;
            limits.encodings[0].maxBitrate=4000000;
            limits.degradationPreference='maintain-resolution';
            await video.sender.setParameters(limits);
          }
          const audio=peer.getTransceivers().find(item=>item.receiver.track.kind==='audio');
          const courseVideo=document.querySelector('#lesson-video[src]:not([hidden])');
          const sceneVoice=document.querySelector('audio[data-guide-record]');
          const sceneWelcome=sceneVoice?.guideWelcome;
          let audioTrack;
          if(testAudio&&audio){
            courseVideo?.pause();
            const context=window.__remoteAudio=new AudioContext();
            const output=context.createMediaStreamDestination();
            const oscillator=context.createOscillator();
            const gain=context.createGain();
            oscillator.frequency.value=442;
            gain.gain.value=.045;
            oscillator.connect(gain).connect(output);
            oscillator.start();
            await context.resume();
            audioTrack=output.stream.getAudioTracks()[0];
            window.__remoteAudioKind='synthetic-test-tone';
          }else if(courseVideo&&audio&&!sceneWelcome){
            if(!window.__remoteCourseAudio){
              const context=new AudioContext();
              const destination=context.createMediaStreamDestination();
              context.createMediaElementSource(courseVideo).connect(destination);
              window.__remoteCourseAudio={context,destination};
            }
            audioTrack=window.__remoteCourseAudio.destination.stream.getAudioTracks()[0].clone();
            window.__remoteAudioKind='course-narration';
          }else if(sceneWelcome&&audio){
            const context=window.__remoteAudio=new AudioContext();
            const destination=context.createMediaStreamDestination();
            window.__remoteSceneAudio={context,destination,input:null};
            audioTrack=destination.stream.getAudioTracks()[0];
            window.__remoteAudioKind='scene-welcome';
            if(sceneVoice.guidePlayback){
              const input=context.createMediaStreamSource(sceneVoice.guidePlayback);
              input.connect(destination);
              window.__remoteSceneAudio.input=input;
              if(!sceneVoice.paused)await context.resume();
            }
          }
          if(audioTrack){
            const track=audioTrack;
            media.addTrack(track);
            await audio.sender.replaceTrack(track);
            audio.sender.setStreams(media);
            audio.direction='sendonly';
          }
          window.__remoteVideoSender=video.sender;
          peer.ondatachannel=event=>{
            const channel=window.__inputChannel=event.channel;
            const held=new Set(),target=canvas;
            const dispatch=(type,code)=>target.dispatchEvent(new KeyboardEvent(type,{code,bubbles:true,cancelable:true}));
            const release=()=>{
              for(const code of held)dispatch('keyup',code);
              held.clear();
            };
            window.__releaseRemoteKeys=release;
            channel.onclose=release;
            channel.onmessage=message=>{
              let data;try{data=JSON.parse(message.data);}catch{return;}
              if(data.type==='key'){
                if(!['w','a','s','d','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(data.key))return;
                const code=data.key.startsWith('Arrow')?data.key:'Key'+data.key.toUpperCase();
                if(data.action==='down'&&!held.has(code)){
                  held.add(code);dispatch('keydown',code);
                }else if(data.action==='up'&&held.delete(code)){
                  dispatch('keyup',code);
                }
              }
            };
          };
          await peer.setLocalDescription(await peer.createAnswer());
          const deadline=performance.now()+6500;
          while(peer.iceGatheringState!=='complete'&&performance.now()<deadline){
            await new Promise(resolve=>setTimeout(resolve,50));
          }
          if(!peer.localDescription.sdp.includes('a=candidate:'))throw Error('服务端未取得 ICE 候选');
          return {type:peer.localDescription.type,sdp:peer.localDescription.sdp};
        },{description:offer,profile,testAudio:offer.testAudio===true});
        respond(res,200,answer);return;
      }finally{finish();}
    }
    if(req.method==='GET'&&req.url==='/status'){
      const metrics=await page.evaluate(async()=>{
        const peer=window.__remotePeer;
        if(!peer)return {ready:false,frames:0,fps:0};
        const stats=await peer.getStats();
        const outbound=[...stats.values()].filter(row=>row.type==='outbound-rtp');
        const video=outbound.find(row=>row.kind==='video');
        const audio=outbound.find(row=>row.kind==='audio');
        const diagnostics=window.pharmaDiagnostics?.()||window.trainingDiagnostics?.();
        const codec=video?.codecId?stats.get(video.codecId):null;
        const lesson=document.querySelector('#lesson:not([hidden])');
        const availableActions={
          close:'#lesson-close',confirm:'#lesson-complete',restart:'#lesson-restart',
          forward:'#lesson-operation-buttons [data-command="forward"]',reverse:'#lesson-operation-buttons [data-command="reverse"]',
          stop:'#lesson-operation-buttons [data-command="stop"]',reset:'#lesson-operation-buttons [data-command="reset"]',
          tilt:'#lesson-operation-buttons [data-command="tilt"]',level:'#lesson-operation-buttons [data-command="level"]',
          select:'#lesson-operation-buttons [data-command="select"]',zero:'#lesson-operation-buttons [data-command="zero"]',
          weigh:'#lesson-operation-buttons [data-command="weigh"]',save:'#lesson-operation-buttons [data-command="save"]',
        };
        const lessonStatus=lesson?{
          title:lesson.querySelector('#lesson-title').textContent,
          step:lesson.querySelector('#lesson-progress-bar').value,
          feedback:lesson.querySelector('#lesson-feedback')?.textContent||'',
          position:diagnostics?.workbench?.operation?.position??null,
          tilt:diagnostics?.workbench?.operation?.tilt??null,
          parts:[...lesson.querySelectorAll('#lesson-parts button[data-part]')].map(button=>({
            id:button.dataset.part,label:button.textContent.trim(),
          })),
          controls:Object.entries(availableActions).flatMap(([id,selector])=>{
            const button=lesson.querySelector(selector);
            return button&&!button.disabled&&button.getClientRects().length?[{id,label:button.textContent.trim()}]:[];
          }),
        }:null;
        const pharma=diagnostics?.module?(()=>{
          const enabled=selector=>[...document.querySelectorAll(selector)].filter(item=>!item.disabled&&!item.closest('[hidden]'));
          const buttons=(selector,key)=>enabled(selector).map(item=>({id:item.dataset[key],label:item.textContent.trim()}));
          const options=id=>enabled('#'+id+' option').filter(item=>item.value).map(item=>({id:item.value,label:item.textContent}));
          const reading=document.querySelector('#operation-instrument[open] #instrument-reading');
          const question=document.querySelector('#operation-question[open] #operation-prompt');
          const diagnosis=document.querySelector('#diagnosis-panel:not([hidden])');
          const rack=diagnostics.production?.sterileLoading;
          const doorClosed=(motion,distance)=>{
            const leaves=Object.values(diagnostics.doors||{}).filter(door=>door.motion===motion);
            return leaves.length>0&&leaves.every(door=>Math.abs(door.x-door.origin-distance)<.003);
          };
          return {module:diagnostics.module, mode:diagnostics.mode, machine:diagnostics.machine, progress:diagnostics.progress,
            saved:diagnostics.saved,score:diagnostics.score,equipmentState:diagnostics.equipmentState,
            sterilizer:rack?.available?{position:rack.position,loading:rack.loading,unloading:rack.unloading,
              frontOpen:doorClosed('cabinet_front',0),rearOpen:doorClosed('cabinet_rear',-1.78),
              doorsClosed:doorClosed('cabinet_front',1.78)&&doorClosed('cabinet_rear',0)}:null,
            feedback:document.querySelector('#feedback')?.textContent,
            prompt:question?.textContent||document.querySelector('#operation-instrument[open] #instrument-order')?.textContent||'',
            reading:reading?{min:reading.min,max:reading.max,step:reading.step}:null,
            choices:question?enabled('#operation-options button').map(item=>({id:item.textContent,label:item.textContent})):[],
            modes:buttons('button[data-mode]','mode'),stations:buttons('#stations button[data-machine]','machine'),
            parts:options('check-part'),profiles:options('profile'),
            part:document.getElementById('check-part').value,profile:document.getElementById('profile').value,
            steps:buttons('#steps button[data-step]','step'), equipment:buttons('#equipment-control button[data-control]','control'),
            save:enabled('#save').length>0,
            diagnosis:diagnosis?{
              symptom:diagnosis.querySelector('#diagnosis-symptom').textContent,
              feedback:diagnosis.querySelector('#diagnosis-result').textContent,
              options:options('diagnosis-choice'),
              observe:enabled('#diagnosis-observe').length>0,
              judge:enabled('#diagnosis-judge').length>0,
              hint:enabled('#diagnosis-hint').length>0,
            }:null};
        })():null;
        return {ready:peer.connectionState==='connected',connection:peer.connectionState,ice:peer.iceConnectionState,
          frames:video?.framesEncoded||0,fps:video?.framesPerSecond??null,framesSent:video?.framesSent??null,
          sampledAt:video?.timestamp??null,bitrateBytes:video?.bytesSent??null,
          resolution:video?[video.frameWidth||0,video.frameHeight||0]:null,
          codec:codec?.mimeType||null,encoder:video?.encoderImplementation||null,
          powerEfficientEncoder:video?.powerEfficientEncoder??null,audioSource:window.__remoteAudioKind??null,
          courseAudio:window.__remoteAudioKind==='course-narration'?(()=>{
            const source=document.querySelector('#lesson-video');
            return {paused:source.paused,time:source.currentTime};
          })():null,
          sceneAudio:window.__remoteAudioKind==='scene-welcome'?(()=>{
            const source=document.querySelector('audio[data-guide-record]');
            return source?{paused:source.paused,time:source.currentTime}:null;
          })():null,
          captureSource:window.__remoteVideoSource?.closest('#lesson-view')?'lesson':'scene',
          lesson:lessonStatus,pharma,devices:lessonStatus?[]:window.__smartEduRemoteHospital?.devices()||[],
          audioPackets:audio?.packetsSent??null,audioCodec:audio?.codecId?stats.get(audio.codecId)?.mimeType:null,
          avgEncodeMs:video?.totalEncodeTime&&video.framesEncoded?Math.round(video.totalEncodeTime/video.framesEncoded*1000):null,
          heapBytes:performance.memory?.usedJSHeapSize||null,position:diagnostics?.position??null,
          yaw:diagnostics?.yaw??diagnostics?.camera?.[1]??null,room:diagnostics?.room??null,
          picked:diagnostics?.picked??diagnostics?.workbench?.asset??diagnostics?.machine??null,
          hotspots:diagnostics?.hotspots?.map(({name,x,y})=>({name,x:x/innerWidth,y:y/innerHeight}))??[]};
      });
      if(metrics.sampledAt!==null&&metrics.sampledAt!==undefined){
        if(previousEncode&&metrics.sampledAt-previousEncode.at>=800){
          renderFps=(metrics.frames-previousEncode.frames)*1000/(metrics.sampledAt-previousEncode.at);
          previousEncode=null;
        }
        previousEncode??={at:metrics.sampledAt,frames:metrics.frames};
      }
      respond(res,200,{...metrics,encodedFps:renderFps,profile,scene,workerPid:process.pid,uptime:Math.round((performance.now()-started)/1000),
        lastInputMs:lastInput===null?null:Math.round(performance.now()-lastInput),client:clientStats});return;
    }
    if(req.method==='POST'&&req.url==='/client-stats'){
      let raw='';for await(const chunk of req){raw+=chunk;if(raw.length>4000)throw Error('客户端统计超限');}
      clientStats=JSON.parse(raw);respond(res,200,{stored:true});return;
    }
    if(req.method==='POST'&&req.url==='/input'){
      let raw='';for await(const chunk of req){raw+=chunk;if(raw.length>2048)throw Error('输入消息超限');}
      const data=JSON.parse(raw);
      if(data.type==='pharma-control'){
        const accepted=await page.evaluate(({control,value})=>{
          if(!window.pharmaDiagnostics?.().module)return false;
          const modal=document.querySelector('#operation-question[open],#operation-instrument[open]');
          if(modal){
            if(control==='cancel'){modal.close();return true;}
            if(control==='choice'&&modal.id==='operation-question'){
              const button=[...modal.querySelectorAll('#operation-options button')].find(item=>item.textContent===value);
              if(!button)return false;
              button.click();return true;
            }
            if(control==='reading'&&modal.id==='operation-instrument'){
              const field=modal.querySelector('#instrument-reading');
              field.value=value;
              if(!field.checkValidity())return false;
              field.dispatchEvent(new Event('input'));
              field.form.requestSubmit();return true;
            }
            return {reason:'modal-open',modal:modal.id,control};
          }
          if(['observe','judge','hint'].includes(control)){
            const panel=document.querySelector('#diagnosis-panel:not([hidden])');
            const button=panel?.querySelector('#diagnosis-'+control);
            if(!button||button.disabled||button.hidden)return {reason:'diagnosis-unavailable',control};
            if(control==='observe'){
              panel.querySelector('#diagnosis-observation').value=value;
            }
            if(control==='judge'){
              const field=panel.querySelector('#diagnosis-choice');
              if(![...field.options].some(option=>option.value===value&&!option.disabled))
                return {reason:'invalid-diagnosis-choice'};
              field.value=value;
            }
            button.click();
            return true;
          }
          if(control==='part'||control==='profile'){
            const select=document.getElementById(control==='part'?'check-part':'profile');
            if(select.closest('[hidden]')||![...select.options].some(option=>option.value===value&&!option.disabled))
              return {reason:'option-unavailable',control,value,machine:window.pharmaDiagnostics().machine};
            select.value=value;
            select.dispatchEvent(new Event('change',{bubbles:true}));return true;
          }
          const selectors={mode:['button[data-mode]','mode'],station:['#stations button[data-machine]','machine'],
            step:['#steps button[data-step]','step'],equipment:['#equipment-control button[data-control]','control']};
          const pair=Object.hasOwn(selectors,control)?selectors[control]:null;
          const button=pair?[...document.querySelectorAll(pair[0])].find(item=>item.dataset[pair[1]]===value):
            control==='save'?document.getElementById('save'):null;
          if(!button||button.disabled||button.closest('[hidden]')){
            return {reason:!button?'missing':button.disabled?'busy-or-completed':'hidden',
              mode:window.pharmaDiagnostics().mode,machine:window.pharmaDiagnostics().machine};
          }
          button.click();return true;
        },data);
        if(accepted!==true)throw Error('当前制药实训状态无法执行此操作 · '+JSON.stringify(accepted));
      }else if(data.type==='scene-audio'){
        await page.evaluate(async command=>{
          const source=document.querySelector('audio[data-guide-record]');
          const bus=window.__remoteSceneAudio;
          if(!source?.guideWelcome||!bus)throw Error('场景语音未连接');
          if(command==='pause'){
            source.guideWelcome.pause();
            return;
          }
          if(command!=='play')throw Error('场景语音命令无效');
          await bus.context.resume();
          await source.guideWelcome.play();
          if(!bus.input){
            bus.input=bus.context.createMediaStreamSource(source.guidePlayback);
            bus.input.connect(bus.destination);
          }
        },data.command);
      }else if(data.type==='course-audio'){
        await page.evaluate(async command=>{
          const player=document.querySelector('#lesson-video[src]:not([hidden])');
          const audio=window.__remoteCourseAudio;
          if(!player||!audio||window.__remoteAudioKind!=='course-narration')throw Error('课程音频未连接');
          if(command==='pause')player.pause();
          else if(command==='play'){await audio.context.resume();await player.play();}
          else throw Error('课程音频命令无效');
        },data.command);
      }else if(['device','lesson','part'].includes(data.type)){
        if(pointerDown)throw Error('请先完成当前指针操作');
        if(!hospital)throw Error('当前场景没有医院设备控件');
        const result=await page.evaluate(data=>{
          if(data.type==='device')return window.__smartEduRemoteHospital.open(data.id);
          const buttons={close:'lesson-close',confirm:'lesson-complete',restart:'lesson-restart'};
          const lesson=document.querySelector('#lesson:not([hidden])');
          if(!lesson)return false;
          if(data.type==='part'){
            const part=[...lesson.querySelectorAll('#lesson-parts button[data-part]')]
              .find(button=>button.dataset.part===data.part);
            if(!part||part.disabled)return false;
            part.click();
            return true;
          }
          const button=Object.hasOwn(buttons,data.command)?document.getElementById(buttons[data.command]):
            [...lesson.querySelectorAll('#lesson-operation-buttons button')].find(item=>item.dataset.command===data.command);
          if(!button||button.disabled||!button.getClientRects().length)return false;
          button.click();
          return true;
        },data);
        if(!result)throw Error('当前状态无法执行此设备操作');
      }else{
        if(!['click','pointerdown','pointermove','pointerup','pointercancel'].includes(data.type)
           ||!['x','y'].every(key=>Number.isFinite(data[key])&&data[key]>=0&&data[key]<=1))throw Error('指针坐标或动作无效');
        const selector=hospital&&await page.locator('#lesson:not([hidden])').count()?'#lesson-view canvas':'#scene canvas';
        const bounds=await page.locator(selector).boundingBox();
        if(!bounds)throw Error('场景画面当前不可操作');
        const x=bounds.x+Math.min(bounds.width-1,data.x*bounds.width),y=bounds.y+Math.min(bounds.height-1,data.y*bounds.height);
        if(data.type==='click')await page.mouse.click(x,y);
        else if(data.type==='pointercancel'){
          if(pointerDown){
            await page.locator(selector).dispatchEvent('pointercancel',{pointerId:1,bubbles:true});
            await page.mouse.up();
            pointerDown=false;
          }
        }else{
          await page.mouse.move(x,y);
          if(data.type==='pointerdown'&&!pointerDown){await page.mouse.down();pointerDown=true;}
          if(data.type==='pointerup'&&pointerDown){await page.mouse.up();pointerDown=false;}
        }
      }
      lastInput=performance.now();respond(res,200,{accepted:true});return;
    }
    if(req.method==='POST'&&req.url==='/close'){
      respond(res,200,{closed:true});setTimeout(shutdown,40);return;
    }
    respond(res,404,{error:'渲染端点不存在'});
  }catch(error){respond(res,400,{error:error.message});}
});

async function gpu(){
  try{
    const {execFile}=await import('node:child_process');
    const {promisify}=await import('node:util');
    const {stdout}=await promisify(execFile)('nvidia-smi.exe',[
      '--query-gpu=name,utilization.gpu,memory.used,memory.total','--format=csv,noheader,nounits'],
      {windowsHide:true,timeout:2000});
    const [name,usage,used,total]=stdout.trim().split(',').map(value=>value.trim());
    return {available:true,name,utilization:Number(usage),memoryUsedMiB:Number(used),memoryTotalMiB:Number(total)};
  }catch(error){return {available:false,detail:error.message};}
}

async function shutdown(){
  if(closed)return;closed=true;server.close();
  try{await page?.evaluate(()=>{
    window.__releaseRemoteKeys?.();
    window.__remotePeer?.close();
    window.__remoteVideoSender=null;
    window.__remoteMedia?.getTracks().forEach(track=>track.stop());
    return window.__remoteAudio?.close();
  });}catch{}
  await context?.close().catch(()=>{});
  process.exit(0);
}

stdin.on('line',line=>{
  try{if(JSON.parse(line).close)shutdown();}catch{}
});
stdin.on('close',shutdown);
context=await chromium.launchPersistentContext(join(directory,'profile'),{
  executablePath,headless:true,viewport:{width:profile.width,height:profile.height},deviceScaleFactor:1,
  args:['--enable-gpu','--use-gl=angle','--use-angle=d3d11','--disable-background-networking',
    '--disable-component-update','--autoplay-policy=no-user-gesture-required'],
});
const pair=cookie.split(';').map(value=>value.trim()).find(value=>value.startsWith('smartedu_demo_session='));
if(!pair)throw Error('当前 WebRTC 原型仅接受隔离教学身份');
const boundary=pair.indexOf('=');
await context.addCookies([{name:pair.slice(0,boundary),value:pair.slice(boundary+1),
  url:origin,httpOnly:true,sameSite:'Strict'}]);
await context.addInitScript(profile=>{window.__smartEduRemoteProfile=profile;},profile);
page=context.pages()[0];
if(hospital){
  const room=scene.slice('hospital-'.length);
  await page.goto(origin+'/portal/enter-hospital',{waitUntil:'domcontentloaded',timeout:65000});
  await page.getByRole('link',{name:'虚拟医院',exact:true}).click();
  await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:65000});
  if(room!=='reception'){
    await page.locator('#open-map').click();
    await page.locator(`#hospital-map button[data-room-id="${room}"]`).click();
  }
  await page.waitForFunction(id=>window.trainingDiagnostics?.().room===id,room);
}else{
  await page.goto(origin+'/pharma/'+(scene==='factory'?'':'#'+scene),{waitUntil:'domcontentloaded',timeout:45000});
  await page.waitForFunction(value=>window.pharmaDiagnostics?.().ready&&window.pharmaDiagnostics().module===value,
    scene==='factory'?'':scene,{timeout:65000});
}
await page.addStyleTag({content:`
  html,body{overflow:hidden!important;}
  #scene, #lesson-view {position:fixed!important;inset:0!important;width:100vw!important;height:100vh!important;
    max-height:none!important;z-index:2147483646!important;border:0!important;}
  #lesson-view canvas{display:block;width:100%!important;height:100%!important;}
`});
await page.waitForFunction(({width,height})=>{
  const canvas=document.querySelector('#scene canvas');
  const bounds=canvas?.getBoundingClientRect();
  return canvas?.width===width&&canvas.height===height&&bounds?.width===width&&bounds.height===height;
},profile,{timeout:16000});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
send({ready:true,port:server.address().port,scene,workerPid:process.pid,gpu:await gpu()});
