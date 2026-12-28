import {displayTerm,displayError} from '/display-names.js';

const $=id=>document.getElementById(id);
const kinds=['input','retrieve','condition','model','tool','agent','output'];
let graph,sample,catalog,id='',busy=false,session=null;
let activeDocument=null,documentBusy=false,documentRequest=0;
const retrievalLabels={fulltext:'全文检索',vector:'向量检索',hybrid:'混合检索',unavailable:'向量检索不可用'};
const retrievalDefaults={method:'hybrid',top_k:4,threshold:.18,vector_weight:.55,rerank_model:'auto'};
function nodeName(value){
  const node=typeof value==='string'?graph?.nodes.find(item=>item.id===value):value;
  if(!node)return displayTerm('workflowNode',value,'工作流节点名称待完善');
  const label=displayTerm('workflowType',node.type,'工作流节点');
  const peers=graph.nodes.filter(item=>item.type===node.type);
  return label+' '+(peers.findIndex(item=>item.id===node.id)+1);
}
function workflowError(error){
  let text=String(error?.message||error||'');
  for(const node of graph?.nodes||[]){
    const pattern=node.id.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    text=text.replace(new RegExp('\\b'+pattern+'\\b','g'),nodeName(node));
  }
  return displayError(text);
}
async function api(route,body){
  const response=await fetch('/api/studio/'+route,body===undefined?{}:{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),
  });
  const data=await response.json();
  if(response.status===401){location.assign('/portal/');throw Error('请登录统一门户');}
  if(!response.ok)throw Error(data.error||'工作室暂不可用');
  return data;
}
const option=(value,label)=>new Option(label,value);
const message=text=>{$('status').textContent=workflowError(text);};
const handle=fn=>async event=>{try{await fn(event);}catch(error){message(error);}};
function parameters(){
  const node=graph.nodes.find(item=>item.id===$('node').value);
  const selected=$('parameter');
  selected.replaceChildren();
  $('parameter-label').hidden=!node||!['model','agent','tool'].includes(node.type);
  $('prompt-label').hidden=node?.type!=='model';
  if(['model','agent'].includes(node?.type)){
    selected.append(option('','默认模型'),...catalog.models.models.filter(model=>model.name!==catalog.embedding.model).map(model=>option(model.name,model.name)));
    selected.value=node.model||'';
    $('node-prompt').value=node.prompt||'{{query}}';
  }
  if(node?.type==='tool'){
    selected.append(...Object.entries(catalog.tools).map(([key,label])=>option(key,label)));
    selected.value=node.tool;
  }
}
function render(){
  const ids=graph.nodes.map(node=>[node.id,nodeName(node)]);
  for(const key of ['from','to','node']){
    const select=$(key),old=select.value;
    select.replaceChildren(...ids.map(([value,label])=>option(value,label)));
    if(ids.some(([key])=>key===old))select.value=old;
  }
  const cards=graph.nodes.map(node=>{
    const button=document.createElement('button');
    button.textContent=nodeName(node);
    button.dataset.node=node.id;
    button.onclick=()=>{$('node').value=node.id;parameters();};
    return button;
  });
  $('graph').replaceChildren(...cards);
  requestAnimationFrame(drawLinks);
  $('edges').replaceChildren(...graph.edges.map(edge=>{
    const item=document.createElement('li'),remove=document.createElement('button');
    item.textContent=nodeName(edge.from)+' → '+nodeName(edge.to)+
      (edge.branch?' · '+displayTerm('workflowBranch',edge.branch,'条件分支'):'')+' ';
    remove.textContent='移除';
    remove.onclick=()=>{graph.edges=graph.edges.filter(row=>row!==edge);render();};
    item.append(remove);return item;
  }));
  parameters();
}
function drawLinks(){
  const layer=$('flow-links'),base=layer.getBoundingClientRect();
  layer.replaceChildren();
  if(!graph||!base.width||!base.height)return;
  const positions=new Map([...$('graph').children].map(card=>{
    const box=card.getBoundingClientRect();
    return [card.dataset.node,{x:box.left-base.left+box.width/2,y:box.bottom-base.top}];
  }));
  graph.edges.forEach((edge,index)=>{
    const start=positions.get(edge.from),end=positions.get(edge.to);
    if(!start||!end)return;
    const height=Math.min(base.height-4,Math.max(start.y,end.y)+15+index*4);
    const path=document.createElementNS('http://www.w3.org/2000/svg','path');
    path.setAttribute('d',`M${start.x} ${start.y} V${height} H${end.x} V${end.y+4}`);
    path.classList.toggle('alternative',edge.branch==='no');
    layer.append(path);
  });
}
new ResizeObserver(drawLinks).observe($('graph'));
function setFlow(flow){
  clearConversation();
  graph=structuredClone(flow);id=flow.id||'';
  $('title').value=flow.title;$('scope').value=flow.scope;
  const settings={...retrievalDefaults,...flow.retrieval};
  Object.entries({method:'method',top_k:'top',threshold:'threshold',vector_weight:'weight',rerank_model:'rerank'}).forEach(([key,suffix])=>{
    const field=$('retrieval-'+suffix);
    if(key==='rerank_model'&&settings[key]&&![...field.options].some(row=>row.value===settings[key])){
      field.append(option(settings[key],settings[key]+'（当前未列出）'));
    }
    field.value=settings[key];
  });
  render();
  resetDocumentForm();
  refreshDocuments().catch(error=>documentMessage(error.message));
}
function edited(){
  return {...graph,title:$('title').value,scope:$('scope').value,retrieval:{
    method:$('retrieval-method').value,top_k:$('retrieval-top').valueAsNumber,
    threshold:$('retrieval-threshold').valueAsNumber,vector_weight:$('retrieval-weight').valueAsNumber,
    rerank_model:$('retrieval-rerank').value,
  }};
}
async function refresh(){
  catalog=await api('catalog');sample=catalog.sample;
  const current=$('scope').value;
  $('scope').replaceChildren(...Object.entries(catalog.scopes).map(([key,label])=>option(key,label)));
  if(current)$('scope').value=current;
  $('saved').replaceChildren(option('','选择工作流'),...catalog.workflows.map(row=>option(row.id,row.title)));
  const chatModels=catalog.models.models.filter(row=>row.name!==catalog.embedding.model);
  $('models').textContent=chatModels.length?chatModels.map(row=>row.name).join('、'):'本机未发现可用对话模型';
  $('embedding-status').textContent=catalog.embedding.state==='installed'?'已安装向量模型 · '+catalog.embedding.model:catalog.embedding.message;
  const rerank=$('retrieval-rerank'),chosen=rerank.value;
  rerank.replaceChildren(option('auto','自动使用本机对话模型'),option('','关闭'),...chatModels.map(row=>option(row.name,row.name)));
  if(chosen&&![...rerank.options].some(row=>row.value===chosen))rerank.append(option(chosen,chosen+'（当前未列出）'));
  rerank.value=chosen;
  $('knowledge-manager').hidden=!catalog.can_manage_documents;
  if(graph)render();
}
$('sample').onclick=()=>{
  const scope=$('scope').value;
  if(!sample||!scope)return;
  setFlow({...sample,scope});
  message('示例已载入');
};
$('add').onclick=()=>{
  if(graph.nodes.length>=12){message('最多 12 个节点');return;}
  const type=$('kind').value;
  let n=1;while(graph.nodes.some(row=>row.id===type+n))n++;
  const node={id:type+n,type};
  if(type==='tool')node.tool=Object.keys(catalog.tools)[0];
  graph.nodes.push(node);render();$('node').value=node.id;parameters();
};
$('connect').onclick=()=>{
  const from=$('from').value,to=$('to').value;
  if(!from||!to||from===to){message('请选择不同节点');return;}
  const branch=graph.nodes.find(row=>row.id===from)?.type==='condition'?$('branch').value:'';
  graph.edges=graph.edges.filter(edge=>edge.from!==from||(edge.branch||'')!==branch);
  graph.edges.push({from,to,branch});render();
};
$('remove').onclick=()=>{
  const node=$('node').value;
  graph.nodes=graph.nodes.filter(item=>item.id!==node);
  graph.edges=graph.edges.filter(edge=>edge.from!==node&&edge.to!==node);render();
};
$('node').onchange=parameters;
$('parameter').onchange=()=>{
  const node=graph.nodes.find(item=>item.id===$('node').value);
  if(node&&['tool','model','agent'].includes(node.type)){node[node.type==='tool'?'tool':'model']=$('parameter').value;clearConversation();}
};
$('node-prompt').onchange=()=>{
  const node=graph.nodes.find(item=>item.id===$('node').value);
  if(node?.type==='model'){node.prompt=$('node-prompt').value;clearConversation();}
};
function clearConversation(){
  const previous=session;
  session=null;
  $('chat-history').replaceChildren();
  if(previous)api('reset',{session:previous}).catch(()=>{});
}
$('restart-chat').onclick=()=>{if(!busy){clearConversation();message('已开始新会话');}};
for(const key of ['title','scope','add','connect','remove','edges'])
  $(key).addEventListener(key==='title'||key==='scope'?'change':'click',()=>{if(!busy)clearConversation();});
for(const key of ['method','top','threshold','weight','rerank']){
  $('retrieval-'+key).onchange=()=>{if(!busy)clearConversation();};
}
$('scope').addEventListener('change',()=>{
  resetDocumentForm();
  refreshDocuments().catch(error=>documentMessage(error.message));
});
$('probe').onclick=handle(refresh);
$('save').onclick=handle(async()=>{
  setFlow(await api('save',{id,workflow:edited()}));await refresh();$('saved').value=id;message('工作流已保存');
});
$('saved').onchange=handle(async()=>{
  if($('saved').value)setFlow(await api('load',{id:$('saved').value}));
});
function show(id,rows,message){
  const list=$(id);
  list.replaceChildren(...rows.map(row=>{const item=document.createElement('li');item.textContent=message(row);return item;}));
}
async function execute(route){
  if(busy||!$('run').reportValidity())return;
  busy=true;message('正在执行…');$('result').textContent='';$('retrieval-status').textContent='';
  show('trace',[],()=>{});show('citations',[],()=>{});
  try{
    const result=await api(route,{workflow:edited(),query:$('query').value,...(session?{session}:{})});
    if(route==='run'){
      $('result').textContent=result.output||workflowError(result.error);
      show('trace',result.trace,row=>nodeName(row.id)+' · '+displayTerm('workflowStatus',row.status,'状态待确认')+
        (row.branch?' · '+displayTerm('workflowBranch',row.branch,'条件分支'):'')+
        (row.tool?' · '+(catalog.tools[row.tool]||displayTerm('workflowTool',row.tool,'教学工具名称待完善')):'')+
        (row.milliseconds===undefined?'':' · '+row.milliseconds+' 毫秒'));
      if(!result.ok)document.querySelector('[data-node="'+CSS.escape(result.node)+'"]')?.focus();
      if(result.session){
        session=result.session;
        const history=await api('history',{session});
        show('chat-history',history.turns,row=>(row.role==='user'?'学生':'助手')+' · '+row.content);
      }
    }
    const report=result.retrieval;
    if(report){
      const details=[retrievalLabels[report.effective]||displayTerm('retrievalMethod',report.effective,'检索方式待确认'),
        report.embedding?.dimensions?report.embedding.dimensions+' 维':report.embedding?.message&&displayError(report.embedding.message)];
      if(report.rerank?.state==='applied')details.push('已重排 · '+report.rerank.model);
      if(report.rerank?.state==='unavailable')details.push('重排不可用 · '+displayError(report.rerank.message));
      if(report.rerank?.state==='insufficient-candidates')details.push('候选不足两条');
      $('retrieval-status').textContent=details.filter(Boolean).join(' · ');
    }
    $('citations').replaceChildren(...(result.sources||[]).map(row=>{
      const item=document.createElement('li'),details=document.createElement('details'),summary=document.createElement('summary');
      summary.textContent=[row.title,row.source,displayTerm('reviewStatus',row.review_status,'审核状态待确认'),row.section?'父段 '+row.section+' / 子段 '+row.child_number:'',
        row.score===undefined?'':'分数 '+row.score].filter(Boolean).join(' · ');
      const excerpt=document.createElement('p');
      excerpt.textContent=row.excerpt||'';
      details.append(summary,excerpt);item.append(details);return item;
    }));
    message(result.ok===false?'执行失败 · '+nodeName(result.node):route==='recall'?'召回测试已完成':'工作流已完成');
  }finally{busy=false;}
}
$('run').onsubmit=handle(event=>{event.preventDefault();return execute('run');});
$('recall').onclick=handle(()=>execute('recall'));
$('kind').append(...kinds.map(key=>option(key,displayTerm('workflowType',key,'工作流节点'))));
const documentMessage=text=>{$('document-status').textContent=displayError(text);};
function resetDocumentForm(){
  activeDocument=null;
  $('document-form').reset();$('document-submit').textContent='导入文档';$('document-cancel').hidden=true;
}
function editDocument(row){
  activeDocument=row;
  $('document-title').value=row.title;$('document-source').value=row.source;
  $('document-review').value=row.review_status;$('document-segment').value=row.segment;
  $('document-file').value='';$('document-submit').textContent='保存文档';$('document-cancel').hidden=false;
}
async function refreshDocuments(){
  if(!catalog?.can_manage_documents)return;
  const request=++documentRequest,scope=$('scope').value;
  const {documents}=await api('documents',{scope});
  if(request!==documentRequest||scope!==$('scope').value)return;
  $('document-list').replaceChildren(...documents.map(row=>{
    const item=document.createElement('li');
    item.textContent=[row.title,row.filename,displayTerm('reviewStatus',row.review_status,'审核状态待确认'),row.parents+' 个父段 / '+row.children+' 个子段'].join(' · ')+' ';
    const edit=document.createElement('button'),remove=document.createElement('button');
    edit.textContent='编辑';edit.onclick=()=>editDocument(row);
    remove.textContent='删除';remove.onclick=()=>deleteDocument(row);
    item.append(edit,' ',remove);return item;
  }));
}
async function deleteDocument(row){
  if(documentBusy||!confirm('删除《'+row.title+'》及其检索索引？'))return;
  documentBusy=true;
  try{
    await api('document-delete',{scope:$('scope').value,id:row.id});
    if(activeDocument?.id===row.id)resetDocumentForm();
    await refreshDocuments();documentMessage('文档及索引已删除');
  }catch(error){documentMessage(error.message);}
  finally{documentBusy=false;}
}
function readDocument(file){
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(Error('无法读取文档'));
    reader.readAsDataURL(file);
  });
}
$('document-cancel').onclick=resetDocumentForm;
$('document-form').onsubmit=async event=>{
  event.preventDefault();
  if(documentBusy)return;
  const file=$('document-file').files[0];
  if(!file&&!activeDocument){documentMessage('请选择文档');return;}
  if(file&&(file.size===0||file.size>2*1024*1024)){documentMessage('单份文档上限为 2 MiB');return;}
  documentBusy=true;
  documentMessage('正在保存文档…');
  try{
    const body={scope:$('scope').value,title:$('document-title').value,source:$('document-source').value,
      review_status:$('document-review').value,segment:$('document-segment').value};
    if(activeDocument)body.id=activeDocument.id;
    if(file){body.filename=file.name;body.content=await readDocument(file);}
    await api(file?'document-import':'document-update',body);
    resetDocumentForm();await refreshDocuments();documentMessage('文档已保存，可进行召回测试');
  }catch(error){documentMessage(error.message);}
  finally{documentBusy=false;}
};
async function prepareStudio(){
  const [,account]=await Promise.all([refresh(),fetch('/api/teaching/me').then(response=>response.json())]);
  if(account.user?.role==='reviewer'){
    for(const selector of ['#save','#saved','#run button','#query']){
      for(const field of document.querySelectorAll(selector))field.disabled=true;
    }
    message('验收观察模式可浏览工作流。执行问答或保存工作流请使用师生账号。');
  }
  const subject=new URLSearchParams(location.search).get('subject');
  setFlow(Object.hasOwn(catalog.scopes,subject)?{...sample,scope:subject}:sample);
}
prepareStudio().catch(error=>message(error.message));
