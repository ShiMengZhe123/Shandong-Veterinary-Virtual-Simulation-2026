"""Run the installed C# teaching client with the authenticated learner's own action history."""
import json
import os
from pathlib import Path
import shutil
import subprocess

CLIENT = Path(__file__).resolve().parents[2] / "03_教学资源/物联网应用开发/CSharp/publish/IoTLab.dll"
CASES = {"mall", "card", "residence", "parking", "access", "staff", "vehicle", "campus", "asset", "warehouse"}


def evaluate(case, actions):
    dotnet = shutil.which("dotnet")
    if not dotnet or not CLIENT.is_file():
        raise ValueError("此服务器未部署 .NET 8 运行时或 C# 教学客户端，请联系教师。")
    try:
        result = subprocess.run(
            [dotnet, str(CLIENT), "business"], cwd=CLIENT.parent, timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            input=json.dumps({"case": case, "actions": actions}), capture_output=True,
            env=dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1"),
            encoding="utf-8", check=True,
        )
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ValueError("C# 教学客户端未正常响应，操作未写入。请检查 .NET 8 运行环境。") from exc


def handle(db, actor, method, data):
    case = data.get("case")
    if method != "POST" or not isinstance(case, str) or case not in CASES:
        raise ValueError("请选择课程中的开发案例。")
    owner = actor["id"]
    # Retain previous attempts, including rejected actions, when a new round begins.
    db.execute("""CREATE TABLE IF NOT EXISTS iot_case_events(
        owner INTEGER, lesson TEXT, revision INTEGER, action TEXT,
        created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(owner,lesson,revision))""")
    reset_at = db.execute("""SELECT COALESCE(MAX(revision),0) FROM iot_case_events
        WHERE owner=? AND lesson=? AND action IS NULL""", (owner, case)).fetchone()[0]
    rows = db.execute("""SELECT action FROM iot_case_events
        WHERE owner=? AND lesson=? AND revision>? ORDER BY revision""", (owner, case, reset_at))
    actions = [row[0] for row in rows]
    revision = reset_at + len(actions)
    operation = data.get("operation", "read")
    if operation == "read":
        return dict(evaluate(case, actions), revision=revision)
    if actor["role"] not in ("teacher", "student", "admin"):
        raise PermissionError("观察账号可查看案例和源码，请用师生账号操作。")
    if type(data.get("revision")) is not int or data["revision"] != revision:
        raise FileExistsError("本轮已有新操作，请重新打开案例读取最新进度。")
    if operation == "restart":
        if not actions:
            raise ValueError("当前已是新一轮。")
        action = None
        actions = []
    elif operation == "apply":
        action = data.get("action")
        if not isinstance(action, str) or not action.strip() or len(action)>160 or not action.isprintable():
            raise ValueError("请输入 1 至 160 个可显示字符。")
        if len(actions) >= 200:
            raise ValueError("本轮已达 200 条记录，请开始新一轮。")
        actions.append(action)
    else:
        raise ValueError("请选择执行操作或重新实训。")
    value = evaluate(case, actions)
    db.execute("INSERT INTO iot_case_events(owner,lesson,revision,action) VALUES(?,?,?,?)",
               (owner, case, revision+1, action))
    return dict(value, revision=revision+1)
