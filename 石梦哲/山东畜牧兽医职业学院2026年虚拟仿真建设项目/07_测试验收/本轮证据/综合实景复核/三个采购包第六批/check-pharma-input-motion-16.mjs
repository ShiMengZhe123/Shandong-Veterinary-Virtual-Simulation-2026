import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {chromium} from '../pw/package/index.mjs';

const engine=process.argv[2];
const portal='http://127.0.0.1:8824';
const dir=new URL('.',import.meta.url);
const out={engine,errors:[]};
const context=await chromium.launchPersistentContext(fileURLToPath(new URL('16-input-motion-'+engine+'-'+process.pid,dir)),{
  executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':'C:/Program Files/Google/Chrome/Application/chrome.exe',
  headless:true,viewport:{width:1280,height:880},args:['--disable-background-networking','--disable-component-update'],
});
const page=context.pages()[0];
page.on('pageerror',err=>out.errors.push(err.message));
page.on('dialog',dialog=>dialog.accept());
page.setDefaultTimeout(18000);
const responseFor=route=>{
  const pending=page.waitForResponse(reply=>new URL(reply.url()).pathname==='/api/pharma/'+route);
  pending.catch(()=>{});
  return pending;
};
async function start(mode='practice'){
  const pending=responseFor('start');
  await page.locator('[data-mode="'+mode+'"]').click();
  const reply=await pending;
  assert.equal(reply.status(),200,await reply.text());
  return reply.json();
}
async function issue(step,override={}){
  const device=page.locator('[data-machine="'+step.equipment+'"]');
  if(await page.evaluate(()=>pharmaDiagnostics().machine)!==step.equipment)await device.click();
  if(step.profile)await page.locator('#profile').selectOption(step.profile);
  if(step.interaction==='inspection')await page.locator('#check-part').selectOption(override.part||step.part);
  const pending=responseFor('action');
  await page.locator('#steps button[data-step="'+step.id+'"]').click();
  if(step.parameter){
    await page.locator('#instrument-reading').fill(String(override.value??step.parameter.target));
    await page.locator('#instrument-form button[type=submit]').click();
  }else if(step.question){
    const answers={gmp_gown:'补核资格后再入区',gmp_clearance:'先隔离并完成清场',verify_fill:'关闭入槽阀',wash_sample_result:'继续自动操作'};
    await page.locator('#operation-options').getByRole('button',{name:answers[step.id],exact:true}).click();
  }
  const reply=await pending;
  assert.equal(reply.status(),200,await reply.text());
  return reply.json();
}
const filter=()=>page.evaluate(()=>pharmaDiagnostics().processParts.find(item=>item.id.endsWith('washer_filter_insert')));
try{
  await page.goto(portal+'/portal/');
  await page.locator('#demo-list .demo-quick').nth(engine==='edge'?1:0).click();
  await page.locator('#home-panel:visible').waitFor();
  await page.goto(portal+'/pharma/#m01');
  await page.waitForFunction(()=>window.pharmaDiagnostics?.().ready&&pharmaDiagnostics().module==='m01',null,{timeout:60000});
  const initial=await filter();
  const run=await start();
  let previous=run;
  for(const step of run.plan){
    if(step.id==='filter'){
      const wrong=await page.locator('[data-machine="'+step.equipment+'"]').count();
      assert.equal(wrong,1);
      if(await page.evaluate(()=>pharmaDiagnostics().machine)!==step.equipment)await page.locator('[data-machine="'+step.equipment+'"]').click();
      const other=await page.locator('#check-part option').evaluateAll((options,correct)=>options.find(option=>option.value&&option.value!==correct)?.value,step.part);
      assert.ok(other);
      const result=await issue(step,{part:other});
      assert.equal(result.events.at(-1).ok,false);
      assert.equal(result.progress,previous.progress);
      out.wrongPart={step:step.id,selected:other,required:step.part,event:result.events.at(-1)};
    }
    if(step.parameter&&!out.wrongReading){
      const p=step.parameter;
      const value=p.target>(p.min+p.max)/2?p.min:p.max;
      const result=await issue(step,{value});
      assert.equal(result.events.at(-1).ok,false);
      assert.equal(result.progress,previous.progress);
      out.wrongReading={step:step.id,value,event:result.events.at(-1)};
    }
    if(step.id==='install_filter'){
      await page.evaluate(()=>{
        window.filterFrames=[];
        const start=performance.now();
        function sample(now){
          const part=pharmaDiagnostics().processParts.find(item=>item.id.endsWith('washer_filter_insert'));
          if(part)filterFrames.push([now-start,part.position[1],part.visible]);
          if(now-start<1400)requestAnimationFrame(sample);
        }
        requestAnimationFrame(sample);
      });
    }
    const result=await issue(step);
    assert.equal(result.events.at(-1).ok,true,step.id+' '+result.message);
    previous=result;
    if(step.id==='install_filter'){
      await page.waitForFunction(()=>filterFrames.at(-1)?.[0]>=1400);
      const final=await filter(), frames=await page.evaluate(()=>filterFrames);
      const middle=frames.filter(([,y])=>y<initial.position[1]-.005&&y>final.position[1]+.005);
      assert.ok(middle.length>=4);
      assert.ok(frames.every(([, ,visible])=>visible));
      assert.ok(Math.abs(initial.position[1]-final.position[1]-.1)<1e-6);
      out.motion={initial,final,middleFrames:middle.length,frames};
    }
    if(out.wrongReading&&out.wrongPart&&out.motion)break;
  }
  assert.ok(out.wrongReading&&out.wrongPart&&out.motion);
  const abandon=responseFor('abandon');
  await page.locator('[data-mode="study"]').click();
  assert.equal((await abandon).status(),200);
  await page.waitForFunction(()=>pharmaDiagnostics().mode==='study');
  await start();
  await page.waitForFunction(y=>pharmaDiagnostics().processParts.some(item=>item.id.endsWith('washer_filter_insert')&&Math.abs(item.position[1]-y)<1e-6),initial.position[1]);
  out.reset=await filter();
  assert.deepEqual(out.errors,[]);
  out.passed=true;
}catch(error){out.failure=error.stack;process.exitCode=1;}
finally{
  writeFileSync(new URL('16-pharma-input-motion-'+engine+'.json',dir),JSON.stringify(out,null,2));
  await context.close();
  console.log(engine,out.failure||'passed');
}
