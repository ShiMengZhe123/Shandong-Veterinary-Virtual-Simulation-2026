// Display labels are independent from the identifiers used by models and protocols.
const response=await fetch(new URL('./display-names.zh-CN.json',import.meta.url),{cache:'no-store'});
if(!response.ok)throw new Error('中文名称配置读取失败，请重新打开平台。');
const catalog=await response.json();
const missing=new Map();
const meshLabels=new WeakMap();
const chinese=/[\u3400-\u9fff]/;
const technicalId=/\b[a-z][a-z0-9]*_[a-z0-9_]+\b/i;

function record(domain,id,context=''){
  const key=[domain,context,id].join('/');
  if(!missing.has(key)){
    missing.set(key,{domain,id:String(id??''),context});
    console.warn('中文显示名称缺失',missing.get(key));
  }
}

export function displayTerm(domain,id,fallback='名称待完善'){
  const value=String(id??'');
  const label=catalog.terms?.[domain]?.[value];
  if(label)return label;
  if(chinese.test(value)&&!technicalId.test(value))return value;
  record(domain,value);
  return chinese.test(String(fallback))&&!technicalId.test(String(fallback))?fallback:'名称待完善';
}

export function displayName(id,{scope='pharma',context='',label='',fallback='模型部件名称待完善'}={}){
  const value=String(id??'').replace(/^.*[|:]/,'').replace(/^m0[1-7]_/,'');
  const entries=catalog[scope]||{};
  const override=entries.overrides?.[context+'/'+value];
  if(override)return override;
  if(chinese.test(String(label))&&!technicalId.test(String(label)))return String(label);
  const exact=entries.parts?.[value];
  if(exact)return exact;
  const family=value.replace(/\d+$/,'');
  const base=entries.parts?.[family];
  if(base){
    const number=value.slice(family.length);
    return number?base+'（'+(Number(number)+1)+'）':base;
  }
  record(scope,value,context);
  return chinese.test(String(fallback))&&!technicalId.test(String(fallback))?fallback:'模型部件名称待完善';
}

export function modelLabel(node,{scope='pharma',module=''}={}){
  if(meshLabels.has(node))return meshLabels.get(node);
  const data=node.userData||{};
  const context=[data.bay||data.kitModule||module,data.station||data.targetStation||''].join('/');
  return displayName(data.name||node.name,{scope,context,label:data.label||data.part});
}

export function registerModelNames(root,{scope='pharma',module=''}={}){
  const groups=new Map();
  root.traverse(node=>{
    if(!node.isMesh)return;
    const data=node.userData||{};
    if(!data.station&&!data.targetStation&&!data.part&&!data.component)return;
    meshLabels.delete(node);
    const label=modelLabel(node,{scope,module});
    const key=[data.bay||data.kitModule||module,data.station||data.targetStation||'',label].join('/');
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push({node,label});
  });
  for(const entries of groups.values()){
    entries.forEach(({node,label},index)=>meshLabels.set(node,entries.length>1?label+'（'+(index+1)+'）':label));
  }
}

export function displayValue(domain,key,value){
  if(value===null||value===undefined)return '未记录';
  if(typeof value==='boolean')return value?'是':'否';
  if(typeof value==='number')return value;
  if(Array.isArray(value))return value.map(item=>
    typeof item==='object'&&item!==null?translateObject(domain,item):displayValue(domain,key,item));
  if(typeof value==='object')return translateObject(domain,value);
  if(domain==='iot'&&/^(?:reader|present|selected)$/.test(key)&&/^TRAINING-\d+$/.test(String(value)))return value;
  const rawFields=/^(?:id|name|text|payload|data|hex|tag|tags|visible_tags|badge|book|vehicle|code|value|unit)$/;
  if(rawFields.test(key))return value;
  const termDomain={operation:'iotOperation',port:'iotPort',interface:'iotInterface'}[key];
  if(domain==='iot'&&termDomain){
    const term=catalog.terms?.[termDomain]?.[String(value)];
    if(term)return term;
  }
  const values=catalog.terms?.[domain+'Value']||{};
  const label=values[key+'/'+value]||values[String(value)];
  if(label)return label;
  if(/^[A-Za-z][A-Za-z0-9_.:-]*$/.test(value)){
    record(domain+'Value',value,key);
    return '状态值待完善';
  }
  return value;
}

function translateObject(domain,value){
  if(Array.isArray(value))return value.map(item=>typeof item==='object'&&item!==null?translateObject(domain,item):item);
  const translated={};
  for(const [index,[key,item]] of Object.entries(value).entries()){
    const label=displayTerm(domain+'Field',key,'其他字段 '+(index+1));
    const unique=Object.hasOwn(translated,label)?label+'（'+(index+1)+'）':label;
    translated[unique]=displayValue(domain,key,item);
  }
  return translated;
}

export function displayJson(domain,value){
  return JSON.stringify(translateObject(domain,value),null,2);
}

export function displayError(error){
  const message=String(error?.message||error||'');
  const translated=catalog.terms?.errors?.[message];
  if(translated)return translated;
  if(chinese.test(message)&&!technicalId.test(message))return message;
  record('errors',message);
  return '操作未完成，请检查连接或输入后重试。';
}

export const localizationDiagnostics=()=>({schemaVersion:catalog.schemaVersion,missing:[...missing.values()]});
if(typeof window!=='undefined')window.localizationDiagnostics=localizationDiagnostics;
