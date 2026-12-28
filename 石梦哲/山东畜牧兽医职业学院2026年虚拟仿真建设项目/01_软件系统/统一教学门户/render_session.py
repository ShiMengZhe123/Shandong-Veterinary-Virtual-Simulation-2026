"""Authenticated, loopback-only remote video sessions using WebRTC."""
import json
import os
import subprocess
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from start_platform import ROOT, project_path

POINTER_ACTIONS={"click","pointerdown","pointermove","pointerup","pointercancel"}
LESSON_ACTIONS={"close","confirm","restart","forward","reverse","stop","reset","select","zero","weigh","save","tilt","level"}
MAX_SESSIONS=3
SESSION_IDLE_SECONDS=90
PROFILE={"width":1280,"height":720,"fps":30}
HOSPITAL_ROOMS=("reception","canine","feline","exotic","tcm","surgery","pharmacy","lab","imaging","ward","grooming")
HERE=Path(__file__).resolve().parent


def loopback_request(port,token,path,payload=None,*,timeout=12):
    body=None if payload is None else json.dumps(payload,separators=(",",":")).encode()
    request=Request(f"http://127.0.0.1:{port}{path}",data=body,
        headers={"X-Render-Token":token,**({"Content-Type":"application/json"} if body else {})})
    try:
        with urlopen(request,timeout=timeout) as response:
            return response.status,json.load(response)
    except HTTPError as error:
        detail=error.read(2048).decode("utf-8","replace")
        raise ValueError(f"渲染工作进程返回 HTTP {error.code}: {detail}") from error


class RenderSession:
    def __init__(self,owner,directory,port,cookie,scene):
        self.owner=owner
        self.scene=scene
        self.id=uuid4().hex
        self.directory=project_path(directory/self.id)
        self.directory.mkdir(parents=True)
        self.portal_port=port
        self.created=monotonic()
        self.last=self.created
        self.error=None
        self.encoder={}
        self.worker_port=None
        self.token=uuid4().hex+uuid4().hex
        self.process=None
        self.node=project_path(ROOT/"07_测试验收/.work/deps/playwright/driver/node.exe")
        self.library=project_path(ROOT/"07_测试验收/.work/pw/package/index.mjs")
        if not self.node.is_file() or not self.library.is_file():
            raise ValueError("项目内浏览器自动化运行依赖缺失")
        env={**os.environ,"TEMP":str(self.directory),"TMP":str(self.directory)}
        with (self.directory/"worker.log").open("ab") as log:
            self.process=subprocess.Popen([str(self.node),str(HERE/"render_worker.mjs"),
                str(self.library),str(self.directory),str(port)],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=log,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        self.process.stdin.write(json.dumps({"cookie":cookie,"token":self.token,"scene":scene},
                                            separators=(",",":")).encode()+b"\n")
        self.process.stdin.flush()
        self.thread=Thread(target=self._read,daemon=True)
        self.thread.start()

    def _read(self):
        try:
            for line in self.process.stdout:
                message=json.loads(line)
                if message.get("ready"):
                    self.worker_port=message["port"]
                    self.encoder=message.get("gpu",{})
                elif message.get("error"):
                    self.error=message["error"]
        except (OSError,ValueError,TypeError) as error:
            self.error=str(error)
        finally:
            if self.process.poll() is not None:
                self.error=self.error or "渲染进程已退出"

    def wait_ready(self,timeout=90):
        deadline=monotonic()+timeout
        while monotonic()<deadline:
            self.touch()
            if self.worker_port:
                return self
            if self.error or self.process.poll() is not None:
                raise ValueError(self.error or "渲染进程启动失败")
            sleep(.06)
        raise ValueError("WebRTC 渲染端点启动超时")

    def touch(self):
        self.last=monotonic()

    def info(self):
        return {"id":self.id,"scene":self.scene,"profile":PROFILE}

    def status(self):
        self.touch()
        if not self.worker_port:
            return {"id":self.id,"ready":False,"error":self.error}
        _,result=loopback_request(self.worker_port,self.token,"/status")
        return {**result,"id":self.id,"gpu":self.encoder,"error":result.get("error") or self.error}

    def signal(self,offer):
        self.touch()
        if not isinstance(offer,dict) or offer.get("type")!="offer" or not isinstance(offer.get("sdp"),str) or len(offer["sdp"])>100000:
            raise ValueError("WebRTC offer 无效")
        _,answer=loopback_request(self.worker_port,self.token,"/offer",{
            "type":"offer","sdp":offer["sdp"],"testAudio":offer.get("testAudio") is True})
        return answer

    def input(self,data):
        self.touch()
        if not isinstance(data,dict):
            raise ValueError("远程输入类型无效")
        action=data.get("type")
        if action in POINTER_ACTIONS:
            if any(type(data.get(key)) not in (int,float) or not 0<=data[key]<=1 for key in ("x","y")):
                raise ValueError("远程指针坐标超出画面")
        elif action=="device":
            ident=data.get("id")
            if not isinstance(ident,str) or not 1<=len(ident)<=32 or any(
                char not in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.-_" for char in ident
            ):
                raise ValueError("远程设备标识无效")
        elif action=="lesson":
            command=data.get("command")
            if not isinstance(command,str) or command not in LESSON_ACTIONS:
                raise ValueError("远程实训命令无效")
        elif action=="part":
            part=data.get("part")
            if not isinstance(part,str) or not 1<=len(part)<=60:
                raise ValueError("远程部件无效")
        elif action=="scene-audio":
            if not (self.scene=="factory" or self.scene.startswith("hospital-")) or data.get("command") not in ("play","pause"):
                raise ValueError("当前场景不支持该语音操作")
        elif action=="course-audio":
            if self.scene not in {f"m{i:02}" for i in range(1,8)} or data.get("command") not in ("play","pause"):
                raise ValueError("当前场景不支持该课程音频操作")
        elif action=="pharma-control":
            control, value = data.get("control"), data.get("value")
            if self.scene not in {f"m{i:02}" for i in range(1,8)} or control not in (
                "mode", "station", "part", "profile", "step", "reading", "choice", "equipment", "save", "cancel",
                "observe", "judge", "hint",
            ) or not isinstance(value,str) or len(value)>(150 if control=="observe" else 160):
                raise ValueError("制药远程实训指令无效")
        else:
            raise ValueError("远程输入类型无效")
        _,result=loopback_request(self.worker_port,self.token,"/input",data)
        return result

    def client_metrics(self,data):
        self.touch()
        if not isinstance(data,dict):
            raise ValueError("客户端流统计无效")
        _,result=loopback_request(self.worker_port,self.token,"/client-stats",data)
        return result

    def close(self):
        if self.process and self.process.poll() is None:
            try:
                if self.worker_port:
                    loopback_request(self.worker_port,self.token,"/close",{},timeout=3)
                else:
                    self.process.stdin.write(b'{"close":true}\n')
                    self.process.stdin.flush()
            except (OSError,ValueError,TypeError):
                pass
            try:
                self.process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
        if self.process and self.process.stdin:
            self.process.stdin.close()
        if self.process and self.process.stdout:
            self.process.stdout.close()


class RenderSessions:
    def __init__(self,directory,port):
        self.directory=project_path(directory)
        self.port=port
        self.sessions={}
        self.lock=Lock()
        self.scenes={"factory",*(f"m{i:02}" for i in range(1,8)),*(f"hospital-{room}" for room in HOSPITAL_ROOMS)}
        self.closed=Event()
        self.reaper=Thread(target=self.reap,daemon=True)
        self.reaper.start()

    def reap(self):
        while not self.closed.wait(5):
            expired=[]
            with self.lock:
                for key,session in list(self.sessions.items()):
                    if session.process.poll() is not None or monotonic()-session.last>SESSION_IDLE_SECONDS:
                        expired.append(self.sessions.pop(key))
            for session in expired:
                session.close()

    def open(self,owner,cookie,scene):
        if not isinstance(scene,str) or scene not in self.scenes:
            raise ValueError("远程场景未登记")
        with self.lock:
            if self.closed.is_set():
                raise ValueError("渲染服务已停止")
            if len(self.sessions)>=MAX_SESSIONS:
                raise ValueError("本机远程渲染会话已满")
            current=RenderSession(owner,self.directory,self.port,cookie,scene)
            self.sessions[current.id]=current
        try:
            return current.wait_ready()
        except BaseException:
            self.close_session(current)
            raise

    def get(self,owner,id):
        with self.lock:
            session=self.sessions.get(id)
            if session and session.owner==owner:
                session.touch()
                return session
        raise LookupError("渲染会话不存在")

    def close_session(self,session):
        with self.lock:
            if self.sessions.pop(session.id,None) is None:
                return
        session.close()

    def close(self):
        self.closed.set()
        with self.lock:
            pending=list(self.sessions.values())
            self.sessions.clear()
        for session in pending:
            session.close()
