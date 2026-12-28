import * as THREE from 'three';
import {clone} from 'three/addons/utils/SkeletonUtils.js';

export async function loadSceneCharacters({loader,scene,placements}){
  const unique=new Map();
  const entries=[];
  const skipped=[];
  for(const row of placements||[]){
    try {
      if(!unique.has(row.file))unique.set(row.file,loader.loadAsync(row.file));
      const {scene:base,animations}=await unique.get(row.file);
      const model=clone(base);
      const box=new THREE.Box3().setFromObject(model);
      const length=box.max.y-box.min.y;
      if(!Number.isFinite(length)||length<=0||!animations.length)throw Error('角色缺少可用蒙皮或待机动画');
      const scale=row.height/length;
      model.scale.multiplyScalar(scale);
      model.position.y=-box.min.y*scale;
      if(row.color)model.traverse(node=>{
        if(!node.isMesh||Array.isArray(node.material)||!/^Suit|^Worker|^Clothes/i.test(node.material.name))return;
        node.material=node.material.clone();
        node.material.color.set(row.color);
      });
      const actor=new THREE.Group();
      actor.name=row.id;
      actor.position.set(...row.position);
      actor.rotation.y=row.yaw;
      actor.userData={action:row.action==='reception'?'reception-guide':null,roomId:row.room,role:row.role};
      actor.add(model);
      scene.add(actor);
      const mixer=new THREE.AnimationMixer(model);
      const action=mixer.clipAction(animations[0]);
      action.play();
      mixer.update(0);
      entries.push({actor,room:row.room,mixer,action,role:row.role});
    }catch(error){skipped.push({id:row.id,error:error.message});}
  }
  return {entries,skipped};
}
