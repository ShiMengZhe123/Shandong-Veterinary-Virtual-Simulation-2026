import * as THREE from 'three';
import {displayError} from './display-names.js';

const clamp=THREE.MathUtils.clamp;
const falloff=(x,center,radius)=>Math.max(0,1-Math.abs(x-center)/radius);

// Relative targets are applied to existing skinned primitives, in their bind coordinates.
export function attachGuideFace(actor,button,url,dirty=()=>{}){
  const channels=[];
  actor.traverse(node=>{
    if(!node.isSkinnedMesh||!node.geometry?.attributes.position)return;
    const skin=node.material?.name;
    if(!['Skin','Eye','Cleanroom_FaceCover'].includes(skin))return;
    const original=node.geometry.attributes.position;
    const movement=new Float32Array(original.count*3);
    let moved=0;
    for(let i=0;i<original.count;i++){
      const x=original.getX(i),y=original.getY(i),z=original.getZ(i);
      if(skin==='Eye'&&y>1.67&&y<1.72&&z>.12){
        movement[i*3+1]=(1.696-y)*.94;
      }else if(skin==='Skin'&&z>.113){
        const weight=falloff(x,0,.073)*falloff(y,1.6,.043);
        movement[i*3+1]=-.024*weight;
        movement[i*3+2]=-.004*weight;
      }else if(skin==='Cleanroom_FaceCover'&&z>.135){
        const weight=falloff(x,0,.085)*falloff(y,1.615,.045);
        movement[i*3+1]=-.012*weight;
        movement[i*3+2]=.003*weight;
      }
      if(movement[i*3+1])moved++;
    }
    if(!moved)return;
    node.geometry=node.geometry.clone();
    const target=new THREE.BufferAttribute(movement,3);
    target.name=skin==='Eye'?'GuideBlink':'GuideSpeech';
    node.geometry.morphTargetsRelative=true;
    node.geometry.morphAttributes.position=[target];
    node.updateMorphTargets();
    channels.push({skin,node,moved});
  });
  const audio=new Audio();
  audio.hidden=true;
  audio.dataset.guideRecord='';
  document.body.append(audio);
  audio.preload='none';
  let context,analyser,data,opening=0,nextBlink=3,elapsed=0,rms=0,current=0;
  let speechRequest=null, speechUrl=null, speechText='', activeButton=null;
  let activeLabel='', source='', currentBlink=0;
  const name='播放普通话欢迎词';
  function updateButton(){
    if(button)button.textContent=source==='welcome'&&!audio.paused?'暂停欢迎词':name;
    if(activeButton)activeButton.textContent=source==='speech'&&!audio.paused?'暂停播报':activeLabel;
  }
  async function prepare(){
    if(!context){
        context=new AudioContext();
        analyser=context.createAnalyser();
        analyser.fftSize=512;
        data=new Float32Array(analyser.fftSize);
        const capture=context.createMediaStreamDestination();
        context.createMediaElementSource(audio).connect(analyser);
        analyser.connect(context.destination);
        analyser.connect(capture);
        audio.guidePlayback=capture.stream;
    }
    await context.resume();
  }
  function cancelSpeech(){
    speechRequest?.abort();
    speechRequest=null;
    updateButton();
  }
  async function startWelcome(){
    cancelSpeech();
    try{
      if(source!=='welcome'){
        audio.pause();
        source='welcome';
        audio.src=url;
      }
      await prepare();
      if(source==='welcome')await audio.play();
    }catch(error){
      if(button)button.textContent='欢迎词加载失败，重试';
      throw error;
    }
  }
  if(button&&url){
    button.onclick=()=>{
      if(source==='welcome'&&!audio.paused){pauseAudio();return;}
      void startWelcome().catch(()=>{});
    };
    if(window.__smartEduRemoteProfile){
      audio.guideWelcome={play:startWelcome,pause:pauseAudio};
    }
  }

  async function speak(text,control,label){
    text=Array.from(text.trim()).slice(0,1000).join('');
    if(!text)return;
    if(speechRequest){cancelSpeech();return;}
    if(source==='speech'&&speechText===text&&!audio.paused){pauseAudio();return;}
    audio.pause();
    updateButton();
    activeButton=control;
    activeLabel=label;
    const request=new AbortController();
    speechRequest=request;
    control.removeAttribute('title');
    control.textContent='取消语音生成';
    try{
      await prepare();
      if(source!=='speech'||speechText!==text){
        const response=await fetch('/api/guide-speech',{
          method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({text}),signal:request.signal,
        });
        if(!response.ok)throw Error((await response.json()).error||'普通话播报暂不可用');
        const wave=await response.blob();
        if(request.signal.aborted)return;
        if(speechUrl)URL.revokeObjectURL(speechUrl);
        speechUrl=URL.createObjectURL(wave);
        speechText=text;
        source='speech';
        audio.src=speechUrl;
      }
      if(!request.signal.aborted)await audio.play();
    }catch(error){
      if(!request.signal.aborted){
        const message=displayError(error)||'普通话播报暂不可用';
        control.title=message;
        control.textContent='播报失败，重试';
      }
    }finally{
      if(speechRequest===request)speechRequest=null;
    }
  }
  function updatePlayback(){
    if(audio.paused){
      rms=0;opening=0;
      for(const channel of channels)if(channel.skin!=='Eye')channel.node.morphTargetInfluences[0]=0;
    }
    updateButton();
    dirty();
  }
  function pauseAudio(){
    audio.pause();
    updatePlayback();
  }
  for(const event of ['play','pause','ended'])audio.addEventListener(event,updatePlayback);
  updateButton();
  return {
    update(dt){
      elapsed+=dt;
      if(elapsed>nextBlink+.18)nextBlink=elapsed+3.4;
      const blink=elapsed>=nextBlink?Math.sin(clamp((elapsed-nextBlink)/.18,0,1)*Math.PI):0;
      rms=0;
      if(!audio.paused&&analyser){
        analyser.getFloatTimeDomainData(data);
        rms=Math.sqrt(data.reduce((sum,sample)=>sum+sample*sample,0)/data.length);
      }
      const target=clamp((rms-.005)*10,0,1);
      opening=THREE.MathUtils.lerp(opening,target,1-Math.exp(-dt*26));
      if(audio.paused)opening=0;
      for(const {skin,node} of channels)node.morphTargetInfluences[0]=skin==='Eye'?blink:opening;
      const changed=Math.abs(current-opening)>.001||Math.abs(currentBlink-blink)>.001;
      current=opening;
      currentBlink=blink;
      if(changed)dirty();
    },
    diagnostics:()=>({source,paused:audio.paused,time:audio.currentTime,rms,opening,
      channels:channels.map(({skin,node,moved})=>({skin,moved,influence:node.morphTargetInfluences[0]}))}),
    speak,
    pause(){cancelSpeech();pauseAudio();},
    dispose(){
      cancelSpeech();
      if(speechUrl)URL.revokeObjectURL(speechUrl);
      audio.pause();audio.removeAttribute('src');audio.load();
      audio.remove();
      context?.close().catch(()=>{});
      for(const {node} of channels)node.geometry.dispose();
    },
  };
}
