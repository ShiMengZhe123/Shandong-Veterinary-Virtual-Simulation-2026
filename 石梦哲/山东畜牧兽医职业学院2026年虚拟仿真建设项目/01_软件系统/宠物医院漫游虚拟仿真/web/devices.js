import * as THREE from 'three';
import {detailEquipment,detailReceptionAccessories} from './device-detail.js';

const colors={
  shell:0xe8efed, steel:0xa8babd, ink:0x30444c, teal:0x61988c,
  slate:0x698596, amber:0xebbd43, blue:0x619cb8, glass:0xa9d8de,
  pad:0x769899, display:0x163b3f, red:0xbb4f55
};
const materials=new Map(Object.entries(colors).map(([key,color])=>[key,
  new THREE.MeshStandardMaterial({color,roughness:key==='steel'?.36:.65,metalness:key==='steel'?.45:0})
]));
const cube=new THREE.BoxGeometry(1,1,1);
const cylinder=new THREE.CylinderGeometry(1,1,1,20);
const sphere=new THREE.SphereGeometry(1,16,10);

function shape(group, geometry, part, size, pos, material) {
  const mesh=new THREE.Mesh(geometry,materials.get(material));
  mesh.name=part;
  mesh.userData.part=part;
  mesh.scale.set(...size);
  mesh.position.set(...pos);
  group.add(mesh);
  return mesh;
}
const box=(g,part,w,h,d,x,y,z,m='shell')=>shape(g,cube,part,[w,h,d],[x,y,z],m);
const rod=(g,part,r,h,x,y,z,m='steel')=>shape(g,cylinder,part,[r,h,r],[x,y,z],m);
const orb=(g,part,w,h,d,x,y,z,m='shell')=>shape(g,sphere,part,[w,h,d],[x,y,z],m);

function elbow(g,part,points,radius,m='ink') {
  const curve=new THREE.CatmullRomCurve3(points.map(p=>new THREE.Vector3(...p)));
  return shape(g,new THREE.TubeGeometry(curve,16,radius,8,false),part,[1,1,1],[0,0,0],m);
}
function ring(g,part,r,t,x,y,z,m='steel') {
  return shape(g,new THREE.TorusGeometry(r,t,10,28),part,[1,1,1],[x,y,z],m);
}
function screen(g,w,h,x,y,z,m='slate') {
  box(g,'显示器外壳',w,h,.045,x,y,z,m);
  box(g,'显示区域',w*.86,h*.78,.007,x,y,z+.025,'display');
  for(let i=0;i<3;i++)box(g,'状态指示',w*.08,.016,.008,x-w*.29+i*w*.11,y+.032,z+.03,'teal');
}
function controls(g,x,y,z,n=3) {
  for(let i=0;i<n;i++) {
    const knob=rod(g,'控制旋钮',.018,.022,x+i*.052,y,z,i===0?'teal':'ink');
    knob.rotation.x=Math.PI/2;
  }
}
function bench(g,w,d,h,top='steel',base='shell') {
  box(g,'台面',w,.08,d,0,h-.04,0,top);
  for(const x of [-w*.42,w*.42])for(const z of [-d*.38,d*.38]){
    box(g,'支腿',.047,h-.10,.047,x,(h-.1)/2,z,base);
    box(g,'脚垫',.065,.036,.065,x,.02,z,'ink');
  }
  box(g,'横撑',w*.84,.045,.07,0,.23,-d*.25,base);
}
function cabinet(g,w,d,h,base='shell') {
  box(g,'箱体',w*.97,h*.9,d*.96,0,h*.50,0,base);
  box(g,'底座',w*.9,h*.11,d*.91,0,h*.055,0,'ink');
  box(g,'顶盖',w,h*.08,d,0,h*.955,0,'steel');
  for(const side of [-1,1]){
    box(g,'前门',w*.465,h*.77,.036,side*w*.242,h*.49,d/2,base);
    box(g,'门把手',.018,h*.32,.035,side*w*.064,h*.49,d/2+.028,'steel');
  }
}
function bin(g,m,w=.28,h=.45) {
  rod(g,'容器',w/2,h*.84,0,h*.43,0,m);
  rod(g,'桶沿',w*.54,.029,0,h*.845,0,'ink');
  const lid=rod(g,'顶盖',w*.54,.027,0,h*.89,0,m);
  box(g,'脚踏板',w*.3,.024,.11,0,.027,w*.46,'ink');
  lid.userData.motion={axis:'y',distance:.085};
  return lid;
}
function handheld(g,length,width,m='shell') {
  box(g,'手柄',width,width*.64,length*.77,0,width*.34,.025,m);
  orb(g,'尾部',width*.5,width*.34,.037,0,width*.34,length*.405,'slate');
  rod(g,'工作端',width*.20,length*.29,0,width*.31,-length*.48,'steel').rotation.x=Math.PI/2;
}
function analyzer(g,w,d,h,m='shell') {
  box(g,'分析仪外壳',w,h*.88,d,0,h*.47,0,m);
  box(g,'上盖',w*.96,h*.13,d*.91,0,h*.94,-.009,'steel');
  screen(g,w*.54,h*.29,-w*.10,h*.66,d*.52);
  box(g,'样本入口',w*.49,h*.11,.014,w*.07,h*.27,d*.515,'ink');
  controls(g,-w*.33,h*.14,d*.53,2);
  return box(g,'样本托盘',w*.39,.026,d*.37,w*.07,h*.24,d*.35,'slate');
}
function scanner(g,diameter,backDepth,body) {
  const r=diameter*.5, y=r+.21;
  box(g,'机架底座',diameter,.19,backDepth,0,.095,0,'steel');
  const frame=ring(g,'扫描孔机架',r*.74,r*.245,0,y,0,body);
  frame.scale.z=backDepth/(2*r*.245);
  ring(g,'孔口内缘',r*.51,.026,0,y,backDepth*.51,'slate');
  box(g,'检查床底座',.55,.30,1.48,0,.15,.96,'ink');
  box(g,'床体滑轨',.36,.18,1.55,0,y-.20,.91,'steel');
  return box(g,'检查床板',.54,.085,1.75,0,y-.092,1.03,'pad');
}
function patientTable(g,w,d,h,m='pad') {
  box(g,'落地底盘',w*.83,.095,d*.70,0,.049,0,'steel');
  box(g,'升降立柱',w*.28,h-.14,d*.22,0,h*.46,0,'ink');
  box(g,'台架',w,.076,d,0,h-.10,0,'steel');
  const top=box(g,'承托台面',w,.078,d*.96,0,h-.024,0,m);
  return top;
}

const makers={
  A01(g) {
    cabinet(g,1.65,.61,.90,'teal');
    box(g,'接待台面',1.76,.07,.76,0,.91,0);
    box(g,'访客台沿',1.55,.06,.2,0,1.09,-.34,'teal');
    box(g,'前饰板',1.51,.115,.019,0,.72,-.316,'steel');
  },
  A02(g) {
    screen(g,.40,.242,0,.29,0,'ink');
    rod(g,'显示器支架',.026,.14,0,.122,0);
    box(g,'底座',.21,.025,.15,0,.014,0,'ink');
    box(g,'键盘',.30,.023,.10,0,.015,.17,'slate');
    orb(g,'鼠标',.032,.015,.045,.212,.018,.17,'slate');
  },
  A03(g) {
    box(g,'打印机机身',.37,.16,.31,0,.081,0);
    box(g,'进纸盖',.32,.037,.264,0,.176,-.021,'slate');
    box(g,'出纸口',.285,.035,.017,0,.10,.161,'ink');
    return box(g,'出纸托盘',.255,.019,.14,0,.071,.153,'steel');
  },
  A04(g) {screen(g,.72,.29,0,.15,0); box(g,'壁挂支架',.50,.14,.04,0,.15,-.038,'steel');},
  A07(g) {
    box(g,'急救箱箱体',.31,.24,.15,0,.12,0);
    box(g,'门板',.278,.208,.029,0,.123,.087,'shell');
    box(g,'急救标识横杠',.106,.028,.006,0,.122,.104,'red');
    box(g,'急救标识竖杠',.028,.106,.006,0,.122,.104,'red');
    box(g,'挂锁扣',.025,.05,.03,.143,.122,.092,'steel');
  },
  A08(g) {
    rod(g,'防滑碗座',.143,.026,0,.014,0,'ink');
    rod(g,'盛水碗底',.123,.044,0,.039,0,'steel');
    ring(g,'碗沿',.117,.012,0,.07,0).rotation.x=Math.PI/2;
    rod(g,'碗内水面',.108,.006,0,.063,0,'glass');
  },
  A09(g) {
    rod(g,'拾便袋卷',.041,.078,0,.042,0,'teal').rotation.z=Math.PI/2;
    rod(g,'卷芯',.012,.085,0,.042,0,'ink').rotation.z=Math.PI/2;
    box(g,'抽取片',.078,.005,.06,0,.02,.052,'teal');
  },
  A10(g) {
    rod(g,'喷雾瓶体',.051,.15,0,.076,0,'glass');
    rod(g,'瓶颈',.024,.05,0,.172,0,'steel');
    box(g,'喷嘴与扳机',.057,.038,.082,0,.201,.008,'ink');
    box(g,'湿巾盒',.14,.045,.08,.126,.024,0,'shell');
  },
  A11(g) {return bin(g,'amber');},
  A12(g) {return bin(g,'slate',.30,.44);},
  A14(g) {
    ring(g,'指环',.019,.004,-.023,.024,.061).rotation.x=-Math.PI/2;
    ring(g,'指环',.019,.004,.023,.024,.061).rotation.x=-Math.PI/2;
    for(const x of [-.026,.026]) {
      const arm=box(g,'撑杆',.009,.013,.141,x,.021,-.016,'steel');
      arm.rotation.y=x*4;
    }
    rod(g,'连接轴',.014,.015,0,.023,.017);
  },
  A15(g) {
    elbow(g,'导音管',[[-.086,.04,-.074],[-.044,.028,.025],[.006,.025,.075],[.09,.035,.041]],.007);
    for(const x of [-.086,-.049])box(g,'耳管',.011,.014,.057,x,.049,-.078,'steel');
    rod(g,'听诊头',.028,.016,.091,.025,.04);
  },
  A16(g) {
    handheld(g,.136,.031,'teal');
    box(g,'读数窗',.018,.007,.037,0,.025,.01,'display');
  },
  A17(g) {
    box(g,'器具托盘',.32,.026,.21,0,.016,0,'steel');
    for(const x of [-.105,-.07,-.035,0,.035,.07,.105]){
      rod(g,'针具',.0025,.126,x,.038,-.011).rotation.x=Math.PI/2;
      rod(g,'针柄',.004,.028,x,.038,.05,'amber').rotation.x=Math.PI/2;
    }
  },
  A18(g) {
    bench(g,.73,1.75,.78,'pad');
    box(g,'头枕',.40,.075,.23,0,.811,-.57,'teal');
    for(const x of [-.32,.32])box(g,'软包收边',.026,.035,1.69,x,.785,0,'slate');
  },
  A19(g) {
    patientTable(g,.67,1.64,.87,'steel');
    for(const x of [-.28,.28])box(g,'附件轨',.036,.053,1.45,x,.765,0,'ink');
    return box(g,'可视床板',.60,.024,1.48,0,.907,0,'pad');
  },
  A20(g) {
    rod(g,'顶座',.12,.29,0,.53,0,'steel');
    elbow(g,'悬臂',[[0,.43,0],[0,.26,0],[.18,.21,0],[.29,.10,0]],.029);
    const head=new THREE.Group();
    head.position.set(.29,.08,0);
    g.add(head);
    rod(head,'灯罩',.29,.074,0,0,0,'shell');
    for(let i=0;i<7;i++){
      const a=i*Math.PI*2/7;
      rod(head,'灯珠',.045,.018,.18*Math.cos(a),-.042,.18*Math.sin(a),'glass');
    }
    rod(head,'调节手柄',.027,.12,0,-.095,0,'ink');
    head.userData.motion={axis:'x',distance:.11};
    return head;
  },
  A21(g) {
    cabinet(g,.57,.53,1.07);
    screen(g,.364,.23,0,1.32,.07);
    controls(g,-.15,1.09,.289,5);
    for(const x of [-.19,.19]) {
      rod(g,'气瓶筒',.087,.53,x,.41,-.17,'teal');
      rod(g,'气瓶接口',.036,.065,x,.70,-.17);
      elbow(g,'管线',[[x,.70,-.16],[x-.22,.89,.16],[x,.90,.35]],.018);
    }
  },
  A22(g) {
    rod(g,'移动立柱',.03,1.08,0,.60,0);
    rod(g,'脚架基座',.24,.048,0,.065,0,'ink');
    for(const x of [-.15,.15])for(const z of [-.12,.12])orb(g,'脚轮',.037,.037,.028,x,.035,z,'slate');
    screen(g,.42,.25,0,1.28,0);
    elbow(g,'连接线',[[.17,1.24,.04],[.23,.95,.04],[.09,.82,-.02]],.012);
  },
  A23(g) {
    for(const x of [-.49,.49])box(g,'柜侧板',.044,1.78,.42,x,.89,0,'steel');
    for(const y of [.11,.52,.93,1.34,1.77])box(g,'层板',1,.035,.42,0,y,0);
    for(let i=0;i<6;i++){
      const x=-.37+(i%3)*.34, y=i<3?.60:1.02;
      rod(g,'储物瓶',.044,.13,x,y,0,i%2?'shell':'glass');
      rod(g,'储物瓶盖',.048,.023,x,y+.077,0,'teal');
    }
  },
  A24(g) {cabinet(g,1.31,.61,.88);box(g,'配药台面',1.39,.066,.69,0,.897,0,'steel');},
  A25(g) {
    rod(g,'离心机机身',.15,.18,0,.095,0,'shell');
    const lid=rod(g,'透明视盖',.148,.029,0,.194,0,'glass');
    rod(g,'转子可视区',.092,.016,0,.213,0,'slate');
    screen(g,.113,.05,0,.10,.138);
    lid.userData.motion={axis:'y',distance:.09};
    return lid;
  },
  A26(g) {return analyzer(g,.43,.48,.46,'shell');},
  A27(g) {return analyzer(g,.29,.37,.22,'teal');},
  A28(g) {
    box(g,'底座',.24,.041,.32,0,.022,0,'ink');
    elbow(g,'弯臂',[[0,.036,-.099],[0,.25,-.13],[0,.36,-.041],[0,.38,.04]],.032,'steel');
    box(g,'载物台',.156,.025,.134,0,.16,.038,'ink');
    rod(g,'物镜组',.031,.062,0,.24,.031,'steel');
    for(const x of [-.028,.028])rod(g,'目镜',.014,.082,x,.389,.063,'ink').rotation.x=Math.PI/5;
    rod(g,'调焦旋钮',.029,.019,.048,.224,-.077,'slate').rotation.z=Math.PI/2;
  },
  A29(g) {return analyzer(g,.34,.39,.27,'slate');},
  A30(g) {
    box(g,'立柱',.24,2.08,.25,-.37,1.04,0,'steel');
    box(g,'机架脚座',.65,.084,.62,-.26,.043,0,'ink');
    box(g,'悬臂',.75,.12,.12,0,1.79,0,'slate');
    box(g,'球管外壳',.34,.23,.33,.33,1.67,0);
    patientTable(g,.65,1.32,.67);
    return box(g,'探测器托板',.39,.04,.40,.28,.90,0,'slate');
  },
  A31(g) {return scanner(g,1.83,.59,'shell');},
  A32(g) {return scanner(g,2.04,1.22,'slate');},
  A33(g) {
    cabinet(g,.44,.48,.92,'teal');
    screen(g,.31,.21,0,1.12,0);
    elbow(g,'镜体软管',[[-.16,1.04,.05],[-.29,.69,.22],[-.19,.44,.31],[.18,.50,.29],[.17,.76,.25]],.019);
    box(g,'镜体手柄',.04,.11,.04,.17,.80,.25,'ink');
  },
  A34(g) {
    cabinet(g,1.51,.65,.97,'teal');
    box(g,'护理台面',1.59,.06,.72,0,.983,0,'steel');
    screen(g,.34,.226,.39,1.19,-.03);
    box(g,'记录板',.24,.023,.17,-.40,1.02,.06,'shell');
  },
  A35(g) {
    rod(g,'撑杆',.026,.96,0,.52,0);
    rod(g,'脚架',.225,.07,0,.073,0,'ink');
    screen(g,.36,.233,0,1.09,0);
    elbow(g,'连接线',[[.12,1.07,.038],[.19,.88,.08],[.17,.66,.17]],.010);
  },
  A36(g) {
    patientTable(g,.69,1.03,.83,'teal');
    rod(g,'侧撑杆',.026,.82,-.31,1.23,-.37,'steel');
    elbow(g,'横杆',[[-.31,1.56,-.37],[-.29,1.66,-.37],[.12,1.66,-.37]],.021,'steel');
  },
  A37(g) {
    handheld(g,.17,.043,'ink');
    for(let i=0;i<7;i++)box(g,'刀头齿',.004,.007,.017,-.021+i*.007,.024,-.098,'steel');
  },
  A38(g) {
    for(const x of [-.057,-.015]){
      ring(g,'剪刀指环',.015,.004,x,.025,.064).rotation.x=Math.PI/2;
      box(g,'剪刃',.010,.009,.112,x,.026,-.009,'steel').rotation.y=x*6+.19;
    }
    box(g,'梳背',.021,.019,.144,.056,.025,0,'ink');
    for(let i=0;i<10;i++)box(g,'梳齿',.039,.006,.004,.075,.022,-.066+i*.013,'steel');
  },
  A39(g) {
    cabinet(g,.96,.63,.76);
    box(g,'洗护槽底',.93,.085,.60,0,.812,0,'steel');
    for(const x of [-.44,.44])box(g,'槽侧板',.045,.25,.60,x,.964,0,'steel');
    box(g,'背挡板',.95,.33,.052,0,1.013,-.282,'steel');
    elbow(g,'水嘴',[[.23,1.01,-.24],[.23,1.23,-.24],[.23,1.23,-.03],[.23,1.19,-.01]],.019,'steel');
  },
  A40(g) {
    cabinet(g,.75,.64,.80,'teal');
    box(g,'门框',.60,.53,.050,0,.435,.36,'slate');
    box(g,'观察窗',.51,.36,.018,0,.447,.389,'glass');
    for(let i=0;i<5;i++)box(g,'通风条',.29,.009,.012,0,.247+i*.031,.402,'ink');
  },
  A41(g) {cabinet(g,.51,.52,.82);screen(g,.26,.086,0,.67,.284);controls(g,-.11,.56,.292,3);}
};

export const PROCEDURAL_ASSETS = Object.keys(makers);

// Fit the existing support to the underside of the deck or guide rail.
function fitSupport(root,baseName,deckName){
  const base=root.getObjectByName(baseName),deck=root.getObjectByName(deckName);
  if(!base?.isMesh||!deck?.isMesh)return;
  const baseBounds=new THREE.Box3().setFromObject(base,true);
  const deckBounds=new THREE.Box3().setFromObject(deck,true);
  const height=baseBounds.max.y-baseBounds.min.y;
  const contact=deckBounds.min.y+.008;
  if(height<=0||contact<=baseBounds.max.y)return;
  const scale=(contact-baseBounds.min.y)/height;
  const localFloor=(baseBounds.min.y-base.position.y)/base.scale.y;
  const previousFloor=base.position.y+localFloor*base.scale.y;
  base.scale.y*=scale;
  base.position.y=previousFloor-localFloor*base.scale.y;
}

export function equipmentFactory(pack, label, refined=new Map()) {
  const cache=new Map();
  function template(asset) {
    if(cache.has(asset))return cache.get(asset);
    const root=new THREE.Group();
    let movement;
    if(refined.has(asset)){
      root.add(refined.get(asset).clone(true));
      if(asset==='A30')fitSupport(root,'table_base','table');
      if(asset==='A31'||asset==='A32')fitSupport(root,'bed_base','slide');
    }else if(asset==='A05'){
      const sign=label('科室导视',[0,0,0],.85,.23);
      root.add(sign);
      sign.userData.part='导视面板';
    }else if(asset==='A13'){
      const couch=pack.getObjectByName('004-examination-couch');
      if(!couch)throw Error('现有设备库缺少诊断台');
      const model=couch.clone(true);
      model.position.set(0,0,0);
      model.rotation.y=Math.PI/2;
      model.traverse(node=>{
        if(node.isMesh){
          const part=node.name===THREE.PropertyBinding.sanitizeNodeName(couch.name+'/0')?'台架':'台面与底座';
          node.userData.part=part;
        }
      });
      root.add(model);
    }else {
      const maker=makers[asset];
      if(!maker)throw Error('未找到设备模型 '+asset);
      movement=maker(root);
    }
    if(movement&&!movement.userData.motion)movement.userData.motion={axis:'z',distance:.16};
    detailEquipment(root,asset);
    if(["A05","A09","A10"].includes(asset))detailReceptionAccessories(root,asset);
    cache.set(asset,root);
    return root;
  }
  return function build(placement, yaw=0) {
    const root=template(placement.asset).clone(true);
    root.name=placement.id;
    root.position.set(...placement.position);
    root.rotation.y=yaw;
    return root;
  };
}
