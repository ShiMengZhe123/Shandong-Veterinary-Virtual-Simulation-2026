import {displayTerm,displayError} from './display-names.js';

const el=(id)=>document.getElementById(id);
function node(tag,text='',className=''){
  const item=document.createElement(tag);
  item.textContent=text;
  item.className=className;
  return item;
}
function button(label,action){
  const item=node('button',label);
  item.type='button';
  item.onclick=action;
  return item;
}
// Render a bounded Markdown subset through text nodes. Links and HTML stay inert.
function markdown(parent,text){
  parent.replaceChildren();
  function inline(item,line){
    for(const token of line.split(/(\x60[^\x60\n]+\x60|\*\*[^*\n]+\*\*)/)){
      if(token.startsWith('**')&&token.endsWith('**')&&token.length>4)item.append(node('strong',token.slice(2,-2)));
      else if(token.startsWith('\x60')&&token.endsWith('\x60')&&token.length>2)item.append(node('code',token.slice(1,-1)));
      else item.append(document.createTextNode(token));
    }
  }
  let list, code;
  for(const line of text.split('\n')){
    if(line.startsWith('\x60\x60\x60')){
      if(code)code=null;
      else{code=node('pre');parent.append(code);}
      list=null;
      continue;
    }
    if(code){code.textContent+=line+'\n';continue;}
    const bullet=line.match(/^\s*(?:[-*]|\d+[.)、])\s+(.+)/);
    if(bullet){
      const tag=/^\s*\d/.test(line)?'ol':'ul';
      if(!list||list.localName!==tag){list=node(tag);parent.append(list);}
      const entry=node('li');inline(entry,bullet[1]);list.append(entry);continue;
    }
    list=null;
    if(!line.trim())continue;
    const head=line.match(/^#{1,6}\s+(.+)/);
    const paragraph=node(head?'h3':'p');
    inline(paragraph,head?head[1]:line);
    parent.append(paragraph);
  }
}

export function bindAssistant({api,navigate,authenticate,manifest}){
  let user,context={},task=null,selected=null,running=null,revision=0;
  let publicReview=false;
  const transcript=el('ai-transcript'), form=el('ai-form'), query=form.elements.query;
  const scope=el('ai-scope'), status=el('ai-status'), announce=el('ai-service');
  const rooms=new Map(manifest.rooms.map(room=>[room.id,room]));
  const deviceName=asset=>displayTerm('hospitalDevice',asset,manifest.device_names[asset]||'设备名称待完善');
  function say(message,error=false){
    status.textContent=error?displayError(message):message;
    status.dataset.error=String(error);
  }
  function action(fn){return async()=>{try{await fn();}catch(error){say(error.message,true);}};}
  function busy(value){
    for(const item of document.querySelectorAll('#assistant-panel [data-ai-lock]'))item.disabled=value;
    el('ai-stop').hidden=!value;
    query.disabled=value;
  }
  function contextView(values){
    el('ai-context').replaceChildren();
    for(const [label,content] of [['科室',values.room_name],['设备',values.device_name],
      ['实训任务',values.task],['当前步骤',values.step&&'第 '+values.step+' 步'],['个人进度',values.progress]]){
      if(!content)continue;
      el('ai-context').append(node('dt',label),node('dd',String(content)));
    }
    el('ai-context-empty').hidden=Boolean(values.room_name);
  }
  function attachContext(input,activeTask){
    const room=rooms.get(input?.room);
    const item=room?.devices.find(device=>device.id===input.target);
    context=room?{room:room.id,room_name:room.label,...item&&{
      target:item.id,device_name:deviceName(item.asset),step:input.step}}:{};
    task=activeTask?.assignment||null;
    if(activeTask?.title)context.task=activeTask.title;
    contextView(context);
    links(item?[{room:room.id,target:item.id,label:context.device_name+'实训'}]:
      room?[{room:room.id,label:room.label}]:[]);
  }
  function links(items){
    const list=el('ai-resources');
    list.replaceChildren();
    for(const link of items||[]){
      const room=rooms.get(link.room);
      if(!room||link.target&&!room.devices.some(item=>item.id===link.target))continue;
      if(link.anatomy&&!manifest.anatomy?.[room.id]?.some(layer=>layer.file))continue;
      list.append(button(link.label,()=>{
        if(running)return;
        navigate({room:room.id,target:link.target,anatomy:Boolean(link.anatomy),practice:Boolean(link.target)});
      }));
    }
  }
  function sources(list,items,verified){
    list.replaceChildren();
    if(verified){
      const fact=node('p','','ai-fact');
      fact.append(node('strong','平台核验操作'),document.createTextNode(' '+verified));
      list.append(fact);
    }
    if(!items?.length)return;
    const details=node('details');
    details.open=true;
    details.append(node('summary','引用来源 · '+items.length));
    const ol=node('ol');
    for(const item of items){
      const li=node('li');
      li.append(node('strong',item.title),node('small',[item.source,item.chapter,item.pages,
        displayTerm('reviewStatus',item.review_status,'审核状态待确认')].filter(Boolean).join(' · ')));
      ol.append(li);
    }
    details.append(ol);list.append(details);
  }
  function message(turn){
    const question=node('p',turn.question,'ai-question');
    const card=node('article','','ai-response');
    const label=node('header',turn.model||'教学助手');
    const body=node('div','','ai-markdown'),refs=node('div','','ai-sources');
    const copy=button('复制回答',action(async()=>{
      await navigator.clipboard.writeText(body.dataset.answer||'');
      say('回答已复制');
    }));
    copy.hidden=!turn.answer;
    card.append(label,body,refs,copy);
    transcript.append(question,card);
    return {
      set(answer){body.dataset.answer=answer;markdown(body,answer);copy.hidden=!answer;},
      sources(items,source){sources(refs,items,source);},
      model(model){label.textContent=model||'教学助手';},
      remove(){question.remove();card.remove();}
    };
  }
  async function history(){
    const stamp=revision;
    const rows=await api('assistant-threads');
    if(stamp!==revision)return;
    const list=el('ai-history');
    list.replaceChildren();
    if(!rows.length)list.append(node('p','暂无保存的对话'));
    for(const row of rows){
      const item=button(row.title,action(()=>open(row.id)));
      item.dataset.aiLock='';
      if(row.id===selected?.id)item.setAttribute('aria-current','true');
      list.append(item);
    }
  }
  async function open(id){
    const stamp=++revision;
    const thread=await api('assistant-thread',{action:'read',id});
    if(stamp!==revision)return;
    selected=thread;
    scope.value=thread.scope;
    transcript.replaceChildren();
    el('ai-title').textContent=thread.title;
    for(const turn of thread.turns){
      const view=message(turn);
      view.set(turn.answer);
      view.sources(turn.sources,turn.context.verified);
    }
    const last=thread.turns.at(-1);
    if(last&&!context.room){
      contextView(last.context);
      links(last.context.links);
    }
    el('ai-empty').hidden=Boolean(last);
    el('ai-regenerate').hidden=!last;
    el('ai-rename').hidden=false;
    el('ai-delete').hidden=false;
    await history();
  }
  function fresh(value=scope.value){
    revision++;
    selected=null;
    transcript.replaceChildren();
    el('ai-title').textContent='新对话';
    scope.value=value;
    el('ai-empty').hidden=false;
    for(const id of ['ai-regenerate','ai-delete','ai-rename'])el(id).hidden=true;
    say('');
    contextView(context);
    return history();
  }
  async function health(admin=false){
    let data;
    if(publicReview&&!admin){
      const response=await fetch('/api/studio/catalog');
      if(!response.ok)throw Error('教学模型状态读取失败，请稍后重新进入。');
      data=(await response.json()).models;
    }else data=await api(admin?'assistant-config':'assistant-model');
    announce.textContent=displayTerm('assistantState',data.state,'本地模型状态待确认')+(data.model?' · '+data.model:'');
    announce.dataset.state=data.state;
    if(admin){
      const settings=el('ai-settings-form').elements;
      settings.base_url.value=data.config.base_url;
      settings.temperature.value=data.config.temperature;
      settings.request_timeout_seconds.value=data.config.request_timeout_seconds;
      settings.default_model.replaceChildren(new Option('自动选择', ''));
      for(const m of data.models)settings.default_model.append(new Option(m.name,m.name));
      if(data.config.default_model&&!data.models.some(model=>model.name===data.config.default_model)){
        settings.default_model.append(new Option(data.config.default_model+'（未安装）',data.config.default_model));
      }
      settings.default_model.value=data.config.default_model||'';
      el('ai-running').textContent=data.running?.length?data.running.map(m=>
        m.name+' · 显存 '+((m.size_vram||0)/1e9).toFixed(2)+' GB / 模型内存 '+((m.size||0)/1e9).toFixed(2)+' GB').join('\n'):
        '当前没有驻留模型';
      el('ai-version').textContent=data.version?'Ollama '+data.version:'Ollama 未连接';
    }
    return data;
  }
  async function stop(){
    if(!running)return;
    const job=running;
    const stopRequest=publicReview?null:api('knowledge-stop',{request_id:job.id}).catch(()=>{});
    if(running===job)job.controller.abort();
    await stopRequest;
  }
  async function generate(regenerate=false){
    if(!user||running)return;
    const question=regenerate?selected?.turns.at(-1)?.question:query.value.trim();
    if(!question)return;
    const job={id:crypto.randomUUID(),controller:new AbortController()};
    running=job;
    busy(true);say('正在检索本地教学资料…');
    let view, answer='', finished=false;
    try{
      if(!selected){
        const {id}=await api('assistant-thread',{action:'create',scope:scope.value});
        selected={id,scope:scope.value,turns:[]};
      }
      const reply=await fetch('/api/teaching/assistant-ask',{method:'POST',
        headers:{'Content-Type':'application/json'},signal:job.controller.signal,
        body:JSON.stringify({request_id:job.id,thread_id:selected.id,query:question,regenerate,
          context:{...context,task},workflow:el('ai-workflow').value})});
      if(!reply.ok)throw Error((await reply.json()).error);
      const reader=reply.body.getReader(), decoder=new TextDecoder();
      let rest='';
      for(;;){
        const {done,value}=await reader.read();
        if(done)break;
        rest+=decoder.decode(value,{stream:true});
        let end;
        while((end=rest.indexOf('\n'))>=0){
          const line=rest.slice(0,end);rest=rest.slice(end+1);
          if(!line)continue;
          const event=JSON.parse(line);
          if(event.event==='sources'){
            view=message({question,model:event.model});
            view.sources(event.items,event.verified);links(event.links);contextView(event.context);
            el('ai-empty').hidden=true;
            say('本地模型正在生成…');
          }
          if(event.event==='delta'){
            answer+=event.text;
            view?.set(answer);
            transcript.scrollTop=transcript.scrollHeight;
          }
          if(event.event==='stopped')throw new DOMException('已停止生成','AbortError');
          if(event.event==='error')throw Error(event.message);
          if(event.event==='done'){
            finished=true;
            await open(selected.id);
            query.value='';
            const ms=event.metrics?.total_ms;
            const message=event.metrics?.truncated?'回答已保存 · 达到生成长度上限':'回答已保存';
            say(ms?message+' · '+ms+' ms':message);
          }
        }
      }
      if(!finished)throw Error('连接提前关闭，可重新提交问题');
    }catch(error){
      if(error.name==='AbortError')say('已停止生成，草稿未保存');
      else say(error.message,true);
      if(!finished&&view&&!answer)view.remove();
      else if(!finished&&view)view.model('未保存的生成草稿');
      if(!transcript.childElementCount)el('ai-empty').hidden=false;
      void history().catch(()=>{});
    }finally{
      if(running===job){running=null;busy(false);}
    }
  }
  el('ai-login').onclick=authenticate;
  el('ai-new').onclick=action(()=>fresh());
  el('ai-stop').onclick=()=>void stop();
  el('ai-regenerate').onclick=()=>void generate(true);
  el('ai-rename').onclick=()=>{
    el('ai-thread-title').value=selected.title;
    el('ai-rename-dialog').showModal();
  };
  el('ai-rename-form').onsubmit=event=>{
    event.preventDefault();
    if(event.submitter?.value==='cancel'){el('ai-rename-dialog').close();return;}
    void action(async()=>{
      await api('assistant-thread',{action:'rename',id:selected.id,title:el('ai-thread-title').value});
      el('ai-rename-dialog').close();
      await open(selected.id);
      say('对话名称已保存');
    })();
  };
  el('ai-delete').onclick=()=>el('ai-delete-dialog').showModal();
  el('ai-delete-confirm').onclick=action(async()=>{
    await api('assistant-thread',{action:'delete',id:selected.id});
    el('ai-delete-dialog').close();await fresh();say('对话已删除');
  });
  scope.onchange=action(()=>fresh(scope.value));
  el('ai-clear-context').onclick=()=>attachContext(null);
  form.onsubmit=event=>{event.preventDefault();void generate();};
  for(const control of document.querySelectorAll('[data-ai-example]'))control.onclick=()=>{
    query.value=control.textContent;query.focus();
  };
  el('ai-configure').onclick=action(async()=>{await health(true);el('ai-settings').showModal();});
  el('ai-scan').onclick=action(()=>health(true));
  el('ai-test').onclick=action(async()=>{
    el('ai-settings').close();
    await fresh('engineering');
    query.value='从首页如何进入手术室开展虚拟设备实训？';
    await generate();
  });
  el('ai-settings-form').onsubmit=event=>{
    event.preventDefault();
    const fields=event.currentTarget.elements;
    void action(async()=>{
      await api('assistant-config',{base_url:fields.base_url.value,default_model:fields.default_model.value||null,
        temperature:Number(fields.temperature.value),request_timeout_seconds:Number(fields.request_timeout_seconds.value)});
      await health(true);
      el('ai-settings').close();
      say('本项目的模型设置已保存');
    })();
  };
  return {
    context:attachContext,
    deactivate(){if(running)void stop();},
    async activate(actor,review=false){
      publicReview=review;
      const changed=user?.id!==actor?.id;
      user=actor;
      const usable=Boolean(user&&user.role!=='reviewer');
      el('ai-workspace').hidden=!usable;
      el('ai-access').hidden=usable;
      el('ai-login').hidden=Boolean(user);
      el('ai-access-message').textContent=user?'验收体验账号可观察场景和设备。':'登录后使用本地助手及个人历史。';
      if(changed&&running){await stop();}
      if(!usable){revision++;selected=null;context={};task=null;transcript.replaceChildren();return;}
      el('ai-configure').hidden=user.role!=='admin';
      if(changed)await fresh('engineering');
      await health();
    }
  };
}
