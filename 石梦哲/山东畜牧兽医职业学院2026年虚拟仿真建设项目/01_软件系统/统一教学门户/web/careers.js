import {displayError} from '/display-names.js';

const $=id=>document.getElementById(id);
let groups,pharmaKnowledge;
const text=(tag,value)=>Object.assign(document.createElement(tag),{textContent:value});
const levels=['待学习','了解','可按提示完成','可独立完成仿真任务'];
const group=()=>groups?.[$('subjects').value];
function detail(node,related){
  $('selected').textContent=node.label;
  $('detail').textContent=node.description;
  $('relations').replaceChildren(...related.map(value=>text('li',value)));
  if(group()===groups.pharma&&node.path){
     const link=text('a','查看课程图谱与先修知识');
     link.href='/portal/?module='+node.path.slice(-3)+'#courses';
     $('relations').append(link);
  }
  if(node.basis)$('relations').append(text('li',node.basis));
  $('career-source').hidden=false;$('career-source').href=group().url;
  $('career-source').textContent=group().source;
  $('course').hidden=!node.path;if(node.path)$('course').href=node.path;
}
function render(){
  const g=group(),term=$('query').value.trim();
  if(!g)return;
  const matches=g.skills.filter(item=>[g.job,item.label,item.knowledge,item.course].some(label=>label.includes(term)));
  const root=text('button',g.job);
  root.onclick=()=>detail({label:g.job,description:'公开标准提供职业方向。技能等级为本项目教学自评等级。'},
    g.skills.map(item=>'岗位要求 → '+item.label));
  const rows=matches.map(item=>{
    const branch=text('div','');
    branch.className='career-branch';
    const skillButton=text('button',item.label),knowledge=text('button',item.knowledge),course=text('button',item.course);
    skillButton.onclick=()=>detail({label:item.label,description:'课程对齐的目标等级为 '+levels[item.target],path:item.path,basis:item.relationSource+' · '+item.metadata.review},
      ['依赖知识 → '+item.knowledge,'实训验证 → '+item.course]);
    knowledge.onclick=()=>detail({label:item.knowledge,description:'先掌握相应知识，再进入仿真资源验证。',path:item.path,basis:item.relationSource+' · '+item.metadata.review},
      ['支撑技能 → '+item.label,'关联课程 → '+item.course]);
    course.onclick=()=>detail({label:item.course,description:'课程用于仿真练习及能力自评。',path:item.path,basis:item.relationSource+' · '+item.metadata.review},
      ['培养技能 → '+item.label,'关联知识 → '+item.knowledge]);
    branch.append(skillButton,text('span','依赖 →'),knowledge,text('span','实训 →'),course);
    return branch;
  });
  $('career-graph').replaceChildren(root,...rows);
  $('status').textContent=matches.length?'':'没有匹配的岗位或技能';
}
function refresh(){
  $('market').hidden=$('subjects').value!=='pharma';
  const g=group();
  if(!g)return;
  $('job').replaceChildren(new Option(g.job,$('subjects').value));
  $('ratings').replaceChildren(...g.skills.map(item=>{
    const label=text('label',item.label+' ');
    const select=document.createElement('select');select.dataset.skill=item.id;
    select.append(...levels.map((name,index)=>new Option(name,index)));
    label.append(select);return label;
  }));
  $('report').replaceChildren();$('summary').textContent='';
  $('selected').textContent='节点说明';$('detail').textContent='';$('relations').replaceChildren();
  $('career-source').hidden=true;$('course').hidden=true;
  render();
  if(!$('market').hidden)marketReport();
}
$('analyze').onclick=()=>{
  if(!group())return;
  const ratings=Object.fromEntries([...$('ratings').querySelectorAll('select')].map(node=>[node.dataset.skill,Number(node.value)]));
  const needed=group().skills.map(item=>({...item,gap:Math.max(0,item.target-ratings[item.id])})).sort((a,b)=>b.gap-a.gap);
  $('summary').textContent=needed.filter(item=>item.gap).length+' 项技能低于项目教学目标 · 学生自评';
  $('report').replaceChildren(...needed.map(item=>{
    const li=text('li',item.label+' · 差距 '+item.gap+' 级 ');
    const link=text('a',item.course);link.href=item.path;li.append(link);return li;
  }));
};
$('subjects').onchange=refresh;$('query').oninput=render;
$('scale').oninput=event=>{$('career-graph').style.zoom=event.target.value+'%';};
async function load(){
  const response=await fetch('/portal/graph-data.json');
  if(!response.ok)throw new Error('岗位图谱资料暂不可用');
  const graph=await response.json();
  groups=graph.careers;
  pharmaKnowledge=graph.curriculum.pharma;
  const context=new URLSearchParams(location.search);
  const subject=context.get('subject');
  if(typeof subject==='string'&&Object.hasOwn(groups,subject))$('subjects').value=subject;
  refresh();
  const module=context.get('module');
  if(subject==='pharma'&&/^m0[1-7]$/.test(module||'')){
    const item=group().skills.find(skill=>skill.path==='/pharma/#'+module);
    if(item)$('career-graph').querySelectorAll('.career-branch')[group().skills.indexOf(item)]?.firstElementChild.click();
  }
}

// Imported, licensed samples stay in this tab. Users retain the source file for updates.
const marketRows=new Map();
const terms={
 m01:['安瓿','洗瓶','清洗','清场'],m02:['配液','过滤','定容'],m03:['灌封','拉丝','试封'],
 m04:['灭菌','检漏','联锁'],m05:['口服液','灌装','轧盖','抽检'],m06:['冻干','冷冻干燥','真空'],
 m07:['提取','浓缩','蒸发']
};
const fields=['来源','编号','月份','岗位','地域','企业规模','月薪元','能力级别','岗位描述','技能','能力'];
function parseCsv(raw){
 const rows=[];
 let row=[],quoted=false,token='';
 for(let i=0;i<raw.length;i++){
   const c=raw[i];
   if(c==='"'){
     if(quoted&&raw[i+1]==='"'){token+='"';i++;}
     else quoted=!quoted;
   }else if(!quoted&&(c===','||c==='\n')){
     row.push(token.trim());token='';
     if(c==='\n'){if(row.some(Boolean))rows.push(row);row=[];}
   }else token+=c;
 }
 if(quoted)throw Error('引号未闭合');
 if(token||row.length){row.push(token.trim());rows.push(row);}
 const keys=rows.shift();
 if(!keys||!fields.slice(0,4).every(k=>keys.includes(k))||new Set(keys).size!==keys.length)throw Error('请按模板填写表头');
 return rows.map((values,index)=>{
   if(values.length!==keys.length)throw Error('第 '+(index+2)+' 行列数不符');
   return Object.fromEntries(keys.map((k,i)=>[k,values[i]]));
 });
}
const tokens=value=>(value||'').split(/[|、，,；;]/).map(s=>s.trim()).filter(Boolean);
function normalize(row,index){
 const missing=msg=>{throw Error('第 '+(index+2)+' 行'+msg);};
 if(!row.来源||!row.编号||!row.岗位||!/^\d{4}-(0[1-9]|1[0-2])$/.test(row.月份))missing('缺少来源、编号、岗位或有效月份');
 const salary=row.月薪元?Number(row.月薪元):null;
 if(row.月薪元&&(!Number.isFinite(salary)||salary<=0))missing('月薪须为正数或留空');
 if(row.能力级别&&!['初级','中级','高级'].includes(row.能力级别))missing('级别限初级、中级、高级或留空');
 const description=row.岗位描述||'';
 const skills=new Set(tokens(row.技能));
 for(const keyword of new Set(Object.values(terms).flat().concat(['GMP','验证','偏差管理','数据分析','自动化']))){
    if(description.toUpperCase().includes(keyword))skills.add(keyword);
 }
 const abilities=new Set(tokens(row.能力));
 for(const phrase of description.split(/[。；;，,\n]/)){
   if(/负责|能够|掌握|熟悉|具备|独立|精通|熟练/.test(phrase))abilities.add(phrase.trim());
 }
 if(!skills.size&&!abilities.size)missing('没有可识别的技能或能力，请手工补充');
 return {source:row.来源,id:row.编号,month:row.月份,title:row.岗位,region:row.地域||'未提供',
    scale:row.企业规模||'未提供',level:row.能力级别||'未核定',salary,skills:[...skills],abilities:[...abilities]};
}
function groupsOf(rows,key){
 const map=new Map();
 for(const row of rows){
   if(!map.has(row[key]))map.set(row[key],[]);
   map.get(row[key]).push(row);
 }
 return map;
}
const mean=values=>values.reduce((a,b)=>a+b,0)/values.length;
const salaries=items=>items.map(r=>r.salary).filter(v=>v!==null);
function distribution(rows,key){
 return [...groupsOf(rows,key)].map(([name,items])=>{
    const values=salaries(items);
    return name+' '+items.length+' 条'+(values.length?'，均薪 '+Math.round(mean(values))+' 元（有薪资 '+values.length+' 条）':'，未提供薪资');
 }).join(' / ');
}
function correlation(rows,skill){
 const paid=rows.filter(r=>r.salary!==null);
 const withSkill=paid.filter(r=>r.skills.includes(skill));
 const n=paid.length,p=withSkill.length/n;
 if(n<3||!p||p===1)return '样本不足';
 const avg=mean(salaries(paid));
 const sd=Math.sqrt(mean(salaries(paid).map(x=>(x-avg)**2)));
 if(!sd)return '薪资无差异';
 return 'r = '+((mean(salaries(withSkill))-avg)*Math.sqrt(p/(1-p))/sd).toFixed(2)+'，n = '+n;
}
function projectDemand(months){
 const tail=months.slice(-6);
 const index=month=>{
   const [year,number]=month.split('-').map(Number);
   return year*12+number-1;
 };
 if(tail.length<3||tail.some(([month],i)=>index(month)!==index(tail[0][0])+i)){
   return '需至少三个连续月份的样本才能估算下期需求。';
 }
 const counts=tail.map(([,items])=>items.length);
 const total=counts.reduce((a,b)=>a+b,0);
 const center=(counts.length-1)/2;
 const slope=counts.reduce((sum,count,i)=>sum+(i-center)*count,0)/
   counts.reduce((sum,_,i)=>sum+(i-center)**2,0);
 const next=index(tail.at(-1)[0])+1;
 const estimate=Math.max(0,Math.round(total/counts.length+slope*(counts.length-center)));
 return Math.floor(next/12)+' 年 '+(next%12+1)+' 月约 '+estimate+' 条。按最近 '+counts.length+
    ' 个月的导入条数线性外推，仅反映样本趋势。';
}
function marketReport(){
 const output=$('market-report');
 output.replaceChildren();
 $('market-export').disabled=true;
 const rows=[...marketRows.values()].filter(r=>r.title.includes($('market-filter').value.trim()));
 if(!rows.length){output.textContent=marketRows.size?'无匹配岗位':'尚未导入授权样本';return;}
 const add=(title,body)=>output.append(text('h3',title),text('p',body));
 const months=[...groupsOf(rows,'month')].sort(([a],[b])=>a.localeCompare(b));
 const last=months.at(-1)[1],prior=months.slice(0,-1).flatMap(([,items])=>items);
 const trends=months.map(([date,items],i)=>{
   const previous=i&&months[i-1][1].length;
   return date+' '+items.length+' 条'+(previous?'（较上期 '+((items.length/previous-1)*100).toFixed(1)+'%）':'');
 });
 add('行业岗位需求 · '+rows.length+' 条样本',trends.join(' → '));
 add('下月样本趋势估算',projectDemand(months));
 for(const [key,name] of [['source','来源'],['title','岗位'],['region','地区与薪资'],['scale','企业规模']])add(name,distribution(rows,key));
 const skills=[...new Set(rows.flatMap(r=>r.skills))].map(name=>{
    const count=rows.filter(r=>r.skills.includes(name)).length;
    return {name,count};
 }).sort((a,b)=>b.count-a.count);
 const links=group().skills;
 const matches=name=>links.filter(s=>terms[s.path.slice(-3)]?.some(word=>name.includes(word))||s.knowledge.includes(name)||s.label.includes(name));
 const unmapped=skills.filter(s=>!matches(s.name).length);
 const total=skills.reduce((n,s)=>n+s.count,0);
 const gap=unmapped.reduce((n,s)=>n+s.count,0);
 add('专业与市场岗位匹配度',total?'课程关键词覆盖 '+(total-gap)+' / '+total+' 次技能需求（'+((1-gap/total)*100).toFixed(1)+'%），需教师核定实际深度。':'缺少技能标注。');
 const list=text('ol','');
 for(const {name,count} of skills){
   const fresh=prior.length&&!prior.some(r=>r.skills.includes(name))&&last.some(r=>r.skills.includes(name));
   const timeline=months.map(([date,items])=>date+' '+items.filter(r=>r.skills.includes(name)).length).join(' → ');
   const li=text('li',name+' · '+count+' 条（'+(count/rows.length*100).toFixed(1)+'%）'+(fresh?' · 本期首次观察':'')+' · '+timeline+' · 技能与月薪 '+correlation(rows,name)+' ');
   for(const item of matches(name)){
      const module=item.path.slice(-3);
      const link=text('a',item.knowledge+' → '+item.course);
      link.href=item.path;
      const knowledge=text('a','先修知识与学习路径');
      knowledge.href='/portal/?module='+module+'#courses';
      li.append(link,' · ',knowledge,' ');
   }
   list.append(li);
 }
 output.append(list);
 add('人才培养与市场技能缺口',unmapped.length?'优先复核并补充课程案例与考核任务：'+unmapped.map(s=>s.name+'（'+s.count+' 次）').join('、'):'请逐项核对已关联课程的实训深度及考核证据。');
 for(const [job,records] of groupsOf(rows,'title')){
    const path=['初级','中级','高级','未核定'].map(level=>{
      const levelRows=records.filter(r=>r.level===level);
      if(!levelRows.length)return '';
      return level+' · '+[...new Set(levelRows.flatMap(r=>[...r.abilities,...r.skills]))].join('、');
    }).filter(Boolean);
    add(job+' · 能力发展路径',path.join(' → '));
    const details=document.createElement('details');
    details.append(text('summary',job+' · 对照技能、知识点与样本来源'));
    for(const [level,items] of groupsOf(records,'level')){
      const needs=new Set(items.flatMap(r=>r.skills));
      const modules=new Set();
      for(const name of needs){
        for(const item of matches(name))modules.add(item.path.slice(-3));
      }
      const span=text('p',level+' · '+[...needs].join('、'));
      details.append(span);
      for(const module of modules){
        const route=text('a',pharmaKnowledge[module].join(' → ')+' → 进入实训');
        route.href='/pharma/#'+module;
        details.append(route,document.createElement('br'));
      }
      details.append(text('p','样本来源 · '+items.map(row=>row.source+' / '+row.month+' / '+row.id).join('、')));
    }
    output.append(details);
 }
 $('market-export').disabled=false;
}
$('market-export').onclick=()=>{
 const lines=['药物制剂岗位调研','岗位筛选 · '+($('market-filter').value.trim()||'全部'),
   '统计范围为本窗口导入的授权样本。薪资单位为元/月，相关性不能说明因果关系。'];
 for(const section of $('market-report').children){
    if(section.tagName==='OL'||section.tagName==='DETAILS'){
      for(const row of section.children)if(row.textContent)lines.push(row.textContent);
    }else lines.push(section.textContent);
 }
 const url=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/plain;charset=utf-8'}));
 const link=document.createElement('a');
 link.href=url;
 link.download='药物制剂岗位调研报告.txt';
 link.click();
 setTimeout(()=>URL.revokeObjectURL(url),3000);
};
$('market-filter').oninput=marketReport;
$('market-input').onchange=async event=>{
 const file=event.target.files[0];if(!file)return;
 try{
    if(file.size>2*1024*1024)throw Error('请按 2 MiB 以内分批导入');
    const samples=parseCsv((await file.text()).replace(/^\uFEFF/,'')).map(normalize);
    if(!samples.length||samples.length>3000)throw Error('单次需导入 1 至 3000 条岗位资料');
    const staged=new Map();
    for(const row of samples){
       const key=JSON.stringify([row.source,row.id,row.month]);
       if(staged.has(key))throw Error('文件中存在重复的来源、编号与月份');
       staged.set(key,row);
    }
    if(!groups)throw Error('课程图谱尚未加载，请稍后重试');
    const old=marketRows.size;
    for(const [key,row] of staged)marketRows.set(key,row);
    $('market-state').textContent='新增 '+(marketRows.size-old)+' 条，更新 '+(staged.size-marketRows.size+old)+' 条';
    marketReport();
 }catch(error){$('market-state').textContent='未导入 · '+error.message;}
 finally{event.target.value='';}
};
$('market-clear').onclick=()=>{marketRows.clear();$('market-state').textContent='';marketReport();};
$('market-template').href='data:text/csv;charset=utf-8,'+encodeURIComponent('\uFEFF'+fields.join(',')+'\r\n');

load().catch(error=>{$('status').textContent=displayError(error);});
