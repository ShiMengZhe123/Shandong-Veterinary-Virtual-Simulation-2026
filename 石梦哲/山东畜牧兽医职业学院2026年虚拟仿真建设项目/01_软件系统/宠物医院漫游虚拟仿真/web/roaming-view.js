import * as THREE from 'three';
import {clone} from 'three/addons/utils/SkeletonUtils.js';

export function createRoamingView({scene, eye, button, canvas, blocked, changed}){
  const camera=eye.clone();
  const actor=new THREE.Group();
  const offset=new THREE.Vector3();
  const aim=new THREE.Vector3();
  const lastPosition=new THREE.Vector3();
  let enabled=false,mixer,walk,idle,positionKnown=false;
  actor.name='漫游操作者';
  actor.visible=false;
  scene.add(actor);

  function attach(model,animations){
    const avatar=clone(model);
    const bounds=new THREE.Box3().setFromObject(avatar);
    const height=bounds.max.y-bounds.min.y;
    if(!Number.isFinite(height)||height<=0)throw new Error('漫游角色缺少有效几何');
    const scale=1.68/height;
    avatar.scale.multiplyScalar(scale);
    avatar.position.y=-bounds.min.y*scale;
    actor.add(avatar);
    mixer=new THREE.AnimationMixer(avatar);
    const walking=animations.find(clip=>/^walk/i.test(clip.name));
    const standing=animations.find(clip=>/idle/i.test(clip.name))||animations[0];
    if(standing)idle=mixer.clipAction(standing).play();
    if(walking&&walking!==standing)walk=mixer.clipAction(walking).setEffectiveWeight(0).play();
    button.disabled=false;
  }

  button.onclick=()=>{
    enabled=!enabled;
    positionKnown=false;
    actor.visible=enabled;
    button.textContent=enabled?'切换第一人称':'切换第三人称';
    button.setAttribute('aria-pressed',String(enabled));
    canvas.setAttribute('aria-label',enabled?'第三人称漫游画面':'第一人称漫游画面');
    changed?.();
  };

  function view(dt=0,allowed=true){
    actor.visible=enabled&&allowed;
    if(!actor.visible){positionKnown=false;return eye;}
    const {x,z}=eye.position;
    const moving=positionKnown&&Math.hypot(lastPosition.x-x,lastPosition.z-z)>.0005;
    lastPosition.copy(eye.position);
    positionKnown=true;
    if(walk){
      idle?.setEffectiveWeight(moving?0:1);
      walk.setEffectiveWeight(moving?1:0);
    }
    mixer?.update(dt);
    actor.position.set(x,0,z);
    actor.rotation.y=eye.rotation.y+Math.PI;
    camera.copy(eye,false);
    offset.set(.48,0,2.35).applyAxisAngle(THREE.Object3D.DEFAULT_UP,eye.rotation.y);
    let reach=1;
    for(let sample=.08;sample<=1.001;sample+=.08){
      if(blocked(x+offset.x*sample,z+offset.z*sample)){reach=Math.max(0,sample-.08);break;}
    }
    camera.position.addScaledVector(offset,reach);
    camera.position.y=2.22;
    aim.set(0,0,-3).applyQuaternion(eye.quaternion).add(eye.position);
    camera.lookAt(aim);
    camera.updateMatrixWorld();
    actor.visible=reach>=.24;
    return camera;
  }

  function state(){
    return {mode:enabled?'third':'first',actorVisible:actor.visible,camera:(enabled?camera:eye).position.toArray(),
      avatar:actor.position.toArray()};
  }
  return {attach,view,state,visible:()=>actor.visible,owns:node=>{for(;node;node=node.parent)if(node===actor)return true;return false;}};
}
