
"""IoT storage and teaching API, isolated from the hospital data."""
from ipaddress import ip_address
import json
import re
import sqlite3
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from iot_lessons import SYSTEMS, LANGUAGES, supports, lesson_metadata, python_cases
from simulation import CATALOG, GUIDES, OPTIONAL_OPERATIONS, PROGRAMS, PROTOCOLS, REJECTION_ACTIONS, replay
from iot_components import component, evaluate_component, RADIO_PORT_KINDS, rfid_links, rfid_tags

PROFILES = {
    "power": {"out":"power"}, "pc":{"serial":"serial","network":"socket"},
    "bridge":{"serial":"serial","network":"socket"},
    "reader14443":{"power":"power","host":"serial","field":"14443"},
    "tag14443":{"field":"14443"},
    "reader15693":{"power":"power","host":"serial","field":"15693"},
    "tag15693":{"field":"15693"},
    "gateway":{"network":"socket","radio":"wsn"},
    "sensor":{"radio":"wsn"}, "relay":{"radio":"wsn","output":"relay"},
    "actuator":{"input":"relay"},
}
MODELS = {
    "d01-01":"power","d01-02":"pc","d01-03":"bridge",
    "d02-01":"reader14443","d02-02":"tag14443","d04-01":"reader15693","d04-04":"tag15693",
    "d07-04":"sensor","d07-25":"relay","d07-34":"gateway","d13-08":"actuator",
}
RFID_PROTOCOLS = {"d02":"iso14443", "d03":"iso18000_6c", "d04":"iso15693",
                  "d05":"lhf125k", "d06":"shg24g"}
PROTOCOL_PORTS = {
    "iso14443":"14443", "iso18000_6c":"18000-6C", "iso15693":"15693",
    "lhf125k":"125K", "shg24g":"2.4G",
}
RFID_ROLES = {
    "d02-01":"rfid_reader", "d02-02":"rfid_tag",
    "d03-01":"rfid_reader", "d03-02":"rfid_tag",
    "d04-01":"rfid_reader", "d04-04":"rfid_tag",
    "d05-01":"rfid_reader", "d05-04":"rfid_tag",
    "d06-01":"rfid_reader", "d06-02":"rfid_tag",
}
ZIGBEE_PARTICLES = {"d07-01":"pm2_5_ug_m3", "d07-02":"pm10_ug_m3"}
ZIGBEE_SMOKE_ID = "d07-03"
ZIGBEE_CONTACT_ID = "d07-23"
ZIGBEE_TEACHING_SENSORS = {
    "d07-05":("e06-04","vibration_demo_mm_s","mm/s"),
    "d07-06":("e06-05","motion","boolean"),
    "d07-27":("e06-08","beam_blocked","boolean"),
}
PORT_KINDS = sorted({kind for ports in PROFILES.values() for kind in ports.values()} |
                    set(PROTOCOL_PORTS.values()) | RADIO_PORT_KINDS | {"custom"})
LABS = {f"{g['id']}-{n:02}":title for g in CATALOG["experiments"] for n,title in enumerate(g["items"],1)}
DEVICES = {}
for group in CATALOG["devices"]:
    for n,name in enumerate(group["items"],1):
        key=f"{group['id']}-{n:02}"
        model = MODELS.get(key)
        protocol = RFID_PROTOCOLS.get(group["id"])
        behavior = RFID_ROLES.get(key, model)
        device_ports = PROFILES.get(model, {})
        if behavior == "rfid_reader":
            device_ports = {"power":"power", "host":"serial", "field":PROTOCOL_PORTS[protocol]}
        elif behavior == "rfid_tag":
            device_ports = {"field":PROTOCOL_PORTS[protocol]}
        elif key in ZIGBEE_PARTICLES:
            behavior, device_ports = "particle_sensor", PROFILES["sensor"]
        elif key == ZIGBEE_SMOKE_ID:
            behavior, device_ports = "smoke_sensor", PROFILES["sensor"]
        elif key == ZIGBEE_CONTACT_ID:
            behavior, device_ports = "contact_input", PROFILES["sensor"]
        elif key in ZIGBEE_TEACHING_SENSORS:
            behavior,device_ports="teaching_sensor",PROFILES["sensor"]
        if group["id"] == "d07" and behavior:
            protocol = "zigbee"
        DEVICES[key]={"id":key,"name":name,"category":group["name"],
            "ports":device_ports,"model":model,"behavior":behavior,"protocol":protocol,
            "simulation_only":behavior is not None}
        extension = component(key)
        if extension:
            DEVICES[key].update(extension, simulation_only=True)
        if key in ("d02-01","d02-02"):
            DEVICES[key]["sample"]="/portal/model/"+key
        if key == ZIGBEE_SMOKE_ID:
            DEVICES[key]["experiment"]="e06-03"
        elif key == ZIGBEE_CONTACT_ID:
            DEVICES[key]["experiment"]="e06-14"
        elif key in ZIGBEE_TEACHING_SENSORS:
            DEVICES[key]["experiment"]=ZIGBEE_TEACHING_SENSORS[key][0]

def name(value, limit=80):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:
        raise ValueError(f"名称或字段长度必须为 1–{limit} 个字符")
    return value.strip()

def uid(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",value):
        raise ValueError("标识无效")
    return value

def number(value, lower, upper):
    if type(value) not in (int,float) or not lower<=value<=upper:
        raise ValueError("数值超出范围")
    return value

def color(value):
    if not isinstance(value,str) or not re.fullmatch("#[0-9a-fA-F]{6}",value):
        raise ValueError("颜色必须为六位十六进制值")
    return value

def ports(value):
    if not isinstance(value,dict) or not 1<=len(value)<=8:
        raise ValueError("需要 1–8 个命名端口")
    for label,kind in value.items():
        uid(label)
        if kind not in PORT_KINDS:
            raise ValueError("接口类型无效")
    return dict(value)

def port_layout(value):
    if value not in ("bottom", "top", "right"):
        raise ValueError("端口位置无效")
    return value


def definition(data):
    action=data.get("action")
    if action not in ("echo","invert","count"):
        raise ValueError("只支持回显、布尔取反或计数")
    return {"name":name(data.get("name")),"ports":ports(data.get("ports")),
            "color":color(data.get("color")),"action":action,"model":"custom","category":"自建设备",
            "width":number(data.get("width",134),80,240),"font":number(data.get("font",13),10,20),
            "text_color":color(data["text_color"]) if data.get("text_color") is not None else None,
            "port_layout":port_layout(data.get("port_layout","bottom"))}

def evaluate_graph(board, event_value):
    by_id={node["id"]:node for node in board["nodes"]}
    neighbors={key:[] for key in by_id}
    for wire in rfid_links(board, event_value):
        a,b=wire["a"],wire["b"]
        neighbors[a[0]].append((b[0],wire["kind"]))
        neighbors[b[0]].append((a[0],wire["kind"]))
    output=[]
    for node in board["nodes"]:
        model=node["model"]
        adjacent=neighbors[node["id"]]
        active=len(adjacent)>0
        record={"id":node["id"],"name":node["name"],"state":"已连接" if active else "未连接"}
        behavior,protocol=node.get("behavior"),node.get("protocol")
        if node.get("simulation_only"):
            record["simulation_only"]=True
        if behavior=="power":
            record["energized"]=active
        elif behavior=="pc":
            record["connections"]=len(adjacent)
        elif behavior=="bridge":
            record["serial_connected"]=any(k=="serial" for _,k in adjacent)
            record["socket_connected"]=any(k=="socket" for _,k in adjacent)
        elif behavior=="rfid_reader":
            field=PROTOCOL_PORTS[protocol]
            powered=any(k=="power" and by_id[i]["model"]=="power" for i,k in adjacent)
            serial=any(k=="serial" and by_id[i]["model"] in ("pc","bridge") for i,k in adjacent)
            tags=rfid_tags(node["id"],field,by_id,neighbors)
            record.update(powered=powered,serial=serial,tags=tags if powered and serial else [],
                          protocol=protocol)
        elif behavior=="sensor":
            record["sample"]=number(event_value,0,100) if active else None
        elif behavior=="rfid_tag":
            record["protocol"]=protocol
        elif behavior in ("particle_sensor","smoke_sensor","contact_input","teaching_sensor"):
            joined=any(k=="wsn" and by_id[i].get("behavior")=="gateway"
                       and by_id[i].get("protocol")==protocol for i,k in adjacent)
            if behavior=="particle_sensor":
                record.update(joined=joined, channel=ZIGBEE_PARTICLES[node["device"]],
                              unit="µg/m³", sample=event_value if joined else None)
            elif behavior=="contact_input":
                record.update(joined=joined,contact_closed=bool(number(event_value,0,1)) if joined else None)
            elif behavior=="teaching_sensor":
                _,channel,unit=ZIGBEE_TEACHING_SENSORS[node["device"]]
                sample=event_value if unit=="mm/s" else event_value>=1
                record.update(joined=joined,channel=channel,unit=unit,sample=sample if joined else None)
            else:
                value=number(event_value,0,100) if joined else None
                record.update(joined=joined,channel="smoke_demo_level",unit="教学刻度",
                              sample=value,threshold=25,alarm=value>=25 if joined else None)
        elif behavior=="gateway":
            downstream={i for i,k in adjacent if k=="wsn"
                        and by_id[i].get("behavior") in ("sensor", "particle_sensor", "smoke_sensor",
                                                        "contact_input","teaching_sensor", "analog_input",
                                                        "digital_input", "agriculture_input")
                        and by_id[i].get("protocol")==protocol}
            record.update(connected=active,protocol=protocol,simulation_only=True,
                          sensor_count=len(downstream))
        elif behavior in ("relay","actuator"):
            record["on"]=active and bool(event_value)
        elif node.get("device") and component(node["device"]):
            record.update(evaluate_component(node, adjacent, by_id, neighbors, event_value))
        elif model=="custom" and active:
            record["event"]=node["action"]
            record["value"]={"echo":event_value,"invert":not bool(event_value),"count":len(adjacent)}[node["action"]]
        output.append(record)
    return output

def project(data, available):
    title=name(data.get("title"))
    boards=data.get("boards")
    if not isinstance(boards,list) or not 1<=len(boards)<=16:
        raise ValueError("需要 1–16 个桌面")
    clean=[]
    ids=set()
    for board in boards:
        ident=uid(board["id"])
        if ident in ids:
            raise ValueError("桌面标识重复")
        ids.add(ident)
        width=number(board["width"],480,3000)
        height=number(board["height"],300,2200)
        nodes=[]
        index={}
        if not isinstance(board["nodes"],list) or not isinstance(board["links"],list):
            raise ValueError("拓扑结构无效")
        for raw in board["nodes"]:
            key=uid(raw["id"])
            if key in index:
                raise ValueError("设备实例标识重复")
            spec=available.get(raw["device"])
            if not spec or not spec["ports"]:
                raise ValueError("设备尚无可运行母件")
            disabled=raw.get("disabled",[])
            if not isinstance(disabled,list) or any(p not in spec["ports"] for p in disabled):
                raise ValueError("禁用端口无效")
            node={"id":key,"device":spec["id"],"model":spec["model"],"action":spec.get("action"),
                "behavior":spec.get("behavior"),"protocol":spec.get("protocol"),
                "simulation_only":spec.get("simulation_only",False),
                "name":name(raw.get("name")),"x":number(raw["x"],0,width),"y":number(raw["y"],0,height),
                "w":number(raw.get("w",134),80,240),"font":number(raw.get("font",13),10,20),
                "color":color(raw.get("color","#438ec2")),"group":uid(raw["group"]) if raw.get("group") else None,
                "disabled":disabled,"ports":spec["ports"],
                "text_color":color(raw["text_color"]) if raw.get("text_color") is not None else None,
                "port_layout":port_layout(raw.get("port_layout",spec.get("port_layout","bottom")))}
            schema = spec.get("parameters", {})
            supplied = raw.get("parameters", {})
            if not isinstance(supplied, dict) or set(supplied) - schema.keys():
                raise ValueError("设备参数无效")
            if schema:
                node["parameters"] = {
                    field: number(supplied.get(field, rule["default"]), rule["min"], rule["max"])
                    for field, rule in schema.items()
                }
            nodes.append(node)
            index[key]=node
        links=[]
        seen=set()
        for wire in board["links"]:
            if any(not isinstance(wire.get(k),list) or len(wire[k])!=2 for k in ("a","b")):
                raise ValueError("连线端点无效")
            a,b=wire["a"],wire["b"]
            ends=[]
            for key,port in (a,b):
                node=index.get(key)
                if not node or port not in node["ports"] or port in node["disabled"]:
                    raise ValueError("端口不存在或已禁用")
                ends.append(node["ports"][port])
            pair=tuple(sorted((tuple(a),tuple(b))))
            if a[0]==b[0] or ends[0]!=ends[1] or pair in seen:
                raise ValueError("端口不兼容或连线重复")
            seen.add(pair)
            links.append({"a":a,"b":b,"kind":ends[0]})
        clean.append({"id":ident,"name":name(board["name"]),"width":width,"height":height,
            "color":color(board["color"]),"nodes":nodes,"links":links})
    return {"title":title,"boards":clean}

def room_list(db, actor):
    query="""SELECT c.id,c.title,p.title AS course FROM classes c JOIN courses p ON p.id=c.course_id
           WHERE (p.teacher_id=? OR ?='admin') AND
             (p.title LIKE '物联网%' OR EXISTS(SELECT 1 FROM iot_tasks t WHERE t.class_id=c.id))
           ORDER BY c.id"""
    return [dict(row) for row in db.execute(query,(actor["id"],actor["role"]))]

def task_board(db, actor):
    owner=actor["id"]
    if actor["role"] in ("admin","teacher"):
        tasks=db.execute("""SELECT t.*,c.title AS class_name FROM iot_tasks t
            JOIN classes c ON c.id=t.class_id JOIN courses p ON p.id=c.course_id
            WHERE (p.teacher_id=? OR ?='admin') ORDER BY t.id DESC""",(owner,actor["role"]))
    else:
        tasks=db.execute("""SELECT t.*,c.title AS class_name FROM iot_tasks t JOIN classes c ON c.id=t.class_id
            JOIN enrollment e ON e.class_id=c.id AND e.student_id=?
            WHERE t.student_id IS NULL OR t.student_id=? ORDER BY t.id DESC""",(owner,owner))
    output=[]
    for raw in tasks:
        row=dict(raw)
        row["resource"]=json.loads(row.pop("resource_json") or "null")
        row["system_name"]=SYSTEMS[row["system"]]
        row["progress"]=[dict(item) for item in db.execute(
            """SELECT p.student_id,u.name,p.progress,p.total,p.updated FROM iot_task_progress p
               JOIN users u ON u.id=p.student_id WHERE p.task_id=?
               AND (? IN ('teacher','admin') OR p.student_id=?)""",
            (row["id"],actor["role"],owner))]
        results=db.execute("""SELECT s.*,u.name AS student_name FROM iot_submissions s JOIN users u ON u.id=s.student_id
            WHERE task_id=? AND (? IN ('teacher','admin') OR student_id=?) ORDER BY s.student_id""",
            (row["id"],actor["role"],owner))
        row["submissions"]=[{**dict(s),"result":json.loads(s["result"])} for s in results]
        output.append(row)
    return output

def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS iot_projects(id TEXT PRIMARY KEY,owner INTEGER NOT NULL,title TEXT NOT NULL,
        revision INTEGER NOT NULL, data TEXT NOT NULL, updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS iot_devices(id TEXT PRIMARY KEY,owner INTEGER NOT NULL,data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS iot_tasks(id TEXT PRIMARY KEY,class_id INTEGER NOT NULL,student_id INTEGER,title TEXT NOT NULL,
        lab TEXT NOT NULL, instructions TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS iot_submissions(task_id TEXT NOT NULL,student_id INTEGER NOT NULL,result TEXT NOT NULL,
        feedback TEXT NOT NULL DEFAULT '', updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(task_id,student_id));
    CREATE TABLE IF NOT EXISTS iot_classroom_resources(
        id TEXT PRIMARY KEY, owner INTEGER NOT NULL, lab TEXT NOT NULL,
        title TEXT NOT NULL, reference TEXT NOT NULL, guide TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS iot_classroom_clients(
        id TEXT PRIMARY KEY, class_id INTEGER NOT NULL REFERENCES classes(id),
        label TEXT NOT NULL, address TEXT NOT NULL, UNIQUE(class_id,address));
    CREATE TABLE IF NOT EXISTS iot_practice_reports(
        id TEXT PRIMARY KEY, owner INTEGER NOT NULL, lab TEXT NOT NULL, attempt TEXT NOT NULL,
        result TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(owner,lab,attempt));
    """)
    if not any(row[1]=="resource_json" for row in db.execute("PRAGMA table_info(iot_tasks)")):
        db.execute("ALTER TABLE iot_tasks ADD COLUMN resource_json TEXT")
    for column, declaration in (("system", "TEXT NOT NULL DEFAULT 'basic'"), ("language", "TEXT")):
        if not any(row[1]==column for row in db.execute("PRAGMA table_info(iot_tasks)")):
            db.execute("ALTER TABLE iot_tasks ADD COLUMN "+column+" "+declaration)
    if not any(row[1]=="grade" for row in db.execute("PRAGMA table_info(iot_submissions)")):
        db.execute("ALTER TABLE iot_submissions ADD COLUMN grade REAL")
    db.execute("""CREATE TABLE IF NOT EXISTS iot_task_progress(
        task_id TEXT NOT NULL,student_id INTEGER NOT NULL,progress INTEGER NOT NULL,total INTEGER NOT NULL,
        updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(task_id,student_id))""")


def seed_demo(db):
    teacher=db.execute("SELECT id FROM users WHERE username='teacher01'").fetchone()
    if not teacher:
        return
    course=db.execute("SELECT id FROM courses WHERE teacher_id=? AND title=?",
                      (teacher["id"],"物联网教学演示课程")).fetchone()
    if not course:
        cursor=db.execute("INSERT INTO courses(title,teacher_id) VALUES(?,?)",
                          ("物联网教学演示课程",teacher["id"]))
        course_id=cursor.lastrowid
    else:
        course_id=course["id"]
    classroom=db.execute("SELECT id FROM classes WHERE course_id=? ORDER BY id",(course_id,)).fetchone()
    if not classroom:
        cursor=db.execute("INSERT INTO classes(course_id,title) VALUES(?,?)",(course_id,"物联网体验班 · 演示"))
        class_id=cursor.lastrowid
        db.executemany("INSERT INTO enrollment(class_id,student_id) VALUES(?,?)",
                      [(class_id,row["id"]) for row in db.execute(
                          "SELECT id FROM users WHERE username IN ('student01','student02')")])
    else:
        class_id=classroom["id"]


    resource={"id":"d300000000000000000000000000001","title":"RFID 门禁教学示例",
              "reference":"125 kHz 教学卡号可以被模拟读写器读取，门禁权限决定是否允许开门。",
              "guide":"先尝试刷卡，再授权。重新刷卡验证放行，最后执行门锁复位。"}
    lab="e01-01"
    with db:
        db.execute("INSERT OR IGNORE INTO iot_classroom_resources VALUES (?,?,?,?,?,?)",
                   (resource["id"],teacher["id"],lab,resource["title"],resource["reference"],resource["guide"]))
        db.execute("""INSERT OR IGNORE INTO iot_tasks
                   (id,class_id,student_id,title,lab,instructions,resource_json) VALUES (?, ?, NULL, ?, ?, ?, ?)""",
                   ("d300000000000000000000000000002",class_id,"RFID 门禁入门 · 体验任务",lab,
                    "按实验指导完成刷卡、授权、复验和复位，然后提交给教师。",json.dumps(resource,ensure_ascii=False)))

    with db:
        demos = [
            ("virtual","e02-03","读卡器拓扑","连接电源、PC 和标签，运行桌面后提交读卡结果。"),
            ("basic","e06-02","温湿度采集","连接无线网关，采样并记录温湿度。"),
            ("development","e06-09","网关连接开发","以 Python 教学接口连接网关并检查通信回读。"),
            ("rfid","e03-03","图书标签读写","寻卡后写入书号，读取并核对内容。"),
        ]
        for system,key,title,guide in demos:
            db.execute("""INSERT OR IGNORE INTO iot_tasks
                (id,class_id,title,lab,instructions,system,language) VALUES(?,?,?,?,?,?,?)""",
                ("demo_iot_"+system,class_id,title+" · 演示任务",key,guide,system,
                "Python" if system=="development" else None))

def registration_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS iot_registration(
        id INTEGER PRIMARY KEY AUTOINCREMENT,username TEXT NOT NULL UNIQUE COLLATE NOCASE,
        name TEXT NOT NULL,role TEXT NOT NULL,class_name TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'pending',created_at TEXT DEFAULT CURRENT_TIMESTAMP,reviewer INTEGER)""")


def register(db, data):
    registration_table(db)
    username=name(data.get("username"),32)
    if not re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{3,31}",username):
        raise ValueError("账号须为字母开头的 4 至 32 位字母、数字或下划线")
    role=data.get("role")
    if role not in ("teacher","student"):
        raise ValueError("请选择教师或学生")
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    if username.lower() in {"review_admin","local_review_admin","review01"} or db.execute(
            "SELECT 1 FROM users WHERE username=? COLLATE NOCASE",(username,)).fetchone():
        raise FileExistsError("账号已被占用")
    db.execute("INSERT INTO iot_registration(username,name,role,class_name) VALUES(?,?,?,?)",
               (username,name(data.get("name"),50),role,name(data.get("class_name"))))
    return {"pending":True}


def pending_requests(db,actor,classes):
    registration_table(db)
    requests=[]
    allowed={c["id"] for c in classes}
    for row in db.execute("SELECT id,username,name,role,class_name FROM iot_registration WHERE state='pending'"):
        request=dict(row)
        if request["role"]=="student":
            rooms=db.execute("""SELECT c.id FROM classes c JOIN courses p ON c.course_id=p.id
                WHERE p.title LIKE '物联网%' AND c.title=?""",(row["class_name"],)).fetchall()
            if len(rooms)==1 and rooms[0]["id"] in allowed:
                request["class_id"]=rooms[0]["id"]
            elif actor["role"]!="admin":
                continue
        elif actor["role"]!="admin":
            continue
        requests.append(request)
    return requests


def review_request(db,actor,teaching,requests,data):
    item=next((r for r in requests if r["id"]==data.get("id")),None)
    if not item:
        raise PermissionError("无权审核此申请，或申请已处理")
    decision=data.get("decision")
    if decision not in ("approved","rejected"):
        raise ValueError("审批操作无效")
    if decision=="approved":
        if item["role"]=="student" and not item.get("class_id"):
            raise ValueError("请先确认班级存在且班名唯一")
        created=teaching.add_user({**item,"password":data.get("password")},item["role"])
        if item["role"]=="student":
            db.execute("INSERT INTO student_creators VALUES(?,?)",(created["id"],actor["id"]))
            db.execute("INSERT INTO enrollment VALUES(?,?)",(item["class_id"],created["id"]))
    db.execute("UPDATE iot_registration SET state=?,reviewer=? WHERE id=?",(decision,actor["id"],item["id"]))
    return {"selected":item.get("class_id")}


def classroom_accounts(db, actor, method, route, data, teaching):
    if actor["role"] not in ("teacher","admin"):
        raise PermissionError("仅教师或管理员可管理物联网班级")
    if method=="POST" and not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    classes=room_list(db,actor)
    allowed={c["id"] for c in classes}
    registration_enabled=teaching.demo and getattr(teaching,"local_registration",False)
    if registration_enabled and method=="POST" and route=="classroom-review":
        return review_request(db,actor,teaching,pending_requests(db,actor,classes),data)
    if method=="GET" and route=="classroom":
        roster=[dict(row) for row in db.execute("""SELECT e.class_id,u.id,u.username,u.name,u.active
                FROM enrollment e JOIN users u ON u.id=e.student_id WHERE u.role='student' AND lower(u.username)<>'review01' ORDER BY u.name,u.username""")
                if row["class_id"] in allowed]
        payload={"applications":pending_requests(db,actor,classes) if registration_enabled else [],
                 "classes":classes,"roster":roster,"eligible":teaching.eligible_students(actor),
                 "demo":teaching.demo}
        if actor["role"]=="admin":
            payload["accounts"]=[dict(row) for row in db.execute(
                "SELECT id,username,name,active,role FROM users WHERE role IN ('teacher','student') AND lower(username)<>'review01' ORDER BY role,username")]
            payload["protected"]=[row["id"] for row in payload["accounts"] if row["username"] in
                                  ("teacher01","student01","student02","review01")]
        return payload
    if method=="POST" and route=="classroom-class":
        operation=data.get("operation")
        if operation in ("create","rename"):
            title=name(data.get("title"))
            if any(c["title"]==title and (operation=="create" or c["id"]!=data.get("class_id")) for c in classes):
                raise FileExistsError("班级名称已存在，请更换名称")
        if operation=="create":
            course=db.execute("SELECT id FROM courses WHERE teacher_id=? AND title=?",
                              (actor["id"],"物联网教学课程")).fetchone()
            course_id=course["id"] if course else db.execute(
                "INSERT INTO courses(title,teacher_id) VALUES(?,?)",("物联网教学课程",actor["id"])).lastrowid
            cursor=db.execute("INSERT INTO classes(course_id,title) VALUES(?,?)",(course_id,name(data.get("title"))))
            return {"id":cursor.lastrowid}
        cid=data.get("class_id")
        if type(cid) is not int or cid not in {c["id"] for c in classes}:
            raise PermissionError("无权管理该班级")
        if not any(c["id"]==cid and c["course"].startswith("物联网") for c in classes):
            raise PermissionError("共享历史班级请在所属课程管理，物联网任务与记录可以继续查看")
        if operation=="rename":
            db.execute("UPDATE classes SET title=? WHERE id=?",(name(data.get("title")),cid))
        elif operation=="delete":
            if db.execute("SELECT 1 FROM enrollment WHERE class_id=?",(cid,)).fetchone() or db.execute(
                    "SELECT 1 FROM iot_tasks WHERE class_id=?",(cid,)).fetchone() or db.execute(
                    "SELECT 1 FROM assignments WHERE class_id=?",(cid,)).fetchone():
                raise FileExistsError("该班级有学生或教学任务，请保留教学记录")
            if db.execute("SELECT 1 FROM iot_classroom_clients WHERE class_id=?",(cid,)).fetchone():
                raise FileExistsError("该班级已关联学生终端，请先解除关联")
            db.execute("DELETE FROM classes WHERE id=?",(cid,))
        else:
            raise ValueError("无效的班级管理操作")
        return {"ok":True}
    if method!="POST" or route!="classroom-student":
        raise LookupError("接口不存在")
    class_id=data.get("class_id")
    if type(class_id) is not int or not any(c["id"]==class_id and c["course"].startswith("物联网") for c in classes):
        raise PermissionError("无权管理该班级")
    operation=data.get("operation")
    if operation=="create":
        student=teaching.add_user(data,"student")
        db.execute("INSERT INTO student_creators VALUES(?,?)",(student["id"],actor["id"]))
        db.execute("INSERT INTO enrollment VALUES(?,?)",(class_id,student["id"]))
        return dict(student)
    if operation=="enroll":
        student=next((s for s in teaching.eligible_students(actor) if s["username"]==data.get("username")),None)
        if not student:
            raise PermissionError("请选择有权管理的启用学生")
        if db.execute("SELECT 1 FROM enrollment WHERE class_id=? AND student_id=?",
                      (class_id,student["id"])).fetchone():
            raise FileExistsError("学生已经在本班")
        db.execute("INSERT INTO enrollment VALUES(?,?)",(class_id,student["id"]))
        return {"id":student["id"]}
    student_id=data.get("student_id")
    if type(student_id) is not int:
        raise ValueError("请选择学生")
    member=db.execute("""SELECT u.id FROM users u JOIN enrollment e ON e.student_id=u.id
        WHERE u.id=? AND e.class_id=? AND u.role='student' AND lower(u.username)<>'review01'""",
        (student_id,class_id)).fetchone()
    if not member:
        raise PermissionError("该学生不在此班级")
    if operation=="remove":
        return teaching.update_classroom("unenroll",actor,data)
    if operation=="rename":
        if db.execute("""SELECT 1 FROM enrollment e JOIN classes c ON c.id=e.class_id
             JOIN courses p ON p.id=c.course_id WHERE e.student_id=? AND p.teacher_id<>?""",
             (student_id,actor["id"])).fetchone() and actor["role"]!="admin":
            raise PermissionError("该账号属多个教师的班级，请由管理员修改姓名")
        db.execute("UPDATE users SET name=? WHERE id=?",(name(data.get("name"),50),student_id))
        return {"ok":True}
    raise ValueError("无效的学生管理操作")

def owned_devices(db, owner):
    return {row["id"]:{"id":row["id"],**json.loads(row["data"])}
            for row in db.execute("SELECT id,data FROM iot_devices WHERE owner=?",(owner,))}


def practice_report(row):
    lab=row["lab"]
    return {"id":row["id"],"lab":lab,"title":LABS[lab],"created":row["created"],
            "result":json.loads(row["result"])}


def classroom_records(db, actor, method, route, data):
    if actor["role"] not in ("teacher","admin"):
        raise PermissionError("仅教师或管理员可以管理实验资源和学生终端")
    owner=actor["id"]
    if route=="resources":
        if method=="GET":
            return [dict(row) for row in db.execute(
                "SELECT id,lab,title,reference,guide FROM iot_classroom_resources WHERE owner=? ORDER BY title,id",
                (owner,))]
        key=uid(data["id"]) if data.get("id") else uuid4().hex
        if data.get("id") and not db.execute(
                "SELECT 1 FROM iot_classroom_resources WHERE id=? AND owner=?",(key,owner)).fetchone():
            raise LookupError("实验资源不存在")
        if data.get("remove") is True:
            if not data.get("id"):
                raise ValueError("请选择实验资源")
            db.execute("DELETE FROM iot_classroom_resources WHERE id=? AND owner=?",(key,owner))
            return {"removed":True}
        lab=data.get("lab")
        if lab not in PROGRAMS:
            raise ValueError("请选择可执行的实验")
        title=name(data.get("title"))
        reference=name(data.get("reference"),2000)
        guide=name(data.get("guide"),4000)
        db.execute("""INSERT INTO iot_classroom_resources(id,owner,lab,title,reference,guide) VALUES (?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET lab=excluded.lab,title=excluded.title,
            reference=excluded.reference,guide=excluded.guide""",(key,owner,lab,title,reference,guide))
        return {"id":key}

    allowed={row["id"] for row in room_list(db,actor)}
    if actor["role"]=="admin":
        allowed={row["id"] for row in db.execute("SELECT id FROM classes")}
    if method=="GET":
        return [dict(row) for row in db.execute("""SELECT t.id,t.class_id,t.label,t.address,c.title AS class_name
            FROM iot_classroom_clients t JOIN classes c ON c.id=t.class_id ORDER BY c.title,t.label,t.id""")
                if row["class_id"] in allowed]
    class_id=data.get("class_id")
    if type(class_id) is not int or class_id not in allowed:
        raise PermissionError("无权管理此班级的学生终端")
    key=uid(data["id"]) if data.get("id") else uuid4().hex
    if data.get("id") and not db.execute(
            "SELECT 1 FROM iot_classroom_clients WHERE id=? AND class_id=?",(key,class_id)).fetchone():
        raise LookupError("当前班级的终端不存在")
    if data.get("remove") is True:
        if not data.get("id"):
            raise ValueError("请选择学生终端")
        db.execute("DELETE FROM iot_classroom_clients WHERE id=? AND class_id=?",(key,class_id))
        return {"removed":True}
    raw=data.get("address")
    if not isinstance(raw,str) or "%" in raw or len(raw)>48:
        raise ValueError("请输入有效的 IPv4 或 IPv6 地址")
    try:
        address=str(ip_address(raw.strip()))
    except ValueError:
        raise ValueError("请输入有效的 IPv4 或 IPv6 地址") from None
    if db.execute("SELECT 1 FROM iot_classroom_clients WHERE class_id=? AND address=? AND id<>?",
                  (class_id,address,key)).fetchone():
        raise FileExistsError("此班级已登记该地址")
    db.execute("""INSERT INTO iot_classroom_clients(id,class_id,label,address) VALUES (?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET label=excluded.label,address=excluded.address""",
        (key,class_id,name(data.get("label")),address))
    return {"id":key}


def handler(db, actor, method, route, data):
    if route == "business":
        from iot_business import handle
        return handle(db, actor, method, data)
    if route == "rfid-bench":
        from rfid_bench import bench
        return bench(db, actor, method, data)
    if route in ("resources","classroom-clients"):
        return classroom_records(db,actor,method,route,data)
    owner=actor["id"]
    custom=owned_devices(db,owner)
    available={**DEVICES,**custom}
    if method=="GET":
        if route=="my-learning":
            if actor["role"] in ("teacher","admin"):
                rooms=room_list(db,actor)
            else:
                rooms=[dict(r) for r in db.execute("""SELECT c.id,c.title,p.title AS course FROM classes c
                    JOIN courses p ON p.id=c.course_id JOIN enrollment e ON e.class_id=c.id
                    WHERE e.student_id=? AND p.title LIKE '物联网%'""",(owner,))]
            return {"classes":rooms,"tasks":task_board(db,actor)}
        if route=="catalog":
            return {"devices":list(available.values()),"groups":CATALOG["experiments"],
                "labs":[{"id":key,"title":value,"steps":[{"op":s,
                "action":REJECTION_ACTIONS[s.split()[1]] if s.startswith("reject ") else s,
                "guide":GUIDES.get(s,"用错误输入验证教学设备拒绝该请求。")}
                for s in PROGRAMS.get(key,())],
                "optional":[{"op":op,"guide":guide} for op,guide in OPTIONAL_OPERATIONS.get(key,{}).items()],
                "protocol":PROTOCOLS[key[:3]],**lesson_metadata(key,value,PROTOCOLS[key[:3]])} for key,value in LABS.items()],
                "systems":SYSTEMS,"languages":LANGUAGES,"python_cases":python_cases(),
                "portKinds":PORT_KINDS}
        if route=="projects":
            return [{"id":row["id"],"revision":row["revision"],"updated":row["updated"],**json.loads(row["data"])}
                for row in db.execute("SELECT * FROM iot_projects WHERE owner=? ORDER BY updated DESC,id",(owner,))]
        if route=="classes":
            if actor["role"] not in ("teacher","admin"):
                raise PermissionError("仅任课教师可查看班级名单")
            return [{**c,"students":[dict(r) for r in db.execute("""SELECT u.id,u.name FROM enrollment e
                JOIN users u ON u.id=e.student_id WHERE e.class_id=? AND u.active=1 AND u.role='student' AND lower(u.username)<>'review01' ORDER BY u.name""",(c["id"],))]}
                for c in room_list(db,actor)]
        if route=="tasks":
            return task_board(db,actor)
        if route=="practice-reports":
            rows=db.execute("""SELECT id,lab,created FROM iot_practice_reports
                WHERE owner=? ORDER BY created DESC,rowid DESC LIMIT 200""",(owner,))
            return [{**dict(row),"title":LABS[row["lab"]]} for row in rows]
        if route.startswith("practice-reports/"):
            report_id=uid(route.removeprefix("practice-reports/"))
            row=db.execute("SELECT * FROM iot_practice_reports WHERE id=? AND owner=?",(report_id,owner)).fetchone()
            if row is None:
                raise LookupError("练习报告不存在")
            return practice_report(row)
        raise LookupError("接口不存在")
    if actor["role"]=="reviewer" and route not in ("run","topology-run"):
        raise PermissionError("观察账号不可写入教学数据")
    if route=="run":
        outcome=replay(data.get("lab"),data.get("actions",[]))
        if data.get("task_id") and actor["role"]=="student":
            task=next((t for t in task_board(db,actor) if t["id"]==data["task_id"]),None)
            if not task or task["lab"]!=data.get("lab") or task["system"]=="virtual":
                raise PermissionError("任务与当前实验不匹配")
            db.execute("""INSERT INTO iot_task_progress(task_id,student_id,progress,total) VALUES(?,?,?,?)
                ON CONFLICT(task_id,student_id) DO UPDATE SET progress=excluded.progress,total=excluded.total,
                updated=CURRENT_TIMESTAMP""",(task["id"],owner,outcome["progress"],outcome["total"]))
        return outcome
    if route=="save-practice":
        lab,actions=data.get("lab"),data.get("actions",[])
        outcome=replay(lab,actions)
        if not outcome["complete"]:
            raise ValueError("完成实验步骤后才能保存练习报告")
        result=json.dumps(outcome,ensure_ascii=False,separators=(",",":"))
        attempt=sha256(result.encode()).hexdigest()
        db.execute("""INSERT INTO iot_practice_reports(id,owner,lab,attempt,result) VALUES (?,?,?,?,?)
            ON CONFLICT(owner,lab,attempt) DO NOTHING""",(uuid4().hex,owner,lab,attempt,result))
        return practice_report(db.execute("SELECT * FROM iot_practice_reports WHERE owner=? AND lab=? AND attempt=?",
                                          (owner,lab,attempt)).fetchone())
    if route=="topology-run":
        graph=project(data["project"],available)
        board=next((b for b in graph["boards"] if b["id"]==data.get("board")),None)
        if board is None:
            raise ValueError("桌面不存在")
        result = {"devices":evaluate_graph(board,number(data.get("value",1),0,100))}
        if data.get("return_project") is True:
            result["project"] = graph
        return result
    if route=="device":
        spec=definition(data)
        key="custom-"+uuid4().hex
        db.execute("INSERT INTO iot_devices VALUES (?,?,?)",(key,owner,json.dumps(spec,ensure_ascii=False)))
        return {"id":key,**spec}
    if route=="project":
        graph=project(data,available)
        key=uid(data["id"]) if data.get("id") else uuid4().hex
        row=db.execute("SELECT owner,revision FROM iot_projects WHERE id=?",(key,)).fetchone()
        if row and row["owner"]!=owner:
            raise LookupError("工程不存在")
        if row and row["revision"]!=data.get("revision"):
            raise FileExistsError("工程已更新，请重开后再修改")
        if not row and data.get("id"):
            raise LookupError("工程不存在")
        revision=1 if not row else row["revision"]+1
        db.execute("""INSERT INTO iot_projects(id,owner,title,revision,data) VALUES (?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET title=excluded.title, data=excluded.data,
            revision=excluded.revision,updated=CURRENT_TIMESTAMP""",
            (key,owner,graph["title"],revision,json.dumps(graph,ensure_ascii=False)))
        return {"id":key,"revision":revision,**graph}
    if route in ("publish","remove-task","feedback"):
        if actor["role"] not in ("teacher","admin"):
            raise PermissionError("教师或管理员才可操作")
        classes={c["id"] for c in room_list(db,actor)}
        tasks={t["id"]:t for t in task_board(db,actor)}
        if route=="publish":
            cid=data.get("class_id")
            lab=data.get("lab")
            student=data.get("student_id") or None
            system=data.get("system",tasks.get(data.get("id"),{}).get("system","basic"))
            language=data.get("language") if system=="development" else None
            if not supports(system,str(lab)) or (system=="development" and language not in LANGUAGES):
                raise ValueError("请选择对应教学系统、实验及开发语言")
            if type(cid) is not int or cid not in classes or lab not in PROGRAMS:
                raise ValueError("请选择本人管理的班级和可运行实验")
            if student and (type(student) is not int or not db.execute("SELECT 1 FROM enrollment e JOIN users u ON u.id=e.student_id WHERE e.class_id=? AND e.student_id=? AND u.role='student' AND u.active=1 AND lower(u.username)<>'review01'" ,(cid,student)).fetchone()):
                raise ValueError("该学生不属于此班")
            key=uid(data["id"]) if data.get("id") else uuid4().hex
            if data.get("id") and key not in tasks:
                raise LookupError("任务不存在")
            if key in tasks and tasks[key]["submissions"]:
                raise FileExistsError("已有学生提交，只能填写反馈")
            if key in tasks and tasks[key]["progress"]:
                raise FileExistsError("学生已经开始实验，请新建任务并保留当前进度")
            resource=tasks.get(key,{}).get("resource") if "resource_id" not in data else None
            resource_id=data.get("resource_id")
            if resource_id:
                record=db.execute("""SELECT id,title,reference,guide FROM iot_classroom_resources
                                     WHERE id=? AND owner=? AND lab=?""",(uid(resource_id),owner,lab)).fetchone()
                if record:
                    resource=dict(record)
                elif key in tasks and tasks[key]["lab"]==lab and (tasks[key].get("resource") or {}).get("id")==resource_id:
                    resource=tasks[key]["resource"]
                else:
                    raise ValueError("请选择当前实验的本人资源")
            if key in tasks and tasks[key]["lab"]!=lab and not resource_id:
                resource=None
            db.execute("""INSERT INTO iot_tasks(id,class_id,student_id,title,lab,instructions,resource_json,system,language)
                VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE
                SET class_id=excluded.class_id,student_id=excluded.student_id,title=excluded.title,
                lab=excluded.lab,instructions=excluded.instructions,resource_json=excluded.resource_json,
                system=excluded.system,language=excluded.language""",
                (key,cid,student,name(data.get("title")),lab,name(data.get("instructions"),600),
                 json.dumps(resource,ensure_ascii=False) if resource else None,system,language))
            return {"id":key}
        key=uid(data.get("id"))
        if key not in tasks:
            raise LookupError("任务不存在")
        if route=="remove-task":
            if tasks[key]["submissions"] or tasks[key]["progress"]:
                raise FileExistsError("该任务已有进度或提交，须保留教学记录")
            db.execute("DELETE FROM iot_tasks WHERE id=?",(key,))
        else:
            grade=data.get("grade")
            if grade is not None:
                grade=number(grade,0,100)
            changed=db.execute("UPDATE iot_submissions SET feedback=?,grade=? WHERE task_id=? AND student_id=?",
                (name(data.get("feedback"),600),grade,key,data.get("student_id"))).rowcount
            if changed!=1:
                raise LookupError("提交不存在")
        return {"ok":True}
    if route=="submit":
        if actor["role"]!="student":
            raise PermissionError("仅学生账号可提交")
        task=next((t for t in task_board(db,actor) if t["id"]==data.get("id")),None)
        if not task:
            raise LookupError("任务不存在")
        if task["system"]=="virtual":
            graph=project(data.get("project"),available)
            board=next((b for b in graph["boards"] if b["id"]==data.get("board")),None)
            if board is None:
                raise ValueError("请选择实际操作的拓扑桌面")
            devices=evaluate_graph(board,number(data.get("value",1),0,100))
            protocol=PROTOCOLS[task["lab"][:3]]
            if protocol=="WSN":
                sensors={n["id"] for n in board["nodes"] if n.get("device")=="d07-04"}
                gateways={n["id"] for n in board["nodes"] if n.get("device")=="d07-34"}
                verified=any(r["id"] in sensors and r.get("sample") is not None for r in devices) and any(
                    {wire["a"][0],wire["b"][0]} & sensors and {wire["a"][0],wire["b"][0]} & gateways
                    for wire in board["links"])
            else:
                target=DEVICES[{"e02-03":"d02-01","e03-03":"d04-01"}[task["lab"]]]["protocol"]
                verified=any(item.get("protocol")==target and item.get("powered") and item.get("serial")
                             and item.get("tags") for item in devices)
            if not verified:
                raise ValueError("拓扑未通过验证，请连接匹配协议的电源、PC、读写器和标签，或网关与传感器")
            result={"complete":True,"progress":1,"total":1,"protocol":protocol,
                    "events":[{"operation":"topology-run","ok":True,"result":devices}],
                    "project":graph,"board":board["id"]}
        else:
            result=replay(task["lab"],data.get("actions"))
        result["report"]=name(data["report"],4000) if data.get("report") else ""
        if task["system"]!="virtual":
            result["inputs"]=[{key:action.get(key) for key in ("op","value","block","serial") if key in action}
                              for action in data.get("actions",[])]
        result["system"]=task["system"]
        result["language"]=task["language"]
        if not result["complete"]:
            raise ValueError("服务端复核：仍有步骤未完成")
        if task["submissions"]:
            raise FileExistsError("已提交过本任务，请在我的课程与成绩查看原报告")
        db.execute("""INSERT INTO iot_submissions(task_id,student_id,result) VALUES (?,?,?)
            ON CONFLICT(task_id,student_id) DO NOTHING""",
            (task["id"],owner,json.dumps(result,ensure_ascii=False)))
        return {"ok":True}
    raise LookupError("接口不存在")

