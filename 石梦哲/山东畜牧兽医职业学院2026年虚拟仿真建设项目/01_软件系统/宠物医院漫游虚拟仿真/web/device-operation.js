
import * as THREE from 'three';

function bindMonitor(model,name) {
  const screen=model.getObjectByName(name);
  if(!screen?.isMesh)return null;
  const canvas=document.createElement('canvas');
  canvas.width=512; canvas.height=256;
  const ctx=canvas.getContext('2d');
  if(!ctx)return null;
  const texture=new THREE.CanvasTexture(canvas);
  texture.colorSpace=THREE.SRGBColorSpace;
  const shown=new THREE.MeshBasicMaterial({map:texture});
  const original=screen.material;
  screen.geometry.computeBoundingBox();
  const bounds=screen.geometry.boundingBox;
  const size=bounds.getSize(new THREE.Vector3());
  const plane=new THREE.Mesh(new THREE.PlaneGeometry(size.x*.9,size.y*.84),shown);
  plane.position.copy(bounds.getCenter(new THREE.Vector3()));
  plane.position.z=bounds.max.z+.002;
  plane.raycast=()=>{};
  screen.add(plane);
  screen.material=new THREE.MeshBasicMaterial({color:'#12272e'});
  return {
    draw(time,active,paused){
      ctx.fillStyle='#102a30';ctx.fillRect(0,0,512,256);
      ctx.fillStyle='#d4ffff';ctx.font='32px "Microsoft YaHei",sans-serif';
      ctx.fillText('教学模拟',25,47);
      ctx.font='22px "Microsoft YaHei",sans-serif';
      ctx.fillText(active?'演示中':paused?'已暂停':'待启动',25,226);
      for(let x=24;x<500;x+=32){
        ctx.fillStyle='#274750';ctx.fillRect(x,65,1,128);
      }
      for(let y=65;y<=193;y+=24){ctx.fillStyle='#274750';ctx.fillRect(24,y,464,1);}
      if(active||paused){
        ctx.lineWidth=4;ctx.strokeStyle='#64e1c0';ctx.beginPath();
        for(let x=0;x<460;x++){
          const a=(x+time*.12)%157;
          const y=135+Math.sin(a*.15)*6-39*Math.exp(-((a-72)**2)/24)+19*Math.exp(-((a-87)**2)/23);
          if(x===0)ctx.moveTo(25,y);else ctx.lineTo(x+25,y);
        }
        ctx.stroke();
      }
      texture.needsUpdate=true;
    },
    dispose(){screen.material.dispose();screen.material=original;plane.removeFromParent();plane.geometry.dispose();shown.dispose();texture.dispose();}
  };
}

export const FIRST_MOVEMENT = .025;

export function createDeviceOperation({definition,model,view,selectPart,renderState,onStep,feedback,completed}) {
  const monitor=definition.type==='monitor';
  const specified=monitor?[]:definition.nodes.map(name=>model.getObjectByName(name));
  if(specified.some(node=>!node?.isMesh))return null;
  const extension=definition.extension&&model.getObjectByName(definition.extension);
  if(definition.extension&&!extension?.isMesh)return null;
  if(definition.extensionCap){
    const cap=model.getObjectByName(definition.extensionCap.part);
    const carrier=model.getObjectByName(definition.extensionCap.carrier);
    if(!cap?.isMesh||!carrier?.isMesh)return null;
    // A rigid collar follows the deck without inheriting the column's stretch.
    carrier.attach(cap);
  }
  const display=monitor?bindMonitor(model,definition.screen):null;
  if(monitor&&!display)return null;
  const indicators=definition.axis==='z'?[0,1,2].map(index=>model.getObjectByName('panel_indicator'+index)).filter(node=>node?.isMesh)
    .map(node=>{
      const original=node.material;
      node.material=original.clone();
      return {node,original};
    }):[];
  const candidates=new Set(specified);
  const tiltNodes=[];
  model.traverse(node=>{
    if(!node.isMesh)return;
    const name=node.userData.name||node.name;
    if(definition.auxiliaryPrefixes?.some(prefix=>name.startsWith(prefix)))candidates.add(node);
  });
  // A moving parent already carries the attached detail through the full operation.
  const tracks=[...candidates].filter(node=>{
    for(let parent=node.parent;parent&&parent!==model;parent=parent.parent){
      if(candidates.has(parent))return false;
    }
    return true;
  });
  for(const node of tracks){
    if(definition.tilt?.nodePrefixes.some(prefix=>(node.userData.name||node.name).startsWith(prefix))){
      tiltNodes.push({node,position:node.position.clone(),quaternion:node.quaternion.clone()});
    }
  }
  const tiltByNode=new Map(tiltNodes.map(entry=>[entry.node,entry]));
  const tiltAxis=new THREE.Vector3(1,0,0), rotation=new THREE.Quaternion();
  const tiltPivot=definition.tilt?new THREE.Vector3(...definition.tilt.pivot):null;
  let extensionLength=0,extensionBottom=0;
  const extensionScale=extension?.scale.y,extensionOrigin=extension?.position.y;
  if(extension){
    extension.geometry.computeBoundingBox();
    const bounds=extension.geometry.boundingBox;
    extensionBottom=bounds.min.y;
    extensionLength=bounds.max.y-bounds.min.y;
  }
  const anchors=tracks.map(node=>node.position[definition.axis]);
  let position=0,direction=0,clock=0,paused=false,pending=null,lastTime=null,dtDraw=0;
  let indicatorState=-1,tilt=0,tiltTarget=0;
  const state=()=>({position,direction,paused});
  const tiltState=()=>({degrees:THREE.MathUtils.radToDeg(tilt),moving:tilt!==tiltTarget});
  const diagnostics=()=>({...state(),axis:definition.axis||null,...(tiltPivot?{tilt:tiltState()}:{}),
    nodes:tracks.map(node=>({name:node.name,local:node.position.toArray(),
      world:node.getWorldPosition(new THREE.Vector3()).toArray(),quaternion:node.quaternion.toArray()}))});
  function update(){
    const delta=definition.travel*position;
    if(tiltPivot)rotation.setFromAxisAngle(tiltAxis,tilt);
    for(const [i,node] of tracks.entries()){
      const original=tiltByNode.get(node);
      if(original){
        node.position.copy(original.position).sub(tiltPivot).applyQuaternion(rotation).add(tiltPivot);
        node.quaternion.copy(rotation).multiply(original.quaternion);
      }
      node.position[definition.axis]=(original?node.position[definition.axis]:anchors[i])+delta;
    }
    if(extension && extensionLength>0){
      const change=delta/extensionLength;
      extension.scale.y=extensionScale+change;
      extension.position.y=extensionOrigin-extensionBottom*change;
    }
    display?.draw(clock,direction!==0,paused);
    const active=direction!==0?1:position===1?2:0;
    if(indicatorState!==active){
      const colors=[0x77e7b4,0xffb332,0x72d8ff];
      for(const [i,{node}] of indicators.entries()){
        node.material.emissive?.setHex(colors[i]);
        node.material.emissiveIntensity=i===active?1.15:.06;
      }
      indicatorState=active;
    }
    renderState({...state(),monitor,tilt:tiltPivot?tiltState():null});
    view.render();
  }
  function halt(){
    direction=0;pending=null;lastTime=null;
  }
  function reset(){
    halt();
    position=0;clock=0;dtDraw=0;paused=false;tilt=0;tiltTarget=0;
    update();
  }
  function command(action,expected){
    if(tiltPivot && (action==='tilt' || action==='level')){
      if(direction || position!==1){
        feedback('请先让台面在升降上限停止。');
        return;
      }
      tiltTarget=action==='tilt'?THREE.MathUtils.degToRad(definition.tilt.degrees):0;
      lastTime=null;
      return;
    }
    if(completed()){
      feedback('本次练习已结束，可重新学习或复位设备。');
      return;
    }
    if(monitor){
      if(action!==expected){feedback('请按步骤启动或暂停显示。');return;}
      if(action==='start')selectPart('显示区域');
      direction=action==='start'?1:0;
      paused=action==='stop';
      lastTime=null;
      update();
      onStep(action,state());
      return;
    }
    if(action==='stop'){
      if(!direction){feedback('当前设备静止，无法执行停止。');return;}
      halt();
      update();
      if(expected==='stop'&&position>=FIRST_MOVEMENT&&position<1)onStep('stop',state());
      else feedback('设备已停止，当前步骤未通过。可按步骤继续移动。');
      return;
    }
    if(tilt||tiltTarget){
      feedback('请先调平台面，再执行升降。');
      return;
    }
    const target=action==='forward'?1:0;
    if(direction){feedback('设备正在移动。请先停止，或等待到达限位。');return;}
    if(position===target){feedback('设备已在该方向限位。需要时可先复位。');return;}
    if(![action,action+'-limit'].includes(expected)){
      feedback('操作顺序有误，请按当前步骤执行。');return;
    }
    selectPart(definition.focusPart||(definition.axis==='z'?'检查床板':'承托台面'));
    direction=action==='forward'?1:-1;
    pending=expected;
    lastTime=null;
    update();
    feedback(expected.endsWith('-limit')?'设备正在移动，达到规定限位才通过本步。':'等待床板产生实际位移。');
  }
  function tick(time){
    if(!direction && tilt===tiltTarget)return;
    const dt=lastTime===null?0:Math.min((time-lastTime)/1000,.05);
    lastTime=time;
    if(tilt!==tiltTarget){
      const change=Math.min(Math.abs(tiltTarget-tilt),dt*.22)*Math.sign(tiltTarget-tilt);
      tilt+=change;
      if(Math.abs(tilt-tiltTarget)<.00001)tilt=tiltTarget;
      update();
      return;
    }
    if(monitor){
      clock+=dt*1000;
      if(clock-dtDraw<45)return;
      dtDraw=clock;
      update();
      return;
    }
    position=THREE.MathUtils.clamp(position+dt*definition.speed*direction,0,1);
    if(position===0||position===1){
      if(!dt)return;
      const achieved=pending;
      halt();
      update();
      if(achieved==='forward-limit'&&position===1||achieved==='reverse-limit'&&position===0){
        onStep(achieved,state());
      }else feedback('已自动停止。未通过中途停止步骤，请复位并重做该段练习。');
      return;
    }
    update();
    if(pending==='forward'&&position>=FIRST_MOVEMENT){
      pending=null;
      onStep('forward',state());
    }
  }
  function dispose(){
    display?.dispose();
    for(const {node,original} of indicators){
      node.material.dispose();
      node.material=original;
    }
  }
  update();
  return {command,tick,reset,dispose,state,diagnostics};
}
