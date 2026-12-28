"""Windows entry point for the local teaching platform."""
import argparse
import ctypes
import hashlib
from ctypes import wintypes
import json
import msvcrt
import os
from pathlib import Path
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from urllib.request import ProxyHandler, build_opener

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "07_测试验收" / ".work"
OPENER = build_opener(ProxyHandler({}))
MODULES = (HERE, HERE.parent / "药物制剂生产技术", HERE.parent / "宠物医院漫游虚拟仿真")


def project_path(path):
    """Reject linked path components before using a writable project path."""
    path = Path(os.path.abspath(path))
    if not path.is_relative_to(ROOT):
        raise ValueError(f"路径超出项目目录：{path}")
    for part in (path, *path.parents):
        if part == ROOT:
            break
        try:
            metadata = part.lstat()
        except FileNotFoundError:
            continue
        if (getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or part.is_file() and metadata.st_nlink != 1):
            raise ValueError(f"运行文件不能使用链接：{part}")
    return path


@contextmanager
def startup_lock(path):
    with project_path(path).open("a+b") as handle:
        for attempt in range(150):
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(.2)
        else:
            raise RuntimeError("平台仍在启动，请稍候再试。")
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def read_state(path):
    try:
        return json.loads(project_path(path).read_text(encoding="utf8"))
    except (FileNotFoundError, ValueError):
        return {}


def write_state(path, state):
    temp = project_path(path.with_suffix(".tmp"))
    temp.write_text(json.dumps(state), encoding="utf8")
    temp.replace(project_path(path))


def ready(state, demo):
    port, instance = state.get("port"), state.get("instance")
    if type(port) is not int or not 1 <= port <= 65535 or not isinstance(instance, str):
        return False
    try:
        with OPENER.open(f"http://127.0.0.1:{port}/api/platform-health", timeout=.6) as response:
            status = json.load(response)
        return status == {"service": "smartedu-portal", "instance": instance, "demo": demo}
    except (OSError, ValueError):
        return False


def demo_revisions():
    """Hash executable sources and catalogs, and track large assets by file metadata."""
    backend = hashlib.sha256()
    display = hashlib.sha256()
    folders = [*MODULES, ROOT / "04_AI与数字人/知识库",
               ROOT / "02_三维模型/药物制剂生产技术", ROOT / "02_三维模型/09_物联网设备",
               ROOT / "03_教学资源/药物制剂生产技术", ROOT / "03_教学资源/物联网基础实验",
               ROOT / "03_教学资源/物联网应用开发"]
    for module in MODULES:
        web = project_path(module / "web")
        for directory, children, _ in os.walk(web):
            folders.append(Path(directory))
            for child in children:
                project_path(Path(directory) / child)
    for folder in folders:
        if not project_path(folder).is_dir():
            continue
        for path in sorted(folder.iterdir()):
            suffix = path.suffix.lower()
            if suffix in (".py", ".json", ".mjs", ".html", ".js", ".css"):
                target = display if suffix in (".html", ".js", ".css") else backend
                hash_content = True
            elif suffix in (".glb", ".wav", ".webm", ".mp4", ".vtt", ".png", ".jpg", ".apk"):
                target = display
                hash_content = False
            else:
                continue
            info = project_path(path).stat()
            if not stat.S_ISREG(info.st_mode):
                continue
            target.update(path.relative_to(ROOT).as_posix().encode("utf8") + b"\0")
            if hash_content:
                target.update(hashlib.sha256(path.read_bytes()).digest())
            else:
                target.update(f"{info.st_size}:{info.st_mtime_ns}\n".encode())
    return backend.hexdigest(), display.hexdigest()


def restart_marker(runtime, instance):
    if len(instance) != 32 or any(c not in "0123456789abcdef" for c in instance):
        raise ValueError("本机服务标识无效。")
    return project_path(runtime / f"restart-{instance}.json")


def retire_demo(runtime, state):
    # Only the matching managed demo can acknowledge this local request.
    if not state.get("revision"):
        raise RuntimeError("旧版本服务尚未支持自动更新，请保存进度并重启电脑后再打开平台。")
    # Keep a working session available if a source file was saved mid-edit.
    for module in MODULES:
        for source in module.glob("*.py"):
            try:
                compile(project_path(source).read_bytes(), str(source), "exec")
            except SyntaxError as error:
                raise RuntimeError(f"{source.name} 第 {error.lineno} 行有语法错误，旧服务仍在运行。") from error
    marker = restart_marker(runtime, state["instance"])
    write_state(marker, {"requested": time.time()})
    for _ in range(200):
        if not marker.exists():
            return
        time.sleep(.1)
    raise RuntimeError("本机演示服务仍在结束当前请求，请稍后再次打开平台。")


def prepare_env(runtime):
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    for k, name in (("TEMP", "temp"), ("TMP", "temp"), ("LOCALAPPDATA", "local"), ("APPDATA", "roaming")):
        directory = project_path(runtime / name)
        directory.mkdir(exist_ok=True)
        env[k] = str(directory)
    return env


def start_local_model(log):
    """Reuse the local endpoint or start an installed Ollama with project data."""
    models = ROOT / "04_AI与数字人" / "本地AI配置" / "models"
    executable = shutil.which("ollama.exe")
    if not executable or not (models / "manifests").is_dir():
        return
    try:
        runtime = project_path(WORK / "ollama")
        runtime.mkdir(parents=True, exist_ok=True)
        with startup_lock(runtime / "startup.lock"):
            try:
                with socket.create_connection(("127.0.0.1", 11434), timeout=.35):
                    return
            except (ConnectionRefusedError, TimeoutError):
                pass
            old = read_state(runtime / "service.json")
            if 0 <= time.time() - old.get("started", 0) < 5:
                return
            env = prepare_env(runtime)
            profile = project_path(runtime / "profile")
            profile.mkdir(exist_ok=True)
            env.update(USERPROFILE=str(profile), HOME=str(profile), HOMEDRIVE=profile.drive,
                       HOMEPATH=str(profile)[len(profile.drive):],
                       OLLAMA_MODELS=str(project_path(models)), OLLAMA_HOST="127.0.0.1:11434",
                       OLLAMA_NO_CLOUD="1")
            with project_path(runtime / "ollama.log").open("ab") as output:
                worker = subprocess.Popen([executable, "serve"], cwd=runtime, env=env,
                                          stdout=output, stderr=subprocess.STDOUT,
                                          creationflags=subprocess.CREATE_NO_WINDOW)
            write_state(runtime / "service.json", {"pid":worker.pid,"started":time.time()})
    except (OSError, RuntimeError, ValueError, TypeError) as error:
        print(f"本地模型启动检查：{error}", file=log, flush=True)


def focus_browser(pid):
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    windows = []

    @callback_type
    def collect(window, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(window) and user32.GetWindowTextLengthW(window):
            windows.append(window)
        return True

    user32.EnumWindows(collect, 0)
    if windows:
        user32.ShowWindow(windows[0], 9)
        user32.SetForegroundWindow(windows[0])
    return bool(windows)


def open_login(runtime, address, env, revision=None):
    marker = runtime / "browser.json"
    browser = read_state(marker)
    if browser.get("address") == address and browser.get("revision") == revision:
        pid = browser.get("pid")
        opened = browser.get("opened")
        if type(pid) is int and (focus_browser(pid) or
                isinstance(opened, (int, float)) and 0 <= time.time() - opened < 8):
            return
    for name, parts in (("Google", ("Chrome", "Application", "chrome.exe")),
                        ("Microsoft", ("Edge", "Application", "msedge.exe"))):
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                     os.environ.get("LOCALAPPDATA")):
            if not base:
                continue
            executable = Path(base, name, *parts)
            if executable.is_file():
                profile = project_path(runtime / "browser-profile")
                proc = subprocess.Popen([str(executable), f"--user-data-dir={profile}",
                    f"--disk-cache-dir={runtime / 'browser-cache'}", "--disable-background-mode",
                    "--disable-background-networking", "--disable-component-update",
                    "--disable-breakpad", "--no-first-run", f"--app={address}"],
                    cwd=HERE, env=env, creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                write_state(marker, {"pid": proc.pid, "address": address, "opened": time.time(),
                                     "revision": revision})
                return
    raise RuntimeError(f"未检测到 Chrome 或 Edge。请在支持的浏览器打开 {address}")


def main():
    if sys.version_info < (3, 10):
        raise RuntimeError("平台需要 Python 3.10 或以上版本。")
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--formal", dest="demo", action="store_false", help="启动正式教学模式")
    mode.add_argument("--demo", dest="demo", action="store_true", help=argparse.SUPPRESS)
    parser.set_defaults(demo=True)
    parser.add_argument("--no-browser", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    runtime = project_path(WORK / ("platform-demo" if args.demo else "platform"))
    runtime.mkdir(parents=True, exist_ok=True)
    env = prepare_env(runtime)
    state_path = runtime / "service.json"
    log_path = project_path(runtime / "启动日志.txt")
    with startup_lock(runtime / "startup.lock"), log_path.open("a", encoding="utf8") as log:
        state = read_state(state_path)
        running = ready(state, args.demo)
        saved = None
        if args.demo:
            if state.get("demo_folder"):
                saved = project_path(runtime / state["demo_folder"] / "teaching.sqlite")
                if saved.parent.parent != runtime or not saved.parent.name.startswith("demo-") or not saved.is_file():
                    raise RuntimeError("请核实本机隔离体验库路径，旧数据已保留。")
            elif running:
                raise RuntimeError("当前服务缺少体验库位置，请检查启动记录。")
            revision, display = demo_revisions()
            if running and state.get("revision") != revision:
                print("检测到本机教学代码或资源清单更新，准备重新加载。", file=log, flush=True)
                retire_demo(runtime, state)
                running = False
        if not running:
            instance = secrets.token_hex(16)
            worker = [sys.executable, "-B", str(HERE / "launch.py"), "--managed", instance]
            if args.demo:
                worker.append("--demo")
                if saved:
                    worker.extend(["--resume-demo", str(saved)])
            worker_env = dict(env, SMARTEDU_DEMO_REVISION=revision) if args.demo else env
            proc = subprocess.Popen(worker, cwd=HERE, env=worker_env, stdout=log,
                                    stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                for attempt in range(180):
                    state = read_state(state_path)
                    if state.get("instance") == instance and ready(state, args.demo):
                        break
                    if proc.poll() is not None:
                        raise RuntimeError(f"门户服务启动失败，退出码 {proc.returncode}。")
                    time.sleep(.15)
                else:
                    raise RuntimeError("门户健康检查超时。")
            except BaseException:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=5)
                raise
            print("门户启动成功。", file=log, flush=True)
        else:
            print("复用运行中的门户。", file=log, flush=True)
        address = f"http://127.0.0.1:{state['port']}/portal/"
        start_local_model(log)
        print(address)
        if not args.no_browser:
            view_revision = f"{state['instance']}:{display}" if args.demo else None
            open_login(runtime, address, env, view_revision)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        print(f"虚拟仿真实训平台：{error}", file=sys.stderr)
        mode = "platform" if "--formal" in sys.argv else "platform-demo"
        print(f"请查看项目内 {WORK / mode / '启动日志.txt'}", file=sys.stderr)
        sys.exit(1)
