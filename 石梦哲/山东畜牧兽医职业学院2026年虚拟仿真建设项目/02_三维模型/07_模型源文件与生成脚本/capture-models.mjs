import {chromium} from '../../07_测试验收/.work/pw/package/index.mjs';
import {resolve,dirname,relative} from 'node:path';
import {mkdirSync,readFileSync,writeFileSync,realpathSync} from 'node:fs';
import assert from 'node:assert/strict';

const root=realpathSync(resolve(import.meta.dirname,'../..'));
const app=resolve(root,'01_软件系统/宠物医院漫游虚拟仿真/web');
const verify=resolve(root,'07_测试验收/本轮证据/阶段六');
const addons=resolve(root,'07_测试验收/.work/three-addons-full');
const port=Number(process.env.STAGE6_PORT);
assert(port>0&&port<65536,'Connect an isolated hospital instance first.');
const base='http://127.0.0.1:'+port;
const resolveInRoot=(folder,name)=>{
  const path=resolve(folder,name);
  assert(!relative(root,path).startsWith('..')&&relative(folder,path)===name);
  const dir=dirname(path);
  mkdirSync(dir,{recursive:true});
  assert.equal(realpathSync(dir).toLowerCase(),dir.toLowerCase());
  return path;
};
const executable='C:/Program Files/Google/Chrome/Application/chrome.exe';
const browser=await chromium.launch({executablePath:executable,args:[
 '--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader',
 '--disable-background-networking','--disable-component-update','--disable-breakpad','--disable-crash-reporter',
 '--disk-cache-dir='+process.env.STAGE6_BROWSER_DIR]});
try{
 const page=await browser.newPage({viewport:{width:1536,height:960}});
 const errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 const original=readFileSync(resolve(app,'main.js'),'utf8');
 await page.route(base+'/main.js',route=>route.fulfill({contentType:'text/javascript',body:original+
  '\nwindow.hospitalExportStage={scene,rooms,loader,manifest,renderer,camera,positionCamera};'}));
 await page.route(base+'/export-tools/**',route=>{
  const suffix=new URL(route.request().url()).pathname.slice('/export-tools/'.length);
  const allowed=['exporters/GLTFExporter.js','loaders/FBXLoader.js','libs/fflate.module.js','curves/NURBSCurve.js','curves/NURBSUtils.js'];
  if(!allowed.includes(suffix))return route.abort();
  return route.fulfill({contentType:'text/javascript',body:readFileSync(resolve(addons,suffix),'utf8')});
 });
 const list=[];
 await page.exposeBinding('saveExport',(_,folder,file,base64)=>{
  const path=resolveInRoot(resolve(root,'02_三维模型',folder),file);
  const bytes=Buffer.from(base64,'base64');
  assert.equal(bytes.subarray(0,4).toString(),'glTF');
  writeFileSync(path,bytes);
  list.push({folder,file,bytes:bytes.length});
  console.log(folder,file,bytes.length);
 });
 await page.goto(base+'/#hospital');
 await page.waitForFunction(()=>window.trainingDiagnostics?.().ready,null,{timeout:45000});
 await page.evaluate(async()=>{
  const THREE=await import('three');
  const {GLTFExporter}=await import('/export-tools/exporters/GLTFExporter.js');
  const {scene,rooms,loader,manifest}=hospitalExportStage;
  const exporter=new GLTFExporter();
  const drop=node=>node.name==='structureRenderBatch'||node.isBox3Helper||
    node.isMesh&&node.material?.transparent===true&&node.material.depthWrite===false&&node.geometry.type==='PlaneGeometry'&&!node.name;
  const exportMaterials=new WeakMap();
  function exportMaterial(material){
    if(exportMaterials.has(material))return exportMaterials.get(material);
    const copy=material.clone();
    for(const key of ['map','normalMap','roughnessMap','metalnessMap','aoMap','emissiveMap']){
      const original=copy[key];
      if(!original?.isDataTexture)continue;
      const {data,width,height}=original.image;
      const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;
      canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(data),width,height),0,0);
      const converted=new THREE.CanvasTexture(canvas);
      converted.colorSpace=original.colorSpace;
      converted.wrapS=original.wrapS;converted.wrapT=original.wrapT;
      converted.offset.copy(original.offset);converted.repeat.copy(original.repeat);converted.flipY=original.flipY;
      copy[key]=converted;
    }
    exportMaterials.set(material,copy);
    return copy;
  }
  async function upload(group,folder,name,animations=[]){
    group.traverse(node=>{
      node.visible=true;
      if(node.isMesh)node.material=Array.isArray(node.material)?node.material.map(exportMaterial):exportMaterial(node.material);
    });
    const result=await exporter.parseAsync(group,{binary:true,trs:true,maxTextureSize:512,animations,onlyVisible:true});
    const bytes=new Uint8Array(result);
    let encoded='';
    for(let offset=0;offset<bytes.length;offset+=8192)encoded+=String.fromCharCode(...bytes.subarray(offset,offset+8192));
    await saveExport(folder,name+'.glb',btoa(encoded));
  }
  const whole=new THREE.Group();whole.name='Pet_Hospital';
  for(const object of scene.children)if(!drop(object)&&!object.isLight)whole.add(object.clone(true));
  await upload(whole,'01_医院建筑与公共空间','HOSPITAL');
  const common=new THREE.Group();common.name='Reception_Public_Corridor';
  const cutBox=(object,range)=>{
    const bounds=new THREE.Box3().setFromObject(object);
    if(!bounds.intersectsBox(range))return null;
    if(object.isMesh&&object.geometry.type==='BoxGeometry'&&
       /^外广场$|^建筑基座$|^顶板$|^屋顶收边$|^横墙$|^纵墙$|^走廊地面$|^外墙裙边$|^走廊导视线$/.test(object.name)){
      const part=bounds.clone().intersect(range);
      const size=part.getSize(new THREE.Vector3());
      if(Math.min(size.x,size.y,size.z)<.001)return null;
      const mesh=new THREE.Mesh(new THREE.BoxGeometry(size.x,size.y,size.z),object.material);
      part.getCenter(mesh.position);mesh.name=object.name;
      return mesh;
    }
    const center=bounds.getCenter(new THREE.Vector3());
    return range.containsPoint(center)?object.clone(true):null;
  };
  const hallRange=new THREE.Box3(new THREE.Vector3(-6,-.3,-2.1),new THREE.Vector3(30,3.6,5.1));
  for(const object of scene.children){
    if(drop(object)||object.isLight||/^architecture_(?!reception)/.test(object.name))continue;
    const piece=object.name==='architecture_reception'?object.clone(true):cutBox(object,hallRange);
    if(piece)common.add(piece);
  }
  await upload(common,'01_医院建筑与公共空间','PUBLIC');
  const order=['reception','imaging','surgery','canine','feline','exotic','tcm','lab','pharmacy','ward','grooming'];
  for(const id of order){
    const room=rooms.find(item=>item.id===id);
    const [left,right,back,front]=room.bounds||[-3,6,-2,5];
    const region=new THREE.Box3(new THREE.Vector3(left-.10,-.3,back-.1),new THREE.Vector3(right+.10,3.6,front+.1));
    const roomModel=new THREE.Group();roomModel.name='room_'+id;
    // Keep each suite independently placeable with its doorway at the local origin.
    const anchor=new THREE.Vector3(room.navigation_position[0],0,room.door_z||0);
    for(const object of scene.children){
      if(drop(object)||object.isLight||object.name.startsWith('architecture_'))continue;
      if(object.userData.roomId&&object.userData.roomId!==id)continue;
      const piece=cutBox(object,region);
      if(piece){piece.position.sub(anchor);roomModel.add(piece);}
    }
    const architecture=scene.getObjectByName('architecture_'+id).clone(true);
    if(id==='reception'){
      // Reception-only fitout excludes ceiling components for the rest of the public corridor.
      for(const mesh of [...architecture.children]){
        if(!mesh.isMesh)continue;
        const geo=mesh.geometry;
        const pp=geo.getAttribute('position'),nn=geo.getAttribute('normal');
        const coords=[],normals=[];
        for(let i=0;i<pp.count;i+=3){
          if(pp.getX(i)>right&&pp.getX(i+1)>right&&pp.getX(i+2)>right)continue;
          for(let j=i;j<i+3;j++){coords.push(pp.getX(j),pp.getY(j),pp.getZ(j));normals.push(nn.getX(j),nn.getY(j),nn.getZ(j));}
        }
        mesh.geometry=new THREE.BufferGeometry();
        mesh.geometry.setAttribute('position',new THREE.Float32BufferAttribute(coords,3));
        mesh.geometry.setAttribute('normal',new THREE.Float32BufferAttribute(normals,3));
      }
    }
    architecture.position.sub(anchor);roomModel.add(architecture);
    await upload(roomModel,'02_十一科室场景',id);
  }
  const seen=new Set();
  for(const room of rooms)for(const placement of room.devices){
    if(seen.has(placement.asset))continue;
    const object=scene.getObjectByName(placement.asset==='A06'?room.scale_instance.id:placement.id);
    if(!object)throw Error('Missing '+placement.id);
    const copy=object.clone(true);
    copy.name=placement.asset;copy.position.set(0,0,0);copy.rotation.set(0,0,0);
    await upload(copy,'03_医疗设备',placement.asset);
    seen.add(placement.asset);
  }
  for(const [id,layers] of Object.entries(manifest.anatomy)){
    for(const layer of layers.filter(layer=>layer.file)){
      const model=await loader.loadAsync(layer.file);
      await upload(model.scene,'03_医疗设备','anatomy-'+id+'-'+layer.id,model.animations);
    }
  }
 });
 assert.deepEqual(errors,[]);
 const manifest=await page.evaluate(()=>hospitalExportStage.manifest);
 for(const room of manifest.rooms){
   const dest=resolve(verify,room.id);
   const gallery=resolve(root,'07_测试验收/本轮证据/阶段五/升级后');
   const before=readFileSync(resolve(gallery,room.id+'_广角.png'));
   writeFileSync(resolveInRoot(dest,'01_升级前.png'),before);
   await page.locator('#department-links [data-room-id="'+room.id+'"]').click();
   await page.waitForFunction(id=>trainingDiagnostics().room===id,room.id);
   await page.locator('#scene canvas').screenshot({path:resolveInRoot(dest,'02_升级后广角.png'),
     style:'.viewport > :not(#scene){visibility:hidden!important}'});
   if(room.id==='reception'){
      await page.locator('#scene canvas').screenshot({path:resolveInRoot(resolve(app,'assets'),'reception-login.jpg'),
        type:'jpeg',quality:94,style:'.viewport > :not(#scene){visibility:hidden!important}'});
   }
   await page.locator('#room-devices button').first().click();
   await page.waitForFunction(()=>trainingDiagnostics().workbench?.view?.width>0);
   await page.locator('#lesson-view').screenshot({path:resolveInRoot(dest,'03_设备近景.png')});
   await page.locator('#lesson-close').click();
 }
 await page.screenshot({path:resolveInRoot(verify,'新版虚拟医院.png')});
 await page.goto(base+'/#home');
 await page.locator('#home-intro').waitFor();
 await page.screenshot({path:resolveInRoot(verify,'新版首页.png')});
 await page.goto(base+'/#training');
 await page.locator('#training-panel').waitFor();
 await page.screenshot({path:resolveInRoot(verify,'新版实训中心.png')});
 writeFileSync(resolveInRoot(verify,'导出GLB统计.json'),JSON.stringify(list,null,2));
}finally{await browser.close();}
