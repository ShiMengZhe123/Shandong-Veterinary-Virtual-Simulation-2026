"""Run the approved school review tunnel and stop after seven days."""
from datetime import datetime, timedelta, timezone
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

work = Path(__file__).resolve().parent
cpolar = Path(r"E:\Codex\SmartEdu-XR-cpolar\cpolar.exe")
config = cpolar.parent / "private" / "cpolar.yml"
state = work / "公网体验当前状态.json"
stop = work / "关闭公网体验"
port = 18792
children = []
started = datetime.now(timezone.utc)
deadline = datetime.fromisoformat('2027-01-04T03:30:21.858725+00:00')
remaining = (deadline - started).total_seconds()
if remaining <= 0:
    raise SystemExit("School review authorization expired")
finish_at = time.monotonic() + remaining
details = {"started": started.isoformat(), "expires": deadline.isoformat(), "supervisorPid": os.getpid()}

def save(status, **extra):
    details.update(status=status, **extra)
    stage = state.with_suffix(".tmp")
    stage.write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
    stage.replace(state)

def start(args, log, env=None):
    with log.open("wb") as output:
        process = subprocess.Popen(args, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
    children.append(process)
    return process

def read_probe(port, path, host=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", path, headers={"Host": host or f"127.0.0.1:{port}"})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()

if stop.exists():
    raise SystemExit("Existing stop marker")
if not config.is_file():
    raise SystemExit("cpolar local configuration missing")
save("starting")
try:
    tunnel_log = work / "公网体验-cpolar.log"
    env = dict(os.environ, TEMP=str(work), TMP=str(work), PYTHONUTF8="1",
               SMARTEDU_REVIEW_PORT=str(port))
    # Load the current portal from the original project and own its lifetime.
    # A previous standalone worker may still be using the old loopback port.
    database = work / "runtime/platform-demo/demo-yfsi3i40/teaching.sqlite"
    if not database.is_file() or database.resolve() != database:
        raise RuntimeError("School demo database unavailable")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        backend_port = probe.getsockname()[1]
    env.update(SMARTEDU_RESUME_DEMO=str(database), SMARTEDU_REVIEW_BACKEND=str(backend_port))
    backend = start([sys.executable, "-B", str(work / "gateway.py"), f"127.0.0.1:{port}", "--backend"],
                    work / "三维成果同步后端.log", env)
    for _ in range(60):
        if backend.poll() is not None or stop.exists():
            raise RuntimeError("School demo backend stopped")
        try:
            code, body = read_probe(backend_port, "/api/platform-health")
            health = json.loads(body)
            if code == 200 and health.get("service") == "smartedu-portal" and health.get("demo") is True:
                break
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(.25)
    else:
        raise RuntimeError("Isolated demo backend failed health check")
    details.update(backendPid=backend.pid, backendPort=backend_port)
    tunnel = start([
        str(cpolar), "http", f"-config={config}", "-region=cn_top", "-proto=https",
        "-tunnelName=school-approved-overview", "-inspect-addr=127.0.0.1:4049",
        "-log=stdout", "-log-level=INFO", f"127.0.0.1:{port}",
    ], tunnel_log, env)
    for _ in range(90):
        if tunnel.poll() is not None or stop.exists():
            raise RuntimeError("cpolar stopped before assigning an HTTPS address")
        log = tunnel_log.read_text(encoding="utf-8", errors="replace")
        entries = re.findall(r"Tunnel established at (https://[a-z0-9.-]+\.cpolar\.(?:cn|top|io|com))\b", log)
        if entries:
            entry = entries[-1]
            break
        time.sleep(.5)
    else:
        raise RuntimeError("cpolar did not assign an HTTPS address")
    host = entry.removeprefix("https://")
    gateway = start([sys.executable, "-B", str(work / "gateway.py"), host, "--reuse-backend"],
                    work / "公网体验-gateway.log", env)
    for _ in range(30):
        if gateway.poll() is not None or stop.exists():
            raise RuntimeError("Review gateway failed to start")
        try:
            page, html = read_probe(port, "/portal/", host)
            if page == 200 and b'id="login-form"' in html:
                break
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(.25)
    else:
        raise RuntimeError("Review login page failed health check")
    for banned in ("/portal/source/launch.py", "/api/teaching/setup",
                   "/api/teaching/system-settings", "/api/remote-render/status",
                   "/01_%E8%BD%AF%E4%BB%B6%E7%B3%BB%E7%BB%9F/data/teaching.sqlite"):
        if read_probe(port, banned, host)[0] != 404:
            raise RuntimeError("Review gateway admitted a blocked route")
    save("running", entry=entry+"/portal/", tunnelPid=tunnel.pid, gatewayPid=gateway.pid)
    while time.monotonic() < finish_at and not stop.exists():
        if any(child.poll() is not None for child in children):
            raise RuntimeError("School review service stopped")
        time.sleep(1)
    save("stopped", reason="manually stopped" if stop.exists() else "authorization expired")
except BaseException as error:
    save("failed", reason=str(error))
    raise
finally:
    for process in reversed(children):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
