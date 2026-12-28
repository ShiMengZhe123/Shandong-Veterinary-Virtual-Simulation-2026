import {displayError} from './display-names.js';
const DB='pet-hospital-demonstration-v1';
function connect(){
  return new Promise((resolve,reject)=>{
    const request=indexedDB.open(DB,1);
    request.onupgradeneeded=()=>request.result.createObjectStore('media',{keyPath:'id',autoIncrement:true});
    request.onsuccess=()=>resolve(request.result);
    request.onerror=()=>reject(request.error);
  });
}
async function update(mode,action){
  const db=await connect();
  try{
    return await new Promise((resolve,reject)=>{
      const tx=db.transaction('media',mode);
      const request=action(tx.objectStore('media'));
      tx.oncomplete=()=>resolve(request.result);
      tx.onabort=tx.onerror=()=>reject(tx.error);
    });
  }finally{db.close();}
}
function node(tag,text=''){
  const item=document.createElement(tag);
  item.textContent=text;
  return item;
}
function action(text,run){
  const button=node('button',text);
  button.type='button';
  button.onclick=run;
  return button;
}
function save(blob,name){
  const url=URL.createObjectURL(blob);
  const link=node('a');link.href=url;link.download=name;link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function expiry(when){return new Date(when).toLocaleDateString('sv-SE');}
export function mountArchive(root,notice,owner){
  const heading=node('h3','本机示教归档');
  const controls=node('div');
  controls.className='action-row';
  const search=node('input');
  search.type='search';search.placeholder='按日期、名称或编号查找';
  const kind=node('select');
  kind.setAttribute('aria-label','媒体分类');
  for(const [id,label] of [['','全部'],['image','图片'],['video','录像'],['assignment','实训作业']]){
    const option=node('option',label);option.value=id;kind.append(option);
  }
  const list=node('ul');
  let request=0;
  async function render(){
    const version=++request;
    try{
      const rows=(await update('readonly',store=>store.getAll())).filter(row=>row.owner===owner);
      if(version!==request)return;
      list.replaceChildren();
      const keyword=search.value.trim().toLowerCase();
      for(const row of rows.reverse().filter(item=>(!kind.value||item.kind===kind.value)
          &&(item.name+' '+item.id+' '+expiry(item.date)).toLowerCase().includes(keyword))){
        const item=node('li',expiry(row.date)+' · #'+row.id+' · '+row.name+' ');
        const rename=node('input');rename.value=row.name;rename.maxLength=100;
        rename.setAttribute('aria-label','媒体名称');
        const folder=node('select');
        folder.setAttribute('aria-label','移动到分类');
        for(const option of [...kind.options].slice(1))folder.append(option.cloneNode(true));
        folder.value=row.kind;
        const protect=async job=>{try{await job();await render();}catch(error){notice.textContent=displayError(error);}};
        item.append(action('下载',()=>save(row.blob,row.name)),
          rename,action('重命名',()=>protect(async()=>{
            const name=rename.value.trim();
            if(!name||/[<>:"/\\|?*\x00-\x1f]/.test(name))throw Error('请填写有效的文件名称。');
            const suffix=row.name.match(/\.[a-z0-9]+$/i)?.[0]||'';
            const fixed=suffix&&!name.toLowerCase().endsWith(suffix.toLowerCase())?name+suffix:name;
            await update('readwrite',store=>store.put({...row,name:fixed}));
          })),
          folder,action('移动',()=>protect(()=>update('readwrite',store=>store.put({...row,kind:folder.value})))),
          action('复制',()=>protect(()=>update('readwrite',store=>store.add(
            {owner,name:'副本-'+row.name,kind:row.kind,date:Date.now(),blob:row.blob})))),
          action('删除',()=>{
            if(confirm('删除本机归档 #'+row.id+'？'))void protect(()=>update('readwrite',store=>store.delete(row.id)));
          }));
        list.append(item);
      }
      if(!list.children.length)list.append(node('li','当前分类暂无媒体。'));
    }catch(error){if(version===request)list.replaceChildren(node('li','无法读取本机媒体库：'+displayError(error)));}
  }
  kind.onchange=search.oninput=render;
  root.append(heading,controls,list);controls.append(search,kind);
  void render();
  return async (blob,name,category)=>{
    const id=await update('readwrite',store=>store.add({owner,blob,name,kind:category,date:Date.now()}));
    await render();
    return id;
  };
}
