"""Draft school-side data exchange. Writes only to the isolated exchange store."""
from contextlib import closing
import hashlib
import json
import sqlite3
from datetime import datetime, timezone

from start_platform import project_path

KINDS = {
    "users": ("external_id","display_name","role"),
    "teachers": ("external_id","display_name","department"),
    "classes": ("external_id","title","teacher_id"),
    "tasks": ("external_id","title","class_id","subject"),
    "statistics": ("external_id","task_id","learner_id","subject","score","completed"),
    "system": ("external_id","name","version"),
}
SUBJECTS = {"iot","pharma","hospital"}
LINKS = {"classes":(("teacher_id","teachers"),),"tasks":(("class_id","classes"),),
         "statistics":(("task_id","tasks"),("learner_id","users"))}


def valid_id(value):
    return isinstance(value,str) and 1<=len(value)<=64 and value.isascii() and value.replace("-","").replace("_","").isalnum()


class SchoolExchange:
    def __init__(self,path):
        self.path=project_path(path)

    def handle(self,method,kind,body,actor,key):
        if actor["role"] not in ("admin","teacher"):
            raise PermissionError("校级模拟交换仅限教师或管理员")
        if kind not in KINDS:
            raise LookupError("未知校级数据类别")
        with closing(sqlite3.connect(self.path,timeout=5)) as db,db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS exchange_records (
                    kind TEXT, external_id TEXT, data TEXT, PRIMARY KEY(kind,external_id));
                CREATE TABLE IF NOT EXISTS exchange_receipts (
                    idempotency_key TEXT PRIMARY KEY, digest TEXT, response TEXT,
                    actor INTEGER, created TEXT, kind TEXT);
            """)
            if method=="GET":
                rows=[json.loads(row[0]) for row in db.execute(
                    "SELECT data FROM exchange_records WHERE kind=? ORDER BY external_id LIMIT 500",(kind,))]
                return {"protocol":"project-school-sandbox-v1","kind":kind,"items":rows}
            if method!="POST" or not valid_id(key):
                raise ValueError("须提供合法的 Idempotency-Key 请求头")
            records=body.get("records")
            if not isinstance(records,list) or not 1<=len(records)<=100:
                raise ValueError("每批须提供 1～100 条 records")
            ids=set()
            for row in records:
                if not isinstance(row,dict) or set(row)!=set(KINDS[kind]) or not valid_id(row.get("external_id")):
                    raise ValueError("字段或外部 ID 无效")
                external_id=row["external_id"]
                if external_id in ids:
                    raise ValueError("同批外部 ID 重复")
                ids.add(external_id)
                for name,value in row.items():
                    if name=="score":
                        if type(value) not in (int,float) or not 0<=value<=100:
                            raise ValueError("成绩必须在 0～100")
                    elif name=="completed":
                        if type(value) is not bool:
                            raise ValueError("完成状态须为布尔值")
                    elif not isinstance(value,str) or not 1<=len(value.strip())<=100:
                        raise ValueError(f"{name} 须为 1～100 字")
                if "subject" in row and row["subject"] not in SUBJECTS:
                    raise ValueError("专业标识无效")
                if kind=="users" and row["role"] not in ("student","teacher","admin"):
                    raise ValueError("角色无效")
            digest=hashlib.sha256(json.dumps([kind,records],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            db.execute("BEGIN IMMEDIATE")
            seen=db.execute("SELECT digest,response FROM exchange_receipts WHERE idempotency_key=?",(key,)).fetchone()
            if seen:
                if seen[0]!=digest:
                    raise FileExistsError("幂等键对应的原请求内容不同")
                return {**json.loads(seen[1]),"replay":True}
            for row in records:
                for field,target_kind in LINKS.get(kind,()):
                    target=db.execute("SELECT data FROM exchange_records WHERE kind=? AND external_id=?",
                                      (target_kind,row[field])).fetchone()
                    if not target:
                        raise ValueError(f"{field} 引用的对象不存在")
                    if kind=="statistics" and field=="task_id" and json.loads(target[0])["subject"]!=row["subject"]:
                        raise ValueError("成绩专业与任务专业不匹配")
                db.execute("INSERT INTO exchange_records VALUES (?,?,?) ON CONFLICT(kind,external_id) "
                           "DO UPDATE SET data=excluded.data",(kind,row["external_id"],json.dumps(row,ensure_ascii=False)))
            response={"protocol":"project-school-sandbox-v1","kind":kind,"accepted":len(records),"replay":False}
            db.execute("INSERT INTO exchange_receipts VALUES (?,?,?,?,?,?)",
                       (key,digest,json.dumps(response),actor["id"],datetime.now(timezone.utc).isoformat(),kind))
            return response
