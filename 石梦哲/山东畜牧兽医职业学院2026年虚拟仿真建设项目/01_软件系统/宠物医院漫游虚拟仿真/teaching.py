"""Local teaching data and authorization for the hospital portal."""
import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import time
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

import resources
import assistant_service
import workflows

ROLES = ("student", "teacher", "admin")
DEMO_ACCOUNTS = (
    ("student01", "学生体验 A", "student"),
    ("student02", "学生体验 B", "student"),
    ("teacher01", "教师体验", "teacher"),
    ("review01", "验收体验", "student"),
)
DEMO_IDENTITIES = frozenset(username for username, _, _ in DEMO_ACCOUNTS)
COOKIE = "hospital_session"
SESSION_SECONDS = 8 * 60 * 60
SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
 name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('student','teacher','admin')),
 salt TEXT NOT NULL, password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS run_owners (
 run_id TEXT PRIMARY KEY REFERENCES runs(id), user_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS courses (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, teacher_id INTEGER NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS classes (
 id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id), title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enrollment (
 class_id INTEGER NOT NULL REFERENCES classes(id), student_id INTEGER NOT NULL REFERENCES users(id),
 PRIMARY KEY(class_id, student_id)
);
CREATE TABLE IF NOT EXISTS assignments (
 id INTEGER PRIMARY KEY, class_id INTEGER NOT NULL REFERENCES classes(id),
 title TEXT NOT NULL, target TEXT NOT NULL, mode TEXT NOT NULL,
 opens INTEGER NOT NULL, closes INTEGER NOT NULL, review TEXT NOT NULL,
 steps TEXT NOT NULL, penalty INTEGER NOT NULL, published INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS attempts (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 assignment_id INTEGER NOT NULL REFERENCES assignments(id), started INTEGER NOT NULL,
 finished INTEGER, next_step INTEGER NOT NULL DEFAULT 0, errors TEXT NOT NULL DEFAULT '[]', score INTEGER,
 UNIQUE(user_id, assignment_id)
);
CREATE TABLE IF NOT EXISTS learning_events (
 user_id INTEGER NOT NULL REFERENCES users(id), event_id TEXT NOT NULL, kind TEXT NOT NULL,
 target TEXT NOT NULL, seconds INTEGER NOT NULL, recorded INTEGER NOT NULL, PRIMARY KEY(user_id,event_id)
);
CREATE TABLE IF NOT EXISTS resource_reviews (
 target TEXT PRIMARY KEY, status TEXT NOT NULL, notes TEXT NOT NULL, editor INTEGER NOT NULL REFERENCES users(id)
);
CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires);
CREATE INDEX IF NOT EXISTS enrollment_student ON enrollment(student_id);
CREATE INDEX IF NOT EXISTS learning_user_time ON learning_events(user_id, recorded);
COMMIT;
"""


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def require(condition, message, status=400):
    if not condition:
        raise Problem(status, message)


def string(data, key, maximum=120, minimum=1):
    value = data.get(key)
    require(isinstance(value, str) and minimum <= len(value.strip()) <= maximum, f"请检查字段 {key}")
    return value.strip()


def integer(data, key, low=1, high=2**53-1):
    value = data.get(key)
    require(type(value) is int and low <= value <= high, f"请检查字段 {key}")
    return value


def password(data, key="password", minimum=12):
    value = data.get(key)
    require(isinstance(value, str) and minimum <= len(value) <= 128, "密码长度应为 12～128 个字符")
    return value


def password_hash(value, salt):
    return hashlib.pbkdf2_hmac("sha256", value.encode(), bytes.fromhex(salt), 600000).hex()


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def result(db, sql, args=()):
    return [dict(row) for row in db.execute(sql, args)]


def one(db, sql, args=()):
    return db.execute(sql, args).fetchone()


def now():
    return int(time.time())


class Teaching:
    def __init__(self, db, manifest, catalog, *, demo=False):
        self.db = db
        self.demo = demo
        self.cookie_name = 'hospital_demo_session' if demo else COOKIE
        self.generations = {}
        self.references=json.loads(Path(__file__).with_name("reference_content.json").read_text(encoding="utf8"))
        self.runtime_sample=(time.monotonic(),time.process_time())
        self.manifest = manifest
        self.catalog = catalog
        self.targets = {item["id"]: (room, item) for room in manifest["rooms"] for item in room["devices"]}
        self.exam_targets = {
            item["id"]: module["id"] for module in manifest["training_modules"]
            for room in manifest["rooms"] if room["id"] in module["rooms"]
            for item in room["devices"] if item["asset"] in module["assets"]
        }
        self.anatomy_targets = {
            f"{room}/{layer['id']}" for room, layers in manifest.get("anatomy", {}).items()
            for layer in layers if layer.get("file")
        }
        self.failures = (0, 0)
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        db.execute("""CREATE TABLE IF NOT EXISTS student_creators(
            student_id INTEGER PRIMARY KEY REFERENCES users(id),
            creator_id INTEGER NOT NULL REFERENCES users(id))""")
        db.execute("""CREATE TABLE IF NOT EXISTS admin_audit(
            id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL,
            target TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '', recorded INTEGER NOT NULL)""")
        db.executescript(resources.SCHEMA)
        db.executescript(assistant_service.SCHEMA)
        db.executescript(workflows.SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        try:
            if demo:
                db.execute("CREATE TABLE IF NOT EXISTS local_demo_seed (id INTEGER PRIMARY KEY, seed TEXT NOT NULL)")
                db.execute("INSERT OR IGNORE INTO local_demo_seed(id,seed) VALUES(1,?)", (secrets.token_hex(32),))
                seed = db.execute("SELECT seed FROM local_demo_seed WHERE id=1").fetchone()[0]
                self.demo_password = hashlib.sha256(seed.encode("ascii")).hexdigest()[:20]
            columns={row["name"] for row in db.execute("PRAGMA table_info(assignments)")}
            if "objective" not in columns:
                db.execute("ALTER TABLE assignments ADD COLUMN objective TEXT NOT NULL DEFAULT ''")
            if "exam_hints" not in columns:
                db.execute("ALTER TABLE assignments ADD COLUMN exam_hints INTEGER NOT NULL DEFAULT 0")
            job_columns={row["name"] for row in db.execute("PRAGMA table_info(job_profiles)")}
            if "category" not in job_columns:
                db.execute("ALTER TABLE job_profiles ADD COLUMN category TEXT NOT NULL DEFAULT ''")
            db.commit()
        except BaseException:
            db.rollback()
            raise

    def actor(self, cookie):
        cookies = SimpleCookie()
        try:
            cookies.load(cookie or "")
        except CookieError:
            return None
        if self.cookie_name not in cookies:
            return None
        token = cookies[self.cookie_name].value
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            return None
        return one(self.db, """SELECT u.id,u.username,u.name,u.role FROM sessions s
            JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.active=1""",
            (token_hash(token), now()))

    def session(self, user):
        self.db.execute("DELETE FROM sessions WHERE expires<=?", (now(),))
        token = secrets.token_urlsafe(32)
        self.db.execute("INSERT INTO sessions VALUES(?,?,?)", (token_hash(token), user["id"], now()+SESSION_SECONDS))
        self.audit(user,"登录")
        public_user=dict(user)
        if self.demo_reviewer(user):
            public_user["role"]="reviewer"
        return {"user":public_user}, f"{self.cookie_name}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_SECONDS}"

    def revoke(self, cookie):
        cookies = SimpleCookie()
        try:
            cookies.load(cookie or "")
        except CookieError:
            return
        if self.cookie_name in cookies:
            self.db.execute("DELETE FROM sessions WHERE token=?", (token_hash(cookies[self.cookie_name].value),))

    def seed_demo(self):
        from secrets import token_hex
        with self.db:
            for username,name,role in DEMO_ACCOUNTS:
                salt=token_hex(16)
                self.db.execute("INSERT INTO users(username,name,role,salt,password_hash) VALUES(?,?,?,?,?)",
                    (username,name,role,salt,password_hash(self.demo_password,salt)))
            teacher=one(self.db,"SELECT id FROM users WHERE username='teacher01'")
            course=self.db.execute("INSERT INTO courses(title,teacher_id) VALUES(?,?)",
                ("宠物医院演示实训",teacher["id"])).lastrowid
            group=self.db.execute("INSERT INTO classes(course_id,title) VALUES(?,?)",(course,"本地体验班")).lastrowid
            self.db.execute("""INSERT INTO enrollment SELECT ?,id FROM users WHERE username IN ('student01','student02')""",(group,))
            room=next(room for room in self.manifest["rooms"] if room["id"]=="imaging")
            target=next(item["id"] for item in room["devices"] if item["asset"]=="A31")
            stamp=now()
            self.db.execute("""INSERT INTO assignments(class_id,title,target,mode,opens,closes,review,steps,penalty,published,objective)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(group,"CT 部件识别演示",target,"practice",stamp-60,stamp+31536000,
                "draft",json.dumps(["扫描孔机架","检查床板"],ensure_ascii=False),0,1,"按提示识别本项目仿真模型部件。"))

    def demo_reviewer(self, actor):
        return self.demo and actor and actor["username"].lower()=="review01"

    def add_user(self, data, role):
        username = string(data,"username",40)
        require(username.lower() not in DEMO_IDENTITIES | {"review_admin", "local_review_admin"},"账号名称保留给本地演示环境")
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*",username), "账号仅使用字母、数字、点、短横线或下划线")
        name = string(data,"name",50)
        require(role in ROLES, "角色无效")
        salt = secrets.token_hex(16)
        hashed = password_hash(password(data), salt)
        user_id = self.db.execute(
            "INSERT INTO users(username,name,role,salt,password_hash) VALUES(?,?,?,?,?)",
            (username,name,role,salt,hashed)).lastrowid
        return one(self.db,"SELECT id,username,name,role FROM users WHERE id=?",(user_id,))

    def primary_admin(self, actor):
        if self.demo or not actor or actor["role"] != "admin":
            return False
        first = one(self.db, "SELECT MIN(id) FROM users WHERE role='admin' AND active=1")
        return actor["id"] == first[0]

    def protected(self, user):
        return self.demo and (user["role"]=="admin" or user["username"].lower() in DEMO_IDENTITIES)

    def audit(self, actor, action, target="", detail=""):
        self.db.execute("INSERT INTO admin_audit(actor_id,action,target,detail,recorded) VALUES(?,?,?,?,?)",
                        (actor["id"] if actor else None, action, target[:120], detail[:300], now()))

    def account(self, method, route, data, actor, cookie, setup_key):
        db = self.db
        if route == "me":
            user=dict(actor) if actor else None
            if self.demo_reviewer(actor):
                user["role"]="reviewer"
            payload={"user":user,
                     "setup":bool(setup_key) and not one(db,"SELECT 1 FROM users")}
            if self.demo:
                payload["demo"]={"accounts":[{"username":username,"label":name,"role":"reviewer" if username=="review01" else role}
                    for username,name,role in DEMO_ACCOUNTS],"password":self.demo_password}
            return payload,None
        require(method == "POST", "接口不存在", 404)
        if route == "setup":
            require(not one(db,"SELECT 1 FROM users"),"首个管理员已初始化",409)
            key = data.get("setup_key")
            require(bool(setup_key) and isinstance(key,str) and hmac.compare_digest(key.encode(),setup_key.encode()),
                    "请使用终端显示的初始化码",403)
            return self.session(self.add_user(data,"admin"))
        if route == "login":
            start,count = self.failures
            timestamp = now()
            if timestamp-start>=60:
                start,count = timestamp,0
            require(count<12,"请稍后重试登录",429)
            identity = string(data,"username",40)
            value = password(data,minimum=1)
            row = one(db,"SELECT * FROM users WHERE username=?",(identity,))
            actual = password_hash(value,row["salt"] if row else "00"*16)
            if not row or not row["active"] or (identity.lower() in DEMO_IDENTITIES and not self.demo) or not hmac.compare_digest(row["password_hash"],actual):
                self.failures = (start,count+1)
                raise Problem(401,"账号或密码有误")
            self.failures = (start,0)
            self.revoke(cookie)
            return self.session({field:row[field] for field in ("id","username","name","role")})
        require(actor,"请先登录",401)
        if route == "logout":
            self.audit(actor,"退出")
            self.revoke(cookie)
            return {"ok":True}, f"{self.cookie_name}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
        if route == "password":
            require(not self.demo,"演示账号使用公共体验密码",403)
            row = one(db,"SELECT * FROM users WHERE id=?",(actor["id"],))
            actual = password_hash(password(data,"current",1),row["salt"])
            require(hmac.compare_digest(row["password_hash"],actual),"当前密码错误",403)
            salt = secrets.token_hex(16)
            db.execute("UPDATE users SET salt=?,password_hash=? WHERE id=?",
                (salt,password_hash(password(data),salt),actor["id"]))
            db.execute("DELETE FROM sessions WHERE user_id=?",(actor["id"],))
            self.audit(actor,"修改本人密码")
            return self.session(actor)
        raise Problem(404,"接口不存在")

    def class_scope(self, actor, class_id):
        row = one(self.db, """SELECT c.*,p.teacher_id FROM classes c JOIN courses p ON p.id=c.course_id
             WHERE c.id=?""", (class_id,))
        require(row and (actor["role"]=="admin" or row["teacher_id"]==actor["id"]), "无权访问该班级",403)
        return row

    def assessment_options(self):
        options={}
        registered={row["target"]:json.loads(row["parts"]) for row in self.db.execute(
            "SELECT target,parts FROM managed_media WHERE kind='anatomy'")}
        for room,layers in self.manifest.get("anatomy",{}).items():
            for layer in layers:
                target=room+"/"+layer["id"]
                parts=registered.get(target,layer.get("parts",[]) if layer.get("file") and layer.get("reviewed") is not False else [])
                names=[part["label"] for part in parts]
                if names and len(names)==len(set(names)):
                    options[target]=dict(room=room,layer=layer["id"],label=layer["label"],parts=names)
        return options

    def assessment_target(self, target):
        if target in self.exam_targets:
            room,item=self.targets[target]
            return {"room":room["id"],"asset":item["asset"],"module":self.exam_targets[target]},self.catalog.get(item["asset"],[])
        layer=self.assessment_options().get(target)
        require(layer,"请选择可用的设备或已审校解剖层",409)
        return {"room":layer["room"],"asset":None,"module":"anatomy","layer":layer["layer"]},layer["parts"]

    def student_dashboard(self, actor):
        user = actor["id"]
        courses=result(self.db, """SELECT DISTINCT p.id,p.title,c.title AS class_name
            FROM enrollment e JOIN classes c ON c.id=e.class_id JOIN courses p ON p.id=c.course_id
            WHERE e.student_id=? ORDER BY p.title""",(user,))
        tasks=result(self.db, """SELECT a.id,a.title,a.target,a.mode,a.opens,a.closes,a.review,a.objective,
           c.title AS class_name,t.finished,t.score
           FROM assignments a JOIN enrollment e ON e.class_id=a.class_id
           JOIN classes c ON c.id=a.class_id LEFT JOIN attempts t ON t.assignment_id=a.id AND t.user_id=e.student_id
           WHERE e.student_id=? AND a.published=1 ORDER BY a.closes,a.id""",(user,))
        for task in tasks:
            try:
                details,_=self.assessment_target(task["target"])
            except Problem:
                task["available"]=False
            else:
                task.update(**details,available=task["opens"]<=now()<task["closes"])
        attempts=result(self.db, """SELECT a.title,t.finished,t.score,t.errors,t.finished-t.started AS seconds
            FROM attempts t JOIN assignments a ON a.id=t.assignment_id
            WHERE t.user_id=? AND t.finished IS NOT NULL ORDER BY t.finished DESC LIMIT 100""",(user,))
        for attempt in attempts:
            attempt["errors"]=json.loads(attempt["errors"])
        return {"courses":courses,"tasks":tasks,"attempts":attempts,"events":result(self.db,
            """SELECT kind,target,seconds,recorded FROM learning_events WHERE user_id=?
               ORDER BY recorded DESC LIMIT 100""",(user,))}

    def teacher_dashboard(self, actor, db=None):
        db=db if db is not None else self.db
        scope=() if actor["role"]=="admin" else (actor["id"],)
        clause="" if not scope else " WHERE teacher_id=?"
        courses=result(db,"SELECT * FROM courses"+clause+" ORDER BY title",scope)
        classes=result(db,"""SELECT c.*,p.title AS course_name FROM classes c
            JOIN courses p ON p.id=c.course_id"""+clause+" ORDER BY c.title",scope)
        clause="" if not scope else " WHERE p.teacher_id=?"
        assignments=result(db,"""SELECT a.id,a.title,a.class_id,a.target,a.mode,a.opens,a.closes,a.published,a.review,a.steps,a.penalty,a.objective,a.exam_hints,
             c.title AS class_name, (SELECT COUNT(*) FROM enrollment e WHERE e.class_id=c.id) AS roster,
             COUNT(t.finished) AS completed,ROUND(AVG(t.score),1) AS average
             FROM assignments a JOIN classes c ON c.id=a.class_id JOIN courses p ON p.id=c.course_id
             LEFT JOIN attempts t ON a.id=t.assignment_id AND EXISTS(
               SELECT 1 FROM enrollment e WHERE e.class_id=a.class_id AND e.student_id=t.user_id)"""+clause+" GROUP BY a.id ORDER BY a.id DESC",scope)
        roster=result(db,"""SELECT e.class_id,u.id,u.username,u.name FROM enrollment e
             JOIN users u ON u.id=e.student_id JOIN classes c ON c.id=e.class_id
             JOIN courses p ON p.id=c.course_id"""+clause+" ORDER BY c.title,u.name",scope)
        grades=result(db,"""SELECT DISTINCT a.id AS assignment_id,a.target,a.title,c.title AS class_name,u.id AS student_id,u.name,u.username,
             t.score,t.finished,t.errors,t.finished-t.started AS seconds FROM attempts t JOIN assignments a ON a.id=t.assignment_id
             JOIN users u ON u.id=t.user_id JOIN classes c ON c.id=a.class_id
             JOIN courses p ON p.id=c.course_id WHERE t.finished IS NOT NULL"""
             +(" AND p.teacher_id=?" if scope else "")+" ORDER BY t.finished DESC",scope)
        for grade in grades:
            grade["errors"]=json.loads(grade["errors"])
        activities=result(db,"""SELECT DISTINCT l.user_id,l.event_id,l.kind,l.target,l.seconds,l.recorded,u.name
             FROM learning_events l JOIN users u ON u.id=l.user_id JOIN enrollment e ON e.student_id=u.id
             JOIN classes c ON c.id=e.class_id JOIN courses p ON p.id=c.course_id"""+clause+
             " ORDER BY l.recorded DESC LIMIT 500",scope)
        usage=result(db,"""SELECT l.kind,l.target,COUNT(*) AS views,SUM(l.seconds) AS seconds FROM learning_events l
             WHERE EXISTS (SELECT 1 FROM enrollment e JOIN classes c ON c.id=e.class_id
               JOIN courses p ON p.id=c.course_id WHERE e.student_id=l.user_id"""
             +(" AND p.teacher_id=?" if scope else "")+") GROUP BY l.kind,l.target ORDER BY views DESC",scope)
        return {"usage":usage,"courses":courses,"classes":classes,"assignments":assignments,"roster":roster,
                "grades":grades,"activities":activities}

    def eligible_students(self, actor):
        """A teacher may reuse students in their courses or accounts they created."""
        return result(self.db, """
            SELECT u.id, u.name, u.username, u.active FROM users u
            WHERE u.active=1 AND u.role='student' AND lower(u.username)<>'review01'
            AND (?='admin' OR EXISTS (
                SELECT 1 FROM enrollment e JOIN classes c ON c.id=e.class_id
                JOIN courses p ON p.id=c.course_id
                WHERE e.student_id=u.id AND p.teacher_id=?
            ) OR EXISTS (
                SELECT 1 FROM student_creators sc WHERE sc.student_id=u.id AND sc.creator_id=?
            )) ORDER BY u.name,u.username""", (actor["role"],actor["id"],actor["id"]))

    def course_and_class(self, route, actor, data):
        db=self.db
        if route=="courses":
            owner=actor["id"]
            if actor["role"]=="admin":
                owner=integer(data,"teacher_id")
                require(one(db,"SELECT 1 FROM users WHERE id=? AND active=1 AND role='teacher'",(owner,)),
                        "请选择有效教师")
            number=db.execute("INSERT INTO courses(title,teacher_id) VALUES(?,?)",
                              (string(data,"title"),owner)).lastrowid
        elif route=="classes":
            course=integer(data,"course_id")
            row=one(db,"SELECT teacher_id FROM courses WHERE id=?",(course,))
            require(row and (actor["role"]=="admin" or row["teacher_id"]==actor["id"]),"无权管理该课程",403)
            number=db.execute("INSERT INTO classes(course_id,title) VALUES(?,?)",
                              (course,string(data,"title"))).lastrowid
        else:
            class_id=integer(data,"class_id")
            self.class_scope(actor,class_id)
            row=one(db,"SELECT id FROM users WHERE username=? AND active=1 AND role='student'",
                    (string(data,"username",40),))
            require(row,"未找到可加入班级的学生",404)
            number=row["id"]
            require(any(student["id"]==number for student in self.eligible_students(actor)),
                    "请由管理员分配该学生",403)
            db.execute("INSERT OR IGNORE INTO enrollment VALUES(?,?)",(class_id,number))
        return {"id":number}

    def update_classroom(self, route, actor, data):
        db=self.db
        if route=="course-title":
            course=integer(data,"id")
            row=one(db,"SELECT teacher_id FROM courses WHERE id=?",(course,))
            require(row and (actor["role"]=="admin" or row["teacher_id"]==actor["id"]),
                    "无权管理该课程",403)
            db.execute("UPDATE courses SET title=? WHERE id=?",(string(data,"title"),course))
        else:
            class_id=integer(data,"class_id")
            self.class_scope(actor,class_id)
            if route=="class-title":
                db.execute("UPDATE classes SET title=? WHERE id=?",(string(data,"title"),class_id))
            else:
                student=integer(data,"student_id")
                require(one(db,"SELECT 1 FROM enrollment WHERE class_id=? AND student_id=?",(class_id,student)),
                    "该学生不在班级中",404)
                db.execute("DELETE FROM enrollment WHERE class_id=? AND student_id=?",(class_id,student))
        return {"ok":True}

    def create_assignment(self, actor, data):
        class_id=integer(data,"class_id")
        self.class_scope(actor,class_id)
        target=string(data,"target",40)
        _,allowed=self.assessment_target(target)
        mode=string(data,"mode",20)
        require(mode in ("practice","exam"),"任务模式无效")
        opens=integer(data,"opens")
        closes=integer(data,"closes")
        require(opens<closes,"截止时间须晚于开始时间")
        steps=data.get("steps")
        require(isinstance(steps,list) and 1<=len(steps)<=10,"请设置 1～10 个步骤")
        require(all(isinstance(step,str) and step in allowed for step in steps),"步骤须使用目标设备或解剖层的具名部件")
        objective=data.get("objective","")
        require(isinstance(objective,str) and len(objective.strip())<=400,"教学目标不能超过 400 字")
        exam_hints=data.get("exam_hints",False)
        require(type(exam_hints) is bool,"考核提示配置无效")
        settings=(class_id,string(data,"title"),target,mode,opens,closes,"draft",
                  json.dumps(steps,ensure_ascii=False),integer(data,"penalty",0,100),
                  objective.strip(),int(exam_hints))
        if "id" in data:
            task_id=integer(data,"id")
            task=one(self.db,"SELECT class_id,published FROM assignments WHERE id=?",(task_id,))
            require(task,"任务不存在",404)
            self.class_scope(actor,task["class_id"])
            require(not task["published"],"已发布任务保留评分规则，请创建新草稿",409)
            self.db.execute("""UPDATE assignments SET class_id=?,title=?,target=?,mode=?,opens=?,closes=?,
                review=?,steps=?,penalty=?,objective=?,exam_hints=? WHERE id=?""",(*settings,task_id))
            return {"id":task_id}
        return {"id":self.db.execute("""INSERT INTO assignments(class_id,title,target,mode,opens,closes,
             review,steps,penalty,objective,exam_hints) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",settings).lastrowid}

    def publish(self, actor, data):
        number=integer(data,"id")
        task=one(self.db,"SELECT * FROM assignments WHERE id=?",(number,))
        require(task,"任务不存在",404)
        self.class_scope(actor,task["class_id"])
        require(not task["published"],"任务已发布",409)
        review=string(data,"review",20)
        require(review in ("draft","reviewed"),"审校状态有误")
        require(task["mode"]!="exam" or review=="reviewed","考核需先由教师审校")
        require(task["closes"]>now(),"任务已过期")
        _,parts=self.assessment_target(task["target"])
        require(all(step in parts for step in json.loads(task["steps"])),"任务资源已变更，请先修订步骤")
        self.db.execute("UPDATE assignments SET review=?,published=1 WHERE id=?",(review,number))
        return {"ok":True}

    def attempt(self, actor, route, data):
        db=self.db
        user=actor["id"]
        require(actor["role"]=="student","请使用已加入班级的学生账号",403)
        assignment=integer(data,"assignment")
        task=one(db,"""SELECT a.* FROM assignments a JOIN enrollment e ON e.class_id=a.class_id
             WHERE a.id=? AND e.student_id=? AND a.published=1""",(assignment,user))
        require(task,"无权访问该实训任务",403)
        row=one(db,"SELECT * FROM attempts WHERE assignment_id=? AND user_id=?",(assignment,user))
        steps=json.loads(task["steps"])
        if row and row["finished"] is not None:
            return {"finished":True,"score":row["score"],"errors":json.loads(row["errors"]),
                    "seconds":row["finished"]-row["started"],"assignment":assignment}
        timestamp=now()
        require(task["opens"]<=timestamp<task["closes"],"当前不在任务开放时间",409)
        details,parts=self.assessment_target(task["target"])
        answer={"assignment":assignment,"title":task["title"],"mode":task["mode"],"review":task["review"],
                "target":task["target"],**details,"total":len(steps),
                "objective":task["objective"],
                "finished":False}
        if route=="attempt-start":
            if not row:
                db.execute("INSERT INTO attempts(user_id,assignment_id,started) VALUES(?,?,?)",(user,assignment,timestamp))
            next_step=row["next_step"] if row else 0
        else:
            require(row,"请先开始实训",409)
            expected=integer(data,"step",0,len(steps)-1)
            require(expected==row["next_step"],"步骤状态已更新，请重新进入",409)
            target=string(data,"target",40)
            part=string(data,"part",100)
            require(target==task["target"],"请选择当前任务指定的设备或解剖层",409)
            require(part in parts,"无效部件",400)
            errors=json.loads(row["errors"])
            next_step=row["next_step"]
            correct=part==steps[next_step]
            if correct:
                next_step+=1
            else:
                require(len(errors)<250,"本次任务已达到尝试次数上限",409)
                errors.append({"step":next_step+1,"part":part})
            finished=timestamp if next_step==len(steps) else None
            score=max(0,100-int(task["penalty"])*len(errors)) if finished is not None and task["mode"]=="exam" else None
            db.execute("UPDATE attempts SET next_step=?,errors=?,finished=?,score=? WHERE id=?",
                       (next_step,json.dumps(errors,ensure_ascii=False),finished,score,row["id"]))
            answer.update(correct=correct,finished=finished is not None,score=score,
                          seconds=timestamp-row["started"])
            if finished is not None:
                answer["errors"]=errors
        answer["step"]=next_step
        if next_step<len(steps) and (task["mode"]=="practice" or task["exam_hints"]):
            answer["hint"]=steps[next_step]
        return answer

    @staticmethod
    def operation_observations_valid(definition, observations):
        expected=[step["action"] for step in definition["steps"]]
        if not isinstance(observations,list) or len(observations)!=len(expected):
            return False
        positions=[]
        for action, sample in zip(expected,observations):
            if not isinstance(sample,dict) or sample.get("action")!=action:
                return False
            position=sample.get("position")
            direction=sample.get("direction")
            paused=sample.get("paused")
            if type(position) not in (int,float) or not 0<=position<=1 or type(direction) is not int or type(paused) is not bool:
                return False
            minimum=definition.get("minimum_movement",.025)
            if action=="forward":
                valid=minimum<=position<1 and direction==1 and not paused
            elif action=="stop" and definition.get("type")!="monitor":
                valid=positions and positions[-1]<=position<1 and direction==0 and not paused
            elif action=="forward-limit":
                valid=position==1 and direction==0 and not paused
            elif action=="reverse-limit":
                valid=position==0 and direction==0 and not paused
            elif action=="start":
                valid=position==0 and direction==1 and not paused
            elif action=="stop":
                valid=position==0 and direction==0 and paused
            else:
                valid=False
            if not valid:
                return False
            positions.append(position)
        return True

    def event(self, actor, data):
        kind=string(data,"kind",20)
        target=string(data,"target",100)
        event_id=string(data,"event_id",36)
        require(re.fullmatch(r"[0-9a-fA-F-]{36}",event_id),"记录编号无效")
        seconds=integer(data,"seconds",0,14400)
        stored=one(self.db,"SELECT kind,target,seconds FROM learning_events WHERE user_id=? AND event_id=?",
                   (actor["id"],event_id))
        if stored:
            require((stored["kind"],stored["target"],stored["seconds"])==(kind,target,seconds),
                    "记录编号已用于另一笔学习记录",409)
            return {"ok":True}
        if kind in ("device-practice","device-operation"):
            placement=self.targets.get(target)
            require(placement and target in self.exam_targets,"设备实训目标无效")
            asset=placement[1]["asset"]
            practice=self.manifest.get("device_practice",{}).get(asset,[])
            require(practice and data.get("parts")==[step["part"] for step in practice],"部件识别顺序有误")
            if kind=="device-operation":
                definition=self.manifest.get("device_operations",{}).get(asset)
                require(definition and data.get("actions")==[step["action"] for step in definition["steps"]],
                        "设备操作顺序有误")
                require(self.operation_observations_valid(definition,data.get("observations")),
                        "设备未达到本次实训的行程或状态要求")
        require((kind in ("device","device-practice","device-operation") and target in self.targets) or
                (kind=="video" and (target in self.manifest.get("device_videos",{}) or one(self.db,
                    "SELECT 1 FROM managed_media WHERE kind='video' AND target=?",(target,)))) or
                (kind in ("anatomy","anatomy-task") and (target in self.anatomy_targets or one(self.db,
                    "SELECT 1 FROM managed_media WHERE kind='anatomy' AND target=?",(target,)))),"学习对象无效")
        self.db.execute("INSERT OR IGNORE INTO learning_events VALUES(?,?,?,?,?,?)",
            (actor["id"],event_id,kind,target,seconds,now()))
        return {"ok":True}

    def extension_entries(self):
        root=Path(__file__).resolve().parent/"web"/"extensions"
        rooms={room["id"] for room in self.manifest["rooms"]}
        registered={row["entry"]:row["title"] for row in self.db.execute("SELECT entry,title FROM platform_extensions")}
        entries=[]
        for path in sorted(root.glob("*/*/index.html")):
            room,folder,_=path.relative_to(root).parts
            if room not in rooms or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",folder):
                continue
            if not path.resolve().is_relative_to(root) or not path.is_file():
                continue
            entry=f"/extensions/{room}/{folder}/index.html"
            # Explicit registration controls which discovered packages appear to students.
            entries.append({"room":room,"entry":entry,"title":registered.get(entry,folder),
                            "registered":entry in registered})
        return entries

    def configured_model(self):
        row=one(self.db,"SELECT value FROM system_settings WHERE key='ollama_model'")
        return row["value"] if row else (resources.model_name() or "qwen2.5:1.5b")

    def knowledge_settings(self):
        defaults={"size":720,"overlap":130,"minimum":1,"count":8,"mode":"chunk",
                  "retrieval":"keyword","vector_weight":50,"vector_minimum":8,"rerank":False}
        row=one(self.db,"SELECT value FROM system_settings WHERE key='knowledge_settings'")
        if row:
            defaults.update(json.loads(row["value"]))
        return defaults

    @staticmethod
    def knowledge_scope(data):
        scope=data.get("scope","engineering")
        require(scope in ("engineering","veterinary"),"知识范围无效")
        return scope

    def knowledge_catalog(self, scope="engineering"):
        docs=result(self.db,"""SELECT d.id,d.title,d.source,d.body,l.value AS locator FROM knowledge_documents d
            JOIN system_settings m ON m.key='knowledge_scope:'||d.id
            LEFT JOIN system_settings l ON l.key='knowledge_locator:'||d.id
            WHERE m.value=? ORDER BY d.id DESC LIMIT 300""",(scope,))
        for doc in docs:
            doc.update(json.loads(doc.pop("locator") or "{}"))
        return docs+(self.references["knowledge"]+assistant_service.project_guides()
                     if scope=="engineering" else [])

    def find_knowledge(self, query, for_model=False, scope="engineering"):
        settings=self.knowledge_settings()
        if for_model:
            settings["count"]=min(3,settings["count"])
        return resources.knowledge_matches(self.knowledge_catalog(scope),query,**settings)

    def knowledge_history(self, user_id, scope=None, limit=50):
        turns=result(self.db,"""SELECT question,answer,sources,created FROM knowledge_chat
            WHERE user_id=? ORDER BY id DESC LIMIT 300""",(user_id,))
        selected=[]
        for turn in turns:
            sources=json.loads(turn["sources"])
            recorded_scope=sources[0].get("scope","legacy") if sources else "legacy"
            if scope is not None and recorded_scope!=scope:
                continue
            selected.append({**turn,"sources":sources,"scope":recorded_scope})
            if len(selected)>=limit:
                break
        return selected

    def prepare_question(self, actor, data):
        require(actor,"请先登录",401)
        scope=self.knowledge_scope(data)
        require(self.knowledge_catalog(scope),"兽医专业教学知识库尚未建成，需导入有授权且经教师审核的资料"
                if scope=="veterinary" else "工程操作知识库暂无资料",409)
        model=self.configured_model()
        require(model,"本地模型待配置",409)
        query=string(data,"query",400)
        workflow=data.get("workflow","answer")
        require(isinstance(workflow,str) and workflow in resources.WORKFLOWS,"实训问答任务无效")
        turns=self.knowledge_history(actor["id"],scope,1) if data.get("use_history",True) is True else []
        history=[]
        for row in turns:
            history.extend([{"role":"user","content":row["question"][:130]},{"role":"assistant","content":row["answer"][:200]}])
        matches=self.find_knowledge(query,for_model=True,scope=scope)
        if not matches and history:
            matches=self.find_knowledge(history[-2]["content"],for_model=True,scope=scope)
        require(matches,"所选知识范围暂无匹配资料",404)
        matches=[row for row in matches if row["score"]>=matches[0]["score"]*.5]
        snippets="\n\n".join(f"[{row['id']}] {row['title']}\n{row['body'][:300]}" for row in matches)
        sources=[{**{k:row[k] for k in ("id","title","source")},"scope":scope} for row in matches]
        return model,query,history,snippets,sources,workflow

    def managed_manifest(self):
        manifest=json.loads(json.dumps(self.manifest,ensure_ascii=False))
        for row in self.db.execute("SELECT * FROM managed_media"):
            if row["kind"]=="video":
                manifest.setdefault("device_videos",{})[row["target"]]=row["file"]
            else:
                room,layer_id=row["target"].split("/")
                layer=next(item for item in manifest["anatomy"][room] if item["id"]==layer_id)
                layer.pop("scope",None)
                layer.pop("author",None)
                layer.pop("license",None)
                layer.update(file=row["file"],parts=json.loads(row["parts"]),source=row["source"],reviewed=True)
        manifest["device_references"]=self.references["references"]
        boot=one(self.db,"SELECT value FROM system_settings WHERE key='demonstration_boot'")
        manifest["demonstration_boot"]=json.loads(boot["value"]) if boot else {}
        manifest["device_lessons"]={lesson["asset"]:{**dict(lesson),"steps":json.loads(lesson["steps"])}
            for lesson in self.db.execute("SELECT asset,title,body,notice,steps,review,video FROM device_lessons")}
        return manifest

    def save_lesson(self, actor, data):
        asset=string(data,"asset",12)
        require(asset in self.manifest["device_names"],"设备母件无效")
        title=string(data,"title",100)
        body=string(data,"body",2000)
        notice=string(data,"notice",1500)
        steps=data.get("steps")
        require(isinstance(steps,list) and 1<=len(steps)<=12 and
                all(isinstance(step,str) and 1<=len(step.strip())<=160 for step in steps),"每份教学内容设 1～12 个简短步骤")
        review=string(data,"review",12)
        require(review in ("draft","reviewed"),"审校状态无效")
        video=integer(data,"video",0,1)
        if video:
            require(asset in self.manifest.get("device_videos",{}) or one(self.db,
                "SELECT 1 FROM managed_media WHERE kind='video' AND target=?",(asset,)),"请先登记审校视频")
        row=one(self.db,"SELECT editor FROM device_lessons WHERE asset=?",(asset,))
        require(not row or actor["role"]=="admin" or row["editor"]==actor["id"],
                "本条由另一位教师维护，请管理员协调",403)
        self.db.execute("""INSERT INTO device_lessons VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(asset) DO UPDATE SET title=excluded.title,body=excluded.body,
              notice=excluded.notice,steps=excluded.steps,review=excluded.review,video=excluded.video,
              editor=excluded.editor""",(asset,title,body,notice,json.dumps([step.strip() for step in steps],
              ensure_ascii=False),review,video,row["editor"] if row else actor["id"]))
        return {"ok":True}

    def register_media(self, data):
        kind=string(data,"kind",10)
        target=string(data,"target",80)
        file=string(data,"file",240)
        source=string(data,"source",320)
        require(data.get("reviewed") is True,"资源须具备授权并经专业审校")
        require(kind in ("video","anatomy"),"资源类型有误")
        require(re.fullmatch(r"/assets/[\w/-]+\.(?:mp4|webm)" if kind=="video" else
            r"/assets/[\w/-]+\.glb",file,re.IGNORECASE),"请填写已有项目资产路径和正确扩展名")
        web=Path(__file__).resolve().parent/"web"
        path=(web/file.lstrip("/")).resolve()
        require(path.is_relative_to(web/"assets") and path.is_file(),"本地资源文件不存在")
        parts=[]
        if kind=="video":
            require(target in self.manifest["device_names"],"设备母件无效")
        else:
            room,sep,layer=target.partition("/")
            require(sep and any(row["id"]==layer for row in self.manifest.get("anatomy",{}).get(room,[])),
                    "解剖科室或层级无效")
            require(not one(self.db,"SELECT 1 FROM assignments WHERE target=? AND published=1 AND closes>?",
                    (target,now())),"该解剖层有尚未结束的已发布任务",409)
            raw=data.get("parts")
            require(isinstance(raw,list) and 1<=len(raw)<=1000,"请填写具名解剖结构")
            with path.open("rb") as asset:
                header=asset.read(20)
                require(len(header)==20 and header[:4]==b"glTF" and header[16:20]==b"JSON",
                        "GLB 文件头无效")
                size=int.from_bytes(header[12:16],"little")
                require(0<size<=8*1024*1024,"GLB 结构清单过大或为空")
                try:
                    names={node.get("name") for node in json.loads(asset.read(size)).get("nodes",[])
                           if isinstance(node,dict) and isinstance(node.get("name"),str)}
                except (ValueError,TypeError,AttributeError):
                    raise Problem(400,"无法读取 GLB 结构清单") from None
            for row in raw:
                require(isinstance(row,dict),"具名结构格式无效")
                node=string(row,"node",140)
                require(node in names,"GLB 未包含具名节点 "+node)
                parts.append({"node":node,"label":string(row,"label",100)})
            require(len({row["node"] for row in parts})==len(parts),"请删除重复的节点标注")
            require(len({row["label"] for row in parts})==len(parts),"请为考核配置唯一的中文部件名")
        self.db.execute("""INSERT INTO managed_media VALUES(?,?,?,?,?)
             ON CONFLICT(kind,target) DO UPDATE SET file=excluded.file,parts=excluded.parts,source=excluded.source""",
             (kind,target,file,json.dumps(parts,ensure_ascii=False),source))
        return {"ok":True}

    def job_values(self, data):
        require(isinstance(data,dict),"岗位记录格式错误")
        module=string(data,"module",20)
        require(module in {item["id"] for item in self.manifest["training_modules"]},"实训模块无效")
        skills=data.get("skills")
        require(isinstance(skills,list) and 1<=len(skills)<=30,"请填写岗位技能和知识点")
        parsed=[]
        for skill in skills:
            require(isinstance(skill,dict),"技能结构无效")
            level=string(skill,"level",10)
            require(level in ("基础","进阶","综合"),"技能等级无效")
            item={"skill":string(skill,"skill",80),"knowledge":string(skill,"knowledge",180),"level":level}
            item["category"]=string(skill,"category",60) if skill.get("category") else "未分类"
            if skill.get("target"):
                target=string(skill,"target",40)
                require(self.exam_targets.get(target)==module,"技能关联的设备必须在同一个实训模块")
                item["target"]=target
            parsed.append(item)
        category=string(data,"category",60) if data.get("category") else "未分类"
        return (string(data,"title"),string(data,"source",320),string(data,"summary",1600),
                json.dumps(parsed,ensure_ascii=False),module,category)

    def workflow(self, method, route, actor, data):
        if method=="GET" and route=="workflow-list":
            if actor["role"]=="admin":
                flows=result(self.db,"SELECT * FROM ai_workflows ORDER BY id")
                for entry in flows:
                    entry["definition"]=json.loads(entry["definition"])
                return {"flows":flows,"templates":workflows.TEMPLATES}
            return {"flows":result(self.db,"SELECT id,title FROM ai_workflows WHERE published=1 ORDER BY id")}
        require(actor["role"]=="admin","仅管理员能修改工作流",403)
        if method=="GET" and route=="workflow-api":
            return {"base":"/api/teaching/","routes":[
                ["workflow-list","GET",{}, "查看已发布流程；管理员可查看定义和模板"],
                ["workflow-save","POST",{"title":"名称","definition":{"mode":"workflow","nodes":[]},"published":False},
                 "保存/更新配置；更新时传 id"],
                ["workflow-run","POST",{"id":1,"query":"输入","request_id":"UUID"},
                 "NDJSON 事件 node/tool/sources/delta/result/done/error/stopped"],
                ["knowledge-stop","POST",{"request_id":"UUID"},"终止当前帐号的生成"],
                ["knowledge-search","POST",{"query":"关键词"},"查看段落、关键词分和来源"]
            ]}
        require(method=="POST" and route=="workflow-save","工作流接口不存在",404)
        title=string(data,"title",100)
        try:
            definition=workflows.validate(data.get("definition"))
        except ValueError as error:
            raise Problem(400,str(error)) from error
        published=data.get("published",False)
        require(type(published) is bool,"发布状态格式错误")
        fields=(title,json.dumps(definition,ensure_ascii=False),int(published))
        if data.get("id") is not None:
            key=integer(data,"id")
            require(self.db.execute("UPDATE ai_workflows SET title=?,definition=?,published=? WHERE id=?",
                    (*fields,key)).rowcount,"工作流不存在",404)
        else:
            key=self.db.execute("INSERT INTO ai_workflows(title,definition,published) VALUES(?,?,?)",fields).lastrowid
        return {"id":key}

    def resource(self, method, route, actor, data):
        db=self.db
        if method=="GET" and route=="resource-status":
            scopes={scope:len(self.knowledge_catalog(scope)) for scope in ("engineering","veterinary")}
            return {"documents":sum(scopes.values()),"knowledge_scopes":scopes,
                "jobs":one(db,"SELECT COUNT(*) AS n FROM job_profiles")["n"]+len(self.references["jobs"]),
                "model":bool(self.configured_model())}
        if method=="GET" and route=="job-profiles":
            rows=result(db,"SELECT * FROM job_profiles ORDER BY id DESC LIMIT 300")
            for row in rows:row["skills"]=json.loads(row["skills"])
            return rows+self.references["jobs"]
        if method=="GET" and route=="job-evidence":
            user=actor["id"]
            return result(db,"""SELECT a.target,MAX(t.score) AS score,MAX(t.finished) AS last_completed
                FROM attempts t JOIN assignments a ON a.id=t.assignment_id
                WHERE t.user_id=? AND t.finished IS NOT NULL GROUP BY a.target""",(user,))
        if method=="GET" and route=="extensions":
            return [row for row in self.extension_entries() if row["registered"] or actor["role"]=="admin"]
        if method=="GET" and route=="knowledge-history":
            return self.knowledge_history(actor["id"])
        if method=="POST" and route=="knowledge-search":
            query=string(data,"query",400)
            scope=self.knowledge_scope(data)
            return [{"id":row["id"],"title":row["title"],"source":row["source"],"excerpt":row["body"][:950],
                     "score":row["score"],"scope":scope} for row in self.find_knowledge(query,scope=scope)]
        require(actor["role"]=="admin","此功能需要管理员权限",403)
        if route=="model-usage" and method=="GET":
            return result(db,"""SELECT model,route,COUNT(*) AS calls,SUM(prompt_tokens) AS prompt_tokens,
                SUM(output_tokens) AS output_tokens,SUM(elapsed_ms) AS elapsed_ms
                FROM local_model_usage GROUP BY model,route ORDER BY model,route""")
        if route=="source-inventory" and method=="GET":
            root=Path(__file__).resolve().parent
            files=[]
            def add(owner,category,path):
                relative=path.lstrip("/")
                entry=(root/relative).resolve()
                require(entry.is_relative_to(root),"存在不安全的资产路径")
                files.append({"owner":owner,"category":category,"path":relative,"present":entry.is_file()})
            for key,model in self.manifest["device_models"].items():
                add(key,"Maya",model["maya_source"])
                add(key,"运行模型", "web/"+model["file"].lstrip("/"))
            anatomy=(layer for room in self.manifest.get("anatomy",{}).values() for layer in room)
            for layer in anatomy:
                if layer.get("file"):
                    add(layer["label"],"运行模型","web/"+layer["file"].lstrip("/"))
                if layer.get("maya_source"):
                    add(layer["label"],"Maya",layer["maya_source"])
            for variant in self.manifest["variants"]:
                add("电子秤 "+variant["id"],"运行模型","web/"+variant["file"].lstrip("/"))
            actors={row["asset"]:row for row in self.manifest.get("scene_characters",[])}
            for actor in actors.values():
                add(actor["role"],"蒙皮角色运行模型","web/"+actor["file"].lstrip("/"))
            for name in ("server.py","teaching.py","resources.py","workflows.py","reference_content.json",
                         "sources/clinic-scale-v1.ma","sources/scale-local.ma","sources/hospital-interior-kit.ma",
                         "web/index.html","web/asset_manifest.json","web/main.js","web/portal.js","web/devices.js",
                         "web/anatomy.js","web/learning.js","web/hospital.js","web/style.css",
                         "web/wayfinding.js","web/scene-characters.js",
                         "web/demonstration.js","web/demo-archive.js","web/vendor/LICENSE","vendor/pypdf-LICENSE.txt"):
                add("当前工程","源文件或许可",name)
            return files
        if route=="demonstration-boot" and method=="POST":
            title=string(data,"title",80)
            caption=string(data,"caption",180)
            theme=string(data,"theme",12)
            require(theme in ("teal","blue","ink"),"启动画面主题无效")
            value=json.dumps({"title":title,"caption":caption,"theme":theme},ensure_ascii=False)
            db.execute("""INSERT INTO system_settings VALUES('demonstration_boot',?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value""",(value,))
            return {"ok":True}
        if route=="knowledge-settings" and method=="GET":
            return self.knowledge_settings()
        if route=="knowledge-settings" and method=="POST":
            mode=string(data,"mode",8)
            require(mode in ("chunk","parent"),"分段方式无效")
            values={"size":integer(data,"size",120,1800),"overlap":integer(data,"overlap",0,500),
                "minimum":integer(data,"minimum",1,20),"count":integer(data,"count",1,20),"mode":mode}
            retrieval=data.get("retrieval","keyword")
            require(retrieval in ("keyword","vector","hybrid"),"召回方式无效")
            values["retrieval"]=retrieval
            values["vector_weight"]=integer(data,"vector_weight",0,100) if "vector_weight" in data else 50
            values["vector_minimum"]=integer(data,"vector_minimum",1,100) if "vector_minimum" in data else 8
            values["rerank"]=data.get("rerank") is True
            require(values["overlap"]<values["size"],"重叠字符数须小于段长")
            db.execute("""INSERT INTO system_settings VALUES('knowledge_settings',?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value""",(json.dumps(values),))
            return {"ok":True}
        if route=="system-settings" and method=="GET":
            try:
                endpoint=f"127.0.0.1:{resources.local_model_port()}"
            except ValueError as error:
                raise Problem(400,str(error)) from error
            return {"model":self.configured_model(),"model_endpoint":endpoint,
                    "deployment":"本机回环服务"}
        if route=="system-settings" and method=="POST":
            value=data.get("model")
            require(isinstance(value,str),"请填写正确的模型名")
            model=value.strip()
            require(not model or resources.valid_model(model),"仅可配置本地模型名称")
            db.execute("""INSERT INTO system_settings VALUES('ollama_model',?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value""",(model,))
            return {"ok":True}
        if method=="GET" and route=="managed-media":
            return result(db,"SELECT kind,target,file,source FROM managed_media ORDER BY kind,target")
        if method=="POST" and route=="managed-media":
            return self.register_media(data)
        if method=="POST" and route=="knowledge-office":
            kind=string(data,"format",10)
            payload=string(data,"base64",2_800_000)
            try:
                raw=base64.b64decode(payload,validate=True)
                require(len(raw)<=2*1024*1024,"Office 文件最多 2 MiB")
                return {"body":resources.extract_office(raw,kind)}
            except (ValueError,binascii.Error) as error:
                raise Problem(400,str(error)) from error
        if method=="POST" and route=="knowledge-extract":
            kind=string(data,"format",10)
            require(kind in ("txt","md","mdx","html","htm","csv"),"当前格式无法提取")
            try:
                text=resources.extract_document(string(data,"body",65000),kind)
            except ValueError as error:
                raise Problem(400,str(error)) from error
            return {"body":text}
        if method=="GET" and route=="knowledge-documents":
            rows=result(db,"""SELECT d.*, COALESCE(m.value,'legacy') AS scope,l.value AS locator FROM knowledge_documents d
                LEFT JOIN system_settings m ON m.key='knowledge_scope:'||d.id
                LEFT JOIN system_settings l ON l.key='knowledge_locator:'||d.id ORDER BY d.id DESC LIMIT 300""")
            for doc in rows:
                doc.update(json.loads(doc.pop("locator") or "{}"))
            return rows
        if method=="POST" and route=="knowledge-documents":
            require(data.get("reviewed") is True,"请确认文档已获授权并通过审校")
            scope=self.knowledge_scope(data)
            source=string(data,"source",320)
            if scope=="veterinary":
                require(data.get("authorized") is True,"专业资料需单独确认使用授权")
                reviewer=string(data,"reviewer",64)
                approval=string(data,"approval",120)
                require(len(source)+len(reviewer)+len(approval)+19<=320,"来源和审核记录总长超过限制")
                source+=f" · 审核教师：{reviewer} · 审核凭据：{approval}"
            locator={key:string(data,key,120) for key in ("chapter","pages") if data.get(key)}
            locator["review_status"]="已登记授权和审校"
            values=(string(data,"title"),source,string(data,"body",20000))
            if "id" in data:
                key=integer(data,"id")
                require(db.execute("UPDATE knowledge_documents SET title=?,source=?,body=? WHERE id=?",
                    (*values,key)).rowcount,"资料不存在",404)
            else:
                key=db.execute("INSERT INTO knowledge_documents(title,source,body) VALUES(?,?,?)",values).lastrowid
            db.execute("INSERT INTO system_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (f"knowledge_scope:{key}",scope))
            db.execute("INSERT INTO system_settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (f"knowledge_locator:{key}",json.dumps(locator,ensure_ascii=False)))
            return {"id":key}
        if method=="POST" and route=="job-profiles":
            values=self.job_values(data)
            if "id" in data:
                key=integer(data,"id")
                require(db.execute("UPDATE job_profiles SET title=?,source=?,summary=?,skills=?,module=?,category=? WHERE id=?",
                    (*values,key)).rowcount,"岗位资料不存在",404)
                return {"id":key}
            return {"id":db.execute("INSERT INTO job_profiles(title,source,summary,skills,module,category) VALUES(?,?,?,?,?,?)",values).lastrowid}
        if method=="POST" and route=="job-import":
            rows=data.get("items")
            require(isinstance(rows,list) and 1<=len(rows)<=100,"每批导入 1～100 个岗位")
            values=[self.job_values(row) for row in rows]
            db.executemany("INSERT INTO job_profiles(title,source,summary,skills,module,category) VALUES(?,?,?,?,?,?)",values)
            return {"count":len(values)}
        if method=="POST" and route=="extensions":
            entry=string(data,"entry",240)
            known=next((row for row in self.extension_entries() if row["entry"]==entry),None)
            require(known,"程序包入口未发现")
            db.execute("""INSERT INTO platform_extensions(title,room,entry) VALUES(?,?,?)
               ON CONFLICT(entry) DO UPDATE SET title=excluded.title""",
               (string(data,"title"),known["room"],entry))
            return {"ok":True}
        raise Problem(404,"资源接口不存在")

    def handle(self, method, route, data, cookie, setup_key):
        actor=self.actor(cookie)
        if route in ("me","login","setup","logout","password"):
            return self.account(method,route,data,actor,cookie,setup_key)
        require(actor,"请先登录",401)
        if route in ("assistant-threads","assistant-thread"):
            return assistant_service.routes(self, actor, method, route, data),None
        if self.demo_reviewer(actor):
            require(method=="GET" and route in ("device-progress","dashboard","resource-status"),
                    "验收体验账号仅开放观察与记录查看",403)
        if route in ("workflow-list","workflow-save","workflow-api"):
            return self.workflow(method,route,actor,data),None
        if route in ("resource-status","job-profiles","extensions","knowledge-history","knowledge-search","knowledge-documents","managed-media","system-settings","job-import","job-evidence","knowledge-settings","knowledge-extract","knowledge-office","demonstration-boot","model-usage","source-inventory"):
            return self.resource(method,route,actor,data),None
        if method=="GET" and route=="dashboard":
            return self.student_dashboard(actor),None
        if method=="GET" and route=="device-progress":
            return result(self.db, """SELECT kind,target,seconds FROM (
                SELECT kind,target,seconds,ROW_NUMBER() OVER (
                    PARTITION BY target ORDER BY CASE kind WHEN 'device-operation' THEN 2
                        WHEN 'device-practice' THEN 1 ELSE 0 END DESC,recorded DESC,rowid DESC
                ) AS rank FROM learning_events WHERE user_id=? AND kind IN ('device','device-practice','device-operation')
                ) WHERE rank=1""",(actor["id"],)),None
        if method=="POST" and route=="event":
            return self.event(actor,data),None
        if method=="POST" and route in ("attempt-start","attempt-action"):
            return self.attempt(actor,route,data),None
        require(actor["role"] in ("teacher","admin"),"此功能需要教师或管理员权限",403)
        if method=="GET" and route=="runtime-status":
            status=resources.runtime_metrics(Path(__file__).resolve().parent,*self.runtime_sample)
            self.runtime_sample=(time.monotonic(),time.process_time())
            return status,None
        if method=="GET" and route=="demonstration":
            return {"ok":True},None
        if method=="GET" and route=="teaching":
            payload=self.teacher_dashboard(actor)
            payload["parts"]=self.catalog
            payload["targets"]=self.exam_targets
            payload["anatomy_targets"]=self.assessment_options()
            if actor["role"]=="admin":
                payload["users"]=result(self.db,"SELECT id,username,name,role,active FROM users ORDER BY username")
                payload["reviews"]=result(self.db,"SELECT target,status,notes FROM resource_reviews ORDER BY target")
            return payload,None
        require(method=="POST","接口不存在",404)
        if route in ("courses","classes","enroll"):
            return self.course_and_class(route,actor,data),None
        if route in ("course-title","class-title","unenroll"):
            return self.update_classroom(route,actor,data),None
        if route=="device-lessons":
            return self.save_lesson(actor,data),None
        if route=="assignments":
            return self.create_assignment(actor,data),None
        if route=="publish":
            return self.publish(actor,data),None
        require(actor["role"]=="admin","此功能需要管理员权限",403)
        if route=="users":
            require(data.get("role") != "admin" or self.primary_admin(actor),"仅正式主管理员可创建管理员",403)
            created=self.add_user(data,string(data,"role",10))
            self.audit(actor,"新增账号",created["username"],created["role"])
            return dict(created),None
        if route in ("user-profile", "user-password-reset"):
            user_id=integer(data,"id")
            user=one(self.db,"SELECT username,role FROM users WHERE id=?",(user_id,))
            require(user,"用户不存在",404)
            require(not self.protected(user),"体验基础账号由平台保护",403)
            if user["role"]=="admin" and user_id!=actor["id"]:
                require(self.primary_admin(actor),"仅主管理员可管理其他管理员",403)
            if route=="user-profile":
                self.db.execute("UPDATE users SET name=? WHERE id=?",(string(data,"name",50),user_id))
                self.audit(actor,"修改账号姓名",user["username"])
            else:
                require(user_id!=actor["id"],"请从个人账户修改自己的密码")
                require(user["username"].lower() not in DEMO_IDENTITIES,"演示账号使用公共体验密码",403)
                salt=secrets.token_hex(16)
                hashed=password_hash(password(data),salt)
                self.db.execute("UPDATE users SET salt=?,password_hash=? WHERE id=?",(salt,hashed,user_id))
                self.db.execute("DELETE FROM sessions WHERE user_id=?",(user_id,))
                self.audit(actor,"重置账号密码",user["username"])
            return {"ok":True},None
        if route=="user-status":
            user_id=integer(data,"id")
            require(user_id!=actor["id"],"当前账户不能在使用中停用或更改角色")
            user=one(self.db,"SELECT role,username FROM users WHERE id=?",(user_id,))
            require(user,"用户不存在",404)
            require(not self.protected(user),"体验基础账号由平台保护",403)
            role=string(data,"role",10)
            if user["role"]=="admin" or role=="admin":
                require(self.primary_admin(actor),"仅主管理员可调整管理员身份",403)
            active=integer(data,"active",0,1)
            require(role in ROLES and (not self.demo or role!="admin"),"禁止分配该角色",403)
            if user["role"]=="teacher" and role!="teacher":
                require(not one(self.db,"SELECT 1 FROM courses WHERE teacher_id=?",(user_id,)),
                        "该教师还有负责的课程")
            if user["role"]=="student" and role!="student":
                require(not one(self.db,"SELECT 1 FROM enrollment WHERE student_id=?",(user_id,)),
                        "该学生仍在班级名单中")
            self.db.execute("UPDATE users SET active=?,role=? WHERE id=?",(active,role,user_id))
            self.db.execute("DELETE FROM sessions WHERE user_id=?",(user_id,))
            self.audit(actor,"调整账号状态或角色",str(user_id),role+" / "+("启用" if active else "停用"))
            return {"ok":True},None
        if route=="resource-review":
            target=string(data,"target",40)
            require(target in self.manifest["device_names"],"设备母件无效")
            status=string(data,"status",20)
            require(status in ("draft","reviewed","measured"),"状态无效")
            self.db.execute("""INSERT INTO resource_reviews VALUES(?,?,?,?)
                ON CONFLICT(target) DO UPDATE SET status=excluded.status,notes=excluded.notes,editor=excluded.editor""",
                (target,status,string(data,"notes",800),actor["id"]))
            return {"ok":True},None
        raise Problem(404,"接口不存在")
