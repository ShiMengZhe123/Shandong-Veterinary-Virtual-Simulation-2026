
import {showCourseGraph} from './course-graph.js';
import {displayTerm,displayJson,displayError} from '/display-names.js';

const $=id=>document.getElementById(id);
const clone=value=>structuredClone(value);
const id=()=>crypto.randomUUID();
function el(tag, label='', cls=''){
  const node=document.createElement(tag);
  node.textContent=label;
  if(cls)node.className=cls;
  return node;
}
function button(label, action){
  const node=el('button',label);
  node.type='button';
  node.onclick=()=>Promise.resolve().then(action).catch(report);
  return node;
}
function option(label,value){return new Option(label,value);}
function report(error){
  $('alert').hidden=false;
  $('alert').textContent=errorMessage(error);
}
function errorMessage(error){
  return /[\u3400-\u9fff]/.test(error.message||'')?error.message:displayError(error);
}
async function request(path,data){
  let response=await fetch(path,data===undefined?undefined:{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)
  });
  const starting=path==='/api/teaching/me'||path==='/api/iot/catalog';
  if(response.status===429&&data===undefined){
    const header=response.headers.get('Retry-After');
    const seconds=Number(header);
    const wait=header&&!Number.isFinite(seconds)?(Date.parse(header)-Date.now())/1000:seconds;
    const delay=Number.isFinite(wait)?Math.max(5,Math.ceil(wait)):5;
    if(delay<=60){
      const notice='访问繁忙，'+delay+' 秒后自动重试读取。';
      const status=$('alert');
      if(starting){
        status.textContent=notice;
        status.hidden=false;
      }
      await new Promise(resolve=>setTimeout(resolve,delay*1000));
      if(starting&&status.textContent===notice)status.hidden=true;
      response=await fetch(path);
    }
  }
  if(response.status===429)throw Error(data===undefined?'访问繁忙，请稍后重新加载。':'操作请求过于频繁，请核对提交结果后再试。');
  if(response.status===404 && path==='/api/teaching/materials' && user?.reviewGateway){
    throw Error('当前体验网关尚未开放统一资源列表，请从各专业入口查看教学资源。');
  }
  const text=await response.text();
  let result;
  try{result=JSON.parse(text);}
  catch{throw Error('服务返回了无法识别的内容，请刷新后重试（HTTP '+response.status+'）');}
  if(!response.ok)throw Error(result.error||'请求失败（HTTP '+response.status+'）');
  return result;
}
const iot=(route,data)=>request('/api/iot/'+route,data);
const auth=(route,data)=>request('/api/teaching/'+route,data);
function values(form){return Object.fromEntries(new FormData(form));}
function download(name,data){
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  const link=el('a'); link.href=url; link.download=name; link.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function inputFile(input, handler){
  input.onchange=async()=>{
    try{
      const file=input.files[0];
      if(file&&file.size<=1024*1024)await handler(JSON.parse(await file.text()));
      else if(file)throw Error('文件超过 1 MiB');
    }catch(error){report(error);}
    finally{input.value='';}
  };
}

let restricted=[];
function blocked(url){
  const path=url.split('?')[0];
  if(restricted.includes('iot') && (/^#(classroom|rfid|tasks|code|lab|learning|topology|courses)$/.test(path) || path.startsWith('/portal/source/')))return true;
  if(restricted.includes('tasks') && ['#tasks','#learning'].includes(path))return true;
  if(restricted.includes('classes') && path==='#classroom')return true;
  if(restricted.includes('hospital') && path==='/portal/enter-hospital')return true;
  if(restricted.includes('pharma') && path.startsWith('/pharma/'))return true;
  if(restricted.includes('studio') && (path==='/portal/studio'||url.includes('tool=assistant')))return true;
  return false;
}
let user=null, catalog, saved=[], tasks=[], classes=[];
const staff=()=>['teacher','admin'].includes(user?.role);
const labById=key=>catalog?.labs.find(lab=>lab.id===key);
const deviceById=key=>catalog?.devices.find(device=>device.id===key);
function localizeIotReferences(value,key=''){
  if(Array.isArray(value)){
    if(['nodes','clients'].includes(key))return value.map(item=>deviceById(item)?.name||'未识别设备');
    return value.map(item=>localizeIotReferences(item,key));
  }
  if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(([field,item])=>
    [field,localizeIotReferences(item,field)]));
  if(typeof value==='string'&&['gateway','node'].includes(key))return deviceById(value)?.name||'未识别设备';
  return value;
}
const displayIotJson=value=>displayJson('iot',localizeIotReferences(value));
let task=null, lab=null, actions=[], outcome=null;
let activeLabSystem='basic', topologyTask=null;
const systemName=key=>catalog?.systems?.[key]||'物联网基础实验系统';
const supported=(entry,system)=>entry.systems?.includes(system);
function openAssignment(row){
  if(row.system==='virtual'){
    topologyTask=row;
    $('topology-assignment').hidden=false;
    $('submit-topology').hidden=staff()||Boolean(row.submissions?.length);
    $('topology-task-title').textContent=row.title;
    $('topology-task-guide').textContent=row.instructions+'\n'+(row.resource?.guide||'连接相应设备，运行拓扑并分析实际回读结果。');
    $('topology-report').value='';
    $('submit-topology').disabled=true;
    $('topology-submit-status').textContent='';
    if(graph.boards.some(b=>b.nodes.length)&&!confirm('打开任务模板会替换当前画布。请先保存未完成的工程，确认继续？')){
      topologyTask=null;
      $('topology-assignment').hidden=true;
      return;
    }
    template(labById(row.lab).protocol==='WSN'?'wsn':labById(row.lab).protocol);
    location.hash='topology';
  }else openLab(row.lab,row,null,row.system);
}
$('submit-topology').onclick=async()=>{
  const submit=$('submit-topology');
  if(!topologyTask||submit.disabled)return;
  submit.disabled=true;
  try{
    await iot('submit',{id:topologyTask.id,project:graph,board:board().id,
      value:Number($('event-value').value),report:$('topology-report').value});
    $('topology-submit-status').textContent='报告已提交，等待教师评价。';
    location.hash='tasks';
  }catch(error){report(error);submit.disabled=false;}
};
let labSession=0;
const emptyBoard=()=>({id:id(),name:'桌面',width:980,height:610,color:'#f4f7f9',nodes:[],links:[]});
const newProject=()=>({title:'未命名工程',boards:[emptyBoard()]});
let graph=newProject(), active=0, selected=new Set(), endpoint=null, zoom=1, clipboard=null;
const undo=[], redo=[];
const board=()=>graph.boards[active];
const nodeById=key=>board().nodes.find(node=>node.id===key);
const selectedNodes=()=>board().nodes.filter(node=>selected.has(node.id));
const snap=(number,maximum)=>Math.max(0,Math.min(maximum,Math.round(number/20)*20));
function checkpoint(){
  undo.push({graph:clone(graph),active});
  if(undo.length>60)undo.shift();
  redo.length=0;
}
function history(from,to){
  if(!from.length)return;
  to.push({graph:clone(graph),active});
  ({graph,active}=from.pop());
  selected.clear();endpoint=null;renderGraph();
}
function resetGraph(value=newProject()){
  graph=clone(value);active=0;selected.clear();endpoint=null;undo.length=redo.length=0;
  renderGraph();
}
function addNode(device,x,y){
  if(!Object.keys(device?.ports||{}).length)return;
  checkpoint();
  const next=makeNode(device,x,y);
  board().nodes.push(next);
  selected=new Set([next.id]);
  renderGraph();
}
function makeNode(device,x,y){
  const width=device.width??134;
  return {id:id(),device:device.id,name:device.name,x:snap(x,board().width-width),y:snap(y,board().height-90),
    w:width,font:device.font??13,color:device.color||'#438ec2',text_color:device.text_color??null,
    port_layout:device.port_layout??'bottom',disabled:[],group:null};
}
function template(protocol="14443"){
  resetGraph();
  const attach=(x,y,key)=>makeNode(deviceById(key),x,y);
  if(protocol==='wsn'||protocol==='zigbee'){
    const particles=protocol==='zigbee';
    graph.title=particles?'Zigbee 颗粒物采集教学拓扑':'WSN 采集和联动教学拓扑';
    const [pc,gateway,sensor,relay,actuator]=[['d01-02',60,140],['d07-34',265,140],
      [particles?'d07-01':'d07-04',475,60],['d07-25',475,240],['d13-08',705,240]].map(([key,x,y])=>attach(x,y,key));
    board().nodes.push(pc,gateway,sensor,relay,actuator);
    board().links.push({a:[pc.id,'network'],b:[gateway.id,'network']},{a:[gateway.id,'radio'],b:[sensor.id,'radio']},
      {a:[gateway.id,'radio'],b:[relay.id,'radio']},{a:[relay.id,'output'],b:[actuator.id,'input']});
    renderGraph();return;
  }
  graph.title=protocol+' 读卡教学拓扑';
  const power=makeNode(deviceById('d01-01'),80,70);
  const pc=makeNode(deviceById('d01-02'),80,260);
  const pairs={'14443':['d02-01','d02-02'],'15693':['d04-01','d04-04'],'18000-6C':['d03-01','d03-02'],
    '125K':['d05-01','d05-04'],'2.4G':['d06-01','d06-02']};
  const [readerId,tagId]=pairs[protocol];
  const reader=attach(380,155,readerId);
  const tag=attach(670,240,tagId);
  board().nodes.push(power,pc,reader,tag);
  board().links.push({a:[power.id,'out'],b:[reader.id,'power']},{a:[pc.id,'serial'],b:[reader.id,'host']},
    {a:[reader.id,'field'],b:[tag.id,'field']});
  renderGraph();
}
$('other-template').onchange=event=>{
  const value=event.target.value;
  if(value)template(value);
  event.target.value='';
};
function canvasPoint(event){
  const box=$('canvas').getBoundingClientRect();
  return {x:(event.clientX-box.left)/zoom,y:(event.clientY-box.top)/zoom};
}
function connect(node,port){
  const end=[node.id,port];
  if(!endpoint||endpoint[0]===node.id){
    endpoint=end;
    const name=displayTerm('iotPort',port);
    $('canvas-status').textContent='已选择 '+node.name+' · '+name+'，请点击另一台设备的同类型端口。';
    renderGraph();
    return;
  }
  const a=endpoint;
  endpoint=null;
  const previous=nodeById(a[0]);
  if(deviceById(previous.device).ports[a[1]]!==deviceById(node.device).ports[port]){
    $('canvas-status').textContent='两个端口类型不同，无法连线。';
    renderGraph();return;
  }
  if(board().links.some(link=>[link.a,link.b].some(p=>String(p)===String(a))&&[link.a,link.b].some(p=>String(p)===String(end)))){
    $('canvas-status').textContent='这两个端口已连接。';
    renderGraph();return;
  }
  checkpoint();
  board().links.push({a,b:end});
  $('canvas-status').textContent='已连接 '+previous.name+' 与 '+node.name+'，当前桌面共 '+board().links.length+' 条连线。';
  renderGraph();
}
function drawWires(){
  const target=$('wires');
  target.replaceChildren();
  const origin=$('canvas').getBoundingClientRect();
  const points=new Map([...$('nodes').querySelectorAll('[data-terminal]')].map(port=>{
    const rect=port.getBoundingClientRect();
    return [port.dataset.terminal,[(rect.left+rect.width/2-origin.left)/zoom,(rect.top+rect.height/2-origin.top)/zoom]];
  }));
  for(const {a,b} of board().links){
    const from=points.get(a.join(':')), to=points.get(b.join(':'));
    if(!from||!to)continue;
    const [x,y]=from, [px,py]=to;
    const bend=(x+px)/2;
    const path=document.createElementNS('http://www.w3.org/2000/svg','path');
    path.setAttribute('d','M '+x+' '+y+' C '+bend+' '+y+' '+bend+' '+py+' '+px+' '+py);
    target.append(path);
  }
}
function drawNodes(){
  $('nodes').replaceChildren(...board().nodes.map((node,index)=>{
    const shape=el('div','','node');
    shape.dataset.id=node.id;shape.setAttribute('aria-selected',selected.has(node.id));
    Object.assign(shape.style,{left:node.x+'px',top:node.y+'px',width:node.w+'px',fontSize:node.font+'px',zIndex:index+1});
    shape.style.setProperty('--node-color',node.color);
    shape.title=node.name;
    shape.dataset.portLayout=node.port_layout??'bottom';
    if(node.text_color)shape.style.color=node.text_color;
    shape.append(el('strong',node.name));
    const list=el('div','','ports');
    for(const [port,kind] of Object.entries(deviceById(node.device).ports)){
      const handle=button(deviceById(node.device).model==='custom'?port:displayTerm('iotPort',port),()=>connect(node,port));
      handle.dataset.terminal=node.id+':'+port;
      handle.dataset.active=String(endpoint?.[0]===node.id&&endpoint?.[1]===port);
      handle.title=displayTerm('iotInterface',kind);
      handle.disabled=node.disabled.includes(port);
      list.append(handle);
    }
    shape.append(list);
    shape.onpointerdown=event=>{
      if(event.target.closest('button')||event.button!==0)return;
      event.stopPropagation();
      shape.setPointerCapture(event.pointerId);
      if(event.shiftKey){
        if(selected.has(node.id))selected.delete(node.id);else selected.add(node.id);
      }else if(!selected.has(node.id)){
        selected=new Set(node.group?board().nodes.filter(n=>n.group===node.group).map(n=>n.id):[node.id]);
      }
      const start=canvasPoint(event);
      const positions=selectedNodes().map(n=>({n,x:n.x,y:n.y}));
      let moving=false;
      for(const item of $('nodes').children)item.setAttribute('aria-selected',selected.has(item.dataset.id));
      shape.onpointermove=move=>{
        const pt=canvasPoint(move),dx=pt.x-start.x,dy=pt.y-start.y;
        if(!moving&&Math.hypot(dx,dy)<5)return;
        if(!moving){checkpoint();moving=true;}
        for(const initial of positions){
          const n=initial.n;
          n.x=snap(initial.x+dx,board().width-n.w);
          n.y=snap(initial.y+dy,board().height-55);
          const elem=[...$('nodes').children].find(item=>item.dataset.id===n.id);
          elem.style.left=n.x+'px';elem.style.top=n.y+'px';
        }
        drawWires();
      };
      shape.onpointerup=shape.onpointercancel=()=>{shape.onpointermove=null;renderGraph();};
    };
    return shape;
  }));
}
function field(label,type,value,change){
  const wrapper=el('label',label), input=el('input');
  input.type=type;input.value=value;
  if(type==='text')input.maxLength=80;
  input.onchange=()=>{const result=input.value;if(!result){renderGraph();return;} checkpoint();change(result);renderGraph();};
  wrapper.append(input);
  return wrapper;
}
function inspect(){
  const device=selectedNodes()[0], target=$('properties');
  target.replaceChildren();
  if(!device){
    const b=board();
    target.append(field('桌面名称','text',b.name,v=>b.name=v),field('桌面宽度','number',b.width,v=>b.width=Math.max(480,Math.min(3000,+v))),
      field('桌面长度','number',b.height,v=>b.height=Math.max(300,Math.min(2200,+v))),field('桌面背景','color',b.color,v=>b.color=v));
  }else{
    target.append(el('small',selected.size>1?'选中 '+selected.size+' 个设备':'设备实例'),field('名称','text',device.name,v=>device.name=v),
      field('轮廓颜色','color',device.color,v=>device.color=v),
      field('设备字色','color',device.text_color??'#243746',v=>device.text_color=v),
      field('字体大小','number',device.font,v=>device.font=Math.max(10,Math.min(20,+v))),
      field('设备宽度','number',device.w,v=>device.w=Math.max(80,Math.min(240,+v))));
    const layout=el('label','端口位置'), select=el('select');
    select.append(option('名称下方','bottom'),option('名称上方','top'),option('名称右侧','right'));
    select.value=device.port_layout??'bottom';
    select.onchange=()=>{checkpoint();device.port_layout=select.value;renderGraph();};
    layout.append(select);target.append(layout);
    const specification=deviceById(device.device);
    for(const [key, rule] of Object.entries(specification.parameters||{})){
      const parameter=field(rule.label,'number',device.parameters?.[key]??rule.default,value=>{
        device.parameters??={};
        device.parameters[key]=Math.max(rule.min,Math.min(rule.max,Number(value)));
      });
      const input=parameter.querySelector('input');
      input.min=rule.min;input.max=rule.max;
      target.append(parameter);
    }
    for(const port of Object.keys(specification.ports)){
      const label=el('label',specification.model==='custom'?port:displayTerm('iotPort',port),'inline'), toggle=el('input');
      toggle.type='checkbox';toggle.checked=!device.disabled.includes(port);
      toggle.onchange=()=>{
        checkpoint();
        if(toggle.checked)device.disabled=device.disabled.filter(p=>p!==port);
        else{
          device.disabled.push(port);
          board().links=board().links.filter(({a,b})=>![a,b].some(p=>p[0]===device.id&&p[1]===port));
          endpoint=null;
        }
        renderGraph();
      };
      label.prepend(toggle);target.append(label);
    }
  }
  $('clear-wires').disabled=!selected.size;
  $('view-device-model').hidden=!deviceById(device?.device)?.sample;
}
function renderGraph(){
  if(!catalog)return;
  $('project-name').value=graph.title;
  $('boards').replaceChildren(...graph.boards.map((b,index)=>{
    const tab=button(b.name,()=>{active=index;selected.clear();endpoint=null;renderGraph();});
    tab.setAttribute('aria-current',String(index===active));
    return tab;
  }));
  const c=$('canvas'), b=board();
  Object.assign(c.style,{width:b.width+'px',height:b.height+'px',zoom,backgroundColor:document.documentElement.dataset.theme==='dark'&&b.color==='#f4f7f9'?'#192a34':b.color});
  // CSS zoom affects both layout and scroll bounds on Chromium.
  drawNodes();drawWires();inspect();
  $('undo').disabled=!undo.length;$('redo').disabled=!redo.length;
  $('remove-board').disabled=graph.boards.length===1;
  $('save-project').disabled=user?.role==='reviewer';
}
function addAtFreePosition(device){
  const b=board();
  const width=device.width??134, height=85, gap=10;
  for(let y=40;y+height<=b.height;y+=100){
    for(let x=40;x+width<=b.width;x+=160){
      const occupied=b.nodes.some(n=>x<n.x+n.w+gap&&x+width+gap>n.x&&
        y<n.y+height+gap&&y+height+gap>n.y);
      if(!occupied){addNode(device,x,y);return;}
    }
  }
  $('canvas-status').textContent='当前桌面没有自动摆放位置，可拖入指定位置或创建新桌面。';
}
function renderDevices(){
  const filter=$('device-search').value.trim().toLowerCase(), show=$('all-devices').checked;
  const categories=$('device-category'), current=categories.value;
  categories.replaceChildren(option('全部分类',''),...[...new Set(catalog.devices.map(d=>d.category))].map(v=>option(v,v)));
  categories.value=current;
  const devices=catalog.devices.filter(d=>(!current||d.category===current)
    && (show||Object.keys(d.ports).length)
    && [d.name,d.category,...Object.keys(d.ports),...Object.values(d.ports)].join(' ').toLowerCase().includes(filter));
  $('device-count').textContent='显示 '+devices.length+' 项 · '+catalog.devices.filter(d=>!Object.keys(d.ports).length).length+' 项尚未接入';
  const icons={power:'⏻',serial:'↔',socket:'⇄',wsn:'◉',14443:'▱',15693:'▱',relay:'⎋',custom:'◇'};
  $('devices').replaceChildren(...devices.map(device=>{
    const entry=button('',()=>addAtFreePosition(device));
    const interfaces=[...new Set(Object.values(device.ports))];
    const enabled=interfaces.length>0;
    const meta=[device.category,...interfaces.map(value=>displayTerm('iotInterface',value)),
      ...(device.simulation_only&&enabled?['教学仿真']:[])].join(' · ');
    entry.className='library-card';
    entry.dataset.device=device.id;
    entry.title=device.name+' · '+meta;
    entry.draggable=enabled;entry.disabled=!enabled;
    const icon=el('span',icons[interfaces[0]]??'◇','library-icon');
    icon.setAttribute('aria-hidden','true');
    const labels=el('span','','library-labels');
    labels.append(el('strong',device.name),el('small',enabled?meta:meta+' · 未接入'));
    entry.append(icon,labels);
    entry.ondragstart=event=>event.dataTransfer.setData('text/plain',device.id);
    return entry;
  }));
}
$('device-search').oninput=$('all-devices').onchange=$('device-category').onchange=renderDevices;

function togglePanel(name,label){
  const toggle=$('toggle-'+name);
  toggle.onclick=()=>{
    const target=$(name==='console'?'graph-output':name+'-body');
    target.hidden=!target.hidden;
    toggle.setAttribute('aria-expanded',String(!target.hidden));
    toggle.textContent=target.hidden?'展开'+label:'收起'+label;
    if(name!=='console'){
      document.querySelector('.editor').classList.toggle(name+'-collapsed',target.hidden);
      drawWires();
    }
  };
}
togglePanel('library','');
togglePanel('inspector','');
togglePanel('console','输出');
for(const [name,side,min,start] of [['library',1,240,280],['inspector',-1,280,290]]){
  const divider=$(name+'-divider'), editor=divider.parentElement;
  let width=start, origin=0, previous=0;
  function resize(value){
    width=Math.min(380,Math.max(min,value));
    editor.style.setProperty('--'+name+'-width',width+'px');
    divider.setAttribute('aria-valuenow',width);
    drawWires();
  }
  divider.onpointerdown=event=>{
    if(event.button!==0)return;
    origin=event.clientX;previous=width;divider.setPointerCapture(event.pointerId);
  };
  divider.onpointermove=event=>{
    if(divider.hasPointerCapture(event.pointerId))resize(previous+(event.clientX-origin)*side);
  };
  divider.onkeydown=event=>{
    if(!['ArrowLeft','ArrowRight'].includes(event.key))return;
    event.preventDefault();resize(width+(event.key==='ArrowRight'?1:-1)*side*10);
  };
}
$('canvas').ondragover=event=>event.preventDefault();
$('canvas').ondrop=event=>{
  event.preventDefault();
  const point=canvasPoint(event);
  addNode(deviceById(event.dataTransfer.getData('text/plain')),point.x-35,point.y-18);
};
$('canvas').onpointerdown=event=>{
  if(event.button!==0||event.target.closest('.node'))return;
  const start=canvasPoint(event), c=$('canvas'), box=$('selection');
  selected.clear(); endpoint=null;
  c.setPointerCapture(event.pointerId);
  c.onpointermove=move=>{
    const end=canvasPoint(move);
    box.hidden=false;
    Object.assign(box.style,{left:Math.min(start.x,end.x)+'px',top:Math.min(start.y,end.y)+'px',
      width:Math.abs(start.x-end.x)+'px',height:Math.abs(start.y-end.y)+'px'});
  };
  c.onpointerup=c.onpointercancel=move=>{
    if(move.pointerId!==event.pointerId)return;
    c.onpointermove=c.onpointerup=c.onpointercancel=null;
    const end=canvasPoint(move);
    if(!box.hidden)for(const n of board().nodes){
      if(n.x+n.w>=Math.min(start.x,end.x)&&n.x<=Math.max(start.x,end.x)&&
         n.y+60>=Math.min(start.y,end.y)&&n.y<=Math.max(start.y,end.y))selected.add(n.id);
    }
    box.hidden=true;renderGraph();
  };
};
function removeSelected(){
  if(!selected.size)return;
  checkpoint();
  board().nodes=board().nodes.filter(n=>!selected.has(n.id));
  board().links=board().links.filter(({a,b})=>!selected.has(a[0])&&!selected.has(b[0]));
  selected.clear();endpoint=null;renderGraph();
}
function copySelected(){
  if(selected.size)clipboard=clone({nodes:selectedNodes(),links:board().links.filter(({a,b})=>selected.has(a[0])&&selected.has(b[0]))});
}
function paste(){
  if(!clipboard)return;
  checkpoint();
  const lookup=new Map();
  selected.clear();
  for(const item of clipboard.nodes){
    const next={...clone(item),id:id(),group:null,x:snap(item.x+40,board().width-item.w),y:snap(item.y+40,board().height-55)};
    lookup.set(item.id,next.id);selected.add(next.id);board().nodes.push(next);
  }
  board().links.push(...clipboard.links.map(({a,b})=>({a:[lookup.get(a[0]),a[1]],b:[lookup.get(b[0]),b[1]]})));
  renderGraph();
}
function arrange(mode){
  const nodes=selectedNodes();
  if(!nodes.length||!mode)return;
  checkpoint();
  if(mode==='group'||mode==='ungroup'){
    const group=mode==='group'?id():null;nodes.forEach(n=>n.group=group);
  }else if(mode==='front'||mode==='back'){
    const rest=board().nodes.filter(n=>!selected.has(n.id));
    board().nodes=mode==='front'?[...rest,...nodes]:[...nodes,...rest];
  }else{
    const axis=['left','right','horizontal'].includes(mode)?'x':'y';
    const dimension=n=>axis==='x'?n.w:60;
    const ordered=nodes.sort((a,b)=>a[axis]-b[axis]);
    const start=ordered[0][axis], end=Math.max(...ordered.map(n=>n[axis]+dimension(n)));
    for(const [index,n] of ordered.entries()){
      if(mode==='left'||mode==='top')n[axis]=start;
      else if(mode==='right'||mode==='bottom')n[axis]=end-dimension(n);
      else n[axis]=Math.round(start+(ordered.at(-1)[axis]-start)*index/Math.max(1,ordered.length-1));
    }
  }
  renderGraph();
}
$('new-project').onclick=()=>resetGraph();
$('template').onclick=()=>template();
$('project-name').onchange=()=>{checkpoint();graph.title=$('project-name').value.trim()||'未命名工程';renderGraph();};
$('undo').onclick=()=>history(undo,redo);$('redo').onclick=()=>history(redo,undo);
$('copy').onclick=copySelected;$('paste').onclick=paste;$('delete').onclick=removeSelected;
$('new-board').onclick=()=>{if(graph.boards.length<16){checkpoint();graph.boards.push({...emptyBoard(),name:'桌面 '+(graph.boards.length+1)});active=graph.boards.length-1;selected.clear();endpoint=null;renderGraph();}};
$('remove-board').onclick=()=>{if(graph.boards.length>1){checkpoint();graph.boards.splice(active,1);active=Math.max(0,active-1);selected.clear();endpoint=null;renderGraph();}};
$('clear-wires').onclick=()=>{checkpoint();board().links=board().links.filter(({a,b})=>!selected.has(a[0])&&!selected.has(b[0]));endpoint=null;renderGraph();};
$('arrange').onchange=event=>{arrange(event.target.value);event.target.value='';};
$('zoom').oninput=event=>{zoom=Number(event.target.value)/100;renderGraph();};
$('fit-canvas').onclick=()=>{
  const viewport=$('canvas-scroll'), b=board();
  const percent=Math.floor(20*Math.min(viewport.clientWidth/b.width,viewport.clientHeight/b.height,1))*5;
  $('zoom').value=String(Math.max(25,percent));
  zoom=Number($('zoom').value)/100;
  renderGraph();viewport.scrollTo(0,0);
};
$('fullscreen').onclick=()=>($('topology-panel')===document.fullscreenElement?document.exitFullscreen():$('topology-panel').requestFullscreen()).catch(report);
$('export-project').onclick=()=>download('iot-project.json',{schema:1,project:graph});
$('import-project').onclick=()=>$('graph-file').click();
inputFile($('graph-file'),async data=>{
  if(data.schema!==1)throw Error('不支持该工程版本');
  const imported={title:data.project.title,boards:data.project.boards};
  const {project}=await iot('topology-run',{project:imported,board:imported.boards[0].id,return_project:true});
  resetGraph(project);
});
$('run-topology').onclick=async()=>{
  try{
    const result=await iot('topology-run',{project:graph,board:board().id,value:Number($('event-value').value)});
    const devices=result.devices.map(({id,...device})=>device);
    $('graph-output').textContent=displayIotJson(devices);
    if(topologyTask)$('submit-topology').disabled=false;
  }catch(error){report(error);}
};
document.addEventListener('keydown',event=>{
  if($('topology-panel').hidden||event.target.matches('input,textarea,select')||$('designer').open)return;
  const key=event.key.toLowerCase();
  if(event.ctrlKey||event.metaKey){
    const map={a:()=>{selected=new Set(board().nodes.map(n=>n.id));renderGraph();},c:copySelected,
      x:()=>{copySelected();removeSelected();},v:paste,z:()=>event.shiftKey?history(redo,undo):history(undo,redo),
      y:()=>history(redo,undo),s:()=>$('save-project').click()};
    if(map[key]){event.preventDefault();map[key]();}
  }else if(key==='delete')removeSelected();
});
const design=$('design-form');
function addPort(entry='',kind='custom'){
  if($('design-ports').children.length>=8)return;
  const line=el('div','','port-row');
  const input=el('input');input.placeholder='端口 ID';input.pattern='[a-zA-Z0-9_-]+';input.required=true;
  input.value=entry;input.setAttribute('aria-label','端口 ID');
  const type=el('select');type.setAttribute('aria-label','接口类型');
  type.append(...catalog.portKinds.map(k=>option(k,k)));type.value=kind;
  line.append(input,type,button('移除',()=>{line.remove();preview();}));$('design-ports').append(line);
  preview();
}
function designData(){
  const entries=[...$('design-ports').children].map(line=>[line.children[0].value,line.children[1].value]);
  const ports=Object.fromEntries(entries);
  if(entries.length!==Object.keys(ports).length)throw Error('端口 ID 重复');
  const data=values(design);
  return {...data,font:Number(data.font),width:Number(data.width),ports};
}
function preview(){
  const target=$('design-preview');
  const fields=design.elements;
  target.style.borderTopColor=fields.color.value;
  target.style.color=fields.text_color.value;
  target.style.fontSize=fields.font.value+'px';
  target.style.width=fields.width.value+'px';
  target.dataset.portLayout=fields.port_layout.value;
  target.replaceChildren(el('strong',fields.name.value||'设备预览'),
    el('span',[...$('design-ports').querySelectorAll('input')].map(input=>input.value||'未命名').join(' · '),'ports'));
}
$('open-designer').onclick=()=>{
  if(!$('design-ports').children.length)addPort('signal');
  preview();$('design-status').textContent='';$('designer').showModal();
};
$('close-designer').onclick=()=>$('designer').close();
$('add-port').onclick=()=>addPort();
design.oninput=preview;
design.onsubmit=async event=>{
  event.preventDefault();
  try{
    const saved=await iot('device',designData());
    catalog.devices.push(saved);renderDevices();
    $('design-status').textContent='已保存到设备库：'+saved.name;
  }catch(error){$('design-status').textContent=displayError(error);}
};
$('export-device').onclick=()=>{if(design.reportValidity())try{download('iot-device.json',{schema:1,device:designData()});}catch(error){report(error);}};
$('import-device').onclick=()=>$('device-file').click();
inputFile($('device-file'),async data=>{
  if(data.schema!==1)throw Error('不支持该设备版本');
  const saved=await iot('device',data.device);catalog.devices.push(saved);renderDevices();
  $('design-status').textContent='已导入到设备库：'+saved.name;
});

const modelDialog=$('device-model');
let releaseModel=null;
let modelRequest=0;
modelDialog.addEventListener('close',()=>{
  modelRequest++;
  releaseModel?.();
  releaseModel=null;
});
$('view-device-model').onclick=async()=>{
  const device=deviceById(selectedNodes()[0]?.device);
  if(!device?.sample)return;
  const request=++modelRequest;
  $('model-title').textContent=device.name;
  $('model-status').textContent='正在加载三维样件…';
  modelDialog.showModal();
  try{
    const {showModel}=await import('/portal/model-view.js');
    const release=await showModel($('model-stage'),device.sample);
    if(request!==modelRequest||!modelDialog.open){release();return;}
    releaseModel=release;
    $('model-status').textContent='拖动旋转 · 滚轮缩放';
  }catch(error){
    if(request===modelRequest)$('model-status').textContent='三维样件加载失败';
  }
};

async function refreshSaved(){
  saved=await iot('projects');
  $('projects').replaceChildren(option(saved.length?'打开已保存工程':'暂无保存的工程',''),...saved.map(p=>option(p.title,p.id)));
  $('projects').disabled=!saved.length;
  $('projects').value=graph.id||'';
  $('recent').replaceChildren(...(saved.length?saved.slice(0,5).map(p=>button(p.title,()=>{resetGraph(p);location.hash='topology';})):
    [el('p','还没有保存的工程。')]));
}
$('projects').onchange=()=>{const item=saved.find(item=>item.id===$('projects').value);if(item)resetGraph(item);};
$('save-project').onclick=async()=>{
  try{
    const savedGraph=await iot('project',graph);
    graph=savedGraph;undo.length=redo.length=0;await refreshSaved();renderGraph();
    $('canvas-status').textContent='已保存工程 · 版本 '+graph.revision;
  }catch(error){report(error);}
};

function renderLabList(){
  const group=$('lab-group').value;
  $('lab-list').replaceChildren(...catalog.labs.filter(entry=>entry.id.startsWith(group+'-')&&supported(entry,activeLabSystem)).map(entry=>{
    const row=button(entry.title,()=>openLab(entry.id,null,null,activeLabSystem));
    row.dataset.lab=entry.id;row.setAttribute('aria-current',String(lab?.id===entry.id));
    if(!entry.steps.length)row.append(el('small','收录 · 操作待接入'));
    return row;
  }));
}
let activeResource=null;
let activeExample=null;
function openLab(key,assignment=null,resource=null,system='basic',example=null){
  activeExample=example;
  activeLabSystem=system;
  $('lab-group').replaceChildren(...catalog.groups.filter(g=>system!=='rfid'||g.id!=='e06').map(g=>option(g.name,g.id)));
  $('active-system-title').textContent=systemName(system);
  $('lab-return').hidden=system==='basic';
  $('lab-return').href=system==='rfid'?'#rfid':system==='development'?'#code?language='+encodeURIComponent(assignment?.language||currentLanguage):'#lab';
  $('lab-return').textContent='返回'+systemName(system);
  $('lab-report').value='';
  $('lab-http').textContent='尚未执行操作。';
  $('development-status').textContent='';
  resource=resource||assignment?.resource;
  activeResource=resource;
  $('lab-resource').hidden=!resource;
  $('lab-resource').open=Boolean(resource);
  $('lab-resource-reference').textContent=resource?.reference||'';
  $('lab-resource-guide').textContent=resource?.guide||'';
  labSession++;
  lab=labById(key);task=assignment;actions=[];outcome=null;
  $('lab-group').value=key.slice(0,3);renderLabList();
  $('lab-title').textContent=example?developmentTitle(lab,example):lab.title;
  const metadata=$('lesson-metadata');metadata.replaceChildren();
  if(system==='development'){
    const language=task?.language||currentLanguage;
    const guides={'Python':'python-specialty','Java':'java-guide','C#':'csharp-guide','Android':'android-guide'};
    const guide=el('a',language+' 专项开发指导');
    guide.href='/portal/source/'+guides[language];guide.download='';
    metadata.append(guide,el('p','请在“本次实际接口请求与响应”核对本次请求。可编辑操作序列后运行，观察设备回读及错误。'));
  }
  $('development-actions').hidden=system!=='development';
  $('action-input').value=JSON.stringify(example?.actions||lab.steps.map(step=>({op:step.action,value:''})),null,2);
  if(example){
    const command={
      Python:'python experiment_client.py '+example.case+' --user '+user.username,
      Java:'java GatewayLab 8790 '+user.username+' '+example.case,
      'C#':'dotnet IoTLab.dll 8790 '+user.username+' '+example.case,
      Android:'物联网网关实训 → '+({
        '15693-serial':'RFID 标签实训 → ISO 15693 教学读写',
        'agriculture-controls':'智能农业 → 模拟农业执行器和喷灌',
        'environment-monitor':'WSN 与环境监控','discover':'WSN 与环境监控','set-sensor':'WSN 与环境监控'
      }[example.case]||'RFID 标签实训 → RFID 存储编辑器 → '+lab.protocol)
    };
    const language=task?.language||currentLanguage;
    metadata.prepend(el('h3',language+' 本机客户端操作'),el('code',command[language]));
    $('development-status').textContent='已载入 '+developmentTitle(lab,example)+'，可编辑后执行。';
  }
  for(const [key,title] of [['goal','实验目标'],['principle','实验原理'],['equipment','所需设备'],
    ['topology','应用拓扑'],['interface','开发接口'],['environment','运行环境'],['assessment','评价方法']]){
    metadata.append(el('h3',title),el('p',example&&key==='goal'?lab[key].replace(lab.title,developmentTitle(lab,example)):lab[key]));
  }
  metadata.append(el('h3','输入、输出与错误处理'),
    el('p','按下方指导选择操作并填写输入。每次请求都会回读设备当前状态。未授权、越界及连接错误在日志中保留，排除原因后继续操作。'));
  $('lesson-topology').onclick=event=>{
    if(graph.boards.some(b=>b.nodes.length)&&!confirm('此操作将替换当前拓扑。已保存工程可以重新打开，是否继续？')){
      event.preventDefault();
      return;
    }
    template(lab.protocol==='WSN'?'wsn':lab.protocol);
  };
  $('lab-scope').textContent=lab.steps.length?lab.protocol+' · 教学状态仿真与项目报文':'采购目录已收录，实验操作待接入。';
  $('active-instructions').textContent=task?.instructions||'';
  $('lab-command').hidden=!lab.steps.length;
  $('submit-lab').hidden=!task||user.role!=='student'||Boolean(task.submissions?.length);
  if(lab.steps.length){
    const form=$('lab-command');form.reset();
    form.querySelector('button[type=submit]').disabled=false;
    const operations=[...lab.steps,...(lab.optional||[])].map(step=>step.action||step.op);
    form.elements.op.replaceChildren(...[...new Set(operations)]
      .filter(Boolean).map(op=>option(displayTerm('iotOperation',op),op)));
  }
  renderLab();
  window.showBasicVideo?.(lab);
  if(location.hash.slice(1).split('?')[0]!=='lab')location.hash='lab';
}
function renderLab(){
  const current=outcome?.progress||0;
  $('lab-progress').max=lab?.steps.length||1;$('lab-progress').value=current;
  $('lab-status').textContent=outcome?.complete?'实验步骤已完成':lab?.steps.length?'已核验 '+current+' / '+lab.steps.length+' 步':'';
  $('step-list').replaceChildren(...(lab?.steps||[]).map((step,index)=>{
    const node=el('li',step.guide);node.dataset.done=String(index<current);return node;
  }));
  for(const step of lab?.optional||[]){
    $('step-list').append(el('li',step.guide));
  }
  $('submit-lab').disabled=!outcome?.complete;
  $('save-practice').disabled=!outcome?.complete||user?.role==='reviewer';
  const mode=$('display-mode').value;
  $('packets').textContent=(outcome?.events||[]).map(e=>(e.ok?'接收 ':'拒绝 ')+displayTerm('iotOperation',e.operation)+'  '+
    (mode==='hex'?e.hex:displayIotJson(e.result))).join('\n');
}
// 总览卡片会随筛选重新创建，统一处理从其他系统返回基础实验的动作。
document.addEventListener('click',event=>{
  const entry=event.target.closest('a[href="#lab"]');
  if(!entry?.closest('#nav,#home-panel,#overview-panel')||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
  if(lab&&(activeLabSystem!=='basic'||task))openLab(lab.id);
});
$('lab-group').onchange=renderLabList;$('display-mode').onchange=renderLab;
$('restart-lab').onclick=()=>openLab(lab.id,task,activeResource,activeLabSystem,activeExample);
$('lab-command').onsubmit=async event=>{
  event.preventDefault();
  const form=event.currentTarget, submit=form.querySelector('button[type=submit]');
  if(submit.disabled)return;
  const session=labSession;
  submit.disabled=true;
  try{
    const value=values(form);
    const list=[...actions,{op:value.op,value:value.value,block:value.block,
      serial:{baud:value.baud,bits:value.bits,parity:value.parity,stop:value.stop,timeout_ms:value.timeout}}];
    const payload={lab:lab.id,actions:list,task_id:task?.id};
    const result=await iot('run',payload);
    if(session!==labSession)return;
    $('lab-http').textContent='POST /api/iot/run\n'+JSON.stringify(payload,null,2)+'\n响应\n'+JSON.stringify(result,null,2);
    if(session!==labSession)return;
    outcome=result;actions=list;renderLab();
  }catch(error){
    if(session===labSession)report(error);
  }finally{
    if(session===labSession)submit.disabled=false;
  }
};
$('run-actions').onclick=async()=>{
  const session=labSession;
  const status=$('development-status');
  let list;
  try{list=JSON.parse($('action-input').value);}
  catch{status.textContent='格式错误，请检查双引号、方括号和逗号。';return;}
  if(!Array.isArray(list)||!list.length||list.length>100||list.some(item=>typeof item?.op!=='string')){
    status.textContent='请提交 1 至 100 条操作，每条需填写 op。';return;
  }
  $('run-actions').disabled=true;
  try{
    const payload={lab:lab.id,actions:list,task_id:task?.id};
    const result=await iot('run',payload);
    if(session!==labSession)return;
    outcome=result;actions=list;renderLab();
    $('lab-http').textContent='POST /api/iot/run\n'+JSON.stringify(payload,null,2)+'\n响应\n'+JSON.stringify(result,null,2);
    status.textContent='已回读 '+result.events.length+' 条结果，已核验 '+result.progress+'/'+result.total+' 步。请查看实验日志。';
  }catch(error){status.textContent=errorMessage(error);}
  finally{$('run-actions').disabled=false;}
};
$('submit-lab').onclick=async()=>{
  const submit=$('submit-lab');
  if(!task||submit.disabled)return;
  submit.disabled=true;
  try{await iot('submit',{id:task.id,actions,report:$('lab-report').value});location.hash='tasks';}
  catch(error){report(error);submit.disabled=false;}
};
async function showPracticeReports(){
  const rows=await iot('practice-reports');
  const entries=rows.map(row=>{
    const title=[labById(row.lab)?.protocol,row.title,row.created].filter(Boolean).join(' · ');
    const entry=button(title,async()=>{
      const record=await iot('practice-reports/'+row.id);
      $('practice-result').textContent=title+'\n'+record.result.events.map(event=>
        (event.ok?'接收 ':'拒绝 ')+displayTerm('iotOperation',event.operation)+'  '+displayIotJson(event.result)).join('\n');
    });
    entry.dataset.report=row.id;
    return entry;
  });
  $('practice-reports').replaceChildren(...(entries.length?entries:[el('p','暂无已保存的练习报告。')]));
}
$('practice-history').ontoggle=()=>{
  if($('practice-history').open)showPracticeReports().catch(report);
};
$('save-practice').onclick=async()=>{
  if(!outcome?.complete)return;
  const session=labSession;
  $('save-practice').disabled=true;
  try{
    const saved=await iot('save-practice',{lab:lab.id,actions});
    if(session!==labSession)return;
    $('lab-status').textContent='实验报告已保存';
    $('practice-history').open=true;
    await showPracticeReports();
    if(session===labSession)$('practice-result').textContent=saved.title+'\n'+saved.result.events.map(event=>
      (event.ok?'接收 ':'拒绝 ')+displayTerm('iotOperation',event.operation)+'  '+displayIotJson(event.result)).join('\n');
  }catch(error){
    if(session===labSession){report(error);renderLab();}
  }
};
const teacherStatus=$('iot-teacher-status');
const resourceForm=$('iot-resource-form');
const clientForm=$('iot-client-form');

function fillTeacherForm(form,row){
  form.dataset.record=row.id;
  for(const key of Object.keys(row)){
    if(form.elements.namedItem(key))form.elements.namedItem(key).value=row[key];
  }
  form.elements[0].focus();
}

function renderTeacherRecords(container,rows,form,route){
  if(!rows.length){
    $(container).replaceChildren(el('small',route==='resources'?'暂无自建资源':'当前没有已登记终端'));
    return;
  }
  $(container).replaceChildren(...rows.map(row=>{
    const card=el('article','','task');
    card.append(el('h4',row.title||row.label));
    if(row.lab){
      card.append(el('p',labById(row.lab).title),button('开始实验',()=>openLab(row.lab,null,row)));
    }else{
      card.append(el('p',row.class_name+' · '+row.address));
    }
    card.append(button('编辑',()=>{
      form.closest('details').open=true;
      fillTeacherForm(form,row);
      form.scrollIntoView({block:'center'});
      if(row.class_id)form.elements.class_id.disabled=true;
    }),button('移除',async()=>{
      if(!confirm('移除「'+(row.title||row.label)+'」？'))return;
      await iot(route,{id:row.id,class_id:row.class_id,remove:true});
      if(form.dataset.record===row.id)form.reset();
      await loadTeacherRecords();
      teacherStatus.textContent='已移除';
    }));
    return card;
  }));
}

let classroomResources=[];
async function loadTeacherRecords(){
  const panel=$('iot-teacher-tools');
  panel.hidden=!staff();
  if(!staff())return;
  const [resources,clients]=await Promise.all([iot('resources'),restricted.includes('classes')?[]:iot('classroom-clients')]);
  $('iot-client-form-drawer').hidden=restricted.includes('classes');
  classroomResources=resources;
  populateResources();
  renderTeacherRecords('iot-resources',resources,resourceForm,'resources');
  renderTeacherRecords('iot-clients',clients,clientForm,'classroom-clients');
}

const publish=$('publish');
for(const [form,route] of [[resourceForm,'resources'],[clientForm,'classroom-clients']]){
  form.onreset=()=>{
    delete form.dataset.record;
    if(form===clientForm)form.elements.class_id.disabled=false;
  };
  form.onsubmit=async event=>{
    event.preventDefault();
    const data={...values(form),id:form.dataset.record||undefined};
    if(form===clientForm)data.class_id=Number(form.elements.class_id.value);
    const submit=form.querySelector('button[type=submit]');
    submit.disabled=true;
    try{
      await iot(route,data);
      form.reset();
      await loadTeacherRecords();
      form.closest('details').open=false;
      teacherStatus.textContent='已保存';
    }catch(error){teacherStatus.textContent=displayError(error);}
    finally{submit.disabled=false;}
  };
}
let editing=null;
function populateResources(){
  const field=publish.elements.resource_id;
  const lab=publish.elements.lab.value;
  const previous=field.value;
  const options=classroomResources.filter(r=>r.lab===lab);
  if(editing?.lab===lab&&editing.resource&&!options.some(r=>r.id===editing.resource.id))options.push(editing.resource);
  field.replaceChildren(option('使用基础实验步骤',''),...options.map(r=>option(r.title,r.id)));
  field.value=options.some(r=>r.id===previous)?previous:'';
}
publish.elements.lab.onchange=populateResources;
function setRecipients(){
  const current=classes.find(c=>String(c.id)===publish.elements.class_id.value);
  publish.elements.student_id.replaceChildren(option('全班',''),...(current?.students||[]).map(student=>option(student.name,student.id)));
}
publish.elements.class_id.onchange=setRecipients;
function editTask(row){
  editing=row;
  for(const field of ['title','class_id','instructions'])publish.elements[field].value=row?.[field]||'';
  if(row){
    $('publish-drawer').open=true;
    publish.scrollIntoView({block:'center'});
  }else{
    const preferred=Number(sessionStorage.getItem(classKey()));
    publish.elements.class_id.selectedIndex=Math.max(0,classes.findIndex(c=>c.id===preferred));
  }
  publish.elements.system.value=row?.system||'basic';
  populateTaskLabs();
  if(row)publish.elements.lab.value=row.lab;
  if(row?.language)publish.elements.language.value=row.language;
  setRecipients();
  if(row)publish.elements.student_id.value=row.student_id||'';
  else publish.elements.lab.selectedIndex=0;
  populateResources();
  publish.elements.resource_id.value=row?.resource?.id||'';
  $('cancel-edit').hidden=!row;
}
$('cancel-edit').onclick=()=>editTask(null);
publish.onsubmit=async event=>{
  event.preventDefault();
  const value=values(publish);
  try{
    if(publish.dataset.sending)return;
    publish.dataset.sending='1';
    publish.querySelector('[type=submit]').disabled=true;
    await iot('publish',{...value,id:editing?.id,class_id:Number(value.class_id),student_id:Number(value.student_id)||null});
    await loadTasks();
  }catch(error){report(error);}
  finally{
    delete publish.dataset.sending;
    publish.querySelector('[type=submit]').disabled=!classes.length;
  }
};
function populateTaskLabs(){
  const system=publish.elements.system.value;
  publish.elements.lab.replaceChildren(...catalog.labs.filter(l=>l.steps.length&&supported(l,system)).map(l=>option(l.title,l.id)));
  $('publish-language-label').hidden=system!=='development';
  populateResources();
}
publish.elements.system.onchange=populateTaskLabs;
$('task-system-filter').onchange=renderTaskCards;
$('task-search').oninput=renderTaskCards;
function formatTopologyReport(results){
  if(!Array.isArray(results))return '拓扑运行 '+displayIotJson(results);
  return results.map(({name,id,...state})=>name+' · '+displayIotJson(state)).join('\n');
}
async function loadTasks(){
  tasks=await iot('tasks');
  $('home-tasks').textContent='当前可见任务 '+tasks.length+' 项';
  if(staff()){
    classes=await iot('classes');
    publish.hidden=false;
    $('publish-drawer').hidden=false;
    $('publish-drawer').open=false;
    classes.sort((a,b)=>Number(b.title.includes('物联网'))-Number(a.title.includes('物联网')));
    publish.elements.class_id.replaceChildren(...classes.map(c=>option(c.title,c.id)));
    publish.elements.system.replaceChildren(...Object.entries(catalog.systems).map(([key,title])=>option(title,key)));
    publish.elements.language.replaceChildren(...catalog.languages.map(language=>option(language,language)));
    publish.querySelector('button[type=submit]').disabled=!classes.length;
    editTask(null);
    resourceForm.elements.lab.replaceChildren(...catalog.labs.filter(l=>l.steps.length).map(l=>option(l.title,l.id)));
    clientForm.elements.class_id.replaceChildren(...classes.map(c=>option(c.title,c.id)));
    clientForm.querySelector('button[type=submit]').disabled=!classes.length;
  }else publish.hidden=true;
  const teacherRecords=loadTeacherRecords().catch(error=>{
    teacherStatus.textContent='资源与终端加载失败，'+errorMessage(error);
  });
  const previous=$('task-system-filter').value;
  $('task-system-filter').replaceChildren(option('全部系统',''),...Object.entries(catalog.systems).map(([key,title])=>option(title,key)));
  $('task-system-filter').value=previous;
  renderTaskCards();
  await teacherRecords;
}
function renderTaskCards(){
  const selection=$('task-system-filter').value;
  const query=$('task-search').value.trim().toLowerCase();
  const visible=tasks.filter(row=>(!selection||row.system===selection)&&
    [row.title,row.class_name,labById(row.lab).title].some(text=>text.toLowerCase().includes(query)));
  const submissions=visible.flatMap(row=>row.submissions);
  $('task-statistics').textContent='任务 '+visible.length+' 项，已提交 '+submissions.length+' 份，教师已评分 '+submissions.filter(s=>s.grade!==null).length+' 份';
  $('tasks').replaceChildren(...(visible.length?visible.map(row=>{
    const card=el('article','','task');
    card.append(el('h2',row.title),el('small',systemName(row.system)+' · '+row.class_name+' · '+labById(row.lab).title+(row.language?' · '+row.language:'')),el('p',row.instructions),
      button(staff()?'预览实验':'打开实验',()=>openAssignment(row)));
    if(staff()&&!row.submissions.length&&!row.progress?.length)card.append(button('编辑任务',()=>editTask(row)),button('删除任务',async()=>{
      if(!confirm('确认删除任务「'+row.title+'」？'))return;
      await iot('remove-task',{id:row.id});await loadTasks();
    }));
    for(const progress of row.progress||[]){
      card.append(el('p',progress.name+' · 已核验 '+progress.progress+'/'+progress.total+' 步 · '+progress.updated));
    }
    for(const item of row.submissions){
      const result=el('div','','result');
      result.append(el('strong',item.student_name+' · 已提交'),el('p','教师反馈：'+(item.feedback||'等待教师反馈')),el('p',item.grade===null?'尚未评分':'教师评分 '+item.grade+' / 100'));
      const detail=el('details');
      detail.append(el('summary','查看实验结果'),el('p','完成 '+item.result.progress+' 步'),
        el('pre',(item.result.events||[]).map(event=>
          (event.ok?'接收 ':'拒绝 ')+(event.operation==='topology-run'?formatTopologyReport(event.result):displayTerm('iotOperation',event.operation)+'  '+displayIotJson(event.result))).join('\n')));
      detail.append(el('h4','学生实验报告'),el('p',item.result.report||'此为旧版提交，未填写文字报告。'));
      if(item.result.project)detail.append(el('p','拓扑工程 · '+item.result.project.title),
          button('下载提交的拓扑工程',()=>download('学生拓扑工程.json',item.result.project)));
      if(item.result.inputs)detail.append(el('h4','操作输入'),el('pre',item.result.inputs.map((action,index)=>
        (index+1)+' · '+displayTerm('iotOperation',action.op)+' · '+(action.value||'无附加参数')+
        (action.block?' · 块 '+action.block:'')).join('\n')));
      result.append(detail);
      if(staff()){
        const input=el('input');input.placeholder='填写反馈';input.maxLength=600;
        input.value=item.feedback||'';
        const grade=el('input');grade.type='number';grade.min='0';grade.max='100';grade.step='0.5';
        grade.placeholder='成绩 0—100';grade.setAttribute('aria-label','教师评分');
        if(item.grade!==null)grade.value=item.grade;
        result.append(grade,input,button('保存反馈',async()=>{
          await iot('feedback',{id:row.id,student_id:item.student_id,feedback:input.value,grade:grade.value===''?null:Number(grade.value)});await loadTasks();
        }));
      }
      card.append(result);
    }
    return card;
  }):[el('p','当前没有可见的物联网教学任务。')]));
}
const desk=$('classroom-tools');
const classKey=()=> 'smartedu.iot.class.'+user.id;
let classRequest=0;
function searchField(hint){
  const field=el('input');
  field.type='search';
  field.placeholder=hint;
  field.setAttribute('aria-label',hint);
  field.autocomplete='off';
  return field;
}
function toolbar(...items){
  const bar=el('div','','desk-bar');
  bar.append(...items);
  return bar;
}
function primary(label,action){
  const control=button(label,action);
  control.className='primary';
  return control;
}
function classroomDialog(title,context){
  const dialog=el('dialog','','desk-modal');
  dialog.setAttribute('aria-label',title);
  const body=el('div','','desk-body');
  const close=button('关闭',()=>dialog.close());
  dialog.append(toolbar(el('h2',title),close),el('p',context,'desk-caption'),body);
  dialog.onclose=()=>dialog.remove();
  document.body.append(dialog);
  dialog.showModal();
  return {dialog,body,close};
}
function dialogForm(panel,fields,submitText,send,danger=false){
  const {dialog,body,close}=panel;
  const form=el('form');
  form.autocomplete='off';
  for(const [key,title,type='text',initial='',limit=80] of fields){
    const label=el('label',title);
    const field=el(Array.isArray(type)?'select':'input');
    field.name=key;
    field.required=true;
    if(Array.isArray(type)){
      field.append(...type.map(([value,label])=>option(label,value)));
    }else{
      field.type=type;
      field.maxLength=limit;
      field.autocomplete=type==='password'?'new-password':'off';
      if(type==='password')field.minLength=12;
      if(key==='username'){
        field.pattern='[A-Za-z0-9][A-Za-z0-9_.\\-]*';
        field.title='以数字或字母开头，允许数字、字母、点、下划线和短横线';
      }
      if(key==='username'||type==='password'){
        field.readOnly=true;
        field.onfocus=()=>{field.readOnly=false;};
      }
      field.value=initial;
    }
    field.oninput=()=>field.setCustomValidity('');
    label.append(field);
    form.append(label);
  }
  const error=el('p','','desk-error');
  error.setAttribute('role','alert');
  const submit=el('button',submitText,danger?'desk-danger':'primary');
  submit.type='submit';
  form.append(error,submit);
  body.append(form);
  form.onsubmit=async event=>{
    event.preventDefault();
    if(submit.disabled)return;
    const data=values(form);
    for(const [key,value] of Object.entries(data)){
      if(!value.trim()||key==='username'&&value.toLowerCase()===user.username.toLowerCase()){
        const field=form.elements[key];
        field.setCustomValidity(value.trim()?'请输入新账号，不能使用当前登录账号':'请填写此项');
        field.reportValidity();
        return;
      }
    }
    error.textContent='';
    close.disabled=submit.disabled=true;
    dialog.oncancel=e=>e.preventDefault();
    submit.textContent='正在保存…';
    try{
      const result=await send(data);
      dialog.close();
      await loadClassroom(result?.selected,submitText+'成功');
    }catch(err){
      const message=errorMessage(err);
      const field=form.elements[/密码/.test(message)?'password':/账号/.test(message)?'username':'title'];
      if(field){
        field.setCustomValidity(message);
        field.reportValidity();
      }
      error.textContent=message;
    }finally{
      close.disabled=submit.disabled=false;
      dialog.oncancel=null;
      submit.textContent=submitText;
    }
  };
  return form;
}
const nameField=value=>['name','姓名','text',value,50];
const accountField=['username','账号','text','',40];
const passwordField=['password','新密码（12 至 128 位）','password','',128];
function classSettings(room){
  const panel=classroomDialog(room?'班级设置':'新建班级',room?.title||'物联网教学课程');
  const change=(operation,data)=>iot('classroom-class',{operation,class_id:room?.id,...data});
  dialogForm(panel,[['title','班级名称','text',room?.title]],room?'保存班级名称':'创建班级',async data=>{
    const result=await change(room?'rename':'create',data);
    return {selected:room?.id||result.id};
  });
  if(room){
    const remove=button('删除空班级',()=>{
      panel.dialog.close();
      const confirmPanel=classroomDialog('确认删除空班级？','将删除「'+room.title+'」。有成员、任务或终端的班级需保留。');
      dialogForm(confirmPanel,[],'确认删除',()=>change('delete'),true);
    });
    remove.className='desk-danger';
    panel.body.append(remove);
  }
}
function addStudent(room,data,members){
  const panel=classroomDialog('添加学生',room.title);
  const create=button('创建新账号',()=>switchMode(false));
  const enroll=button('加入已有学生',()=>switchMode(true));
  const tabs=toolbar(create,enroll);
  const send=(operation,fields)=>iot('classroom-student',{class_id:room.id,operation,...fields});
  function switchMode(existing){
    if(panel.body.querySelector('button[type=submit]:disabled'))return;
    create.setAttribute('aria-pressed',String(!existing));
    enroll.setAttribute('aria-pressed',String(existing));
    panel.body.replaceChildren(tabs);
    if(!existing){
      dialogForm(panel,[accountField,nameField(''),passwordField],'创建并加入',v=>send('create',v));
      return;
    }
    const ids=new Set(members.map(row=>row.id));
    const options=data.eligible.filter(row=>!ids.has(row.id)).map(row=>[row.username,row.name+' · '+row.username]);
    if(!options.length){
      panel.body.append(el('p','暂无可加入的学生，请创建新账号或联系管理员分配。'));
      return;
    }
    const search=searchField('搜索已有学生姓名或账号');
    panel.body.append(search);
    const form=dialogForm(panel,[['username','选择学生',options]],'加入本班',v=>send('enroll',v));
    search.oninput=()=>{
      const rows=options.filter(([,label])=>label.toLowerCase().includes(search.value.trim().toLowerCase()));
      form.elements.username.replaceChildren(...rows.map(([value,label])=>option(label,value)));
      if(!rows.length)form.elements.username.append(option('没有匹配的学生',''));
    };
  }
  switchMode(false);
}
async function studentHistory(room,student){
  const {body}=classroomDialog('学习记录与成绩',room.title+' · '+student.name);
  body.append(el('p','正在读取班级任务…'));
  try{
    const rows=(await iot('tasks')).filter(row=>row.class_id===room.id&&(!row.student_id||row.student_id===student.id));
    body.replaceChildren();
    if(!rows.length)body.append(el('p','本班暂无分配给该学生的任务。'));
    for(const row of rows){
      const work=row.submissions.find(s=>s.student_id===student.id);
      const progress=row.progress?.find(s=>s.student_id===student.id);
      const section=el('details');
      const state=work?(work.grade==null?'待评分':work.grade+' 分'):progress?progress.progress+'/'+progress.total+' 步':'未提交';
      section.append(el('summary',row.title+' · '+state),el('p',systemName(row.system)+' · '+labById(row.lab).title));
      if(progress)section.append(el('p','已核验 '+progress.progress+'/'+progress.total+' 步 · '+progress.updated));
      if(work)section.append(el('p',work.result.report||'未填写文字报告'),el('p',work.feedback||'等待教师反馈'));
      body.append(section);
    }
  }catch(error){body.replaceChildren(el('p',errorMessage(error),'desk-error'));}
}
function studentMenu(room,student){
  const context=student.name+' · '+student.username+' · '+room.title;
  const panel=classroomDialog('学生操作',context);
  const action=(text,run)=>button(text,()=>{panel.dialog.close();return run();});
  panel.body.append(action('查看学生资料',()=>{
    const {body}=classroomDialog('学生资料',room.title);
    body.append(el('p','姓名　'+student.name),el('p','账号　'+student.username),el('p','学生账号 · '+(student.active?'启用':'停用')));
  }),action('学习记录与成绩',()=>studentHistory(room,student)));
  if(!room.course.startsWith('物联网'))return;
  const change=(operation,fields)=>iot('classroom-student',{operation,class_id:room.id,student_id:student.id,...fields});
  panel.body.append(action('编辑学生姓名',()=>{
    dialogForm(classroomDialog('编辑学生姓名',context),[nameField(student.name)],'保存姓名',v=>change('rename',v));
  }),action('移出当前班级',()=>{
    dialogForm(classroomDialog('确认移出当前班级？',context+'。保留学生账号及全部历史学习记录。'),[],'确认移出',()=>change('remove'),true);
  }));
}
function accountDirectory(data){
  const panel=classroomDialog('账号管理','仅管理员可修改账号状态、资料和密码。');
  const search=searchField('搜索教师或学生');
  const list=el('div','','desk-list');
  const roles=[['teacher','教师'],['student','学生']];
  function manage(row){
    panel.dialog.close();
    const context=row.name+' · '+row.username;
    const edit=classroomDialog('账号设置',context);
    const change=(title,fields,route,extra={})=>{
      edit.dialog.close();
      dialogForm(classroomDialog(title,context),fields,'确认'+title,v=>auth(route,{id:row.id,...extra,...v}),route==='user-status'&&row.active);
    };
    edit.body.append(button('修改姓名',()=>change('修改姓名',[nameField(row.name)],'user-profile')),
      button('重置密码',()=>change('重置密码',[passwordField],'user-password-reset')),
      button(row.active?'停用账号':'启用账号',()=>change(row.active?'停用':'启用',[],'user-status',{role:row.role,active:Number(!row.active)})));
  }
  function filter(){
    list.replaceChildren();
    for(const row of data.accounts.filter(row=>matches(row,search.value))){
      const item=button((row.role==='teacher'?'教师':'学生')+' · '+row.name+' · '+row.username+' · '+(row.active?'启用':'停用'),()=>manage(row));
      item.disabled=data.protected.includes(row.id);
      list.append(item);
    }
    if(!list.childElementCount)list.append(el('p','没有匹配的账号'));
  }
  panel.body.append(primary('创建账号',()=>{
    panel.dialog.close();
    dialogForm(classroomDialog('创建账号','选择账号角色'),[['role','角色',roles],accountField,nameField(''),passwordField],'创建账号',v=>auth('users',v));
  }),search,list);
  search.oninput=filter;
  filter();
}
function matches(row,query){
  return (row.name+' '+row.username).toLowerCase().includes(query.trim().toLowerCase());
}
function reviewApplications(requests){
  const panel=classroomDialog('注册审核','审核通过后，将初始密码单独告知申请人。');
  for(const entry of requests){
    const title=(entry.role==='student'?'学生':'教师')+' · '+entry.name+'（'+entry.username+'）';
    const review=decision=>{
      const approve=decision==='approved';
      panel.dialog.close();
      dialogForm(classroomDialog(approve?'确认开通账号':'驳回申请',title+' · '+entry.class_name),
        approve?[passwordField]:[],approve?'开通账号':'驳回申请',
        values=>iot('classroom-review',{id:entry.id,decision,...values}),!approve);
    };
    const approve=button('审核通过',()=>review('approved'));
    approve.disabled=entry.role==='student'&&!entry.class_id;
    panel.body.append(el('strong',title),el('p',entry.class_name+(approve.disabled?' · 请核对班级名称是否唯一':'')),
      toolbar(approve,button('驳回',()=>review('rejected'))));
  }
}
function drawClassroom(data,selected){
  const students=new Map(data.roster.map(row=>[row.id,row]));
  const stats=$('desk-stats');
  stats.replaceChildren();
  for(const [title,count] of [['班级',data.classes.length],['学生',students.size],['启用学生账号',[...students.values()].filter(s=>s.active).length]]){
    const metric=el('div');
    metric.append(el('strong',String(count)),el('span',title));
    stats.append(metric);
  }
  if(data.applications?.length)stats.append(button('注册审核（'+data.applications.length+'）',()=>reviewApplications(data.applications)));
  if(user.role==='admin')stats.append(button('账号管理',()=>accountDirectory(data)));
  $('classroom-role').textContent=(data.demo?'体验环境 · 演示数据　':'')+(user.role==='admin'?'管理员':'任课教师')+' · '+user.name;
  const sidebar=el('aside','','desk-card');
  const main=el('section','','desk-card');
  desk.replaceChildren(sidebar,main);
  const search=searchField('搜索班级');
  const list=el('div','','desk-list');
  const settings=button('班级设置',()=>classSettings(current));
  sidebar.append(toolbar(el('h2','我的班级'),button('新建班级',()=>classSettings(null))),search,list,settings);
  let current=data.classes.find(c=>c.id===selected)||
    data.classes.find(c=>c.course.startsWith('物联网'))||data.classes[0];
  const rosters=new Map(data.classes.map(c=>[c.id,[]]));
  for(const row of data.roster)rosters.get(row.class_id)?.push(row);
  function drawList(){
    list.replaceChildren();
    for(const room of data.classes.filter(c=>c.title.toLowerCase().includes(search.value.trim().toLowerCase()))){
      const item=button('',()=>{current=room;render();});
      item.append(el('span',room.title),el('small',rosters.get(room.id).length+' 人'));
      item.setAttribute('aria-pressed',String(current===room));
      list.append(item);
    }
    if(!list.childElementCount)list.append(el('p',data.classes.length?'没有匹配的班级':'暂无班级'));
    settings.hidden=!current?.course.startsWith('物联网');
  }
  function render(){
    drawList();
    if(!current){
      main.replaceChildren(el('h2','还没有班级'),el('p','在左侧新建班级后即可添加学生。'));
      return;
    }
    sessionStorage.setItem(classKey(),current.id);
    const members=rosters.get(current.id);
    const heading=toolbar(el('h2',current.title),el('small',current.course+' · '+members.length+' 人'));
    const query=searchField('搜索学生姓名或账号');
    const tools=toolbar(query);
    if(current.course.startsWith('物联网'))tools.append(primary('添加学生',()=>addStudent(current,data,members)));
    else tools.append(el('small','共享班级，请在所属课程管理名单'));
    const table=el('table');
    const header=table.createTHead().insertRow();
    for(const title of ['学生姓名','学生账号','账号状态','操作'])header.append(el('th',title));
    const rows=table.createTBody();
    const scroll=el('div','','desk-scroll');
    scroll.append(table);
    const footer=toolbar();
    main.replaceChildren(heading,tools,scroll,footer);
    let page=1;
    const size=10;
    function pageRows(){
      const filtered=members.filter(s=>matches(s,query.value));
      rows.replaceChildren();
      for(const student of filtered.slice((page-1)*size,page*size)){
        const row=rows.insertRow();
        const title=el('strong',student.name);
        const identity=row.insertCell();
        identity.append(title,el('small',student.username,'desk-mobile-user'));
        row.insertCell().textContent=student.username;
        row.insertCell().append(el('span',student.active?'启用':'停用',student.active?'desk-active':''));
        const menu=button('操作 ▾',()=>studentMenu(current,student));
        menu.setAttribute('aria-label',student.name+'的操作');
        row.insertCell().append(menu);
      }
      if(!filtered.length){
        const cell=rows.insertRow().insertCell();
        cell.colSpan=4;
        cell.textContent=members.length?'没有匹配的学生，请检查姓名或账号。':'本班暂无学生';
      }
      scroll.scrollTop=0;
      footer.replaceChildren(el('small','共 '+filtered.length+' 名学生'));
      if(filtered.length>size){
        const prev=button('上一页',()=>{page--;pageRows();});
        const next=button('下一页',()=>{page++;pageRows();});
        prev.disabled=page===1;
        next.disabled=page*size>=filtered.length;
        footer.append(toolbar(prev,el('span',page+' / '+Math.ceil(filtered.length/size)),next));
      }
    }
    query.oninput=()=>{page=1;pageRows();};
    pageRows();
  }
  search.oninput=drawList;
  render();
}
async function loadClassroom(selected=Number(sessionStorage.getItem(classKey())),message=''){
  const ticket=++classRequest;
  const status=$('classroom-status');
  status.textContent='正在加载班级和学生…';
  desk.inert=true;
  try{
    const data=await iot('classroom');
    if(ticket!==classRequest)return;
    drawClassroom(data,selected);
    status.textContent=message;
  }catch(error){
    if(ticket!==classRequest)return;
    desk.replaceChildren(button('重新加载',()=>loadClassroom(selected)));
    $('desk-stats').replaceChildren();
    status.textContent=(message?message+'，':'')+'名单加载失败，'+errorMessage(error);
  }finally{
    if(ticket===classRequest)desk.inert=false;
  }
}
let code;
let sourceSelection=0;
async function mountBusiness(id){
  const target=$(id);
  if(target.childElementCount){
    for(const active of target.querySelectorAll('[data-case][aria-pressed=true]'))active.click();
    return;
  }
  try{
    const {mountCases}=await import('./business.js');
    mountCases(target,{iot,el,button,user,errorMessage});
  }catch(error){
    report(error);
  }
}
function renderRfid(){
  mountBusiness('rfid-cases');
  import('./rfid-lab.js').then(({mountRfid})=>mountRfid({iot,user,el,button,errorMessage})).catch(report);
  const protocol=$('rfid-protocol').value,query=$('rfid-search').value.trim().toLowerCase();
  const lessons=catalog.labs.filter(row=>supported(row,'rfid')&&(!protocol||row.protocol===protocol)&&row.title.toLowerCase().includes(query));
  $('rfid-scope').textContent='当前 '+lessons.length+' 项软件实验。五种教学协议已接入，ISO 18000-3 原理板及硬件信号测量需实物资料与现场核验。';
  if(!lessons.length){
    $('rfid-lessons').replaceChildren(el('p','当前筛选下没有实验，请调整协议或搜索词。'));
    return;
  }
  $('rfid-lessons').replaceChildren(...lessons.map(row=>{
    const card=el('article','','task');card.append(el('h2',row.title),el('p',row.protocol+' · '+row.principle),
      button('进入RFID实验',()=>openLab(row.id,null,null,'rfid')));
    return card;
  }));
}
$('rfid-protocol').onchange=renderRfid;$('rfid-search').oninput=renderRfid;
function renderDevelopment(){
  const protocol=$('development-protocol').value,query=$('development-search').value.trim().toLowerCase();
  const rows=catalog.labs.filter(row=>(!protocol||row.protocol===protocol)&&row.title.toLowerCase().includes(query));
  $('code-labs').replaceChildren(...rows.map(row=>button(row.title,()=>openLab(row.id,null,null,'development'))));
  if(!rows.length)$('code-labs').append(el('p','当前筛选下没有实验，请调整类别或搜索词。'));
}
$('development-protocol').onchange=renderDevelopment;$('development-search').oninput=renderDevelopment;
async function loadLearning(){
  $('my-results').replaceChildren(el('p','正在读取我的课程与成绩…'));
  const data=await iot('my-learning').catch(error=>{
    $('my-results').replaceChildren(el('p','成绩读取失败，'+errorMessage(error)));
    throw error;
  });
  $('my-courses').replaceChildren(el('h2','我的班级与课程'),...data.classes.map(row=>el('p',row.title+(row.course?' · '+row.course:''))));
  if(!data.classes.length)$('my-courses').append(el('p','当前账号尚未加入班级，请联系任课教师。'));
  const search=searchField('搜索课程、任务或实验');
  const cards=data.tasks.map(row=>{
    const card=el('article','','task');
    card.append(el('h2',row.title),el('p',systemName(row.system)),button(staff()?'预览实验':'打开实验',()=>openAssignment(row)));
    if(!row.submissions.length)card.append(el('p','尚未提交报告。'));
    for(const item of row.submissions)card.append(el('p',(item.grade===null?'等待教师评分':'教师评分 '+item.grade+' / 100')+' · '+(item.feedback||'等待教师反馈')));
    return card;
  });
  const results=el('section');
  $('my-results').replaceChildren(search,results);
  function filter(){
    const rows=cards.filter((card,index)=>{
      const task=data.tasks[index];
      return [task.title,task.class_name,systemName(task.system),labById(task.lab).title].some(
        text=>text.toLowerCase().includes(search.value.trim().toLowerCase()));
    });
    results.replaceChildren(...rows);
    if(!rows.length)results.append(el('p',cards.length?'没有匹配的任务。':'暂无教学任务。'));
  }
  search.oninput=filter;
  filter();
}
let currentLanguage='Python';
function clientExamples(language){
  const python=catalog.python_cases||[];
  if(language==='Python')return python;
  const examples=[];
  function reuse(key,command=key){
    const original=python.find(row=>row.case===key);
    if(original)examples.push({...original,case:command});
  }
  function add(command,lab,...steps){
    const actions=steps.map(step=>typeof step==='string'?{op:step}:step);
    examples.push({case:command,lab,actions});
  }
  const value=(op,value)=>({op,value});
  const writeText=language==='C#'?'CSharp':language==='Java'?'JAVA':'LAB15693';
  add('15693-serial','e03-09','open','inventory',value('write',writeText),'read','close');
  if(language==='Android'){
    reuse('environment-monitor');
    reuse('discover');
    reuse('set-sensor');
    reuse('agriculture-controls');
    add('lf-layout','e01-02','layout','read',value('write','DENIED'));
    add('hf-a','e02-03',{op:'read',block:1},'inventory',value('authorize','demo'),
        {op:'write',block:1,value:'LAB14443'},{op:'read',block:1});
    add('hf-v','e03-10','open',{op:'write',block:1,value:'LAB15693'},{op:'lock',block:1},
        {op:'write',block:1,value:'DENIED'},{op:'security',block:1},'close');
    add('uhf','e04-05','inventory',value('select','TRAINING-01'),
        {op:'write',block:1,value:'LABUHF'},{op:'read',block:1});
    add('active','e05-06','read_tag_config',value('set_tag_config','1250'),'read_tag_config');
    return examples;
  }
  const csharp=language==='C#';
  reuse('125k-serial','lf-serial');
  reuse('14443-serial');
  reuse('14443-sleep','14443-quiet');
  add('14443-auth','e02-10',value('authorize','invalid'),value('authorize','demo'));
  add('14443-data','e02-11',value('authorize','demo'),value('write','Card23'),'read');
  reuse('14443-wallet',csharp?'wallet':'hf-wallet');
  add('15693-channels','e03-05',value('channel',2),'inventory',value('channel',1),'inventory');
  add(csharp?'15693-lock':'15693-block-lock','e03-10','open',value('write','LAB'),'lock',value('write','TEST'),'security','close');
  add(csharp?'15693-afi':'15693-lock','e03-14','open',value('afi',34),'lock_afi',value('afi',35),'system_info','close');
  add('15693-dsfid','e03-15','open',value('dsfid',4),'lock_dsfid',value('dsfid',5),'system_info','close');
  add('15693-info','e03-13','open','inventory','system_info','close');
  if(csharp)reuse('15693-security-range','15693-security');
  else add('15693-blocks','e03-22','lock','security',value('security_range',4));
  reuse('15693-serial','15693-all');
  add('uhf-serial','e04-11','open','inventory',value('select','TRAINING-01'),value('write','UHF'),'read','close');
  reuse('24g-serial','active-serial');
  reuse('24g-data','active-data');
  for(const key of ['gateway','relay','display','infrared','vibration','beam'])reuse(key);
  reuse('environment-monitor','environment');
  if(csharp){
    reuse('14443-label','scan');
    add('flags','e02-13',value('authorize','demo'),'flag');
    add('15693-blocks','e03-16','open','lock',value('security_range',4),{op:'security_range',block:7,value:2},'close');
    add('access','e01-01','present_card','grant_card','present_card','relock_door');
    add('parking','e04-01','gate_entry','gate_entry','gate_exit','gate_report');
    add('attendance','e05-01','register_badge','record_checkin','record_checkin','record_checkout','attendance_report');
  }else{
    reuse('agriculture');
    add('agriculture-manual','e06-18','connect','sample','read_actuators',value('set_actuator','ventilation=on'),
        'irrigate','sample','read_actuators',value('set_actuator','ventilation=off'),value('set_actuator','irrigation=off'),'read_actuators');
  }
  return examples;
}
function developmentTitle(lab, example){
  const purpose={
    '15693-afi-lock':'应用族标识设置与锁定',
    '15693-dsfid-lock':'数据存储格式标识设置与锁定',
    'agriculture':'智能农业采集与喷灌',
    'agriculture-manual':'智能农业手动控制',
    'agriculture-controls':'五类农业执行器控制',
    'read-sensor':'相对湿度回读',
    'environment-monitor':'环境监控四通道采集',
    'environment':example.lab==='e06-02'?'温湿度数据采集':'环境监控四通道采集',
    '15693-serial':example.lab==='e03-07'?'读写器接口与寻卡':'寻卡与数据读写',
    '15693-all':'读写器接口与寻卡',
    '15693-lock':example.lab==='e03-10'?'数据块锁定与写入拒绝':'应用族标识设置与锁定',
    '15693-afi':example.lab==='e03-14'?'应用族标识设置与锁定':'应用族标识设置',
    '15693-dsfid':example.lab==='e03-15'?'数据存储格式标识设置与锁定':'数据存储格式标识设置',
    '24g-data':'有源标签数据读写',
    'active-data':'有源标签数据读写',
    'active':'有源标签广播间隔设置与回读',
    'parking':'停车场车辆进出与重复入场检查',
  };
  const title=purpose[example.case]||lab.title.replace(/开发实验C#$/,'开发实验');
  return lab.protocol+' · '+title;
}
function showClientCases(language){
  const examples=clientExamples(language);
  $('client-lessons').hidden=!examples.length;
  $('case-description').textContent='载入客户端使用的操作序列，修改输入后点击“执行操作序列”，根据回读填写报告。';
  $('client-cases').replaceChildren(...examples.map(example=>{
    const lab=labById(example.lab);
    const title=developmentTitle(lab,example)+' · '+example.actions.length+' 步';
    const entry=button(title,()=>openLab(lab.id,null,null,'development',example));
    entry.dataset.example=example.case;
    return entry;
  }));
}
function showCode(language){
  currentLanguage=language;
  $('code-cases').hidden=language!=='C#';
  if(language==='C#')mountBusiness('code-cases');
  showClientCases(language);
  for(const item of $('languages').children)item.setAttribute('aria-pressed',String(item.textContent===language));
  const entries=code?.filter(item=>item.language===language)||[];
  $('code-files').replaceChildren(...entries.map(item=>button(item.name,()=>openSource(item).catch(report))));
  if(entries.length){
    const guide=entries.find(item=>item.url.endsWith('/android-guide'))
      ||entries.find(item=>item.url.endsWith('guide')||item.url.endsWith('specialty'));
    openSource(guide||entries[0]).catch(report);
  }
  else{
    $('code-title').textContent=language;$('source').textContent='';
    $('code-status').textContent='本轮尚无已接入的运行源码。';$('code-download').hidden=true;
  }
}
function javaPractice(){
  const panel=el('section','','java-practice');
  const cases=clientExamples('Java');
  function launchExample(key,title){
    const example=cases.find(row=>row.case===key);
    const entry=button(title,()=>{
      openLab(example.lab,null,null,'development',example);
      requestAnimationFrame(()=>$('run-actions').focus());
    });
    entry.className='primary';
    return entry;
  }
  const actions=el('div','','actions');
  actions.append(launchExample('agriculture','采集与喷灌'),
    launchExample('agriculture-manual','通风与喷灌控制'),
    launchExample('15693-serial','RFID 寻卡与读写'));
  panel.append(el('h3','在线实操'),el('p','选择案例后点击“执行操作序列”，在实验日志中查看模拟设备的回读。'),actions);

  const controls=el('form','','actions');
  const label=el('label','自动喷灌阈值（%）');
  const input=el('input');
  Object.assign(input,{type:'number',min:1,max:100,step:1,required:true,value:35});
  label.append(input);
  const run=el('button','运行自动喷灌');
  run.type='submit';
  const feedback=el('output');
  feedback.setAttribute('aria-live','polite');
  controls.append(label,run,feedback);
  controls.onsubmit=async event=>{
    event.preventDefault();
    if(run.disabled)return;
    run.disabled=input.disabled=true;
    feedback.textContent='正在读取模拟网关…';
    try{
      feedback.textContent=await irrigationTrial(input.valueAsNumber);
    }catch(error){
      feedback.textContent=errorMessage(error);
    }finally{
      run.disabled=input.disabled=false;
    }
  };
  panel.append(controls);
  const sources=el('div','','actions');
  for(const [file,title] of [['ConcurrentSampling.java','并发采样源码'],['GatewayLab.java','网关与喷灌源码'],['JavaBasics.java','Java 基础源码']]){
    const resource=code.find(row=>row.language==='Java'&&row.file===file);
    if(resource)sources.append(button(title,()=>openSource(resource)));
  }
  panel.append(el('h3','本机 Java 实验'),el('p','查看并下载源码，在安装 JDK 17 的电脑上编译运行。'),sources);
  return panel;
}

async function irrigationTrial(threshold){
  // 与 GatewayLab 一致，每次请求从初始状态回放，先采样再决定是否喷灌。
  const start=[{op:'connect'},{op:'sample'}];
  const read=async actions=>{
    const {events}=await iot('run',{lab:'e06-18',actions});
    if(events.length!==actions.length||events.some((row,i)=>!row.ok||row.operation!==actions[i].op)){
      throw Error('模拟网关返回的操作记录不完整，请重新采样。');
    }
    return events.map(row=>row.result);
  };
  const initial=(await read(start))[1].moisture_pct;
  if(!Number.isFinite(initial)||initial<0||initial>100)throw Error('土壤湿度读数异常，请重新采样。');
  const water=initial<threshold;
  const state={op:'read_actuators'};
  const sequence=water
    ?[...start,{op:'irrigate'},state,{op:'sample'},{op:'set_actuator',value:'irrigation=off'},state]
    :[...start,state,{op:'sample'}];
  const rows=await read(sequence);
  const samples=rows.filter((_,i)=>sequence[i].op==='sample');
  const switches=rows.filter((_,i)=>sequence[i].op==='read_actuators');
  const final=samples[1].moisture_pct;
  if(samples[0].moisture_pct!==initial||!Number.isFinite(final)||final<0||final>100||
     switches[0].actuators?.irrigation!==water||switches.at(-1).actuators?.irrigation!==false){
    throw Error('模拟网关的湿度或喷灌开关回读异常，请重新运行。');
  }
  return '阈值 '+threshold+'% · 土壤湿度 '+initial+'% → '+final+'% · '+(water?'已喷灌并关闭':'未低于阈值，保持关闭');
}
async function openSource(item){
  const selection=++sourceSelection;
  $('code-title').textContent=item.name;
  $('code-status').textContent=item.status;
  $('source').classList.remove('guide');
  $('source').replaceChildren();
  $('code-download').hidden=true;
  if(item.video){
    const player=el('video');
    player.src=item.url;
    player.controls=true;
    player.playsInline=true;
    player.style.maxWidth='100%';
    player.style.maxHeight='calc(65vh - 32px)';
    player.style.display='block';
    player.style.margin='0 auto';
    $('code-title').textContent=item.name;
    $('code-status').textContent=item.status;
    $('source').replaceChildren(player);
    $('code-download').href=item.url;
    $('code-download').download=item.file;
    $('code-download').hidden=false;
    return;
  }
  if(item.binary){
    $('code-title').textContent=item.name;$('code-status').textContent=item.status;
    $('source').textContent='';
    $('code-download').href=item.url;
    $('code-download').download=item.file;
    $('code-download').hidden=false;
    return;
  }
  let response;
  try{response=await fetch(item.url);}
  catch{
    if(selection===sourceSelection)$('code-status').textContent='资源连接中断，请重新选择该资源。';
    return;
  }
  if(!response.ok){
    if(selection===sourceSelection)$('code-status').textContent='资源读取失败（HTTP '+response.status+'），请稍后重新选择。';
    return;
  }
  const output=await response.text();
  if(selection!==sourceSelection)return;
  $('code-title').textContent=item.name;$('code-status').textContent=item.status;
  const pre=$('source');pre.replaceChildren();
  if(item.file.endsWith('.md')){
    pre.classList.add('guide');
    if(item.url==='/portal/source/java-guide')pre.append(javaPractice());
    let code=null;
    for(const line of output.split(/\r?\n/)){
      if(line.startsWith('```')){
        code=code?null:el('pre');
        if(code)pre.append(code);
      }else if(code){
        code.append(document.createTextNode(line+'\n'));
      }else if(line.trim()){
        const heading=line.match(/^(#{1,4})\s+/);
        const node=el(heading?'h3':'p');
        const text=line.replace(/^#{1,4}\s+/,'').replace(/^[-*] /,'• ');
        for(const token of text.split(/(`[^`]+`|\*\*.+?\*\*)/g)){
          if(token.startsWith('`'))node.append(el('code',token.slice(1,-1)));
          else if(token.startsWith('**'))node.append(el('strong',token.slice(2,-2)));
          else node.append(document.createTextNode(token));
        }
        pre.append(node);
      }
    }
  }else for(const piece of output.split(/(\b(?:def|import|from|return|class|if|else|for|public|static|void|new)\b)/g)){
    pre.append(/^(def|import|from|return|class|if|else|for|public|static|void|new)$/.test(piece)?el('span',piece,'source-keyword'):document.createTextNode(piece));
  }
  if(item.file==='ConcurrentSampling.java'){
    $('code-status').textContent='下载源码后在文件所在目录执行 javac -encoding UTF-8 ConcurrentSampling.java，再执行 java ConcurrentSampling --gui，在窗口点击“开始模拟采样”。';
  }
  pre.scrollTop=0;
  $('code-download').href=item.url;
  $('code-download').download=item.file;
  $('code-download').hidden=false;
}
const modelSubjects={iot:'物联网',pharma:'药物制剂',hospital:'宠物医院'};

async function reviewModels(subject){
  const prefix='/portal/review-models/';
  const {dialog,body}=classroomDialog(modelSubjects[subject]+' · 三维成果',
    '拖动旋转，滚轮缩放。中文名称来自交付属性，专业内容及材质外观待审。');
  dialog.classList.add('model-review');
  const status=el('p','正在读取配套清单…');
  status.setAttribute('role','status');
  body.append(status);
  let rows;
  try{
    rows=(await request(prefix+'catalog')).filter(row=>row.subject===subject);
  }catch(error){
    status.textContent=errorMessage(error);
    return;
  }
  if(!dialog.open)return;
  if(!rows.length){
    status.textContent='当前账号暂无该专业可查看的三维成果。';
    return;
  }
  rows.sort((a,b)=>Number(Boolean(b.view))-Number(Boolean(a.view)));
  const search=el('input');
  search.type='search';
  search.placeholder='搜索模型或分类';
  search.setAttribute('aria-label',search.placeholder);
  const picker=el('select');
  picker.setAttribute('aria-label','选择三维成果');
  const stage=el('div','','review-stage');
  const view=el('a','查看 Maya 视口');
  view.target='_blank';
  view.rel='noopener';
  const details=el('p');
  const downloadIndex=button('下载本专业清单',()=>{
    const fields=['分类','名称','网格数','已命名网格','关键帧','材质核查','GLB SHA-256'];
    const values=rows.map(r=>[r.group,r.name,r.meshes,r.named,r.frames,r.materials,r.sha256]);
    const csv=[fields,...values].map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n');
    const link=el('a');
    link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));
    link.download=modelSubjects[subject]+'三维成果清单.csv';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),2000);
  });
  let release,revision=0;
  function clear(){
    revision++;
    release?.();
    release=null;
    stage.replaceChildren();
    view.hidden=true;
    details.textContent='';
  }
  dialog.addEventListener('close',clear,{once:true});
  async function preview(){
    clear();
    const current=revision;
    const row=rows.find(r=>r.file===picker.value);
    stage.hidden=!row;
    if(!row){
      status.textContent='没有匹配的模型，请调整关键词。';
      return;
    }
    details.textContent=row.name+' · 已命名网格 '+row.named+' / '+row.meshes+' · 关键帧 '+row.frames+' · 材质节点'+row.materials;
    if(row.view){
      view.href=prefix+row.view;
      view.hidden=false;
    }
    status.textContent='正在加载 '+row.name+'…';
    const host=el('div');
    stage.append(host);
    try{
      const {showModel}=await import('/portal/model-view.js');
      if(current!==revision)return;
      const dispose=await showModel(host,prefix+row.file);
      if(current!==revision||!dialog.open)return dispose();
      release=dispose;
      status.textContent='当前匹配 '+picker.length+' / '+rows.length+' 套';
    }catch(error){
      if(current===revision){
        status.replaceChildren('三维预览加载失败，请检查网络和浏览器图形加速。',button('重试',preview));
      }
    }
  }
  function filter(){
    const term=search.value.trim().toLowerCase();
    const found=rows.filter(row=>(row.group+row.name).toLowerCase().includes(term));
    const previous=picker.value;
    picker.replaceChildren(...found.map(r=>option(r.group+' · '+r.name,r.file)));
    if(found.some(r=>r.file===previous)&&stage.querySelector('canvas')){
      picker.value=previous;
      status.textContent='当前匹配 '+found.length+' / '+rows.length+' 套';
    }else preview();
  }
  let timer;
  search.oninput=()=>{
    clearTimeout(timer);
    timer=setTimeout(filter,300);
  };
  dialog.addEventListener('close',()=>clearTimeout(timer),{once:true});
  picker.onchange=preview;
  body.replaceChildren(toolbar(search,picker,downloadIndex),stage,toolbar(status,view),details);
  filter();
}

function renderOverview(publicReview,demo){
  const groupList=$('outcome-list');
  const select=$('outcome-scope');
  const keyword=$('outcome-keyword');
  const teacher=staff();
  const observer=user.role==='reviewer';
  const groups=[
    ['采购包一 · 物联网',[
      ['拓扑仿真与设备认知','#topology','拖入设备，点选两端端口连线，运行桌面查看回读。'],
      ['基础实验','#lab','按设备分组选择实验，执行操作并核对通信反馈。'],
      ['应用开发','#code','选择 Python、C#、Java 或 Android，执行案例、查看指导和下载教学源码。'],
      ['RFID 实验','#rfid','按协议选择读写实验。实体标签、真实串口及硬件实验需现场联调。'],
      ['Android 原生实训','#code?language=Android','下载 APK、模板和指南，观看导入录像。原生端需在配套电脑上通过 USB 转发连接本地门户。'],
      ['设备设计器实操视频','/portal/source/iot-device-designer-video','观看端口配置、事件回读和工程导入导出。'],
      ['综合开发实训指导','/portal/source/python-integrated','智能农业、校园一卡通与环境监控。'],
    ]],
    ['采购包二 · 药物制剂',[
      ['虚拟工厂与学习报告','/pharma/','选择工艺区，查看导航、设备和本人学习报告。药学教学内容待专业审校。'],
      ...['安瓿清洗、干燥灭菌','小容量注射剂配液、过滤','小容量注射剂拉丝灌封','小容量注射剂灭菌、检漏','口服液灌装','冷冻干燥机使用','中药提取、浓缩'].map((name,index)=>
        [name,'/pharma/#m0'+(index+1),'工位内可看认知短片、普通话教学和连续实操回顾。'+(observer?'练习与考核请使用学生账号。':'选择设备开展练习或考核。')])
    ]],
    ['采购包三 · 宠物医院',[
      ['十一科室漫游','/portal/enter-hospital?view=hospital','切换科室，步行至设备或打开设备信息。'],
      ['设备实训中心','/portal/enter-hospital?view=training','选择科室和设备，查看部件及操作步骤。'],
      ['犬猫解剖','/portal/enter-hospital?view=anatomy-hub','进入犬或猫解剖工作台，切换分层和局部结构。教学模型待兽医审校。'],
      ['医院学习中心','/portal/enter-hospital?view=study',teacher?'此处显示个人学习记录，班级任务请进入医院教学管理。':'查看个人任务、实训记录和反馈。'],
      ['医院教学管理','/portal/enter-hospital?view=teaching','管理课程、班级、教学任务和考核记录。','教师'],
      ['漫游操作帮助','/portal/enter-hospital?view=help','学习切换视角、移动和交互。']
    ]],
    ['教学与评价',[
      ['账号与班级管理','#classroom','选择班级，添加、编辑或移出学生，查阅班级成绩。','教师'],
      ['发布实验任务','#tasks?tool=publish','选择系统、班级、实验及分配对象。','教师'],
      ['实验资源管理','#tasks?tool=resource','新建资源、关联实验、编辑指导。','教师'],
      ['学生实验客户端管理','#tasks?tool=client','登记学生终端名称与地址，查看已配置终端。','教师'],
      ['任务与实验报告','#tasks',teacher?'查看提交详情、评分和反馈。':'打开分配的任务，完成操作后提交报告。','师生'],
      ['我的课程与成绩','#learning','按课程或实验名称查询提交记录和评价。','师生'],
      ['课程知识图谱','#courses','检索课程节点，查看关联资源。'],
      ['岗位图谱与分析','/portal/careers','选择专业和岗位，评估技能差距。']
    ]],
    ['人工智能与示教',[
      ...[['iot','物联网'],['pharma','药物制剂'],['veterinary','宠物医学']].map(([key,name])=>
        [name+'智能体工作室','/portal/studio?subject='+key,'选择知识库、查看工作流。师生可测试召回和模型问答，教师可管理教学文档。']),
      ['AI 教学助手','/index.html?tool=assistant#assistant','使用服务器上的 Ollama 与 Qwen 进行教学问答。','师生'],
      ['移动示教','/portal/teach-media','查看视频源、录像、批注与作业。采集需授权摄像头和麦克风，专用示教仪需现场连接。','师生'],
      ['远程渲染实测画面','/portal/source/remote-class-demo','影像科 CT 操作历史截图。实时流化需配套电脑和可达的媒体网络，Windows 客户端使用本机门户。'],
      ['WebRTC 远程实训','/portal/remote-render','连接隔离渲染服务，选择医院或制药场景。','本机师生'],
      ['校级接口模拟交换','#overview?school=1','查看六类隔离演示数据。正式对接需学校接口和授权。','教师演示'],
      ['MR 与多终端','/portal/enter-hospital','浏览桌面三维场景。MR 头显、学校 GPU 集群和实体终端待现场联调。']
    ]]
  ];
  if(publicReview&&user.reviewModels){
    const examples={iot:'射频识别读写器、电子标签',pharma:'制药工厂、工位、设备与工作人员',hospital:'全院总装、科室、设备及犬猫解剖'};
    const cards=Object.entries(modelSubjects).filter(([key])=>!restricted.includes(key)).map(([key,name])=>
      [name+'三维成果','#overview?models='+key,examples[key]+'。可旋转查看模型、核对网格及下载清单。']);
    groups.unshift(['三维成果与配套清单',cards]);
  }
  select.replaceChildren(option('全部分类',''),...groups.map(([name])=>option(name,name)));
  function filter(){
    const term=keyword.value.trim().toLowerCase();
    groupList.replaceChildren();
    for(const [group,items] of groups){
      if(select.value&&select.value!==group)continue;
      const cards=el('div','','outcome-grid');
      for(const [title,url,detail,role='全部角色'] of items){
        if(blocked(url))continue;
        if(role==='教师演示'&&!demo)continue;
        if(![group,title,detail,role].join(' ').toLowerCase().includes(term))continue;
        const needTeacher=role.startsWith('教师')&&!teacher;
        const locked=needTeacher||role==='师生'&&observer||role==='本机师生'&&(!demo||publicReview||observer);
        const card=el(locked?'article':'a','','outcome-item');
        if(!locked)card.href=url;
        const label=locked?(role==='本机师生'?'需配套现场环境':'请使用'+role+'账号'):role;
        card.append(toolbar(el('h3',title),el('small',label)),el('p',detail));
        cards.append(card);
      }
      if(cards.childElementCount)groupList.append(el('h2',group),cards);
    }
    if(!groupList.childElementCount)groupList.append(el('p','没有匹配的成果，请调整关键词或分类。'));
  }
  keyword.oninput=select.onchange=filter;
  filter();
}
async function schoolPreview(){
  const {body}=classroomDialog('校级接口模拟交换','隔离演示库 · 只读查看');
  const result=el('p');
  const picker=el('select');
  picker.setAttribute('aria-label','交换类别');
  for(const [value,name] of Object.entries({users:'用户',teachers:'教师',classes:'班级',tasks:'任务',statistics:'学习统计',system:'系统'})){
    picker.append(option(name,value));
  }
  body.append(picker,result);
  picker.onchange=async()=>{
    const kind=picker.value;
    result.textContent='正在查询…';
    try{
      const {items}=await request('/api/school-sandbox/'+kind);
      if(picker.value===kind)result.textContent=items.length?items.map(row=>Object.values(row).join(' · ')).join('；'):'尚无该类演示数据';
    }catch(error){result.textContent=errorMessage(error);}
  };
  await picker.onchange();
}
async function route(){
  if(!user)return;
  const key=location.hash.slice(1).split('?')[0];
  const page=['home','overview','topology','lab','code','tasks','courses','classroom','rfid','learning','admin'].includes(key)&&
    !blocked('#'+key)&&(key!=='classroom'||staff())&&(key!=='admin'||user.role==='admin')?key:'home';
  $('alert').hidden=true;
  $('nav').hidden=false;
  for(const label of ['home','overview','topology','lab','code','tasks','courses','classroom','rfid','learning','admin'])$(label+'-panel').hidden=page!==label;
  for(const link of $('nav').children)link.setAttribute('aria-current',link.hash==='#'+page?'page':'false');
  if(page!=='topology'){topologyTask=null;$('topology-assignment').hidden=true;}
  if(page==='home'){
    const visibleTasks=blocked('#tasks')?[]:tasks.length?tasks:await iot('tasks');
    $('home-tasks').hidden=blocked('#tasks');
    if(user.materials)await publishedMaterials();
    $('home-tasks').textContent='当前可见任务 '+visibleTasks.length+' 项';
  }
  const query=new URLSearchParams(location.hash.split('?')[1]);
  if(page==='overview'){
    window.scrollTo(0,0);
    const subject=query.get('models');
    if(user.reviewModels&&Object.hasOwn(modelSubjects,subject)&&!restricted.includes(subject)){
      window.history.replaceState(null,'','#overview');
      await reviewModels(subject);
    }
    if(staff()&&query.get('school')==='1'){
      window.history.replaceState(null,'','#overview');
      await schoolPreview();
    }
  }
  if(page==='tasks'){
    await loadTasks();
    if(restricted.includes('edit')){
      for(const drawer of document.querySelectorAll('#tasks-panel details:has(form)'))drawer.hidden=true;
      for(const control of document.querySelectorAll('#tasks-panel form button[type=submit]'))control.disabled=true;
    }
    const tool=query.get('tool');
    if(staff()&&['publish','resource','client'].includes(tool)){
      const drawer=$(tool==='publish'?'publish-drawer':'iot-'+tool+'-form-drawer');
      drawer.open=true;
      drawer.scrollIntoView({block:'start'});
    }
  }
  if(page==='rfid')renderRfid();
  if(page==='learning')await loadLearning();
  if(page==='classroom'){
    await loadClassroom();
    if(restricted.includes('edit')){
      for(const control of document.querySelectorAll('#classroom-panel button')){
        if(/新建|添加|设置|编辑|删除|移出|操作/.test(control.textContent+control.getAttribute('aria-label')))control.disabled=true;
      }
    }
  }
  document.body.classList.toggle('admin-open',page==='admin');
  if(page==='admin'){
    try{
      const {mountAdmin}=await import('./admin.js');
      await mountAdmin(user,{auth,iot,request},errorMessage);
    }catch(error){
      $('admin-content').replaceChildren(el('p',error instanceof TypeError?'管理模块尚未加载，请联系负责人检查当前网关。':errorMessage(error)),
        button('重试',()=>location.reload()),button('返回统一门户',()=>location.hash='#home'));
    }
  }
  if(page==='topology'){
    $('topology-assignment').hidden=!topologyTask;
    renderGraph();
  }

  if(page==='lab'){
    const requested=new URLSearchParams(location.hash.split('?')[1]).get('id');
    if(requested&&labById(requested)&&lab?.id!==requested)openLab(requested);
    else if(!lab)openLab('e02-01');
  }
  if(page==='courses')await showCourseGraph(catalog);
  if(page==='code'&&!code){
    renderDevelopment();
    try{code=await iot('code');}
    catch(error){
      $('code-status').textContent='开发资源请求失败。'+errorMessage(error);
      $('code-files').replaceChildren(button('重新加载开发资源',()=>route()));
      return;
    }
    $('languages').replaceChildren(...['Python','C#','Java','Android'].map(language=>button(language,()=>{
      window.history.replaceState(null,'','#code?language='+encodeURIComponent(language));
      showCode(language);
    })));
    showCode(['C#','Java','Android'].includes(query.get('language'))?query.get('language'):'Python');
  }else if(page==='code'&&['Python','C#','Java','Android'].includes(query.get('language'))){
    showCode(query.get('language'));
  }
}
async function publishedMaterials(){
  const list=$('published-materials');
  list.hidden=false;
  for(const link of list.querySelectorAll('a[download]'))URL.revokeObjectURL(link.href);
  try{
    const rows=await auth('materials');
    const search=el('input');
    search.type='search';
    search.placeholder='搜索专业、课程、实验或资源';
    const body=el('div');
    function render(){
      const matches=rows.filter(row=>[row.title,row.major,row.lab,row.course,row.category].join(' ').toLowerCase().includes(search.value.trim().toLowerCase()));
      for(const link of body.querySelectorAll('a[download]'))URL.revokeObjectURL(link.href);
      body.replaceChildren(...matches.map(row=>{
        const item=el('p');
        const link=el('a',row.title);
        if(row.url)link.href=row.url;
        else {
          link.href=URL.createObjectURL(new Blob([row.content],{type:'text/plain;charset=utf-8'}));
          link.download=row.title+'.txt';
        }
        item.append(link,el('small',row.major+' · '+row.course+' · '+row.category));
        return item;
      }));
      if(!matches.length)body.append(el('p','暂无符合条件的已发布资源'));
    }
    search.oninput=render;
    list.replaceChildren(el('summary','已发布教学资源（'+rows.length+'）'),search,body);
    list.ontoggle=()=>{if(list.open)render();};
    if(list.open)render();
  }catch(error){list.replaceChildren(el('summary',errorMessage(error)));}
}
async function init(){
  const account=await auth('me');
  user=account.user;
  restricted=account.restricted||[];
  if(account.platform)document.title=account.platform+' · 山东畜牧兽医职业学院';
  if(user){
    user.materials=Boolean(account.platform);
    user.reviewGateway=Boolean(account.reviewAccounts);
    user.reviewModels=Boolean(account.reviewModels);
  }
  $('login-panel').hidden=Boolean(user);$('nav').hidden=$('account').hidden=$('workspace').hidden=!user;
  if(!user){
    if(location.search==='?logout=1')window.history.replaceState(null,'',location.pathname);
    const form=$('login-form');
    form.querySelector('button[type=submit]').disabled=false;
    form.querySelector('button[type=submit]').textContent='登录';
    document.body.classList.add('signed-out');
    if(account.demo){
      $('demos').hidden=false;
      const roles={student:'学生',teacher:'教师',reviewer:'验收观察'};
      $('demo-list').replaceChildren(...account.demo.accounts.map(item=>{
        const card=el('article','','demo-account');
        const title=el('p',item.label,'demo-name');
        const role=el('small',roles[item.role],'demo-role');
        const fill=()=>{
          form.elements.username.value=item.username;
          form.elements.password.value=account.demo.password;
        };
        const username=button(item.username,fill);
        username.className='demo-username';
        username.setAttribute('aria-label','填充 '+item.username);
        const credential=el('div','','demo-credential');
        credential.append(username,el('code',account.demo.password));
        const quick=button('快速登录',()=>{
          fill();
          form.requestSubmit();
        });
        quick.className='demo-quick';
        quick.setAttribute('aria-label',item.label);
        card.append(title,role,credential,quick);
        return card;
      }));
    }
    form.onsubmit=async event=>{
      event.preventDefault();
      const submit=form.querySelector('button[type=submit]');
      if(submit.disabled)return;
      const shortcuts=$('demo-list').querySelectorAll('button');
      shortcuts.forEach(control=>control.disabled=true);
      $('login-error').textContent='';
      submit.disabled=true;submit.textContent='正在登录…';
      try{
        const login=await auth('login',values(form));
        const destination=login.user?.role==='admin'?'#admin':/^#(overview|classroom|rfid|code|tasks|learning|topology|lab|courses)(\?|$)/.test(location.hash)?location.hash:'';
        window.history.replaceState(null,'',location.pathname+destination);
        form.reset();
        $('login-panel').hidden=true;
        $('demo-list').replaceChildren();
        document.body.classList.remove('signed-out');
        await startPortal();
      }catch(error){
        $('login-error').textContent=errorMessage(error);
        submit.disabled=false;submit.textContent='登录';
        shortcuts.forEach(control=>control.disabled=false);
      }
    };
    return;
  }
  $('account').textContent=user.name+' · 退出';
  $('manage').hidden=$('nav-manage').hidden=!staff();
  $('nav-manage').textContent='账号与班级管理';
  $('nav-admin').hidden=user.role!=='admin';
  $('observer-tasks').hidden=user.role!=='reviewer';
  $('outcome-identity').textContent=({student:'学生',teacher:'教师',reviewer:'验收观察',admin:'管理员'}[user.role]||'')+
    (account.reviewAccounts||account.demo?' · 隔离教学演示':'');
  renderOverview(Boolean(account.reviewAccounts),Boolean(account.reviewAccounts||account.demo));
  const remote=$('remote-render-link');
  (account.reviewAccounts?Promise.resolve(null):fetch('/api/platform-health')).then(response=>response?.ok?response.json():null)
    .then(health=>{remote.hidden=health?.demo!==true;}).catch(()=>{});
  for(const link of document.querySelectorAll('#nav a,#home-panel a')){
    if(blocked(link.getAttribute('href')||''))link.hidden=true;
  }
  if(user.role==='student' && account.platform && !account.reviewAccounts){
    const heartbeat=()=>auth('terminal-heartbeat',{}).catch(()=>{});
    heartbeat();
    setInterval(heartbeat,30000);
  }
  if(!location.hash){
    const initial={admin:'#admin',reviewer:'#overview',teacher:'#tasks',student:'#tasks'}[user.role]||'#home';
    window.history.replaceState(null,'',location.pathname+(blocked(initial)?'#overview':initial));
  }
  if(restricted.includes('iot'))return route();
  catalog=await iot('catalog');
  for(const name of ['rfid-protocol','development-protocol']){
    const lessons=name==='rfid-protocol'?catalog.labs.filter(row=>supported(row,'rfid')):catalog.labs;
    $(name).replaceChildren(option('全部协议',''),...Object.entries(
      Object.fromEntries(lessons.map(row=>[row.protocol,row.protocol]))).map(([key,title])=>option(title,key)));
  }
  $('lab-group').replaceChildren(...catalog.groups.map(g=>option(g.name,g.id)));
  $('rfid-experiment-links').replaceChildren(...[
    ['e01','125K'],['e02','ISO 14443'],['e03','ISO 15693'],['e04','18000-6C'],['e05','2.4G']
  ].map(([group,title])=>{
    const lesson=catalog.labs.find(row=>row.id.startsWith(group+'-')&&row.steps.length);
    return button(title,()=>openLab(lesson.id,null,null,'rfid'));
  }));
  renderDevices();renderLabList();renderGraph();

  await route();await refreshSaved();
}
$('reveal').onclick=()=>{
  const show=$('password').type==='password';$('password').type=show?'text':'password';
  $('reveal').textContent=show?'隐藏':'显示';$('reveal').setAttribute('aria-pressed',String(show));
};
$('account').onclick=()=>auth('logout',{}).then(()=>location.replace(location.pathname+'?logout=1')).catch(report);
function theme(mode){
  document.documentElement.dataset.theme=mode;
  $('theme').textContent=mode==='dark'?'浅色':'深色';
  $('theme').setAttribute('aria-pressed',String(mode==='dark'));
  renderGraph();
}
$('theme').onclick=()=>{
  const mode=document.documentElement.dataset.theme==='dark'?'light':'dark';
  localStorage.setItem('smartedu-theme',mode);theme(mode);
};
theme(localStorage.getItem('smartedu-theme')==='dark'?'dark':'light');
window.addEventListener('hashchange',()=>route().catch(report));
window.addEventListener('resize',()=>{if(catalog&&!$('topology-panel').hidden)drawWires();});
async function startPortal(){
  try{
    await init();
  }catch(error){
    report(error);
    const retry=button('重新加载门户',()=>location.reload());
    $('alert').append(document.createTextNode(' '),retry);
  }
}
startPortal();


async function showModelProgress() {
  const notice = document.getElementById('model-progress');
  try {
    const response = await fetch('/api/model-progress', {cache:'no-store'});
    if (!response.ok) return;
    const {stage, text} = await response.json();
    notice.textContent = text;
    notice.hidden = false;
    if (stage === 'ready' || stage === 'error') {
      notice.append(button('关闭', () => { notice.hidden = true; }));
      if (stage === 'ready') setTimeout(() => { notice.hidden = true; }, 7000);
      return;
    }
  } catch {
    // 服务短暂重启后重新获取进度。
  }
  setTimeout(showModelProgress, 2500);
}
showModelProgress();
