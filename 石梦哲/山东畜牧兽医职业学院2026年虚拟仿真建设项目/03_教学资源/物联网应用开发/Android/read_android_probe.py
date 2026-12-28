"""Android 网关实训上位机示例，读取快照或单次调整已授权的仿真设备组。"""
import argparse
import getpass
import json
import re
import socket


def read_snapshot(code, value=None):
    if not re.fullmatch("[0-9]{6}", code):
        raise ValueError("请从 Android 巡检页面读取六位口令")
    if value is not None and (type(value) is not int or not 0 <= value <= 100):
        raise ValueError("教学输入必须是 0 至 100 的整数")
    command = f"READ {code}" if value is None else f"APPLY {code} {value}"
    with socket.create_connection(("127.0.0.1", 18968), timeout=15) as client:
        client.sendall((command + "\n").encode("ascii"))
        with client.makefile("rb") as stream:
            response = stream.readline(65536)
    if response == b"DENIED\n":
        raise ValueError("请核对一次性口令及手机上的单次操作授权后重新共享")
    if not response.endswith(b"\n"):
        raise ValueError("未收到完整读数，请检查设备及端口转发")
    snapshot = json.loads(response.decode("utf8"))
    if not snapshot.get("simulation") or not isinstance(snapshot.get("devices"), list):
        raise ValueError("本次响应与巡检教学数据格式不符")
    if value is not None and snapshot.get("input") != value:
        raise ValueError("设备回读与请求输入不一致")
    return snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", type=int, help="对手机端已授权设备组设置教学输入（0–100）")
    args = parser.parse_args()
    try:
        data = read_snapshot(getpass.getpass("请输入手机上的一次性口令："), args.apply)
        print(data["summary"])
        print(json.dumps(data["devices"], ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError) as problem:
        raise SystemExit(f"读取失败，{problem}") from problem
