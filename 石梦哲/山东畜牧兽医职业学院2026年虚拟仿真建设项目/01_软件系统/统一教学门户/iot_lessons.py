"""Shared teaching-system definitions for the existing IoT workbench."""
from functools import lru_cache
from pathlib import Path
import runpy

SYSTEMS = {
    "virtual": "物联网虚拟仿真实验平台",
    "basic": "物联网基础实验系统",
    "development": "物联网应用开发教学实验系统",
    "rfid": "RFID物联网实验教学系统",
}
LANGUAGES = ("Python", "C#", "Java", "Android")
TOPOLOGY_LABS = ("e02-03", "e03-03", "e06-02")
DEVICES = {
    "125K": ("125 kHz 读卡器、控制器、门禁、只读教学卡", "电源→读卡器，PC→串口，教学卡→射频区", "125 kHz 标签序列号用于身份识别，权限由模拟控制器保存。"),
    "14443": ("ISO 14443 读写器、教学卡、PC、电源", "电源→读写器，PC→串口，教学卡→13.56 MHz 射频区", "近场读写包含寻卡、选择、模拟授权和块访问。项目报文与密钥仅用于教学仿真。"),
    "15693": ("ISO 15693 读写器、天线、多路复用器、教学卡", "PC→读写器→复用器→天线→教学卡", "通过寻卡、块访问、AFI、DSFID 和块安全状态理解标签管理。"),
    "18000-6C": ("UHF 读写器、EPC 教学标签、PC、电源", "PC→读写器，天线→UHF 标签", "通过盘点、选择、读写和锁定理解 UHF 标签管理，销毁操作限模拟数据。"),
    "2.4G": ("2.4 GHz 有源读写器、教学标签、PC", "PC→有源读写器←2.4 GHz 教学标签", "通过主动上报、休眠、唤醒和考勤记录理解有源识别。"),
    "WSN": ("无线网关、对应传感器、继电器及执行器、PC", "PC→网络→网关→无线传感器；网关→继电器→执行器", "传感器经网关采集，状态及范围校验决定数据读取和执行器联动。"),
}


def supports(system, lab):
    if system not in SYSTEMS:
        return False
    if system == "virtual":
        return lab in TOPOLOGY_LABS
    if system == "rfid":
        return lab[:3] in ("e01", "e02", "e03", "e04", "e05")
    return True


def lesson_metadata(lab, title, protocol):
    equipment, topology, principle = DEVICES[protocol]
    return {
        "goal": "完成“" + title + "”，解释请求、设备状态变化及回读结果，并分析拒绝原因。",
        "principle": principle,
        "equipment": equipment,
        "topology": topology,
        "interface": "POST /api/iot/run，JSON 字段 lab、actions，动作字段 op、value、block、serial。",
        "environment": "浏览器操作 Python 服务端教学状态机。四语言源码在各自运行环境中编译或执行，浏览器设备操作为教学仿真。",
        "assessment": "完成顺序由服务端根据真实操作重算，成绩由教师按报告和日志填写。",
        "sourcePage": 24,
        "systems": [key for key in SYSTEMS if supports(key, lab)],
    }


@lru_cache(maxsize=1)
def python_cases():
    """Expose the classroom actions from the shipped client, without executing login or a lab."""
    client = Path(__file__).resolve().parents[2] / "03_教学资源/物联网应用开发/experiment_client.py"
    if not client.is_file():
        return []
    cases = runpy.run_path(str(client))["CASES"]
    return [
        {"case": case, "lab": lab,
         "actions": [{"op": operation, "value": value} for operation, value in actions]}
        for case, (lab, actions) in cases.items()
    ]
