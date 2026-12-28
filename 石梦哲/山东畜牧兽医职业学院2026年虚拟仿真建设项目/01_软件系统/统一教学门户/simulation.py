
"""Deterministic teaching models. Frames here belong only to the project simulator."""
import json
import re
from copy import deepcopy
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_bytes())
PROGRAMS = {
    "e02-01": ("issue", "credit", "debit", "retire"),
    "e02-02": ("layout",),
    "e02-03": ("inventory", "authorize", "write", "read"),
    "e02-04": ("issue", "credit", "debit", "balance"),
    "e02-05": ("authorize", "write_control", "read_control"),
    "e02-06": ("authorize", "flag", "read_control"),
    "e02-07": ("inventory", "issue", "credit", "debit"),
    "e02-08": ("open", "inventory", "close"),
    "e02-09": ("open", "inventory"),
    "e02-10": ("reject credential", "authorize"),
    "e02-11": ("authorize", "write", "read"),
    "e02-12": ("issue", "credit", "debit"),
    "e02-13": ("authorize", "flag"),
    "e02-14": ("encode", "decode"),
    "e02-15": ("issue_once", "credit", "debit", "reject disabled"),
    "e02-16": ("sleep", "inventory", "wake", "inventory"),
    "e02-17": ("present_second", "inventory", "select"),
    "e01-05": ("open", "inventory", "close"),
    "e01-02": ("layout","read","reject read_only"),
    "e03-07": ("open", "inventory", "close"),
    "e05-04": ("open", "inventory", "close"),
    "e05-02": ("write", "read"),
    "e03-03": ("inventory", "write", "read"),
    "e03-04": ("write", "lock", "reject locked"),
    "e03-05": ("channel", "inventory"),
    "e03-18": ("filter", "inventory"),
    "e03-19": ("afi", "inventory"),
    "e03-20": ("dsfid", "layout"),
    "e03-21": ("layout",),
    "e03-22": ("lock", "security"),
    "e03-23": ("sleep", "inventory"),
    "e04-02": ("layout",),
    "e04-03": ("inventory", "select"),
    "e04-05": ("inventory", "select", "write", "read"),
    "e04-06": ("write", "lock", "reject locked", "security"),
    "e04-09": ("open", "inventory", "close"),
    "e04-11": ("open", "inventory", "select", "write", "read", "close"),
    "e04-13": ("encode", "decode"),
    "e01-03": ("inventory", "read"),
    "e05-05": ("inventory",),
    "e05-07": ("sleep", "inventory", "wake"),
    "e06-01": ("connect", "join_sensor", "read_joined", "leave_sensor", "reject node_offline"),
    "e06-02": ("connect", "sample"),
    "e06-03": ("connect", "sample"),
    "e06-04": ("connect", "sample"),
    "e06-05": ("connect", "sample"),
    "e06-06": ("connect", "display"),
    "e06-07": ("connect", "relay"),
    "e06-08": ("connect", "sample"),
    "e06-09": ("connect", "ping"),
    "e06-10": ("connect", "discover"),
    "e06-11": ("connect", "read_sensor"),
    "e06-12": ("connect", "set_sensor", "verify_sensor"),
    "e06-15": ("connect", "read_joined", "obstruct_link", "reject link_unavailable", "clear_link", "read_recovered"),
    "e06-16": ("connect", "node_inventory", "join_sensor", "node_inventory_joined",
               "leave_sensor", "node_inventory_left"),
    "e06-14": ("connect", "read_contact", "activate_contact", "read_active_contact", "clear_contact", "read_clear_contact"),
    "e06-18": ("connect", "sample", "irrigate", "sample"),
    "e01-01": ("present_card", "grant_card", "present_card", "relock_door"),
    "e01-04": ("present_card", "inspect_access", "grant_card", "present_card", "inspect_access"),
    "e01-06": ("reject port_closed", "open", "inventory", "close"),
    "e01-07": ("encode_access", "decode_access", "reject parity"),
    "e03-01": ("inventory", "borrow_book", "reject already_borrowed", "return_book"),
    "e03-06": ("layout", "borrow_book", "read_loan", "return_book", "read_loan"),
    "e03-08": ("reject port_closed", "open", "inventory", "close"),
    "e03-09": ("open", "inventory", "write", "read", "close"),
    "e03-10": ("open", "write", "lock", "reject locked", "security", "close"),
    "e03-11": ("open", "inventory_mode", "filter", "inventory", "close"),
    "e03-12": ("open", "channel", "reject channel", "channel", "write", "read", "close"),
    "e03-13": ("open", "inventory", "system_info", "close"),
    "e03-24": ("open", "sleep", "inventory", "wake", "inventory", "close"),
    "e04-08": ("open", "reader_status", "close", "reject port_closed"),
    "e04-10": ("present_second", "recognition_mode", "inventory", "select", "inventory"),
    "e05-06": ("read_tag_config", "set_tag_config", "read_tag_config"),
    "e05-08": ("reject port_closed", "open", "sleep", "inventory", "wake", "inventory", "close"),
    "e05-09": ("encode", "decode", "reject invalid_encoding"),
    "e03-02": ("layout", "read", "reject invalid_block", "security"),
    "e03-14": ("open", "afi", "lock_afi", "reject locked_afi", "system_info", "close"),
    "e03-15": ("open", "dsfid", "lock_dsfid", "reject locked_dsfid", "system_info", "close"),
    "e03-16": ("open", "lock", "security_range", "reject invalid_range", "close"),
    "e03-17": ("open", "radio_mode", "reject modulation", "radio_probe", "radio_mode", "radio_probe", "close"),
    "e03-25": ("encode", "reject invalid_encoding", "decode"),
    "e04-01": ("gate_entry", "reject parked", "gate_exit", "gate_report"),
    "e04-04": ("inventory", "retire_tag", "reject disable_canceled", "retire_tag", "confirm_retire", "inventory"),
    "e04-07": ("configure_tariff", "gate_entry", "gate_exit", "gate_report"),
    "e04-12": ("open", "inventory", "retire_tag", "confirm_retire", "reject retired_tag", "close"),
    "e05-01": ("register_badge", "record_checkin", "reject duplicate_checkin", "record_checkout", "attendance_report"),
    "e05-03": ("reject unregistered", "register_badge", "sleep", "reject sleeping_badge", "wake", "record_checkin", "attendance_report"),
    "e06-13": ("reject socket_closed", "open_loopback", "send_loopback", "close_loopback", "reject socket_closed"),
    "e06-17": ("connect", "api_version", "api_channels", "reject invalid_command", "api_command"),
}
REJECTION_ACTIONS = {
    "credential": "authorize", "disabled": "debit", "locked": "write",
    "node_offline": "read_joined", "link_unavailable": "read_joined", "read_only": "write",
    "port_closed": "inventory", "parity": "decode_access", "already_borrowed": "borrow_book",
    "channel": "write", "invalid_encoding": "decode",
    "invalid_block":"read", "locked_afi":"afi", "locked_dsfid":"dsfid",
    "invalid_range":"security_range", "modulation":"radio_mode",
    "parked":"gate_entry", "disable_canceled":"retire_tag", "retired_tag":"read",
    "duplicate_checkin":"record_checkin", "unregistered":"record_checkin",
    "sleeping_badge":"record_checkin", "socket_closed":"send_loopback", "invalid_command":"api_command",
}
SERIAL_LABS = {
    "e01-05", "e01-06", "e02-08", "e02-09", "e03-07", "e03-08", "e03-09",
    "e03-10", "e03-11", "e03-12", "e03-13", "e03-24", "e04-08", "e04-09",
    "e04-11", "e05-04", "e05-08",
    "e03-14", "e03-15", "e03-16", "e03-17", "e04-12",
}
PROTOCOLS = {"e01":"125K", "e02":"14443", "e03":"15693", "e04":"18000-6C", "e05":"2.4G", "e06":"WSN"}
OPTIONAL_OPERATIONS = {
    "e03-10": {
        "read": "回读当前模拟块的内容与锁定状态。",
        "system_info": "读取教学块数、块长度、AFI 和 DSFID。",
        "afi": "设置模拟 AFI，范围为 0 至 255。",
        "dsfid": "设置模拟 DSFID，范围为 0 至 255。",
        "lock_afi": "锁定模拟 AFI。",
        "lock_dsfid": "锁定模拟 DSFID。",
    },
    "e03-19": {"lock_afi": "锁定教学 AFI，再尝试修改并观察拒绝。"},
    "e03-20": {"lock_dsfid": "锁定教学 DSFID，再尝试修改并观察拒绝。"},
    "e03-22": {"security_range": "从当前块开始读取连续块的锁定状态。参数为块数（1 至 8）。"},
    "e06-18": {
        "set_actuator": "设置执行器。在参数中填写 ID=on 或 ID=off，例如 shade=on。",
        "read_actuators": "回读遮阳帘 shade、通风 ventilation、天窗 skylight、水帘 cooling_pad、喷灌 irrigation 的开关。",
    },
}
AGRICULTURE_ACTUATORS = ("shade", "ventilation", "skylight", "cooling_pad", "irrigation")
WSN_CHANNELS = {
    "temperature_C": {"label": "温度", "unit": "°C", "minimum": -20, "maximum": 60, "initial": 23},
    "humidity_pct": {"label": "相对湿度", "unit": "%", "minimum": 0, "maximum": 100, "initial": 48},
    "co2_ppm": {"label": "二氧化碳浓度", "unit": "ppm", "minimum": 0, "maximum": 5000, "initial": 610},
    "smoke_demo_ppm": {"label": "烟雾教学读数", "unit": "ppm", "minimum": 0, "maximum": 1000, "initial": 14},
}
WSN = {
    "e06-01": {"pm2_5_ug_m3": 37},
    "e06-15": {"pm2_5_ug_m3": 37},
    "e06-02": {"temperature_C": 23, "humidity_pct": 48},
    "e06-03": {"smoke_demo_ppm": 14},
    "e06-04": {"vibration_demo_mm_s": 2.4},
    "e06-05": {"motion": False},
    "e06-08": {"beam_blocked": True},
    "e06-18": {"air_C":23, "humidity_pct":48, "soil_C":20, "moisture_pct":32, "co2_ppm":610, "lux":940},
}
GUIDES = {
    "reject invalid_block":"在块号输入 8 并执行读取，检查越界拒绝。",
    "lock_afi":"锁定 AFI 标志并保留该值。",
    "lock_dsfid":"锁定 DSFID 标志并保留该值。",
    "reject locked_afi":"再次设置 AFI，观察锁定拒绝。",
    "reject locked_dsfid":"再次设置 DSFID，观察锁定拒绝。",
    "security_range":"填入起始块和读取块数，回读连续块锁定状态。",
    "reject invalid_range":"将起始块设为 7、读取块数设为 2，验证越界。",
    "radio_mode":"依次输入 ask 和 fsk，切换教学调制方式。",
    "reject modulation":"输入 unsupported，检查不支持的调制方式。",
    "radio_probe":"回读当前模拟调制方式及测试码元。",
    "gate_entry":"让教学标签入场，确认记录已建立。",
    "gate_exit":"输入模拟停留分钟数，计算演示费用并结算。",
    "gate_report":"回读当前车辆与结算记录。",
    "configure_tariff":"设置每 30 分钟的模拟积分（1 至 20）。",
    "reject parked":"重复让同一标签入场，观察拒绝。",
    "retire_tag":"第一次输入 arm 预备，之后输入 cancel 验证撤销或 confirm 确认销毁模拟标签。",
    "confirm_retire":"确认销毁已经进入预备状态的虚拟标签。",
    "reject disable_canceled":"输入 cancel，核对模拟标签仍然保留。继续前输入 arm 重新准备。",
    "reject retired_tag":"读取已被注销的教学标签，确认无法回读。",
    "register_badge":"将当前教学标签登记到考勤系统。",
    "record_checkin":"执行模拟签到。",
    "record_checkout":"执行模拟签退。",
    "attendance_report":"回读教学考勤事件和当前状态。",
    "reject duplicate_checkin":"同一标签再次签到，检查重复拒绝。",
    "reject unregistered":"登记前尝试签到。",
    "reject sleeping_badge":"静默后尝试签到，验证标签不可见。",
    "open_loopback":"打开进程内教学 Socket 通道。",
    "send_loopback":"输入教学字符串并检查字节长度和回显。",
    "close_loopback":"关闭教学 Socket 通道。",
    "reject socket_closed":"在通道关闭时尝试发送，验证无回显。",
    "api_version":"查询本机教学接口版本。",
    "api_channels":"查询教学接口通道。",
    "api_command":"输入 humidity_pct，读取模拟相对湿度。",
    "reject invalid_command":"输入 unknown，验证命令失败及错误码。",
    "present_card": "识别教学卡 TRAINING-01，观察控制器的授权结果及门锁状态。",
    "grant_card": "将 TRAINING-01 加入模拟控制器的授权名单。",
    "inspect_access": "观察读取器、控制器判定及门锁三个环节的状态。",
    "relock_door": "关闭模拟门锁并核对复位。",
    "encode_access": "输入 0 至 65535 的教学编号，观察教学 26 位数据和奇偶校验位。",
    "decode_access": "留空回读刚生成的教学帧，或输入 26 位二进制。",
    "reject parity": "将已生成帧的首位翻转再提交，观察校验错误。",
    "borrow_book": "执行测试书目借阅，观察标签借出状态。",
    "reject already_borrowed": "对同一测试书目再次借阅，观察重复借阅拒绝。",
    "return_book": "归还当前测试书目。",
    "read_loan": "回读测试书目的标签借阅标志。",
    "reject port_closed": "在串口关闭时扫描，检查设备返回的端口状态。",
    "inventory_mode": "在输入框输入 afi 来启用应用族筛选，或者输入 all 取消筛选。",
    "reject channel": "先在输入框切换到 2 号通道，再尝试写入 1 号通道的测试标签。",
    "system_info": "读取教学标签能力、标签标识与存储属性。",
    "reader_status": "回读已打开的模拟串口配置及读取器状态。",
    "recognition_mode": "输入 selected，设置仅扫描已选标签，或 all 浏览全部。",
    "read_tag_config": "检查教学有源标签的广播间隔。",
    "set_tag_config": "输入 100 至 10000 的整数作为模拟广播间隔，单位毫秒。",
    "reject invalid_encoding": "输入 zz，检查无效十六进制被拒绝。",
    "join_sensor": "将教学节点 PM25 加入已连接的协调器，在输入框填写 PM25。",
    "read_joined": "读取 PM25 的模拟颗粒物浓度，在输入框填写 PM25。",
    "leave_sensor": "让 PM25 退出模拟网络，在输入框填写 PM25。",
    "reject node_offline": "再次读取 PM25，确认离网节点不能返回读数。",
    "obstruct_link": "加入教学遮挡，观察节点保持入网时链路与读数可达性的变化。",
    "reject link_unavailable": "尝试读取 PM25，确认模拟链路中断时不返回旧读数。",
    "clear_link": "移除教学遮挡，准备重新读取当前数据。",
    "read_recovered": "输入 PM25，回读恢复后的模拟测量值。",
    "node_inventory": "查询协调器的当前节点清单。",
    "node_inventory_joined": "重新查询节点清单，核对 PM25 已加入。",
    "node_inventory_left": "节点离网后再次查询，核对清单已经更新。",
    "read_contact": "通过教学网关读取挂接的模拟开关量节点，确认初始输入。",
    "reject read_only": "尝试写入教学只读卡，核对模型拒绝且原数据保持。",
    "activate_contact": "触发模拟应急按钮，模拟常开输入闭合。",
    "read_active_contact": "读取模拟输入，核对触发状态。",
    "clear_contact": "复位模拟按钮，恢复常开状态。",
    "read_clear_contact": "读取模拟输入，核对触发被复位。",
    "layout": "检查模拟块区和控制属性。", "issue": "向当前测试标签发放演示账户。",
    "credit": "充值模拟积分。", "debit": "扣除积分并检查余额。", "retire": "注销当前测试账户。",
    "inventory": "查看当前可见的测试标签。", "authorize": "验证项目内置教学凭据 demo。",
    "write": "将教学文本写入数据块。", "read": "读取并核对该数据块。",
    "write_control": "为演示状态写入控制字。", "read_control": "读取控制字和布尔状态。",
    "flag": "切换教学控制位。", "balance": "读取模拟积分余额。",
    "open": "选择「打开串口」，提交当前串口配置。", "close": "选择「关闭串口」并执行。扫描结束后串口不会自动关闭。",
    "encode": "将文本按 UTF-8 转为十六进制。", "decode": "验证十六进制可逆转码。",
    "issue_once": "发放只能成功扣减一次的模拟积分账户。",
    "sleep": "将测试标签置为静默。", "wake": "恢复测试标签。",
    "present_second": "加入第二张项目测试标签。", "select": "从扫描列表选中目标测试标签。",
    "lock": "锁定当前模拟块。", "security": "检查模拟块锁定状态。",
    "channel": "选择教学多路复用器的通道。", "filter": "按教学 AFI 筛选。",
    "afi": "设置教学应用族标识。", "dsfid": "设置教学数据格式标识。",
    "connect": "连接模拟网关。", "sample": "读取当前场景输入。",
    "discover": "执行「查询传感器」，记录通道 ID、单位和教学设值范围。",
    "read_sensor": "执行「读取传感器」，在参数中输入通道 ID，例如 humidity_pct。",
    "set_sensor": "执行「设置模拟数据」，在参数中输入 通道ID=整数，例如 humidity_pct=62。",
    "verify_sensor": "执行「回读核对」，输入刚设置的通道 ID，核对回读值。",
    "ping": "检查与模拟网关的请求往返。", "display": "更新模拟数码显示。",
    "relay": "切换模拟继电器状态。", "irrigate": "启动模拟喷灌并观察土壤湿度变化。",
}
def serial_settings(value=None):
    value = value or {}
    if not isinstance(value, dict):
        raise ValueError("串口配置必须为对象")
    try:
        result = {"baud": int(value.get("baud",9600)), "bits": int(value.get("bits",8)),
            "parity": value.get("parity","N"), "stop": int(value.get("stop",1)),
            "timeout_ms": int(value.get("timeout_ms",1000))}
    except (ValueError,TypeError):
        raise ValueError("串口配置无效") from None
    if (result["baud"] not in (1200,2400,4800,9600,19200,38400,57600,115200)
        or result["bits"] not in (7,8) or result["parity"] not in ("N","E","O")
        or result["stop"] not in (1,2) or not 1<=result["timeout_ms"]<=5000):
        raise ValueError("串口配置超出教学范围")
    return result

def fresh(experiment):
    family = PROTOCOLS.get(experiment[:3])
    if not family:
        raise ValueError("未知实验")
    return {"protocol":family,"open":False,"serial_required":experiment in SERIAL_LABS,
        "serial":serial_settings(),"linked":False,
        "joined_nodes":{"PM25"} if experiment=="e06-15" else set(),
        "link_obstructed":False,"link_obstruction_seen":False,"retired_nodes":set(),
        "tags":{"TRAINING-01":{"blocks":{"0":"WELCOME"},"authorized":False,"quiet":False,
            "issued":False,"once":False,"used":False,"balance":0,"control":0,
            "flag":False,"afi":0,"dsfid":0,"locked":[],"channel":1}},
        "selected":"TRAINING-01","channel":1,"filter":None,"relay":False,"display":"",
        "inventory_mode":"all","recognition_mode":"all","broadcast_ms":1000,
        "access_allowed":False,"door_unlocked":False,"access_decision":None,"access_frame":"",
        "values": deepcopy(WSN.get(experiment, {"temperature_C": 23, "humidity_pct": 48})),
        "sensor_values": {key: channel["initial"] for key, channel in WSN_CHANNELS.items()},
        "last_sensor_write": None, "encoded": "",
        "contact_active": False, "contact_touched": False,
        "actuators": dict.fromkeys(AGRICULTURE_ACTUATORS, False) if experiment == "e06-18" else {},}

class Rejected(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code

def bounded_int(value, default, low, high):
    if value in ("",None):
        return default
    if isinstance(value,bool) or not re.fullmatch(r"[0-9]{1,6}",str(value)):
        raise ValueError("需要整数输入")
    number=int(value)
    if not low<=number<=high:
        raise ValueError(f"输入范围 {low}–{high}")
    return number

def sensor_operation(state, op, raw):
    if op == "discover":
        return {"sensors": [
            {"id": key, **{field: channel[field] for field in ("label", "unit", "minimum", "maximum")}}
            for key, channel in WSN_CHANNELS.items()
        ]}
    text = raw.strip() if isinstance(raw, str) else ""
    sensor_id, _, value = text.partition("=") if op == "set_sensor" else (text, "", "")
    sensor_id = sensor_id.strip()
    channel = WSN_CHANNELS.get(sensor_id)
    if channel is None:
        raise Rejected("unknown_sensor", "请输入有效通道 ID，例如 humidity_pct")
    if op == "set_sensor":
        value = value.strip()
        if not re.fullmatch(r"-?[0-9]{1,5}", value):
            raise Rejected("sensor_value", "请使用 通道ID=整数 格式")
        number = int(value)
        low, high = channel["minimum"], channel["maximum"]
        if not low <= number <= high:
            raise Rejected("sensor_range", f'设值必须在 {low} 至 {high} {channel["unit"]} 之间')
        state["sensor_values"][sensor_id] = number
        state["last_sensor_write"] = (sensor_id, number)
    reading = state["sensor_values"][sensor_id]
    if op == "verify_sensor" and state["last_sensor_write"] != (sensor_id, reading):
        raise Rejected("sensor_readback", "请回读刚才设置的通道")
    return {"sensor": sensor_id, "value": reading, "unit": channel["unit"], "simulated": True}

def apply(state, op, args):
    tag=state["tags"][state["selected"]]
    raw=args.get("value")
    protocol=state["protocol"]
    if op in EXTENDED_OPERATIONS:
        return extension(state,op,raw)
    if op in ("open","close"):
        if protocol=="WSN":
            raise ValueError("WSN 实验使用网关连接")
        if op=="open":
            state["serial"]=serial_settings(args.get("serial"))
        state["open"]=op=="open"
        return {"open":state["open"],"settings":state["serial"]}
    if protocol=="WSN":
        if op=="connect":
            state["linked"]=True
            return {"connected":True,"network":"WSN 教学网关"}
        if not state["linked"]:
            raise Rejected("offline","请先连接模拟网关")
        if op in ("node_inventory","node_inventory_joined","node_inventory_left"):
            nodes=state["joined_nodes"]
            if op=="node_inventory_joined" and "PM25" not in nodes:
                raise Rejected("not_joined","请先将 PM25 加入教学网络")
            if op=="node_inventory_left" and ("PM25" in nodes or "PM25" not in state["retired_nodes"]):
                raise Rejected("not_retired","须先实际执行 PM25 离网")
            return {"coordinator":"教学协调器","nodes":sorted(nodes),"simulated":True}
        if op in ("obstruct_link","clear_link"):
            if op=="clear_link" and not state["link_obstructed"]:
                raise Rejected("link_already_clear","教学链路当前没有遮挡")
            state["link_obstructed"]=op=="obstruct_link"
            state["link_obstruction_seen"]=True
            return {"node":"PM25","joined":True,"reachable":not state["link_obstructed"],"simulated":True}
        if op in ("join_sensor", "read_joined", "leave_sensor", "read_recovered"):
            if raw != "PM25":
                raise Rejected("unknown_node", "请输入教学节点 ID PM25")
            nodes = state["joined_nodes"]
            if op == "join_sensor":
                nodes.add(raw)
                state["retired_nodes"].discard(raw)
                return {"node":raw, "joined":True}
            if raw not in nodes:
                if op == "leave_sensor":
                    raise Rejected("not_joined", "节点尚未入网，无法执行离网")
                raise Rejected("node_offline", "节点未加入模拟网络")
            if op == "leave_sensor":
                nodes.remove(raw)
                state["retired_nodes"].add(raw)
                return {"node":raw, "joined":False}
            if state["link_obstructed"]:
                raise Rejected("link_unavailable","节点仍已入网，教学遮挡使本次读数不可达")
            if op=="read_recovered" and not state["link_obstruction_seen"]:
                raise Rejected("no_link_change","请先模拟并移除遮挡")
            return {"node":raw, "channel":"pm2_5_ug_m3",
                    "value":state["values"]["pm2_5_ug_m3"], "unit":"µg/m³", "simulated":True}
        if op in ("discover", "read_sensor", "set_sensor", "verify_sensor"):
            return sensor_operation(state, op, raw)
        if op in ("read_contact","activate_contact","read_active_contact","clear_contact","read_clear_contact"):
            if op=="activate_contact":
                state.update(contact_active=True,contact_touched=True)
            elif op=="clear_contact":
                if not state["contact_active"]:
                    raise Rejected("contact_idle","模拟按钮尚未触发")
                state["contact_active"]=False
            elif op=="read_active_contact" and not state["contact_active"]:
                raise Rejected("contact_idle","输入仍为常开状态")
            elif op=="read_clear_contact" and (state["contact_active"] or not state["contact_touched"]):
                raise Rejected("contact_not_reset","先触发再复位模拟按钮")
            contact="closed" if state["contact_active"] else "open"
            return {"gateway":"d07-34","node":"d07-23","contact":contact,"active":state["contact_active"],
                    "frame":{"type":"digital_input","state":int(state["contact_active"])},
                    "simulated":True}
        if op=="sample":
            return dict(state["values"])
        if op=="ping":
            return {"reply":"pong","transport":"in-process"}
        if op=="display":
            state["display"]=str(raw or "23.0")[:12]
            return {"display":state["display"]}
        if op=="relay":
            state["relay"]=not state["relay"]
            return {"relay":state["relay"]}
        if op=="read_actuators":
            return {"actuators": dict(state["actuators"]), "simulated": True}
        if op=="set_actuator":
            text = raw.strip() if isinstance(raw, str) else ""
            name, _, setting = text.partition("=")
            name, setting = name.strip(), setting.strip()
            if name not in state["actuators"]:
                raise Rejected("unknown_actuator", "请输入已登记的农业执行器 ID")
            if setting not in ("on", "off"):
                raise Rejected("actuator_setting", "开关值必须为 on 或 off")
            enabled = setting == "on"
            if name == "irrigation" and enabled and not state["actuators"][name]:
                state["values"]["moisture_pct"] = min(100, state["values"]["moisture_pct"] + 5)
            state["actuators"][name] = enabled
            return {"actuator": name, "enabled": enabled, "simulated": True}
        if op=="irrigate" and "moisture_pct" in state["values"]:
            state["actuators"]["irrigation"] = True
            state["relay"]=True
            state["values"]["moisture_pct"]=min(100,state["values"]["moisture_pct"]+5)
            return {"irrigation":True,"moisture_pct":state["values"]["moisture_pct"]}
        raise ValueError("当前网关不支持该动作")
    serial_ops = {"inventory", "sleep", "wake", "read", "write", "lock", "security", "channel", "security_range",
                  "inventory_mode", "filter", "reader_status", "system_info"}
    if state["serial_required"] and not state["open"] and op in serial_ops:
        raise Rejected("port_closed", "请先打开教学串口，再执行读取器操作")
    if op in ("present_card", "grant_card", "inspect_access", "relock_door"):
        if op in ("present_card", "grant_card") and raw not in (None, "", "TRAINING-01"):
            raise Rejected("unknown_card", "只接受教学卡 TRAINING-01")
        if op == "grant_card":
            state["access_allowed"] = True
        elif op == "present_card":
            state["access_decision"] = "accepted" if state["access_allowed"] else "denied"
            state["door_unlocked"] = state["access_allowed"]
        elif op == "relock_door":
            state["door_unlocked"] = False
        return {"reader":"TRAINING-01", "decision":state["access_decision"],
                "authorized":state["access_allowed"], "unlocked":state["door_unlocked"]}
    if op == "encode_access":
        block = f"{bounded_int(raw, 23, 0, 65535):024b}"
        state["access_frame"] = f"{block[:12].count('1') % 2}{block}{1 - block[12:].count('1') % 2}"
        return {"bits":state["access_frame"], "simulated":True}
    if op == "decode_access":
        frame = str(raw or state["access_frame"])
        if not re.fullmatch(r"[01]{26}", frame):
            raise Rejected("frame_length", "教学帧必须包含 26 个二进制位")
        if frame[:13].count("1") % 2 or frame[13:].count("1") % 2 != 1:
            raise Rejected("parity", "教学帧奇偶校验失败")
        return {"number":int(frame[1:-1], 2), "simulated":True}
    if op in ("borrow_book", "return_book", "read_loan"):
        borrowed = tag.get("borrowed", False)
        if op == "borrow_book" and borrowed:
            raise Rejected("already_borrowed", "测试书目已借出")
        if op == "return_book" and not borrowed:
            raise Rejected("not_borrowed", "测试书目尚未借出")
        if op != "read_loan":
            tag["borrowed"] = op == "borrow_book"
        return {"book":state["selected"], "borrowed":tag.get("borrowed", False)}
    if op == "inventory_mode":
        if raw not in ("all", "afi"):
            raise Rejected("inventory_mode", "请输入 all 或 afi")
        state["inventory_mode"] = raw
        state["filter"] = 0 if raw == "afi" else None
        return {"mode": raw, "afi": state["filter"]}
    if op == "recognition_mode":
        if raw not in ("all", "selected"):
            raise Rejected("recognition_mode", "请输入 all 或 selected")
        state["recognition_mode"] = raw
        return {"recognition_mode": raw}
    if op == "reader_status":
        return {"reader":"UHF 教学读取器", "open":state["open"], "serial":state["serial"]}
    if op == "system_info":
        return {**apply(state, "layout", args), "tag":state["selected"],
                "features":["AFI", "DSFID", "block_lock"], "simulated":True}
    if op in ("read_tag_config", "set_tag_config"):
        if op == "set_tag_config":
            state["broadcast_ms"] = bounded_int(raw, 1000, 100, 10000)
        return {"tag":state["selected"], "broadcast_ms":state["broadcast_ms"]}
    if op=="inventory":
        visible=[name for name,item in state["tags"].items() if not item["quiet"] and not item.get("retired")
                 and (protocol!="15693" or (item["channel"]==state["channel"]
                 and state["filter"] in (None,item["afi"])))
                 and (state["recognition_mode"]!="selected" or name==state["selected"])]
        return {"tags":sorted(visible),"collision":protocol=="14443" and len(visible)>1}
    if op=="present_second" and protocol in ("14443", "18000-6C"):
        state["tags"].setdefault("TRAINING-02",deepcopy(fresh("e02-01")["tags"]["TRAINING-01"]))
        return {"present":sorted(state["tags"])}
    if op=="select":
        name=str(raw or ("TRAINING-01" if protocol=="18000-6C" else "TRAINING-02"))
        if protocol=="18000-6C" and state["recognition_mode"]=="selected":
            visible=[key for key, item in state["tags"].items() if not item["quiet"]]
        else:
            visible=apply(state,"inventory",{})["tags"]
        if name not in visible:
            raise Rejected("not_visible","该测试标签不可见")
        state["selected"]=name
        return {"selected":name}
    if op=="wake":
        tag["quiet"]=False
        return {"quiet":False}
    if tag["quiet"]:
        raise Rejected("quiet","测试标签静默")
    if op=="sleep":
        tag["quiet"]=True
        return {"quiet":True}
    if op=="layout":
        if protocol=="18000-6C":
            return {"regions":["教学识别码","模拟用户区"],"selected":state["selected"],
                    "data_blocks":8,"block_bytes":8,"allocated":sorted(tag["blocks"]),"teaching_format":True}
        return {"data_blocks":4 if protocol=="14443" else 8,"block_bytes":8,
                "allocated":sorted(tag["blocks"]),"afi":tag["afi"],"dsfid":tag["dsfid"],"teaching_format":True}
    if op=="authorize" and protocol=="14443":
        tag["authorized"] = raw=="demo"
        if not tag["authorized"]:
            raise Rejected("credential","教学凭据不匹配")
        return {"authorized":True}
    if protocol=="14443" and op in ("read","write","write_control","read_control","flag") and not tag["authorized"]:
        raise Rejected("authorization","请先验证教学凭据")
    if op in ("read","write","lock","security"):
        if tag.get("retired"):
            raise Rejected("retired_tag","模拟标签已注销")
        if protocol == "15693" and state["channel"] != tag["channel"]:
            raise Rejected("channel", "当前天线通道未读到目标教学标签")
        try:
            block=str(bounded_int(args.get("block"),0,0,3 if protocol=="14443" else 7))
        except ValueError as error:
            raise Rejected("invalid_block",str(error)) from error
        if op=="write":
            if protocol=="125K":
                raise Rejected("read_only","125K 教学标签只读")
            if block in tag["locked"]:
                raise Rejected("locked","模拟块已锁定")
            value=str(raw or "HELLO")
            if len(value.encode("utf8"))>8:
                raise ValueError("演示块最多容纳 8 字节")
            tag["blocks"][block]=value
        if op=="lock" and block not in tag["locked"]:
            tag["locked"].append(block)
        return {"block":int(block),"data":tag["blocks"].get(block,""),"locked":block in tag["locked"]}
    if protocol=="15693" and op=="security_range":
        first=bounded_int(args.get("block"),0,0,7)
        try:
            count=bounded_int(raw,1,1,8-first)
        except ValueError as error:
            raise Rejected("invalid_range",str(error)) from error
        return {"blocks":[{"block":block,"locked":str(block) in tag["locked"]}
                          for block in range(first,first+count)],"teaching_format":True}
    if protocol=="15693" and op in ("lock_afi","lock_dsfid"):
        field=op.removeprefix("lock_")
        tag[op]=True
        return {"field":field,"locked":True,"value":tag[field]}
    if protocol=="15693" and op in ("channel","filter","afi","dsfid"):
        if op == "filter" and state["inventory_mode"] == "all" and "inventory_mode" in state.get("operations", ()):
            raise Rejected("inventory_mode", "请先启用 AFI 筛选")
        if tag.get("lock_"+op):
            raise Rejected("locked_"+op,"该测试标签标识已锁定")
        limit=4 if op=="channel" else 255
        model=state if op in ("channel","filter") else tag
        model[op]=bounded_int(raw,1,1 if op=="channel" else 0,limit)
        return {op:model[op]}
    if protocol=="14443" and op in ("issue","issue_once","retire","balance","credit","debit"):
        if op in ("issue","issue_once"):
            if tag["issued"]:
                raise Rejected("already_issued","测试账户已发放")
            tag.update(issued=True,balance=0,once=op=="issue_once",used=False)
        elif not tag["issued"] or (tag["once"] and tag["used"] and op=="debit"):
            raise Rejected("disabled","测试账户未启用或一次性积分已扣减")
        elif op=="retire":
            tag.update(issued=False,balance=0)
        elif op in ("credit","debit"):
            amount=bounded_int(raw,10 if op=="credit" else 3,1,10000)
            if op=="credit":
                tag["balance"]+=amount
            else:
                if amount>tag["balance"]:
                    raise Rejected("insufficient","模拟积分余额不足")
                tag["balance"]-=amount
                tag["used"]=True
        return {"balance":tag["balance"],"issued":tag["issued"],"once":tag["once"],"used":tag["used"]}
    if protocol=="14443" and op in ("write_control","read_control","flag"):
        if op=="write_control":
            tag["control"]=bounded_int(raw,16,0,255)
        if op=="flag":
            tag["flag"]=not tag["flag"]
        return {"control":tag["control"],"flag":tag["flag"]}
    if op=="encode":
        state["encoded"]=str(raw or "IoT").encode("utf8").hex()
        return {"hex":state["encoded"]}
    if op=="decode":
        try:
            return {"text":bytes.fromhex(str(raw or state["encoded"])).decode("utf8")}
        except (ValueError,UnicodeError):
            raise Rejected("invalid_encoding", "输入必须为有效的 UTF-8 十六进制") from None
    raise ValueError("此动作未接入当前教学模型")

EXTENDED_OPERATIONS = {
    "radio_mode","radio_probe","gate_entry","gate_exit","gate_report","configure_tariff","retire_tag","confirm_retire",
    "register_badge","record_checkin","record_checkout","attendance_report","open_loopback",
    "send_loopback","close_loopback","api_version","api_channels","api_command",
}


def extension(state, op, raw):
    tag=state["tags"][state["selected"]]
    if op.startswith("radio_"):
        if not state["open"]:
            raise Rejected("port_closed","请先打开教学串口")
        if op=="radio_mode":
            if raw not in ("ask","fsk"):
                raise Rejected("modulation","当前教学模型支持 ask、fsk")
            state["modulation"]=raw
        mode=state.get("modulation","ask")
        return {"mode":mode,"symbols":[1,0,1,0],"carrier_demo":"幅度切换" if mode=="ask" else "频率切换"}
    if op.startswith("gate_") or op=="configure_tariff":
        if op=="configure_tariff":
            state["tariff"]=bounded_int(raw,2,1,20)
        elif op=="gate_entry":
            if state.get("parked"):
                raise Rejected("parked","该教学车辆已经入场")
            state["parked"]=True
        elif op=="gate_exit":
            if not state.get("parked"):
                raise Rejected("not_parked","未找到入场记录")
            minutes=bounded_int(raw,35,1,1440)
            state["parked"]=False
            bill={"minutes":minutes,"credits":((minutes+29)//30)*state.get("tariff",2)}
            state.setdefault("bills",[]).append(bill)
        return {"vehicle":state["selected"],"in_lot":state.get("parked",False),
                "credits_per_30min":state.get("tariff",2),"bills":list(state.get("bills",()))}
    if op in ("retire_tag","confirm_retire"):
        if state["serial_required"] and not state["open"]:
            raise Rejected("port_closed","先打开教学串口")
        if op=="confirm_retire" and state.pop("armed",False):
            tag["retired"]=True
        elif op=="retire_tag" and raw=="arm":
            state["armed"]=True
        elif op=="retire_tag" and raw=="cancel" and state.pop("armed",False):
            raise Rejected("disable_canceled","已撤销教学销毁，标签仍然有效")
        else:
            raise Rejected("retire_confirmation","请先执行输入 arm 的预备操作，再选确认销毁")
        return {"armed":state.get("armed",False),"retired":tag.get("retired",False)}
    if op in ("register_badge","record_checkin","record_checkout","attendance_report"):
        log=state.setdefault("attendance",[])
        if op=="register_badge":
            state["registered"]=True
        if op in ("record_checkin","record_checkout"):
            if not state.get("registered"):
                raise Rejected("unregistered","请先登记教学标签")
            if tag["quiet"]:
                raise Rejected("sleeping_badge","教学标签静默")
            wanted=op=="record_checkin"
            if wanted==state.get("checked_in",False):
                raise Rejected("duplicate_checkin" if wanted else "not_checked_in","考勤状态拒绝此操作")
            state["checked_in"]=wanted
            log.append({"sequence":len(log)+1,"event":"in" if wanted else "out"})
        return {"badge":state["selected"],"checked_in":state.get("checked_in",False),"log":list(log)}
    if op.endswith("_loopback"):
        if op=="send_loopback":
            if not state.get("socket"):
                raise Rejected("socket_closed","教学通道尚未打开")
            message=str(raw or "WSN")
            return {"payload":message,"bytes":len(message.encode("utf8")),"transport":"in-process"}
        state["socket"]=op=="open_loopback"
        return {"connected":state["socket"],"transport":"in-process"}
    if not state["linked"]:
        raise Rejected("offline","先连接模拟网关")
    if op=="api_version":
        return {"version":1,"transport":"teaching-replay"}
    if op=="api_channels":
        return sensor_operation(state,"discover",raw)
    if raw not in WSN_CHANNELS:
        raise Rejected("invalid_command","教学接口未登记该通道")
    return sensor_operation(state,"read_sensor",raw)


def replay(experiment, actions):
    if experiment not in PROGRAMS:
        raise ValueError("该条目已收录，实验操作尚未接入")
    if not isinstance(actions,list) or len(actions)>100:
        raise ValueError("无效的实验记录")
    steps=PROGRAMS[experiment]
    allowed = {REJECTION_ACTIONS[step.split()[1]] if step.startswith("reject ") else step
               for step in steps} | {"authorize", "debit"}
    allowed.update(OPTIONAL_OPERATIONS.get(experiment, ()))
    state=fresh(experiment)
    state["operations"] = allowed
    events=[]
    progress=0
    for data in actions:
        if not isinstance(data,dict) or not isinstance(data.get("op"),str):
            raise ValueError("操作格式无效")
        op=data["op"]
        if op not in allowed:
            raise ValueError("此操作不属于当前实验")
        if len(str(data.get("value","")))>80:
            raise ValueError("操作输入过长")
        try:
            result=apply(state,op,data)
            outcome=op
            ok=True
        except Rejected as error:
            result={"error":str(error),"code":error.code}
            outcome="reject "+error.code
            ok=False
        if progress<len(steps) and outcome==steps[progress]:
            progress+=1
        payload=json.dumps(result,ensure_ascii=False,separators=(",",":"))
        events.append({"operation":op,"ok":ok,"result":result,"text":payload,
                       "hex":payload.encode("utf8").hex(" ").upper()})
    return {"events":events,"progress":progress,"total":len(steps),
            "complete":progress==len(steps),"protocol":state["protocol"]}

