import {displayTerm,displayError} from '/display-names.js';

const byId=id=>document.getElementById(id);
const titles={iot:'物联网虚拟仿真实验',pharma:'药物制剂生产技术',hospital:'宠物医院虚拟仿真'};
const edge=(from,relation,to)=>({from,relation,to});
let initialized=false;

function text(tag,value){
  const node=document.createElement(tag);
  node.textContent=value;
  return node;
}

async function data(path){
  const response=await fetch(path);
  if(!response.ok)throw new Error('课程资源服务暂不可用');
  return response.json();
}

export async function showCourseGraph(catalog){
  if(initialized)return;
  const subject=byId('course-subject'),query=byId('course-search');
  const list=byId('course-nodes'),details=byId('course-detail');
  let serial=0;
  const {curriculum}=await data('/portal/graph-data.json');
  const graphs={
    iot:catalog.groups.map(group=>({
      id:group.id,title:group.name,prerequisites:curriculum.iot[group.id]||[],
      items:catalog.labs.filter(lab=>lab.id.startsWith(group.id+'-')).map(lab=>({
        id:lab.id,name:lab.title,kind:'实验',detail:lab.steps.map(step=>step.guide),
        href:'#lab?id='+encodeURIComponent(lab.id),
      })),
    })),
  };

  async function graph(key){
    if(graphs[key])return graphs[key];
    if(key==='pharma'){
      const course=await data('/api/pharma/course');
      graphs[key]=await Promise.all(course.modules.map(async module=>{
        const unit=await data('/api/pharma/course?module='+module.id);
        return {id:module.id,title:module.name,prerequisites:curriculum.pharma[module.id]||[],
          items:[
            {id:module.id+'-career',name:'岗位能力与调研',kind:'岗位',detail:curriculum.pharma[module.id]||[],href:'/portal/careers?subject=pharma&module='+module.id},
            {id:module.id+'-equipment',name:'设备与部件',kind:'设备',detail:Object.values(unit.equipment),href:'/pharma/#'+module.id},
            {id:module.id+'-practice',name:'工艺实训',kind:'实训',detail:unit.steps.map(step=>step.label),href:'/pharma/#'+module.id},
            {id:module.id+'-exam',name:'独立考核',kind:'考核',depends:module.id+'-practice',
              detail:['进入该工位并选择考核模式。'],href:'/pharma/#'+module.id},
          ]};
      }));
    }else{
      const manifest=await data('/asset_manifest.json');
      const deviceName=asset=>displayTerm('hospitalDevice',asset,manifest.device_names[asset]||'设备名称待完善');
      graphs[key]=manifest.rooms.map(room=>({
        id:room.id,title:room.label,prerequisites:[room.label+'空间认知',room.label+'设备部件识别'],
        items:[
          {id:room.id+'-equipment',name:'科室设备',kind:'设备',detail:[...new Set(room.devices.map(device=>deviceName(device.asset)).filter(Boolean))],
            href:'/portal/enter-hospital?view=training'},
          ...(room.devices||[]).filter(device=>manifest.device_videos?.[device.asset]).map(device=>({
            id:device.id+'-video',kind:'教学视频',name:deviceName(device.asset),
            detail:['先识别设备结构，再观看现场仿真操作。'],href:manifest.device_videos[device.asset],
          })),
          ...(['canine','feline'].includes(room.id)?[{id:room.id+'-anatomy',name:'解剖学习',kind:'专题',
            detail:(manifest.anatomy[room.id]||[]).filter(layer=>layer.file).map(layer=>layer.label),
            href:'/portal/enter-hospital?view=anatomy-hub'}]:[]),
        ],
      }));
    }
    return graphs[key];
  }

  async function render(){
    const request=++serial,key=subject.value,term=query.value.trim().toLowerCase();
    try{
      const chapters=await graph(key);
      if(request!==serial)return;
      const groups=[];
      details.replaceChildren(text('h2',titles[key]));
      for(const chapter of chapters){
        const matches=chapter.items.filter(item=>[chapter.title,item.name,item.kind,...chapter.prerequisites,...item.detail]
          .join(' ').toLowerCase().includes(term));
        if(!matches.length)continue;
        const branch=document.createElement('section');
        branch.append(text('h2',chapter.title));
        for(const item of matches){
          const button=text('button',item.kind+' · '+item.name);
          button.type='button';
          button.dataset.node=item.id;
          button.onclick=()=>{
            for(const other of list.querySelectorAll('button'))other.removeAttribute('aria-current');
            button.setAttribute('aria-current','true');
            const points=document.createElement('ol');
            points.append(...item.detail.map(line=>text('li',line)));
            const link=text('a','打开课程资源');
            link.href=item.href;
            const relations=[edge(titles[key],'包含',chapter.title),edge(chapter.title,'包含',item.name),
              ...chapter.prerequisites.map(name=>edge(name,'前置知识',item.name)),
              ...(item.depends?[edge(chapter.items.find(node=>node.id===item.depends).name,'考核',item.name)]:[])];
            const path=document.createElement('ol');
            path.className='course-relation-list';
            path.append(...relations.map(rel=>text('li',rel.from+' → '+rel.relation+' → '+rel.to)));
            details.replaceChildren(text('p',titles[key]+' › '+chapter.title),text('h2',item.name),
              text('h3','课程关系与学习路径'),path,points,link);
          };
          branch.append(button);
        }
        groups.push(branch);
      }
      list.replaceChildren(...(groups.length?groups:[text('p','没有匹配的课程节点')]));
      if(term&&groups.length===1)groups[0].querySelector('button')?.click();
    }catch(error){
      if(request===serial)details.replaceChildren(text('p',displayError(error)));
    }
  }
  subject.onchange=render;
  query.oninput=render;
  initialized=true;
  const module=new URLSearchParams(location.search).get('module');
  if(/^m0[1-7]$/.test(module||''))subject.value='pharma';
  await render();
  if(subject.value==='pharma')list.querySelector('[data-node="'+module+'-practice"]')?.click();
}
