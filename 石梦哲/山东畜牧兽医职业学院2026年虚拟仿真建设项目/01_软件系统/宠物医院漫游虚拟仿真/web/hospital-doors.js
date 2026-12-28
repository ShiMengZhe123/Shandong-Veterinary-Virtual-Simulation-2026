import * as THREE from 'three';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';

const clearance=.25;
const reach=2.65;
const sensorRadius=1.8, holdRadius=2.3, closeDelay=3;

export function createHospitalDoors(definitions, root) {
  const doors=[], byLeaf=new Map();
  for(const [id,definition] of Object.entries(definitions)){
    const {center,label}=definition;
    const entry={id,center,label,position:0,target:0,leaves:[],closeWait:0,
      sensorAxis:definition.sensorAxis||(/^(main|side)-entry$/.test(id)?'x':'z'),
      passageHalfWidth:definition.passageHalfWidth||Object.values(definition.leaves)
        .reduce((width,leaf)=>width+leaf.size[1]/2,0)};
    for(const [leaf,values] of Object.entries(definition.leaves)){
      const node=new THREE.Group();
      node.name=leaf;
      node.position.set(...values.pivot);
      root.add(node);
      const item={...values,node};
      entry.leaves.push(item);
      byLeaf.set(leaf,{item,entry});
    }
    doors.push(entry);
  }

  function mount(mesh){
    const record=byLeaf.get(mesh.userData.doorLeaf);
    if(!record)throw Error('门扇组件缺少合页或滑轨定义');
    const {item}=record;
    if(!item.surfaces)item.surfaces=new Map();
    const matrix=mesh.matrixWorld.clone();
    matrix.elements[12]-=item.node.position.x;
    matrix.elements[13]-=item.node.position.y;
    matrix.elements[14]-=item.node.position.z;
    const geometry=mesh.geometry.clone().applyMatrix4(matrix);
    mesh.geometry.dispose();
    if(!item.surfaces.has(mesh.material))item.surfaces.set(mesh.material,[]);
    item.surfaces.get(mesh.material).push(geometry);
  }
  function finish(){
    for(const {item,entry} of byLeaf.values()){
      for(const [material,parts] of item.surfaces){
        const geometry=parts.length===1?parts[0]:mergeGeometries(parts);
        if(!geometry)throw Error('门扇网格无法合并');
        if(parts.length>1)for(const part of parts)part.dispose();
        const mesh=new THREE.Mesh(geometry,material);
        mesh.userData.doorId=entry.id;
        item.node.add(mesh);
      }
      delete item.surfaces;
    }
    for(const door of doors)applyPose(door,door.position);
  }
  // The source GLB is authored open. The controller exposes openness (0 closed, 1 open).
  function applyPose(door,position){
    const closure=1-position;
    for(const leaf of door.leaves){
      leaf.node.rotation.y=(leaf.rotation||0)*closure;
      leaf.node.position.z=leaf.pivot[2]+(leaf.travelZ||0)*closure;
    }
  }
  function collision(door,position,x,z,radius=clearance){
    const closure=1-position;
    for(const leaf of door.leaves){
      const angle=(leaf.rotation||0)*closure, cos=Math.cos(angle), sin=Math.sin(angle);
      const dx=x-leaf.pivot[0], dz=z-leaf.pivot[2]-(leaf.travelZ||0)*closure;
      const a=Math.max(0,Math.abs(cos*dx-sin*dz-leaf.center[0])-leaf.size[0]/2);
      const b=Math.max(0,Math.abs(sin*dx+cos*dz-leaf.center[1])-leaf.size[1]/2);
      if(a*a+b*b<radius*radius)return true;
    }
    return false;
  }
  function inOpeningSweep(door,x,z,radius=clearance){
    if(!door.leaves.some(leaf=>leaf.rotation))return false;
    const steps=Math.ceil((1-door.position)*32);
    for(let step=1;step<=steps;step++){
      if(collision(door,door.position+(1-door.position)*step/steps,x,z,radius))return true;
    }
    return false;
  }
  function movementBlocker(x,z){
    for(const door of doors){
      if(Math.abs(door.center[0]-x)>=3.2||Math.abs(door.center[2]-z)>=3.2)continue;
      if(collision(door,door.position,x,z))return 'door:'+door.id+':leaf';
      // Reserve a sample-independent margin so a player cannot step through a
      // narrow hole between sweep samples and stall the opening leaf.
      if(inOpeningSweep(door,x,z,clearance+.06))return 'door:'+door.id+':sweep';
    }
    return null;
  }
  const distance=(door,point)=>Math.hypot(point.x-door.center[0],point.z-door.center[2]);
  function inPassage(door,point){
    const dx=Math.abs(point.x-door.center[0]),dz=Math.abs(point.z-door.center[2]);
    return door.sensorAxis==='x'
      ?dx<.46&&dz<door.passageHalfWidth+.32
      :dz<.46&&dx<door.passageHalfWidth+.32;
  }
  function nearest(point,direction=null){
    let minimum=reach, closest=null;
    for(const door of doors){
      const d=distance(door,point);
      if(direction&&d>.7){
        const forward=(door.center[0]-point.x)*direction.x+(door.center[2]-point.z)*direction.z;
        if(forward/d<-.12)continue;
      }
      if(d<minimum){minimum=d;closest=door;}
    }
    return closest?{door:closest,proximity:minimum}:null;
  }
  function requestOpen(id,point){
    const door=id?doors.find(door=>door.id===id):nearest(point)?.door;
    if(!door||distance(door,point)>reach)return null;
    door.target=1;
    door.closeWait=0;
    return door;
  }
  function update(dt,point){
    let moved=false,blocked=null;
    for(const door of doors){
      const proximity=distance(door,point),occupied=inPassage(door,point);
      const approachingSwing=proximity<holdRadius&&inOpeningSweep(door,point.x,point.z,clearance+.12);
      if(proximity<=sensorRadius||occupied||approachingSwing||(door.target===0&&door.position>0&&proximity<holdRadius)){
        door.closeWait=0;
        if(door.target!==1)door.target=1;
      }else if(proximity>=holdRadius&&door.target===1&&!occupied){
        door.closeWait+=dt;
        if(door.closeWait>=closeDelay){door.target=0;door.closeWait=0;}
      }else if(proximity<holdRadius||occupied){
        door.closeWait=0;
      }
      if(door.position===door.target)continue;
      const direction=Math.sign(door.target-door.position);
      const duration=door.target===1?.8:1;
      const next=THREE.MathUtils.clamp(door.position+direction*dt/duration,0,1);
      // A visitor in the sweep pauses opening or reverses closing.
      if(collision(door,(door.position+next)/2,point.x,point.z)||collision(door,next,point.x,point.z)){
        if(direction<0){door.target=1;door.closeWait=0;blocked=door.label;}
        continue;
      }
      door.position=next;
      applyPose(door,next);
      moved=true;
    }
    return {moved,blocked};
  }
  return {mount,finish,nearest,requestOpen,update,
    movementBlocker,
    collisionLeaves:()=>doors.flatMap(door=>door.leaves.map(({node,center,size})=>({node,center,size}))),
    passage:(x,z)=>doors.some(door=>inPassage(door,{x,z})),
    state:()=>doors.map(({id,position,target,closeWait})=>({id,position,target,
      mode:position===target?(target?'open':'closed'):(target?'opening':'closing'),
      automatic:true,closeWait:Math.max(0,closeDelay-closeWait)})),
    status(id){
      const door=doors.find(item=>item.id===id);
      if(!door)return null;
      return {id:door.id,label:door.label,
        mode:door.position===door.target?(door.target?'已开启':'已关闭'):(door.target?'正在开启':'正在关闭'),
        automatic:true,position:door.position,target:door.target};
    }};
}
