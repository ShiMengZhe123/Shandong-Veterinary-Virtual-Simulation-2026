"""Independent hospital worker authenticated by the local teaching portal."""
import argparse
import json
import os
from contextlib import closing
from functools import partial
from pathlib import Path
import sqlite3
import sys
from threading import Thread, Lock
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "统一教学门户")]
from start_platform import project_path, write_state
import server
from teaching import Teaching, Problem


class HospitalTeaching(Teaching):
    def __init__(self, db, identity, *, demo):
        super().__init__(db, server.MANIFEST, server.MANIFEST["assessment_parts"], demo=demo)
        self.cookie_name = "smartedu_demo_session" if demo else "smartedu_session"
        self.identity = identity
        self.has_policy = bool(identity.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='admin_policy'").fetchone())

    def sync_users(self):
        if self.demo:
            return
        users = self.identity.execute("SELECT username,name,role,active FROM users").fetchall()
        self.db.executemany("""INSERT INTO users(username,name,role,active,salt,password_hash)
            VALUES(?,?,?,?,'','') ON CONFLICT(username) DO UPDATE SET
            name=excluded.name,role=excluded.role,active=excluded.active
            WHERE (users.name,users.role,users.active)<>(excluded.name,excluded.role,excluded.active)""",
            (tuple(row) for row in users))

    def actor(self, cookie):
        from http.cookies import CookieError, SimpleCookie
        from teaching import now, token_hash
        cookies = SimpleCookie()
        try:
            cookies.load(cookie or "")
        except CookieError:
            return None
        token = cookies.get(self.cookie_name)
        if not token or len(token.value) != 43:
            return None
        user = self.identity.execute("""SELECT u.username,u.name,u.role FROM sessions s
            JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.active=1""",
            (token_hash(token.value), now())).fetchone()
        if not user:
            return None
        policy=self.identity.execute("""SELECT restrictions FROM admin_policy p JOIN users u ON p.user_id=u.id
            WHERE u.username=?""",(user["username"],)).fetchone() if self.has_policy else None
        if policy and "hospital" in json.loads(policy[0]):
            return None
        # An already synchronized user needs no SQLite write for normal reads.
        actor = self.db.execute("SELECT id,username,name,role FROM users WHERE username=?",
                                (user["username"],)).fetchone()
        if not actor or (actor["name"], actor["role"]) != (user["name"], user["role"]):
            self.sync_users()
            actor = self.db.execute("SELECT id,username,name,role FROM users WHERE username=?",
                                    (user["username"],)).fetchone()
        return actor

    def handle(self, method, route, data, cookie, setup_key):
        if route.startswith("admin-") or route in ("system-settings","source-inventory") and self.demo:
            raise Problem(403,"管理操作请使用统一门户")
        if route in ("login", "setup", "logout", "password", "users", "user-status", "user-profile", "user-password-reset"):
            raise Problem(403, "请在统一门户管理登录和账号")
        actor=self.actor(cookie)
        if actor and self.has_policy:
            row=self.identity.execute("SELECT restrictions FROM admin_policy JOIN users ON users.id=user_id WHERE username=?",(actor["username"],)).fetchone()
            denied=json.loads(row[0]) if row else []
            if (method=="POST" and "edit" in denied or
                    "classes" in denied and route in ("courses","classes","course-title","class-title","enroll","unenroll","teaching") or
                    "tasks" in denied and route in ("teaching","assignments","publish","attempt-start","attempt-action")):
                raise Problem(403,"当前账号无此权限")
        if route in ("teaching", "enroll"):
            actor = self.actor(cookie)
            if actor and actor["role"] in ("admin", "teacher"):
                self.sync_users()
        return super().handle(method, route, data, cookie, None)


class HospitalHandler(server.Handler):
    def permitted(self, path):
        if path.startswith(("/api/","/assets/")) and path!="/api/hospital-service":
            with self.lock:
                actor=self.teaching.actor(self.headers.get("Cookie"))
                if not actor:
                    return False
                if not self.teaching.has_policy:
                    return True
                identity=self.teaching.identity
                row=identity.execute("SELECT restrictions FROM admin_policy JOIN users ON users.id=user_id WHERE username=?",(actor["username"],)).fetchone()
                denied=json.loads(row[0]) if row else []
                if "edit" in denied and self.command=="POST":
                    return False
                if "studio" in denied and path.startswith(("/api/teaching/assistant-","/api/teaching/knowledge-","/api/teaching/workflow-")):
                    return False
                if path.startswith("/assets/") and actor["role"]!="admin":
                    return not identity.execute("SELECT 1 FROM admin_material WHERE id=? AND published=0",(path,)).fetchone()
        return True

    def do_POST(self):
        if not self.permitted(urlsplit(self.path).path):
            return self.reply(403,{"error":"当前账号无权操作"})
        super().do_POST()

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.permitted(path):
            return self.reply(403,{"error":"当前账号无权访问"})
        if path == "/api/hospital-service":
            if self.same_origin():
                return self.reply(200, {"service": "smartedu-hospital", "instance": self.server.instance})
            return self.send_error(403)
        if path in ("/", "/index.html"):
            with self.lock:
                actor = self.teaching.actor(self.headers.get("Cookie"))
            if not actor:
                self.send_response(302)
                self.send_header("Location", self.server.portal)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        if path == "/api/teaching/me" and self.same_origin():
            with self.lock:
                actor = self.teaching.actor(self.headers.get("Cookie"))
                user = dict(actor) if actor else None
                if self.teaching.demo_reviewer(actor):
                    user["role"] = "reviewer"
            return self.reply(200, {"user": user, "setup": False, "portal": self.server.portal,
                                    "demo": self.teaching.demo})
        super().do_GET()


def serve():
    parser = argparse.ArgumentParser()
    parser.add_argument("identity", type=Path)
    parser.add_argument("portal_port", type=int)
    parser.add_argument("instance")
    parser.add_argument("ready_file", type=Path)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--business-db", type=Path)
    args = parser.parse_args()
    identity = project_path(args.identity)
    if args.demo:
        path = identity
    else:
        from shutil import copyfile
        archive = server.ROOT / "data" / "learning.sqlite"
        path = project_path(args.business_db)
        if path.name not in ("platform-learning.sqlite", "hospital-test.sqlite"):
            parser.error("医院业务库必须使用统一入口指定的文件名")
        if not path.exists():
            stage = project_path(path.with_suffix(".tmp"))
            copyfile(project_path(archive), stage)
            stage.replace(path)
    with closing(sqlite3.connect(identity.as_uri()+"?mode=ro", uri=True, check_same_thread=False)) as auth:
        auth.row_factory = sqlite3.Row
        with closing(server.open_records(path, platform=True)) as db:
            teaching = HospitalTeaching(db, auth, demo=args.demo)
            handler = partial(HospitalHandler, db=db, lock=Lock(), writable=True, teaching=teaching)
            with server.SimulationServer(("127.0.0.1", 0), handler) as service:
                service.instance = args.instance
                service.portal = f"http://127.0.0.1:{args.portal_port}/portal/"
                write_state(args.ready_file, {"port": service.server_port, "instance": args.instance, "pid": os.getpid()})

                def stop_with_portal():
                    sys.stdin.buffer.read()
                    service.shutdown()

                Thread(target=stop_with_portal, daemon=True).start()
                service.serve_forever()


if __name__ == "__main__":
    serve()
