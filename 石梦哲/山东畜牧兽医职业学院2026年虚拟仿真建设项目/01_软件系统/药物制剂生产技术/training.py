"""Module-specific pharmaceutical training and persistent run records."""
import json
import math
import struct
from functools import lru_cache
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import process_curriculum as curriculum

WEB=Path(__file__).with_name("web")
AGENT_CONFIG=Path(__file__).resolve().parents[2]/"04_AI与数字人/知识库/药学智能体角色配置.json"
MODEL_DIR=Path(__file__).resolve().parents[2]/"02_三维模型/药物制剂生产技术"
VIDEO_DIR=Path(__file__).resolve().parents[2]/"03_教学资源/药物制剂生产技术"
MODULE_ROWS=[
 ("m01","安瓿清洗、干燥灭菌","安瓿处理工位.glb","洗瓶机、干燥灭菌隧道、输送线","39"),
 ("m02","小容量注射剂配液、过滤","配液过滤工位.glb","浓配罐、稀配罐、过滤器组","40"),
 ("m03","小容量注射剂拉丝灌封","拉丝灌封工位.glb","安瓿进料线、拉丝灌封机、成品线","40"),
 ("m04","小容量注射剂灭菌、检漏","灭菌检漏工位.glb","灭菌柜、灭菌车、检漏台","41"),
 ("m05","口服液灌装","口服液灌装工位.glb","灌装机、轧盖机、抽检台","41"),
 ("m06","冷冻干燥机使用","冻干工位.glb","冻干机、板层、真空与冷凝系统","41"),
 ("m07","中药提取、浓缩","提取浓缩工位.glb","提取罐、过滤器、单效浓缩器","42")]
MODULES={r[0]:r for r in MODULE_ROWS}
COURSE_VIDEOS={f"{module}{suffix}":VIDEO_DIR/f"{module}{suffix}" for module in MODULES
               for suffix in (".webm","-lesson.mp4","-lesson.vtt","-practice.mp4","-practice.vtt")}
STAFF={
 "m01":(5.05,0,-2.85,math.pi-.1),"m02":(5.05,0,-2.85,math.pi-.1),
 "m03":(-5.05,0,-2.85,.1),"m04":(5.05,0,-2.85,math.pi-.1),
 "m05":(-5.05,0,-2.85,.1),"m06":(-5.05,0,-2.85,.1),
 "m07":(-5.05,0,-2.85,.1)}
MODEL=MODEL_DIR/MODULE_ROWS[0][2]
ASSETS={"factory.glb":MODEL_DIR/"虚拟制药工厂.glb",
        **{f"{row[0]}.glb":MODEL_DIR/row[2] for row in MODULE_ROWS}}
PHASES=["生产准备","设备与工艺操作","过程检查与转序","复位与检验"]
def _steps(rows):
    return [dict(id=r[0],equipment=r[1],label=r[2],profile=r[3],phase=r[4]) for r in rows]
ALL_STEPS={
 "m01":_steps([
 ("joints","washer","检查管路、针头、储水槽和溢排管",None,0),("filter","washer","检查过滤器并安装滤芯",None,0),
 ("fill","washer","开启入槽阀并确认槽满",None,0),("warmup","tunnel","设定烘箱教学档并预热","tunnel",0),
 ("aircheck","tunnel","核对各段风速和风压",None,0),("supplies","washer","打开水和压缩空气，核对模拟压力","supply",1),
 ("heating","washer","设定水温教学档，启动加热与水泵","wash",1),("spray","washer","打开循环水和喷淋阀，核对模拟压力","supply",1),
 ("ultrasonic","washer","启用超声波并选择频率教学档","wash",1),("sample","washer","确认模拟水温就绪并试洗取样",None,1),
 ("autowash","washer","试洗合格后选择自动洗瓶，核对两组频率","wash",1),
 ("confirm_heat","tunnel","确认烘箱模拟状态就绪",None,2),("day_mode","tunnel","选择自动走带，启动日间工作",None,2),
 ("transfer","conveyor","装好链条，转送洗后安瓿完成模拟处理",None,2)]),
 "m02":_steps([
 ("prepare","tank_concentrate","检查浓配罐、管路与过滤组件",None,0),("charge_water","tank_concentrate","按教学液位标尺加入模拟用水","low",0),
 ("add_material","tank_concentrate","加入无药名的模拟物料",None,0),("stir_concentrate","tank_concentrate","启动搅拌并观察浓配罐状态",None,1),
 ("sample_concentrate","qc_station","采集浓配模拟样品",None,1),("pump_transfer","pump_filter","打开模拟输送泵与过滤回路",None,1),
 ("receive_dilute","tank_dilute","在稀配罐接收模拟料液",None,2),("add_dilution","tank_dilute","加入模拟稀释水至液位刻度","course",2),
 ("stir_dilute","tank_dilute","启动稀配搅拌并核对状态",None,2),("filter_inspect","pump_filter","完成模拟过滤并检查观察窗",None,2),
 ("sample_final","qc_station","登记中间产品模拟取样检查",None,3)]),
 "m03":_steps([
 ("check_feed","feed_line","检查安瓿进料线和防护罩",None,0),("check_gas","seal_machine","查看燃气、氧气教学状态",None,0),
 ("trial_seal","seal_machine","启动拉丝头模拟试封",None,1),("inspect_trial","qc_station","检查试封样件状态",None,1),
 ("set_speed","seal_machine","选择生产线速度教学档","course",1),("set_fill","filling_head","选择灌装教学档","course",2),
 ("auto_start","seal_machine","启动模拟灌装与拉丝灌封",None,2),("inspect_product","qc_station","抽检模拟成品装量和封口",None,3)]),
 "m04":_steps([
 ("check_chamber","autoclave","检查灭菌柜、前后门和联锁",None,0),("load_cart","sterilizer_cart","装载教学托盘车",None,0),
 ("close_front","autoclave","关闭前门并确认联锁",None,1),("check_service","autoclave_controls","检查公用工程教学状态",None,1),
 ("set_cycle","autoclave_controls","设定灭菌教学档与循环阶段","course",1),("run_cycle","autoclave_controls","启动模拟灭菌循环",None,2),
 ("cycle_complete","autoclave","等待模拟循环完成",None,2),("unlock_rear","autoclave_controls","循环完成后释放后门教学联锁",None,2),
 ("open_rear","autoclave","打开后门并卸载教学托盘",None,3),("inspect_leak","inspection_table","检查模拟容器与检漏状态",None,3)]),
 "m05":_steps([
 ("check_bottles","bottle_feed","检查口服液瓶进料与输送线",None,0),("check_filler","oral_filler","检查灌装头和防护状态",None,0),
 ("set_volume","oral_filler","选择装量教学档","course",1),("start_fill","oral_filler","启动瓶体输送和模拟灌装",None,2),
 ("transfer_capper","capper","将瓶体转送到轧盖工位",None,2),("start_capper","capper","启动轧盖头模拟封口",None,2),
 ("inspect_oral","qc_station","抽检模拟装量、封口和外观",None,3)]),
 "m06":_steps([
 ("check_chamber","lyophilizer","检查冻干箱体、门封与观察窗",None,0),("check_shelves","shelf_stack","检查搁板和托盘",None,0),
 ("load_trays","shelf_stack","装载教学托盘",None,0),("close_door","lyophilizer","关闭箱门并确认联锁",None,1),
 ("power_up","lyophilizer_controls","启动设备与冷凝系统教学状态",None,1),("pre_freeze","lyophilizer_controls","选择预冻模拟阶段","low",2),
 ("primary_dry","lyophilizer_controls","选择一次干燥教学曲线","course",2),("secondary_dry","lyophilizer_controls","选择再干燥教学曲线","high",2),
 ("inspect_curve","lyophilizer_controls","检查真空与教学曲线",None,2),("finish_lyo","shelf_stack","完成教学压塞阶段并取出托盘",None,3)]),
 "m07":_steps([
 ("check_extract","extractor","检查提取罐、夹套与管线",None,0),("charge_extract","extractor","加入无药名模拟物料并选教学液位","low",0),
 ("heat_extract","extractor_controls","启动提取罐教学加热",None,1),("mix_extract","extractor","启动搅拌并观察模拟状态",None,1),
 ("drain_extract","extractor_controls","打开模拟出料阀",None,2),("filter_extract","filter_vessel","输送模拟料液通过过滤器",None,2),
 ("receive_extract","holding_tank","在暂存罐接收模拟滤液",None,2),("feed_evaporator","evaporator","转送至单效浓缩器",None,3),
 ("concentrate","evaporator_controls","启动模拟浓缩阶段","course",3),("inspect_extract","qc_station","观察模拟终点并记录",None,3)])}
PROFILES={"tunnel":"烘箱教学档","supply":"供给教学档","wash":"洗瓶教学档",
 "low":"模拟低档","course":"教学档","high":"模拟高档"}
MACHINE_NAMES={
 "washer":"安瓿清洗机","tunnel":"干燥灭菌隧道","conveyor":"安瓿输送线",
 "tank_concentrate":"浓配罐","tank_dilute":"稀配罐","pump_filter":"输送泵与过滤器组","qc_station":"模拟检查台",
 "feed_line":"安瓿进料线","seal_machine":"拉丝灌封机","filling_head":"灌装头","autoclave":"灭菌检漏柜",
 "sterilizer_cart":"灭菌车与托盘","autoclave_controls":"灭菌控制台","inspection_table":"检漏检查台",
 "bottle_feed":"口服液瓶输送线","oral_filler":"口服液灌装机","capper":"轧盖机",
 "lyophilizer":"冷冻干燥机","shelf_stack":"冻干搁板与托盘","lyophilizer_controls":"冻干控制台",
 "extractor":"中药提取罐","extractor_controls":"提取控制台","filter_vessel":"过滤器",
 "holding_tank":"暂存罐","evaporator":"单效浓缩器","evaporator_controls":"浓缩控制台"}
KNOWLEDGE=[
 ("教学边界","设备状态、液位和曲线均为教学模拟，不等同于生产参数、放行标准或药品配方。"),
 ("流程学习","各模块依采购文件列出的工序配置。正式参数及质量判定需使用经专业教师审核的课程资料。"),
 ("报告管理","练习和考核分别记录操作顺序及错误。场景动画不会自动推进考核。")]

CONTROL_STATIONS={
    "m04":("autoclave_controls", "run_cycle"),
    "m06":("lyophilizer_controls", "power_up"),
}
LYO_PHASES={"power_up":"设备准备","pre_freeze":"预冻","primary_dry":"一次干燥","secondary_dry":"再干燥"}


def equipment_state(module, steps, events, now):
    if module not in CONTROL_STATIONS:
        return None
    running=False
    paused=False
    elapsed=0.0
    started=None
    phase="待启动"
    alarm=None
    profile=None
    cycle_duration=2
    for event in events:
        action=event["step"]
        at=event["time"]
        if not event["ok"]:
            alarm=event.get("error")
            continue
        if event.get("profile"):
            profile=event["profile"]
        if action=="cycle_time" and event.get("reading"):
            cycle_duration=event["reading"]["value"]
        if action=="ack":
            alarm=None
        elif action=="pause":
            if started is not None:
                elapsed+=max(0,at-started)
            started=None
            paused=True
        elif action=="resume":
            started=at
            paused=False
        elif action=="reset_cycle":
            started=None
            elapsed=0.0
            paused=True
            alarm=None
        elif module=="m04" and action=="run_cycle" or module=="m06" and action in LYO_PHASES:
            started=at
            elapsed=0.0
            running=True
            paused=False
            phase="灭菌教学循环" if module=="m04" else LYO_PHASES[action]
        elif module=="m04" and action=="cycle_complete" or module=="m06" and action=="finish_lyo":
            if started is not None:
                elapsed+=max(0,at-started)
            started=None
            running=False
            paused=False
            phase="循环结束" if module=="m04" else "压塞与取出完成"
    elapsed+=max(0,now-started) if started is not None else 0
    closed="close_front" in steps if module=="m04" else "close_door" in steps and "finish_lyo" not in steps
    rear_open=module=="m04" and "open_rear" in steps
    return {
        "phase":phase,"running":running,"paused":paused,"elapsed":elapsed,
        "ready":module=="m04" and running and not paused and elapsed>=cycle_duration,
        "cycleDuration":cycle_duration,
        "frontClosed":closed,"rearOpen":rear_open,
        "locked":closed and ("unlock_rear" not in steps if module=="m04" else True),
        "alarm":alarm,"profile":profile,
    }


@lru_cache(maxsize=32)
def _glb_parts(path, modified):
    with path.open("rb") as source:
        header=source.read(20)
        if len(header)!=20 or header[:4]!=b"glTF" or header[16:20]!=b"JSON":
            raise ValueError("设备模型不是有效的 GLB 文件")
        doc=json.loads(source.read(struct.unpack_from("<I",header,12)[0]))
    return [(node["name"],node.get("extras",{})) for node in doc.get("nodes",[])
            if "mesh" in node and node.get("name")]


def inspection_parts(module):
    scene=ASSETS[module+".glb"]
    kit=MODEL_DIR/"制药专业操作教学部件.glb"
    matches={}
    for path in (scene,kit):
        if not path.is_file():
            continue
        for name,data in _glb_parts(path,path.stat().st_mtime_ns):
            if data.get("kitModule",module)!=module or data.get("part")=="sign" or name.startswith(("support","foot")):
                continue
            station=data.get("station") or data.get("targetStation")
            if station:
                matches.setdefault(station,set()).add(name)
    return matches


def inspection_labels(module):
    labels={}
    for path in (ASSETS[module+".glb"],MODEL_DIR/"制药专业操作教学部件.glb"):
        if not path.is_file():
            continue
        for name,data in _glb_parts(path,path.stat().st_mtime_ns):
            if data.get("kitModule",module)!=module:
                continue
            station=data.get("station") or data.get("targetStation")
            label=data.get("label","")
            if station and any("\u3400"<=char<="\u9fff" for char in label):
                labels[(station,name)]=label
    return labels


def create_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS pharma_runs (
        id TEXT PRIMARY KEY,owner TEXT NOT NULL,mode TEXT NOT NULL,started INTEGER NOT NULL,
        saved INTEGER,steps TEXT NOT NULL,events TEXT NOT NULL)""")
    columns={row[1] for row in db.execute("PRAGMA table_info(pharma_runs)")}
    if "module" not in columns:
        db.execute("ALTER TABLE pharma_runs ADD COLUMN module TEXT NOT NULL DEFAULT 'm01'")
    if "scenario" not in columns:
        db.execute("ALTER TABLE pharma_runs ADD COLUMN scenario TEXT")
    db.execute("""CREATE TABLE IF NOT EXISTS pharma_policy (
        teacher TEXT NOT NULL, learner TEXT NOT NULL, module TEXT NOT NULL,
        scenario TEXT NOT NULL, PRIMARY KEY(teacher,learner,module))""")
    db.execute("""CREATE TABLE IF NOT EXISTS pharma_active (
        owner TEXT NOT NULL,module TEXT NOT NULL,run TEXT NOT NULL,
        PRIMARY KEY(owner,module))""")

def agents(module_id):
    definitions=json.loads(AGENT_CONFIG.read_text(encoding="utf-8"))["agents"]
    return [agent for agent in definitions if agent["moduleScope"] in (module_id,"all")]


def config(module_id="m01", *, can_configure=False):
    if module_id not in MODULES:raise LookupError("制药模块不存在")
    row=MODULES[module_id]
    active=curriculum.curriculum(module_id,ALL_STEPS[module_id],curriculum.DEFAULT)
    purpose,concepts,preview,extension,page=curriculum.LESSONS[module_id]
    placements=json.loads((MODEL_DIR/"生产角色布置.json").read_text(encoding="utf-8"))
    return {"active":module_id,"name":row[1],"modules":[
       {"id":r[0],"name":r[1],"scene":f"/pharma/{r[0]}.glb","equipment":r[3],"procurementPage":r[4],
        "status":"教学方案 · 待专业审校"} for r in MODULE_ROWS],
       "equipment":{m:MACHINE_NAMES[m] for m in dict.fromkeys(s["equipment"] for s in active)},
       "staff":{"role":"制剂实训操作人员方案角色","asset":"/portal/model/pharma-worker",
                "position":STAFF[module_id][:3],"yaw":STAFF[module_id][3],"action":"idle"},
       "agents":agents(module_id),
       "productionStaff":placements[module_id],
       "profiles":PROFILES,"phases":PHASES,"steps":curriculum.public_plan(active),
       "knowledge":[("实训目的",purpose),("基础知识与知识点",concepts),("课前预习",preview),
                    ("巩固拓展",extension),("来源","采购文件第 "+str(page)+" 页 · 教学模拟待专业审校")],
       "teaching":{"canConfigure":can_configure,"version":curriculum.DEFAULT["controlVersion"],"fault":curriculum.FAULTS[module_id][0]},
       "video":f"/pharma/{module_id}.webm" if COURSE_VIDEOS[f"{module_id}.webm"].is_file() else None,
       "lessonVideo":f"/pharma/{module_id}-lesson.mp4" if COURSE_VIDEOS[f"{module_id}-lesson.mp4"].is_file() else None,
       "lessonCaptions":f"/pharma/{module_id}-lesson.vtt" if COURSE_VIDEOS[f"{module_id}-lesson.vtt"].is_file() else None,
       "practiceVideo":f"/pharma/{module_id}-practice.mp4" if COURSE_VIDEOS[f"{module_id}-practice.mp4"].is_file() else None,
       "practiceCaptions":f"/pharma/{module_id}-practice.vtt" if COURSE_VIDEOS[f"{module_id}-practice.vtt"].is_file() else None}

def open_db(path):
    if path.is_symlink() or (path.exists() and path.stat().st_nlink!=1):
        raise ValueError("药学实训库不能使用链接")
    path=path.resolve()
    if not path.is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError("药学实训库须位于项目内")
    return sqlite3.connect(path,timeout=5)

def work_order(body,module):
    values={}
    for field,default,low,high in (("minutes",45,1,240),("hintLimit",3,0,10),("hintCost",1,0,10)):
        value=body.get(field,default)
        if type(value) is not int or not low<=value<=high:
            raise ValueError("请检查限时、提示次数及每次扣分")
        values[field]=value
    targets=body.get("targets",{})
    if not isinstance(targets,dict):
        raise ValueError("教学工单格式错误")
    specs={i["id"]:i["parameter"] for i in config(module)["steps"] if i.get("parameter")}
    for key,value in targets.items():
        if key not in specs or type(value) is not int or not specs[key]["min"]<=value<=specs[key]["max"]:
            raise ValueError("模拟指令须在本模块仪表量程内")
    level_steps=("charge_water","add_dilution","make_to_volume")
    if all(key in specs for key in level_steps):
        levels={key:targets.get(key,specs[key]["target"]) for key in level_steps}
        if levels["add_dilution"]<levels["charge_water"]:
            raise ValueError("稀配目标液位不能低于转入稀配罐的浓配起始液位")
        if levels["make_to_volume"]<levels["add_dilution"]:
            raise ValueError("定容目标液位不能低于稀配加水目标液位")
    return dict(values,targets=targets)


def contacts_checked(events,step):
    return {e["part"] for e in events if e["step"]==step and e["ok"] and e.get("part")}


def explain(module,expected,event,labels,events):
    station=expected["equipment"]
    attempted=event["equipment"]
    picked=labels.get((attempted,event.get("part")),"")
    actual=event.get("choice") or picked or event.get("label","")
    if "reading" in event:
        actual=str(event["reading"]["value"])+event["reading"]["unit"]
    if event.get("profile"):
        actual=PROFILES.get(event["profile"],actual)
    remaining=[part for part in expected.get("contacts",[]) if part not in contacts_checked(events,expected["id"])]
    condition="先完成前序操作，核对工位与运行状态"
    method=expected["label"]
    if remaining:
        condition="逐件核对，尚缺 "+"、".join(labels.get((station,key),"待核定部件") for key in remaining)
    if expected.get("parameter"):
        spec=expected["parameter"]
        method=f'{spec["label"]} · 教学目标 {spec["target"]} ± {spec["tolerance"]} {spec["unit"]}'
    elif expected.get("key"):
        method+=" · "+expected["key"]
    elif expected.get("profile"):
        method+=" · "+PROFILES.get(expected["profile"],"核对教学档位")
    return {"task":MODULES[module][1],"current":expected["label"],"action":event["label"],
            "actual":MACHINE_NAMES[attempted]+" · "+actual,"cause":event["error"],
            "condition":condition,"method":method,"station":station,
            "location":MACHINE_NAMES[station],"nextPart":remaining[0] if remaining else None,
            "retry":"本步未通过，满足条件后可重试","scoring":"按本轮分项规则计入失误"}


def simulation_state(module,events):
    # Values are visual gauge fractions, not quantities or measured process data.
    readings={}
    levels={}
    signals={}
    for event in events:
        if not event["ok"] or event.get("partial"):
            continue
        op=event["step"]
        if event.get("reading"):
            readings[op]=event["reading"]
        if event.get("signal"):
            signals[event["equipment"]]=event["signal"]
        if op in ("charge_water","add_dilution","make_to_volume","charge_extract") and op in readings:
            levels[event["equipment"]]=readings[op]["value"]/100
        elif op=="fill":
            levels["washer"]=1
        elif op=="pump_transfer":
            levels["tank_dilute"]=levels.pop("tank_concentrate",0)
            levels["tank_concentrate"]=0
        elif op=="extract_repeat_water":
            levels["extractor"]=levels.get("holding_tank",0)
        elif op in ("receive_extract","extract_repeat_filter"):
            levels["holding_tank"]=min(1,levels.get("holding_tank",0)+levels.get("extractor",0))
            levels["extractor"]=0
        elif op=="feed_evaporator":
            levels["evaporator"]=levels.get("holding_tank",0)
            levels["holding_tank"]=0
        elif op=="concentrate_transfer":
            levels["holding_tank"]=levels.pop("evaporator",0)
    return {"readings":readings,"levels":levels,"signals":signals}


def workshop_integrity(module):
    parts=inspection_parts(module)
    labels=inspection_labels(module)
    missing=[]
    for item in config(module)["steps"]:
        station=item["equipment"]
        for part in item.get("contacts",[]):
            if part not in parts.get(station,set()) or (station,part) not in labels:
                missing.append(item["label"]+" · "+MACHINE_NAMES[station])
    if not ASSETS[module+".glb"].is_file():
        missing.append("车间模型")
    for name,file in COURSE_VIDEOS.items():
        if name.startswith(module) and (not file.is_file() or not file.stat().st_size):
            missing.append(name)
    return {"module":module,"missing":missing}


def snapshot(row,message=None):
    id,module,mode,started,saved,steps,events,*fields=row
    scenario=json.loads(fields[0]) if fields and fields[0] else None
    steps=json.loads(steps);events=json.loads(events)
    mistakes=sum(not event["ok"] for event in events)
    plan=curriculum.curriculum(module,ALL_STEPS[module],scenario) if scenario else ALL_STEPS[module]
    step_labels={step["id"]:step["label"] for step in plan}
    step_labels.update(pause="停止设备",resume="继续运行",reset_cycle="复位计时",ack="确认报警")
    labels=inspection_labels(module)
    for event in events:
        if not event.get("label"):
            event["label"]=step_labels.get(event["step"],"已记录教学操作")
        if event.get("part"):
            event["partLabel"]=labels.get((event.get("equipment"),event["part"]),"检查对象名称待完善")
    result=curriculum.score(module,scenario,plan,events,steps) if saved and scenario else None
    blind=mode=="assessment" and not saved
    deadline=None
    if mode=="assessment" and scenario and scenario.get("controlVersion",0)>=3:
        deadline=started+60*scenario.get("minutes",45)
    if saved and scenario and scenario.get("controlVersion",0)>=3:
        cursor=0
        for index,event in enumerate(events):
            if cursor>=len(plan):
                break
            expected=plan[cursor]
            if event["ok"] and event["step"]==expected["id"] and not event.get("partial"):
                cursor+=1
            elif not event["ok"] and not event.get("guide") and event["equipment"] in MACHINE_NAMES:
                event["guide"]=explain(module,expected,event,labels,events[:index])
    if blind:
        for event in events:
            event.pop("guide",None)
    fault=None
    if scenario and scenario["fault"]:
        title,symptom,_,choices,_=curriculum.FAULTS[module]
        fault={"title":title,"symptom":symptom,"choices":choices,"hints":scenario["hints"],
               "limit":scenario.get("hintLimit",3),"cost":scenario.get("hintCost",0),
               "used":sum(e["step"]=="diagnosis_hint" for e in events),
               "observed":any(e["step"]=="diagnosis_observe" and e["ok"] for e in events),
               "done":any(e["step"]=="diagnosis_judge" and e["ok"] for e in events)}
    return {"id":id,"module":module,"moduleName":MODULES[module][1],"mode":mode,"started":started,
      "saved":saved,"steps":steps,"events":events,"progress":len(steps),"total":len(plan),
      "plan":curriculum.public_plan(sorted(plan,key=lambda item:item["id"]) if blind else plan,blind),
      "deadline":deadline,"remaining":max(0,deadline-int(time.time())) if deadline else None,
      "timedOut":bool(deadline and (saved or time.time())>=deadline),
      "simulation":simulation_state(module,events),
      "fault":fault,"evaluation":result,
      "mistakes":mistakes,"score":(result["score"] if result else max(0,100-5*mistakes)) if saved else None,
      "message":message,
      "equipmentState":equipment_state(module,steps,events,time.time()),
      "clock":training_clock(module,events,saved)}

def training_clock(module,events,saved):
    if module!="m05":
        return None
    start=next((event["time"] for event in events if event["step"]=="start_capper" and event["ok"]),None)
    if start is None:
        return None
    at=(events[-1]["time"] if saved else time.time())
    return {"minutes":max(0,(at-start)*5),"nextInterval":15,"scale":5}


def get_run(db,owner,id,*,has_scenario=True):
    if not isinstance(id,str) or len(id)!=32:raise ValueError("实训记录标识无效")
    fields="id,module,mode,started,saved,steps,events"
    row=db.execute("SELECT "+fields+(",scenario" if has_scenario else "")+" FROM pharma_runs WHERE id=? AND owner=?",
        (id,owner)).fetchone()
    if not row:raise LookupError("实训记录不存在")
    return snapshot(row)

def assistant_run(path, owner, run_id):
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=5)) as db:
        columns={row[1] for row in db.execute("PRAGMA table_info(pharma_runs)")}
        if not columns:
            raise LookupError("实训记录不存在")
        return get_run(db,str(owner),run_id,has_scenario="scenario" in columns)


def active_assessment(path, owner, module=None):
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=5)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='pharma_active'").fetchone():
            return None
        return db.execute("""SELECT r.id FROM pharma_active a JOIN pharma_runs r ON r.id=a.run
            WHERE a.owner=? AND (? IS NULL OR a.module=?) AND r.mode='assessment' AND r.saved IS NULL LIMIT 1""",
            (str(owner),module,module)).fetchone()


def save_event(db, run, event):
    run["events"].append(event)
    db.execute("UPDATE pharma_runs SET steps=?,events=? WHERE id=?",
               (json.dumps(run["steps"]),json.dumps(run["events"],ensure_ascii=False),run["id"]))
    return get_run(db,run["owner"],run["id"])


def diagnosis(db,run,body):
    fault=run["fault"]
    if not fault:
        raise PermissionError("本轮未获授权开展故障诊断")
    action=body.get("action")
    report=body.get("observation","")
    title,symptom,prompt,choices,key=curriculum.FAULTS[run["module"]]
    event={"time":time.time(),"equipment":"diagnosis","dimension":"diagnosis","error":None,"ok":True}
    if action=="hint":
        if not fault["hints"] or fault["done"]:
            raise PermissionError("教师未授权本轮启发式提示")
        if fault["used"]>=fault["limit"]:
            raise ValueError("本轮启发式提问已用完")
        event.update(step="diagnosis_hint",label="启发式提问",cost=fault["cost"])
        result=save_event(db,run,event)
        result["diagnosisPrompt"]=prompt
        return result
    if fault["done"]:
        raise ValueError("本轮诊断已记录")
    if action=="observe":
        if not isinstance(report,str) or not 4<=len(report.strip())<=150:
            raise ValueError("请记录 4 到 150 字的模拟设备观察")
        event.update(step="diagnosis_observe",label="记录设备观察",observation=report.strip())
    elif action=="judge":
        if not fault["observed"]:
            raise ValueError("请先记录模拟设备观察")
        choice=body.get("choice")
        if choice not in choices:
            raise ValueError("请选择排查路径")
        event.update(step="diagnosis_judge",label="登记排查判断",choice=choice,ok=choice==key)
        if choice!=key:
            event["error"]="该排查路径与已登记的模拟信号不一致"
    else:
        raise ValueError("诊断操作无效")
    return save_event(db,run,event)

def dispatch(path,actor,method,route,body):
    owner=str(actor["id"])
    if method=="GET" and route=="course":
        module=body.get("module","m01")
        course=config(module,can_configure=actor["role"] in ("teacher","admin"))
        course["teaching"]["canInspect"]=actor["role"]=="admin"
        if active_assessment(path,owner,module):
            course["steps"]=curriculum.public_plan(course["steps"],True)
            course["steps"].sort(key=lambda item:item["id"])
        return course
    if method=="POST" and actor["role"] not in ("student","teacher","admin"):
        raise PermissionError("当前角色仅可查看课程与个人报告")
    with closing(open_db(path)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        create_schema(db)
        # Expired exams also close on the next report read or login to the module.
        if route in ("records","start"):
            owners=[owner]
            if route=="records" and actor["role"] in ("admin","teacher"):
                owners.extend(str(row["id"]) for row in actor.get("pharmaLearners",[]))
            for user in owners:
                for exam,began,raw in db.execute("""SELECT r.id,r.started,r.scenario FROM pharma_runs r
                    JOIN pharma_active a ON a.run=r.id WHERE r.owner=? AND r.saved IS NULL AND r.mode='assessment'""",(user,)):
                    settings=json.loads(raw or "{}")
                    if settings.get("controlVersion",0)>=3:
                        deadline=began+60*settings.get("minutes",45)
                        if deadline<=time.time():
                            db.execute("UPDATE pharma_runs SET saved=? WHERE id=?",(deadline,exam))
        if method=="POST" and route=="records" and body.get("integrity") is True:
            if actor["role"]!="admin":
                raise PermissionError("仅管理员可检查资源完整性")
            return [workshop_integrity(key) for key in MODULES]
        if method=="POST" and route=="records":
            learner=body.get("learner")
            if actor["role"] not in ("teacher","admin") or learner not in [row["id"] for row in actor.get("pharmaLearners",[])]:
                raise PermissionError("只能查询授权学生的实训报告")
            rows=db.execute("""SELECT id,module,mode,started,saved,steps,events,scenario FROM pharma_runs
                WHERE owner=? AND module=? AND saved IS NOT NULL ORDER BY saved DESC,rowid DESC LIMIT 50""",
                (str(learner),body.get("module"))).fetchall()
            return [snapshot(row) for row in rows]
        if method=="GET" and route=="records":
            rows=db.execute("SELECT id,module,mode,started,saved,steps,events,scenario FROM pharma_runs WHERE owner=? AND saved IS NOT NULL ORDER BY saved DESC,rowid DESC LIMIT 50",(owner,)).fetchall()
            return [snapshot(row) for row in rows]
        if method=="GET" and route=="policy-learners":
            if actor["role"] not in ("teacher","admin"):
                raise PermissionError("只有教师或管理员可以配置")
            return actor.get("pharmaLearners",[])
        if method!="POST":raise LookupError("接口不存在")
        if route=="policy":
            learner=body.get("learner")
            module=body.get("module")
            gmp=body.get("gmp")
            if actor["role"] not in ("teacher","admin") or learner not in [row["id"] for row in actor.get("pharmaLearners",[])]:
                raise PermissionError("仅可为授权范围内的学生配置")
            if not isinstance(module,str) or module not in MODULES or type(gmp) is not int or not 20<=gmp<=50:
                raise ValueError("模块或 GMP 权重无效，课堂可配置范围为 20–50 分")
            fields=("adsorption","ph","fault","hints")
            if any(type(body.get(key)) is not bool for key in fields) or body["hints"] and not body["fault"]:
                raise ValueError("考核场景设置无效")
            scenario={"gmp":gmp,**work_order(body,module),**{key:body[key] for key in fields}}
            db.execute("DELETE FROM pharma_policy WHERE teacher=? AND learner=? AND module=?",(owner,str(learner),module))
            db.execute("""INSERT INTO pharma_policy(teacher,learner,module,scenario) VALUES(?,?,?,?)
                ON CONFLICT(teacher,learner,module) DO UPDATE SET scenario=excluded.scenario""",
                (owner,str(learner),module,json.dumps(scenario)))
            return {"saved":True}
        if route=="start":
            module=body.get("module","m01");mode=body.get("mode")
            if not isinstance(module,str) or module not in ALL_STEPS or mode not in ("practice","assessment"):
                raise ValueError("请选择已部署模块与练习或考核")
            open_run=db.execute("""SELECT r.id,r.mode FROM pharma_active a JOIN pharma_runs r ON r.id=a.run
                WHERE a.owner=? AND a.module=? AND r.saved IS NULL""",(owner,module)).fetchone()
            if open_run and open_run[1]=="assessment":
                if mode!="assessment":
                    raise PermissionError("请先提交或退出本模块的独立考核")
                return get_run(db,owner,open_run[0])
            scenario=dict(curriculum.DEFAULT)
            if mode=="assessment":
                permitted={str(value) for value in actor.get("pharmaTeachers",[])}
                for teacher,raw in db.execute("SELECT teacher,scenario FROM pharma_policy WHERE learner=? AND module=? ORDER BY rowid DESC",(owner,module)):
                    if teacher in permitted:
                        scenario.update(json.loads(raw))
                        break
            id=uuid4().hex
            db.execute("INSERT INTO pharma_runs(id,owner,module,mode,started,saved,steps,events,scenario) VALUES(?,?,?,?,?,NULL,'[]','[]',?)",
                (id,owner,module,mode,int(time.time()),json.dumps(scenario)))
            db.execute("""INSERT INTO pharma_active(owner,module,run) VALUES(?,?,?)
                ON CONFLICT(owner,module) DO UPDATE SET run=excluded.run""",(owner,module,id))
            return get_run(db,owner,id)
        if route not in ("action","save","control","diagnosis","abandon"):raise LookupError("接口不存在")
        run=get_run(db,owner,body.get("id"))
        run["owner"]=owner
        raw=db.execute("SELECT scenario FROM pharma_runs WHERE id=?",(run["id"],)).fetchone()[0]
        scenario=json.loads(raw) if raw else None
        if run["mode"]=="assessment" and not run["saved"] and scenario and scenario.get("controlVersion",0)>=3:
            if route=="abandon" or run["timedOut"]:
                db.execute("UPDATE pharma_runs SET saved=? WHERE id=? AND saved IS NULL",(int(time.time()),run["id"]))
                result=get_run(db,owner,run["id"])
                result["message"]="已按实际完成情况收卷"
                return result
        if route=="abandon":
            db.execute("DELETE FROM pharma_active WHERE owner=? AND run=?",(owner,run["id"]))
            return {"abandoned":True}
        if scenario and not run["saved"] and not db.execute(
            "SELECT 1 FROM pharma_active WHERE owner=? AND run=?",(owner,run["id"])).fetchone():
            raise ValueError("本轮已退出，请开始新一轮")
        if run["saved"]:
            if route=="save":return run
            raise ValueError("已提交，请开始新一轮")
        steps=ALL_STEPS[run["module"]]
        if scenario:
            steps=curriculum.curriculum(run["module"],steps,scenario)
        if route=="save":
            if (run["progress"]!=len(steps) or run["fault"] and not run["fault"]["done"]) and not (
                    run["mode"]=="assessment" and body.get("submitIncomplete") is True):
                raise ValueError("完成本模块的所有操作与授权故障诊断后才能提交报告")
            db.execute("UPDATE pharma_runs SET saved=? WHERE id=?",(int(time.time()),run["id"]))
            return get_run(db,owner,run["id"])
        if len(run["events"])>=500:raise ValueError("本轮操作达到上限")
        if route=="diagnosis":
            return diagnosis(db,run,body)
        state=run["equipmentState"]
        timestamp=time.time()
        if route=="control":
            station=CONTROL_STATIONS.get(run["module"])
            action=body.get("action")
            if not station or body.get("equipment")!=station[0] or action not in ("pause","resume","reset_cycle","ack"):
                raise ValueError("该操作台无此控制命令")
            permitted={
                "pause":state["running"] and not state["paused"] and not state["ready"],
                "resume":state["running"] and state["paused"],
                "reset_cycle":state["running"] and state["paused"] and run["mode"]=="practice",
                "ack":bool(state["alarm"]),
            }
            if not permitted[action]:
                raise ValueError("当前设备状态不允许该控制命令")
            events=run["events"]+[{"step":action,"equipment":station[0],"time":timestamp,"ok":True,"error":None}]
            db.execute("UPDATE pharma_runs SET events=? WHERE id=?",(json.dumps(events,ensure_ascii=False),run["id"]))
            return get_run(db,owner,run["id"])
        op=body.get("step");machine=body.get("equipment");profile=body.get("profile")
        if not isinstance(machine,str) or machine not in MACHINE_NAMES or not isinstance(op,str) or not any(s["id"]==op for s in steps):
            raise ValueError("当前模块没有该操作")
        expected=steps[run["progress"]] if run["progress"]<len(steps) else None
        cycle_pending=state and run["module"]=="m04" and state["running"] and not state["ready"]
        contacts=expected.get("contacts",[]) if expected else []
        selected=body.get("part") if isinstance(body.get("part"),str) else None
        checked=contacts_checked(run["events"],op)
        interlock={"close_front":("cart_into_cabinet",1.8),"inspect_leak":("unload_cart",1.8)}.get(op)
        if scenario and scenario.get("controlVersion",0)>=4 and run["module"]=="m04" and op in ("unload_cart","run_cycle") and any(
                e["step"]==("open_rear" if op=="unload_cart" else "close_front") and e["ok"] and timestamp-e["time"]<.75 for e in run["events"]):
            message="柜门行程未结束，请等待门位指示稳定再操作"
        elif run["module"]=="m04" and interlock and any(
                e["step"]==interlock[0] and e["ok"] and timestamp-e["time"]<interlock[1] for e in run["events"]):
            message="载架仍在移动，请等待轨道转运完成并停稳"
        elif cycle_pending and op in ("cycle_complete","unlock_rear","open_rear"):
            message="教学循环运行中，后门联锁保持锁定"
        elif state and state["paused"]:
            message="设备已暂停，恢复运行后才能继续工序"
        elif not expected or op!=expected["id"] or (machine!=expected["equipment"] and
                not (run["module"]=="m01" and op=="transfer" and machine=="tunnel")):
            message="所选设备与当前操作工位不符" if expected and op==expected["id"] else "前序操作尚未完成，请核对设备状态及任务顺序"
        elif contacts and (selected not in contacts or selected not in inspection_parts(run["module"]).get(machine,set())):
            message="选中的部件与本步工位要求不符，请核对结构及用途"
        elif contacts and selected in checked:
            message="该对象已经记录，重复检查不能替代其他部件"
        elif expected.get("parameter") and not curriculum.reading_matches(expected["parameter"],body.get("reading")):
            message="仪表读数超出教学工单允许偏差，原设定已保留"
        elif not contacts and expected.get("interaction")=="inspection" and scenario and scenario.get("controlVersion",0)>=2 and (
                not isinstance(body.get("part"),str) or body["part"] not in inspection_parts(run["module"]).get(machine,set())
                or expected["part"] and body["part"]!=expected["part"]):
            message="所选检查对象与实际工位或本步部位不符"
        elif expected["profile"] and profile!=expected["profile"]:
            message="当前教学档位与步骤要求不符"
        elif expected.get("key") and body.get("choice")!=expected["key"]:
            message={"gmp_gown":"更衣资格登记缺失，不能按已核验处理",
                     "gmp_clearance":"上批标签尚未清理，本批清场条件不满足",
                     "add_material":"所选物料标签和教学工单的批次标识不一致",
                     "reject_ampoules":"隔离范围与样品观察结果不符，请逐件复查外观",
                     "oral_reject":"存在可见异常，所选处置未满足隔离和记录要求",
                     "leak_reject":"检漏记录有异常，请检查所选处置能否追溯样品"}.get(op,
                     "当前选择与教学批次卡或样品证据不符")
        elif scenario and op in ("sample_clock","sample_second"):
            previous="start_capper" if op=="sample_clock" else "sample_clock"
            at=next(item["time"] for item in run["events"] if item["step"]==previous and item["ok"])
            message="尚未到达 15 分钟教学抽检点" if timestamp-at<3 else None
        else:message=None
        partial=bool(contacts and message is None and len(checked)+1<len(contacts))
        if message is None and not partial:
            run["steps"].append(op)
        attempted=next(item for item in steps if item["id"]==op)
        dimension=attempted.get("dimension","sequence") if expected and op==expected["id"] else "sequence"
        event={"step":op,"equipment":machine,"time":timestamp,"ok":message is None,"error":message,
               "dimension":dimension,"label":attempted["label"]}
        if attempted.get("question") and isinstance(body.get("choice"),str) and body["choice"] in attempted["options"]:
            event["choice"]=body["choice"]
        if attempted.get("parameter"):
            reading=body.get("reading")
            if type(reading) in (int,float) and math.isfinite(reading):
                event["reading"]={"value":reading,"unit":attempted["parameter"]["unit"]}
        if selected and (attempted.get("interaction")=="inspection" or attempted.get("contacts")) and selected in inspection_parts(run["module"]).get(machine,set()):
            event["part"]=selected
        if partial:
            event["partial"]=True
        if attempted.get("profile") and isinstance(profile,str) and profile in PROFILES:
            event["profile"]=profile
        if message and expected:
            event["guide"]=explain(run["module"],expected,event,inspection_labels(run["module"]),run["events"])
        if message is None and attempted.get("signal"):
            event["signal"]=attempted["signal"]
        if message is None and expected["profile"]:
            event["profile"]=profile
        result=save_event(db,run,event)
        if partial:
            message=f"已检查 {len(checked)+1} / {len(contacts)}，请继续核对其余对象"
        result["message"]=message or "已记录操作"
        return result

