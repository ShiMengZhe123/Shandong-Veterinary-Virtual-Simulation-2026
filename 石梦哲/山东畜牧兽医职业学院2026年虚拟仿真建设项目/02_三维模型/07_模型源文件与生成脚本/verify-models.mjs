import {chromium} from '../../07_测试验收/.work/pw/package/index.mjs';
import {resolve,relative} from 'node:path';
import {mkdirSync,readdirSync,readFileSync,writeFileSync,realpathSync} from 'node:fs';
import assert from 'node:assert/strict';

const project=realpathSync(resolve(import.meta.dirname,'../..'));
const modelRoot=resolve(project,'02_三维模型');
const output=resolve(project,'07_测试验收/本轮证据/阶段六');
const index=resolve(modelRoot,'08_完整模型交付清单');
const addons=resolve(project,'07_测试验收/.work/three-addons-full');
const port=Number(process.env.STAGE6_PORT);
assert(port>0&&port<65536);
const base='http://127.0.0.1:'+port;
const browser=await chromium.launch({
 executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',
 args:['--disable-background-networking','--disable-component-update','--disable-breakpad','--disable-crash-reporter',
 '--disk-cache-dir='+process.env.STAGE6_BROWSER_DIR]});
const folders=['01_医院建筑与公共空间','02_十一科室场景','03_医疗设备','04_家具及辅助陈设'];
const jobs=folders.flatMap(folder=>readdirSync(resolve(modelRoot,folder)).filter(file=>file.endsWith('.fbx')).map(file=>({folder,file})));
const allowAddons=['loaders/FBXLoader.js','libs/fflate.module.js','curves/NURBSCurve.js','curves/NURBSUtils.js'];
const errors=[],checks=[];
try{
 const page=await browser.newPage();
 page.on('pageerror',error=>errors.push(error.message));
 page.on('requestfailed',request=>{
   if(request.url().includes('/exchange/')||request.url().includes('/export-tools/'))errors.push(request.url());
 });
 await page.route(base+'/export-tools/**',route=>{
  const suffix=new URL(route.request().url()).pathname.slice('/export-tools/'.length);
  if(!allowAddons.includes(suffix))return route.abort();
  return route.fulfill({contentType:'text/javascript',body:readFileSync(resolve(addons,suffix),'utf8')});
 });
 await page.route(base+'/exchange/**',route=>{
  const path=decodeURIComponent(new URL(route.request().url()).pathname.slice('/exchange/'.length));
  const [category,file,...rest]=path.split('/');
  if(rest.length||!file||!folders.concat('05_材质与纹理').includes(category)||!/^[-\w]+\.(fbx|png|jpg|webp|glb)$/.test(file))return route.abort();
  const source=resolve(modelRoot,category,file);
  assert(!relative(modelRoot,source).startsWith('..'));
  const kind={png:'image/png',jpg:'image/jpeg',webp:'image/webp'};
  return route.fulfill({contentType:kind[file.split('.').at(-1)]||'application/octet-stream',body:readFileSync(source)});
 });
 await page.route(base+'/model-check',route=>route.fulfill({contentType:'text/html',body:
 '<!doctype html><meta charset=utf-8><script type=importmap>{"imports":{"three":"/vendor/three.module.js"}}</script>'}));
 await page.goto(base+'/model-check');
 for(const job of jobs){
   try{
    const row=await page.evaluate(async({folder,file})=>{
      const T=await import('three');
      const {FBXLoader}=await import('/export-tools/loaders/FBXLoader.js');
      const {GLTFLoader}=await import('/vendor/addons/loaders/GLTFLoader.js');
      const stem='/exchange/'+encodeURIComponent(folder)+'/'+file.slice(0,-4);
      const [reference,actual]=await Promise.all([new GLTFLoader().loadAsync(stem+'.glb'),new FBXLoader().loadAsync(stem+'.fbx')]);
      function inspect(group){
        const stats={triangles:0,meshes:0,withNormals:0,withUV:0,materialMaps:0,nodes:0,unnamedMeshes:0};
        group.traverse(node=>{
          stats.nodes++;
          if(!node.isMesh)return;
          const {geometry}=node;
          stats.meshes++;
          if(!node.name)stats.unnamedMeshes++;
          stats.triangles+=(geometry.index?.count||geometry.attributes.position.count)/3;
          if(geometry.attributes.normal)stats.withNormals++;
          if(geometry.attributes.uv)stats.withUV++;
          if(node.material?.map)stats.materialMaps++;
        });
        const box=new T.Box3().setFromObject(group);
        stats.bounds=[box.min.toArray(),box.max.toArray()];
        return stats;
      }
      const source=inspect(reference.scene),target=inspect(actual);
      const diff=Math.max(...source.bounds.flat().map((v,i)=>Math.abs(v-target.bounds.flat()[i])));
      const keyParts=file==='A31.fbx'?['bed','slide','gantry','entrance']:file==='A19.fbx'?['lift_upper','top','top_frame','rail_left','rail_right']:[];
      const preserved=keyParts.every(name=>actual.getObjectByName(name));
      return {file,folder,source,target,unit:actual.userData.unitScaleFactor,deltaBounds:diff,keyParts,preserved,
        passed:source.triangles===target.triangles&&target.withNormals>=source.withNormals&&target.withUV>=source.withUV&&
          target.materialMaps>=source.materialMaps&&diff<1e-3&&actual.userData.unitScaleFactor===100&&preserved};
    },job);
    checks.push(row);
    console.log(job.file,row.passed,row.source.triangles,row.target.triangles,row.deltaBounds);
   }catch(error){
    checks.push({...job,passed:false,error:error.message});
    console.log(job.file,error.message.split('\n')[0]);
   }
 }
 await page.waitForTimeout(500);
}catch(error){errors.push(error.message);}
finally{
 const report={checks,errors,passed:checks.filter(row=>row.passed).length,total:jobs.length};
 writeFileSync(resolve(index,'FBX重新导入.json'),JSON.stringify(report,null,2));
 for(const row of checks.filter(row=>row.folder==='02_十一科室场景')){
  const folder=resolve(output,row.file.slice(0,-4));
  mkdirSync(folder,{recursive:true});
  writeFileSync(resolve(folder,'FBX重新导入.json'),JSON.stringify(row,null,2));
 }
 if(report.passed!==jobs.length||errors.length)process.exitCode=1;
 await browser.close();
}
