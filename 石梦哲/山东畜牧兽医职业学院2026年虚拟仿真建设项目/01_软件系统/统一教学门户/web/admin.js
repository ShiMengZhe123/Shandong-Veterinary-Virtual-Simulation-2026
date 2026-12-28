const $ = id => document.getElementById(id);
const roleName = {admin: '管理员', teacher: '教师', student: '学生', reviewer: '综合验收'};
const date = value => value ? new Date(value * 1000).toLocaleString('zh-CN', {hour12:false}) : '—';
const text = value => value == null || value === '' ? '—' : String(value);

export async function mountAdmin(user, api, errorText) {
  if (!$('admin-style')) {
    const style = document.createElement('link');
    style.id = 'admin-style'; style.rel = 'stylesheet'; style.href = '/portal/admin.css';
    document.head.append(style);
  }
  const content = $('admin-content');
  const settings = await api.auth('admin-settings');
  const choices = list => list.map(name => [name, name]);
  const roles = Object.entries(roleName).filter(([key]) => key !== 'reviewer' && (settings.restore || key !== 'admin'));
  $('admin-subtitle').textContent = settings.platform + (settings.demo ? ' · 隔离教学演示' : ' · 正式教学');
  const sections = [
    ['dashboard', '管理工作台'], ['users', '用户管理'], ['policy','角色与权限'], ['classes', '专业与班级'],
    ['teaching', '任务、报告与成绩'], ['resources', '教学资源'], ['terminals','实验终端'],
    ['systems', '专业系统'], ['ai','智能平台'], ['backup','备份与恢复'], ['logs', '日志与系统设置']
  ];
  $('admin-identity').textContent = user.name + ' · 管理员';
  const menu = $('admin-menu');
  menu.replaceChildren(...sections.map(([key, title]) => {
    const item = document.createElement('button');
    item.type = 'button'; item.textContent = title;
    item.setAttribute('aria-current', 'false');
    item.onclick = () => show(key);
    return item;
  }));

  function node(tag, value = '', className = '') {
    const element = document.createElement(tag);
    element.textContent = value;
    if (className) element.className = className;
    return element;
  }
  function action(label, callback, style = '') {
    const button = node('button', label, style);
    button.type = 'button'; button.onclick = async () => {
      button.disabled = true;
      try { await callback(); }
      catch (error) { alert(errorText(error)); }
      finally { button.disabled = false; }
    };
    return button;
  }
  function group(...children) {
    const box = node('div', '', 'admin-actions');
    box.append(...children);
    return box;
  }
  function filter(title, options) {
    const select = node('select');
    select.setAttribute('aria-label', title);
    select.append(new Option(title,''), ...options.map(([key,label]) => new Option(label,key)));
    return select;
  }
  function csv(name, rows) {
    const quote = value => {
      const raw = String(value ?? '');
      return '"' + (/^\s*[=+\-@]/.test(raw) ? "'" : '') + raw.replaceAll('"','""') + '"';
    };
    download(name+'.csv', '\ufeff'+rows.map(row=>row.map(quote).join(',')).join('\r\n'));
  }
  function download(name, data) {
    const link = node('a');
    link.href = URL.createObjectURL(new Blob([data], {type:'text/plain;charset=utf-8'}));
    link.download = name;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href), 1000);
  }
  function inspect(title, body) {
    const dialog = node('dialog','','admin-dialog');
    dialog.append(node('h2',title), body instanceof Node ? body : node('pre',body), action('关闭',()=>dialog.close()));
    dialog.onclose=()=>dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
    return dialog;
  }
  function table(headers, rows) {
    const wrap = node('div', '', 'admin-table-wrap');
    const grid = document.createElement('table');
    const head = document.createElement('thead');
    const headRow = document.createElement('tr');
    headers.forEach(label => headRow.append(node('th', label)));
    head.append(headRow); grid.append(head);
    const body = document.createElement('tbody');
    rows.forEach(values => {
      const row = document.createElement('tr');
      values.forEach(value => {
        const cell = document.createElement('td');
        cell.append(value instanceof Node ? value : node('span', text(value)));
        row.append(cell);
      });
      body.append(row);
    });
    if (!rows.length) {
      const row = document.createElement('tr');
      const cell = node('td', '暂无记录'); cell.colSpan = headers.length;
      row.append(cell); body.append(row);
    }
    grid.append(body); wrap.append(grid); return wrap;
  }
  async function get(route) { return api.auth(route); }
  async function post(route, data) { return api.auth(route, data); }

  function modal(title, fields, submitText, save) {
    const dialog = document.createElement('dialog'); dialog.className = 'admin-dialog';
    const form = document.createElement('form'); form.autocomplete = 'off';
    form.append(node('h2', title));
    fields.forEach(field => {
      const label = node('label', field.label);
      const input = document.createElement(field.options ? 'select' : field.multiline ? 'textarea' : 'input');
      input.name = field.name; input.required = field.required !== false;
      if (field.options) {
        field.options.forEach(([value, name]) => {
          const option = document.createElement('option');
          option.value = value; option.textContent = name; input.append(option);
        });
      } else {
        if(!field.multiline) input.type = field.type || 'text';
        if(field.accept) input.accept = field.accept;
        else input.maxLength = field.maxLength || 100;
        input.autocomplete = input.type === 'password' ? 'new-password' : 'off';
        if (input.type === 'password') input.minLength = 12;
      }
      if (field.value != null) input.value = field.value;
      label.append(input); form.append(label);
    });
    const error = node('p', '', 'admin-error');
    const controls = node('div', '', 'admin-actions');
    const cancel = action('取消', () => dialog.close());
    const submit = node('button', submitText, 'primary'); submit.type = 'submit';
    controls.append(cancel, submit); form.append(error, controls); dialog.append(form);
    dialog.addEventListener('close', () => dialog.remove());
    document.body.append(dialog); dialog.showModal();
    form.onsubmit = async event => {
      event.preventDefault();
      if (submit.disabled) return;
      submit.disabled = cancel.disabled = true; error.textContent = '正在保存…';
      try { await save(Object.fromEntries(new FormData(form))); dialog.close(); await show(current); }
      catch (problem) { error.textContent = errorText(problem); submit.disabled = cancel.disabled = false; }
    };
  }
  function title(key) {
    $('admin-title').textContent = sections.find(([id]) => id === key)?.[1] || '管理工作台';
  }
  let current = 'dashboard';

  const views = {dashboard,users,policy:panel=>users(panel,true),classes,teaching,resources,terminals,systems,ai,backup,logs};
  let version = 0;
  async function show(key) {
    current = key; title(key);
    $('admin-subtitle').textContent=settings.platform+(settings.demo?' · 隔离教学演示':' · 正式教学');
    [...menu.children].forEach((button, index) => button.setAttribute('aria-current', String(sections[index][0] === key)));

    const requestId=++version;
    const panel=node('div','','admin-view');
    content.replaceChildren(panel);
    panel.append(node('p','正在读取数据…','admin-loading'));
    try { await views[key](panel); }
    catch(problem) {
      if(requestId===version) panel.replaceChildren(node('p',errorText(problem),'admin-error'));
    }
  }

  async function dashboard(panel) {
    const data = await get('admin-overview');
    const metrics = [
      ['教师', data.teachers], ['学生', data.students], ['班级', data.classes],
      ['教学任务', data.tasks], ['可用资源', data.resources], ['待补资源', data.missing],
      ['已登录账号', data.sessions], ['待处理提交', data.pending], ['待审核注册', data.registrations]
    ];
    const cards = node('div', '', 'admin-metrics');
    metrics.forEach(([label, value]) => {
      const card = node('article', '', 'admin-metric');
      card.append(node('span', label), node('strong', String(value)));
      cards.append(card);
    });
    const summary = table(['专业', '任务/记录', '已完成', '完成率'], data.summary.map(row => {
      const rate = row.total ? Math.round(row.done * 1000 / row.total) / 10 + '%' : '—';
      return [row.major, row.total, row.done, rate];
    }));
    const heading = node('div', '', 'admin-section-heading');
    heading.append(node('h2', '实时平台统计'), action('刷新统计', () => show('dashboard')));
    const recent = await get('admin-logs');
    panel.replaceChildren(cards, heading, summary,
      node('small','物联网与宠物医学按已发布任务的学生人次统计。制剂按实训记录统计，保存报告计为完成。'),
      group(node('h2','近期操作'), action('查看完整日志',()=>show('logs'))),
      logTable(recent.slice(0,5)));
    $('admin-subtitle').textContent = (data.demo?'隔离教学演示':'正式教学')+' · 教学服务已响应 · '+date(data.time);
  }

  async function users(panel, policy=false) {
    let rows = await get('admin-users');
    const toolbar = node('div', '', 'admin-toolbar');
    const search = document.createElement('input');
    search.type = 'search'; search.placeholder = '按姓名、账号、角色筛选'; search.setAttribute('aria-label', search.placeholder);
    const feedback = node('span', '', 'admin-feedback');
    const importFile = document.createElement('input');
    importFile.type = 'file'; importFile.accept = '.csv,text/csv'; importFile.hidden = true;
    const groups = await get('admin-classes');
    const byMajor = filter('全部专业',choices(settings.majors));
    const byClass = filter('全部班级',groups.map(c=>[c.id,c.class_name]));
    const byRole = filter('全部角色',Object.entries(roleName));
    let visible=[];
    const exportUsers = action('导出账号表',()=>csv('平台账号',[
      ['账号','姓名','角色','状态','班级数'], ...visible.map(row=>[row.username,row.name,roleName[row.role],row.active?'启用':'停用',row.class_count])
    ]));
    importFile.onchange = async () => {
      const file = importFile.files?.[0]; importFile.value = '';
      if (!file) return;
      try {
        if(file.size>1048576) throw Error('文件大小不能超过 1 MiB');
        const lines = (await file.text()).replace(/^\ufeff/, '').split(/\r?\n/).filter(line => line.trim());
        const parse = line => {
          const values = []; let value = ''; let quoted = false;
          for (let index = 0; index < line.length; index++) {
            const char = line[index];
            if (char === '"' && quoted && line[index + 1] === '"') { value += '"'; index++; }
            else if (char === '"') quoted = !quoted;
            else if (char === ',' && !quoted) { values.push(value); value = ''; }
            else value += char;
          }
          if(quoted) throw Error('请检查引号及换行');
          values.push(value); return values;
        };
        const header = parse(lines.shift()).map(value => value.trim());
        ['username', 'name', 'role', 'password'].forEach(field => {
          if (!header.includes(field)) throw Error('CSV 表头必须包含 username、name、role、password。');
        });
        const rowsToImport = lines.map(line => {
          const fields=parse(line);
          return Object.fromEntries(header.map((name,index)=>[name,fields[index]||'']));
        });
        await post('admin-import', {rows: rowsToImport});
        feedback.textContent = '批量导入已完成。';
        rows = await get('admin-users'); render();
      } catch (problem) { feedback.textContent = errorText(problem); }
    };
    const add = action('新增账号', () => modal('创建平台账号', [
      {name: 'role', label: '角色', options: roles},
      {name: 'username', label: '登录账号', maxLength: 40},
      {name: 'name', label: '姓名', maxLength: 50},
      {name: 'password', label: '初始密码（至少 12 位）', type: 'password', maxLength: 128}
    ], '创建账号', value => post('users', value)));
    toolbar.append(search,byMajor,byClass,byRole);
    if(!policy) toolbar.append(exportUsers, action('批量导入账号', () => importFile.click()), importFile, add, feedback);
    const grid = node('div');
    function render() {
      const query = search.value.trim().toLowerCase();
      visible=rows.filter(row=>{
        if(byRole.value && byRole.value!==row.role) return false;
        if(byClass.value && !row.classes.includes(Number(byClass.value))) return false;
        if(byMajor.value && !groups.some(c=>c.major===byMajor.value && row.classes.includes(c.id))) return false;
        return [row.name,row.username,roleName[row.role]].join(' ').toLowerCase().includes(query);
      });
      grid.replaceChildren(table(['姓名 / 账号', '角色', '状态', '班级数', '权限限制', '操作'], visible.map(row => {
        const controls = node('div', '', 'admin-actions');
        if(row.protected) controls.append(node('small','预置身份受保护'));
        else if(row.role==='admin' && !settings.restore && row.id!==user.id) controls.append(node('small','主管理员维护'));
        else if(policy && row.role!=='admin') {
          const fields=Object.entries(settings.rights).map(([name,label])=>({
            name,label,options:[['allow','按角色授权'],['deny','禁止']],value:row.locked.includes(name)?'deny':'allow'
          }));
          controls.append(action('配置权限',()=>modal(row.name+' · 设置访问范围',fields,'保存并注销会话',value=>
            post('admin-policy',{id:row.id,locked:Object.keys(value).filter(key=>value[key]==='deny')}))));
        } else if(!policy) {
          controls.append(action('修改姓名', () => modal('修改姓名',
            [{name: 'name', label: '姓名', value: row.name, maxLength: 50}],
            '保存修改', value => post('user-profile', {id: row.id, ...value}))));
          if(row.id!==user.id) controls.append(action('重置密码', () => modal('重置账号密码',
            [{name: 'password', label: '新密码（至少 12 位）', type: 'password', maxLength: 128}],
            '确认重置', value => post('user-password-reset', {id: row.id, ...value}))));
          if (row.id !== user.id) {
            controls.append(action('调整角色', () => modal('调整角色', [
              {name: 'role', label: '角色', value: row.role, options: roles}
            ], '保存角色', value => post('user-status', {id: row.id, role: value.role, active: row.active}))));
            controls.append(action(row.active ? '停用' : '启用', async () => {
              if(row.active && !confirm('停用 '+row.username+' 并结束登录？')) return;
              await post('user-status',{id:row.id,role:row.role,active:Number(!row.active)});
              await show(current);
            }));
            if(row.online && row.role!=='admin') controls.append(action('注销会话',async()=>{
              if(!confirm('结束该用户的所有会话？')) return;
              await post('admin-revoke',{id:row.id});
              await show(current);
            }));
          }
        }
        const restrictions = row.locked?.length ? row.locked.map(k=>settings.rights[k]).join('、') : '无';
        return [row.name + ' · ' + row.username, roleName[row.role] || row.role,
          row.active ? (row.online?'已登录':'已启用') : '已停用', row.class_count, restrictions, controls];
      })));
    }
    for(const field of [search,byMajor,byClass,byRole])field.oninput=render;
    render();
    panel.replaceChildren(toolbar,node('small',policy?'限制按账号生效。保存后该账号需重新登录，角色权限为授权上限。':'导入文件为 UTF-8 CSV，表头 username,name,role,password，单批最多 100 行。'),grid);
  }

  async function classes(panel) {
    const [rows, accounts] = await Promise.all([get('admin-classes'),get('admin-users')]);
    const teachers=accounts.filter(a=>a.role==='teacher' && a.active);
    const students=accounts.filter(a=>a.role==='student');
    const edit=(row={})=>modal(row.id?'调整班级及教师':'创建专业班级',[
      {name:'major',label:'专业',options:choices(settings.majors),value:row.major},
      {name:'grade',label:'年级',value:row.grade || '2026级'},
      {name:'teacher_id',label:'任课教师',options:teachers.map(t=>[t.id,t.name+' · '+t.username]),value:row.teacher_id},
      {name:'course',label:'课程名称',value:row.course_name},
      {name:'class_name',label:'班级名称',value:row.class_name}
    ],row.id?'保存班级':'创建班级',value=>post('admin-class',{...value,teacher_id:Number(value.teacher_id),class_id:row.id}));
    function members(row,add) {
      const options=students.filter(s=>add?s.active&&!s.classes.includes(row.id):s.classes.includes(row.id))
        .map(s=>[add?s.username:s.id,s.name+' · '+s.username]);
      if(!options.length) return inspect(row.class_name,add?'没有可加入的学生':'该班级暂无学生');
      modal(row.class_name,[{name:'student',label:'选择学生',options}],add?'确认加入':'确认移出',v=>
        add?post('enroll',{class_id:row.id,username:v.student}):post('unenroll',{class_id:row.id,student_id:Number(v.student)}));
    }
    const search=node('input');
    search.type='search'; search.placeholder='专业、教师、课程或班级';
    const grid=node('div');
    function render(){
      const visible=rows.filter(row=>[row.major,row.teacher_name,row.course_name,row.class_name].join(' ').includes(search.value.trim()));
      grid.replaceChildren(table(['专业','课程','班级','年级','教师','学生','任务','操作'],visible.map(row=>{
        const controls=group(action('编辑班级',()=>edit(row)),action('加入学生',()=>members(row,true)),
          action('移出学生',()=>members(row,false)),action('删除空班级',async()=>{
            if(!confirm('确认删除空班级「'+row.class_name+'」？')) return;
            await post('class-delete',{class_id:row.id,confirm:true});
            await show('classes');
          }));
        return [row.major,row.course_name,row.class_name,row.grade,row.teacher_name,row.students,row.tasks,controls];
      })));
    }
    search.oninput=render; render();
    panel.replaceChildren(group(search,action('新增专业班级',()=>edit(),'primary')),grid);
  }

  async function teaching(panel) {
    const [reports, tasks] = await Promise.all([get('admin-reports'),api.iot('tasks')]);
    const hospital=reports.hospital;
    const rows=tasks.flatMap(t=>t.submissions.map(s=>[t.class_name,s.student_name,t.title,s.grade,s.feedback,
      group(action('实验结果',()=>inspect(t.title,JSON.stringify(s.result,null,2))),
        action('评分与反馈',()=>modal(t.title,[
          {name:'grade',label:'分数（0 至 100）',type:'number',value:s.grade},
          {name:'feedback',label:'评价',multiline:true,value:s.feedback,maxLength:600}
        ],'保存评价',v=>api.iot('feedback',{id:t.id,student_id:s.student_id,grade:Number(v.grade),feedback:v.feedback}))))]));
    const head=['班级','学生','实验','分数','评价'];
    const pharma=reports.pharma.map(r=>[r.student,r.title,r.mode,r.progress+'/'+r.total,r.finished?r.score:'进行中',
      action('评分明细',()=>inspect(r.title,r.evaluation?.dimensions?.map(d=>d.label+' · '+d.earned+'/'+d.weight+' 分').join('\n')||'尚无评价'))]);
    const grades=hospital.grades.map(r=>[r.class_name,r.name,r.title,r.score,date(r.finished)]);
    const search=node('input'); search.type='search'; search.placeholder='班级、学生或实验名称';
    const results=node('div','','admin-view');
    const filterRows=list=>list.filter(row=>row.filter(v=>!(v instanceof Node)).join(' ').includes(search.value.trim()));
    const report=(title,labels,values)=>{
      const visible=filterRows(values);
      const columns=labels.at(-1)==='操作'?labels.length-1:labels.length;
      const exportRows=()=>csv(title,[labels,...visible].map(row=>row.slice(0,columns)));
      return [group(node('h2',title),action('导出'+title,exportRows)),table(labels,visible)];
    };
    function render(){
      results.replaceChildren(...report('物联网任务',['班级','任务','系统','已提交'],tasks.map(t=>[t.class_name,t.title,t.system_name,t.submissions.length])),
        ...report('物联网成绩',[...head,'操作'],rows),
        ...report('自主实验报告',['实验','时间','学生','操作'],reports.practice.map(r=>[r.lab,r.created,r.name,action('查看报告',()=>inspect(r.lab,r.result))])),
        ...report('制剂实训',['学生','模块','模式','进度','分数','操作'],pharma),
        ...report('医院任务',['班级','任务','完成','人数'],hospital.assignments.map(a=>[a.class_name,a.title,a.completed,a.roster])),
        ...report('医院成绩',['班级','学生','任务','成绩','时间'],grades),
        ...report('医院学习记录',['学生','内容','时长（秒）','时间'],hospital.activities.map(r=>[r.name,r.target,r.seconds,date(r.recorded)])));
    }
    search.oninput=render; render();
    panel.replaceChildren(group(search,action('物联网任务管理',()=>location.hash='#tasks'),
      action('制剂考核管理',()=>location.assign('/pharma/')),
      action('医院教学管理',()=>location.assign('/portal/enter-hospital?view=teaching'))),results);
  }

  async function resources(panel) {
    const rows=await get('admin-resources');
    const major=filter('全部专业',choices(settings.majors));
    const category=filter('全部分类',choices(settings.categories));
    const search=node('input'); search.type='search'; search.placeholder='课程、实验编号或名称';
    const grid=node('div');
    function edit(row={},attach=false){
      const fields=[
        {name:'title',label:'资源名称',value:row.title,maxLength:180},
        {name:'major',label:'专业',value:row.major,options:choices(row.url?[row.major]:settings.majors)},
        {name:'category',label:'资源分类',value:row.category,options:choices(settings.categories)},
        {name:'course',label:'关联课程',value:row.course},
        {name:'lab',label:'关联实验',value:row.lab,maxLength:180},
        {name:'published',label:'发布状态',options:[[0,'草稿'],[1,'发布']],value:row.published}
      ];
      if(attach){
        fields.push({name:'file',label:'教学附件（最大 32 MiB）',type:'file',accept:'.mp4,.webm,.glb,.pdf,.json,.txt,.md'});
        return modal('上传教学附件',fields,'保存附件',async values=>{
          const file=values.file;
          if(!file.size||file.size>32*1024*1024)throw Error('请上传非空文件，最大 32 MiB');
          const encoded=await new Promise((resolve,reject)=>{
            const reader=new FileReader();
            reader.onerror=()=>reject(Error('文件读取失败'));
            reader.onload=()=>resolve(reader.result.split(',')[1]);
            reader.readAsDataURL(file);
          });
          await post('admin-attachment',{...values,published:Number(values.published),suffix:file.name.slice(file.name.lastIndexOf('.')).toLowerCase(),file:encoded});
        });
      }
      if(!row.url) fields.push({name:'content',label:'正文或示例源码',multiline:true,value:row.content,maxLength:20000});
      modal(row.id?'编辑教学资源':'新增文字资源',fields,'保存资源',v=>post('admin-resource',{...v,id:row.id,published:Number(v.published)}));
    }
    async function preview(row){
      if(!row.url) return inspect(row.title,row.content);
      if(row.url.endsWith('.pdf')) {
        const link=node('a','打开 PDF 课件');
        link.href=row.url; link.target='_blank'; link.rel='noopener';
        return inspect(row.title,link);
      }
      if(row.url.endsWith('.webm') || row.url.endsWith('.mp4') || row.url.startsWith('/portal/source/') && row.category==='演示视频'){
        const video=node('video'); video.controls=true; video.src=row.url; video.preload='metadata';
        video.onerror=()=>video.replaceWith(node('p','当前视频无法播放'));
        return inspect(row.title,video);
      }
      if(row.url.endsWith('.glb')){
        const {showModel}=await import('./model-view.js');
        const host=node('div','正在加载模型…','admin-model');
        const dialog=inspect(row.title,host);
        try{
          const dispose=await showModel(host,row.url);
          if(dialog.open) dialog.addEventListener('close',dispose,{once:true});
          else dispose();
        }catch(error){host.textContent='模型加载失败，'+errorText(error);}
        return;
      }
      if(row.url.endsWith('android-apk')) return location.hash='#code?language=Android';
      const response=await fetch(row.url);
      if(!response.ok) throw Error('资源加载失败 '+response.status);
      inspect(row.title,await response.text());
    }
    function render(){
      const visible=rows.filter(r=>(!major.value||r.major===major.value)&&(!category.value||r.category===category.value)
        && [r.course,r.lab,r.title].join(' ').toLowerCase().includes(search.value.trim().toLowerCase()));
      grid.replaceChildren(node('h2',visible.length+' 项资源'),table(['专业','分类','课程 / 实验','名称','状态','操作'],visible.map(r=>{
        const controls=group(action('编辑',()=>edit(r)));
        if(r.available){
          controls.append(action(r.published?'停用':'发布',async()=>{
            if(r.published&&!confirm('确认停用「'+r.title+'」？')) return;
            await post('admin-resource',{...r,published:Number(!r.published)});
            r.published=Number(!r.published); render();
          }),action('预览',()=>preview(r)));
          if(r.url){
            const link=node('a','下载'); link.href=r.url; link.download=''; controls.append(link);
          }else controls.append(action('下载',()=>download(r.title+'.txt',r.content)));
        }
        return [r.major,r.category,r.course+' / '+r.lab,r.title,r.available?(r.published?'已发布':'未发布'):'文件缺失',controls];
      })));
    }
    for(const field of [search,major,category])field.oninput=render;
    const controls=group(search,major,category,action('新增资源',()=>edit(),'primary'));
    if(settings.attachments)controls.append(action('上传教学附件',()=>edit({},true)));
    else controls.append(node('small','文件上传限本机管理后台'));
    controls.append(action('物联网实验指导',()=>location.hash='#tasks?tool=resource'));
    render(); panel.replaceChildren(controls,grid);
  }

  async function terminals(panel) {
    const [clients,groups]=await Promise.all([get('admin-terminals'),get('admin-classes')]);
    function edit(row={}){
      const options=groups.filter(g=>!row.id||g.id===row.class_id).map(g=>[g.id,g.major+' · '+g.class_name]);
      modal(row.id?'编辑终端':'登记终端',[
        {name:'class_id',label:'所属专业及班级',options,value:row.class_id},
        {name:'label',label:'终端名称',value:row.label},
        {name:'address',label:'电脑 IP 地址',value:row.address}
      ],'保存终端',v=>api.iot('classroom-clients',{...v,id:row.id,class_id:Number(v.class_id)}));
    }
    panel.replaceChildren(group(action('新增终端',()=>edit(),'primary'),action('刷新检测',()=>show('terminals'))),
      node('small','直连学生端每 30 秒回报一次，90 秒内有心跳才显示在线。公网代理无法核验电脑地址。'),
      table(['终端','所属专业','班级','绑定地址','状态','学生','最近心跳','操作'],clients.map(r=>[
        r.label,groups.find(g=>g.id===r.class_id)?.major,r.class_name,r.address,
        r.online?'在线':r.seen?'心跳超时':'未检测',r.student,date(r.seen),
        group(action('编辑',()=>edit(r)),action('删除',async()=>{
          if(!confirm('删除终端「'+r.label+'」的登记？'))return;
          await api.iot('classroom-clients',{class_id:r.class_id,id:r.id,remove:true});
          await show('terminals');
        }))
      ])));
  }
  async function systems(panel) {
    const checks = [
      ['统一门户', () => get('admin-overview')],
      ['物联网实验目录', () => api.iot('catalog')],
      ['药物制剂课程', () => api.request('/api/pharma/course')],
      ['医院模型清单', () => api.request('/asset_manifest.json')],
      ['本地 AI 服务', () => get('admin-ai')]
    ];
    const results = await Promise.all(checks.map(async ([name, check]) => {
      try {
        const value = await check();
        return [name, name === '本地 AI 服务' ? modelState(value.state) : '接口可响应'];
      } catch (problem) { return [name, '当前不可用：' + errorText(problem)]; }
    }));
    const links = [
      ['物联网虚拟仿真实验平台', '#topology'], ['物联网基础实验系统', '#lab'],
      ['物联网应用开发教学实验系统', '#code'], ['RFID物联网实验教学系统', '#rfid'],
      ['药物制剂七大实训模块', '/pharma/'], ['宠物医院十一科室', '/portal/enter-hospital?view=training'],
      ['犬猫解剖系统', '/portal/enter-hospital?view=anatomy-hub'],
      ['Android 物联网实训','#code?language=Android'], ['移动示教', '/portal/teach-media'], ['智能体工作室', '/portal/studio?subject=iot']
    ];
    const list = node('div', '', 'admin-system-links');
    links.forEach(([label, href]) => {
      const link = document.createElement('a'); link.href = href; link.textContent = label; list.append(link);
    });
    panel.replaceChildren(node('h2', '服务探测'), table(['系统 / 服务', '结果'], results),
      node('h2', '已接入专业系统入口'), list,
      node('p', '服务探测只表示接口可响应，实体硬件、专业审校和学校正式接口仍按现场条件单独验收。'));
  }


  function modelState(state){
    return ({ready:'运行正常',offline:'服务离线',missing:'缺少所选模型',disabled:'服务未启用'})[state]||'暂不可用';
  }
  async function ai(panel) {
    const [info,usage]=await Promise.all([get('admin-ai'), get('model-usage')]);
    const controls=group(node('h2','本地模型 · '+modelState(info.state)),action('重新检测',()=>show('ai')));
    if(info.models.length)controls.append(action('选择教学模型',()=>modal('本机已安装模型',[
      {name:'model',label:'教学问答使用的模型',options:choices(info.models),value:info.current}
    ],'确认选择',v=>post('admin-model',v))));
    const links=node('div','','admin-system-links');
    for(const [key,name] of [['iot','物联网'],['pharma','药物制剂'],['veterinary','宠物医学']]){
      const link=node('a',name+'智能体工作室');
      link.href='/portal/studio?subject='+key;links.append(link);
    }
    panel.replaceChildren(controls,table(['已安装模型','教学授权'],info.models.map(m=>[m,info.current===m?'当前默认模型':'可选择'])),
      node('h2','智能体、知识库与工作流'),links,node('h2','模型调用记录'),
      table(['模型','业务','调用次数','输入词元','输出词元','耗时（毫秒）'],usage.map(r=>[r.model,({assistant:'教学问答',workflow:'工作流',chat:'知识问答'})[r.route]||r.route,r.calls,r.prompt_tokens,r.output_tokens,r.elapsed_ms])),
      node('h2','服务异常'),logTable((await get('admin-logs')).filter(r=>r.action.includes('异常'))));
  }
  async function backup(panel){
    const backup=await get('admin-backup');
    const create=action('创建备份',async()=>{
      if(!confirm('创建统一教学库备份并检查完整性？'))return;
      await post('admin-backup',{});
      await show('backup');
    },'primary');
    function restore(file){
      if(!confirm('将覆盖统一教学库并注销全部会话，继续恢复？'))return;
      modal('再次确认恢复',[{name:'confirmation',label:'请输入「确认恢复 '+file+'」'}],'执行恢复',async v=>{
        await post('admin-restore',{file,...v});
        location.reload();
      });
    }
    panel.replaceChildren(group(create,action('刷新列表',()=>show('backup'))),
      node('p','备份范围为统一教学库，包含账号、班级、物联网教学数据、管理附件与权限配置。独立业务库及外部资源需单独备份。'),
      node('small',backup.restore?'恢复前将自动创建当前数据库备份。':'仅正式环境的主管理员可恢复。'),
      table(['已校验备份','操作'],backup.files.map(file=>[file,backup.restore?action('恢复',()=>restore(file)):'只读'])));
  }
  function logTable(rows){
    return table(['时间','操作人','操作','目标','详情'],rows.map(r=>[date(r.recorded),r.username||'系统',r.action,r.target,r.detail]));
  }
  async function logs(panel) {
    const rows=await get('admin-logs');
    const search=node('input'); search.type='search'; search.placeholder='账号、操作、异常或目标';
    const grid=node('div');
    search.oninput=()=>grid.replaceChildren(logTable(rows.filter(r=>[r.username,r.action,r.target,r.detail].join(' ').includes(search.value.trim()))));
    search.oninput();
    panel.replaceChildren(group(search,action('平台设置',()=>modal('平台基础信息',[
      {name:'platform',label:'平台名称',value:settings.platform,maxLength:60}
    ],'保存设置',async v=>{
      await post('admin-settings',v);
      settings.platform=v.platform;
      document.title=v.platform;
    })), action('刷新日志',()=>show('logs'))),node('small','最近 500 条记录。账号会话可在用户管理中单独注销。'),grid);
  }
  await show('dashboard');
}
