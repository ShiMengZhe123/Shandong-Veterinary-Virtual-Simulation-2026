import * as THREE from 'three';
import {clone as cloneSkinned} from '/vendor/addons/utils/SkeletonUtils.js';
import {plan as planWalk} from '/wayfinding.js';

const inspect=(station,label)=>({station,label,clip:'Inspect',duration:2.4,actor:0});
const operate=(station,label,motions={},options={})=>({station,label,clip:'Operate',
  duration:3.4,actor:0,motions,...options});
const transfer=(station,label,motions={},options={})=>({station,label,clip:'Carry',
  duration:3.4,actor:1,motions,...options});
const result=(station,label)=>({station,label,clip:'Record',duration:2.5,actor:1});
const processes={
  m01:{
    steps:[inspect('washer','检查安瓿与清洗机构'),
      operate('washer','执行模拟清洗与喷淋',{washer:['lift','liquid']},{spray:true}),
      operate('tunnel','观察干燥灭菌模拟状态',{tunnel:['pulse']}),
      transfer('conveyor','输送洗后安瓿',{conveyor:['travel','roller']},{transport:'bottle'}),
      result('conveyor','记录安瓿转序结果')],
    actions:{spray:1,autowash:1,confirm_heat:2,day_mode:2,transfer:3},
  },
  m02:{
    steps:[inspect('tank_concentrate','核对模拟原料与浓配罐'),
      operate('tank_concentrate','模拟投料及浓配搅拌',{tank_concentrate:['rotate','liquid']}),
      operate('pump_filter','打开过滤输送回路',{pump_filter:['rotate','pulse']},{flow:['pump_filter']}),
      operate('tank_dilute','观察稀配液位与搅拌',{tank_dilute:['rotate','liquid']}),
      result('qc_station','记录模拟样品检查')],
    actions:{charge_water:1,add_material:1,stir_concentrate:1,pump_transfer:2,filter_inspect:2,
      receive_dilute:3,add_dilution:3,stir_dilute:3,sample_final:4},
  },
  m03:{
    steps:[inspect('feed_line','检查安瓿进料与导轨'),
      operate('filling_head','观察灌装机构与模拟灌装',{feed_line:['travel','roller'],filling_head:['lift']},{transport:'bottle'}),
      operate('seal_machine','观察拉丝封口机构',{seal_machine:['lift']}),
      transfer('qc_station','转送模拟灌封成品',{qc_station:['travel','roller']},{transport:'bottle'}),
      result('qc_station','记录封口外观检查')],
    actions:{check_feed:0,set_fill:1,trial_seal:2,auto_start:3,inspect_product:4},
  },
  m04:{
    steps:[inspect('autoclave','检查灭菌柜前门与托盘'),
      transfer('sterilizer_cart','推送教学灭菌车至待装区',{}, {clip:'Push',transport:'cart'}),
      operate('autoclave_controls','关闭前门并运行模拟循环',{autoclave:['pulse']},{duration:4,door:'locked'}),
      operate('autoclave_controls','确认循环结束并释放后门',{}, {door:'released'}),
      transfer('inspection_table','后门开启与检漏结果观察',{}, {door:'rear',clip:'Inspect'}),
      result('inspection_table','记录模拟检漏结果')],
    actions:{check_chamber:0,load_cart:1,run_cycle:2,cycle_complete:3,open_rear:4,inspect_leak:5},
  },
  m05:{
    steps:[inspect('bottle_feed','核查口服液瓶与输送线'),
      operate('oral_filler','输送瓶体并模拟灌装',{bottle_feed:['travel','roller'],oral_filler:['lift']},{transport:'bottle'}),
      operate('capper','驱动轧盖头与旋转工作台',{capper:['rotate','lift']}),
      result('qc_station','抽查模拟装量、封口与外观')],
    actions:{check_bottles:0,start_fill:1,transfer_capper:2,start_capper:2,inspect_oral:3},
  },
  m06:{
    steps:[inspect('lyophilizer','检查冻干箱体和观察窗'),
      transfer('shelf_stack','搬运教学托盘至装载站位',{}, {transport:'tray',clip:'Load'}),
      operate('lyophilizer_controls','关闭箱门并查看预冻阶段',{lyophilizer_controls:['rotate']},{door:'locked'}),
      operate('lyophilizer_controls','观察一次干燥与真空系统',{lyophilizer_controls:['rotate']},{door:'locked',clip:'Inspect'}),
      operate('lyophilizer_controls','核对再干燥模拟趋势',{lyophilizer_controls:['rotate']},{door:'locked',clip:'Inspect'}),
      transfer('shelf_stack','结束循环，打开箱门并取出样品',{}, {transport:'tray',clip:'Load',door:'open'}),
      result('shelf_stack','记录模拟冻干结果')],
    actions:{check_chamber:0,load_trays:1,pre_freeze:2,primary_dry:3,secondary_dry:4,finish_lyo:5,inspect_curve:4},
  },
  m07:{
    steps:[inspect('extractor','检查模拟原料和提取罐'),
      operate('extractor','模拟加料及提取搅拌',{extractor:['rotate','liquid']}),
      operate('filter_vessel','过滤并输送到暂存罐',{filter_vessel:['pulse'],holding_tank:['liquid']},{flow:['filter_vessel','holding_tank']}),
      operate('evaporator','观察模拟浓缩液位与流向',{evaporator:['rotate','liquid']},{flow:['evaporator']}),
      result('qc_station','记录模拟浓缩检查结果')],
    actions:{check_extract:0,charge_extract:1,mix_extract:1,drain_extract:2,filter_extract:2,
      feed_evaporator:3,concentrate:3,inspect_extract:4},
  },
};

const companionChecks={
  m01:{phase:2,station:'washer',label:'复核洗瓶工位'},
  m02:{phase:3,station:'tank_concentrate',label:'记录浓配的模拟状态'},
  m03:{phase:2,station:'feed_line',label:'检查进料导轨'},
  m04:{phase:2,station:'inspection_table',label:'准备检漏记录'},
  m05:{phase:2,station:'bottle_feed',label:'检查进料瓶体'},
  m06:{phase:3,station:'shelf_stack',label:'核对备用托盘'},
  m07:{phase:3,station:'extractor',label:'记录提取工位状态'}
};

const local=new THREE.Vector3(), center=new THREE.Vector3(), pivot=new THREE.Vector3(), target=new THREE.Vector3();
const toward=new THREE.Vector3(), from=new THREE.Vector3(), parentRotation=new THREE.Quaternion();
const adjustment=new THREE.Quaternion(), inverse=new THREE.Quaternion(), identity=new THREE.Quaternion();
const actorNames=['设备操作员','物料与质量检查员'];
const span=(point,other)=>Math.hypot(point.x-other.x,point.z-other.z);
const clamp01=x=>THREE.MathUtils.clamp(x,0,1);
const blend=(x,a,b)=>THREE.MathUtils.smoothstep(x,a,b);
const pressSteps=new Set(['day_mode','cabinet_power','run_cycle','power_up','extract_repeat_heat','evaporator_stop','start_fill','set_fill']);
const pieceSteps=new Set(['install_filter','spray_valve','transfer_valve','cart_into_cabinet','unload_cart',
  'reject_ampoules','leak_reject','oral_reject','hydraulic_stop','aseptic_transfer','drain_condensate']);

function createStaff(asset, index, module, placement){
  const model=cloneSkinned(asset.scene);
  const object=new THREE.Group();
  const scale=index===0?.94:.87;
  model.scale.setScalar(scale);
  model.position.y=.014*scale;
  object.add(model);
  object.name='生产工作人员_'+module+'_'+(index+1);
  object.userData={actorId:placement.instanceId,role:placement.role,room:module};
  const materials=new Map();
  model.traverse(node=>{
    if(!node.isMesh)return;
    node.castShadow=true;
    if(index){
      const material=node.material;
      if(!materials.has(material)){
        const copy=material.clone();
        if(/Worker|Brown|Gloves/.test(material.name))copy.color.multiply(new THREE.Color('#b7d3f6'));
        materials.set(material,copy);
      }
      node.material=materials.get(material);
    }
  });
  const mixer=new THREE.AnimationMixer(model);
  const gripClip=asset.animations.find(clip=>clip.name==='PharmaFingerGrip');
  const clips=new Map(asset.animations.filter(clip=>clip!==gripClip).map(clip=>[clip.name,mixer.clipAction(clip)]));
  const joints=Object.fromEntries(['UpperArmR','LowerArmR','Index4R_end','HandL','HandR','FootL','FootR']
    .map(name=>[name,model.getObjectByName(name)]));
  const arms=Object.fromEntries(['L','R'].map(side=>[side,{
    shoulder:model.getObjectByName('Shoulder'+side),upper:model.getObjectByName('UpperArm'+side),
    elbow:model.getObjectByName('LowerArm'+side),wrist:model.getObjectByName('Hand'+side),
    palm:model.getObjectByName('PharmaPalm_'+side),index:model.getObjectByName('PharmaIndexContact_'+side),
  }]));
  const affected=[];
  const fingers=[];
  for(const track of gripClip?.tracks||[]){
    const joint=model.getObjectByName(THREE.PropertyBinding.parseTrackName(track.name).nodeName);
    if(!joint||!track.name.endsWith('.quaternion'))continue;
    const values=track.createInterpolant().evaluate(gripClip.duration*.58);
    fingers.push({joint,rest:joint.quaternion.clone(),closed:new THREE.Quaternion().fromArray(values)});
  }
  function pose(name){
    if(!clips.has(name))name='QuietIdle';
    const next=clips.get(name);
    if(this.current===next)return;
    this.current?.stop();
    next.reset().play();
    this.current=next;
    this.clip=name;
  }
  return {actor:object,model,mixer,pose,joints,arms,fingers,affected,chest:model.getObjectByName('Chest'),
    materials,current:null,clip:'',home:null};
}

function restoreBody(staff){
  for(const [joint,rotation] of staff.affected)joint.quaternion.copy(rotation);
  staff.affected.length=0;
  if(staff.hipPosition){
    staff.model.getObjectByName('Hips').position.copy(staff.hipPosition);
    staff.hipPosition=null;
  }
  for(const {joint,rest} of staff.fingers)joint.quaternion.copy(rest);
}
function animateBody(staff, delta){
  restoreBody(staff);
  staff.mixer.update(delta);
  staff.actor.updateMatrixWorld(true);
}
function lean(staff, angle){
  const bone=staff.chest;
  if(!bone)return;
  staff.affected.push([bone,bone.quaternion.clone()]);
  bone.parent.getWorldQuaternion(parentRotation);
  toward.set(1,0,0).applyQuaternion(inverse.copy(parentRotation).invert());
  bone.quaternion.premultiply(adjustment.setFromAxisAngle(toward,angle));
  bone.updateMatrixWorld(true);
}
function staffHeadUp(staff, neck, angle){
  staff.affected.push([neck,neck.quaternion.clone()]);
  neck.parent.getWorldQuaternion(parentRotation);
  toward.set(1,0,0).applyQuaternion(inverse.copy(parentRotation).invert());
  neck.quaternion.premultiply(adjustment.setFromAxisAngle(toward,angle));
  neck.updateMatrixWorld(true);
}
function crouch(staff, depth, forward=0){
  if(depth<=0)return;
  const hips=staff.model.getObjectByName('Hips');
  if(!hips)return;
  const [left,right]=['L','R'].map(side=>Object.fromEntries(
    ['UpperLeg','LowerLeg','Foot'].map(name=>[name,staff.model.getObjectByName(name+side)])));
  const feet=[left,right].map(leg=>leg.Foot&&{
    point:leg.Foot.getWorldPosition(new THREE.Vector3()),
    rotation:leg.Foot.getWorldQuaternion(new THREE.Quaternion()),
  });
  staff.hipPosition=hips.position.clone();
  const lowered=hips.getWorldPosition(new THREE.Vector3());
  lowered.y-=depth;
  lowered.z-=forward;
  hips.position.copy(hips.parent.worldToLocal(lowered));
  hips.updateMatrixWorld(true);
  for(const [i,leg] of [left,right].entries()){
    if(!feet[i]||!leg.UpperLeg||!leg.LowerLeg)continue;
    const {UpperLeg,LowerLeg,Foot}=leg;
    const upper=UpperLeg.getWorldPosition(new THREE.Vector3());
    const lower=LowerLeg.getWorldPosition(new THREE.Vector3());
    const foot=Foot.getWorldPosition(new THREE.Vector3());
    const a=upper.distanceTo(lower),b=lower.distanceTo(foot);
    const drop=feet[i].point.clone().sub(upper);
    const distance=THREE.MathUtils.clamp(drop.length(),Math.abs(a-b)+.0001,a+b-.0001);
    const axis=drop.normalize();
    const pole=new THREE.Vector3(0,0,-1);
    pole.addScaledVector(axis,-pole.dot(axis)).normalize();
    const along=(a*a-b*b+distance*distance)/(2*distance);
    const knee=upper.clone().addScaledVector(axis,along).addScaledVector(pole,Math.sqrt(Math.max(0,a*a-along*along)));
    staff.affected.push([UpperLeg,UpperLeg.quaternion.clone()],[LowerLeg,LowerLeg.quaternion.clone()],
      [Foot,Foot.quaternion.clone()]);
    aim(UpperLeg,lower.clone().sub(upper),knee.clone().sub(upper),Math.PI);
    const next=LowerLeg.getWorldPosition(new THREE.Vector3());
    aim(LowerLeg,Foot.getWorldPosition(new THREE.Vector3()).sub(next),feet[i].point.clone().sub(next),Math.PI);
    LowerLeg.getWorldQuaternion(parentRotation).invert();
    Foot.quaternion.copy(parentRotation.multiply(feet[i].rotation));
    Foot.updateMatrixWorld(true);
  }
}

function aim(joint,a,b,limit){
  if(!a.lengthSq()||!b.lengthSq())return;
  joint.parent.getWorldQuaternion(parentRotation);
  adjustment.setFromUnitVectors(a.normalize(),b.normalize());
  const angle=adjustment.angleTo(identity);
  if(angle>limit)adjustment.slerp(identity,1-limit/angle);
  adjustment.premultiply(inverse.copy(parentRotation).invert()).multiply(parentRotation);
  joint.quaternion.premultiply(adjustment);
  joint.updateMatrixWorld(true);
}

function reach(staff, side, endpoint, point, influence){
  const {shoulder,upper,elbow,wrist,palm,index}=staff.arms[side];
  const end=endpoint==='index'?index||staff.joints.Index4R_end:palm||wrist;
  if(!end||!upper||!elbow||!wrist)return Infinity;
  const joints=[elbow,upper,wrist,shoulder].filter(Boolean);
  const base=joints.map(joint=>[joint,joint.quaternion.clone()]);
  staff.affected.push(...base);
  for(let pass=0;pass<15;pass++){
    if(end.getWorldPosition(local).distanceTo(point)<.0015)break;
    for(const bone of joints){
      bone.getWorldPosition(pivot);
      end.getWorldPosition(local);
      from.copy(local).sub(pivot).normalize();
      toward.copy(point).sub(pivot).normalize();
      const limit=bone===shoulder?.05:bone===wrist?.13:bone===elbow?.31:.37;
      aim(bone,from,toward,limit);
    }
  }
  for(const [bone,rotation] of base)bone.quaternion.slerp(rotation,1-influence);
  staff.actor.updateMatrixWorld(true);
  return end.getWorldPosition(local).distanceTo(point);
}

function createSterileLoading(model,doorAt){
  const rack=[];
  model.traverse(node=>{
    if(node.isMesh&&node.userData.motion==='sterile_rack'){
      rack.push({node,z:node.position.z,angle:node.rotation.x,wheel:node.userData.part==='sterile_wheel'});
    }
  });
  const travel=1.18;
  let position='front',movement=null,offset=0;
  function put(value){
    offset=value;
    for(const {node,z,angle,wheel} of rack){
      node.position.z=z+offset;
      if(wheel)node.rotation.x=angle-offset/.06;
    }
  }
  return {
    accept(step){
      if(!rack.length)return false;
      const loading=step==='cart_into_cabinet';
      const unloading=step==='unload_cart';
      if(loading&&position==='front'||unloading&&position==='chamber'){
        movement={loading,elapsed:0,start:offset,end:offset-travel};
        return true;
      }
      return false;
    },
    tick(delta){
      if(!movement||!doorAt(movement.loading?'cabinet_front':'cabinet_rear',!movement.loading))return;
      movement.elapsed+=delta;
      const t=clamp01(movement.elapsed/1.8);
      put(THREE.MathUtils.lerp(movement.start,movement.end,t*t*(3-2*t)));
      if(t===1){position=movement.loading?'chamber':'rear';movement=null;}
    },
    reset(){movement=null;position='front';put(0);},
    restore(steps){
      movement=null;
      position=steps.includes('unload_cart')?'rear':steps.includes('cart_into_cabinet')?'chamber':'front';
      put(position==='rear'?-2*travel:position==='chamber'?-travel:0);
    },
    status:()=>({available:rack.length>0,position,loading:movement?.loading===true,
      unloading:movement?.loading===false,offset,rackZ:rack.map(({node})=>node.position.z)}),
  };
}

export function createProduction({module,model,asset,world,clear,placements,modeInfo,doorAt,updatePanel}){
  const spec=processes[module];
  if(!spec||!asset)return null;
  const staff=placements.map((placement,index)=>createStaff(asset,index,module,placement));
  const nodes=[];
  model.traverse(node=>{if(node.isMesh&&node.userData.station)nodes.push(node);});
  const byStation=new Map();
  for(const node of nodes){
    const key=node.userData.station;
    if(!byStation.has(key))byStation.set(key,[]);
    byStation.get(key).push(node);
  }
  const freezeDoors=nodes.filter(node=>node.userData.motion==='freeze_door')
    .map(node=>({node,openX:node.position.x}));
  const sterileLoading=module==='m04'?createSterileLoading(model,doorAt):null;
  const bounds=new Map();
  for(const [station,meshes] of byStation){
    const box=new THREE.Box3();
    for(const node of meshes)box.expandByObject(node,true);
    bounds.set(station,box);
  }
  const position=node=>node.getWorldPosition(new THREE.Vector3());
  const kit=[];
  model.traverse(node=>{if(node.isMesh&&node.userData.processOrigin)kit.push(node);});
  function box(node){return new THREE.Box3().setFromObject(node,true);}
  function setPosition(node, point){
    node.position.copy(node.parent.worldToLocal(point.clone()));
    node.updateMatrixWorld(true);
  }
  const partName=node=>node.userData.name||node.name;
  const findPart=name=>kit.find(node=>partName(node)===name)||nodes.find(node=>partName(node)===name);
  // Seat the rejection teaching pieces on the existing bench without overlapping its fixed sample trays.
  const rejectBase=kit.find(node=>/_reject_tray$/.test(partName(node)));
  const bench=nodes.find(node=>partName(node)==='bench_surface'&&
    node.userData.station===rejectBase?.userData.targetStation);
  if(rejectBase&&bench){
    const baseline=position(rejectBase);
    const worktop=box(bench);
    const next=worktop.getCenter(new THREE.Vector3()).add(new THREE.Vector3(.18,0,.275));
    next.y=worktop.max.y+.009;
    const movement=next.sub(baseline);
    for(const item of kit.filter(node=>node.userData.reject||/_reject_tray/.test(partName(node)))){
      setPosition(item,position(item).add(movement));
      item.userData.processOrigin=item.position.toArray();
    }
  }
  function anchor(phase){
    const meshes=byStation.get(phase.station)||[];
    const stationBox=bounds.get(phase.station);
    const button=phase.clip==='Operate'&&(meshes.find(node=>/^(?:controls_button|console_key)1$/.test(node.name))
      ||meshes.find(node=>/^console_key\d*$/.test(node.name)));
    const contact=button?new THREE.Box3().setFromObject(button).getCenter(new THREE.Vector3()):null;
    if(contact)contact.z=new THREE.Box3().setFromObject(button).max.z+.007;
    const cartHandle=phase.clip==='Push'&&meshes.find(node=>node.userData.part==='cart_handle');
    const handleBox=cartHandle?new THREE.Box3().setFromObject(cartHandle):null;
    const focus=contact||handleBox?.getCenter(new THREE.Vector3())||
      stationBox?.getCenter(new THREE.Vector3())||new THREE.Vector3(0,1,-1);
    const x=THREE.MathUtils.clamp(focus.x+(contact?-.17:0),-5.05,5.05);
    const z=contact?contact.z+.48:handleBox?handleBox.max.z+.53:
      Math.min(.7,(stationBox?.max.z??-.9)+.62);
    const choices=[[x,z],[x,z+.25],[x-.32,z+.35],[x+.32,z+.35],[x,.05]];
    const safe=choices.find(([cx,cz])=>clear(cx,cz));
    const point=new THREE.Vector3(safe?.[0]??x,0,safe?.[1]??.2);
    return {id:module+'/'+phase.station+'/'+phase.clip,point,focus,contact};
  }
  const phases=spec.steps.map(phase=>({...phase,anchor:anchor(phase)}));
  const check=companionChecks[module];
  const companionPhase=check&&result(check.station,check.label);
  if(companionPhase)companionPhase.anchor=anchor(companionPhase);
  staff.forEach((person,index)=>{
    person.home=new THREE.Vector3(...placements[index].position);
    person.actor.position.copy(person.home);
    person.actor.rotation.y=Math.PI;
    person.pose('QuietIdle');
    world.add(person.actor);
  });

  const equipment=nodes.map(node=>({node,kind:node.userData.motion||
    (/roller/.test(node.name)?'roller':null),position:node.position.clone(),
    rotation:node.rotation.clone(),scale:node.scale.clone()}))
    .filter(item=>['rotate','lift','travel','liquid','pulse','roller'].includes(item.kind));
  const belts=new Map();
  for(const [station,meshes] of byStation){
    const belt=meshes.find(node=>/^(transfer_)?belt$/.test(node.name));
    if(!belt)continue;
    const box=new THREE.Box3().setFromObject(belt,true);
    const width=box.max.x-box.min.x;
    belts.set(station,{start:box.min.x+.10,end:box.max.x-.10,width:width-.20});
  }
  const carried=[];
  if(module==='m04'||module==='m06'){
    const isCart=module==='m04';
    const sources=isCart?byStation.get('sterilizer_cart'):[nodes.find(node=>node.name==='lyo_shelf')];
    const point=isCart?new THREE.Vector3(-.57,0,-1.82):position(sources[0]);
    const group=new THREE.Group();
    group.name=module+(isCart?'-transport-cart-01':'-sample-tray-01');
    for(const source of sources){
      if(!source)continue;
      const mesh=source.clone();
      mesh.position.copy(position(source)).sub(point);
      if(!isCart)mesh.scale.multiply(new THREE.Vector3(.29,1,.45));
      group.add(mesh);
    }
    group.visible=false;
    world.add(group);
    carried.push({group,point,sources:isCart?sources:[],kind:isCart?'cart':'tray'});
  }

  const emitters=[];
  const particleGeometry=new THREE.SphereGeometry(.027,8,6);
  const droplet=new THREE.MeshBasicMaterial({color:0x83e2ff,transparent:true,opacity:.78});
  const liquid=new THREE.MeshBasicMaterial({color:0x52ddda});
  for(const node of nodes.filter(node=>/^washer_spray_tip/.test(node.name))){
    const point=position(node);
    const mesh=new THREE.Mesh(particleGeometry,droplet);
    mesh.visible=false;mesh.name=module+'-spray-'+emitters.length;world.add(mesh);
    emitters.push({mesh,point,kind:'spray'});
  }
  for(const node of nodes.filter(node=>/^pipe/.test(node.name))){
    const localBox=node.geometry.boundingBox??(node.geometry.computeBoundingBox(),node.geometry.boundingBox);
    const size=localBox.getSize(new THREE.Vector3());
    const index=size.y>=size.x&&size.y>=size.z?1:size.x>=size.z?0:2;
    const mesh=new THREE.Mesh(particleGeometry,liquid);
    mesh.visible=false;mesh.name=module+'-flow-'+emitters.length;world.add(mesh);
    const a=localBox.getCenter(new THREE.Vector3()),b=a.clone();
    a.setComponent(index,localBox.min.getComponent(index));b.setComponent(index,localBox.max.getComponent(index));
    node.localToWorld(a);node.localToWorld(b);
    // Use an exterior flow indicator where the original pipe is opaque.
    a.y+=.065;b.y+=.065;
    const [point,end]=a.x<=b.x?[a,b]:[b,a];
    emitters.push({mesh,point,end,station:node.userData.station,kind:'flow'});
  }

  let phaseIndex=0,cycles=0,elapsed=0,speed=1,paused=false,drawingAt=-1;
  let chosen=phases[0],plan=null,companion=null,gestureTime=0,lastContact=null;
  let interactive=null,materialCount=0,operation=null,snapshot=null;
  let retryAt=0, arrived=false;
  const contactQueue=[];
  let contactState=null;
  let contactReport=null;
  let lastCompletedContact=null;
  const operatedObjects=new Map();
  let m04CartOffset=new THREE.Vector3();

  function controlContact(step){
    const button=step.id==='start_fill'&&findPart('oral_start_button')||
      (byStation.get(step.equipment)||[]).find(node=>/^(controls_button|console_key)1$/.test(node.name));
    if(!button)return [];
    return [{kind:'button',step:step.id,button}];
  }
  function contacts(step){
    if(pressSteps.has(step.id))return controlContact(step);
    if(step.id==='load_trays'||step.id==='finish_lyo'){
      const tray=findPart('freeze_training_tray'),shelf=findPart('lyo_shelf1'),guide=findPart('freeze_tray_guide');
      if(!tray||!shelf||!guide)return [];
      const shelfBox=box(shelf),trayBox=box(tray),guideBox=box(guide);
      const halfHeight=(trayBox.max.y-trayBox.min.y)/2;
      const inside=position(tray);
      inside.y=shelfBox.max.y+halfHeight;
      inside.z=shelfBox.max.z-(trayBox.max.z-inside.z)-.010;
      const chamber={shelf,guide,liftY:Math.max(shelfBox.max.y,guideBox.max.y)+halfHeight+.012};
      return [{kind:'tray',step:step.id,items:[tray],destination:step.id==='load_trays'?inside:null,
        revert:step.id==='finish_lyo',chamber}];
    }
    if(step.id==='aseptic_transfer'){
      const sample=findPart('freeze_sample_transfer'),guide=findPart('freeze_training_tray');
      if(!sample||!guide)return [];
      return [{kind:'handoff',step:step.id,items:[sample],guide}];
    }
    if(step.id==='load_cart'){
      const items=byStation.get('sterilizer_cart');
      if(!items?.length)return [];
      const grip=items.find(node=>node.userData.part==='cart_handle');
      return [{kind:'cart',step:step.id,items,
        grip,offset:new THREE.Vector3(0,0,.28)}];
    }
    if(!pieceSteps.has(step.id))return [];
    const parts=kit.filter(node=>(node.userData.processStep===step.id||node.userData.returnStep===step.id)&&
      (node.userData.reject||step.id!=='reject_ampoules'));
    if(step.id==='reject_ampoules'){
      const samples=new Map();
      for(const node of parts){
        const id=partName(node).replace(/_(?:body|tip)$/,'');
        if(!samples.has(id))samples.set(id,[]);
        samples.get(id).push(node);
      }
      return [...samples.values()].map(items=>({kind:'reject',step:step.id,items,offset:new THREE.Vector3(0,0,.30)}));
    }
    return parts.map(node=>{
      const data=node.userData,revert=data.returnStep===step.id;
      const offset=new THREE.Vector3(0,data.travelY||0,data.reject?.30:data.travelZ||0);
      return {kind:data.reject?'reject':data.turn?'valve':
        step.id==='cart_into_cabinet'||step.id==='unload_cart'||step.id==='aseptic_transfer'?'tray':'part',
        step:step.id,items:[node],offset,revert,turn:data.turn||0,
        returnOffset:step.id==='unload_cart'?m04CartOffset:null};
    });
  }

  function prepareHandoff(item){
    const [receiver,giver]=staff;
    const [sample]=item.items;
    const origin=position(sample);
    const shape=box(sample),guide=box(item.guide);
    const end=origin.clone();
    end.y=guide.max.y+(origin.y-shape.min.y);
    end.z=THREE.MathUtils.clamp(origin.z,guide.min.z+.062,guide.max.z-.062);
    end.x+=.115;
    const operators=[
      {person:giver,side:'R',offset:-1},
      {person:receiver,side:'L',offset:1},
    ];
    for(const operator of operators){
      const {person,offset}=operator;
      const point=new THREE.Vector3(origin.x+(offset<0?.40:.46)*offset,0,shape.max.z+.36);
      const path=route(person,point);
      if(!path)return null;
      const movement=path.slice(1).map((p,i)=>span(p,path[i]));
      operator.plan={path,movement,distance:movement.reduce((sum,length)=>sum+length,0)};
    }
    operatedObjects.set(sample,{point:origin.clone(),yaw:sample.rotation.y});
    return {item,person:giver,operators,sample,origin,end,shape,guide,displacement:end.clone().sub(origin),
      elapsed:0,stage:'approach',samples:0,maxDistance:0,distanceTravelled:0};
  }

  function animateHandoff(action,delta,held){
    if(!held)action.elapsed+=delta;
    const {item,operators,sample,origin,end,shape,guide}=action;
    const approach=Math.max(...operators.map(({plan})=>plan.distance/1.36));
    if(action.elapsed<approach){
      for(const {person,plan} of operators){
        walk(person,Math.min(plan.distance,action.elapsed*1.36),plan);
        person.pose(action.elapsed*1.36<plan.distance?'Walk':'QuietIdle');
        animateBody(person,delta);
      }
      return true;
    }
    const t=clamp01((action.elapsed-approach)/2.1);
    const travel=origin.clone().lerp(end,blend(t,.28,.79));
    travel.y+=.075*blend(t,.28,.43)*(1-blend(t,.66,.79));
    const hands=operators.map(({person,side,offset,plan},index)=>{
      const grip=index===0?blend(t,0,.26)*(1-blend(t,.54,.68)):blend(t,.32,.45)*(1-blend(t,.82,1));
      const holding=index===0?t>=.28&&t<=.51:t>=.46&&t<=.79;
      const point=travel.clone();
      point.x+=offset*((shape.max.x-shape.min.x)/2+.018);
      point.y+=.055+.085*(1-grip);
      point.z+=(shape.max.z-origin.z)+.038+.075*(1-grip);
      person.actor.position.copy(plan.path.at(-1));
      person.actor.rotation.y=Math.PI;
      person.pose('Carry');
      animateBody(person,delta);
      crouch(person,.13*grip,.08*grip);
      lean(person,-.78*grip);
      const distance=reach(person,side,'palm',point,1);
      for(const finger of person.fingers){
        if(finger.joint.name.endsWith(side))finger.joint.quaternion.slerp(finger.closed,grip);
      }
      person.actor.updateMatrixWorld(true);
      const palm=person.arms[side].palm;
      return {actor:person.actor.userData.actorId,side,node:palm.name,holding,distance,
        palm:palm.getWorldPosition(new THREE.Vector3()).toArray(),target:point.toArray()};
    });
    const holding=hands.filter(hand=>hand.holding);
    if(holding.length){
      action.samples++;
      action.maxDistance=Math.max(action.maxDistance,...holding.map(hand=>hand.distance));
    }
    if(t>=.28){
      const transition=blend(t,.46,.51);
      const contactWeight=blend(t,.28,.37)*(1-blend(t,.68,.79));
      for(const [index,hand] of hands.entries()){
        const offset=new THREE.Vector3().fromArray(hand.palm).sub(new THREE.Vector3().fromArray(hand.target));
        travel.addScaledVector(offset,contactWeight*(index===0?1-transition:transition));
      }
      setPosition(sample,travel);
    }
    action.distanceTravelled=Math.max(action.distanceTravelled,travel.distanceTo(origin));
    action.stage=holding.length?'holding':t>.79?'release':'reach';
    const sampleBox=box(sample);
    contactReport={kind:item.kind,step:item.step,stage:action.stage,samples:action.samples,progress:t,
      maxWhileHeld:action.maxDistance,travel:action.distanceTravelled,hands,handNodes:hands.map(hand=>hand.node),
      parts:[{id:partName(sample),position:position(sample).toArray(),visible:sample.visible}],
      shelfContact:{sample:sampleBox.min.toArray().concat(sampleBox.max.toArray()),
        guide:guide.min.toArray().concat(guide.max.toArray())}};
    if(t===1){
      lastCompletedContact=contactReport;
      contactState=null;
    }
    return true;
  }
  function startContact(){
    if(!contactQueue.length){contactState=null;return;}
    const item=contactQueue.shift();
    if(item.kind==='handoff'){
      contactState=prepareHandoff(item);
      if(!contactState){
        contactReport={step:item.step,kind:item.kind,stage:'blocked',reason:'双人交接站位不可达'};
        lastCompletedContact=contactReport;
      }
      return;
    }
    const person=staff[item.kind==='cart'||item.kind==='tray'||item.kind==='reject'?1:0];
    const moving=item.items||[];
    const poses=moving.map(node=>{
      if(!operatedObjects.has(node))operatedObjects.set(node,{point:position(node),yaw:node.rotation.y});
      return {node,start:position(node),yaw:node.rotation.y};
    });
    const initial=poses[0]?.start;
    const shape=item.button?box(item.button):moving.reduce((result,node)=>result.union(box(node)),new THREE.Box3());
    const contactShape=item.grip?box(item.grip):shape;
    const focus=contactShape.getCenter(new THREE.Vector3());
    const pick=focus.clone();
    if(item.kind==='button')pick.z=contactShape.max.z+.002;
    else if(item.kind==='cart'||item.kind==='tray')pick.z=contactShape.max.z;
    else {pick.z=shape.max.z;pick.y=shape.max.y-.014;}
    if(item.kind==='cart')pick.y=item.grip?focus.y:shape.max.y-.010;
    if(item.chamber){pick.y=shape.max.y+.049;pick.z+=.037;}
    const home=operatedObjects.get(moving[0])?.point;
    const drop=item.destination||(item.revert?home?.clone().add(item.returnOffset||new THREE.Vector3()):null)
      ||initial?.clone().add(item.offset||new THREE.Vector3());
    const displacement=drop&&initial?drop.clone().sub(initial):new THREE.Vector3();
    const endGrip=pick.clone().add(displacement);
    const midPoint=pick.clone().lerp(endGrip,.5);
    const twoHands=item.kind==='cart'||item.kind==='tray';
    const separation=item.kind==='cart'?Math.min(.24,(contactShape.max.x-contactShape.min.x)*.37):item.chamber?(shape.max.x-shape.min.x)/2+.017:
      Math.min(.19,(shape.max.x-shape.min.x)*.40);
    const closer=item.kind==='reject'?-.18:0;
    const standOffs=item.chamber?[.47,.51,.55,.59,.60,.61,.62,.63,.67]:[.32,.38,.27,.44,.51,.60,.72];
    const front=item.chamber?Math.min(pick.z,endGrip.z):Math.max(pick.z,endGrip.z);
    const stands=standOffs.flatMap(off=>[0,.12,-.12].map(dx=>
      new THREE.Vector3(midPoint.x+dx+(twoHands?0:.14),0,front+off+closer-
        (item.kind==='cart'?displacement.z:0))));
    let path=null;
    for(const stand of stands){
      path=route(person,stand);
      if(path)break;
    }
    contactReport={step:item.step,kind:item.kind,stage:path?'approach':'blocked',distance:null,
      reason:path?null:'找不到可达接触站位',grip:item.grip?partName(item.grip):null,parts:moving.map(partName)};
    if(!path){lastCompletedContact=contactReport;return;}
    const movement=path.slice(1).map((p,i)=>span(p,path[i]));
    const distance=movement.reduce((total,v)=>total+v,0);
    const stand=path.at(-1),motion=displacement.clone().setY(0);
    if(item.kind!=='cart'||!clear(stand.x+motion.x,stand.z+motion.z))motion.set(0,0,0);
    contactState={item,person,poses,pick,endGrip,displacement,twoHands,separation,stand,motion,
      plan:{path,movement,distance},elapsed:0,maxDistance:0,samples:0,distanceTravelled:0,
      stage:'approach',buttonPosition:item.button?.position.clone(),initialFrame:null,worstFrame:null};
  }

  function animateContact(delta,held){
    if(!contactState&&!held)startContact();
    const action=contactState;
    if(!action)return false;
    if(action.item.kind==='handoff')return animateHandoff(action,delta,held);
    const {item,person,pick,endGrip,poses,twoHands,separation,displacement}=action;
    const routeDuration=action.plan.distance/1.36;
    if(!held)action.elapsed+=delta;
    if(item.chamber&&freezeDoors.some(({node,openX})=>Math.abs(node.position.x-openX)>.003)){
      action.elapsed=Math.min(action.elapsed,routeDuration);
    }
    const elapsed=action.elapsed;
    if(elapsed<routeDuration){
      walk(person,elapsed*1.36,action.plan);
      person.pose('Walk');
      animateBody(person,delta);
      return true;
    }
    if(action.stage==='approach'){
      person.actor.position.copy(action.plan.path.at(-1));
      person.actor.rotation.y=Math.PI;
      person.pose(item.kind==='button'?'Operate':item.kind==='cart'?'Push':'Carry');
    }
    const t=clamp01((elapsed-routeDuration)/1.68);
    const grip=blend(t,0,.25)*(1-blend(t,.83,1));
    const transfer=item.chamber?blend(t,.39,.67):blend(t,.30,.77);
    person.actor.position.copy(action.stand).addScaledVector(action.motion,transfer);
    const stretch=pick.clone().lerp(endGrip,transfer);
    if(item.chamber){
      const lift=item.chamber.liftY+(pick.y-poses[0].start.y);
      stretch.y=THREE.MathUtils.lerp(pick.y,lift,blend(t,.30,.39))
        +(endGrip.y-lift)*blend(t,.67,.77);
    }
    if(item.kind==='reject')stretch.y+=.09*Math.sin(transfer*Math.PI);
    const approachClearance=item.chamber?new THREE.Vector3(0,.085,.075).multiplyScalar(1-grip):new THREE.Vector3();
    if(item.kind==='button')stretch.z-=.008*Math.sin(Math.PI*blend(t,.28,.74));
    animateBody(person,delta);
    const rejecting=item.kind==='reject';
    crouch(person,(rejecting?.22:item.kind==='tray'?.10:item.kind==='button'?.10:0)*grip,
      rejecting?.082*grip*(1-transfer):item.chamber?.164*grip*(item.revert?1-transfer:transfer):0);
    lean(person,(item.chamber?-.61:item.kind==='reject'?-.74:item.kind==='tray'?-.77:item.kind==='button'?-.54:-.24)*grip);
    if(item.chamber){
      const neck=person.model.getObjectByName('Neck');
      if(neck){
        staffHeadUp(person,neck,.25*grip);
      }
    }
    const palmTargets=twoHands?
      [['L',stretch.clone().add(new THREE.Vector3(-separation,0,0))],
       ['R',stretch.clone().add(new THREE.Vector3(separation,0,0))]]:[['L',stretch]];
    const errors=palmTargets.map(([side,point])=>reach(person,side,item.kind==='button'?'index':'palm',
      point.add(approachClearance),item.chamber?1:grip));
    const close=Math.max(...errors);
    if(item.kind!=='button'){
      for(const finger of person.fingers){
        if(twoHands||finger.joint.name.endsWith('L'))finger.joint.quaternion.slerp(finger.closed,grip);
      }
      person.actor.updateMatrixWorld(true);
    }
    if(t>=.30&&t<=.78){
      if(close>action.maxDistance){
        action.maxDistance=close;
        action.worstFrame={t,target:palmTargets.map(([,point])=>point.toArray()),
          actor:person.actor.position.toArray(),
          arm:palmTargets.map(([side])=>{
            const arm=person.arms[side];
            return [arm.upper,arm.elbow,arm.wrist,item.kind==='button'?arm.index:arm.palm]
              .map(joint=>joint?.getWorldPosition(new THREE.Vector3()).toArray());
          })};
      }
      action.samples++;
      action.stage='holding';
      if(!action.initialFrame){
        action.initialFrame=palmTargets.map(([side,point])=>
          (person.arms[side].palm||person.arms[side].wrist).getWorldPosition(new THREE.Vector3()).sub(point));
      }
    }else action.stage=t>.78?'release':'reach';
    const present=t>=.30;
    if(present){
      for(const pose of poses){
        const next=pose.start.clone().add(stretch).sub(pick);
        // Constrain the tray to its guide while both hands follow the rigid tray.
        // Other unconstrained props follow the measured offsets of their grip nodes.
        if(!item.chamber&&action.stage==='holding'&&action.initialFrame){
          const follow=new THREE.Vector3();
          for(const [index,[side,point]] of palmTargets.entries()){
            const palm=person.arms[side].palm||person.arms[side].wrist;
            follow.add(palm.getWorldPosition(new THREE.Vector3()).sub(point).sub(action.initialFrame[index]));
          }
          const margin=blend(t,.30,.38)*(1-blend(t,.71,.77));
          next.addScaledVector(follow,margin/palmTargets.length);
        }
        setPosition(pose.node,next);
        pose.node.rotation.y=THREE.MathUtils.lerp(pose.yaw,item.revert?operatedObjects.get(pose.node).yaw:pose.yaw+(item.turn||0),transfer);
        action.distanceTravelled=Math.max(action.distanceTravelled,next.distanceTo(pose.start));
      }
    }
    if(item.button){
      item.button.position.z=action.buttonPosition.z-(pick.z-stretch.z);
      action.distanceTravelled=Math.max(action.distanceTravelled,pick.z-stretch.z);
    }
    const feet=[person.joints.FootL,person.joints.FootR].map(foot=>
      foot?.getWorldPosition(new THREE.Vector3()).toArray());
    let chamber=null;
    if(item.chamber){
      const tray=box(poses[0].node),shelf=box(item.chamber.shelf),guide=box(item.chamber.guide);
      chamber={tray:tray.min.toArray().concat(tray.max.toArray()),
        shelf:shelf.min.toArray().concat(shelf.max.toArray()),
        guide:guide.min.toArray().concat(guide.max.toArray())};
    }
    contactReport={step:item.step,kind:item.kind,stage:action.stage,distances:errors,feet,chamber,
      maxWhileHeld:action.maxDistance,worstFrame:action.worstFrame,samples:action.samples,travel:action.distanceTravelled,
      parts:(item.button?[{node:item.button}]:poses).map(({node})=>
        ({id:partName(node),position:position(node).toArray(),yaw:node.rotation.y,visible:node.visible})),
      handNodes:palmTargets.map(([side])=>(item.kind==='button'?person.arms[side].index:person.arms[side].palm)?.name)};
    if(t===1){
      if(item.kind==='cart')m04CartOffset.copy(displacement);
      lastCompletedContact=contactReport;
      contactState=null;
    }
    return true;
  }

  function route(person, point){
    const start=person.actor.position.clone();
    const end=point.clone();
    const peers=staff.filter(candidate=>candidate!==person);
    const blocked=(x,z)=>!clear(x,z)||peers.some(candidate=>Math.hypot(
      x-candidate.actor.position.x,z-candidate.actor.position.z)<.46);
    const straight=(a,b)=>{
      const count=Math.max(1,Math.ceil(span(a,b)/.12));
      for(let i=0;i<=count;i++){
        const t=i/count;
        if(blocked(THREE.MathUtils.lerp(a.x,b.x,t),THREE.MathUtils.lerp(a.z,b.z,t)))return false;
      }
      return true;
    };
    if(straight(start,end))return [start,end];
    const grid=planWalk(start,[end.x,0,end.z],blocked,[-5.7,5.7,-3.6,4.72])
      ||planWalk(start,[end.x,0,end.z],blocked);
    if(!grid)return null;
    const points=[start,...grid.map(([x,z])=>new THREE.Vector3(x,0,z))];
    const path=[start];
    for(let i=1;i<points.length;){
      let far=points.length-1;
      while(far>i&&!straight(path.at(-1),points[far]))far--;
      if(!straight(path.at(-1),points[far]))return null;
      path.push(points[far]);
      i=far+1;
    }
    return path;
  }
  function begin(phase){
    chosen=phase;
    elapsed=0;
    gestureTime=0;
    lastContact=null;
    arrived=false;
    const person=staff[phase.actor];
    companion=null;
    const path=route(person,phase.anchor.point);
    if(!path){
      plan=null;
      retryAt=performance.now()+850;
      return;
    }
    const movement=path.slice(1).map((point,i)=>span(point,path[i]));
    const distance=movement.reduce((acc,length)=>acc+length,0);
    plan={path,movement,distance,duration:distance/.82};
  }
  function walk(person,distance,routePlan=plan){
    let leg=0;
    while(leg<routePlan.movement.length-1&&distance>routePlan.movement[leg])distance-=routePlan.movement[leg++];
    const a=routePlan.path[leg],b=routePlan.path[leg+1];
    if(!b)return;
    person.actor.position.lerpVectors(a,b,clamp01(distance/(routePlan.movement[leg]||1)));
    person.actor.rotation.y=Math.atan2(b.x-a.x,b.z-a.z);
  }
  function updateCompanion(person,working,demo,delta){
    if(!demo||!working||!companionPhase||phaseIndex!==check.phase||!bounds.has(check.station)){
      person.pose('QuietIdle');
      return false;
    }
    if(!companion){
      const path=route(person,companionPhase.anchor.point);
      if(!path){person.pose('QuietIdle');return false;}
      const movement=path.slice(1).map((point,index)=>span(point,path[index]));
      companion={path,movement,distance:movement.reduce((sum,length)=>sum+length,0),elapsed:0};
    }
    companion.elapsed+=delta;
    if(companion.elapsed*.95<companion.distance){
      walk(person,companion.elapsed*.95,companion);
      person.pose('Walk');
      return false;
    }
    person.actor.position.copy(companion.path.at(-1));
    const {focus}=companionPhase.anchor;
    person.actor.rotation.y=Math.atan2(focus.x-person.actor.position.x,focus.z-person.actor.position.z);
    person.pose(companionPhase.clip);
    return true;
  }
  function restoreEquipment(){
    for(const item of equipment){
      item.node.position.copy(item.position);
      item.node.rotation.copy(item.rotation);
      item.node.scale.copy(item.scale);
    }
    for(const entry of emitters)entry.mesh.visible=false;
    for(const entry of carried){
      entry.group.visible=false;
      for(const source of entry.sources)source.visible=true;
    }
  }
  function handleMaterial(phase, t, time){
    materialCount=0;
    if(!phase)return;
    for(const item of equipment){
      if(!phase.motions?.[item.node.userData.station]?.includes(item.kind))continue;
      const {node,kind,position,rotation,scale}=item;
      if(kind==='rotate')node.rotation.y=rotation.y+time*4.5;
      if(kind==='roller')node.rotation.z=rotation.z+time*7;
      if(kind==='lift')node.position.y=position.y-.09*Math.sin(time*Math.PI)**2;
      if(kind==='liquid')node.scale.y=scale.y*(1+.35*t);
      if(kind==='pulse')node.scale.y=scale.y*(1+.09*Math.sin(time*7));
      if(kind==='travel'){
        if(phase.transport!=='bottle')continue;
        const belt=belts.get(node.userData.station);
        if(!belt)continue;
        node.position.x=belt.start+(((position.x-belt.start+time*.39)%belt.width)+belt.width)%belt.width;
        materialCount++;
      }
    }
    for(const [index,entry] of emitters.entries()){
      const active=(entry.kind==='spray'&&phase.spray)||phase.flow?.includes(entry.station);
      if(!active)continue;
      const offset=(time*2.1+index*.23)%1;
      entry.mesh.position.copy(entry.point);
      if(entry.end)entry.mesh.position.lerp(entry.end,offset);
      else entry.mesh.position.y-=.19*offset;
      entry.mesh.visible=true;
      materialCount++;
    }
    for(const entry of carried){
      if(entry.kind!==phase.transport)continue;
      const person=staff[phase.actor];
      entry.group.visible=true;
      if(entry.kind==='cart'){
        entry.group.position.copy(entry.point);
        const travel=.68*Math.sin(t*Math.PI/2);
        entry.group.position.z+=travel;
        person.actor.position.z+=travel;
        person.actor.updateMatrixWorld(true);
        for(const source of entry.sources)source.visible=false;
      }else{
        const left=person.joints.HandL,right=person.joints.HandR;
        if(!left||!right){entry.group.visible=false;continue;}
        left.getWorldPosition(local);
        right.getWorldPosition(target);
        entry.group.position.copy(local).lerp(target,.5);
        entry.group.position.y-=.045;
        entry.group.rotation.y=person.actor.rotation.y;
      }
      materialCount++;
    }
  }
  function reset(){
    phaseIndex=0;
    interactive=null;
    operation=null;
    paused=false;
    reconcileContacts();
    restoreEquipment();
    sterileLoading?.reset();
    for(const person of staff){
      restoreBody(person);
      person.actor.position.copy(person.home);
      person.actor.rotation.y=Math.PI;
      person.pose('QuietIdle');
    }
    begin(phases[0]);
  }
  function student(step){
    if(sterileLoading?.accept(step.id)){
      operation=step.id;
      interactive=null;
      return true;
    }
    const mapped=spec.actions[step.id];
    const phase=Number.isInteger(mapped)?phases[mapped]:
      {...inspect(step.equipment,step.label),motions:{},anchor:anchor(inspect(step.equipment,step.label))};
    const next=contacts(step);
    if(next.length){
      contactQueue.push(...next.map(action=>({...action,label:step.label,station:step.equipment})));
      operation=step.id;
      interactive=null;
      return !pressSteps.has(step.id);
    }
    // The server has already accepted this operation. No demo clock can advance it.
    interactive=phase;
    operation=step.id;
    begin(phase);
    return false;
  }
  function reconcileContacts(){
    if(contactState?.item.button)contactState.item.button.position.copy(contactState.buttonPosition);
    for(const [node,origin] of operatedObjects){
      setPosition(node,origin.point);
      node.rotation.y=origin.yaw;
    }
    operatedObjects.clear();
    contactQueue.length=0;
    contactState=null;
    contactReport=null;
    lastCompletedContact=null;
    m04CartOffset.set(0,0,0);
  }
  function tick(dt,now){
    const status=modeInfo();
    const demo=status.mode==='study';
    const live=demo||interactive;
    const held=demo?paused:status.paused;
    const delta=held?0:dt*(demo?speed:1);
    if(!demo)sterileLoading?.tick(delta);
    let phase=live?chosen:null;
    let companionWorking=false;
    const previousContact=contactState;
    const usingContact=!demo&&animateContact(delta,held);
    const activeContact=usingContact?(contactState||previousContact):null;
    if(!usingContact&&live&&!plan&&!held&&now>=retryAt)begin(chosen);
    if(usingContact){
      for(const actor of staff){
        if(actor===activeContact?.person||activeContact?.operators?.some(({person})=>actor===person))continue;
        actor.pose('QuietIdle');
        animateBody(actor,delta);
      }
    }else if(live&&plan){
      elapsed+=delta;
      const person=staff[phase.actor];
      const traveling=elapsed<plan.duration;
      if(traveling)walk(person,elapsed*.82);
      else {
        if(plan.path.length>1)person.actor.position.copy(plan.path.at(-1));
        const p=person.actor.position;
        person.actor.rotation.y=Math.atan2(phase.anchor.focus.x-p.x,phase.anchor.focus.z-p.z);
      }
      arrived=!traveling&&span(person.actor.position,phase.anchor.point)<=.08
        &&clear(person.actor.position.x,person.actor.position.z);
      const working=arrived;
      person.pose(traveling?'Walk':working?phase.clip:'QuietIdle');
      companionWorking=updateCompanion(staff[1-phase.actor],working,demo,delta);
      for(const actor of staff)animateBody(actor,delta);
      gestureTime=working?elapsed-plan.duration:0;
      if(working&&phase.anchor.contact&&phase.clip==='Operate'){
        const movement=clamp01(gestureTime/.56)*clamp01((phase.duration-gestureTime)/.62);
        if(movement>0&&span(phase.anchor.contact,person.actor.position)<.70&&!held){
          lastContact=reach(person,'R','index',phase.anchor.contact,movement);
        }
      }
      if(demo){
        restoreEquipment();
        if(working)handleMaterial(phase,clamp01(gestureTime/phase.duration),gestureTime);
      }
      const companionTravel=companion?companion.distance/.95+1.35:0;
      if(working&&elapsed>=plan.duration+Math.max(phase.duration,companionTravel)){
        if(demo){
          if(phaseIndex===phases.length-1){cycles++;reset();}
          else begin(phases[++phaseIndex]);
        }else{interactive=null;phase=null;}
      }
    }else{
      for(const actor of staff){actor.pose('QuietIdle');animateBody(actor,delta);}
    }
    const progress=demo?(phaseIndex+(plan?clamp01(elapsed/(plan.duration+chosen.duration)):0))/phases.length:0;
    const activeActor=activeContact?.person||(phase?staff[phase.actor]:null);
    const movingProp=activeContact?.stage==='holding'&&activeContact.displacement.lengthSq()>0;
    snapshot={phase:phaseIndex+1,total:phases.length,cycles,progress,elapsed,paused:Boolean(held),speed,
      task:activeContact?.item.label||phase?.label||'等待学生操作',
      station:activeContact?.item.station||phase?.station||'',operation,
      action:activeActor?.clip||'QuietIdle',actor:activeActor?actorNames[staff.indexOf(activeActor)]:'—',
      materials:movingProp?1:materialCount,door:demo?demoDoor():null,
      contact:lastContact,anchor:phase?.anchor.id,ready:true,arrived,
      handContact:contactReport, completedContact:lastCompletedContact,queuedContacts:contactQueue.length,
      routeStatus:live?(plan?(arrived?'arrived':'walking'):'blocked'):'idle',
      companionTask:companionWorking?companionPhase.label:null,sterileLoading:sterileLoading?.status(),
      people:staff.map(person=>({id:person.actor.userData.actorId,position:person.actor.position.toArray(),clip:person.clip,
        feet:['FootL','FootR'].map(name=>person.joints[name]?.getWorldPosition(new THREE.Vector3()).toArray()??null)})),
      objects:carried.filter(entry=>entry.group.visible).map(entry=>({id:entry.group.name,position:entry.group.position.toArray()})),
    };
    if(now-drawingAt>100){
      updatePanel(snapshot,demo);
      drawingAt=now;
    }
  }
  function demoDoor(){
    const completed=phases.slice(0,phaseIndex+(arrived?1:0)).map(phase=>phase.door);
    if(module==='m04'&&(completed.includes('locked')||completed.includes('rear')))
      return {frontClosed:true,rearOpen:completed.includes('rear'),locked:!completed.includes('released')};
    if(module==='m06'&&completed.includes('locked'))
      return {frontClosed:!completed.includes('open'),rearOpen:false,locked:!completed.includes('open')};
    return null;
  }
  function dispose(){
    reconcileContacts();
    restoreEquipment();
    for(const person of staff){
      person.mixer.stopAllAction();
      person.mixer.uncacheRoot(person.model);
      world.remove(person.actor);
      for(const material of person.materials.values())material.dispose();
    }
    for(const entry of [...carried,...emitters])world.remove(entry.group||entry.mesh);
    particleGeometry.dispose();droplet.dispose();liquid.dispose();
  }
  reset();
  return {tick,student,reset,dispose,staff,demoDoor,diagnostics:()=>snapshot,isPaused:()=>paused,
    sterileLoadingState:()=>sterileLoading?.status(),
    restoreSterileLoading:steps=>sterileLoading?.restore(steps),
    trayTransferPending:()=>Boolean(contactState?.item.chamber||contactQueue.some(item=>item.chamber)),
    phases:phases.map(phase=>phase.label),pause:()=>{paused=!paused;},
    selectPhase:index=>{
      if(phases[index]){
        phaseIndex=index;
        restoreEquipment();
        begin(phases[index]);
      }
    },
    setSpeed:value=>{if([.65,1,1.5,2].includes(value))speed=value;}};
}
