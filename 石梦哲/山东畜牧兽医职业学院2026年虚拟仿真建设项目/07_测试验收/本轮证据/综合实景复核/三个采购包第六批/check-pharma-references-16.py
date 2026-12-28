"""Probe the actual assistant gate for published professional references and separate scopes."""
import http.cookiejar
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from uuid import uuid4

base=f"http://127.0.0.1:{int(sys.argv[1])}/api/teaching/"
api=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
report={"port":int(sys.argv[1]),"probes":[]}
def call(route,data=None):
    request=urllib.request.Request(base+route,None if data is None else json.dumps(data,ensure_ascii=False).encode(),
                                   {"Content-Type":"application/json"})
    for _ in range(5):
        try:
            with api.open(request,timeout=110) as response:
                raw=response.read().decode()
                return [json.loads(line) for line in raw.splitlines()] if route=="assistant-ask" else json.loads(raw)
        except urllib.error.HTTPError as error:
            if error.code!=429:raise
            time.sleep(2)
    raise RuntimeError("Assistant throttled repeated requests")

demo=call("me")["demo"]
student=next(account for account in demo["accounts"] if account["role"]=="student")
call("login",{"username":student["username"],"password":demo["password"]})
checks=[
 ("pharma:m02:solution-filter","过滤灭菌，为什么要保留滤材身份、连接完整性证据和批次合格记录？","who.int",["FDA","植物性药材"]),
 ("pharma:m06:lyophilize","以解吸为主的再干燥，应当怎样区分产品、板层、冷凝系统和真空读数？","fda.gov",["过滤与批次记录","植物性药材"]),
 ("pharma:m01:gmp-coach","国家卫生部令第79号第199条关于开工前核对上批遗留、清洁状态与物料标识是怎么说的？","beijing.gov.cn",["FDA","植物性药材"]),
 ("pharma:m07:herbal-process","哪份 WHO Herbal Materials 资料提到代表性植物性药材抽样、鉴别和外来物检查？","who.int",["FDA","过滤与批次记录"]),
]
for scope,question,domain,excluded in checks:
    thread=call("assistant-thread",{"action":"create","scope":scope})["id"]
    request={"thread_id":thread,"request_id":str(uuid4()),"query":question,"context":{}}
    answer=call("assistant-ask",request)
    sources=next(event["items"] for event in answer if event["event"]=="sources")
    found=any(domain in item["source"] for item in sources)
    scope_safe=all(not any(term in str(item) for term in excluded) for item in sources)
    report["probes"].append({"scope":scope,"request":request,"sourceDomain":domain,
                             "sourceFound":found,"scopeIsolated":scope_safe,"response":answer})
report["passed"]=all(row["sourceFound"] and row["scopeIsolated"] for row in report["probes"])
evidence=Path(__file__).with_name("16-pharma-reference-retrieval.json")
evidence.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
print([(row["scope"],row["sourceFound"],row["scopeIsolated"]) for row in report["probes"]],flush=True)
assert report["passed"]
