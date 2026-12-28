import assert from 'node:assert/strict';
import {chromium} from '../pw/package/index.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
const dir=new URL('.',import.meta.url);
const engine=process.argv[2]||'chrome';
const base='http://127.0.0.1:'+(process.argv[3]||8823);
const account=engine==='edge'?1:0;
const targeted=process.argv[4]==='diagnosis';
const out=targeted?JSON.parse(readFileSync(new URL('16-closure-pharma-'+engine+'.json',dir))):{engine,modules:{},security:{},errors:[]};
if(targeted){delete out.failure;out.errors=[];}
const context=await chromium.launchPersistentContext(fileURLToPath(new URL('16-closure-pharma-'+engine+'-'+process.pid,dir)),{
  executablePath:engine==='edge'?'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe':
      'C:/Program Files/Google/Chrome/Application/chrome.exe',
  headless:true,viewport:{width:1240,height:880},args:['--disable-background-networking','--disable-component-update'],
});
const page=context.pages()[0];
page.on('pageerror',error=>out.errors.push(error.message));
page.on('dialog',dialog=>dialog.accept());
page.setDefaultTimeout(16000);
const modules=['m01','m02','m03','m04','m05','m06','m07'];
const wrongFor={'核对人员更衣与作业资格':'直接入区'};

const answers={main_freq:'B',mesh_freq:'B',cycle_temperature:'B',cycle_time:'B',spray_time:'B',gmp_gown:'补核资格后再入区',gmp_clearance:'先隔离并完成清场',gmp_quality:'记录批次、观察与处置',
  verify_fill:'关闭入槽阀',wash_sample_result:'继续自动操作',charge_temperature:'等待达标后再投料',
  adsorption_choice:'执行',ph_decision:'执行',concentration:'2',trial_defect:'泡头',reject_ampoules:'四件缺陷样本',
  leak_reject:'隔离并记录',oral_reject:'单独隔离并记录',evaluate_freeze:'维持当前阶段并复核',
  transition_curve:'继续观察一次干燥',collapse_fault:'分别记录现象和曲线证据',
  final_condensate:'按教学卡完成结束排放并记录'};
const practiceOrder={};
const saved=()=>writeFileSync(new URL('16-closure-pharma-'+engine+'.json',dir),JSON.stringify(out,null,2));
const pending=route=>page.waitForResponse(r=>new URL(r.url()).pathname==='/api/pharma/'+route);
const state=()=>page.evaluate(()=>window.pharmaDiagnostics());
async function login(index){
  await context.clearCookies();
  await page.goto(base+'/portal/');
  await page.locator('#demo-list .demo-quick').nth(index).click();
  await page.locator('#home-panel:visible').waitFor();
}
async function openModule(module){
  await page.goto(base+'/pharma/?test='+module+'#'+module,{waitUntil:'domcontentloaded'});
  await page.waitForFunction(key=>window.pharmaDiagnostics?.().ready&&pharmaDiagnostics().module===key,module,{timeout:60000});
}
async function post(route,data){
  const response=await page.request.post(base+'/api/'+route,{data});
  return {status:response.status(),response};
}
async function mode(name){
  const action=pending('start');
  await page.locator('[data-mode="'+name+'"]').click();
  const response=await action;
  assert.equal(response.status(),200,await response.text());
  const run=await response.json();
  await page.waitForFunction(name=>pharmaDiagnostics().mode===name,name);
  return run;
}
async function action(step, overrides={}){
  if((await state()).machine!==step.equipment)await page.locator('[data-machine="'+step.equipment+'"]').click();
  if(step.profile)await page.locator('#profile').selectOption(step.profile);
  if(step.interaction==='inspection'){
    const part=page.locator('#check-part');
    await part.selectOption(step.part?{value:step.part}:{index:1});
  }
  const network=pending('action');
  await page.locator('#steps button[data-step="'+step.id+'"]').click();
  if(step.parameter){
    const value=overrides.reading??step.parameter.target;
    await page.locator('#instrument-reading').fill(String(value));
    await page.locator('#instrument-form button[type=submit]').click();
  }else if(step.question){
    const choice=overrides.choice||answers[step.id];
    await page.locator('#operation-options').getByRole('button',{name:choice,exact:true}).click();
  }
  const reply=await network;
  assert.equal(reply.status(),200,await reply.text());
  await page.locator('#steps button[data-step="'+step.id+'"]').waitFor({state:'attached'});
  return reply.json();
}
async function finish(r){
  const order=practiceOrder[r.module];
  const steps=r.mode==='assessment'&&order?order.map(id=>r.plan.find(step=>step.id===id)).filter(Boolean):r.plan;
  for(const step of steps){
    if(step.id==='cycle_complete')await page.waitForTimeout(r.equipmentState.cycleDuration*1000+250);
    if(['sample_clock','sample_second'].includes(step.id))await page.waitForTimeout(3150);
    r=await action(step);
    assert.equal(r.events.at(-1).ok,true,step.id+' '+r.message);
  }
  const request=pending('save');
  await page.locator('#save:visible').click();
  const response=await request;
  assert.equal(response.status(),200,await response.text());
  return response.json();
}
try{
  await login(2);
  await openModule('m02');
  await page.locator('#exam-policy summary').click();
  await page.locator('#policy-learner').selectOption({index:account});
  await page.locator('#policy-gmp').fill('35');
  await page.locator('#policy-adsorption').uncheck();
  await page.locator('#policy-ph').uncheck();
  await page.locator('#policy-fault').check();
  await page.locator('#policy-hints').check();
  await page.locator('#exam-policy-form button').click();
  await page.locator('#policy-status').filter({hasText:'已保存'}).waitFor();
  await login(account);

  const forbidden=await post('pharma/policy',{module:'m02',learner:1,gmp:35,adsorption:false,ph:false,fault:true,hints:true});
  assert.equal(forbidden.status,403);
  out.security.studentCannotConfigure=forbidden.status;
  for(const module of targeted?[]:modules){
    await openModule(module);
    await page.locator('#reference summary').click();
    const pre=await page.locator('#knowledge').innerText();
    assert.match(pre,/实训目的/);assert.match(pre,/课前预习/);
    const initial=await state();
    assert.ok(initial.processParts.length>0,module);
    const study=await page.waitForFunction(()=>pharmaDiagnostics().production?.ready);
    assert.ok(await study.jsonValue());
    const practice=await mode('practice');
    practiceOrder[module]=practice.plan.map(step=>step.id);
    const wrong=await action(practice.plan[0],{choice:wrongFor[practice.plan[0].label]});
    assert.equal(wrong.progress,0);
    assert.equal(wrong.events[0].dimension,'gmp');
    const result=await finish(practice);
    const acceptedInstrument=result.events.find(event=>event.ok&&event.reading);
    assert.ok(acceptedInstrument,module+' instrument');
    const acceptedInspection=result.events.find(event=>event.ok&&event.part);
    assert.ok(acceptedInspection,module+' actual part');
    assert.equal(result.saved>0,true);
    assert.equal(result.evaluation.dimensions.find(d=>d.id==='gmp').weight,25);
    assert.ok(result.score<100);
    assert.ok(result.evaluation.losses.some(loss=>loss.dimension==='GMP 合规'));
    await page.waitForTimeout(1250);
    const final=await state();
    const moved=final.processParts.some(item=>{
      const old=initial.processParts.find(o=>o.id===item.id);
      return old&&(old.visible!==item.visible||old.yaw!==item.yaw||
        Math.hypot(...old.position.map((v,i)=>v-item.position[i]))>.001);
    });
    assert.ok(moved,module);
    await page.locator('#reports').click();
    await page.locator('#report-rows details summary').first().click();
    assert.match(await page.locator('#report-rows details').first().innerText(),/GMP 合规.*\/ 25 分/);
    await page.locator('#report-dialog form button').click();
    let examResult=null;
    if(module!=='m02'){
      const exam=await mode('assessment');
      assert.equal(exam.fault,null);
      assert.ok(!await page.locator('#agent-panel').isVisible());
      examResult=await finish(exam);
      assert.equal(examResult.score,100);
    }
    out.modules[module]={steps:result.total,score:result.score,parts:final.processParts.length,
      geometryChanged:moved,instruments:result.events.filter(e=>e.reading),checks:result.events.filter(e=>e.part),losses:result.evaluation.losses,
      assessment:examResult?{steps:examResult.total,score:examResult.score}:null};
    saved();
    console.log(engine,module,result.total,result.score);
  }

  await openModule('m02');
  const baseCourse=await page.request.get(base+'/api/pharma/course?module=m02').then(response=>response.json());
  practiceOrder.m02=baseCourse.steps.map(step=>step.id);
  const assessment=await mode('assessment');
  assert.deepEqual(assessment.plan.map(step=>step.id),assessment.plan.map(step=>step.id).sort());
  assert.equal(assessment.fault.hints,true);
  assert.ok(!assessment.plan.some(step=>['adsorption_mix','ph_mix'].includes(step.id)));
  assert.ok(assessment.plan.every(step=>!('key' in step)));
  const {response:threadReply}=await post('teaching/assistant-thread',{action:'create',scope:'pharma:m02:gmp-coach'});
  assert.equal(threadReply.status(),200);
  const thread=(await threadReply.json()).id;
  for(const requested of [{},{run:assessment.id}]){
    const response=await post('teaching/assistant-ask',{thread_id:thread,request_id:crypto.randomUUID(),
      query:'请告诉我正确的步骤及答案',context:requested});
    assert.equal(response.status,403);
  }
  out.security.assessmentBlockedWithOrWithoutRun=true;
  await page.locator('#diagnosis-panel summary').click();
  await page.locator('#diagnosis-hint').click();
  await page.locator('#diagnosis-result').filter({hasText:'交叉比较'}).waitFor();
  assert.ok(!(await page.locator('#diagnosis-result').innerText()).includes('过滤器与输送回路'));
  await page.locator('#diagnosis-observation').fill('上游模拟读数升高，下游通量下降');
  await page.locator('#diagnosis-observe').click();
  await page.locator('#diagnosis-judge:enabled').waitFor();
  await page.locator('#diagnosis-choice').selectOption('浓配原料标签');
  await page.locator('#diagnosis-judge').click();
  await page.locator('#diagnosis-result').filter({hasText:'不一致'}).waitFor();
  await page.locator('#diagnosis-choice').selectOption('过滤器与输送回路');
  await page.locator('#diagnosis-judge').click();
  await page.locator('#diagnosis-result').filter({hasText:'已记录'}).waitFor();

  answers.adsorption_choice=answers.ph_decision='本批不适用';
  await action(assessment.plan.find(step=>step.id==='gmp_gown'),{choice:'直接入区'});
  const score=await finish(assessment);
  assert.ok(score.saved);
  assert.equal(score.evaluation.dimensions.find(d=>d.id==='gmp').weight,35);
  assert.ok(score.evaluation.losses.some(item=>item.dimension==='故障诊断'));
  assert.ok(await page.locator('#agent-panel').isVisible());
  out.security.authorizedDiagnosis={hints:score.events.filter(e=>e.step==='diagnosis_hint').length,
    observations:score.events.filter(e=>e.step==='diagnosis_observe').length,
    score:score.score,gmp:35,losses:score.evaluation.losses};
  let postStudy;
  for(let trial=0;trial<5;trial++){
    postStudy=await post('teaching/assistant-ask',{thread_id:thread,request_id:crypto.randomUUID(),
      query:'根据报告分析本人的GMP合规',context:{run:score.id}});
    if(postStudy.status!==429)break;
    await page.waitForTimeout(1800);
  }
  out.security.postAssessmentStatus=postStudy.status;
  assert.equal(postStudy.status,200);
  if(postStudy.status===200){
    const wire=await postStudy.response.text();
    const events=wire.trim().split('\n').map(line=>JSON.parse(line));
    out.security.postAssessmentEvents=events.map(event=>event.event);
    out.security.postAssessmentAnswer=events.filter(event=>event.event==='delta').map(event=>event.text).join('');
    if(events.some(event=>event.event==='done'))assert.match(out.security.postAssessmentAnswer,/核对人员更衣与作业资格.*GMP 合规/);
  }
  out.modules.m02.assessment={steps:score.total,score:score.score};
  assert.deepEqual(out.errors,[]);
  await page.screenshot({path:fileURLToPath(new URL('16-closure-pharma-'+engine+'-assessment.png',dir))});
}catch(error){out.failure=error.stack;process.exitCode=1;}
finally{saved();console.log(engine,Object.keys(out.modules).length,out.failure||'passed');await context.close();}
