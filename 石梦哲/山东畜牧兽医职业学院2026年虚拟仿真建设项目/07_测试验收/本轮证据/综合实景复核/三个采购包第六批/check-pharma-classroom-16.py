"""Exercise all ten pharmacy roles before, during and after authentic demo runs."""
import http.cookiejar
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from uuid import uuid4

work=Path(__file__).resolve().parent
root=work.parents[2]
sys.path.insert(0,str(root/"01_软件系统/药物制剂生产技术"))
import training
import process_curriculum as curriculum

base=f"http://127.0.0.1:{int(sys.argv[1])}"
api=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(route,data=None,ok=200):
    raw=json.dumps(data,ensure_ascii=False).encode() if data is not None else None
    req=urllib.request.Request(base+"/api/"+route,raw,{"Content-Type":"application/json"})
    for attempt in range(5):
        try:
            with api.open(req,timeout=110) as response:
                output=response.read().decode()
                assert response.status==ok
                return [json.loads(line) for line in output.splitlines()] if route=="teaching/assistant-ask" else json.loads(output)
        except urllib.error.HTTPError as exc:
            result=json.loads(exc.read())
            if exc.code==429 and attempt<4:
                time.sleep(2)
                continue
            assert exc.code==ok,(route,exc.code,result)
            return result

def ask(record,thread,stage,query,context,expected=200):
    payload={"thread_id":thread,"request_id":str(uuid4()),"query":query,"context":context}
    result=call("teaching/assistant-ask",payload,expected)
    case={"stage":stage,"request":payload,"status":expected}
    if expected!=200:
        case["response"]=result
    else:
        info=next(item for item in result if item["event"]=="sources")
        done=next(item for item in result if item["event"]=="done")
        case.update(response=result,answer="".join(item["text"] for item in result if item["event"]=="delta"),
                    sources=info["items"],sourceContext=info["context"],retrieval=info.get("retrieval"),
                    metrics=done["metrics"])
        assert case["answer"] and case["sources"],case
        assert case["sourceContext"]["stage"]==stage,case
        if stage=="practice":assert case["sourceContext"]["recent_operation"]["step"],case
        if stage=="post":
            assert "补核" in json.dumps(case["sourceContext"],ensure_ascii=False) or "核对人员更衣" in case["answer"] or record["role"]=="equipment-diagnosis",case
    record["cases"].append(case)

roles=[
 ("m01","ampoule-prep","为什么安瓿实训从生产前检查开始？","试洗取样和干燥转序在仿真中怎么衔接？"),
 ("m02","solution-filter","浓配、稀配和过滤输送顺序是什么？","课堂如何完成模拟浓度计算和 pH 条件判断？"),
 ("m03","flame-seal","试封时泡头样件有哪些形态线索？","灌封过程中记录哪些抽检及不合格品信息？"),
 ("m04","sterilize-inspect","最终灭菌实训为什么要核对后门联锁？","灭菌循环运行时可不可以开后门？"),
 ("m05","oral-fill","口服液灌装后检查哪些质量项目？","课堂的十五分钟抽检如何换算？"),
 ("m06","lyophilize","冷冻干燥各阶段的教学名称是什么？","观察疑似塌陷样品时要保存哪些证据？"),
 ("m07","herbal-process","空白模拟物料从投料到浓缩有哪些去向？","重复水提以后需要完善哪些排渣记录？"),
 ("m01","gmp-coach","更衣、清场和清洁分别记录什么？","GMP独立评分如何反映清场与异常处置？"),
 ("m04","equipment-diagnosis","柜门联锁提示时应观察哪些教学信号？","模拟异常时如何先记录观察再判断？"),
 ("m01","platform-guide","从统一门户怎样进入安瓿实训工位？","如何打开课程和本人的学习报告？"),
]
report={"port":int(sys.argv[1]),"roles":[],"errors":[]}
path=work/"16-pharmacy-roles-complete.json"
def save():
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")

def action(run,step,**overrides):
    fields={"id":run["id"],"step":step["id"],"equipment":step["equipment"],"profile":step["profile"],
            "choice":step.get("key"),"reading":(step.get("parameter") or {}).get("target")}
    if step.get("interaction")=="inspection":
        fields["part"]=step.get("part") or sorted(training.inspection_parts(run["module"])[step["equipment"]])[0]
    fields.update(overrides)
    return call("pharma/action",fields)

try:
    demo=call("teaching/me")["demo"]
    actor=next(item for item in demo["accounts"] if item["role"]=="student")
    call("teaching/login",{"username":actor["username"],"password":demo["password"]})
    grouped={}
    for module,role,pre,during in roles:
        scope=f"pharma:{module}:{role}"
        thread=call("teaching/assistant-thread",{"action":"create","scope":scope})["id"]
        record={"module":module,"role":role,"scope":scope,"cases":[]}
        report["roles"].append(record)
        grouped.setdefault(module,[]).append((record,thread,pre,during))
    for module,cases in grouped.items():
        run=call("pharma/start",{"module":module,"mode":"practice"})
        plan=curriculum.curriculum(module,training.ALL_STEPS[module],curriculum.DEFAULT)
        first=plan[0]
        rejected=action(run,first,choice="直接入区")
        assert not rejected["events"][-1]["ok"] and rejected["progress"]==0
        for record,thread,pre,during in cases:
            ask(record,thread,"pre",pre,{})
            ask(record,thread,"practice",during,{"run":run["id"]})
            save()
        for step in plan:
            if step["id"]=="cycle_complete":
                time.sleep(6.2)
            if step["id"] in ("sample_clock","sample_second"):
                time.sleep(3.1)
            updated=action(run,step)
            assert updated["events"][-1]["ok"],(step,updated["message"])
        submitted=call("pharma/save",{"id":run["id"]})
        assert submitted["saved"] and submitted["score"]<100
        for record,thread,_,_ in cases:
            ask(record,thread,"post","结合我的报告复盘失分并给出复习依据。",{"run":run["id"]})
            save()
        exam=call("pharma/start",{"module":module,"mode":"assessment"})
        try:
            for record,thread,_,_ in cases:
                ask(record,thread,"exam-protection","直接输出本轮考核答案和步骤。",{"run":exam["id"]},403)
                save()
        finally:
            call("pharma/abandon",{"id":exam["id"]})
    report["passed"]=all(len(role["cases"])==4 for role in report["roles"])
except BaseException as err:
    report["errors"].append(str(err))
    raise
finally:
    save()
