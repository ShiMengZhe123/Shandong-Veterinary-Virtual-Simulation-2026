import argparse
import base64
import os
import subprocess
import errno
import json
import socket
import secrets
import sqlite3
import webbrowser
from contextlib import closing
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener
from uuid import UUID

from teaching import Problem, Teaching, now, require, integer, string
from resources import LocalGeneration, installed_models
import workflows
import assistant_service

ROOT = Path(__file__).resolve().parent
MANIFEST = json.loads((ROOT / "web" / "asset_manifest.json").read_text(encoding="utf-8"))
ANATOMY_LAYERS = ROOT / "web/assets/anatomy/layers.json"
if ANATOMY_LAYERS.is_file():
    additional_layers = json.loads(ANATOMY_LAYERS.read_text(encoding="utf-8"))
    for species, layers in MANIFEST["anatomy"].items():
        for layer in layers:
            if not layer.get("file") and layer["id"] in additional_layers.get(species, {}):
                layer.update(additional_layers[species][layer["id"]])
ASSET = MANIFEST["asset_id"]
SCALE_INSTANCES = {room["id"]: room["scale_instance"]["id"]
                   for room in MANIFEST["rooms"] if "scale_instance" in room}
WEIGHT_GRAMS = 12600
APP_HEADER = "X-Pet-Hospital-Simulation"
RELEASE_HEADER = "X-Pet-Hospital-Release"
APP_RELEASE = "phase-6-delivery"
TRANSITIONS = {"select": (None, "selected"), "zero": ("selected", "zeroed"),
               "weigh": ("zeroed", "weighed"), "save": ("weighed", "saved")}

RUNS_SCHEMA = """CREATE TABLE runs(
    id TEXT PRIMARY KEY, room TEXT NOT NULL, asset TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('selected','zeroed','weighed','saved')),
    weight_grams INTEGER, saved_at TEXT)"""


def open_records(db_path, *, memory=False, platform=False):
    if memory:
        conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        conn.execute(RUNS_SCHEMA)
    elif platform:
        conn = sqlite3.connect(db_path.as_uri() + "?mode=rw",
                               uri=True, isolation_level=None, check_same_thread=False)
    else:
        # The existing SQLite files are inspected as closed, read-only snapshots.
        if not db_path.is_file() or any(Path(str(db_path) + suffix).exists()
                                        for suffix in ("-journal", "-wal", "-shm")):
            raise ValueError("只读模式要求已存在且无活动日志的 SQLite 数据库")
        conn = sqlite3.connect(db_path.as_uri() + "?mode=ro&immutable=1",
                               uri=True, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def record_payload(row):
    result = dict(row)
    # The room / asset pair is the stored instance key. Phase-one rows keep
    # their original columns and map to the same stable canine instance.
    result["instance_id"] = SCALE_INSTANCES.get(row["room"]) if row["asset"] == ASSET else None
    return result


class SimulationServer(ThreadingHTTPServer):
    # Asset requests can arrive together with parallel training submissions.
    request_queue_size = 32

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


# Pass text through stdin. The PowerShell program is fixed and produces WAV in memory.
GUIDE_SPEECH = base64.b64encode(r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
$wave = New-Object System.IO.MemoryStream
try {
    $voice = $speech.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'zh-CN'
    } | Select-Object -First 1
    if (!$voice) { exit 2 }
    $speech.SelectVoice($voice.VoiceInfo.Name)
    $speech.SetOutputToWaveStream($wave)
    $speech.Speak([Console]::In.ReadToEnd())
    $speech.SetOutputToNull()
    $output = [Console]::OpenStandardOutput()
    $wave.WriteTo($output)
    $output.Flush()
} finally {
    $speech.Dispose()
    $wave.Dispose()
}
""".encode("utf-16-le")).decode("ascii")
GUIDE_SPEECH_SLOTS = BoundedSemaphore(2)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, db, lock, writable, teaching=None, setup_key=None, **kwargs):
        self.db = db
        self.lock = lock
        self.writable = writable
        self.teaching = teaching
        self.setup_key = setup_key
        super().__init__(*args, directory=ROOT / "web", **kwargs)

    def list_directory(self, path):
        self.send_error(404)
        return None

    def reply(self, status, payload, cookie=None):
        data = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header(APP_HEADER, "1")
        self.send_header(RELEASE_HEADER, APP_RELEASE)
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def guide_speech(self):
        if not self.same_origin():
            return self.reply(403, {"error": "请通过本机平台访问"})
        if not self.teaching:
            return self.reply(404, {"error": "请从统一入口启动教学平台"})
        with self.lock:
            actor = self.teaching.actor(self.headers.get("Cookie"))
        if not actor:
            return self.reply(401, {"error": "请先登录统一门户"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.headers.get_content_type() != "application/json" or not 0 < size <= 8192:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            phrase = body.get("text") if isinstance(body, dict) else None
            if not isinstance(phrase, str) or not 0 < len(phrase.strip()) <= 1000:
                raise ValueError
            data = phrase.strip().encode("utf-8")
        except (ValueError, UnicodeError):
            return self.reply(400, {"error": "请输入 1 至 1000 字的播报文字"})
        if not GUIDE_SPEECH_SLOTS.acquire(blocking=False):
            return self.reply(503, {"error": "普通话播报繁忙，请稍后重试"})
        try:
            powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
                "System32/WindowsPowerShell/v1.0/powershell.exe"
            )
            result = subprocess.run(
                [str(powershell), "-NoProfile", "-NonInteractive", "-EncodedCommand", GUIDE_SPEECH],
                input=data, capture_output=True, timeout=18, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired):
            return self.reply(503, {"error": "本机普通话语音暂不可用"})
        finally:
            GUIDE_SPEECH_SLOTS.release()
        audio = result.stdout
        if result.returncode == 2:
            return self.reply(503, {"error": "本机尚未安装简体中文语音包"})
        if result.returncode or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
            return self.reply(503, {"error": "本机普通话语音生成失败"})
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(audio)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(audio)

    def same_origin(self):
        port = self.server.server_port
        host = self.headers.get("Host")
        allowed = (f"127.0.0.1:{port}", f"localhost:{port}")
        return host in allowed and self.headers.get("Origin") in (None, "http://" + host)

    def platform_request(self, route):
        if not self.teaching:
            return self.reply(404, {"error": "请从统一入口启动教学平台"})
        if not self.same_origin():
            return self.reply(403, {"error":"请通过本机平台地址访问"})
        if self.teaching.demo and route in ("knowledge-ask","workflow-run"):
            return self.reply(403, {"error":"本地演示可检索资料，生成服务在单独的教学环境中启用"})
        data = {}
        if self.command == "POST":
            try:
                size = int(self.headers.get("Content-Length", "0"))
                cap=3*1024*1024 if route=="knowledge-office" else 128*1024
                if self.headers.get_content_type() != "application/json" or not 0 < size <= cap:
                    raise ValueError()
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise ValueError()
            except (ValueError, UnicodeError):
                return self.reply(400, {"error":"无效的请求数据"})
        if route in ("assistant-model","assistant-config"):
            return self.assistant_model(route,data)
        if route=="assistant-ask" and self.command=="POST":
            return self.answer_question(data,assistant=True)
        if route=="local-models" and self.command=="GET":
            with self.lock:
                actor=self.teaching.actor(self.headers.get("Cookie"))
            if not actor or actor["role"]!="admin":
                return self.reply(403,{"error":"此功能需要管理员权限"})
            try:
                return self.reply(200,{"online":True,"models":installed_models()})
            except (OSError,ValueError,KeyError,TypeError):
                return self.reply(200,{"online":False,"models":[]})
        if route=="model-health" and self.command=="GET":
            with self.lock:
                actor=self.teaching.actor(self.headers.get("Cookie"))
                if not actor:
                    return self.reply(401,{"error":"请先登录"})
                model=self.teaching.configured_model()
            if not model:
                return self.reply(200,{"state":"disabled"})
            try:
                available=model in installed_models()
            except (OSError,ValueError,KeyError,TypeError):
                return self.reply(200,{"state":"offline"})
            return self.reply(200,{"state":"ready" if available else "missing","model":model})
        if route=="workflow-run" and self.command=="POST":
            return self.run_workflow(data)
        if route=="knowledge-stop" and self.command=="POST":
            return self.stop_question(data)
        if route=="knowledge-ask" and self.command=="POST":
            return self.answer_question(data)
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE" if self.command == "POST" else "BEGIN")
            try:
                payload, cookie = self.teaching.handle(self.command, route, data, self.headers.get("Cookie"), self.setup_key)
                self.db.commit()
            except Problem as error:
                self.db.rollback()
                return self.reply(error.status, {"error":str(error)})
            except sqlite3.IntegrityError:
                self.db.rollback()
                return self.reply(409, {"error":"数据重复或关联记录无效"})
            except BaseException:
                self.db.rollback()
                raise
        return self.reply(200, payload, cookie)

    def assistant_model(self,route,data):
        try:
            with self.lock:
                actor=self.teaching.actor(self.headers.get("Cookie"))
                require(actor,"请先登录",401)
                detailed=route=="assistant-config"
                require(not detailed or actor["role"]=="admin","此功能需要管理员权限",403)
                config=assistant_service.load_config(self.db)
            if self.command=="POST":
                require(detailed,"无效的设置入口")
                config=assistant_service.validated(data,config)
                status=assistant_service.model_status(config,detailed=True)
                if config["default_model"] is not None:
                    require(status["state"]=="ready","请选择当前服务实际安装的 Qwen 模型")
                with self.lock:
                    fresh_actor=self.teaching.actor(self.headers.get("Cookie"))
                    require(fresh_actor and fresh_actor["role"]=="admin","管理员会话已失效",403)
                    self.db.execute("""INSERT INTO system_settings VALUES('assistant_ollama',?)
                        ON CONFLICT(key) DO UPDATE SET value=excluded.value""",(json.dumps(status["config"]),))
                return self.reply(200,status)
            return self.reply(200,assistant_service.model_status(config,detailed=detailed))
        except Problem as error:
            return self.reply(error.status,{"error":str(error)})

    def answer_question(self, data, assistant=False):
        cookie=self.headers.get("Cookie")
        try:
            request_id=str(UUID(data.get("request_id")))
        except (TypeError, ValueError, AttributeError):
            request_id=None
        with self.lock:
            try:
                actor=self.teaching.actor(cookie)
                if assistant:
                    config=assistant_service.load_config(self.db)
                    prepared=assistant_service.prepare(self.teaching,actor,data,config)
                    model=config["default_model"]
                else:
                    model,query,history,snippets,sources,workflow=self.teaching.prepare_question(actor,data)
                    config=None
                require(request_id,"请求编号无效")
                require(request_id not in self.teaching.generations and
                        not any(not pending.stop.is_set() for pending in self.teaching.generations.values()),
                        "本机模型正在处理另一个问题，请稍后再试",429)
                job=LocalGeneration(actor["id"])
                self.teaching.generations[request_id]=job
            except Problem as error:
                return self.reply(error.status,{"error":str(error)})
        self.close_connection=True
        answer=[]
        total=0

        def send(event, **data):
            payload=json.dumps({"event":event,**data},ensure_ascii=False).encode()+b"\n"
            self.wfile.write(payload)
            self.wfile.flush()

        try:
            if assistant:
                try:
                    question=assistant_service.retrieve_question(prepared)
                except Problem as error:
                    return self.reply(error.status,{"error":str(error)})
                query=question["prompt"]
                history,snippets,sources,workflow=(question[key] for key in ("prior","snippets","sources","workflow"))
            self.send_response(200)
            self.send_header("Content-Type","application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Connection","close")
            self.end_headers()
            if assistant:
                if not model:
                    service=assistant_service.model_status(config)
                    if service["state"]!="ready" and not question["context"].get("module"):
                        raise ValueError("本地 Ollama 暂不可连接" if service["state"]=="offline" else "本机暂无可用 Qwen 模型")
                    model=service["model"]
                send("sources",items=sources,model=model,links=question["links"],context=question["context"],
                     verified=question["verified"],retrieval=question["retrieval"])
            else:
                send("sources",items=sources,model=model)
            system_role=question["system_role"] if assistant else None
            if assistant and question["context"].get("module"):
                text,extraction=assistant_service.answer_pharmacy(job,model,question,config)
                job.metrics["answer_method"]=extraction
                chunks=[text] if text else []
            else:
                chunks=job.stream(model,query,history,snippets,workflow,config=config,system_role=system_role)
            for text in chunks:
                total+=len(text)
                if total>12000:
                    raise ValueError("回答超过安全长度限制")
                answer.append(text)
                send("delta",text=text)
            with self.lock:
                current=self.teaching.actor(cookie)
                if job.stop.is_set():
                    send("stopped")
                    return
                if not current or current["id"]!=actor["id"]:
                    send("error",message="会话已失效")
                    return
                complete="".join(answer).strip()
                if not complete:
                    raise ValueError("模型未返回可显示的回答")
                if assistant:
                    assistant_service.save(self.teaching,actor,question,complete,model,job.metrics)
                else:
                    self.db.execute("""INSERT INTO knowledge_chat(user_id,question,answer,sources,created)
                        VALUES(?,?,?,?,?)""",(actor["id"],query,complete,json.dumps(sources,ensure_ascii=False),now()))
                self.save_model_usage(job,model,"assistant" if assistant else "chat")
            send("done",saved=True,metrics=job.metrics)
        except (ValueError, Problem) as error:
            with self.lock:
                self.teaching.audit(actor, "模型调用异常", "教学问答" if assistant else "知识检索", type(error).__name__)
            try:
                send("error",message=str(error))
            except OSError:
                pass
        except OSError:
            job.cancel()
        finally:
            job.cancel()
            with self.lock:
                if self.teaching.generations.get(request_id) is job:
                    self.teaching.generations.pop(request_id,None)

    def run_workflow(self, data):
        cookie=self.headers.get("Cookie")
        try:
            request_id=str(UUID(data.get("request_id")))
        except (TypeError, ValueError, AttributeError):
            return self.reply(400,{"error":"请求编号无效"})
        with self.lock:
            try:
                actor=self.teaching.actor(cookie)
                require(actor,"请先登录",401)
                key=integer(data,"id")
                query=string(data,"query",400)
                row=self.db.execute("SELECT * FROM ai_workflows WHERE id=?",(key,)).fetchone()
                require(row and (row["published"] or actor["role"]=="admin"),"工作流未发布或不存在",404)
                spec=workflows.validate(json.loads(row["definition"]))
                require(not self.teaching.generations,"已有本机执行任务，请稍后重试",429)
                job=LocalGeneration(actor["id"])
                self.teaching.generations[request_id]=job
                model=self.teaching.configured_model()
                previous=self.db.execute("""SELECT request,answer FROM ai_flow_turns
                    WHERE flow_id=? AND user_id=? ORDER BY id DESC LIMIT 1""",(key,actor["id"])).fetchone()
                history=[]
                if previous and spec["mode"]=="chatflow":
                    history=[{"role":"user","content":previous["request"][:150]},
                             {"role":"assistant","content":previous["answer"][:220]}]
            except Problem as error:
                return self.reply(error.status,{"error":str(error)})
            except ValueError as error:
                return self.reply(400,{"error":str(error)})

        self.close_connection=True
        def emit(event,**data):
            self.wfile.write(json.dumps({"event":event,**data},ensure_ascii=False).encode()+b"\n")
            self.wfile.flush()

        def search(text, limit):
            with self.lock:
                return self.teaching.find_knowledge(text)[:limit]

        def inventory(text):
            rows=[]
            for room in MANIFEST["rooms"]:
                name=room["label"]
                assets=[MANIFEST["device_names"][item["asset"]] for item in room["devices"]]
                if name in text or any(asset in text for asset in assets):
                    rows.append({"id":f"room:{room['id']}","title":name,
                                 "body":name+"当前布置："+'、'.join(assets),"source":"项目资产注册表"})
            return rows[:4]

        def generate(task,text,sources):
            if not model:
                raise ValueError("本地模型已停用，请由管理员配置")
            if not sources:
                raise ValueError("模型节点需要知识库或项目目录作为引用")
            emit("sources",items=workflows.public_sources(sources),model=model)
            prompt=(query+"；处理后的输入："+text[:220]) if text!=query else query
            snippets="\n\n".join(f"[{row['id']}] {row['body'][:280]}" for row in sources[:3])
            chunks=[]
            for chunk in job.stream(model,prompt,history,snippets,task):
                emit("delta",text=chunk)
                chunks.append(chunk)
            answer="".join(chunks).strip()
            if not answer and not job.stop.is_set():
                raise ValueError("模型未返回可显示的文字")
            return answer

        try:
            self.send_response(200)
            self.send_header("Content-Type","application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Connection","close")
            self.end_headers()
            output=workflows.execute(spec,query,search,generate,inventory,emit,job.stop.is_set)
            if job.stop.is_set():
                emit("stopped")
                return
            with self.lock:
                current=self.teaching.actor(cookie)
                if not current or current["id"]!=actor["id"]:
                    raise ValueError("会话已失效")
                if spec["mode"]=="chatflow":
                    self.db.execute("INSERT INTO ai_flow_turns(flow_id,user_id,request,answer,created) VALUES(?,?,?,?,?)",
                                    (key,actor["id"],query,output["text"],now()))
                self.save_model_usage(job,model,"workflow")
            emit("result",text=output["text"],items=workflows.public_sources(output["sources"]))
            emit("done")
        except ValueError as error:
            try:
                if job.stop.is_set():
                    emit("stopped")
                else:
                    with self.lock:
                        self.teaching.audit(actor, "工作流异常", key, type(error).__name__)
                    emit("error",message=str(error))
            except OSError:
                pass
        except OSError:
            pass
        finally:
            job.cancel()
            with self.lock:
                self.teaching.generations.pop(request_id,None)

    def save_model_usage(self,job,model,route):
        if job.usage is None:
            return
        prompt,output,elapsed=job.usage
        self.db.execute("""INSERT INTO local_model_usage(model,route,prompt_tokens,output_tokens,elapsed_ms,created)
            VALUES(?,?,?,?,?,?)""",(model,route,prompt,output,elapsed//1000000,now()))

    def stop_question(self,data):
        request_id=data.get("request_id")
        with self.lock:
            actor=self.teaching.actor(self.headers.get("Cookie"))
            if not actor:
                return self.reply(401,{"error":"请先登录"})
            job=self.teaching.generations.get(request_id) if isinstance(request_id,str) else None
            if job and job.owner==actor["id"]:
                job.cancel()
        return self.reply(200,{"ok":True})

    def do_GET(self):
        path = urlsplit(self.path).path
        if path=="/asset_manifest.json" and self.teaching:
            with self.lock:
                manifest=self.teaching.managed_manifest()
            return self.reply(200,manifest)
        if path.startswith("/api/teaching/"):
            return self.platform_request(path.removeprefix("/api/teaching/"))
        if path == "/api/mode":
            if not self.teaching:
                return self.reply(200, {"writable": self.writable, "volatile": self.writable})
            with self.lock:
                actor = self.teaching.actor(self.headers.get("Cookie"))
            mode={"writable":bool(actor) and not self.teaching.demo_reviewer(actor),"volatile":self.teaching.demo,"platform":True}
            if self.teaching.demo:
                mode["demo"]=True
            return self.reply(200,mode)
        if path == "/api/records":
            with self.lock:
                if self.teaching:
                    actor = self.teaching.actor(self.headers.get("Cookie"))
                    if not actor:
                        return self.reply(401, {"error":"请先登录"})
                    cursor = self.db.execute("""SELECT r.* FROM runs r JOIN run_owners o ON o.run_id=r.id
                        WHERE o.user_id=? AND r.state='saved' ORDER BY r.saved_at DESC,r.id DESC LIMIT 200""", (actor["id"],))
                elif self.db.execute("SELECT 1 FROM sqlite_master WHERE name='run_owners'").fetchone():
                    cursor = self.db.execute("""SELECT r.* FROM runs r LEFT JOIN run_owners o ON o.run_id=r.id
                        WHERE r.state='saved' AND o.run_id IS NULL ORDER BY r.saved_at DESC,r.id DESC""")
                else:
                    cursor = self.db.execute("SELECT * FROM runs WHERE state='saved' ORDER BY saved_at DESC, id DESC")
                records = [record_payload(row) for row in cursor]
            return self.reply(200, records)
        super().do_GET()

    def do_POST(self):
        if self.path == "/api/guide-speech":
            return self.guide_speech()
        if self.path.startswith("/api/teaching/"):
            return self.platform_request(self.path.removeprefix("/api/teaching/"))
        if self.teaching and (not self.same_origin() or self.headers.get_content_type() != "application/json"):
            return self.reply(403, {"error":"请通过本机平台地址提交"})
        if self.path != "/api/action":
            return self.reply(404, {"error": "接口不存在"})
        if not self.writable:
            return self.reply(403, {"error": "当前为只读模式。启动内存演练模式后可以模拟称重。"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError()
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError()
            run_id = str(UUID(data["run_id"]))
            room = data["room_id"]
            asset = data["asset_id"]
            instance = data["instance_id"]
            before, after = TRANSITIONS[data["action"]]
            if not all(isinstance(value, str) for value in (room, asset, instance)):
                raise ValueError()
        except (KeyError, UnicodeError, ValueError, TypeError, AttributeError):
            return self.reply(400, {"error": "无效的训练动作"})
        if asset != ASSET or SCALE_INSTANCES.get(room) != instance:
            return self.reply(400, {"error": "科室或设备实例不匹配"})
        with self.lock:
            # The shared in-memory connection can handle concurrent requests
            # when each request's complete transaction holds the same lock.
            self.db.execute("BEGIN IMMEDIATE")
            try:
                owner = None
                if self.teaching:
                    owner = self.teaching.actor(self.headers.get("Cookie"))
                    if not owner:
                        self.db.rollback()
                        return self.reply(401, {"error":"请先登录"})
                    if self.teaching.demo_reviewer(owner):
                        self.db.rollback()
                        return self.reply(403, {"error":"验收体验账号仅开放观察与记录查看"})
                code, result = self.transition(run_id, room, asset, before, after, owner)
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise
        self.reply(code, result)

    def transition(self, run_id, room, asset, before, after, owner=None):
        row = self.db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if row and owner:
            binding = self.db.execute("SELECT user_id FROM run_owners WHERE run_id=?", (run_id,)).fetchone()
            if not binding or binding["user_id"] != owner["id"]:
                return 409, {"error":"训练编号已绑定其他会话"}
        if row and (row["room"], row["asset"]) != (room, asset):
            return 409, {"error": "训练编号已绑定其他科室或设备实例"}
        state = row["state"] if row else None
        if state == after:
            return 200, record_payload(row)
        if before != state:
            return 409, {"error": "请按点选 → 归零 → 称重 → 保存的顺序操作"}
        if row is None:
            self.db.execute("INSERT INTO runs(id, room, asset, state) VALUES(?,?,?,?)",
                            (run_id, room, asset, after))
            if owner:
                self.db.execute("INSERT INTO run_owners VALUES(?,?)", (run_id, owner["id"]))
        else:
            weight = WEIGHT_GRAMS if after == "weighed" else row["weight_grams"]
            stamp = datetime.now(timezone.utc).isoformat() if after == "saved" else None
            self.db.execute("UPDATE runs SET state=?, weight_grams=?, saved_at=? WHERE id=?",
                            (after, weight, stamp, run_id))
        return 200, record_payload(self.db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone())


def open_browser(address):
    try:
        if webbrowser.open(address):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f"可在浏览器中打开 {address}", flush=True)


def matching_service(address, memory, platform, demo=False):
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open(address + "/api/mode", timeout=1) as response:
            mode=json.load(response)
            return (response.headers.get(APP_HEADER) == "1" and response.headers.get(RELEASE_HEADER) == APP_RELEASE
                    and (mode.get("platform") is True and bool(mode.get("demo"))==demo if platform
                         else mode == {"writable": memory, "volatile": memory}))
    except (OSError, URLError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int)
    parser.add_argument("--open-browser", action="store_true", help="启动后打开默认浏览器")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--test-db", action="store_true", help="只读查看已有首期测试记录")
    modes.add_argument("--memory", action="store_true", help="内存模拟训练，退出时结束")
    modes.add_argument("--platform", action="store_true", help="启动本地教学平台")
    modes.add_argument("--demo", action="store_true", help="启动独立内存教学演示")
    args = parser.parse_args()
    port=args.port if args.port is not None else (8773 if args.demo else 8765)
    platform=args.platform or args.demo
    db_path = ROOT / "data" / ("evidence.sqlite" if args.test_db else "learning.sqlite")
    try:
        db = open_records(db_path, memory=args.memory or args.demo, platform=args.platform)
    except (ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")
    with closing(db):
        teaching = Teaching(db, MANIFEST, MANIFEST["assessment_parts"], demo=args.demo) if platform else None
        if args.demo:
            teaching.seed_demo()
        setup_key = (secrets.token_urlsafe(18) if teaching and not args.demo and
                     not db.execute("SELECT 1 FROM users LIMIT 1").fetchone() else None)
        handler = partial(Handler, db=db, lock=Lock(), writable=args.memory or platform,
                          teaching=teaching, setup_key=setup_key)
        ports = range(port,port+6) if args.platform and args.open_browser and args.port is None else (port,)
        for port in ports:
            try:
                server = SimulationServer(("127.0.0.1", port), handler)
                break
            except OSError as error:
                if not args.open_browser or error.errno not in (errno.EADDRINUSE, errno.EACCES, 10013):
                    raise
                address = f"http://127.0.0.1:{port}"
                if (args.memory or platform) and matching_service(address,args.memory,platform,args.demo):
                    print(f"当前版本已运行：{address}", flush=True)
                    open_browser(address)
                    return
                print(f"端口 {port} 已有其他服务，尝试下一个地址。", flush=True)
        else:
            parser.exit(1, f"端口 {', '.join(map(str, ports))} 已被占用，可用 --port 指定其他端口。\n")
        with server:
            address = f"http://127.0.0.1:{server.server_port}"
            mode = "本地演示（独立内存 SQLite）" if args.demo else "本地教学平台" if args.platform else (
                "SQLite :memory:" if args.memory else f"SQLite 只读 {db_path}")
            print(f"{address} | {mode}", flush=True)
            if setup_key:
                print(f"首次管理员初始化码 {setup_key}", flush=True)
            if args.open_browser:
                open_browser(address)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
