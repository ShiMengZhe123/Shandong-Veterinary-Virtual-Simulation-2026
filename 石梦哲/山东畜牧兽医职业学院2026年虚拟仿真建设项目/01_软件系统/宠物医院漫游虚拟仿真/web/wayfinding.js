import * as THREE from 'three';

const step=.2;
const neighbors=[[1,0],[0,1],[-1,0],[0,-1]];

function connected(ax,az,bx,bz,blocked){
  const dx=bx-ax,dz=bz-az;
  const samples=Math.max(1,Math.ceil(Math.hypot(dx,dz)/.04));
  for(let i=1;i<=samples;i++){
    if(blocked(ax+dx*i/samples,az+dz*i/samples))return false;
  }
  return true;
}

export function plan(start,goal,blocked,bounds){
  const [gridX,maxX,gridZ,maxZ]=bounds||[-8,34,-12,18];
  const columns=Math.round((maxX-gridX)/step)+1;
  const rows=Math.round((maxZ-gridZ)/step)+1;
  const index=(x,z)=>z*columns+x;
  const point=id=>[gridX+id%columns*step,gridZ+Math.floor(id/columns)*step];
  const grid=(x,z)=>[Math.round((x-gridX)/step),Math.round((z-gridZ)/step)];
  const valid=(x,z)=>x>=0&&x<columns&&z>=0&&z<rows;
  const [sx,sz]=grid(start.x,start.z);
  if(!valid(sx,sz))return null;
  const distance=(x,z)=>Math.hypot(x-goal[0],z-goal[2]);
  const previous=new Int32Array(columns*rows).fill(-2);
  const queue=new Int32Array(previous.length);
  const clear=(a,b)=>connected(a[0],a[1],b[0],b[1],blocked);
  const starts=[];
  for(let dz=-1;dz<=1;dz++){
    for(let dx=-1;dx<=1;dx++){
      if(valid(sx+dx,sz+dz))starts.push(index(sx+dx,sz+dz));
    }
  }
  starts.sort((a,b)=>{
    const [ax,az]=point(a),[bx,bz]=point(b);
    return Math.hypot(ax-start.x,az-start.z)-Math.hypot(bx-start.x,bz-start.z);
  });
  let read=0,write=0;
  for(const node of starts){
    if(!clear([start.x,start.z],point(node)))continue;
    previous[node]=-1;
    queue[write++]=node;
  }
  while(read<write){
    const id=queue[read++];
    const here=point(id);
    if(distance(...here)<.4&&clear(here,[goal[0],goal[2]])){
      const route=[[goal[0],goal[2]]];
      for(let node=id;node>=0;node=previous[node])route.push(point(node));
      route.reverse();
      return route;
    }
    const x=id%columns,z=Math.floor(id/columns);
    for(const [dx,dz] of neighbors){
      const nx=x+dx,nz=z+dz;
      if(!valid(nx,nz))continue;
      const next=index(nx,nz);
      if(previous[next]!==-2||!clear(here,point(next)))continue;
      previous[next]=id;
      queue[write++]=next;
    }
  }
  return null;
}

export function createWayfinding({scene,rooms,deviceNames,blocked,camera,mapScale,planElement,message,dirty,bounds,onRoute,deviceApproaches,onArrival,retryRoute}){
  const geometry=new THREE.BufferGeometry();
  const material=new THREE.LineBasicMaterial({color:0x087d68});
  const arrows=new THREE.LineSegments(geometry,material);
  arrows.name='walk_navigation_arrows';
  arrows.frustumCulled=false;
  arrows.raycast=()=>{};
  scene.add(arrows);

  const marker=document.createElement('span');
  marker.className='walk-map-target';
  marker.hidden=true;
  planElement.append(marker);
  let target=null,route=[],lastCheck=0,goalVector=null;
  function renderRoute(){
    const vertices=[];
    for(let i=3;i<route.length;i+=4){
      const [x,z]=route[i], [px,pz]=route[i-1];
      const d=Math.hypot(x-px,z-pz);
      if(d<.02)continue;
      const dx=(x-px)/d, dz=(z-pz)/d,y=.045;
      const bx=x-dx*.18,bz=z-dz*.18;
      vertices.push(bx+dz*.12,y,bz-dx*.12,x,y,z, x,y,z,bx-dz*.12,y,bz+dx*.12);
    }
    geometry.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
    arrows.visible=vertices.length>0;
    onRoute?.(route);
    dirty();
  }
  function cancel(text='步行路线已取消。'){
    target=null;goalVector=null;route=[];
    marker.hidden=true;
    message(text);
    renderRoute();
  }
  function start(room){
    let found;
    if(Number.isFinite(room.door_z)){
      const goal=room.navigation_position;
      const doorway=room.door_position||goal;
      const inside=Math.sign(doorway[2]-room.door_z);
      const approach=[doorway[0],doorway[1],room.door_z-inside*.9];
      const passage=[doorway[0],doorway[1],room.door_z+inside*.75];
      if(inside*(camera.position.z-room.door_z)<-.6){
        const toward=plan(camera.position,approach,blocked,bounds?.());
        const through=plan({x:approach[0],z:approach[2]},passage,blocked,bounds?.());
        const beyond=plan({x:passage[0],z:passage[2]},goal,blocked,bounds?.());
        if(toward&&through&&beyond)found=[...toward,...through.slice(1),...beyond.slice(1)];
      }
    }
    found??=plan(camera.position,room.navigation_position,blocked,bounds?.());
    if(!found&&retryRoute?.())found=plan(camera.position,room.navigation_position,blocked,bounds?.());
    if(!found){cancel('当前点位无法规划步行路线。请先移动到通道，再试一次。');return false;}
    target=room;route=found;goalVector=room.navigation_position;
    const [x,z]=mapScale(goalVector[0],goalVector[2]);
    marker.style.left=x+'%';marker.style.top=z+'%';marker.hidden=false;
    message('前往'+room.label+'，沿地面方向标记步行。');
    renderRoute();
    return true;
  }
  function update(now){
    if(!target||now-lastCheck<360)return;
    lastCheck=now;
    const {x,z}=camera.position;
    if(Math.hypot(x-goalVector[0],z-goalVector[2])<(target.device ? .32 : .55)){
      const arrived=target;
      cancel('已到达'+arrived.label+'。');
      onArrival?.(arrived);
      return;
    }
    const nearest=route.reduce((best,[u,v],i)=>{
      const d=Math.hypot(x-u,z-v);
      return d<=1.1&&d<best.distance&&connected(x,z,u,v,blocked)?{index:i,distance:d}:best;
    },{index:0,distance:Infinity});
    if(nearest.distance>1.1){start(target);return;}
    if(nearest.index>0){route=route.slice(nearest.index);renderRoute();}
    if(!nextPoint())start(target);
  }
  function resolve(query){
    const text=query.trim().toLowerCase();
    const aliases={reception:['前台','候诊'],canine:['犬科'],feline:['猫科'],exotic:['异宠'],
      tcm:['中兽医'],surgery:['手术'],pharmacy:['药房'],lab:['化验'],imaging:['影像'],
      ward:['住院'],grooming:['美容']};
    const room=rooms.find(r=>text.includes(r.label.toLowerCase())||aliases[r.id]?.some(s=>text.includes(s)));
    const matches=Object.entries(deviceNames).filter(([,name])=>{
      const normalized=name.toLowerCase();
      const abbreviation=name.match(/[（(]([A-Z0-9/-]+)[）)]/i)?.[1]?.toLowerCase();
      return text.includes(normalized)||(abbreviation&&text.includes(abbreviation))||
        (name.includes('体重秤')&&/电子秤|体重秤/.test(text));
    }).sort((a,b)=>b[1].length-a[1].length);
    const explicit=rooms.flatMap(entry=>entry.devices).find(item=>text.includes(item.id.toLowerCase()));
    const device=explicit?[explicit.asset,deviceNames[explicit.asset]]:matches[0];
    const locations=device?rooms.filter(r=>r.devices.some(d=>explicit?d.id===explicit.id:d.asset===device[0])):[];
    if(device&&room&&!locations.includes(room))return {message:room.label+'的设备清单中没有'+device[1]+'。'};
    if(device&&!room&&locations.length>1)return {message:device[1]+'位于'+locations.map(r=>r.label).join('、')+'。请指定科室。'};
    const destination=room||locations[0];
    if(!destination){
      if(/^(你好|您好|hello)[！!。\s]*$/.test(text))return {message:'您好。可在这里查询科室和设备，或打开 AI 助手询问实训。'};
      if(/怎么操作平台|平台帮助|怎么走路|如何漫游/.test(text))return {message:'用 WASD 或方向键行走，拖动改变朝向。也可以在地图中选择目的地。'};
      return {message:'请输入科室或已登记设备名称，例如“药房在哪里”或“我想学习CT”。'};
    }
    const names=[...new Set(destination.devices.map(d=>deviceNames[d.asset]))].filter(Boolean);
    if(!device)return {room:destination,message:destination.label+' · '+names.join('、')};
    const instances=destination.devices.filter(item=>explicit?item.id===explicit.id:item.asset===device[0]);
    if(instances.length>1)return {message:device[1]+'在'+destination.label+'有多个教学位置。请在地图中点选具体设备。'};
    const instance=instances[0];
    const goals=deviceApproaches?.(destination,instance)||[];
    const goal=goals.find(point=>plan(camera.position,point,blocked,bounds?.()));
    if(!goal)return {message:destination.label+'的'+device[1]+'附近暂时没有可达操作位。'};
    return {room:{...destination,id:instance.id,device:instance,roomId:destination.id,
      label:destination.label+'的'+device[1],door_position:destination.navigation_position,navigation_position:goal},
      message:device[1]+'位于'+destination.label+'。沿标记步行，到达后即可打开展示和操作。'};
  }
  function nextPoint(){
    for(let index=Math.min(4,route.length-1);index>=0;index--){
      const [x,z]=route[index];
      const {x:cx,z:cz}=camera.position;
      if(Math.hypot(x-cx,z-cz)>=.09&&connected(cx,cz,x,z,blocked))return [x,z];
    }
    return null;
  }
  return {start,cancel,update,resolve,status:()=>({target:target?.id||null,remaining:route.length,goal:goalVector,
    next:nextPoint()})};
}
