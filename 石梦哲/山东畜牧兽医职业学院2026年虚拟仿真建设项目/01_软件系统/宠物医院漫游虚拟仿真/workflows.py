"""Bounded, declarative teaching workflows for the local platform."""
import json
import re

MODES=("workflow","chatflow","chatbot","agent")
KINDS=("input","knowledge","text","condition","model","agent","output")
SCHEMA="""
CREATE TABLE IF NOT EXISTS ai_workflows (
 id INTEGER PRIMARY KEY,title TEXT NOT NULL,definition TEXT NOT NULL,published INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS ai_flow_turns (
 id INTEGER PRIMARY KEY,flow_id INTEGER NOT NULL REFERENCES ai_workflows(id),user_id INTEGER NOT NULL REFERENCES users(id),
 request TEXT NOT NULL,answer TEXT NOT NULL,created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ai_flow_user ON ai_flow_turns(flow_id,user_id,id);
"""
TEMPLATES={
 "workflow":{"mode":"workflow","nodes":[{"id":"input","kind":"input"},{"id":"lookup","kind":"knowledge","from":"input"},
    {"id":"out","kind":"output","from":"lookup"}]},
 "chatflow":{"mode":"chatflow","nodes":[{"id":"input","kind":"input"},{"id":"lookup","kind":"knowledge","from":"input"},
    {"id":"chat","kind":"model","from":"lookup"},{"id":"out","kind":"output","from":"chat"}]},
 "chatbot":{"mode":"chatbot","nodes":[{"id":"input","kind":"input"},{"id":"lookup","kind":"knowledge","from":"input"},
    {"id":"reply","kind":"model","from":"lookup"},{"id":"out","kind":"output","from":"reply"}]},
 "agent":{"mode":"agent","nodes":[{"id":"input","kind":"input"},{"id":"tools","kind":"agent","from":"input"},
    {"id":"out","kind":"output","from":"tools"}]},
}


def demand(test,message):
    if not test:
        raise ValueError(message)


def parents(node):
    if node["kind"]=="input":
        return []
    values=[node.get("from")]
    if node["kind"]=="condition":
        values.extend((node.get("yes"),node.get("no")))
    return values


def validate(raw):
    demand(isinstance(raw,dict),"流程必须是 JSON 对象")
    mode=raw.get("mode")
    draft=raw.get("nodes")
    demand(mode in MODES and isinstance(draft,list) and 2<=len(draft)<=18,"请选择流程类型并配置 2～18 个节点")
    nodes={}
    for raw_node in draft:
        demand(isinstance(raw_node,dict),"节点配置须为对象")
        code=raw_node.get("id")
        kind=raw_node.get("kind")
        demand(isinstance(code,str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,31}",code) and code not in nodes,"节点编号无效或重复")
        demand(kind in KINDS,"未知节点类型")
        node={"id":code,"kind":kind}
        if kind!="input":
            node["from"]=raw_node.get("from")
        if kind=="condition":
            node.update(yes=raw_node.get("yes"),no=raw_node.get("no"))
            predicate=raw_node.get("predicate","has_sources")
            demand(predicate in ("has_sources","contains","not_empty"),"条件类型无效")
            term=raw_node.get("term","")
            demand(isinstance(term,str) and len(term)<=100 and (predicate!="contains" or term.strip()),"条件匹配词无效")
            node.update(predicate=predicate,term=term)
        if kind=="knowledge":
            limit=raw_node.get("limit",3)
            demand(type(limit) is int and 1<=limit<=8,"检索条数须为 1～8")
            node["limit"]=limit
        if kind=="text":
            action=raw_node.get("action","strip")
            value=raw_node.get("value","")
            demand(action in ("strip","prefix","suffix","truncate"),"文本处理类型无效")
            demand(isinstance(value,str) and len(value)<=200,"文本参数最多 200 字")
            if action=="truncate":
                demand(value.isascii() and value.isdigit() and 1<=int(value)<=12000,"截取长度须为 1～12000")
            node.update(action=action,value=value)
        if kind in ("model","agent"):
            task=raw_node.get("task","answer")
            demand(task in ("answer","study","review"),"模型任务无效")
            node["task"]=task
        nodes[code]=node
    outputs=[key for key,node in nodes.items() if node["kind"]=="output"]
    demand(len(outputs)==1 and sum(n["kind"]=="input" for n in nodes.values())==1,"需要唯一输入和唯一输出")
    model_nodes=sum(node["kind"] in ("model","agent") for node in nodes.values())
    demand(model_nodes<=1,"每条流程最多一次推理")
    demand(mode not in ("chatflow","chatbot") or model_nodes==1,"对话流程需要一个模型或 Agent 节点")
    demand(mode!="agent" or any(node["kind"]=="agent" for node in nodes.values()),"Agent 需配置受控工具节点")
    demand(mode=="agent" or all(node["kind"]!="agent" for node in nodes.values()),"受控工具节点须在 Agent 模式中使用")
    for node in nodes.values():
        demand(all(isinstance(value,str) and value in nodes for value in parents(node)),"有节点引用不存在")

    reachable=set()
    stack=set()
    def visit(code):
        demand(code not in stack,"连接存在循环")
        if code in reachable:
            return
        stack.add(code)
        for parent in parents(nodes[code]):
            visit(parent)
        stack.remove(code)
        reachable.add(code)
    visit(outputs[0])
    demand(len(reachable)==len(nodes),"所有节点都须连接到输出")
    return {"mode":mode,"nodes":list(nodes.values())}


def execute(spec,request,search,generate,inventory,emit,stopped):
    """Lazy DAG evaluation with an explicit branch and allowlisted teaching tools."""
    nodes={node["id"]:node for node in spec["nodes"]}
    out=next(node["id"] for node in nodes.values() if node["kind"]=="output")
    cached={}
    def evaluate(code):
        demand(not stopped(),"执行已停止")
        if code in cached:
            return cached[code]
        node=nodes[code]
        kind=node["kind"]
        emit("node",node=code,kind=kind,state="running")
        try:
            if kind=="input":
                result={"text":request,"sources":[]}
            else:
                result=evaluate(node["from"]).copy()
                text=result["text"]
                if kind=="knowledge":
                    hits=search(text,node["limit"])
                    result["sources"]=hits
                    result["text"]="\n\n".join(f"[{row['id']}] {row['title']}\n{row['body'][:550]}" for row in hits)
                elif kind=="text":
                    value=node["value"]
                    result["text"]={"strip":lambda:text.strip(),"prefix":lambda:value+text,
                        "suffix":lambda:text+value,"truncate":lambda:text[:int(value)]}[node["action"]]()
                elif kind=="condition":
                    passing={"has_sources":lambda:bool(result["sources"]),"contains":lambda:node["term"] in text,
                             "not_empty":lambda:bool(text.strip())}[node["predicate"]]()
                    result=evaluate(node["yes"] if passing else node["no"])
                elif kind=="agent":
                    hits=search(request,3)
                    if not hits:
                        hits=inventory(request)
                        emit("tool",node=code,name="科室和设备目录",results=len(hits))
                    else:
                        emit("tool",node=code,name="知识库检索",results=len(hits))
                    result={"text":generate(node["task"],request,hits),"sources":hits}
                elif kind=="model":
                    result["text"]=generate(node["task"],text,result["sources"])
            result["text"]=result["text"][:12000]
            cached[code]=result
            emit("node",node=code,kind=kind,state="done")
            return result
        except ValueError:
            emit("node",node=code,kind=kind,state="stopped" if stopped() else "error")
            raise
    return evaluate(out)


def public_sources(rows):
    return [{key:row[key] for key in ("id","title","source")} for row in rows]
