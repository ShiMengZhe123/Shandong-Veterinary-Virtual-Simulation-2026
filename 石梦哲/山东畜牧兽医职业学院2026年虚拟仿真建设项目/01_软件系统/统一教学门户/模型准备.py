"""门户启动后在本机准备固定版本的教学模型。"""
import hashlib
from http.client import HTTPException, HTTPSConnection
import json
import os
import shutil
import socket
import subprocess
import threading
from urllib.parse import urlsplit
from urllib.request import Request, urlopen, getproxies

from start_platform import OPENER, ROOT, WORK, prepare_env, project_path, startup_lock
from teaching_knowledge import embed, model_post

CHAT = "qwen2.5:1.5b"
VECTOR = "qwen3-embedding:0.6b"
WEIGHTS = {
    CHAT: ("183715c435899236895da3869489cc30ac241476b4971a20285b1a462818a5b4", 986048512),
    VECTOR: ("06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439", 639150592),
}
MODELS = ROOT / "04_AI与数字人" / "本地AI配置" / "models"
CACHE = WORK / "模型下载"
PORTS = {CHAT: "HOSPITAL_OLLAMA_PORT", VECTOR: "STUDIO_EMBEDDING_PORT"}


def verified(path, digest, size):
    if not path.is_file() or path.stat().st_size != size:
        return False
    check = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            check.update(block)
    return check.hexdigest() == digest


def installed(port):
    try:
        with OPENER.open(f"http://127.0.0.1:{port}/api/tags", timeout=1) as res:
            return {m["name"] for m in json.load(res)["models"]}
    except (OSError, HTTPException, TypeError, ValueError, KeyError):
        return set()


class ModelSetup:
    def __init__(self, runtime):
        self.runtime = runtime
        self.stop = threading.Event()
        self.worker = None
        self.guard = threading.Lock()
        self.status = {"stage": "check", "text": "正在检查本机教学模型"}
        self.thread = threading.Thread(target=self.prepare, daemon=True, name="教学模型初始化")

    def update(self, stage, text):
        if self.status["text"] != text:
            self.status = {"stage": stage, "text": text}
            print(text, flush=True)

    def close(self):
        self.stop.set()
        with self.guard:
            if self.worker and self.worker.poll() is None:
                self.worker.terminate()
                try:
                    self.worker.wait(timeout=6)
                except subprocess.TimeoutExpired:
                    self.worker.kill()
                    self.worker.wait()
        self.thread.join(timeout=2)

    def download(self, name, target):
        digest, size = WEIGHTS[name]
        repo = name.split(":")[0]
        url = f"https://registry.ollama.ai/v2/library/{repo}/blobs/sha256:{digest}"
        # 各分段保留已收到的字节。进程意外退出后，下一次仅请求缺少部分。
        step = 16 * 1024 * 1024
        files = [project_path(CACHE / f"{digest}-{i}.part") for i in range(0, size, step)]
        counts = [p.stat().st_size if p.exists() else 0 for p in files]
        lock = threading.Lock()
        errors = []
        pending = iter(range(len(files)))
        self.update("download", f"正在连接 Ollama 官方模型库 · {name}")

        # 官方仓库会返回限时地址。仅在内存中复用，过期后回到原仓库刷新。
        endpoint = None
        sessions = threading.local()
        proxy = getproxies().get("https")

        def disconnect():
            connection = getattr(sessions, "connection", None)
            if connection:
                connection.close()
                sessions.connection = None

        def open_range(offset, end):
            nonlocal endpoint
            headers = {"Range": f"bytes={offset}-{end}", "Accept-Encoding": "identity"}
            with lock:
                uri = endpoint
            if uri is None or proxy:
                response = urlopen(Request(url, headers=headers), timeout=55)
                redirect = urlsplit(response.url)
                if redirect.scheme == "https" and redirect.hostname and response.status == 206:
                    with lock:
                        endpoint = redirect
                return response
            connection = getattr(sessions, "connection", None)
            if not connection or connection.host != uri.hostname:
                disconnect()
                connection = sessions.connection = HTTPSConnection(uri.hostname, uri.port, timeout=45)
            connection.request("GET", uri.path + ("?" + uri.query if uri.query else ""), headers=headers)
            response = connection.getresponse()
            if response.status in (301, 302, 307, 401, 403, 404):
                with lock:
                    if endpoint == uri:
                        endpoint = None
            return response

        def fetch():
            for index in pending:
                start = index * step
                end = min(start + step, size) - 1
                part = files[index]
                for attempt in range(5):
                    if errors or self.stop.is_set():
                        return
                    offset = start + counts[index]
                    if offset == end + 1:
                        break
                    if offset > end:
                        raise ValueError("下载分段长度异常")
                    try:
                        with open_range(offset, end) as response:
                            if (urlsplit(getattr(response, "url", None) or url).scheme != "https" or
                                    response.status != 206 or
                                    response.headers.get("Content-Range") != f"bytes {offset}-{end}/{size}"):
                                raise OSError("模型分段响应不匹配")
                            with part.open("ab") as output:
                                while start + counts[index] <= end:
                                    if self.stop.is_set() or errors:
                                        return
                                    data = response.read(min(262144, end - start - counts[index] + 1))
                                    if not data:
                                        raise OSError("模型连接中断")
                                    output.write(data)
                                    with lock:
                                        counts[index] += len(data)
                                        percent = 100 * sum(counts) // size
                                        self.update("download", f"首次获取 {name} · {percent}% · 可继续普通教学")
                        break
                    except (OSError, HTTPException):
                        disconnect()
                        if attempt == 4:
                            raise
                        self.stop.wait(2 ** attempt)

        def run():
            try:
                fetch()
            except Exception as error:
                errors.append(error)
            finally:
                disconnect()

        threads = [threading.Thread(target=run, daemon=True) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        if errors:
            raise errors[0]
        if self.stop.is_set():
            raise InterruptedError
        self.update("check", f"正在校验 {name} 的 SHA-256")
        temporary = project_path(CACHE / (digest + ".install"))
        with temporary.open("wb") as output:
            for part in files:
                with part.open("rb") as source:
                    shutil.copyfileobj(source, output, 1048576)
        if not verified(temporary, digest, size):
            temporary.unlink()
            for part in files:
                part.unlink()
            raise ValueError("模型校验失败")
        temporary.replace(target)
        for part in files:
            part.unlink()

    def ensure_files(self, needed):
        project_path(CACHE).mkdir(parents=True, exist_ok=True)
        while not self.stop.is_set():
            try:
                with startup_lock(CACHE / "下载.lock"):
                    for name in needed:
                        digest, size = WEIGHTS[name]
                        path = project_path(MODELS / "blobs" / ("sha256-" + digest))
                        self.update("check", f"正在核对 {name}")
                        if not verified(path, digest, size):
                            self.download(name, path)
                    return
            except RuntimeError as error:
                if "平台仍在启动" not in str(error):
                    raise
                self.update("check", "等待同一项目完成教学模型下载")
        raise InterruptedError

    def serve(self, port, needed):
        program = ROOT / "01_软件系统" / "本地推理" / "ollama.exe"
        executable = str(program) if program.is_file() else shutil.which("ollama.exe")
        if not executable:
            raise FileNotFoundError("缺少本地推理组件")
        home = project_path(self.runtime / "随包模型")
        home.mkdir(exist_ok=True)
        env = prepare_env(home)
        env.update(OLLAMA_HOST=f"127.0.0.1:{port}", OLLAMA_MODELS=str(project_path(MODELS)),
                   OLLAMA_NO_CLOUD="1", OLLAMA_NOPRUNE="1", USERPROFILE=str(home), HOME=str(home),
                   HOMEDRIVE=home.drive, HOMEPATH=str(home)[len(home.drive):])
        self.update("check", "正在启动本地教学模型服务")
        with self.guard, project_path(home / "ollama.log").open("ab") as log:
            if self.stop.is_set():
                raise InterruptedError
            self.worker = subprocess.Popen([executable, "serve"], cwd=home, env=env,
                                           stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(450):
            if self.stop.wait(.2) or self.worker.poll() is not None:
                break
            if set(needed) <= installed(port):
                return
        raise RuntimeError("随包服务启动失败")

    def prepare(self):
        try:
            local = set() if os.getenv("SMARTEDU_ISOLATED_AI") == "1" else installed(11434)
            ports = {}
            needed = []
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            for name, key in PORTS.items():
                if key in os.environ:
                    ports[name] = int(os.environ[key])
                elif name in local:
                    ports[name] = 11434
                else:
                    needed.append(name)
                    ports[name] = port
                    os.environ[key] = str(port)
            if needed:
                self.ensure_files(needed)
                self.serve(port, needed)
            self.update("check", "正在测试 Qwen 教学问答")
            reply = model_post(ports[CHAT], "chat", {
                "model": CHAT, "stream": False, "options": {"num_predict": 48, "temperature": 0},
                "messages": [{"role": "user", "content": "用一句中文解释物联网传感器的用途。"}]
            }, 150, 65536)
            if not reply.get("message", {}).get("content", "").strip():
                raise ValueError("教学问答返回为空")
            self.update("check", "正在测试教学知识向量检索")
            query, match, other = embed({"port": ports[VECTOR], "model": VECTOR},
                ["如何搭建物联网传感器拓扑？", "物联网传感器拓扑搭建与连线", "宠物医院候诊前台"])
            if len(query) != 1024 or sum(a*b for a,b in zip(query, match)) <= sum(a*b for a,b in zip(query, other)):
                raise ValueError("教学检索自测失败")
            self.update("ready", "本地 AI 已就绪 · Qwen 问答和知识检索已通过")
        except Exception as error:
            if not self.stop.is_set():
                print("模型准备异常", type(error).__name__, getattr(error, "errno", None), getattr(error, "code", None), flush=True)
                detail = ("请检查网络和可用空间，重启服务后续传" if self.status["stage"] == "download"
                          else "请检查启动日志和本地推理组件，重启服务后复试")
                self.update("error", "AI 准备未完成，" + detail + "。普通教学可继续。")

