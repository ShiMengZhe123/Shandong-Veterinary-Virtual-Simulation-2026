"""RFID 物联网教学台。招标 28–30 页，接线按功能端口示意，实物测量单独记录。"""
import json
import math
import re

from simulation import apply, bounded_int, fresh


# 名称、实验原理、功能连接、操作指导、允许的教学动作。
HF = "电脑 → RS232 → ISO 15693 原理板 → 13.56 MHz 天线 ⇄ 练习标签"
SCOPE = "ISO 15693 原理板 → {} → 示波器"
LESSONS = (
    ("RFID 系统的信号调制", "包络高低随基带符号改变，载波的周期与包络变化分开观察。",
     SCOPE.format("编码与调制测点"), "输入两组不同的二进制序列，核对高低包络与每个符号的位置。", "modulate"),
    ("RF 信号功率放大", "相同负载条件下，输出与输入的功率比等于电压比的平方。",
     SCOPE.format("功放输入与输出测点"), "保持输入幅度，改变教学电压增益，比较输出幅度及功率比。", "amplify"),
    ("末级输出调制载波信号", "功率级输出仍含调制包络。对照输入，检查放大后峰值是否超过限幅阈值。",
     SCOPE.format("末级输出测点"), "逐渐增大输入或增益，找到教学电路开始削顶的位置。", "clip"),
    ("FSK 解调", "按符号窗比较零交叉次数，识别两个不同的相对频率。",
     SCOPE.format("标签返回与 FSK 解调测点"), "输入每窗的整周期数（2 或 4），以逗号隔开。对比高低频对应的比特。", "fsk"),
    ("ASK 解调", "在每个符号窗取包络幅值，与判决门限比较。",
     SCOPE.format("标签返回与 ASK 解调测点"), "输入归一化幅度序列，改变判决门限并比较输出。", "ask"),
    ("RFID 系统的天线", "感应电压与线圈法向的夹角有关。理想投影随夹角余弦变化。",
     "读写器天线 ⇄ 探测线圈 → 示波器", "固定间距，分别比较平行、倾斜和正交放置时的感应幅度。", "angle"),
    ("盘存 · INVENTORY", "盘存返回当前天线区域内响应的标签清单。", HF, "改变在场标签数量，盘存后比较数量与编号。", "inventory"),
    ("静默 · STAY QUIET", "静默标签不再响应常规盘存。", HF, "先盘存，再静默一号标签。再次盘存后恢复该标签。", "scan quiet ready"),
    ("选卡 · SELECT", "选择一个目标后，后续选中操作只针对这个标签。", HF, "盘存两张卡，分别选择目标并读取第 0 块。", "scan select read"),
    ("恢复就绪 · RST TO READER", "按招标命令名展示恢复就绪语义，先后比较静默与就绪状态的盘存响应。", HF, "静默一号标签，盘存，再恢复就绪并复查响应。具体命令名以原理板手册为准。", "quiet scan ready"),
    ("写应用族标识 · WRITE AFI", "应用族标识 AFI 可用于按应用筛选标签。", HF, "写入一个字节，切换筛选条件，对比盘存结果。", "afi filter info"),
    ("锁定应用族标识 · LOCK AFI", "AFI 锁定后，同一标签不再接受该标识的修改。", HF, "写入并锁定 AFI，更换数值再次写入，核对拒绝及保留值。只在教学模拟中锁定。", "afi lock_afi info"),
    ("读取单块 · RD SINGLE BLK", "单块寻址通过块号取得对应内容。", HF, "读取第 0、1 块，比较已写入与空白块。", "read"),
    ("写入单块 · WR SINGLE BLK", "单块写入只改变目标块，随后须回读核验。", HF, "写入最多 8 字节文本，分别读取目标块与相邻块。", "write read"),
    ("锁定块 · LOCK BLOCK", "锁定位限制后续写入，仍可读取原值。", HF, "写入并锁定一个模拟块，再写入不同数据，检查拒绝与回读。", "write lock read"),
    ("读取多块 · RD MULTI BLK", "由起始地址和数量确定连续块范围。", HF, "从第 0 块开始读取两个以上块，再从末块发起越界请求。", "reads"),
    ("写入多块 · WR MULTI BLK", "连续写入时一段数据对应一块。这里先校验整批，再更新教学标签。", HF, "以逗号分隔各块文本，写入后指定相同范围回读。", "writes reads"),
    ("写数据格式标识 · WRITE DSFID", "DSFID 描述用户数据的组织格式，独立于应用族标识。", HF, "修改 DSFID 并读取系统信息，同时核对 AFI 保持原值。", "dsfid info"),
    ("锁定数据格式标识 · LOCK DSFID", "数据格式标识锁定后无法再次写入。", HF, "写入并锁定 DSFID，重写并核对拒绝。锁定只作用于模拟标签。", "dsfid lock_dsfid info"),
    ("读取系统信息 · GET SYS INFO", "系统信息可显示标签编号、AFI、DSFID 与存储组织。", HF, "先读取信息，再修改两个标识并比较回读差异。", "info afi dsfid"),
    ("查询多块状态 · GET M B S STS", "按连续块范围查询各块的锁定状态。", HF, "锁定一个教学块，读取覆盖它的范围，比较相邻状态。", "lock security"),
    ("HF 13.56 MHz ISO 14443", "同场多卡可能同时响应，选卡让后续交互面向单卡。", "电脑 → 读写器 → 13.56 MHz 天线 ⇄ Type A 标签", "盘存单卡与双卡，比较冲突提示，然后选择目标卡。", "inventory select"),
    ("HF 13.56 MHz ISO 15693", "只有位于当前天线通道的教学标签参与盘存。", HF, "将原理板通道从 1 切至 2，观察一号标签的可见性，切回 1 后读取。", "channel scan read"),
    ("UHF 900 MHz ISO 18000-6", "超高频多标签盘存可返回多个标识，再按标识选择标签。", "电脑 → 6C 读写模块 → UHF 天线 ⇄ 6C 标签", "模拟多标签入场，选择一张写入数据，切换后核对两卡内容。", "inventory select write read"),
    ("LF 125 kHz ID 卡读取", "低频识别模块在卡进入感应区域后输出序列号。", "电脑 ← 串口或 USB ← 125 kHz 一体机 ⇄ ID 卡", "模拟移入与移出 ID 卡，比较串口回读的标识。", "presence"),
    ("微波 2.4 GHz 读取", "有源标签按广播间隔主动发送，接收端在观测窗内统计。", "电脑 ← 2.4 GHz 模块 ← 有源标签", "设置广播周期和观测时长，计算从第一个完整周期起的理论报文数。", "broadcast"),
    ("智能开机验证", "教学开关根据已登记的练习卡和当前读卡结果改变指示灯状态。", "练习标签 → 读卡器 → 模拟开机指示灯", "登记一号卡，刷不同练习卡，对比指示灯，再撤销登记。", "register switch revoke"),
    ("EAS 商品防盗与电子商品监控", "未结算商品带有效标记经过检测区时会产生提示。", "商品标签 ⇄ EAS 检测区 → 报警指示灯", "为模拟商品设置监控标记，比较结算前后通过检测区时的提示。", "mark gate checkout"),
    ("天线信号探测", "在同轴圆环近场教学模型中，随轴向间距增加，归一化场强减弱。", "13.56 MHz 天线 ⇄ 信号探测板 → 示波器", "以线圈半径为单位改变相对距离，比较探测幅度衰减。", "distance"),
    ("天线巡检标签", "轮询天线通道可分辨标签在哪个天线区域被读到。", "电脑 → 读写器 → 天线多路复用器 ⇄ 标签", "选择两个标签的所在通道，巡检四个通道，再移动标签比较。", "sweep"),
    ("标签返回信号解码", "用简化的双相编码示意从一对电平的跳变方向还原每一位。", SCOPE.format("标签返回测点"), "每两位为一组，教学约定 01 表示 0，10 表示 1。输入相同电平对检查错误定位。", "decode"),
    ("射频调制系数控制", "由包络最大值和最小值计算调制系数 m = (A大 − A小) / (A大 + A小)。", SCOPE.format("调制包络测点"), "固定高幅度，调整低幅度，对照调制系数和包络变化。", "depth"),
    ("天线测试", "将同一位置的场强检测读数与参考读数比较，分辨相对变化。", "读写器天线 ⇄ 场强检测板 → 测量仪", "固定方向和距离，输入教学参考与比较幅度，核对幅度比例。实际合格限值以设备手册为准。", "compare"),
)


def integer(values, key, low, high):
    if values.get(key) in ("", None):
        raise ValueError("请填写必需的整数参数")
    return bounded_int(values[key], None, low, high)


def series(text, allowed):
    values = re.split("[，,]", text)
    if len(values) > 16 or any(not re.fullmatch(allowed, v) for v in values):
        raise ValueError("请按提示输入 1 至 16 个数，以逗号分隔")
    return list(map(int, values))


def signal(op, args):
    """Normalized illustrative signal, no physical reader calibration."""
    text = args.get("text", "")
    if op == "modulate":
        if not re.fullmatch("[01]{1,16}", text):
            raise ValueError("输入 1 至 16 位二进制符号")
        levels = [100 if char == "1" else 25 for char in text]
        return f"编码 {text} · 相对包络为 25% / 100%", levels
    if op in ("amplify", "clip"):
        amplitude = integer(args, "a", 1, 100)
        gain = integer(args, "b", 1, 10)
        output = amplitude * gain
        if op == "clip":
            label = "削顶" if output > 100 else "未削顶"
            return f"限幅 100 · 峰值 {min(output, 100)} · {label}", [min(output, 100), min(output/4, 100)]*3
        return f"输出幅度 {output} · 理想功率比 {gain ** 2} 倍", [amplitude, output]
    if op == "fsk":
        cycles = series(text, "[24]")
        return "解调结果 " + "".join("1" if n == 4 else "0" for n in cycles), cycles
    if op == "ask":
        levels = series(text, r"(?:[0-9]{1,2}|100)")
        threshold = integer(args, "a", 1, 100)
        return "解调结果 " + "".join("1" if v >= threshold else "0" for v in levels), levels
    if op == "decode":
        if not re.fullmatch("(?:[01]{2}){1,16}", text):
            raise ValueError("请成对输入 2 至 32 个二进制符号")
        bits = ""
        for index in range(0, len(text), 2):
            if text[index] == text[index + 1]:
                raise ValueError(f"第 {index // 2 + 1} 对没有跳变")
            bits += text[index]
        return "教学解码 " + bits, [int(v) for v in text]
    if op == "angle":
        angle = integer(args, "a", 0, 90)
        return f"相对感应幅度 {100 * math.cos(math.radians(angle)):.2f}%", []
    if op == "distance":
        ratio = integer(args, "a", 0, 10)
        return f"相对场强 {100 / (1 + ratio**2)**1.5:.3f}%", []
    high = integer(args, "a", 1, 100)
    low = integer(args, "b", 0, 100)
    if op == "depth":
        if low > high:
            raise ValueError("低幅度不能超过高幅度")
        return f"调制系数 {100*(high-low)/(high+low):.2f}%", [high, low]*3
    return f"比较幅度为参考值的 {100*low/high:.2f}%", [high, low]


def teaching_state(lesson):
    template = {22:"e02-17", 24:"e04-03", 25:"e01-03", 26:"e05-05"}.get(lesson, "e03-03")
    state = fresh(template)
    state["open"] = True
    fields = ("protocol", "selected", "tags", "channel", "filter", "serial_required", "open", "recognition_mode", "inventory_mode")
    state = {key:state[key] for key in fields}
    if lesson == 9:
        state["tags"]["TRAINING-02"] = fresh(template)["tags"]["TRAINING-01"]
        state["tags"]["TRAINING-02"]["blocks"]["0"] = "SECOND"
    return state


def block_action(state, op, args):
    first = integer(args, "block", 0, 7)
    count = 1
    if op in ("reads", "security"):
        count = integer(args, "count", 2, 8)
    if op == "security":
        items = apply(state, "security_range", {"block": first, "value": count})["blocks"]
        return "；".join(f"块 {item['block']} " + ("已锁" if item["locked"] else "可写") for item in items)
    if op == "lock":
        apply(state, "lock", {"block":first})
        return f"已锁定模拟块 {first}"
    if op in ("write", "writes"):
        parts = re.split("[，,]", args["text"]) if op == "writes" else [args["text"]]
        if op == "writes" and len(parts) < 2:
            raise ValueError("连续写入至少需要两块内容")
        if len(parts) > 8-first or any(not v.strip() or len(v.encode()) > 8 for v in parts):
            raise ValueError("块范围为 0–7，每块须写入 1–8 字节")
        for index, value in enumerate(parts, first):
            apply(state, "write", {"block":index, "value":value})
        count = len(parts)
    if first+count > 8:
        raise ValueError("读取范围超出教学块 0–7")
    result = [apply(state, "read", {"block":index}) for index in range(first, first+count)]
    return state["selected"] + " · " + "；".join(
        f"块 {row['block']} = {row['data'] or '空'}" + ("（已锁）" if row["locked"] else "") for row in result)


def operate(state, op, args):
    if op in ("read", "write", "reads", "writes", "security", "lock"):
        return block_action(state, op, args)
    if op == "inventory":
        number = integer(args, "a", 1, 2)
        if number == 2:
            state["tags"].setdefault("TRAINING-02", fresh("e03-03")["tags"]["TRAINING-01"])
        else:
            state["tags"].pop("TRAINING-02", None)
            state["selected"] = "TRAINING-01"
    if op == "filter":
        apply(state, "filter", {"value":integer(args, "a", 0, 255)})
    if op in ("scan", "inventory", "filter"):
        response = apply(state, "inventory", {})
        tags = response["tags"]
        return f"检出 {len(tags)} 张 · " + ("、".join(tags) or "无响应") + (" · 多卡冲突" if response["collision"] else "")
    if op == "select":
        key = "TRAINING-0" + str(integer(args, "a", 1, 2))
        return "当前选中 " + apply(state, "select", {"value":key})["selected"]
    if op in ("quiet", "ready"):
        apply(state, "sleep" if op == "quiet" else "wake", {})
        return "一号标签" + ("已静默" if op == "quiet" else "已恢复就绪")
    if op == "info":
        info = apply(state, "system_info", {})
        return (f"{info['tag']} · AFI {info['afi']} · DSFID {info['dsfid']} · "
                f"教学存储 {info['data_blocks']} 块，每块 {info['block_bytes']} 字节")
    if op in ("lock_afi", "lock_dsfid"):
        result = apply(state, op, {})
        return f"已锁定 {result['field'].upper()} = {result['value']}"
    if op in ("afi", "dsfid", "channel"):
        value = integer(args, "a", 1, 4) if op == "channel" else integer(args, "a", 0, 255)
        apply(state, op, {"value":value})
        return ("已切换至天线通道 " if op == "channel" else f"已写入 {op.upper()} = ") + str(value)
    if op == "presence":
        return "序列号 " + apply(state, "inventory", {})["tags"][0] if integer(args, "a", 0, 1) else "感应区内无卡"
    if op == "broadcast":
        period = integer(args, "a", 100, 10000)
        duration = integer(args, "b", 100, 60000)
        config = apply(state, "set_tag_config", {"value":period})
        return f"{config['tag']} · 理想接收 {duration // config['broadcast_ms']} 帧"
    if op in ("register", "revoke"):
        state["registered"] = op == "register"
        return "已登记一号练习卡" if state["registered"] else "登记已撤销"
    if op == "switch":
        allowed = integer(args, "a", 1, 2) == 1 and state.get("registered")
        return "已登记 · 模拟灯亮" if allowed else "未登记 · 模拟灯灭"
    if op in ("mark", "checkout"):
        if op == "checkout" and not state.get("marked"):
            raise ValueError("请先设置商品监控标记")
        state["marked"] = op == "mark"
        return "监控标记有效" if state["marked"] else "已结算 · 监控标记解除"
    if op == "gate":
        return "模拟检测区报警" if state.get("marked") else "模拟检测区无报警"
    if op == "sweep":
        channels = [integer(args, key, 1, 4) for key in ("a", "b")]
        return "；".join(f"通道 {n} · " + ("、".join(f"{i} 号卡" for i,c in enumerate(channels,1) if c==n) or "空")
                         for n in range(1, 5))
    raise ValueError("当前实验不支持该操作")


def lesson_catalog():
    return [{"id":n,"title":title,"principle":principle,"diagram":diagram,
             "guide":guide,"actions":actions.split()}
            for n,(title,principle,diagram,guide,actions) in enumerate(LESSONS,1)]


def bench(db, actor, method, data):
    """Persist by authenticated owner. Concurrent or duplicate submissions require a refresh."""
    owner = actor["id"]
    if method == "GET":
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='iot_rfid_bench'").fetchone():
            return {"lessons":lesson_catalog(),"records":[]}
        rows = db.execute("""SELECT lesson,revision,entry,created FROM iot_rfid_bench b
            WHERE owner=? AND revision>(SELECT max(revision) FROM iot_rfid_bench
            WHERE owner=b.owner AND lesson=b.lesson)-30 ORDER BY lesson,revision DESC""",(owner,))
        return {"lessons":lesson_catalog(), "records":[{"lesson":lesson,"revision":rev,"created":created,
                 **json.loads(entry)} for lesson,rev,entry,created in rows]}
    if method != "POST" or actor["role"] not in ("teacher", "student", "admin"):
        raise PermissionError("当前身份仅可查看硬件实验指导")
    lesson = integer(data, "lesson", 1, len(LESSONS))
    op = data["action"]
    if op not in LESSONS[lesson-1][4].split() + ["reset", "observation"]:
        raise ValueError("请选择当前实验的有效操作")
    args = data.get("args", {})
    if not isinstance(args,dict) or set(args)-{"a","b","text","block","count","equipment","note"}:
        raise ValueError("实验输入字段不正确")
    if any(not isinstance(v,str) or len(v)>160 for v in args.values()):
        raise ValueError("请使用不超过 160 个字符的输入")
    db.execute("""CREATE TABLE IF NOT EXISTS iot_rfid_bench(
        owner INTEGER NOT NULL REFERENCES users(id), lesson INTEGER NOT NULL, revision INTEGER NOT NULL,
        snapshot TEXT NOT NULL, entry TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(owner,lesson,revision))""")
    prev = db.execute("""SELECT revision,snapshot FROM iot_rfid_bench WHERE owner=? AND lesson=?
        ORDER BY revision DESC LIMIT 1""",(owner,lesson)).fetchone()
    revision = prev[0] if prev else 0
    if type(data.get("revision")) is not int or data["revision"] != revision:
        raise FileExistsError("实验记录已变化，请刷新后核对最新结果")
    state = json.loads(prev[1]) if prev else teaching_state(lesson)
    samples = []
    if op == "observation":
        if not args.get("equipment","").strip() or not args.get("note","").strip():
            raise ValueError("请填写仪器编号、接线与实测值，注明单位")
        result = "现场手记 · 待教师复核"
    elif op == "reset":
        state = teaching_state(lesson)
        result = "已复位本项教学仿真，保留既有记录"
    elif lesson in (1,2,3,4,5,6,29,31,32,33):
        result, samples = signal(op,args)
    else:
        result = operate(state,op,args)
    entry = {"action":op,"args":args,"result":result,"samples":samples}
    saved = db.execute("""INSERT INTO iot_rfid_bench(owner,lesson,revision,snapshot,entry)
        VALUES(?,?,?,?,?)""",(owner,lesson,revision+1,json.dumps(state),json.dumps(entry,ensure_ascii=False)))
    created = db.execute("SELECT created FROM iot_rfid_bench WHERE rowid=?",(saved.lastrowid,)).fetchone()[0]
    return {"lesson":lesson,"revision":revision+1,"created":created,**entry}
