"""Unified teaching administration. All mutations share the portal transaction."""
import base64
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import assistant_service
import iot_service
from teaching import Problem, require, one, result, now, string, integer
from start_platform import project_path

MAJORS = ("物联网", "药物制剂", "宠物医学")
RIGHTS = {"iot":"物联网", "pharma":"药物制剂", "hospital":"宠物医学", "studio":"智能体工作室",
          "classes":"班级管理", "tasks":"任务管理", "edit":"教学数据写入"}
CATEGORIES = ("实验指导书", "演示视频", "教学课件", "实验源码", "设备模型", "拓扑模板", "开发案例", "客户端")
SCHEMA = """
CREATE TABLE IF NOT EXISTS admin_class(
 class_id INTEGER PRIMARY KEY REFERENCES classes(id) ON DELETE CASCADE,
 major TEXT NOT NULL, grade TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS admin_policy(
 user_id INTEGER PRIMARY KEY REFERENCES users(id), restrictions TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS admin_material(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, major TEXT NOT NULL, course TEXT NOT NULL,
 lab TEXT NOT NULL, category TEXT NOT NULL, content TEXT NOT NULL, published INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS admin_attachment(
 material_id TEXT PRIMARY KEY REFERENCES admin_material(id) ON DELETE CASCADE,
 suffix TEXT NOT NULL, body BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS admin_contact(
 terminal TEXT PRIMARY KEY, student INTEGER NOT NULL, address TEXT NOT NULL, seen INTEGER NOT NULL);
"""

def settings(db, key, fallback=""):
    row = one(db,"SELECT value FROM system_settings WHERE key=?", (key,))
    return row["value"] if row else fallback

def restrictions(db, actor):
    if not actor or actor["role"] == "admin":
        return []
    row = one(db,"SELECT restrictions FROM admin_policy WHERE user_id=?", (actor["id"],))
    return json.loads(row["restrictions"]) if row else []

def classes(db):
    return result(db, """SELECT c.id,c.title AS class_name,p.id AS course_id,p.title AS course_name,
        u.id AS teacher_id,u.name AS teacher_name,coalesce(m.grade,'') AS grade,
        coalesce(m.major,CASE WHEN p.title LIKE '物联网%' THEN '物联网'
        WHEN p.title LIKE '%制药%' OR p.title LIKE '%药物%' THEN '药物制剂'
        WHEN p.title LIKE '%医院%' OR p.title LIKE '%宠物%' THEN '宠物医学' ELSE '待归类' END) AS major,
        (SELECT COUNT(*) FROM enrollment WHERE class_id=c.id) AS students,
        (SELECT COUNT(*) FROM assignments WHERE class_id=c.id)+
        (SELECT COUNT(*) FROM iot_tasks WHERE class_id=c.id) AS tasks
        FROM classes c JOIN courses p ON p.id=c.course_id JOIN users u ON u.id=p.teacher_id
        LEFT JOIN admin_class m ON m.class_id=c.id ORDER BY c.id DESC""")

def directory(teaching):
    db = teaching.db
    users = result(db, """SELECT u.id,u.name,u.username,u.role,u.active,
        EXISTS(SELECT 1 FROM sessions s WHERE s.user_id=u.id AND s.expires>?) AS online
        FROM users u ORDER BY u.id DESC""",(now(),))
    for row in users:
        row["protected"] = teaching.protected(row)
        if teaching.demo_reviewer(row):
            row["role"] = "reviewer"
        row["locked"] = restrictions(db,row)
        row["classes"] = [r[0] for r in db.execute("""SELECT class_id FROM enrollment WHERE student_id=?
            UNION SELECT c.id FROM classes c JOIN courses p ON p.id=c.course_id WHERE p.teacher_id=?""",
            (row["id"],row["id"]))]
        row["class_count"] = len(row["classes"])
    return users

def manage_class(teaching, actor, data):
    db = teaching.db
    major = string(data,"major")
    require(major in MAJORS,"请选择专业")
    grade = string(data,"grade",30)
    title = string(data,"class_name")
    course = string(data,"course")
    teacher = integer(data,"teacher_id")
    require(one(db,"SELECT 1 FROM users WHERE id=? AND active=1 AND role='teacher'",(teacher,)),"请选择有效教师")
    if not course.startswith(major):
        course = major + " · " + course
    cid = integer(data,"class_id") if data.get("class_id") else None
    if cid:
        teaching.class_scope(actor,cid)
        if major != '物联网':
            require(not one(db,"SELECT 1 FROM iot_tasks WHERE class_id=?",(cid,)), "此班级已有物联网任务，不能更换专业")
    existing = one(db,"SELECT id FROM courses WHERE title=? AND teacher_id=?",(course,teacher))
    pid = existing["id"] if existing else teaching.course_and_class("courses",actor,{"title":course,"teacher_id":teacher})["id"]
    require(not one(db,"SELECT 1 FROM classes WHERE title=? AND course_id=? AND id<>?",(title,pid,cid or 0)),"课程下已有同名班级",409)
    if cid:
        db.execute("UPDATE classes SET title=?,course_id=? WHERE id=?",(title,pid,cid))
    else:
        cid = teaching.course_and_class("classes",actor,{"title":title,"course_id":pid})["id"]
    db.execute("INSERT OR REPLACE INTO admin_class VALUES(?,?,?)",(cid,major,grade))
    teaching.audit(actor,"保存班级及任课教师",str(cid),major+" / 教师 "+str(teacher))
    return {"id":cid}

FILE_TYPES = {".webm":"video/webm", ".mp4":"video/mp4", ".glb":"model/gltf-binary",
              ".pdf":"application/pdf", ".json":"text/plain; charset=utf-8",
              ".txt":"text/plain; charset=utf-8", ".md":"text/plain; charset=utf-8"}
MAX_FILE = 32 * 1024 * 1024
MAJOR_RIGHT = dict(zip(MAJORS, ("iot","pharma","hospital")))

def save_attachment(teaching, actor, data):
    require(actor and actor["role"]=="admin","需要管理员权限",403)
    suffix = string(data,"suffix",8)
    require(suffix in FILE_TYPES, "请使用支持的教学文件类型")
    encoded = data.get("file")
    require(isinstance(encoded,str), "请选择教学文件")
    try:
        body = base64.b64decode(encoded, validate=True)
        require(0 < len(body) <= MAX_FILE, "单个文件须为 1 字节至 32 MiB")
        if suffix == ".glb":
            require(body[:8] == b"glTF\x02\x00\x00\x00" and int.from_bytes(body[8:12],"little")==len(body)
                    and body[16:20]==b"JSON", "请上传完整的 GLB 2.0 模型")
            doc = json.loads(body[20:20+int.from_bytes(body[12:16],"little")])
            require(isinstance(doc,dict) and '"uri":' not in json.dumps(doc, separators=(",",":")),
                    "模型须内嵌几何数据及贴图")
        elif suffix == ".pdf":
            require(body.startswith(b"%PDF-") and b"%%EOF" in body[-1024:], "请核对 PDF 文件")
        elif suffix == ".webm":
            require(body.startswith(bytes.fromhex("1a45dfa3")) and b"webm" in body[:128], "请核对 WebM 文件")
        elif suffix == ".mp4":
            require(body[4:8]==b"ftyp", "请核对 MP4 文件")
        else:
            text = body.decode("utf-8-sig")
            require(chr(0) not in text, "请上传 UTF-8 文本")
            if suffix == ".json":
                json.loads(text)
    except (ValueError,RecursionError):
        raise Problem(400,"文件内容或编码无效")
    db = teaching.db
    if teaching.demo:
        used=one(db,"SELECT coalesce(sum(length(body)),0) FROM admin_attachment")[0]
        require(used+len(body)<=128*1024*1024,"演示附件已达 128 MiB 配额",409)
    key = "/portal/material/" + secrets.token_hex(16) + suffix
    major = string(data,"major")
    category = string(data,"category")
    require(major in MAJORS and category in CATEGORIES, "专业或分类无效")
    db.execute("INSERT INTO admin_material VALUES(?,?,?,?,?,?,?,?)",
               (key,string(data,"title",180),major,string(data,"course"),string(data,"lab",180),
                category,"",integer(data,"published",0,1)))
    db.execute("INSERT INTO admin_attachment VALUES(?,?,?)",(key,suffix,body))
    teaching.audit(actor,"上传教学附件",key,category)
    return {"id":key}

def read_attachment(teaching, actor, path, header):
    require(actor, "请先登录",401)
    row=one(teaching.db,"""SELECT major,published,suffix,length(body) AS size
        FROM admin_material JOIN admin_attachment ON material_id=id WHERE id=?""",(path,))
    require(row,"附件不存在",404)
    require(actor["role"]=="admin" or row["published"] and
            MAJOR_RIGHT[row["major"]] not in restrictions(teaching.db,actor),"无权查看该资源",403)
    size=row["size"]
    start,end=0,size-1
    if header:
        match=re.fullmatch(r"bytes=([0-9]{1,12})-([0-9]{0,12})",header)
        require(match,"文件范围无效",416)
        start=int(match[1])
        end=min(end,int(match[2])) if match[2] else end
        require(start<=end,"文件范围无效",416)
    part=one(teaching.db,"SELECT substr(body,?,?) FROM admin_attachment WHERE material_id=?",
             (start+1,end-start+1,path))[0]
    return FILE_TYPES[row["suffix"]],part,f"bytes {start}-{end}/{size}"

def library(teaching):
    from training import COURSE_VIDEOS
    rows = {}
    def asset(url,title,major,course,lab,category,path):
        rows[url] = dict(id=url,title=title,major=major,course=course,lab=lab,category=category,
                         content="",published=1,available=path.is_file(),url=url)
    for key,title in iot_service.LABS.items():
        asset("/portal/basic-video/"+key+".webm",title,"物联网","基础实验",key,"演示视频",
              teaching.material_dir.parent/"物联网基础实验"/(key+".webm"))
    for item in teaching.code_files:
        url = item["url"]
        path = teaching.sources[url.split("/")[-1]]
        category = {".apk":"客户端",".md":"实验指导书",".mp4":"演示视频",".webm":"演示视频",
                    ".json":"拓扑模板"}.get(path.suffix,"实验源码")
        asset(url,item["name"],"物联网",item["language"],item["name"],category,path)
    for key,path in COURSE_VIDEOS.items():
        if path.suffix in (".mp4",".webm"):
            asset("/pharma/"+key,path.stem,"药物制剂","生产技术",key.split(".")[0],"演示视频",path)
    for key,item in teaching.manifest["device_models"].items():
        url=item["file"]
        if url.startswith("/assets/") and url.endswith(".glb"):
            asset(url,teaching.manifest["device_names"].get(key,key),"宠物医学","设备认知",key,
                  "设备模型",Path(__file__).resolve().parent.parent/"宠物医院漫游虚拟仿真/web"/url[1:])
    for row in teaching.db.execute("""SELECT m.* FROM admin_material m
            JOIN admin_attachment a ON a.material_id=m.id"""):
        rows[row["id"]]={**dict(row),"url":row["id"],"available":True}
    for row in teaching.db.execute("SELECT * FROM admin_material"):
        if row["id"] in rows:
            rows[row["id"]].update(dict(row))
        elif not row["id"].startswith("/"):
            rows[row["id"]]={**dict(row),"available":True}
    return list(rows.values())

def pharma_reports(teaching):
    import training
    path=project_path(teaching.pharma_db)
    if not path.exists():
        return []
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='pharma_runs'").fetchone():
            return []
        users={str(u["id"]):u["name"] for u in teaching.db.execute("SELECT id,name FROM users")}
        reports=[]
        for row in db.execute("""SELECT owner,id,module,mode,started,saved,steps,events,scenario
                                FROM pharma_runs ORDER BY started DESC"""):
            record=training.snapshot(row[1:])
            reports.append(dict(student=users.get(row[0],"历史账号"),title=record["moduleName"],
                mode="独立考核" if record["mode"]=="assessment" else "练习",
                finished=record["saved"],score=record["score"],progress=record["progress"],
                total=record["total"],evaluation=record["evaluation"]))
        return reports

def hospital_dashboard(teaching, actor):
    path=teaching.hospital_db
    if teaching.demo or not path.is_file():
        return teaching.teacher_dashboard(actor)
    with closing(sqlite3.connect(project_path(path).as_uri()+"?mode=ro",uri=True)) as db:
        db.row_factory=sqlite3.Row
        return teaching.teacher_dashboard(actor,db)

def overview(teaching, actor):
    db=teaching.db
    people=directory(teaching)
    activities=hospital_dashboard(teaching,actor)["assignments"]
    tasks=[dict(title=a["title"],class_name=a["class_name"],roster=a["roster"],completed=a["completed"],
                published=a["published"],major="宠物医学") for a in activities]
    for row in db.execute("""SELECT t.title,c.title AS class_name,count(e.student_id) AS roster,
            count(s.student_id) AS completed FROM iot_tasks t JOIN classes c ON t.class_id=c.id
            LEFT JOIN enrollment e ON e.class_id=c.id AND (t.student_id IS NULL OR e.student_id=t.student_id)
            LEFT JOIN iot_submissions s ON s.task_id=t.id AND s.student_id=e.student_id GROUP BY t.id"""):
        tasks.append(dict(row,major="物联网",published=1))
    reports=pharma_reports(teaching)
    lib=library(teaching)
    summary=[]
    for major in MAJORS:
        assigned=[r for r in tasks if r["major"]==major and r["published"]]
        if major=="药物制剂":
            total=len(reports)
            done=sum(bool(r["finished"]) for r in reports)
        else:
            total=sum(r["roster"] for r in assigned)
            done=sum(r["completed"] for r in assigned)
        summary.append(dict(major=major,total=total,done=done))
    return dict(demo=teaching.demo, teachers=sum(r["role"]=="teacher" for r in people),
        students=sum(r["role"]=="student" for r in people), classes=len(classes(db)), tasks=len(tasks),
        resources=sum(r["published"] and r["available"] for r in lib),
        missing=sum(not r["available"] for r in lib), sessions=sum(r["online"] for r in people),
        pending=one(db,"SELECT count(*) FROM iot_submissions WHERE grade IS NULL")[0],
        registrations=one(db,"SELECT count(*) FROM iot_registration WHERE state='pending'")[0],
        summary=summary, time=now(), platform=settings(db,"platform_name","虚拟仿真实训平台"))

def handle(teaching, actor, method, route, data):
    db=teaching.db
    if route=="materials" and method=="GET":
        denied=restrictions(db,actor)
        return [row for row in library(teaching) if row["available"] and row["published"]
                and MAJOR_RIGHT[row["major"]] not in denied]
    require(actor["role"]=="admin","需要管理员权限",403)
    if method=="GET":
        if route=="admin-overview":
            return overview(teaching,actor)
        if route=="admin-users":
            return directory(teaching)
        if route=="admin-classes":
            return classes(db)
        if route=="admin-resources":
            return library(teaching)
        if route=="admin-reports":
            return {"pharma":pharma_reports(teaching), "hospital":hospital_dashboard(teaching,actor),
                    "practice":result(db,"""SELECT r.lab,r.created,u.name,r.result FROM iot_practice_reports r
                    JOIN users u ON u.id=r.owner ORDER BY r.created DESC""")}
        if route=="admin-logs":
            return result(db,"""SELECT a.id,a.action,a.target,a.detail,a.recorded,u.username,u.name
                FROM admin_audit a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 500""")
        if route=="admin-terminals":
            return result(db,"""SELECT t.*, c.title AS class_name,h.seen,u.name AS student,
                coalesce(h.seen BETWEEN ? AND ?,0) AS online FROM iot_classroom_clients t
                JOIN classes c ON t.class_id=c.id LEFT JOIN admin_contact h ON t.id=h.terminal AND t.address=h.address
                LEFT JOIN users u ON u.id=h.student ORDER BY c.title,t.label""",(now()-90,now()))
        if route=="admin-settings":
            return dict(demo=teaching.demo, rights=RIGHTS, categories=CATEGORIES, majors=MAJORS,
                attachments=teaching.local_registration,
                platform=settings(db,"platform_name","虚拟仿真实训平台"),restore=can_restore(teaching,actor))
        if route=="admin-ai":
            status=assistant_service.model_status(assistant_service.load_config(db),True)
            return dict(state=status["state"],current=status.get("model"),
                        models=[r["name"] for r in status.get("models",[])])
    if method=="POST":
        if route=="admin-class":
            return manage_class(teaching,actor,data)
        if route=="admin-policy":
            uid=integer(data,"id")
            user=one(db,"SELECT * FROM users WHERE id=?",(uid,))
            require(user and user["role"]!="admin" and not teaching.protected(user),"此身份由平台保护",403)
            options=data.get("locked")
            require(isinstance(options,list) and all(isinstance(k,str) and k in RIGHTS for k in options),"权限无效")
            require(len(options)==len(set(options)),"重复的权限选项")
            db.execute("INSERT OR REPLACE INTO admin_policy VALUES(?,?)",(uid,json.dumps(options)))
            db.execute("DELETE FROM sessions WHERE user_id=?",(uid,))
            teaching.audit(actor,"调整权限并结束会话",user["username"],"限制："+ "、".join(RIGHTS[k] for k in options))
        elif route=="admin-revoke":
            uid=integer(data,"id")
            require(uid!=actor["id"] and one(db,"SELECT id FROM users WHERE id=? AND role!='admin'",(uid,)),"仅可注销其他普通账号")
            db.execute("DELETE FROM sessions WHERE user_id=?",(uid,))
            teaching.audit(actor,"注销会话",str(uid))
        elif route=="admin-resource":
            key=string(data,"id",240) if data.get("id") else secrets.token_hex(16)
            existing=next((r for r in library(teaching) if r["id"]==key),None)
            require(existing or not data.get("id"),"资源不存在",404)
            category=string(data,"category")
            major=string(data,"major")
            require(major in MAJORS and category in CATEGORIES,"专业或资源分类不正确")
            published=integer(data,"published",0,1)
            content=string(data,"content",20000) if not key.startswith("/") else ""
            require(not published or not existing or existing["available"],"文件尚未收录")
            if key.startswith("/"):
                require(major==existing["major"],"文件应保留原专业")
            db.execute("""INSERT INTO admin_material VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET title=excluded.title, major=excluded.major,
                course=excluded.course,lab=excluded.lab,category=excluded.category,
                content=excluded.content,published=excluded.published""",
                (key,string(data,"title",180),major,string(data,"course"),string(data,"lab",180),category,content,published))
            teaching.audit(actor,"发布教学资源" if published else "保存未发布资源",key)
        elif route=="admin-settings":
            value=string(data,"platform",60)
            db.execute("INSERT OR REPLACE INTO system_settings VALUES('platform_name',?)",(value,))
            teaching.audit(actor,"修改平台名称")
        elif route=="admin-model":
            model=string(data,"model")
            config=assistant_service.load_config(db)
            status=assistant_service.model_status(config,True)
            require(model in [r["name"] for r in status.get("models",[])],"请从本机可用模型中选择")
            db.execute("INSERT OR REPLACE INTO system_settings VALUES('assistant_ollama',?)",
                       (json.dumps({**status["config"],"default_model":model}),))
            teaching.audit(actor,"选择教学模型",model)
        elif route=="admin-import":
            rows=data.get("rows")
            require(isinstance(rows,list) and 0<len(rows)<=100,"每批导入 1 至 100 个账号")
            for index,row in enumerate(rows,2):
                require(isinstance(row,dict) and row.get("role") in (("student","teacher") if not teaching.primary_admin(actor) else ("student","teacher","admin")),f"第 {index} 行角色无效")
                require(not one(db,"SELECT 1 FROM users WHERE username=?",(string(row,"username",40),)),f"第 {index} 行账号重复",409)
                created=teaching.add_user(row,row["role"])
                teaching.audit(actor,"批量创建账号",created["username"],created["role"])
        else:
            raise Problem(404,"未知管理操作")
        return {"ok":True}
    raise Problem(404,"未知管理接口")

def can_restore(teaching, actor):
    return teaching.primary_admin(actor)

def backup_action(teaching, actor, method, route, data):
    db=teaching.db
    require(actor and actor["role"]=="admin","需要管理员权限",403)
    require(route in ("admin-backup","admin-restore"),"未知备份操作",404)
    require(not db.in_transaction,"请等待当前数据保存完成",409)
    folder=project_path(Path(db.execute("PRAGMA database_list").fetchone()[2]).parent/"管理备份")
    folder.mkdir(exist_ok=True)
    items=sorted((path.name for path in folder.glob("*.sqlite") if re.fullmatch(
        r"\d{8}-\d{6}-[a-f0-9]{8}\.sqlite",path.name)),reverse=True)
    if method=="GET" and route=="admin-backup":
        return {"files":items,"restore":can_restore(teaching,actor)}
    require(method=="POST","请求方式无效",405)
    if route=="admin-restore":
        require(can_restore(teaching,actor),"仅本机正式主管理员可以恢复",403)
        key=string(data,"file")
        require(key in items and data.get("confirmation")=="确认恢复 "+key,"请核对备份名称并再次确认")
        require(not teaching.generations and not one(db,"SELECT 1 FROM sessions WHERE user_id<>? AND expires>?",(actor["id"],now())),
                "请先结束其他教学会话和生成任务",409)
    else:
        require(len(items)<(5 if teaching.demo else 100),"备份已达上限，请联系管理员归档",409)
    key_new=time.strftime("%Y%m%d-%H%M%S-")+secrets.token_hex(4)+".sqlite"
    stage=project_path(folder/(key_new+".tmp"))
    with closing(sqlite3.connect(stage)) as dst:
        db.backup(dst)
        dst.execute("DELETE FROM sessions")
        dst.commit()
        require(dst.execute("PRAGMA integrity_check").fetchone()[0]=="ok","备份完整性检查失败")
    stage.replace(project_path(folder/key_new))
    teaching.audit(actor,"备份统一教学库",key_new)
    if route=="admin-restore":
        with closing(sqlite3.connect(project_path(folder/key).as_uri()+"?mode=ro",uri=True)) as src:
            require(src.execute("PRAGMA integrity_check").fetchone()[0]=="ok" and
                    src.execute("SELECT 1 FROM users WHERE id=? AND username=? AND active=1 AND role='admin'",
                    (actor["id"],actor["username"])).fetchone(),"备份校验失败，无法确认主管理员")
            require(not src.execute("PRAGMA foreign_key_check").fetchone(),"备份中存在失效的关联记录")
            require(not src.execute("SELECT 1 FROM sessions LIMIT 1").fetchone(),"请使用已清理会话的管理备份")
            original = db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            saved = dict(src.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"))
            require(dict(original)==saved, "备份结构与当前教学库不一致，需先完成版本迁移")
            src.backup(db)
        db.execute("DELETE FROM sessions")
        teaching.audit(actor,"恢复统一教学库",key,"恢复前备份 "+key_new)
    return {"backup":key_new}

