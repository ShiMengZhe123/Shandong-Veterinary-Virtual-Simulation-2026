import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {resolve} from 'node:path';
import {chromium} from '../pw/package/index.mjs';

const dir=new URL('.',import.meta.url);
const port=Number(process.env.BATCH16_HOSPITAL_PORT || 8822);
const engine=process.argv[2];
const project=fileURLToPath(new URL('../../../',dir));
const naming='16-anatomy-'+engine;
const browser=await chromium.launchPersistentContext(fileURLToPath(new URL(naming+'-profile-'+process.pid,dir)),{
  executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
  headless:true,viewport:{width:1440,height:1000},args:['--disable-background-networking','--disable-component-update'],
});
const page=browser.pages()[0];
const report={engine,models:{},learning:[],errors:[]};
page.on('pageerror',error=>report.errors.push(error.message));
page.on('response',reply=>{
  if(reply.request().method()==='POST'&&reply.url().includes('/api/teaching/')){
    const body=reply.request().postData()||'';
    if(body.includes('anatomy-task'))report.learning.push({status:reply.status(),body:JSON.parse(body)});
  }
});
const view=page.locator('#anatomy-viewport canvas');
try{
  const base='http://127.0.0.1:'+port;
  await page.goto(base+'/portal/');
  await page.locator('#demo-list .demo-quick').first().click();
  await page.locator('#home-panel:visible').waitFor();
  await page.goto(base+'/portal/enter-hospital?view=anatomy-hub');
  await page.locator('#anatomy-hub-panel:visible').waitFor();
  const origin=new URL(page.url()).origin;
  const data=await page.request.get(origin+'/asset_manifest.json').then(reply=>reply.json());
  for(const [species,label] of [['canine','犬'],['feline','猫']]){
    await page.locator('a[href="#anatomy-hub"]').first().click();
    await page.locator('#anatomy-links button').filter({hasText:new RegExp(label+'.*解剖工作台')}).click();
    await page.locator('#anatomy[open]').waitFor();
    for(const layer of data.anatomy[species].filter(layer=>!layer.regional)){
      assert.equal(layer.reviewed,false);
      await page.locator('#anatomy-layers').selectOption(layer.id);
      await view.waitFor({state:'visible'});
      await page.locator('#anatomy-parts button').first().waitFor();
      assert.equal(await page.locator('#anatomy-parts button').count(),layer.parts.length);
      assert.match(await page.locator('#anatomy-layer-scope').innerText(),/待兽医专业审校/);
      const reply=await page.request.get(origin+layer.file);
      assert.ok(reply.ok());
      const key=species+'-'+layer.id;
      const local=resolve(project,'01_软件系统/宠物医院漫游虚拟仿真/web',layer.file.replace(/^\//,''));
      const drawnHash=createHash('sha256').update(await reply.body()).digest('hex');
      const committedHash=createHash('sha256').update(readFileSync(local)).digest('hex');
      assert.equal(drawnHash,committedHash,key);
      const bitmap=await view.screenshot({path:fileURLToPath(new URL(naming+'-'+key+'.png',dir))});
      report.models[key]={sha256:drawnHash,
        count:layer.parts.length,canvasBytes:bitmap.length};
      assert.ok(bitmap.length>7000,key);
      {
        const first=layer.id==='skeleton'?'左肩胛骨':layer.parts[0].label;
        await page.locator('#anatomy-search').fill(first);
        await page.locator('#anatomy-parts button').getByText(first,{exact:true}).click();
        if(layer.id==='skeleton'){
          const detail=layer.parts.find(part=>part.label===first);
          assert.equal(layer.parts.filter(part=>part.node.startsWith('tooth_')).length,species==='feline'?30:42);
          assert.match(detail.description,/肩胛盂/);
          assert.match(detail.description,species==='feline'?/肩峰上突/:/肩胛冈/);
        }
        await page.locator('#anatomy-isolate').check();
        if(layer.id==='skeleton'){
          await page.locator('#anatomy-zoom-in').click();
          await page.locator('#anatomy-zoom-in').click();
          await page.locator('#anatomy').screenshot({path:fileURLToPath(new URL(naming+'-'+species+'-scapula.png',dir))});
        }
        await page.locator('#anatomy-toggle').click();
        await page.locator('#anatomy-restore').click();
        await page.locator('#anatomy-explode').fill('60');
        await page.locator('#anatomy-opacity').fill('50');
        await page.locator('#anatomy-zoom-in').click();
        if(layer.id==='skeleton'){
          const target=layer.parts[0].label;
          await page.locator('#anatomy-search').fill(target);
          await page.locator('#anatomy-parts button').getByText(target,{exact:true}).click();
        }
        const saved=page.waitForResponse(response=>{
          const request=response.request();
          if(request.method()!=='POST'||!response.url().includes('/api/teaching/'))return false;
          try{
            const data=request.postDataJSON();
            return data?.kind==='anatomy-task'&&data.target===species+'/'+layer.id;
          }catch{return false;}
        });
        await page.locator('#anatomy-confirm').click();
        assert.equal((await saved).status(),200);
        await page.getByText('本层结构认知任务已完成。',{exact:true}).waitFor();
        await page.locator('#anatomy').screenshot({path:fileURLToPath(new URL(naming+'-interaction-'+key+'.png',dir))});
      }
    }
    assert.ok(data.anatomy[species].some(layer=>layer.regional&&layer.file));
    await page.locator('#anatomy').getByRole('button',{name:'关闭',exact:true}).click();
  }
  assert.deepEqual(report.errors,[]);
  assert.equal(report.learning.filter(record=>record.status===200).length,8);
  console.log(engine+' eight anatomy layers verified');
}catch(error){
  report.failure=error.message;
  throw error;
}finally{
  writeFileSync(new URL(naming+'.json',dir),JSON.stringify(report,null,2));
  await browser.close();
}
