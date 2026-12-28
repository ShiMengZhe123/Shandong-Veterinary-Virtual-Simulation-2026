"""Loopback gateway for the teacher review tunnel."""
import csv
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

WORK = Path(__file__).resolve().parent
ROOT = WORK.parents[2]
PORTAL = ROOT / "01_软件系统" / "统一教学门户"
BACKEND = int(os.environ.get("SMARTEDU_REVIEW_BACKEND", "18790"))
GATEWAY = int(os.environ.get("SMARTEDU_REVIEW_PORT", "18791"))
PUBLIC = sys.argv[1].lower()
PUBLIC_REVIEW = bool(re.fullmatch(r"[a-z0-9.-]+\.cpolar\.(?:cn|top|io|com)", PUBLIC))
if not PUBLIC_REVIEW and PUBLIC != f"127.0.0.1:{GATEWAY}":
    raise SystemExit("Invalid review host")
ORIGIN = ("https://" if PUBLIC_REVIEW else "http://") + PUBLIC
HOSPITAL_PREFIX = "/review-hospital"
HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
               "te", "trailer", "transfer-encoding", "upgrade", "server", "date", "strict-transport-security"}
REQUEST_HEADERS = {"cookie", "accept", "accept-language", "content-type", "range", "if-range",
                   "if-none-match", "if-modified-since"}

PUBLIC_PORTAL_FILES = {
    "/portal/business.js",
    "/portal/admin.js", "/portal/admin.css",
    "/portal/basic-video.js", "/portal/rfid-lab.js", "/portal/rfid-lab.css",
    "/portal/", "/portal/app.js", "/portal/theme.css", "/portal/model-view.js",
    "/portal/course-graph.js", "/portal/graph-data.json", "/portal/careers",
    "/portal/careers.js", "/portal/teach-media", "/portal/teach-media.js", "/portal/teach-media.css",
    "/portal/studio", "/portal/studio.js",
}
PUBLIC_HOSPITAL_FILES = {
    "index.html", "asset_manifest.json", "anatomy.js", "assistant.js", "demo-archive.js",
    "demonstration.js", "device-detail.js", "device-operation.js", "devices.js",
    "display-names.js", "display-names.zh-CN.json", "equipment-view.js", "guide-face.js",
    "hospital-doors.js", "hospital.js", "learning.js", "login.js", "main.js", "phase-six.css",
    "platform.css", "portal.js", "roaming-view.js", "scene-characters.js", "style.css", "wayfinding.js",
}
ACCOUNT_OPERATIONS = {"users", "user-profile", "user-password-reset", "user-status"}
PUBLIC_TEACHING_APIS = {
    "me", "login", "logout", "dashboard", "device-progress", "event", "attempt-start",
    "attempt-action", "runtime-status", "demonstration", "resource-status", "job-profiles",
    "device-lessons", "assignments", "teaching", "publish", "assistant-ask", "assistant-threads",
    "assistant-thread", "knowledge-search", "workflow-list", "workflow-api", "workflow-save",
    "courses", "classes", "course-title", "class-title", "enroll", "unenroll",
    "admin-settings", "admin-class", "admin-reports", "admin-resources", "admin-terminals",
    "admin-policy", "admin-revoke", "admin-resource", "admin-ai", "admin-model", "model-usage",
    "admin-import", "admin-backup", "class-delete", "materials", "terminal-heartbeat",
    "admin-overview", "admin-users", "admin-classes", "admin-logs",
    "users", "user-profile", "user-password-reset", "user-status",
}
PUBLIC_COURSE_FILES = {
    "/portal/source/android-probe",
    "/portal/source/android-probe-reader",
    "/portal/source/android-settings",
    "/portal/source/android-manifest",
    "/portal/source/android-network",
    "/portal/source/android-display-data",
    "/portal/source/python-video", "/portal/source/android-inspection", "/portal/source/android-labels",
    "/portal/source/csharp-business",
    "/portal/source/iot-device-designer-video", "/portal/source/python-integrated",
    "/portal/source/python-specialty", "/portal/source/csharp-guide", "/portal/source/java-guide",
    "/portal/source/android-guide", "/portal/source/android-rfid-guide", "/portal/source/android-apk",
    "/portal/source/android-wsn-template", "/portal/source/android-demo-video",
    "/portal/source/remote-class-demo", "/portal/source/python-client",
    "/portal/source/csharp-client", "/portal/source/csharp-project", "/portal/source/csharp-database",
    "/portal/source/csharp-winforms", "/portal/source/java-client", "/portal/source/java-basics",
    "/portal/source/java-concurrency", "/portal/source/android-ui", "/portal/source/android-fundamentals",
    "/portal/source/android-client", "/portal/source/android-wsn-panel", "/portal/source/android-rfid-lesson",
    "/portal/source/android-rfid-editor", "/portal/source/android-topology", "/portal/source/android-log",
    "/portal/source/android-build",
}
PUBLIC_IOT_APIS = {
    "rfid-bench", "business",
    "catalog", "classes", "projects", "tasks", "practice-reports", "resources", "classroom-clients",
    "run", "save-practice", "topology-run", "device", "project", "publish", "remove-task", "feedback", "submit",
    "code", "classroom", "classroom-student", "classroom-class", "classroom-review", "my-learning",
}
PUBLIC_PHARMA_APIS = {
    "course", "records", "policy-learners", "policy", "start", "action", "save", "control",
    "diagnosis", "abandon", "knowledge",
}

def review_route(target, command):
    raw = target.path
    path = unquote(raw, errors="strict")
    if any(ord(char) < 32 or char in "\\\\%?#" for char in path):
        return False
    if any(part in (".", "..") for part in path.split("/")) or "//" in path:
        return False
    suffix = Path(path).suffix.lower()
    if raw != quote(path, safe="/-_.~"):
        return False
    if path.startswith(HOSPITAL_PREFIX + "/"):
        return path.removeprefix(HOSPITAL_PREFIX + "/") == "index.html" and command != "POST"
    if path == "/index.html":
        return command != "POST" and target.query in ("tool=assistant", "tool=accounts")
    if path in PUBLIC_PORTAL_FILES or path in ("/", "/portal/enter-hospital"):
        return command != "POST"
    if path[1:] in PUBLIC_HOSPITAL_FILES:
        return command != "POST"
    if path.startswith("/assets/"):
        return command != "POST" and suffix in {".glb", ".jpg", ".jpeg", ".png", ".webp", ".wav", ".mp3", ".webm", ".mp4", ".vtt", ".json"}
    if path.startswith("/vendor/"):
        return command != "POST" and suffix in {".js", ".wasm"}
    if path.startswith("/pharma/"):
        return command != "POST" and (path == "/pharma/" or suffix in {".js", ".css", ".glb", ".vtt", ".mp4", ".webm"})
    if re.fullmatch(r"/portal/basic-video/e0[1-6]-[0-9]{2}\.webm", path):
        return command in ("GET", "HEAD")
    if path in PUBLIC_COURSE_FILES:
        return command != "POST"
    if re.fullmatch(r"/portal/review-models/(catalog|[0-9]{1,4}\.(glb|png))", path):
        return command == "GET"
    if path.startswith("/portal/model/"):
        return command != "POST" and path.removeprefix("/portal/model/") in {"d02-01", "d02-02", "pharma-worker"}
    if path.startswith("/api/teaching/"):
        route = path.removeprefix("/api/teaching/")
        return route in PUBLIC_TEACHING_APIS and (route not in ACCOUNT_OPERATIONS or command == "POST")
    if path.startswith("/api/iot/"):
        route = path.removeprefix("/api/iot/")
        return route in PUBLIC_IOT_APIS or command != "POST" and route.startswith("practice-reports/")
    if path.startswith("/api/pharma/"):
        return path.removeprefix("/api/pharma/") in PUBLIC_PHARMA_APIS
    if path.startswith("/api/teach-media/"):
        route = path.removeprefix("/api/teach-media/")
        if route == "live/frame":
            return command in ("GET","POST")
        if route in ("live/start","live/stop"):
            return command == "POST"
        return route in {"catalog", "upload"} or route.startswith(("file/", "download/", "manage/"))
    if path.startswith("/api/school-sandbox/"):
        return command == "GET" and path.removeprefix("/api/school-sandbox/") in {
            "users","teachers","classes","tasks","statistics","system"}
    if path.startswith("/api/studio/"):
        return path.removeprefix("/api/studio/") in {
            "catalog","documents","document-import","document-update","document-delete",
            "save","load","recall","run","history","reset"}
    return path in {"/api/action", "/api/mode", "/api/records", "/api/guide-speech"}

class ReviewHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Do not persist request paths: teaching share URLs can contain access keys.
        if fmt == '"%s" %s %s':
            super().log_message("%s %s", self.command, args[1])

    def finish_empty(self, status, headers=()):
        self.send_response(status)
        for key, value in headers:
            self.send_header(key, value)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    def proxy(self):
        target = urlsplit(self.path)
        path = target.path
        host = self.headers.get("Host", "").lower()
        origin = self.headers.get("Origin")
        scheme = self.headers.get("X-Forwarded-Proto", "").lower()
        if host != PUBLIC or target.scheme or target.netloc or not path.startswith("/"):
            return self.finish_empty(421)
        if PUBLIC_REVIEW and scheme == "http":
            return self.finish_empty(308, (("Location", ORIGIN + self.path),))
        if origin not in (None, ORIGIN) or self.headers.get("Sec-Fetch-Site") == "cross-site" and self.command == "POST":
            return self.finish_empty(403)
        if PUBLIC_REVIEW:
            try:
                allowed = review_route(target, self.command)
            except (UnicodeError, ValueError):
                allowed = False
            if not allowed:
                return self.finish_empty(404)
        if self.headers.get("Transfer-Encoding"):
            return self.finish_empty(400)
        try:
            size = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return self.finish_empty(400)
        if size < 0 or size > 100 * 1024 * 1024:
            return self.finish_empty(413)
        if self.command == "POST" and origin != ORIGIN:
            return self.finish_empty(403)
        payload = self.rfile.read(size) if size else None
        teaching_route = path.removeprefix("/api/teaching/")
        if PUBLIC_REVIEW and teaching_route in ACCOUNT_OPERATIONS:
            if self.command != "POST" or not path.startswith("/api/teaching/"):
                return self.finish_empty(404)
            try:
                data = json.loads(payload or b"")
                # The backend also checks reserved identities by username and role.
                if not isinstance(data, dict):
                    return self.finish_empty(400)
                if teaching_route in ("users", "user-status") and data.get("role") not in ("teacher", "student"):
                    return self.finish_empty(403)
                if teaching_route != "users" and (type(data.get("id")) is not int or data["id"] <= 0):
                    return self.finish_empty(403)
            except (KeyError, OSError, ValueError, TypeError):
                return self.finish_empty(400)
        port = BACKEND
        upstream = self.path
        referer = urlsplit(self.headers.get("Referer", ""))
        hospital_page = referer.netloc == PUBLIC and referer.path.startswith(HOSPITAL_PREFIX + "/")
        explicit_hospital = path.startswith(HOSPITAL_PREFIX + "/")
        if explicit_hospital or hospital_page and (path.startswith(("/api/teaching/", "/assets/", "/vendor/")) or
                path in ("/asset_manifest.json", "/api/action", "/api/mode", "/api/records", "/api/guide-speech")):
            try:
                state = json.loads((WORK / f"hospital-{BACKEND}.json").read_text(encoding="utf-8"))
                port = state["port"]
                if type(port) is not int or port <= 1024 or port in (BACKEND, GATEWAY, 4048):
                    raise ValueError("Invalid hospital port")
            except (OSError, ValueError, KeyError):
                return self.finish_empty(503)
            if explicit_hospital:
                upstream = self.path[len(HOSPITAL_PREFIX):]
        headers = {key: value for key, value in self.headers.items() if key.lower() in REQUEST_HEADERS}
        if path in ("/api/teach-media/live/frame","/api/teach-media/live/stop") and self.command == "POST":
            headers["X-Class-Stream"] = self.headers.get("X-Class-Stream", "")
        headers["Host"] = f"127.0.0.1:{port}"
        if origin:
            headers["Origin"] = f"http://127.0.0.1:{port}"
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
        started = False
        try:
            conn.request(self.command, upstream, body=payload, headers=headers)
            result = conn.getresponse()
            location = result.getheader("Location")
            if location:
                dest = urlsplit(location)
                if dest.hostname in ("127.0.0.1", "localhost"):
                    stem = "" if dest.port == BACKEND else HOSPITAL_PREFIX
                    location = stem + dest.path + ("?" + dest.query if dest.query else "") + ("#" + dest.fragment if dest.fragment else "")
            replacement = None
            if PUBLIC_REVIEW and self.command == "GET" and result.status == 200:
                if path in ("/portal/", HOSPITAL_PREFIX + "/index.html", "/portal/careers", "/portal/studio") or path == "/index.html":
                    replacement = result.read().replace(
                        b"</head>", b'<style>#remote-render-link{display:none!important}</style></head>', 1
                    )
            if PUBLIC_REVIEW and path == "/portal/" and replacement:
                replacement = replacement.replace(
                    "统一账号与物联网班级管理".encode("utf-8"),
                    "账号与班级管理（验收演示）".encode("utf-8"), 1
                )
            if PUBLIC_REVIEW and path == "/api/iot/code" and result.status == 200:
                catalog = json.loads(result.read())
                replacement = json.dumps(
                    [entry for entry in catalog if entry["url"] in PUBLIC_COURSE_FILES],
                    ensure_ascii=False,
                ).encode()
            if path.endswith("/api/teaching/me") and result.status == 200:
                value = json.loads(result.read())
                if isinstance(value.get("demo"), dict):
                    value.pop("demo")
                if port != BACKEND:
                    value["portal"] = "/portal/"
                if PUBLIC_REVIEW:
                    value["reviewAccounts"] = True
                    value["reviewModels"] = True
                replacement = json.dumps(value, ensure_ascii=False).encode()
            # Only compress complete static responses. Preserve byte ranges for media.
            compressible = (
                PUBLIC_REVIEW and self.command == "GET" and result.status == 200
                and replacement is None and not self.headers.get("Range")
                and not result.getheader("Content-Encoding")
                and path.endswith((".glb", ".js", ".css", "/graph-data.json", "/display-names.zh-CN.json"))
                and 4096 <= int(result.getheader("Content-Length", "0")) <= 40 * 1024 * 1024
            )
            accepts_gzip = "gzip" in {v.strip().lower() for v in self.headers.get("Accept-Encoding", "").split(",")}
            if compressible and accepts_gzip:
                replacement = gzip.compress(result.read(), compresslevel=3, mtime=0)
            self.send_response(result.status)
            started = True
            for key, value in result.getheaders():
                name = key.lower()
                if name in HOP_HEADERS or name == "content-length" and replacement is not None:
                    continue
                if compressible and accepts_gzip and name in ("etag", "accept-ranges", "content-md5"):
                    continue
                if name == "location":
                    value = location
                if PUBLIC_REVIEW and name == "set-cookie":
                    if "secure" not in {part.strip().lower() for part in value.split(";")[1:]}:
                        value += "; Secure"
                self.send_header(key, value)
            if compressible:
                self.send_header("Vary", "Accept-Encoding")
                if accepts_gzip:
                    self.send_header("Content-Encoding", "gzip")
            if replacement is not None:
                self.send_header("Content-Length", str(len(replacement)))
            self.send_header("Strict-Transport-Security", "max-age=86400")
            self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                if replacement is not None:
                    self.wfile.write(replacement)
                else:
                    shutil.copyfileobj(result, self.wfile, length=128 * 1024)
        except (ConnectionError, TimeoutError, http.client.HTTPException, ValueError):
            if not started:
                self.finish_empty(502)
        finally:
            conn.close()

    do_GET = do_HEAD = do_POST = proxy

def model_catalog(project_path):
    evidence = ROOT / "07_测试验收/本轮证据/三维交付"
    pictures = json.loads(project_path(evidence / "图形界面打开记录.json").read_text(encoding="utf-8-sig"))
    views = {row["name"]: row["picture"] for row in pictures["scenes"] if row["scene"]}
    catalog = []
    files = {}
    with project_path(evidence / "同名配套与回读结果.csv").open(encoding="utf-8-sig", newline="") as source:
        for index, row in enumerate(csv.DictReader(source)):
            title = row["中文配套"]
            group, name = title.split("/", 1)
            subject = "hospital"
            if group == "物联网设备":
                subject = "iot"
            elif group in ("药学工艺设备", "制药角色", "制药教学部件", "药物制剂工厂"):
                subject = "pharma"
            model = project_path(ROOT / row["运行模型"])
            if model.suffix.lower() != ".glb" or model.relative_to(ROOT).parts[0] not in ("01_软件系统", "02_三维模型"):
                raise ValueError("三维资源索引路径异常")
            key = f"{index}.glb"
            files[key] = (subject, model, row["运行模型散列"])
            view = None
            if title in views:
                image = project_path(evidence / views[title])
                if image.parent != evidence or image.suffix != ".png":
                    raise ValueError("视口图片路径异常")
                view = f"{index}.png"
                files[view] = (subject, image, None)
            catalog.append(dict(subject=subject, group=group, name=name, file=key, view=view,
                                meshes=int(row["网格总数"]), named=int(row["已命名网格"]),
                                frames=int(row["关键帧"]), materials=row["材质节点数量差异"],
                                sha256=row["运行模型散列"]))
    return catalog, files


def run_backend():
    sys.path.insert(0, str(PORTAL))
    import launch
    # Keep demo runtime files apart from the existing local demo instance.
    work = WORK / "runtime"
    work.mkdir(exist_ok=True)
    launch.WORK = work
    original = launch.HospitalWorker
    def worker(identity, portal_port, demo, runtime, business_path):
        return original(identity, portal_port, demo, WORK, business_path)
    launch.HospitalWorker = worker
    resume = os.environ.get("SMARTEDU_RESUME_DEMO")
    sys.argv = [str(PORTAL / "launch.py"), "--demo", "--port", str(BACKEND)]
    if resume:
        sys.argv.extend(("--resume-demo", resume))
    class ReviewTeaching(launch.PortalTeaching):
        local_registration=False

        def session(self, user):
            if user["role"]=="admin" and user["username"] not in ("admin01","review_admin"):
                raise launch.Problem(403, "请使用学校体验管理员账号")
            if user["role"] not in ("teacher","student","admin"):
                raise launch.Problem(403, "体验环境仅开放教学身份")
            return super().session(user)

        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            if resume:
                config=json.loads((WORK/"review-admin.json").read_text(encoding="utf-8"))
                for account in config["accounts"]:
                    if account["username"]=="admin01":
                        existing=self.db.execute("SELECT role FROM users WHERE username='admin01'").fetchone()
                        if existing and existing[0]!="admin":
                            raise RuntimeError("体验账号重名，保留已有数据")
                        if not existing:
                            self.db.execute("INSERT INTO users(username,name,role,salt,password_hash) VALUES(?,?,'admin',?,?)",
                                ("admin01",account["displayName"],account["salt"],account["passwordHash"]))

        def seed_demo(self):
            super().seed_demo()
            hashes = json.loads((WORK / "review-account-hashes.json").read_text(encoding="utf-8"))
            with self.db:
                self.db.executemany("UPDATE users SET salt=?, password_hash=? WHERE username=?", hashes)
                config_path = WORK / "review-admin.json"
                if config_path.is_file():
                    config = json.loads(config_path.read_text(encoding="utf-8"))
                    for account in config.get("accounts", [config]):
                        self.db.execute("INSERT INTO users(username,name,role,salt,password_hash) VALUES(?,?,'admin',?,?)",
                                        (account["username"], account["displayName"], account["salt"], account["passwordHash"]))

    catalog, files = model_catalog(launch.project_path)

    class ReviewPortal(launch.Portal):
        def do_GET(self):
            path = urlsplit(self.path).path
            prefix = "/portal/review-models/"
            if not path.startswith(prefix):
                return super().do_GET()
            if not self.teaching.demo or not self.same_origin():
                return self.send_error(403)
            key = path.removeprefix(prefix)
            with self.lock:
                actor = self.teaching.actor(self.headers.get("Cookie"))
                if not actor:
                    return self.reply(401, {"error": "请登录后查看三维成果"})
                denied = launch.admin_service.restrictions(self.db, actor)
                unpublished = {row[0] for row in self.db.execute("SELECT id FROM admin_material WHERE published=0")}
                if actor["role"] == "admin":
                    unpublished.clear()
            def visible(item):
                subject, model, _ = files[item]
                return subject not in denied and not any(url.endswith("/" + model.name) for url in unpublished)
            if key == "catalog":
                return self.reply(200, [row for row in catalog if visible(row["file"])])
            if key not in files or not visible(key.split(".")[0] + ".glb"):
                return self.send_error(404)
            _, asset, digest = files[key]
            try:
                data = launch.project_path(asset).read_bytes()
            except (ValueError, OSError):
                return self.send_error(404)
            if digest and (data[:4] != b"glTF" or hashlib.sha256(data).hexdigest() != digest):
                return self.send_error(409)
            self.send_response(200)
            self.send_header("Content-Type", "model/gltf-binary" if digest else "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

    launch.Portal = ReviewPortal
    launch.PortalTeaching = ReviewTeaching
    launch.main()

if len(sys.argv) > 2 and sys.argv[2] == "--backend":
    run_backend()
elif len(sys.argv) > 2 and sys.argv[2] == "--reuse-backend":
    with ThreadingHTTPServer(("127.0.0.1", GATEWAY), ReviewHandler) as gateway:
        gateway.serve_forever()
else:
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               TEMP=str(WORK), TMP=str(WORK))
    with (WORK / "portal.log").open("ab") as log:
        backend = subprocess.Popen([sys.executable, "-B", __file__, PUBLIC, "--backend"],
                                   cwd=PORTAL, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(70):
                if backend.poll() is not None:
                    raise RuntimeError("Portal worker exited")
                probe = http.client.HTTPConnection("127.0.0.1", BACKEND, timeout=1)
                try:
                    probe.request("GET", "/api/platform-health")
                    response = probe.getresponse()
                    if response.status == 200 and json.loads(response.read())["demo"] is True:
                        break
                except (OSError, ValueError, http.client.HTTPException):
                    time.sleep(.2)
                finally:
                    probe.close()
            else:
                raise RuntimeError("Portal health check failed")
            with ThreadingHTTPServer(("127.0.0.1", GATEWAY), ReviewHandler) as gateway:
                gateway.serve_forever()
        finally:
            if backend.poll() is None:
                backend.terminate()
                backend.wait(timeout=8)
