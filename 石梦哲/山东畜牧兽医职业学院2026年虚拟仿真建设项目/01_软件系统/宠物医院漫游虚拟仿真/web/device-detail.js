
import * as THREE from 'three';

const steel=new THREE.MeshStandardMaterial({color:0x9caeb9,metalness:.52,roughness:.34});
const rubber=new THREE.MeshStandardMaterial({color:0x263c44,roughness:.82});
const trim=new THREE.MeshStandardMaterial({color:0x527986,metalness:.19,roughness:.55});
const bezel=new THREE.MeshStandardMaterial({color:0x163438,roughness:.38});
const fastener=new THREE.CylinderGeometry(1,1,.32,10);
fastener.rotateX(Math.PI/2);
const unit=new THREE.BoxGeometry();
const materials={
  enamel:{roughness:.31,metalness:.10},
  steel:{roughness:.34,metalness:.44},
  grip:{roughness:.79,metalness:.06},
  pad:{roughness:.56,metalness:.03}
};
const finishCache=new WeakMap();

function setFinishes(root){
  root.traverse(mesh=>{
    const old=mesh.material;
    if(!mesh.isMesh||!materials[old?.name])return;
    if(!finishCache.has(old)){
      const material=old.clone();
      Object.assign(material,materials[old.name]);
      finishCache.set(old,material);
    }
    mesh.material=finishCache.get(old);
  });
}

function attach(parent,name,part,geometry,material,position,scale){
  const mesh=new THREE.Mesh(geometry,material);
  mesh.name=name;
  mesh.userData.part=part;
  mesh.position.set(...position);
  mesh.scale.set(...scale);
  mesh.userData.part=parent.userData.part||part;
  parent.add(mesh);
  return mesh;
}

function panel(screen){
  if(!screen)return;
  const range=screen.geometry.boundingBox||new THREE.Box3().setFromBufferAttribute(screen.geometry.attributes.position);
  const center=range.getCenter(new THREE.Vector3());
  const size=range.getSize(new THREE.Vector3());
  const face=range.max.z+.0015;
  attach(screen,'detail_panel_trim','显示区域',unit,bezel,[center.x-.014,center.y,face],[size.x*.74,size.y*.63,.003]);
  for(let i=0;i<3;i++){
    attach(screen,'detail_control_key_'+i,'显示区域',unit,i===0?trim:rubber,
      [center.x+size.x*.39,center.y+size.y*(i-1)*.235,face+.004],[.013,.012,.009]);
  }
}

function scanner(root){
  const screen=root.getObjectByName('panel_glass');
  panel(screen);
  const support=root.getObjectByName('slide');
  if(support){
    const raw=support.geometry.boundingBox||new THREE.Box3().setFromBufferAttribute(support.geometry.attributes.position);
    for(const side of [-1,1]){
      attach(support,'detail_slide_strip_'+side,'床体滑轨',unit,steel,
        [side*(raw.max.x+.001),raw.min.y+.062,(raw.min.z+raw.max.z)/2],[.008,.022,raw.max.z-raw.min.z-.08]);
    }
  }
  const entrance=root.getObjectByName('entrance');
  if(entrance){
    const raw=entrance.geometry.boundingBox||new THREE.Box3().setFromBufferAttribute(entrance.geometry.attributes.position);
    const center=raw.getCenter(new THREE.Vector3()),re=(raw.max.x-raw.min.x)*.46;
    for(let i=0;i<6;i++){
      const angle=i*Math.PI/3;
      const node=attach(entrance,'detail_flange_fastener_'+i,'孔口内缘',fastener,steel,
        [center.x+Math.cos(angle)*re,center.y+Math.sin(angle)*re,center.z+.013],[.010,.010,.010]);
      // Keep the fasteners behind the rim's forwardmost surface.
      node.position.z=Math.min(node.position.z,raw.max.z-.004);
    }
  }
}

function surgery(root){
  const foot=root.getObjectByName('foot_control');
  if(foot){
    for(let i=0;i<5;i++)attach(foot,'detail_pedal_tread_'+i,'脚踏区',unit,rubber,[.24,.086,.294+i*.018],[.12,.006,.006]);
  }
  for(const [i,name] of ['left_rail_mount_0','left_rail_mount_1','right_rail_mount_0','right_rail_mount_1'].entries()){
    const bracket=root.getObjectByName(name);
    if(!bracket)continue;
    const raw=bracket.geometry.boundingBox||new THREE.Box3().setFromBufferAttribute(bracket.geometry.attributes.position);
    const center=raw.getCenter(new THREE.Vector3());
    const screw=attach(bracket,'detail_rail_fastener_'+i,'附件轨支座',fastener,steel,
      [center.x,raw.max.y+.001,center.z],[.009,.009,.009]);
    screw.rotation.x=-Math.PI/2;
  }
}

// Editable design geometry. Coordinates are asset-local metres and follow the source GLB nodes.
const gasket=new THREE.MeshStandardMaterial({color:0x51616a,roughness:.72});
const enamel=new THREE.MeshStandardMaterial({color:0xd9e1df,roughness:.33,metalness:.08});
const indicator=new THREE.MeshStandardMaterial({color:0x77bcb3,emissive:0x255752,emissiveIntensity:.42,roughness:.38});
const bolt=new THREE.CylinderGeometry(.008,.010,.006,12);
bolt.rotateX(Math.PI/2);
function rounded(parent,name,part,position,[w,h,d],material,r=.012){
  const b=Math.min(w*.18,h*.18,d*.20,r);
  const outline=new THREE.Shape().moveTo(-w/2+b,-h/2+b);
  outline.lineTo(w/2-b,-h/2+b);outline.lineTo(w/2-b,h/2-b);outline.lineTo(-w/2+b,h/2-b);outline.closePath();
  const geometry=new THREE.ExtrudeGeometry(outline,{depth:d-b*2,bevelEnabled:true,bevelSegments:3,bevelThickness:b,bevelSize:b});
  geometry.translate(0,0,-d/2+b);
  return attach(parent,name,part,geometry,material,position,[1,1,1]);
}
function vents(parent,part,x,y,z,width,count){
  rounded(parent,'detail_vent_panel',part,[x,y,z],[width,.105,.017],steel,.009);
  for(let i=0;i<count;i++)rounded(parent,'detail_vent_slot_'+i,part,[x,y-.035+i*.014,z+.010],
    [width-.037,.006,.003],rubber,.001);
}
function tube(parent,name,part,points,radius,finish){
  const spline=new THREE.CatmullRomCurve3(points.map(point=>new THREE.Vector3(...point)));
  return attach(parent,name,part,new THREE.TubeGeometry(spline,14,radius,8,false),finish,[0,0,0],[1,1,1]);
}
function scannerUpgrade(root,mri){
  const gantry=root.getObjectByName('gantry'),entrance=root.getObjectByName('entrance');
  const radius=mri?.515:.466, y=mri?1.19:1.09, face=mri?.607:.332;
  const seam=new THREE.TorusGeometry(radius+.016,.008,8,64);
  attach(entrance,'detail_aperture_gasket','孔口内缘',seam,gasket,[0,y,face],[1,1,1]);
  // The perimeter flange and its fasteners sit outside the swept board envelope.
  for(let i=0;i<8;i++){
    const angle=(i+.5)*Math.PI/4,r=radius+.048;
    attach(entrance,'detail_outer_bolt_'+i,'孔口内缘',bolt,steel,[Math.cos(angle)*r,y+Math.sin(angle)*r,face+.001],[1,1,1]);
  }
  const caseMesh=root.getObjectByName('panel_case');
  const panelX=mri?.624:.561, panelY=mri?1.258:1.158;
  for(let i=0;i<3;i++)rounded(caseMesh,'detail_membrane_key_'+i,'控制面板',
    [panelX-.065+i*.027,panelY-.046,mri?.575:.318],[.019,.011,.007],i===0?indicator:enamel,.003);
  const shoulder=mri?.67:.60;
  vents(gantry,'扫描孔机架',-shoulder,y-.14,mri?.592:.316,.207,6);
  const plinth=root.getObjectByName('plinth');
  rounded(plinth,'detail_plinth_endcap','机架底座',[0,.090,mri?.65:.379],[mri?1.39:1.24,.099,.034],gasket,.012);
  const fixed=root.getObjectByName('bed_base');
  for(const sign of [-1,1]){
    const shoe=rounded(fixed,'detail_guide_shoe_'+sign,'检查床底座',[sign*.221,.287,1.30],[.053,.048,.53],steel,.009);
    shoe.name='detail_fixed_support_shoe_'+sign;
  }
  const slide=root.getObjectByName('slide');
  for(const sign of [-1,1])rounded(slide,'detail_guide_channel_'+sign,'床体滑轨',
    [sign*.172,mri?1.074:.974,1.315],[.020,.020,.78],gasket,.004);
  const bed=root.getObjectByName('bed');
  for(const sign of [-1,1])rounded(bed,'detail_deck_grip_'+sign,'检查床板',
     [sign*.244,mri?1.085:.985,1.462],[.022,.025,.62],steel,.005);
  rounded(bed,'detail_deck_endcap','检查床板',[0,mri?1.112:1.012,1.839],[.49,.051,.030],gasket,.008);
}
function tableUpgrade(root){
  const frame=root.getObjectByName('top_frame');
  for(const side of [-1,1]){
    const edge=rounded(frame,'detail_underframe_endpipe_'+side,'台架',[0,.693,side*.737],[.48,.026,.057],steel,.009);
    edge.name='detail_end_crossmember_'+side;
  }
  const movingColumn=root.getObjectByName('lift_upper');
  rounded(movingColumn,'detail_column_cap','升降内柱',[0,.653,0],[.243,.032,.282],steel,.008);
  const base=root.getObjectByName('plinth');
  for(const x of [-.244,.244])for(const z of [-.396,.396])
    rounded(base,'detail_floor_pad','底座',[x,.010,z],[.084,.020,.105],rubber,.009);
  const pedal=root.getObjectByName('foot_control');
  const part=pedal.userData.part||'脚踏区';
  rounded(pedal,'detail_pedal_hinge',part,[.241,.071,.282],[.127,.028,.022],steel,.005);
}
function radiography(root){
  const mast=root.getObjectByName('mast'),head=root.getObjectByName('head'),table=root.getObjectByName('table');
  for(const x of [-.447,-.293])
    rounded(mast,'detail_vertical_guide','立柱',[x,1.122,.132],[.025,1.28,.023],steel,.006);
  rounded(mast,'detail_carriage','立柱',[-.37,1.73,.147],[.219,.125,.061],gasket,.014);
  vents(head,head.userData.part,.34,1.61,.166,.252,6);
  tube(root.getObjectByName('arm'),'detail_tube_cable','悬臂',[[-.414,1.84,-.02],[-.296,1.868,-.02],[.227,1.849,-.02],[.374,1.718,-.06]],.014,rubber);
  for(const x of [-.301,.301])
    rounded(table,'detail_detector_guide',table.userData.part,[x,.651,0],[.031,.020,1.19],steel,.006);
}
function peripheral(root,asset){
  const node=name=>root.getObjectByName(name);
  if(asset==='A01'){
    const shell=node('shell');
    for(let i=0;i<14;i++)rounded(shell,'detail_oak_slat',shell.userData.part,[-.704+i*.108,.432,.310],[.017,.62,.030],i%2?steel:trim,.006);
    rounded(shell,'detail_visitor_fascia',shell.userData.part,[0,.432,.306],[1.55,.68,.021],enamel,.018);
  }
  if(asset==='A13'||asset==='A36'){
    const deck=node('deck_frame');
    const extent=asset==='A36'?.43:.69;
    for(const x of [-.27,.27])rounded(deck,'detail_underdeck_reinforcement',deck.userData.part,
      [x,asset==='A36'?.734:.754,0],[.041,.033,2*extent],steel,.007);
    const column=node('column');
    const capY=asset==='A36'?.648:.668;
    rounded(column,'detail_upper_column_collar',column.userData.part,[0,capY,0],
      [asset==='A36'?.282:.277,.040,asset==='A36'?.286:.453],gasket,.008);
  }
  if(asset==='A20'){
    const head=node('head');
    const rim=new THREE.TorusGeometry(.244,.009,8,56);
    const ring=attach(head,'detail_lamp_retainer',head.userData.part,rim,steel,[.32,.154,0],[1,1,1]);
    ring.rotation.x=Math.PI/2;
    const handle=node('handle');
    const sleeve=new THREE.CylinderGeometry(.027,.027,.059,22);
    attach(handle,'detail_grip_sleeve',handle.userData.part,sleeve,gasket,[.32,.096,0],[1,1,1]);
  }
  if(asset==='A21'){
    const column=node('column');
    rounded(column,'detail_service_door',column.userData.part,[0,.399,.211],[.404,.438,.019],enamel,.031);
    vents(column,column.userData.part,0,.285,.224,.24,6);
    rounded(column,'detail_service_latch',column.userData.part,[.143,.501,.227],[.057,.029,.012],gasket,.006);
  }
  if(asset==='A22'||asset==='A35'){
    const housing=node('housing'),center=asset==='A35'?1.06:1.21;
    const group=rounded(housing,'detail_power_switch',housing.userData.part,
      [asset==='A35'?.130:.16,center-.078,.044],[.025,.016,.009],indicator,.004);
    group.name='detail_monitor_power_switch';
    vents(housing,housing.userData.part,0,center,-.038,.226,6);
  }
  if(['A26','A27','A28','A29'].includes(asset)&&node('enclosure')){
    const hood=node('hood'),bounds=new THREE.Box3().setFromBufferAttribute(hood.geometry.attributes.position);
    const x=(bounds.max.x-bounds.min.x)*.69;
    rounded(hood,'detail_hood_seam',hood.userData.part,[0,bounds.min.y+.005,bounds.max.z],
      [x,.010,.008],gasket,.003);
  }
  if(asset==='A25'){
    const chassis=node('chassis');
    rounded(chassis,'detail_hinge_cover',chassis.userData.part,[0,.155,-.139],[.111,.036,.034],enamel,.010);
  }
  if(asset==='A34'){
    const worktop=node('worktop');
    rounded(worktop,'detail_worktop_rear_rail',worktop.userData.part,[0,.960,-.309],[1.47,.026,.038],steel,.007);
  }
  if(asset==='A39'){
    const basin=node('basin');
    attach(basin,'detail_basin_strainer',basin.userData.part,
      new THREE.CylinderGeometry(.040,.040,.008,22),steel,[.16,.810,-.108],[1,1,1]);
    for(let i=0;i<6;i++)attach(basin,'detail_drain_slot',basin.userData.part,unit,rubber,
      [.16,.815,-.132+i*.009],[.034,.002,.003]);
  }
}

export function detailEquipment(root,asset){
  if(['A19','A30','A31','A32'].includes(asset))setFinishes(root);
  if(asset==='A31'||asset==='A32'){
    scanner(root);
    scannerUpgrade(root,asset==='A32');
  }else if(asset==='A19'){
    surgery(root);
    tableUpgrade(root);
  }else if(asset==='A30')radiography(root);
  else peripheral(root,asset);
}

export function detailScale(root){
  const original=root.getObjectByName('scale_display');
  const zero=root.getObjectByName('scale_zero');
  if(!original||!zero||original.parent!==root||zero.parent!==root)return;
  const [x,y,z]=original.position.toArray();
  const part=original.userData.part||'显示屏';
  const bezel=rounded(root,'detail_scale_bezel',part,[x,y,z+.046],[.345,.183,.017],gasket,.012);
  bezel.raycast=()=>{};
  const glass=rounded(root,'detail_scale_glass',part,[x,y+.015,z+.056],[.278,.113,.008],trim,.006);
  glass.raycast=()=>{};
  const key=rounded(root,'detail_scale_zero_key','归零键',[zero.position.x,zero.position.y,zero.position.z+.020],
    [.09,.066,.016],indicator,.009);
  key.raycast=()=>{};
}

export function detailReceptionAccessories(root,asset){
  const name=asset==='A05'?'导视面板':asset==='A09'?'拾便袋卷':'喷雾瓶体';
  if(asset==='A05'){
    rounded(root,'wayfinding-metal-back',name,[0,.115,-.009],[.86,.258,.048],steel,.014);
    for(const x of [-.411,.411]){
      rounded(root,'wayfinding-channel',name,[x,.115,.017],[.028,.229,.019],gasket,.006);
      attach(root,'wayfinding-hidden-bracket',name,unit,rubber,[x*.82,.115,-.040],[.075,.134,.018]);
    }
  }
  if(asset==='A09'){
    const spool=new THREE.TorusGeometry(.030,.008,9,36);
    const shell=rounded(root,'bag-dispenser-shell',name,[0,.046,0],[.119,.089,.082],trim,.016);
    shell.rotation.z=.045;
    for(const x of [-.058,.058]){
      const cap=attach(root,'bag-dispenser-spool-cap',name,spool,steel,[x,.046,0],[1,1,1]);
      cap.rotation.y=Math.PI/2;
    }
    rounded(root,'bag-feed-slot',name,[0,.043,.043],[.072,.014,.006],rubber,.003);
    rounded(root,'bag-feed-tab',name,[0,.039,.052],[.057,.008,.027],enamel,.002);
  }
  if(asset==='A10'){
    const cap=new THREE.CylinderGeometry(.029,.031,.036,24);
    attach(root,'spray-thread-collar',name,cap,steel,[0,.164,0],[1,1,1]);
    rounded(root,'spray-pivot-bezel',name,[0,.215,.037],[.051,.040,.037],enamel,.010);
    tube(root,'curved-trigger',name,[[0,.207,.054],[0,.183,.049],[0,.166,.039]],.008,rubber);
    rounded(root,'wipes-dispensing-lid','湿巾盒',[.126,.050,0],[.118,.020,.064],enamel,.008);
    rounded(root,'wipes-dispensing-slot','湿巾盒',[.126,.062,0],[.059,.003,.019],gasket,.001);
  }
}
