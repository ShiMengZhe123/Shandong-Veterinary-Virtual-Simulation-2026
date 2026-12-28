import * as THREE from 'three';
import {createHospitalDoors} from './hospital-doors.js';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';

export const PLAN = {left:-3,right:27,rear:-8,front:12,hallRear:-2,hallFront:5};

export function installMayaHospital(scene, asset, {walls,solids,roofBatches}) {
  const batches=new Map();
  const shell=new THREE.Group();
  const environmentAssets={screens:[],motionParts:[]};
  shell.name='maya_hospital_shell';
  const doors=createHospitalDoors(asset.userData.doors||{},shell);
  asset.scene.updateMatrixWorld(true);
  asset.scene.traverse(mesh=>{
    if(!mesh.isMesh)return;
    if(mesh.userData.doorLeaf){doors.mount(mesh);return;}
    if(mesh.userData.environmentScreen||mesh.userData.environmentMotion){
      const position=new THREE.Vector3();
      const quaternion=new THREE.Quaternion();
      const scale=new THREE.Vector3();
      mesh.matrixWorld.decompose(position,quaternion,scale);
      const display=new THREE.Mesh(mesh.geometry.clone(),new THREE.MeshBasicMaterial({
        color:0xffffff,side:THREE.DoubleSide,toneMapped:false
      }));
      display.name=mesh.name;
      display.position.copy(position);
      display.quaternion.copy(quaternion);
      display.scale.copy(scale);
      shell.add(display);
      if(mesh.userData.environmentScreen)environmentAssets.screens.push({
        mesh:display,key:mesh.userData.environmentScreen
      });
      if(mesh.userData.environmentMotion)environmentAssets.motionParts.push({
        mesh:display,key:mesh.userData.environmentMotion,baseY:display.position.y
      });
      mesh.geometry.dispose();
      return;
    }
    const category=mesh.userData.section||'public';
    const zone=category==='public'?Math.floor((mesh.matrixWorld.elements[12]+3)/6):category;
    const roof=/^public_(?:weather_roof|ceiling)\d*$/.test(mesh.name);
    const key=zone+'/'+mesh.material.uuid+'/'+roof;
    if(!batches.has(key))batches.set(key,{material:mesh.material,meshes:[],roof});
    batches.get(key).meshes.push(mesh);
  });
  for(const {material,meshes,roof} of batches.values()){
    const parts=meshes.map(mesh=>mesh.geometry.clone().applyMatrix4(mesh.matrixWorld));
    const geometry=mergeGeometries(parts);
    for(const part of parts)part.dispose();
    for(const mesh of meshes)mesh.geometry.dispose();
    if(!geometry)throw Error('Maya 建筑网格无法合并');
    const chunk=new THREE.Mesh(geometry,material);
    chunk.name='maya_architecture_batch';
    shell.add(chunk);
    if(roof)roofBatches.push(chunk);
  }
  for(const {bounds,id} of asset.userData.colliders||[]){
    const shape=new THREE.Box3(new THREE.Vector3(...bounds.slice(0,3)),new THREE.Vector3(...bounds.slice(3)));
    shape.collisionId=id;
    (id.includes('wall')||id.includes('partition')||id.includes('jamb')?walls:solids).push(shape);
  }
  doors.finish();
  doors.environmentAssets=environmentAssets;
  scene.add(shell);
  return doors;
}

export function contactShadowMaterial(){
  const canvas=document.createElement('canvas');
  canvas.width=canvas.height=64;
  const ctx=canvas.getContext('2d');
  const gradient=ctx.createRadialGradient(32,32,5,32,32,32);
  gradient.addColorStop(0,'rgba(22,37,31,.32)');
  gradient.addColorStop(.55,'rgba(22,37,31,.20)');
  gradient.addColorStop(1,'rgba(22,37,31,0)');
  ctx.fillStyle=gradient;
  ctx.fillRect(0,0,64,64);
  return new THREE.MeshBasicMaterial({map:new THREE.CanvasTexture(canvas),transparent:true,depthWrite:false});
}

export function outsideWalkable(x,z) {
  return x>-7 && x<32.5 && z>-10.5 && z<14.5;
}
