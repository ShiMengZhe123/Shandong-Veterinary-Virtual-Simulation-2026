"""Per-account local teaching conversations on the existing Ollama transport."""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import resources

CONFIG = Path(__file__).resolve().parents[2] / "04_AI与数字人" / "本地AI配置" / "ollama.json"
SCHEMA = """
CREATE TABLE IF NOT EXISTS assistant_threads (
 id INTEGER PRIMARY KEY, owner INTEGER NOT NULL REFERENCES users(id),
 title TEXT NOT NULL, scope TEXT NOT NULL, updated INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS assistant_threads_owner ON assistant_threads(owner,updated);
CREATE TABLE IF NOT EXISTS assistant_turns (
 id INTEGER PRIMARY KEY, thread INTEGER NOT NULL REFERENCES assistant_threads(id) ON DELETE CASCADE,
 question TEXT NOT NULL, answer TEXT NOT NULL, sources TEXT NOT NULL, context TEXT NOT NULL,
 model TEXT NOT NULL, metrics TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS assistant_turns_thread ON assistant_turns(thread,id);
"""
CT_TERMS = {
    "停止": ("停止", "暂停", "当前位置", "原位不动", "保持位置"),
    "后退": ("后退", "返程", "退出扫描架", "反方向"),
    "复位": ("复位", "原点", "重置"),
    "前进": ("前进", "前限位", "续行"),
}
CT_FACTS = {
    "停止": "选择「停止」，床板保持当前位置。当前步骤若要求到达前限位，提前停止不计为到位。",
    "后退": "选择「后退」，床板向初始位置移动。此操作会移动床板。",
    "复位": "选择「复位」，床板回到初始位置，并清除当前运动状态。",
    "前进": "选择「前进」，床板向扫描孔方向移动，到前限位自动停止。",
}
PROJECT_GUIDES = CONFIG.parents[1] / "知识库" / "工程操作知识.json"
CT_SOURCE = "平台工程实训规则 · asset_manifest.json / A31 · device-operation.js"


def load_config(db):
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if "HOSPITAL_OLLAMA_PORT" in os.environ:
        config["base_url"] = f"http://127.0.0.1:{resources.local_model_port()}"
    if "HOSPITAL_OLLAMA_TIMEOUT" in os.environ:
        config["request_timeout_seconds"] = resources.model_timeout()
    row = db.execute("SELECT value FROM system_settings WHERE key='assistant_ollama'").fetchone()
    if row:
        config.update(json.loads(row["value"]))
    return validated(config, config)


def validated(data, defaults):
    from teaching import require
    keys = ("base_url", "default_model", "temperature", "request_timeout_seconds")
    config = {key: data.get(key, defaults.get(key)) for key in keys}
    address = config["base_url"]
    try:
        parsed = urlsplit(address)
        valid = (isinstance(address,str) and parsed.scheme == "http" and
                 parsed.hostname in ("127.0.0.1","localhost") and parsed.username is None and
                 parsed.password is None and parsed.path in ("", "/") and not parsed.query and
                 not parsed.fragment and 1 <= (parsed.port if parsed.port is not None else 11434) <= 65535)
    except (ValueError, TypeError, AttributeError):
        valid = False
    require(valid,"服务地址仅接受本机 HTTP 回环地址及端口")
    config["port"] = parsed.port if parsed.port is not None else 11434
    config["base_url"] = f"http://127.0.0.1:{config['port']}"
    model = config["default_model"]
    require(model is None or isinstance(model,str) and resources.valid_model(model), "模型名称无效")
    require(type(config["temperature"]) in (int,float) and 0<=config["temperature"]<=1,
            "温度范围为 0 至 1")
    require(type(config["request_timeout_seconds"]) is int and 1<=config["request_timeout_seconds"]<=300,
            "请求超时范围为 1 至 300 秒")
    return config


def model_status(config, detailed=False):
    try:
        tags=resources.ollama_status("tags",config["port"])["models"]
        models=[]
        for entry in tags:
            name=entry.get("name")
            if not isinstance(name,str) or not resources.valid_model(name):
                continue
            if not re.search(r"(?:^|[/_-])qwen",name,re.I) and "qwen" not in entry.get("details",{}).get("family","").lower():
                continue
            if "embedding" in name.lower() or (entry.get("capabilities") and "completion" not in entry["capabilities"]):
                continue
            models.append({key:entry.get(key) for key in ("name","size","digest","details")})
        # On the reference host, Qwen2.5 returned complete teaching answers within the response budget.
        models.sort(key=lambda item:(item["name"]!="qwen2.5:1.5b",item["size"] or 0,item["name"]))
        selected=config["default_model"] or (models[0]["name"] if models else None)
        public={"state":"ready" if selected and any(m["name"]==selected for m in models) else "missing",
                "model":selected}
        if detailed:
            public.update(config={k:config[k] for k in ("base_url","default_model","temperature","request_timeout_seconds")},
                          models=models,running=[],version=None)
        try:
            running=resources.ollama_status("ps",config["port"])["models"]
            public["running"]=[{k:item.get(k) for k in ("name","size","size_vram","context_length")}
                               for item in running if detailed or item.get("name")==selected]
            public["version"]=resources.ollama_status("version",config["port"]).get("version")
        except (OSError,ValueError,KeyError,TypeError):
            pass
        return public
    except (OSError,ValueError,KeyError,TypeError):
        status={"state":"offline","model":config["default_model"]}
        if detailed:
            status.update(config={k:config[k] for k in ("base_url","default_model","temperature","request_timeout_seconds")},
                          models=[],running=[],version=None)
        return status


def thread(teaching, actor, thread_id):
    from teaching import require
    result=teaching.db.execute("SELECT * FROM assistant_threads WHERE id=? AND owner=?",
                               (thread_id,actor["id"])).fetchone()
    require(result,"对话不存在",404)
    return result


def routes(teaching, actor, method, route, data):
    from teaching import integer, now, require, string
    require(actor,"请先登录",401)
    require(not teaching.demo_reviewer(actor),"验收体验账号仅开放观察",403)
    db=teaching.db
    if route=="assistant-threads" and method=="GET":
        return [dict(row) for row in db.execute("""SELECT id,title,scope,updated FROM assistant_threads
            WHERE owner=? AND scope NOT LIKE 'pharma:%' ORDER BY updated DESC,id DESC""",(actor["id"],))]
    if route=="assistant-thread" and method=="POST":
        action=string(data,"action",12)
        if action=="list":
            scope=teaching.knowledge_scope(data)
            return [dict(row) for row in db.execute("""SELECT id,title,scope,updated FROM assistant_threads
                WHERE owner=? AND scope=? ORDER BY updated DESC,id DESC""",(actor["id"],scope))]
        if action=="create":
            require(db.execute("SELECT COUNT(*) FROM assistant_threads WHERE owner=?",(actor["id"],)).fetchone()[0]<250,
                    "对话已达 250 条，请先清理不再使用的对话",409)
            scope=teaching.knowledge_scope(data)
            return {"id":db.execute("INSERT INTO assistant_threads(owner,title,scope,updated) VALUES(?,?,?,?)",
                (actor["id"],"新对话",scope,now())).lastrowid}
        current=thread(teaching,actor,integer(data,"id"))
        if action=="read":
            turns=[]
            for row in db.execute("""SELECT id,question,answer,sources,context,model,metrics,created
                    FROM assistant_turns WHERE thread=? ORDER BY id""",(current["id"],)):
                turns.append({**dict(row),**{key:json.loads(row[key]) for key in ("sources","context","metrics")}})
            return {"id":current["id"],"scope":current["scope"],"title":current["title"],"turns":turns}
        if action=="rename":
            db.execute("UPDATE assistant_threads SET title=? WHERE id=?",(string(data,"title",80),current["id"]))
        elif action=="delete":
            db.execute("DELETE FROM assistant_threads WHERE id=?",(current["id"],))
        else:
            require(False,"对话操作无效")
        return {"ok":True}
    require(False,"助手接口不存在",404)


def context_for(teaching,actor,requested):
    from teaching import require
    require(isinstance(requested,dict),"教学上下文格式有误")
    room=next((r for r in teaching.manifest["rooms"] if r["id"]==requested.get("room")),None)
    target=requested.get("target")
    placement=teaching.targets.get(target) if isinstance(target,str) else None
    if placement:
        require(not room or room["id"]==placement[0]["id"],"设备与科室不匹配")
        room,device=placement
    else:
        device=None
    context={}
    if room:
        context.update(room=room["id"],room_name=room["label"])
    if device:
        asset=device["asset"]
        context.update(target=device["id"],device_name=teaching.manifest["device_names"][asset],asset=asset)
        count=len(teaching.manifest.get("device_practice",{}).get(asset,[]))
        count+=len(teaching.manifest.get("device_operations",{}).get(asset,{}).get("steps",[]))
        step=requested.get("step")
        if type(step) is int and 1<=step<=count:
            context["step"]=step
        row=teaching.db.execute("""SELECT kind FROM learning_events WHERE user_id=? AND target=?
            AND kind IN ('device-practice','device-operation') ORDER BY kind LIMIT 1""",(actor["id"],device["id"])).fetchone()
        if row:
            context["progress"]="本人已有设备操作记录" if row["kind"]=="device-operation" else "本人已保存部件识别"
    task=requested.get("task")
    if type(task) is int:
        row=teaching.db.execute("""SELECT a.title FROM assignments a JOIN enrollment e ON e.class_id=a.class_id
          WHERE a.id=? AND a.published=1 AND e.student_id=?""",(task,actor["id"])).fetchone()
        if row:
            context["task"]=row["title"]
    return context


def project_guides():
    return json.loads(PROJECT_GUIDES.read_text(encoding="utf-8")) if PROJECT_GUIDES.is_file() else []


def prepare(teaching,actor,data,config):
    from teaching import require,integer,string
    require(actor,"请先登录",401)
    require(not teaching.demo_reviewer(actor),"验收体验账号仅开放观察",403)
    current=thread(teaching,actor,integer(data,"thread_id"))
    scope=current["scope"]
    pharma=scope.startswith("pharma:")
    catalog=teaching.knowledge_catalog(scope)
    library=getattr(teaching,"studio_library",None)
    managed=scope=="veterinary" and library is not None and library.has_approved(scope)
    require(catalog or managed,"兽医专业知识库尚未建设完成，需导入有授权且经专业教师审核的资料"
            if scope=="veterinary" else "工程操作知识库暂无资料",409)
    workflow=data.get("workflow","answer")
    require(isinstance(workflow,str) and workflow in resources.WORKFLOWS,"教学工作流无效")
    rows=list(teaching.db.execute("""SELECT id,question,answer,context FROM assistant_turns
                            WHERE thread=? ORDER BY id DESC LIMIT 3""",(current["id"],)))
    retry=data.get("regenerate") is True
    required=None
    if retry:
        require(rows,"暂无可重新生成的回答",409)
        old,*rows=rows
        query=old["question"]
        requested=json.loads(old["context"])
        required=old["id"]
    else:
        query=string(data,"query",400)
        requested=data.get("context",{})
        require(teaching.db.execute("SELECT COUNT(*) FROM assistant_turns WHERE thread=?",(current["id"],)).fetchone()[0]<250,
                "本对话已达 250 轮，请新建对话",409)
    if pharma:
        ctx, system_role = teaching.pharma_assistant_context(actor, scope, requested)
    else:
        ctx, system_role = context_for(teaching,actor,requested), None
    history=[]
    for row in reversed(rows):
        history.extend([{"role":"user","content":row["question"][:350]},
                        {"role":"assistant","content":row["answer"][:600]}])
    wanted=ctx.get("asset","")
    prior=rows[0]["question"] if rows else ""
    search=" ".join(filter(None,(query,ctx.get("device_name"),ctx.get("room_name"),
                                ctx.get("module_name"),prior if len(query)<25 else "")))
    options=teaching.knowledge_settings()
    options["count"]=min(3,options["count"])
    linked=[]
    local=[]
    if scope=="engineering":
        for room in teaching.manifest["rooms"]:
            if room["label"] in query or room["id"]==ctx.get("room"):
                link={"room":room["id"],"label":room["label"]}
                if room["id"]==ctx.get("room") and ctx.get("target"):
                    link.update(target=ctx["target"],label=ctx["device_name"]+"实训")
                linked.append(link)
        if "解剖" in query:
            for key,layers in teaching.manifest.get("anatomy",{}).items():
                if any(layer.get("file") for layer in layers):
                    linked.append({"room":key,"anatomy":True,"label":("犬科" if key=="canine" else "猫科")+"解剖图谱"})
        if wanted=="A31" or re.search(r"\bCT\b",query+" "+prior,re.I):
            flags=[key for key,terms in CT_TERMS.items() if any(term in query for term in terms)]
            fact=" ".join(CT_FACTS[key] for key in (flags or CT_FACTS))
            local.append({"id":"ct-simulator-steps","title":"CT 模拟床板操作","source":CT_SOURCE,"body":fact})
        if not linked and len(query)<25 and prior:
            for candidate in teaching.manifest["rooms"]:
                if candidate["label"] in prior:
                    linked.append({"room":candidate["id"],"label":candidate["label"]})
        if linked:
            linked_source={"id":"platform-navigation","title":"本机平台入口",
                           "source":"平台科室及解剖资源清单 · asset_manifest.json",
                           "body":"可用入口："+ "，".join(link["label"] for link in linked)}
        else:
            linked_source=None
    else:
        linked_source=None
    return dict(thread=current["id"],query=query,scope=scope,context=ctx,prior=history,prior_query=prior,
                search=search[:850],catalog=catalog,options=options,library=library,linked_source=linked_source,
                local=local,links=linked,replacement=required,workflow=workflow,system_role=system_role,config=config)


def retrieve_question(prepared):
    from teaching import require
    scope,query,ctx=(prepared[key] for key in ("scope","query","context"))
    search,prior,catalog,options=(prepared[key] for key in ("search","prior_query","catalog","options"))
    library=prepared["library"]
    local=prepared["local"]
    status=None
    matches=[]
    if local:
        matches=local[:]
    elif library is not None:
        library_scope="iot" if scope=="engineering" else scope
        retrieval_options={"method":"hybrid","top_k":options["count"],"threshold":.20,
                           "vector_weight":.55,"rerank_model":"auto"}
        found,status=library.retrieve(library_scope,search,catalog,retrieval_options,prepared["config"],
                                      approved_only=scope=="veterinary")
        matches=[dict(item,id=item["document_id"],body=item["excerpt"]) for item in found]
    if not matches:
        matches=resources.knowledge_matches(catalog,search,**options)
    if not matches and prior and scope=="engineering":
        matches=resources.knowledge_matches(catalog,prior,**options)
    if not matches and scope.startswith("pharma:"):
        matches=catalog[:3]
    if prepared["linked_source"]:
        matches.append(prepared["linked_source"])
    require(matches,"所选知识范围暂无可靠资料匹配，请调整问题或切换教学上下文",404)
    history=prepared["prior"]
    matches=matches[:4]
    sources=[{k:item[k] for k in ("id","title","source","chapter","pages","review_status","section","child_number",
                                 "sha256","fulltext_score","vector_score","model_rank","rerank_position") if k in item}
             for item in matches]
    confirmed=matches[0]["body"] if matches[0]["id"]=="ct-simulator-steps" else None
    passages = pharmacy_passages(matches, search) if scope.startswith("pharma:") else []
    snippets="\n\n".join(f"[{i}] {item['title']}\n{item['body'][:450]}" for i,item in enumerate(matches,1))
    prompt=(f"教学上下文：{json.dumps(ctx,ensure_ascii=False)}\n学生问题：{query}" if ctx else query)
    if confirmed:
        prompt=query+"\n请用中文直接回答，以「按钮名称」开头，然后用一句话说明动作。"
        snippets="[1] CT 仿真控制规则\n"+confirmed
        history=[]
    return dict(thread=prepared["thread"],query=query,context=ctx,prior=history,prompt=prompt,snippets=snippets,
                sources=sources,links=prepared["links"],verified=confirmed,replacement=prepared["replacement"],
                workflow=prepared["workflow"],system_role=prepared["system_role"],retrieval=status,passages=passages)


def pharmacy_passages(matches, query):
    terms = {part for word in re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", query.casefold())
             for part in ([word] if len(word) <= 2 or word.isascii() else
                          [word[index:index + 2] for index in range(len(word) - 1)])}
    candidates = []
    for source, item in enumerate(matches, start=1):
        for sentence in re.findall(r"[^。！？\n]+[。！？]?", item["body"]):
            sentence = sentence.strip()
            if sentence:
                score = sum(term in sentence.casefold() for term in terms)
                # Use the cited title to disambiguate equally relevant sentences from different lectures.
                title_terms = sum(term in item.get("title", "").casefold() for term in terms)
                candidates.append((score, title_terms, source, sentence))
    candidates.sort(key=lambda row: (-row[0], -row[1], row[2]))
    return [{"source": source, "text": sentence, "matches": score, "title_matches": title_terms}
            for score, title_terms, source, sentence in candidates[:10]]


def answer_pharmacy(job, model, question, config):
    passages=question["passages"]
    if not passages:
        return "当前教学资料缺少可核查内容。", "no-passage"
    best=passages[0]["matches"]
    title_best=passages[0].get("title_matches",0)
    candidates=[item for item in passages if item["matches"]==best and item.get("title_matches",0)==title_best]
    numbered="\n".join(f"{i}. {item['text']}" for i,item in enumerate(candidates,1))
    instructions=(question["system_role"] or "") + "在编号资料中选择最直接回答问题的一句，输出 JSON 编号。"
    output_format={"type":"object","properties":{"sentence":{"enum":list(range(1,len(candidates)+1))}},
                   "required":["sentence"]}
    # Only a source sentence selected by a validated number reaches the conversation.
    try:
        selected="".join(job.stream(model,question["prompt"],question["prior"],numbered,"select",config=config,
                                   system_role=instructions,output_format=output_format)).strip() if model else ""
    except ValueError:
        selected=""
    if job.stop.is_set():
        return "", "stopped"
    try:
        index=json.loads(selected)["sentence"]
    except (TypeError,KeyError,ValueError):
        index=None
    if type(index) is int and 1<=index<=len(candidates):
        item,method=candidates[index-1],"model-passage"
    else:
        item,method=candidates[0],"search-passage"
    context=question["context"]
    if context.get("stage")=="practice":
        current=context.get("current",{})
        state=context.get("equipment") or {}
        latest=context.get("recent_operation",{})
        lines=[context["agent"]+" · "+context["module_name"]]
        if current:
            lines.append(current["station"]+" · "+current["label"])
        if state.get("phase"):
            lines.append("设备阶段："+state["phase"]+("（已暂停）" if state.get("paused") else ""))
        if latest.get("feedback"):
            lines.append("最近操作未通过："+latest["feedback"])
        if context.get("coaching"):
            lines.append(context["coaching"])
        lines.append(f"{item['text']} [{item['source']}]")
        return "\n".join(lines),method
    if context.get("stage")=="post":
        evidence=context.get("review",[])
        prefix="；".join(f"{row['step']}（{row['dimension']}）：{row['reason']}。{row['reinforcement']}" for row in evidence)
        if not prefix:
            prefix="本轮报告在该角色关注范围内没有可归类的扣分记录。"
        if context.get("resource"):
            prefix+="\n复习："+context["resource"]
        return f"{prefix}\n参考资料：{item['text']} [{item['source']}]",method
    return f"{item['text']} [{item['source']}]",method


def save(teaching,actor,question,answer,model,metrics):
    from teaching import now
    current=thread(teaching,actor,question["thread"])
    db=teaching.db
    data=(question["query"],answer,json.dumps(question["sources"],ensure_ascii=False),
          json.dumps({**question["context"],"links":question["links"],"verified":question["verified"]},ensure_ascii=False),
          model or "source-only",json.dumps(metrics),now())
    db.execute("BEGIN IMMEDIATE")
    try:
        if question["replacement"] is not None:
            db.execute("""UPDATE assistant_turns SET question=?,answer=?,sources=?,context=?,model=?,metrics=?,created=?
                          WHERE id=? AND thread=?""",(*data,question["replacement"],current["id"]))
        else:
            db.execute("""INSERT INTO assistant_turns(question,answer,sources,context,model,metrics,created,thread)
                          VALUES(?,?,?,?,?,?,?,?)""",(*data,current["id"]))
        title=question["query"][:40] if current["title"]=="新对话" else current["title"]
        db.execute("UPDATE assistant_threads SET title=?,updated=? WHERE id=?",(title,now(),current["id"]))
        db.commit()
    except BaseException:
        db.rollback()
        raise
