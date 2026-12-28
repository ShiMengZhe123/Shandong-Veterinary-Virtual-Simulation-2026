import {mountDemonstration} from './demonstration.js';
import {bindLogin} from './login.js';
import {bindAssistant} from './assistant.js';
import {displayTerm,displayError} from './display-names.js';

const $=id=>document.getElementById(id);
const manifest=await fetch('/asset_manifest.json').then(r=>r.json());
const roleNames={student:'学生',teacher:'教师',admin:'管理员',reviewer:'验收观察'};
const roomNames=new Map(manifest.rooms.map(room=>[room.id,room.label]));
const placements=new Map(manifest.rooms.flatMap(room=>room.devices.map(device=>[device.id,{...device,room:room.id}])));
let account={user:null,setup:false}, platform=false, activeTask=null, submitting=false;
let completedTask=null;
let returnAfterLogin='home';

export async function api(route, data) {
  const response=await fetch('/api/teaching/'+route,data===undefined?undefined:{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)
  });
  const reply=await response.json();
  if(!response.ok)throw Error(displayError(reply.error||'请求失败'));
  return reply;
}
function element(tag,text='',className=''){
  const result=document.createElement(tag);
  result.textContent=text;
  if(className)result.className=className;
  return result;
}
function button(text,action){
  const result=element('button',text);
  result.type='button';
  result.onclick=action;
  return result;
}
function alert(message=''){
  $('platform-alert').hidden=!message;
  $('platform-alert').textContent=message?displayError(message):'';
}
function card(title,parent){
  const result=element('section','','platform-card');
  result.append(element('h2',title));
  parent.append(result);
  return result;
}
function table(target,headers,rows,empty='暂无记录'){
  if(!rows.length){target.append(element('p',empty,'table-empty'));return;}
  const scroll=element('div','','table-scroll');
  const grid=element('table','','training-table');
  const heading=grid.createTHead().insertRow();
  for(const title of headers)heading.append(element('th',title));
  const body=grid.createTBody();
  for(const row of rows){
    const elementRow=body.insertRow();
    for(const value of row){
      const cell=elementRow.insertCell();
      if(value instanceof Node)cell.append(value);
      else cell.textContent=value??'—';
    }
  }
  scroll.append(grid);
  target.append(scroll);
}
function selectOptions(field, options){
  field.replaceChildren();
  for(const [value,label] of options){
    const option=element('option',label);
    option.value=value;
    field.append(option);
  }
}
function form(parent,fields,label,submit,showSaved=true){
  const result=element('form','','form-grid');
  for(const field of fields){
    const caption=element('label',field.label);
    const input=field.options?element('select'):element(field.type==='textarea'?'textarea':'input');
    input.name=field.name;
    input.required=field.required!==false;
    if(field.options)selectOptions(input,field.options);
    else if(field.type!=='textarea')input.type=field.type||'text';
    if(field.value!==undefined)input.value=field.value;
    if(field.type==='password')input.autocomplete=field.name==='current'?'current-password':'off';
    caption.append(input);
    result.append(caption);
  }
  const action=element('button',label,'accent-button');
  action.type='submit';
  const feedback=element('p','','field-note');
  feedback.setAttribute('role','status');
  result.append(action,feedback);
  parent.append(result);
  result.onsubmit=async event=>{
    event.preventDefault();
    action.disabled=true;
    feedback.textContent='';
    try{
      const values=Object.fromEntries(new FormData(result));
      await submit(values);
      if(result.isConnected&&showSaved){result.reset();feedback.textContent='已保存';}
    }catch(error){feedback.textContent=displayError(error);}
    finally{action.disabled=false;}
  };
  return result;
}

async function updateAccount(){
  if(platform)account=await api('me');
  const returnLink=$('return-unified');
  returnLink.hidden=!account.portal && !account.unified;
  if(account.portal || account.unified)returnLink.href=account.portal || "/portal/";
  const mediaLink=$('hospital-teach-media');
  mediaLink.hidden=returnLink.hidden;
  if(!mediaLink.hidden)mediaLink.href=new URL('/portal/teach-media',new URL(returnLink.href)).href;
  $('account-button').textContent=account.user?.name||(account.setup?'初始化管理员':'登录');
  $('teacher-link').hidden=!['teacher','admin'].includes(account.user?.role);
  window.dispatchEvent(new CustomEvent('hospital-account-change',{detail:{user:account.user}}));
  if(account.user)await syncLearningProgress().catch(error=>alert(displayError(error)));
  $('workflow-entry').hidden=!account.user||account.user.role==='reviewer'||Boolean(account.demo);
  if(!account.unified)await loadResources().catch(error=>alert(displayError(error)));
}
async function syncLearningProgress(){
  const userId=account.user?.id;
  if(!userId)return;
  const events=await api('device-progress');
  window.dispatchEvent(new CustomEvent('hospital-progress',{detail:{userId,events}}));
}
window.addEventListener('hospital-learning-ready',()=>{
  if(!account.user)return;
  window.dispatchEvent(new CustomEvent('hospital-account-change',{detail:{user:account.user}}));
  void syncLearningProgress().catch(error=>alert(displayError(error)));
});
function openAccount(){
  if(account.portal){location.assign(account.portal);return;}
  if(!platform){alert('请从项目根目录双击统一入口启动教学平台。');return;}
  if(!account.user&&!account.setup){
    returnAfterLogin=document.body.dataset.page==='login'?'home':document.body.dataset.page||'home';
    route('login');
    return;
  }
  const body=$('account-body');
  body.replaceChildren();
  $('account-title').textContent=account.setup?'初始化首位管理员':'本地账号';
  if(account.user){
    body.append(element('p',account.user.name+' · '+roleNames[account.user.role]));
    if(!account.demo)form(body,[{name:'current',label:'当前密码',type:'password'},{name:'password',label:'新密码（至少 12 字符）',type:'password'}],
      '修改密码',values=>api('password',values));
    body.append(button('退出登录',async()=>{
      try{
        await api('logout',{});
        activeTask=null;
        completedTask=null;
        renderTask();
        $('account-dialog').close();
        await updateAccount();
        returnAfterLogin='home';
        route('login');
      }catch(error){alert(displayError(error));}
    }));
  }else{
    const fields=[{name:'username',label:'账号'},{name:'password',label:account.setup?'密码（至少 12 字符）':'密码',type:'password'}];
    if(account.setup)fields.unshift({name:'setup_key',label:'启动窗口中的初始化码',type:'password'},{name:'name',label:'姓名'});
    form(body,fields,account.setup?'创建管理员':'登录',async values=>{
      await api(account.setup?'setup':'login',values);
      await updateAccount();
      $('account-dialog').close();
      await page();
    });
  }
  $('account-dialog').showModal();
}
$('account-button').onclick=openAccount;
$('workflow-entry').onclick=()=>{
  if(account.reviewAccounts)location.assign('/portal/studio?subject=veterinary');
  else openWorkflowStudio();
};

function route(name){
  if(location.hash!=='#'+name)location.hash=name;
  else void page();
}
const loginPage=bindLogin({
  submit:async values=>{
    await api('login',values);
    await updateAccount();
    route(returnAfterLogin);
  },
  onBrowse:()=>route('home')
});
const assistant=bindAssistant({api,navigate:detail=>{
  if(account.unified){
    const dest=new URL('/portal/enter-hospital',location.origin);
    dest.searchParams.set('view',detail.anatomy?'anatomy-hub':detail.target?'training':'hospital');
    location.assign(dest);
    return;
  }
  if(!document.getElementById('lesson').hidden)$('lesson-close').click();
  hospital(detail);
},authenticate:openAccount,manifest});
window.addEventListener('hospital-ask',event=>{
  assistant.context(event.detail,activeTask);
  route('assistant');
});
for(const module of manifest.training_modules){
  $('training-modules').append(button(module.label||module.title,()=>hospital({module:module.id})));
}
for(const room of manifest.rooms.filter(room=>manifest.anatomy?.[room.id]?.length)){
    $('anatomy-links').append(button(room.label+'解剖工作台',()=>hospital({room:room.id,anatomy:true})));
  const regional=manifest.anatomy[room.id].find(layer=>layer.regional&&layer.file);
  if(regional)$('anatomy-links').append(button(room.label+' · '+regional.label,
    ()=>hospital({room:room.id,anatomy:true,layer:regional.id})));
}
let queuedTarget=null;
function openQueuedTarget(){
  if(!queuedTarget||$('scene').dataset.learningReady!=='true')return;
  const detail=queuedTarget;
  queuedTarget=null;
  if(location.hash==='#hospital')window.dispatchEvent(new CustomEvent('hospital-open',{detail}));
}
window.addEventListener('hospital-learning-ready',openQueuedTarget);
function hospital(detail){
  route('hospital');
  queuedTarget=detail;
  openQueuedTarget();
}
for(const room of manifest.rooms)$('home-rooms').append(button(room.label,()=>hospital({room:room.id})));
for(const module of manifest.training_modules){
  const content=card(module.title,$('home-modules'));
  content.classList.add('module-card');
  content.dataset.module=module.id;
  const count=[...placements.values()].filter(device=>module.rooms.includes(device.room)&&module.assets.includes(device.asset)).length;
  content.append(element('p',module.rooms.map(room=>roomNames.get(room)).join('、')+' · '+count+' 个设备任务'));
  content.append(button('查看模块任务',()=>hospital({room:module.rooms[0],module:module.id})));
}
for(const room of ['canine','feline']){
  const available=manifest.anatomy[room].some(layer=>layer.file&&!layer.regional);
    $('home-anatomy-links').append(button(roomNames.get(room).slice(0,2)+'解剖工作台'+(available?'':' · 素材待接入'),
    ()=>hospital({room,anatomy:true})));
}
$('device-count').textContent=manifest.rooms.length+' 个科室 · '+placements.size+' 个设备入口';
$('equipment-entry').onclick=()=>hospital({map:true});
$('home-map').onclick=()=>hospital({map:true});

const date=value=>value?new Date(value*1000).toLocaleString('zh-CN'):'—';
function deviceName(target){
  if(typeof target==='string'&&target.includes('/')){
    const [room,id]=target.split('/');
    const layer=manifest.anatomy[room]?.find(item=>item.id===id);
    if(layer)return (roomNames.get(room)||displayTerm('hospitalRoom',room,'科室名称待完善'))+' · '+layer.label;
  }
  const entry=placements.get(target);
  return entry?(roomNames.get(entry.room)||displayTerm('hospitalRoom',entry.room,'科室名称待完善'))+' · '+
    displayTerm('hospitalDevice',entry.asset,manifest.device_names[entry.asset]||'设备名称待完善'):
    displayTerm('hospitalDevice',target,manifest.device_names[target]||'教学对象名称待完善');
}
async function startTask(id){
  try{
    const result=await api('attempt-start',{assignment:id});
    if(result.finished){await page();return;}
    activeTask=result;
    openTaskTarget(result);
    renderTask('请在三维场景中点选对应部件。');
  }catch(error){alert(displayError(error));}
}
function openTaskTarget(task){
  hospital({room:task.room,target:task.target,anatomy:Boolean(task.layer),layer:task.layer,assessment:Boolean(task.layer),
    assignment:task.layer?null:task,
    assessmentLabel:task.hint||task.objective||'按教师设定识别解剖结构'});
}
function renderTask(message=''){
  const root=$('task-banner');
  root.replaceChildren();
  root.hidden=!activeTask||document.body.dataset.page!=='hospital';
  if(root.hidden)return;
  root.append(element('strong',activeTask.title||'实训结果'));
  if(activeTask.finished){
    root.append(element('p','已保存 · 用时 '+activeTask.seconds+' 秒'
      +(activeTask.score===null?'':' · '+activeTask.score+' 分')+' · 错误 '+(activeTask.errors?.length||0)+' 次'));
  }else{
    const review=activeTask.review==='reviewed'?'':' · 待审校';
    root.append(element('p',(activeTask.mode==='exam'?'考核':'练习')+review+' · '+deviceName(activeTask.target)
      +' · 第 '+(activeTask.step+1)+' / '+activeTask.total+' 步'
      +(activeTask.hint?' · 本步选择「'+activeTask.hint+'」':'')));
  }
  if(activeTask.objective)root.append(element('p',activeTask.objective));
  if(message)root.append(element('p',message));
  const actions=element('div','','action-row');
  if(!activeTask.finished)actions.append(button('返回目标设备',()=>openTaskTarget(activeTask)));
  actions.append(button(activeTask.finished?'返回学习中心':'退出本次操作',()=>{
    activeTask=null;
    renderTask();
    route('study');
  }));
  root.append(actions);
}
window.addEventListener('hospital-part',async event=>{
  if(!activeTask||activeTask.finished)return;
  event.preventDefault();
  if(submitting)return;
  if(!event.detail.part){renderTask('请选择设备上的具体部件。');return;}
  const task=activeTask;
  submitting=true;
  try{
    const result=await api('attempt-action',{assignment:task.assignment,step:task.step,...event.detail});
    if(task!==activeTask)return;
    activeTask={...task,...result};
    if(task.layer)window.dispatchEvent(new CustomEvent('hospital-anatomy-feedback',{detail:{...result}}));
    else window.dispatchEvent(new CustomEvent('hospital-device-feedback',{detail:{...result,
      message:result.correct?'部件正确。':'部件有误，已记录本次操作。'}}));
    if(result.finished){
      completedTask={...activeTask};
      activeTask=null;
      route('study');
      return;
    }
    renderTask(result.correct?'操作正确。':'顺序或部件有误，已记录本次操作。');
  }catch(error){if(task===activeTask){
    renderTask(displayError(error));
    if(task.layer)window.dispatchEvent(new CustomEvent('hospital-anatomy-feedback',{detail:{error:displayError(error)}}));
    else window.dispatchEvent(new CustomEvent('hospital-device-feedback',{detail:{hint:task.hint,message:displayError(error)}}));
  }}
  finally{submitting=false;}
});
window.addEventListener('hospital-learning',event=>{
  if(!account.user||account.user.role==='reviewer')return;
  const userId=account.user.id;
  api('event',event.detail).then(()=>{
    if(userId===account.user?.id&&['device','device-practice','device-operation'].includes(event.detail.kind)){
      window.dispatchEvent(new CustomEvent('hospital-progress',{detail:{userId,events:[event.detail]}}));
    }
    window.dispatchEvent(new CustomEvent('hospital-learning-save',{detail:{userId,eventId:event.detail.event_id}}));
  }).catch(error=>{
    if(userId!==account.user?.id)return;
    window.dispatchEvent(new CustomEvent('hospital-learning-save',{detail:{userId,eventId:event.detail.event_id,error:displayError(error)}}));
    alert(displayError(error));
  });
});
window.addEventListener('hospital-signin',openAccount);

async function study(parent){
  if(!account.user){
    parent.append(element('p','登录后可查看课程、任务和个人学习记录。'));
    parent.append(button('登录',openAccount));
    return;
  }
  const [data,scales]=await Promise.all([api('dashboard'),fetch('/api/records').then(r=>r.json())]);
  if(completedTask){
    const result=completedTask;
    const score=result.score===null?'':' · '+result.score+' 分';
    card('本次任务已保存',parent).append(element('p',result.title+' · '+result.seconds+' 秒'+score));
  }
  const finished=data.tasks.filter(task=>task.finished);
  const metrics=element('div','','stats-row');
  const graded=data.attempts.filter(row=>row.score!==null);
  const percent=data.tasks.length?Math.round(finished.length/data.tasks.length*100):null;
  for(const [label,value] of [['已发布任务',data.tasks.length],['任务完成率',percent===null?'—':percent+'%'],
    ['平均成绩',graded.length?Math.round(graded.reduce((sum,row)=>sum+row.score,0)/graded.length)+' 分':'—']]){
    const item=element('div','','stat-tile');
    item.append(element('strong',String(value)),element('span',label));metrics.append(item);
  }
  parent.append(metrics);
  const totalSeconds=data.events.reduce((a,b)=>a+b.seconds,0)+data.attempts.reduce((a,b)=>a+b.seconds,0);
  const overview=card('学习进度',parent);
  overview.append(element('p',finished.length+' / '+data.tasks.length+' 项实训任务已完成 · 最近记录用时 '+Math.round(totalSeconds/60)+' 分钟'));
  table(card('我的课程',parent),['课程','班级'],data.courses.map(c=>[c.title,c.class_name]));
  table(card('待完成任务',parent),['任务','目标设备','截止','操作'],data.tasks.filter(t=>!t.finished)
    .map(t=>[t.title,deviceName(t.target),date(t.closes),t.available?button(t.mode==='exam'?'进入考核':'开始练习',()=>startTask(t.id)):'当前不可进入']));
  table(card('已完成、成绩与错题',parent),['任务','分数','用时','错误步骤'],data.attempts
    .map(row=>[row.title,row.score,row.seconds+' 秒',row.errors.map(e=>'第 '+e.step+' 步 '+e.part).join('、')||'无']));
  const grouped=manifest.training_modules.map(module=>{
    const tasks=data.tasks.filter(task=>task.module===module.id);
    const done=tasks.filter(task=>task.finished);
    const scores=done.map(task=>task.score).filter(score=>score!==null);
    return [module.title,done.length+' / '+tasks.length,scores.length?Math.round(scores.reduce((a,b)=>a+b)/scores.length):'—'];
  });
  table(card('实训能力记录',parent),['实训模块','已完成任务','已评分任务均分'],grouped);
  table(card('设备和解剖学习记录',parent),['项目','目标','用时','时间'],data.events
    .map(e=>[({anatomy:'解剖层','anatomy-task':'解剖结构任务',video:'教学视频','device-practice':'部件实训','device-operation':'设备操作'})[e.kind]||'设备',deviceName(e.target),e.seconds+' 秒',date(e.recorded)]));
  table(card('电子秤练习',parent),['诊室','重量','时间'],Array.isArray(scales)?scales.map(r=>
    [roomNames.get(r.room)||displayTerm('hospitalRoom',r.room,'科室名称待完善'),(r.weight_grams/1000).toFixed(2)+' kg',new Date(r.saved_at).toLocaleString('zh-CN')]):[]);
}
function options(rows,title='title'){return rows.map(row=>[row.id,row[title]]);}
const numeric=(data,keys)=>{for(const key of keys)data[key]=Number(data[key]);return data;};
function downloadCSV(filename,values){
  const cell=value=>{
    let text=String(value??'');
    if(/^\s*[=+\-@]/.test(text)||/^[\t\r]/.test(text))text="'"+text;
    return '"'+text.replaceAll('"','""')+'"';
  };
  const file=URL.createObjectURL(new Blob(['\ufeff',values.map(line=>line.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
  const link=element('a');
  link.href=file;
  link.download=filename;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(file),1000);
}
function downloadGrades(rows){
  downloadCSV('实训成绩.csv',[['班级','学生','账号','任务','成绩','用时(秒)','错误数量'],
    ...rows.map(row=>[row.class_name,row.name,row.username,row.title,row.score,row.seconds,row.errors.length])]);
}
async function teaching(parent){
  if(!['admin','teacher'].includes(account.user?.role)){parent.append(element('p','此页面需要教师或管理员账号。'));return;}
  const admin=account.user.role==='admin', data=await api('teaching');
  const reviewAccounts=account.reviewAccounts===true||Boolean(account.demo);
  $('teaching-title').textContent=reviewAccounts?'账号与班级管理（验收演示）':admin?'系统管理与教学工作台':'教师工作台';
  if(reviewAccounts)parent.append(element('p',admin
    ?'操作只写入隔离体验库。请新建教学样例账号，交付体验账号已保护。'
    :'可管理所带班级及学生名单。创建学生账号请返回统一门户，选择“账号与班级管理”。'));
  const save=async (route,values)=>{await api(route,values);await loadResources();await page();};
  const demonstration=card('本机示教',parent);
  demonstration.append(element('p','可使用浏览器允许的摄像头预览、截图和录制。'));
  demonstration.append(button('打开示教',async()=>{
    try{
      await api('demonstration');
      const dialog=$('resource-dialog'), body=resourceDialog('本机摄像头示教');
      mountDemonstration(dialog,body,account.user.id,manifest.demonstration_boot);
      const metrics=element('div','','demo-metrics');
      const display=element('p','正在读取运行状态…');
      display.setAttribute('role','status');
      const threshold=element('select');
      threshold.setAttribute('aria-label','可用磁盘告警阈值');
      selectOptions(threshold,[[2,'低于 2 GB'],[5,'低于 5 GB'],[10,'低于 10 GB']]);
      threshold.value='5';
      metrics.append(display,element('span','磁盘告警：'),threshold);
      body.prepend(metrics);
      let polling=false;
      async function update(){
        if(polling||!dialog.open)return;
        polling=true;
        try{
          const report=await api('runtime-status');
          if(!dialog.open)return;
          const gib=value=>(value/1024**3).toFixed(1);
          const memory=report.memory_total?' · 系统内存 '+gib(report.memory_used)+' / '+gib(report.memory_total)+' GiB':'';
          const alertDisk=report.disk_free<Number(threshold.value)*1024**3;
          display.textContent='平台进程 CPU '+report.cpu_process_percent+'%'+memory+' · E 盘可用 '
            +gib(report.disk_free)+' GiB'+(alertDisk?' · 低于阈值':'');
          display.dataset.warning=String(alertDisk);
        }catch(error){if(dialog.open)display.textContent=displayError(error);}
        finally{polling=false;}
      }
      const timer=setInterval(update,5000);
      dialog.addEventListener('close',()=>clearInterval(timer),{once:true});
      threshold.onchange=update;
      void update();
    }catch(error){alert(displayError(error));}
  }));

  if(admin && !account.portal){
    const roles=Object.entries(roleNames).filter(([key])=>!reviewAccounts||key!=='admin');
    const users=card('用户与权限',parent);
    form(users,[{name:'username',label:'账号'},{name:'name',label:'姓名'},{name:'password',label:'初始密码',type:'password'},
      {name:'role',label:'角色',options:roles}],'创建账号',v=>save('users',v));
    table(users,['账号','姓名','当前角色','状态'],data.users.map(u=>[u.username,u.name,roleNames[u.role],u.active?'启用':'停用']));
    const protectedDemoUsers=new Set(['teacher01','student01','student02','review01','review_admin']);
    const manageable=data.users.filter(u=>u.id!==account.user.id&&(!reviewAccounts||!protectedDemoUsers.has(u.username)));
    if(manageable.length){
      const accounts=options(manageable,'username');
      form(users,[{name:'id',label:'账户',options:accounts},
        {name:'role',label:'角色',options:roles},{name:'active',label:'状态',options:[[1,'启用'],[0,'停用']]}],
        '保存账户设置',v=>save('user-status',numeric(v,['id','active'])));
      form(users,[{name:'id',label:'账户',options:accounts},{name:'name',label:'新姓名'}],
        '保存姓名',v=>save('user-profile',numeric(v,['id'])));
      form(users,[{name:'id',label:'账户',options:accounts},{name:'password',label:'新密码',type:'password'}],
        '重置密码并撤销原会话',v=>save('user-password-reset',numeric(v,['id'])));
    }
  }
  if(admin && !reviewAccounts){
    const assets=card('科室与设备资源',parent);
    table(assets,['母件','设备','摆放','资源文件','审校状态'],Object.keys(manifest.device_names).map(id=>
      [deviceName(id)+'母件',deviceName(id),[...placements.values()].filter(p=>p.asset===id).map((p,index)=>roomNames.get(p.room)+' 教学位置 '+(index+1)).join('、'),
        manifest.device_models?.[id] ? manifest.device_models[id].maya_source+' / '+manifest.device_models[id].file : (id==='A06'?'称重模型变体':id==='A13'?'诊室模型库':'程序化母件'),
        ({reviewed:'已审校',measured:'尺寸已确认'})[data.reviews.find(r=>r.target===id)?.status]||'待审校']));
    form(assets,[{name:'target',label:'设备母件',options:Object.keys(manifest.device_names).map(id=>[id,deviceName(id)])},
      {name:'status',label:'状态',options:[['draft','待审校'],['reviewed','已审校'],['measured','尺寸已确认']]},
      {name:'notes',label:'依据或待办',type:'textarea'}],'保存资源状态',v=>save('resource-review',v));
    appendResourceAdmin(parent,save);
    const boot=manifest.demonstration_boot||{};
    form(demonstration,[{name:'title',label:'本机示教启动标题',value:boot.title||''},
      {name:'caption',label:'开场说明',value:boot.caption||''},
      {name:'theme',label:'画面主题',options:[['teal','青绿'],['blue','蓝色'],['ink','深色']],value:boot.theme||'teal'}],
      '保存本机示教开场',async values=>{await api('demonstration-boot',values);location.reload();},false);

    const handoff=card('当前版本源工程清单',parent);
    handoff.append(button('核对文件并查看',async()=>{
      try{
        const files=await api('source-inventory');
        handoff.replaceChildren(element('h2','当前版本源工程清单'));
        table(handoff,['归属','资源','相对路径','状态'],
          files.map(row=>[row.owner,row.category,row.path,row.present?'已找到':'缺失']));
      }catch(error){alert(displayError(error));}
    }));
    const usage=card('本机问答使用记录',parent);
    api('model-usage').then(rows=>table(usage,['模型','调用方式','次数','输入词元','输出词元','总毫秒'],
      rows.map(row=>[row.model,displayTerm('modelRoute',row.route,'模型调用'),row.calls,row.prompt_tokens,row.output_tokens,row.elapsed_ms]),
      '暂无第七阶段本机调用记录')).catch(error=>usage.append(element('p',displayError(error))));
    usage.append(element('p','这里展示本机实测用量，不涉及外部模型供应商账单。'));
    const settings=card('系统运行配置',parent);
    const config=await api('system-settings');
    settings.append(element('p',config.deployment+' · Ollama '+config.model_endpoint));
    const modelForm=form(settings,[{name:'model',label:'本地 Ollama 模型名（留空停用）',value:config.model,required:false}],
      '保存运行配置',v=>save('system-settings',v));
    const localStatus=element('p');
    settings.append(button('检测本机模型',async()=>{
      try{
        const found=await api('local-models');
        localStatus.textContent=found.online?(found.models.length?'点击模型名填入配置。':'服务在线，暂无本地模型。'):'本地 Ollama 服务尚未启动。';
        models.replaceChildren(...found.models.map(model=>button(model,()=>{modelForm.elements.model.value=model;})));
      }catch(error){localStatus.textContent=displayError(error);}
    }));
    const models=element('div','','action-row');
    settings.append(localStatus,models);

  }
  const courses=card('课程与班级',parent);
  const teachers=(data.users||[]).filter(user=>user.active&&user.role==='teacher');
  if(!admin||teachers.length){
    const fields=[{name:'title',label:'课程名称'}];
    if(admin)fields.push({name:'teacher_id',label:'负责教师',options:options(teachers,'name')});
    form(courses,fields,'创建课程',v=>{if(admin)numeric(v,['teacher_id']);return save('courses',v);});
  }else courses.append(element('p','请先创建教师账号。'));
  if(data.courses.length)form(courses,[{name:'course_id',label:'课程',options:options(data.courses)},
    {name:'title',label:'班级名称'}],'创建班级',v=>save('classes',numeric(v,['course_id'])));
  if(data.classes.length)form(courses,[{name:'class_id',label:'班级',options:options(data.classes)},
    {name:'username',label:'学生账号'}],'加入学生',v=>save('enroll',numeric(v,['class_id'])));
  if(data.courses.length)form(courses,[{name:'id',label:'选择课程',options:options(data.courses)},
    {name:'title',label:'新课程名称'}],'修改课程名称',v=>save('course-title',numeric(v,['id'])));
  if(data.classes.length)form(courses,[{name:'class_id',label:'选择班级',options:options(data.classes)},
    {name:'title',label:'新班级名称'}],'修改班级名称',v=>save('class-title',numeric(v,['class_id'])));
  table(courses,['课程','班级','学生名单'],data.classes.map(c=>[c.course_name,c.title,
    data.roster.filter(r=>r.class_id===c.id).map(r=>r.name+'（'+r.username+'）').join('、')||'暂无学生']));
  if(data.roster.length)form(courses,[{name:'member',label:'移出学生',options:data.roster.map(r=>[
    r.class_id+'/'+r.id,data.classes.find(c=>c.id===r.class_id).title+' · '+r.name])}],
    '移出班级',v=>{const [class_id,student_id]=v.member.split('/').map(Number);return save('unenroll',{class_id,student_id});});
  const lesson=card('设备教学内容',parent);
  const lessonForm=form(lesson,[
    {name:'asset',label:'设备母件',options:Object.keys(manifest.device_names).map(id=>[id,deviceName(id)])},
    {name:'title',label:'教学标题'},{name:'body',label:'设备用途及结构说明',type:'textarea'},
    {name:'notice',label:'安全与操作注意事项',type:'textarea'},
    {name:'steps',label:'认知步骤（每行一项）',type:'textarea'},
    {name:'video',label:'已登记视频',options:[[0,'不显示'],[1,'关联本设备已审校视频']]},
    {name:'review',label:'审校状态',options:[['draft','待审校'],['reviewed','教师确认已审校']]}],
    '保存教学内容',async values=>{
      values.steps=values.steps.split(/\r?\n/).map(step=>step.trim()).filter(Boolean);
      await api('device-lessons',numeric(values,['video']));
      location.reload();
    },false);
  const readLesson=()=>{
    const id=lessonForm.elements.asset.value;
    const info=manifest.device_lessons?.[id];
    lessonForm.elements.title.value=info?.title||deviceName(id);
    lessonForm.elements.body.value=info?.body||'';
    lessonForm.elements.notice.value=info?.notice||'';
    lessonForm.elements.steps.value=info?.steps.join('\n')||'';
    lessonForm.elements.video.value=info?.video??0;
    lessonForm.elements.review.value=info?.review||'draft';
  };
  lessonForm.elements.asset.onchange=readLesson;
  readLesson();
  const tasks=card('实训任务与考核',parent);
  const drafts=data.assignments.filter(task=>!task.published);
  if(data.classes.length){
    const f=form(tasks,[{name:'draft',label:'任务草稿',options:[['','新建任务'],...options(drafts)],required:false},
      {name:'class_id',label:'发布班级',options:options(data.classes)},
      {name:'title',label:'任务名称'},{name:'target',label:'设备或解剖层',options:[...Object.keys(data.targets),...Object.keys(data.anatomy_targets)].map(id=>[id,deviceName(id)])},
      {name:'mode',label:'模式',options:[['practice','练习'],['exam','考核']]},
      {name:'opens',label:'开放时间',type:'datetime-local'},{name:'closes',label:'截止时间',type:'datetime-local'},
      {name:'penalty',label:'每次错误扣分',type:'number',value:10},
      {name:'exam_hints',label:'考核中的步骤提示',options:[['no','隐藏提示'],['yes','显示提示']]},
      {name:'objective',label:'教学目标',type:'textarea',required:false},
      {name:'steps',label:'步骤顺序（每行一个部件名称）',type:'textarea'}],
      '保存任务草稿',v=>{
        if(v.draft)v.id=Number(v.draft);
        delete v.draft;
        numeric(v,['class_id','penalty']);
        v.exam_hints=v.exam_hints==='yes';
        v.opens=Math.floor(new Date(v.opens).getTime()/1000);
        v.closes=Math.floor(new Date(v.closes).getTime()/1000);
        v.steps=v.steps.split(/\r?\n/).map(value=>value.trim()).filter(Boolean);
        return save('assignments',v);
      });
    const note=element('p','','field-note');
    f.append(note);
    const update=()=>{
      const id=f.elements.target.value;
      const parts=data.anatomy_targets[id]?.parts||data.parts[placements.get(id)?.asset]||[];
      note.textContent='可选部件 · '+parts.join('、');
    };
    const localTime=seconds=>{
      const date=new Date(seconds*1000);
      return new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16);
    };
    const fillDraft=()=>{
      const record=drafts.find(task=>String(task.id)===f.elements.draft.value);
      if(!record){f.reset();update();return;}
      for(const field of ['class_id','title','target','mode','penalty','objective'])f.elements[field].value=record[field];
      f.elements.opens.value=localTime(record.opens);
      f.elements.closes.value=localTime(record.closes);
      f.elements.steps.value=JSON.parse(record.steps).join('\n');
      f.elements.exam_hints.value=record.exam_hints?'yes':'no';
      update();
    };
    f.elements.draft.onchange=fillDraft;
    f.elements.target.onchange=update;
    update();
  }
  if(drafts.length)form(tasks,[{name:'id',label:'待发布任务',options:options(drafts)},
    {name:'review',label:'审校',options:[['draft','待审校（仅练习）'],['reviewed','教师确认已审校']]}],
    '发布任务',v=>save('publish',numeric(v,['id'])));
  table(tasks,['任务','班级','状态','完成','平均分'],data.assignments.map(t=>
    [t.title,t.class_name,t.published?'已发布':'草稿',t.completed+'/'+t.roster,t.average]));
  const classTotals=card('班级成绩概况',parent);
  const chart=element('div','','progress-chart');
  for(const group of data.classes){
    const assigned=data.assignments.filter(task=>task.class_id===group.id&&task.published);
    const total=assigned.reduce((sum,task)=>sum+task.roster,0);
    if(!total)continue;
    const finished=assigned.reduce((sum,task)=>sum+task.completed,0);
    const row=element('label',group.title+' · '+finished+'/'+total);
    const bar=element('progress');
    bar.max=total;bar.value=finished;
    row.append(bar);chart.append(row);
  }
  if(chart.children.length)classTotals.append(chart);
  table(classTotals,['班级','学生人数','已发布任务','任务完成','已评分均分'],data.classes.map(group=>{
    const students=new Set(data.roster.filter(row=>row.class_id===group.id).map(row=>row.id));
    const tasks=data.assignments.filter(row=>row.class_id===group.id&&row.published);
    const taskIds=new Set(tasks.map(row=>row.id));
    const grades=data.grades.filter(row=>taskIds.has(row.assignment_id)&&students.has(row.student_id)&&row.score!==null).map(row=>row.score);
    const completion=tasks.reduce((sum,row)=>sum+row.completed,0)+' / '+tasks.reduce((sum,row)=>sum+row.roster,0);
    return [group.title,students.size,tasks.length,completion,grades.length?(grades.reduce((a,b)=>a+b,0)/grades.length).toFixed(1):'—'];
  }));
  const grades=card('成绩与错误步骤',parent);
  if(data.grades.length)grades.append(button('导出成绩 CSV',()=>downloadGrades(data.grades)));
  table(grades,['班级','学生','任务','成绩','错误步骤'],data.grades.map(r=>
    [r.class_name,r.name,r.title,r.score,r.errors.map(e=>'第 '+e.step+' 步 '+e.part).join('、')||'无']));
  const counts=new Map();
  for(const {title,errors} of data.grades)for(const error of errors){
    const key=title+' · 第 '+error.step+' 步 · '+error.part;
    counts.set(key,(counts.get(key)||0)+1);
  }
  table(card('错误频次',parent),['任务和错误部件','出现次数'],[...counts].sort((a,b)=>b[1]-a[1]));
  table(card('设备学习统计',parent),['对象','学习次数','用时'],
    data.usage.map(r=>[deviceName(r.target),r.views,r.seconds+' 秒']));
  table(card('学生设备与解剖学习',parent),['学生','目标','时长','完成时间'],
    data.activities.map(r=>[r.name,deviceName(r.target),r.seconds+' 秒',date(r.recorded)]));
}
let navigationVersion=0;
const ambientAudio=$('ambient-audio');
const ambientToggle=$('ambient-audio-toggle');
ambientAudio.volume=.3;
ambientAudio.addEventListener('play',()=>ambientToggle.setAttribute('aria-pressed','true'));
ambientAudio.addEventListener('pause',()=>ambientToggle.setAttribute('aria-pressed','false'));
ambientToggle.onclick=async()=>{
  try{
    if(ambientAudio.paused)await ambientAudio.play();
    else ambientAudio.pause();
  }catch(error){alert(displayError(error));}
};
window.addEventListener('pagehide',()=>ambientAudio.pause());
async function page(){
  const version=++navigationVersion;
  const requested=location.hash.slice(1);
  if(account.unified){
    const tool=new URLSearchParams(location.search).get('tool');
    const page=tool==='accounts'?'teaching':'assistant';
    document.querySelector('.platform-nav').hidden=true;
    if(requested!==page){route(page);return;}
  }
  const name=['hospital','study','teaching','help','login','assistant','training','anatomy-hub'].includes(requested)?requested:'home';
  if(name==='login'&&(!platform||account.setup||account.user)){route('home');return;}
  if(name!=='hospital'&&name!=='home')ambientAudio.pause();
  document.body.dataset.page=name;
  window.dispatchEvent(new CustomEvent('hospital-page-change',{detail:name}));
  for(const link of document.querySelectorAll('.platform-nav a')){
    if(link.hash==='#'+name)link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  for(const [id,show] of Object.entries({'home-intro':name==='home','home-content':name==='home',
    'hospital-panel':name==='home'||name==='hospital','study-panel':name==='study',
    'teaching-panel':name==='teaching','help-panel':name==='help','assistant-panel':name==='assistant',
    'training-panel':name==='training','anatomy-hub-panel':name==='anatomy-hub'}))$(id).hidden=!show;
  $('login-page').hidden=name!=='login';
  if(name==='login')loginPage.open(account.demo);
  renderTask();
  alert();
  try{
    if(name==='assistant')await assistant.activate(account.user,account.reviewAccounts===true);
    else assistant.deactivate();
    if(requested.split('?')[0]==='jobs'&&account.user&&!$('jobs-button').hidden&&!$('resource-dialog').open){
      $('jobs-button').click();
    }
    if(name==='study'||name==='teaching'){
      const target=$(name+'-content');
      target.replaceChildren(element('p','正在读取课程与学习记录…','panel-loading'));
      const content=document.createDocumentFragment();
      await (name==='study'?study(content):teaching(content));
      if(version===navigationVersion)target.replaceChildren(content);
    }
    if(name==='home'){
      const target=$('home-recent');
      target.replaceChildren(element('p',account.user?'暂无近期学习记录':'登录后查看进度和最近记录。'));
      if(account.user){
        const data=await api('dashboard');
        if(version===navigationVersion){
          const count=data.tasks.filter(t=>t.finished).length;
          target.replaceChildren(element('p',count+' / '+data.tasks.length+' 项任务已完成'));
          const last=data.attempts[0]||data.events[0];
          if(last)target.append(element('p','最近完成 · '+(last.title||deviceName(last.target))));
        }
      }
    }
  }catch(error){if(version===navigationVersion){
    alert(displayError(error));
    $(name+'-content')?.replaceChildren(button('重新加载',()=>void page()));
  }}
}
window.addEventListener('hashchange',()=>{void page();window.scrollTo({top:0});});

function appendResourceAdmin(parent,save){
  const managing=card('知识库、岗位和子软件',parent);
  const retrieval=card('知识库检索设置',parent);
  api('knowledge-settings').then(config=>{
    form(retrieval,[{name:'mode',label:'分段方式',options:[['chunk','通用分段'],['parent','父段附子段命中']],value:config.mode},
      {name:'size',label:'子段字数',type:'number',value:config.size},{name:'overlap',label:'重叠字数',type:'number',value:config.overlap},
      {name:'count',label:'返回段数',type:'number',value:config.count},{name:'minimum',label:'关键词最低分',type:'number',value:config.minimum},
      {name:'retrieval',label:'召回方式',options:[['keyword','关键词'],['vector','词频向量（离线）'],['hybrid','混合召回']],value:config.retrieval},
      {name:'vector_weight',label:'混合向量权重 %',type:'number',value:config.vector_weight},
      {name:'vector_minimum',label:'向量相似度下限 %',type:'number',value:config.vector_minimum},
      {name:'rerank',label:'整句命中重排',options:[['no','关闭'],['yes','开启']],value:config.rerank?'yes':'no'}],
      '保存检索设置',v=>save('knowledge-settings',{...numeric(v,['size','overlap','count','minimum','vector_weight','vector_minimum']),rerank:v.rerank==='yes'}));
    const hits=element('div');
    form(retrieval,[{name:'query',label:'用真实问题检查召回'}],'查看召回',async values=>{
      const rows=await api('knowledge-search',values);
      hits.replaceChildren();
      table(hits,['资料','来源','关键词分','命中片段'],rows.map(r=>[r.title,r.source,r.score,r.excerpt]));
    },false);
    retrieval.append(hits);
  }).catch(error=>retrieval.append(element('p',displayError(error))));

  function attachText(parent, accept, label, limit, load){
    const wrapper=element('label',label,'file-select');
    const input=element('input');
    input.type='file';
    input.accept=accept;
    const feedback=element('p','','field-note');
    input.onchange=async()=>{
      const file=input.files[0];
      if(!file)return;
      if(file.size>limit){feedback.textContent='文件超过当前导入限制。';input.value='';return;}
      try{await load(await file.text(),file.name);feedback.textContent='文件已读取，请核对内容。';}
      catch(error){feedback.textContent=displayError(error);}
      finally{input.value='';}
    };
    wrapper.append(input);
    parent.append(wrapper,feedback);
  }
  const docForm=form(managing,[{name:'id',label:'编辑资料',required:false,options:[['','新建资料']]},
    {name:'scope',label:'知识范围',options:[['engineering','工程操作'],['veterinary','兽医专业教学']]},
    {name:'title',label:'知识资料标题'},{name:'source',label:'出处或授权依据'},
    {name:'chapter',label:'章节',required:false},{name:'pages',label:'页码或范围',required:false},
    {name:'authorized',label:'专业资料授权',options:[['no','待确认'],['yes','具备使用授权']]},
    {name:'reviewer',label:'专业审核教师',required:false},{name:'approval',label:'审核凭据',required:false},
    {name:'body',label:'已审校正文',type:'textarea'},
    {name:'reviewed',label:'授权与审校',options:[['','请选择'],['yes','已获得授权并完成审校']]}],
    '保存知识资料',v=>{
      if(v.id)v.id=Number(v.id);else delete v.id;
      return save('knowledge-documents',{...v,reviewed:v.reviewed==='yes',authorized:v.authorized==='yes'});
    });
  attachText(managing,'.txt,.md,.mdx,.csv,.html,.htm','导入 UTF-8 教学资料（提取后最多 20,000 字）',95000,async(text,name)=>{
    if(text.includes('\ufffd'))throw Error('请将源文件保存为 UTF-8。');
    const format=name.split('.').pop().toLowerCase();
    const result=await api('knowledge-extract',{format,body:text.replace(/^\ufeff/,'')});
    docForm.elements.body.value=result.body;
    if(!docForm.elements.title.value)docForm.elements.title.value=name.replace(/\.[^.]+$/,'');
  });
  const office=element('input');
  office.type='file';
  office.accept='.pdf,.docx,.xlsx';
  office.setAttribute('aria-label','选择 PDF、DOCX 或 XLSX 教学资料');
  const officeStatus=element('p','','field-note');
  office.onchange=async()=>{
    const file=office.files[0];
    if(!file)return;
    try{
      if(file.size>2*1024*1024)throw Error('每份文件最多 2 MiB。');
      const data=new Uint8Array(await file.arrayBuffer());
      let binary='';
      for(let pos=0;pos<data.length;pos+=16384)binary+=String.fromCharCode(...data.subarray(pos,pos+16384));
      const result=await api('knowledge-office',{format:file.name.split('.').pop().toLowerCase(),base64:btoa(binary)});
      docForm.elements.body.value=result.body;
      if(!docForm.elements.title.value)docForm.elements.title.value=file.name.replace(/\.[^.]+$/,'');
      officeStatus.textContent='已提取可见文字。请核对授权和专业内容后保存。';
    }catch(error){officeStatus.textContent=displayError(error);}
    finally{office.value='';}
  };
  managing.append(element('p','导入 PDF、DOCX 或 XLSX（2 MiB 内）'),office,officeStatus);
  api('knowledge-documents').then(rows=>{
    selectOptions(docForm.elements.id,[['','新建资料'],...rows.map(row=>[row.id,row.title+(row.scope==='legacy'?'（待归类）':'')])]);
    docForm.elements.id.onchange=()=>{
      const known=rows.find(row=>String(row.id)===docForm.elements.id.value);
      for(const field of ['title','source','chapter','pages','body'])docForm.elements[field].value=known?.[field]||'';
      docForm.elements.scope.value=known?.scope==='veterinary'?'veterinary':'engineering';
      docForm.elements.authorized.value='no';
      docForm.elements.reviewer.value='';
      docForm.elements.approval.value='';
      docForm.elements.reviewed.value='';
    };
  }).catch(error=>managing.append(element('p',displayError(error))));
  const jobForm=form(managing,[{name:'id',label:'编辑岗位',required:false,options:[['','新建岗位']]},
    {name:'title',label:'岗位名称'},{name:'category',label:'岗位分类',required:false},{name:'source',label:'真实资料出处'},
    {name:'module',label:'关联实训模块',options:manifest.training_modules.map(m=>[m.id,m.title])},
    {name:'summary',label:'岗位说明',type:'textarea'},
    {name:'skills',label:'技能 | 知识点 | 等级 | 技能分类（可省） | 实训实例编号（可省）',type:'textarea'}],
    '保存岗位资料',v=>{
      if(v.id)v.id=Number(v.id);else delete v.id;
      return save('job-profiles',{...v,skills:v.skills.split(/\r?\n/).filter(Boolean).map(line=>{
        const [skill,knowledge,level,category,target]=line.split('|').map(text=>text.trim());
        return {skill,knowledge,level,category,target};
      })});
    });
  const importArea=element('details');
  importArea.append(element('summary','批量导入有来源的岗位资料'),
    element('p','使用 JSON 数组，每行记录包含 title、source、summary、module 和 skills。技能字段为 skill、knowledge、level。'));
  managing.append(importArea);
  const importForm=form(importArea,[{name:'payload',label:'检查并确认导入内容',type:'textarea'}],
    '导入岗位资料',v=>save('job-import',{items:JSON.parse(v.payload)}));
  attachText(importArea,'.json','读取岗位 JSON',110000,(text)=>{
    const entries=JSON.parse(text.replace(/^\ufeff/,''));
    if(!Array.isArray(entries)||entries.length<1||entries.length>100)throw Error('请提供包含 1～100 项的 JSON 数组。');
    importForm.elements.payload.value=JSON.stringify(entries,null,2);
  });
  api('job-profiles').then(rows=>{
    selectOptions(jobForm.elements.id,[['','新建岗位'],...options(rows.filter(row=>!row.public))]);
    jobForm.elements.id.onchange=()=>{
      const job=rows.find(row=>String(row.id)===jobForm.elements.id.value);
      for(const field of ['title','source','summary','category'])jobForm.elements[field].value=job?.[field]||'';
      if(job)jobForm.elements.module.value=job.module;
      jobForm.elements.skills.value=job?.skills.map(skill=>[skill.skill,skill.knowledge,skill.level,skill.category||'',skill.target||''].join(' | ')).join('\n')||'';
    };
  }).catch(error=>managing.append(element('p',displayError(error))));
  const media=card('教学视频与解剖资源',parent);
  const layers=Object.entries(manifest.anatomy).flatMap(([room,items])=>
    items.map(layer=>[room+'/'+layer.id,roomNames.get(room)+' · '+layer.label]));
  form(media,[{name:'kind',label:'资源类型',options:[['video','设备视频'],['anatomy','解剖模型']]},
    {name:'asset',label:'设备母件',options:Object.keys(manifest.device_names).map(id=>[id,deviceName(id)])},
    {name:'layer',label:'解剖层',options:layers},{name:'file',label:'已有 /assets/ 文件路径'},
    {name:'source',label:'授权与审校出处'},
    {name:'parts',label:'解剖节点与中文名（每行用 | 分隔）',type:'textarea',required:false},
    {name:'reviewed',label:'授权与审校确认',options:[['','请选择'],['yes','已通过']]}],
    '登记项目资源',async v=>{
      const parts=v.parts.split(/\r?\n/).filter(Boolean).map(line=>{
        const [node,label]=line.split('|').map(part=>part.trim());
        return {node,label};
      });
      await api('managed-media',{kind:v.kind,target:v.kind==='video'?v.asset:v.layer,file:v.file,
        source:v.source,reviewed:v.reviewed==='yes',parts});
      location.reload();
    });
  const mediaList=element('div');
  media.append(mediaList);
  api('managed-media').then(rows=>table(mediaList,['对象','文件','审校出处'],
    rows.map(row=>[deviceName(row.target),row.file,row.source]))).catch(error=>mediaList.append(element('p',displayError(error))));
  const section=element('div');
  section.append(element('p','子软件以科室目录的网页入口接入。已登记模块将在科室页面显示。'));
  managing.append(section);
  api('extensions').then(rows=>{
    table(section,['科室','入口','状态'],rows.map(r=>[roomNames.get(r.room),r.entry,r.registered?'已登记':'待登记']),'暂无已部署的子软件');
    if(rows.length)form(section,[{name:'entry',label:'程序包',options:rows.map(r=>[r.entry,r.entry])},
      {name:'title',label:'模块名称'}],'登记网页模块',v=>save('extensions',v));
  }).catch(error=>section.append(element('p',displayError(error))));
}
function resourceDialog(title){
  $('resource-title').textContent=title;
  const body=$('resource-body');
  body.replaceChildren();
  $('resource-dialog').showModal();
  return body;
}
function showTurns(body,turns){
  body.replaceChildren();
  if(!turns.length)body.append(element('p','暂无对话记录'));
  for(const entry of turns){
    const item=card(entry.question,body);
    item.append(element('p',entry.answer));
    for(const citation of entry.sources)item.append(element('p','['+citation.id+'] '+citation.title+' · '+citation.source));
  }
}
async function openWorkflowStudio(){
  const body=resourceDialog('教学 AI 工作流');
  const admin=account.user?.role==='admin';
  let data;
  try{data=await api('workflow-list');}
  catch(error){body.append(element('p',displayError(error)));return;}
  const flows=data.flows;
  if(admin){
    const settings=card('保存与发布',body);
    const edit=form(settings,[
      {name:'id',label:'已有流程',options:[['','新建'],...options(flows)],required:false},
      {name:'type',label:'模板',options:[['workflow','Workflow'],['chatflow','Chatflow'],['chatbot','Chatbot'],['agent','Agent']]},
      {name:'title',label:'名称'},{name:'definition',label:'节点定义与连接（JSON）',type:'textarea'},
      {name:'published',label:'访问',options:[['no','仅管理员'],['yes','发布给本地用户']]}
    ],'保存工作流',async values=>{
      const payload={title:values.title,definition:JSON.parse(values.definition),published:values.published==='yes'};
      if(values.id)payload.id=Number(values.id);
      await api('workflow-save',payload);
      $('resource-dialog').close();
      await openWorkflowStudio();
    },false);
    edit.elements.definition.rows=14;
    const fill=()=>{
      const row=flows.find(value=>String(value.id)===edit.elements.id.value);
      if(row){
        edit.elements.title.value=row.title;
        edit.elements.published.value=row.published?'yes':'no';
        edit.elements.type.value=row.definition.mode;
      }
      edit.elements.definition.value=JSON.stringify(row?.definition||data.templates[edit.elements.type.value],null,2);
    };
    edit.elements.id.onchange=fill;
    edit.elements.type.onchange=()=>{
      edit.elements.id.value='';
      fill();
    };
    fill();
    settings.append(element('p','节点可用 input、knowledge、text、condition、model、agent、output。可用 from 指定上游。条件节点用 yes/no 选择分支。'));
    const schema=element('pre','','flow-api');
    settings.append(button('查看本地 API 字段',async()=>{
      try{schema.textContent=JSON.stringify(await api('workflow-api'),null,2);}
      catch(error){schema.textContent=displayError(error);}
    }),schema);
  }
  if(!flows.length){body.append(element('p','暂无可执行流程。','table-empty'));return;}
  const staged=card('执行工作流',body);
  const output=element('p','','stream-answer');
  const citations=element('ul');
  const state=element('p','','field-note');
  state.setAttribute('role','status');
  const logs=element('ol','','flow-states');
  let running=null;
  const cancel=()=>{
    if(!running)return;
    running.controller.abort();
    api('knowledge-stop',{request_id:running.id}).catch(()=>{});
  };
  const stop=button('停止执行',cancel);
  stop.disabled=true;
  const dialog=$('resource-dialog');
  dialog.addEventListener('close',cancel,{once:true});
  form(staged,[{name:'id',label:'执行流程',options:options(flows)},{name:'query',label:'教学输入'}],
    '执行',async input=>{
      const job={id:crypto.randomUUID(),controller:new AbortController()};
      running=job;stop.disabled=false;
      output.textContent='';citations.replaceChildren();logs.replaceChildren();
      state.textContent='正在执行…';
      try{
        await readAnswer({id:Number(input.id),query:input.query,request_id:job.id},output,citations,state,
          job.controller.signal,'workflow-run',event=>{
            if(event.event==='node')logs.append(element('li',event.node+' · '+({running:'运行中',done:'已完成',error:'失败',stopped:'已停止'})[event.state]));
            if(event.event==='tool')logs.append(element('li',event.name+' · '+event.results+' 条'));
          });
        state.textContent='流程执行完成。';
      }catch(error){
        state.textContent=job.controller.signal.aborted?'已停止。':displayError(error);
      }finally{running=null;stop.disabled=true;}
    },false);
  staged.append(stop,state,logs,output,citations);
}

async function readAnswer(values,output,sources,status,signal,route='knowledge-ask',onEvent=()=>{}){
  const response=await fetch('/api/teaching/'+route,{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(values),signal
  });
  if(!response.ok)throw Error((await response.json()).error||'问答请求失败');
  if(!response.headers.get('Content-Type')?.startsWith('application/x-ndjson'))
    throw Error('当前服务版本未启用流式问答，请重新打开统一入口。');
  const reader=response.body.getReader();
  const decoder=new TextDecoder();
  let pending='', finished=false, started=false;
  const onLine=line=>{
    if(!line.trim())return;
    const message=JSON.parse(line);
    onEvent(message);
    if(message.event==='sources'){
      sources.replaceChildren(...message.items.map(item=>element('li','['+item.id+'] '+item.title+' · '+item.source)));
      status.textContent='正在等待 '+message.model+' 加载与生成…';
    }else if(message.event==='delta'){
      if(!started){output.textContent='';started=true;}
      output.textContent+=message.text;
      status.textContent='正在生成…';
    }else if(message.event==='result'){
      output.textContent=message.text;
      sources.replaceChildren(...message.items.map(item=>element('li','['+item.id+'] '+item.title+' · '+item.source)));
    }else if(message.event==='done'){
      status.textContent='已保存到对话历史。';
      finished=true;
    }else if(message.event==='stopped'){
      status.textContent='已停止，本次未保存。';
      finished=true;
    }else if(message.event==='error')throw Error(message.message);
  };
  try{
    while(true){
      const {value,done}=await reader.read();
      if(done){
        pending+=decoder.decode();
        onLine(pending);
        break;
      }
      pending+=decoder.decode(value,{stream:true});
      const lines=pending.split('\n');
      pending=lines.pop();
      for(const line of lines)onLine(line);
      if(pending.length>65536)throw Error('生成响应格式无效。');
    }
    if(!finished)throw Error('生成连接提前结束。');
  }finally{
    await reader.cancel().catch(()=>{});
    reader.releaseLock();
  }
}

function mountKnowledgeChat(body,history,scope){
  const dialog=$('resource-dialog');
  let active=null;
  const output=element('p','','stream-answer');
  const sources=element('ul','','citation-list');
  const status=element('p','','field-note');
  status.setAttribute('role','status');
  const stop=button('停止生成',()=>cancel());
  stop.disabled=true;
  function cancel(){
    if(!active)return;
    const job=active;
    job.controller.abort();
    api('knowledge-stop',{request_id:job.id}).catch(()=>{});
  }
  dialog.addEventListener('close',cancel,{once:true});
  form(body,[{name:'workflow',label:'实训助手任务',options:[
    ['answer','资料问答'],['study','学习指导'],['review','实训复盘']]},
    {name:'continuity',label:'对话范围',options:[['single','单轮问答'],['follow','延续上一轮']]},
    {name:'query',label:'向本地模型提问'}],'开始生成',async values=>{
    const job={id:crypto.randomUUID(),controller:new AbortController()};
    active=job;
    stop.disabled=false;
    output.textContent='';
    sources.replaceChildren();
    status.textContent='正在检索知识资料…';
    try{
      await readAnswer({scope,workflow:values.workflow,query:values.query,
        use_history:values.continuity==='follow',request_id:job.id},output,sources,status,job.controller.signal);
      if(dialog.open&&history.isConnected)showTurns(history,(await api('knowledge-history')).filter(turn=>turn.scope===scope));
    }catch(error){
      if(job.controller.signal.aborted)status.textContent='已停止，本次未保存。';
      else{status.textContent=displayError(error);throw error;}
    }finally{
      active=null;
      stop.disabled=true;
    }
  },false);
  body.append(stop,status,output,sources);
  return cancel;
}

$('knowledge-button').onclick=async()=>{
  const body=resourceDialog('实训知识与 AI 问答');
  const dialog=$('resource-dialog');
  const status=await api('resource-status').catch(()=>({model:false}));
  if(!dialog.open)return;
  const selector=element('select');
  selector.setAttribute('aria-label','知识范围');
  selectOptions(selector,[['engineering','工程操作知识'],['veterinary','兽医专业教学知识']]);
  const label=element('label','知识范围','file-select');
  label.append(selector);
  const notice=element('p','','field-note');
  notice.setAttribute('role','status');
  const content=element('div');
  body.append(label,notice,content);
  let cancel=null;
  async function renderScope(){
    cancel?.();
    cancel=null;
    const scope=selector.value;
    const hasDocs=Boolean(status.knowledge_scopes?.[scope]);
    notice.textContent=scope==='veterinary'
      ?hasDocs?'只检索已登记授权和教师审核的专业资料。':'兽医专业教学知识库尚未建成。'
      :'工程操作资料用于本系统和仿真实训。模型答复请对照原始资料核对。';
    content.replaceChildren();
    if(!hasDocs)return;
    const hits=element('div');
    const history=element('div');
    form(content,[{name:'query',label:'搜索所选知识范围'}],'检索',async values=>{
      const rows=await api('knowledge-search',{...values,scope});
      hits.replaceChildren();
      for(const row of rows){
        const item=card(row.title,hits);
        item.append(element('p',row.excerpt),element('p','来源 · '+row.source));
      }
      if(!rows.length)hits.append(element('p','暂无匹配的资料。'));
    },false);
    content.append(hits);
    if(account.reviewAccounts){
      content.append(button('打开教学助手并查看对话历史',()=>{
        dialog.close();
        route('assistant');
      }));
      return;
    }
    if(account.demo)content.append(element('p','本地演示可检索资料。模型问答在教学环境中启用。'));
    else if(status.model)cancel=mountKnowledgeChat(content,history,scope);
    else content.append(element('p','问答待配置本地 Ollama 模型。可直接检索。'));
    content.append(history);
    try{showTurns(history,(await api('knowledge-history')).filter(turn=>turn.scope===scope));}
    catch(error){history.append(element('p',displayError(error)));}
  }
  selector.onchange=()=>void renderScope();
  await renderScope();
};
let jobRoom='';
$('room-jobs').onclick=()=>{
  jobRoom=window.trainingDiagnostics?.().room||'';
  $('jobs-button').click();
};
$('room-knowledge').onclick=()=>$('knowledge-button').click();
$('jobs-button').onclick=async()=>{
  const room=jobRoom||new URLSearchParams(location.hash.split('?')[1]||'').get('room');
  jobRoom='';
  const body=resourceDialog('岗位能力与实训');
  try{
    const [rows,learning]=await Promise.all([api('job-profiles'),api(account.reviewAccounts?'dashboard':'job-evidence')]);
    const completedTasks=account.reviewAccounts?learning.tasks.filter(row=>row.finished):learning;
    const evidence=new Map();
    for(const row of completedTasks){
      const best=evidence.get(row.target);
      if(!best||(row.score??-1)>(best.score??-1))evidence.set(row.target,row);
    }
    if(account.reviewAccounts)body.append(element('p','个人证据来自当前已发布任务的完成记录。'));
    if(!rows.length){body.append(element('p','暂无有来源的岗位资料。','table-empty'));return;}
    const pick=element('select');
    pick.setAttribute('aria-label','选择岗位');
    selectOptions(pick,rows.map(row=>[row.id,row.title]));
    const contextual=rows.find(row=>manifest.training_modules.find(module=>module.id===row.module)?.rooms.includes(room));
    if(contextual)pick.value=contextual.id;
    const content=element('div');
    const levels=['基础','进阶','综合'];
    const skills=new Set(rows.flatMap(row=>row.skills.map(item=>item.skill)));
    body.append(element('p','已登记 '+rows.length+' 条岗位资料，涉及 '+skills.size+' 种技能。'));
    if(rows.length)body.append(button('导出岗位能力资料',()=>{
      const titles=new Map(manifest.training_modules.map(module=>[module.id,module.title]));
      downloadCSV('岗位能力资料.csv',[['岗位','岗位分类','资料出处','实训模块','等级','技能','技能分类','知识点','关联实训','个人证据'],
        ...rows.flatMap(row=>row.skills.map(item=>[
          row.title,row.category,row.source,titles.get(row.module),item.level,item.skill,item.category,item.knowledge,
          item.target?deviceName(item.target):'',item.target&&evidence.has(item.target)?'有已完成任务':item.target?'暂无已完成任务':'未关联']))]);
    }));
    const filter=element('input');
    filter.type='search';
    filter.placeholder='搜索岗位、技能或知识点';
    filter.setAttribute('aria-label','搜索岗位及技能');
    const category=element('select');
    category.setAttribute('aria-label','岗位分类');
    selectOptions(category,[['','所有分类'],...[...new Set(rows.map(row=>row.category||'未分类'))].map(value=>[value,value])]);
    const bar=element('div','','action-row');
    bar.append(filter,category,pick);
    body.append(bar,content);
    const render=()=>{
      const job=rows.find(row=>String(row.id)===pick.value);
      content.replaceChildren();
      if(!job)return;
      const detail=card(job.title,content);
      const module=manifest.training_modules.find(item=>item.id===job.module);
      detail.append(element('p',job.summary),element('p',(job.category||'未分类')+' · 来源 '+job.source));
      const linked=job.skills.filter(item=>item.target);
      const completed=linked.filter(item=>evidence.has(item.target)).length;
      if(linked.length){
        const meter=element('progress');
        meter.max=linked.length;meter.value=completed;
        meter.setAttribute('aria-label','岗位关联实训完成证据');
        detail.append(element('p','个人学习证据 '+completed+' / '+linked.length+' · 待补 '+(linked.length-completed)+' 项'),meter);
      }else detail.append(element('p','尚无技能与具体实训实例的对应关系。'));
      if(module)detail.append(button('进入关联实训',()=>{
        $('resource-dialog').close();
        hospital({module:module.id,room:module.rooms[0]});
      }));
      const graph=element('div','','job-graph');
      const term=filter.value.trim().toLowerCase();
      const visible=job.skills.filter(entry=>[job.title,entry.skill,entry.knowledge,entry.level]
        .some(value=>value.toLowerCase().includes(term)));
      graph.append(element('p',job.title+' → 能力阶段 → 技能与知识点','field-note'));
      for(const level of levels){
        const group=card(level,graph);
        for(const item of visible.filter(item=>item.level===level)){
          const node=element('details');
          node.append(element('summary',item.skill+' · '+(item.category||'未分类')),element('p',item.knowledge));
          if(item.target){
            const score=evidence.get(item.target);
            node.append(element('p',score?'已完成关联实训'+(score.score===null?'':' · 最高 '+score.score+' 分'):'暂无关联实训完成证据'));
            const target=placements.get(item.target);
            if(target)node.append(button('查看关联设备',()=>{
              $('resource-dialog').close();
              hospital({room:target.room,target:item.target});
            }));
          }
          group.append(node);
        }
      }
      if(!visible.length)graph.append(element('p','当前岗位没有匹配的技能。','table-empty'));
      content.append(graph);
    };
    function filterJobs(){
      const term=filter.value.trim().toLowerCase();
      const selected=pick.value;
      const matches=rows.filter(job=>(!category.value||(job.category||'未分类')===category.value)&&
        [job.title,job.category||'',...job.skills.flatMap(item=>[item.skill,item.knowledge,item.level,item.category||''])]
          .some(value=>value.toLowerCase().includes(term)));
      selectOptions(pick,matches.map(row=>[row.id,row.title]));
      if(matches.some(row=>String(row.id)===selected))pick.value=selected;
      render();
      if(!matches.length)content.append(element('p','没有匹配的岗位。','table-empty'));
    }
    filter.oninput=filterJobs;
    category.onchange=filterJobs;
    pick.onchange=render;
    render();
  }catch(error){body.append(element('p',displayError(error)));}
};
async function loadResources(){
  $('knowledge-button').hidden=true;
  $('jobs-button').hidden=true;
  $('room-jobs').hidden=true;
  $('room-jobs-window').hidden=true;
  $('room-knowledge').hidden=true;
  $('home-ai-status').textContent='登录后使用本机模型及教学知识库';
  $('jobs-status').textContent='待导入可追溯的岗位资料';
  const expected=account.user?.id;
  if(!expected)return;
  const status=await api('resource-status');
  if(expected!==account.user?.id)return;
  if(account.user.role==='reviewer'){
    $('jobs-status').textContent='请在统一门户的项目成果总览打开岗位图谱与分析。';
    $('home-ai-status').textContent='验收观察模式';
    return;
  }
  $('home-ai-status').textContent=status.documents+' 份资料 · '+(status.model?'正在检查本地模型':'问答待配置模型');
  if(account.reviewAccounts)$('home-ai-status').textContent=status.documents+' 份资料 · 打开教学助手查看当前模型';
  else if(status.model&&!account.demo)api('model-health').then(({state})=>{
    if(expected!==account.user?.id)return;
    const labels={ready:'模型就绪',missing:'本地缺少所选模型',offline:'本地模型服务不可用',disabled:'问答已停用'};
    $('home-ai-status').textContent=status.documents+' 份资料 · '+(labels[state]||'模型状态未知');
  }).catch(()=>{
    if(expected===account.user?.id)$('home-ai-status').textContent='无法读取本地模型状态';
  });
  $('jobs-status').textContent=status.jobs?status.jobs+' 条有来源的岗位资料':'待导入可追溯的岗位资料';
  $('knowledge-button').hidden=!status.documents;
  $('jobs-button').hidden=!status.jobs;
  $('room-jobs').hidden=!status.jobs;
  $('room-jobs-window').hidden=!status.jobs;
  $('room-knowledge').hidden=!status.documents;
}
window.addEventListener('hospital-extension-list',async event=>{
  const userId=account.user?.id;
  if(!userId)return;
  const {room,title}=event.detail;
  const dialog=$('resource-dialog');
  const body=resourceDialog(title+' · 科室软件');
  if(account.reviewAccounts){
    body.append(element('p','本次公网体验开放科室内置设备和实训。独立科室软件需在现场安装并完成登记。'));
    return;
  }
  const list=element('div','正在扫描已登记的软件…','action-row');
  body.append(list);
  try{
    const entries=(await api('extensions')).filter(app=>app.room===room&&app.registered);
    if(userId!==account.user?.id||!dialog.open||!list.isConnected)return;
    list.replaceChildren();
    if(!entries.length)list.append(element('p','本室暂无已登记的软件。'));
    for(const app of entries)list.append(button(app.title,()=>{
      const frame=element('iframe');
      frame.title=app.title;
      frame.setAttribute('sandbox','allow-scripts');
      frame.src=app.entry;
      $('resource-title').textContent=app.title;
      body.replaceChildren(frame);
      dialog.addEventListener('close',()=>frame.remove(),{once:true});
    }));
  }catch(error){
    if(dialog.open&&list.isConnected)list.textContent=displayError(error);
  }
});

try{
  const mode=await fetch('/api/mode').then(r=>r.json());
  platform=mode.platform===true;
  await updateAccount();
  if(account.portal&&!account.user)location.replace(account.portal);
  else if(platform&&!account.user&&!account.setup&&!location.hash)history.replaceState(null,'','#login');
}catch(error){alert(displayError(error));}
await page();
