"""Configurable teaching components for topology simulation."""

RADIO_SENSORS = {
    "d07-07": ("pressure", "hPa", 850, 1100),
    "d07-08": ("angle", "°", -180, 180),
    "d07-09": ("displacement", "mm", 0, 100),
    "d07-10": ("torque", "N·m", 0, 25),
    "d07-11": ("force", "N", -100, 100),
    "d07-12": ("liquid_level", "cm", 0, 200),
    "d07-13": ("speed", "rpm", 0, 3000),
    "d07-14": ("distance", "mm", 0, 2000),
    "d07-15": ("temperature", "°C", -20, 250),
    "d07-17": ("gas_signal", "% 模拟量程", 0, 100),
    "d07-18": ("sound_level", "dB (教学)", 30, 100),
    "d07-19": ("illumination", "lx", 0, 1000),
    "d08-03": ("smoke", "% 模拟量程", 0, 100),
    "d08-06": ("pm2_5", "µg/m³", 0, 500),
    "d08-07": ("illuminance", "lx", 0, 2000),
    "d08-08": ("vibration", "mm/s", 0, 30),
    "d09-03": ("smoke", "% 模拟量程", 0, 100),
    "d09-06": ("pm2_5", "µg/m³", 0, 500),
    "d09-07": ("vibration", "mm/s", 0, 30),
    "d10-03": ("smoke", "% 模拟量程", 0, 100),
    "d10-07": ("illuminance", "lx", 0, 2000),
    "d11-02": ("smoke", "% 模拟量程", 0, 100),
    "d11-03": ("illuminance", "lx", 0, 2000),
    "d11-05": ("pm2_5", "µg/m³", 0, 500),
    "d11-06": ("vibration", "mm/s", 0, 30),
    "d12-04": ("illuminance", "lx", 0, 2000),
    "d12-05": ("smoke", "% 模拟量程", 0, 100),
    "d12-07": ("co2", "ppm", 400, 5000),
}

DIGITAL_INPUTS = {
    "d07-16": "flame_detected",
    "d07-20": "reflection_detected",
    "d07-21": "metal_detected",
    "d07-22": "material_detected",
    "d07-30": "door_open",
    "d08-05": "presence",
    "d09-05": "infrared",
    "d10-06": "presence",
    "d11-04": "presence",
}

LOAD_OUTPUTS = {
    "d13-01": ("light_output", 100, "%"),
    "d13-02": ("speed", 1500, "rpm"),
    "d13-03": ("lock_engaged", 1, ""),
    "d13-04": ("exhaust_flow", 120, "m³/h"),
    "d13-05": ("mist_output", 200, "mL/h"),
    "d13-06": ("clean_air_flow", 150, "m³/h"),
    "d13-07": ("opening", 75, "°"),
    "d13-09": ("interior_shade", 100, "%"),
    "d13-10": ("exterior_shade", 100, "%"),
    "d13-11": ("cooling_output", 1800, "W"),
    "d13-12": ("heating_output", 750, "W"),
    "d13-13": ("pump_flow", 10, "L/min"),
}

RADIOS = {
    "d07": ("zigbee", "wsn"), "d08": ("lora", "lora"), "d09": ("bluetooth", "ble"),
    "d10": ("wifi", "wifi"), "d11": ("nb_iot", "nb-iot"), "d12": ("rf433", "433MHz"),
}
GATEWAYS = {"d08-01", "d09-01", "d10-01", "d12-01"}
CLIMATE = {"d08-02", "d09-02", "d10-02", "d11-01", "d12-02"}
RELAYS = {"d08-04", "d09-04", "d10-04", "d11-07", "d12-06"}
DISPLAYS = {"d07-26", "d08-09", "d09-08", "d10-05", "d11-08"}
ADDONS = {
    "d04-02": ("rfid_antenna", "iso15693", {"feed":"15693", "field":"15693"},
               ("range_pct", "模拟覆盖上限 (%)", 75, 1, 100)),
    "d04-03": ("rfid_mux", "iso15693", {"reader":"15693", **{f"ch{i}":"15693" for i in range(1,5)}},
               ("channel", "通道", 1, 1, 4)),
    "d05-02": ("access_controller", "lhf125k", {"reader":"125K", "output":"access"},
               ("threshold", "模拟授权输入阈值 (%)", 50, 1, 100)),
    "d05-03": ("door_operator", "lhf125k", {"control":"access"},
               ("hold_seconds", "模拟释放时长 (s)", 3, 1, 30)),
    "d07-31": ("encoder", "zigbee", {"radio":"wsn"},
               ("ppr", "每转脉冲数", 400, 1, 4096)),
    "d07-32": ("rf_bridge", "zigbee", {"input":"315MHz", "radio":"wsn"},
               ("address", "模拟遥控地址", 1, 1, 255)),
    "d07-33": ("remote_switch", "rf315", {"output":"315MHz"},
               ("address", "模拟遥控地址", 1, 1, 255)),
    "d10-08": ("router", "wifi", {"radio":"wifi", "network":"socket", "cell":"nb-iot"},
               ("clients", "教学接入容量", 8, 1, 64)),
}
RADIO_PORT_KINDS = {item[1] for item in RADIOS.values()} | {"access", "315MHz"}


def parameter(label, default, minimum, maximum):
    return {"label": label, "default": default, "min": minimum, "max": maximum}


def component(device_id):
    if device_id in ADDONS:
        role, protocol, ports, (key, label, default, low, high) = ADDONS[device_id]
        return {"behavior":role, "protocol":protocol, "ports":ports,
                "parameters":{key:parameter(label, default, low, high)}}
    protocol, radio = RADIOS.get(device_id[:3], ("zigbee","wsn"))
    ports = {"radio": radio}
    parameters = {}
    if device_id in RADIO_SENSORS:
        behavior = "analog_input"
        parameters = {"offset": parameter("零点修正", 0, -100, 100)}
    elif device_id in DIGITAL_INPUTS:
        behavior = "digital_input"
        parameters = {"threshold": parameter("模拟触发点 (%)", 50, 1, 100)}
    elif device_id in LOAD_OUTPUTS:
        behavior, protocol, ports = "relay_load", None, {"input": "relay"}
        _, capacity, unit = LOAD_OUTPUTS[device_id]
        if unit:
            parameters = {"capacity": parameter(f"额定输出 ({unit})", capacity, 1, 2 * capacity)}
    elif device_id in GATEWAYS:
        behavior, ports = "radio_gateway", {**ports, "network": "socket"}
        parameters = {"network_id": parameter("模拟网络号", 1, 1, 65535)}
    elif device_id in CLIMATE:
        behavior = "climate_input"
        parameters = {"temp_offset": parameter("温度修正 (°C)", 0, -10, 10)}
    elif device_id == "d07-24":
        behavior = "agriculture_input"
        parameters = {"probe_depth": parameter("模拟土壤探头深度 (cm)", 15, 5, 50)}
    elif device_id in DISPLAYS:
        behavior = "numeric_display"
        parameters = {"decimal_places": parameter("小数位数", 1, 0, 2)}
    elif device_id in ("d07-28", "d10-09"):
        behavior = "curtain_motor"
        parameters = {"travel": parameter("最大行程 (cm)", 180, 30, 500)}
    elif device_id == "d07-29":
        behavior = "radio_socket"
        parameters = {"load_w": parameter("模拟负载 (W)", 60, 1, 1000)}
    elif device_id in RELAYS:
        behavior, ports = "radio_relay", {**ports, "output":"relay"}
        parameters = {"threshold":parameter("吸合阈值 (%)", 50, 1, 100)}
    elif device_id == "d12-03":
        behavior = "soil_input"
        parameters = {"dry_offset":parameter("含水率修正 (百分点)", 0, -20, 20)}
    else:
        return None
    return {"behavior": behavior, "protocol": protocol, "ports": ports, "parameters": parameters}


def radio_joined(node, neighbors, by_id):
    radio = component(node["device"])["ports"]["radio"]
    return any(kind == radio and (
        by_id[key].get("behavior") == "router" and radio in ("wifi","nb-iot")
        or by_id[key].get("protocol") == node.get("protocol")
        and by_id[key].get("behavior") in ("gateway","radio_gateway")
    ) for key, kind in neighbors)


def read_parameter(node, field):
    return node.get("parameters", {}).get(field, component(node["device"])["parameters"][field]["default"])


def reader_online(node_id, by_id, adjacency):
    return (any(kind=="power" and by_id[key]["model"]=="power" for key,kind in adjacency[node_id])
            and any(kind=="serial" and by_id[key]["model"] in ("pc","bridge")
                    for key,kind in adjacency[node_id]))


def rfid_links(board, signal):
    """Apply antenna range and the selected multiplexed output before any read."""
    by_id = {node["id"]:node for node in board["nodes"]}
    for wire in board["links"]:
        muted = False
        if wire["kind"] == "15693":
            for key, port in (wire["a"], wire["b"]):
                node = by_id[key]
                if node.get("behavior") == "rfid_antenna" and port == "field":
                    muted |= signal > read_parameter(node,"range_pct")
                if node.get("behavior") == "rfid_mux" and port.startswith("ch"):
                    muted |= port != f'ch{int(read_parameter(node,"channel"))}'
        if not muted:
            yield wire


def rfid_tags(node_id, field, by_id, adjacency):
    tags, visited = set(), {node_id}
    queue = [node_id]
    for current in queue:
        for key, kind in adjacency[current]:
            if kind != field or key in visited:
                continue
            visited.add(key)
            role = by_id[key].get("behavior")
            if role == "rfid_tag":
                tags.add(f"SIM-{key[:8]}")
            elif role in ("rfid_antenna","rfid_mux"):
                queue.append(key)
    return sorted(tags)


def evaluate_component(node, neighbors, by_id, adjacency, signal):
    device = node["device"]
    spec = component(device)
    if spec is None:
        return {}
    params = {key: rule["default"] for key, rule in spec["parameters"].items()}
    params.update(node.get("parameters", {}))
    role = spec["behavior"]
    protocol = spec["protocol"]
    radio = spec["ports"].get("radio")
    if role == "router":
        wireless = sorted(key for key,kind in neighbors if kind in ("wifi","nb-iot"))
        wired = any(kind=="socket" and by_id[key].get("model") in ("pc","bridge") for key,kind in neighbors)
        return {"clients":wireless,"uplink":wired,
                "capacity_exceeded":len(wireless)>int(params["clients"])}
    if role in ("rfid_antenna","rfid_mux"):
        value = int(params.get("channel",1)) if role=="rfid_mux" else signal<=params["range_pct"]
        return {"channel" if role=="rfid_mux" else "in_range":value,
                "visible_tags":rfid_tags(node["id"],"15693",by_id,adjacency)}
    if role == "access_controller":
        ready=any(by_id[key].get("behavior")=="rfid_reader" and kind=="125K"
                  and reader_online(key,by_id,adjacency) and rfid_tags(key,"125K",by_id,adjacency)
                  for key,kind in neighbors)
        return {"reader_ready":ready,"authorized":ready and signal>=params["threshold"]}
    if role == "door_operator":
        released=any(kind=="access" and by_id[key].get("behavior")=="access_controller"
                     and evaluate_component(by_id[key],adjacency[key],by_id,adjacency,signal)["authorized"]
                     for key,kind in neighbors)
        return {"released":released,"hold_seconds":params["hold_seconds"] if released else 0}
    if role in ("remote_switch","rf_bridge"):
        if role=="remote_switch":
            return {"address":int(params["address"]),"pressed":signal>0,"transmitting":signal>0 and bool(neighbors)}
        matched=any(kind=="315MHz" and by_id[key].get("behavior")=="remote_switch"
                    and int(read_parameter(by_id[key],"address"))==int(params["address"]) for key,kind in neighbors)
        return {"joined":radio_joined(node,neighbors,by_id),"address_matched":matched,
                "forwarded":matched and signal>0 and radio_joined(node,neighbors,by_id)}
    if role == "radio_gateway":
        nodes = {key for key, kind in neighbors
                 if kind == radio and by_id[key].get("protocol") == protocol
                 and by_id[key].get("behavior") != "radio_gateway"}
        upstream = any(kind == "socket" and by_id[key].get("model") in ("pc", "bridge")
                       for key, kind in neighbors)
        return {"network_id": int(params["network_id"]), "nodes": sorted(nodes), "uplink": upstream}
    if role == "relay_load":
        energized = any(
            kind == "relay" and (
                by_id[key].get("behavior") == "relay" and signal > 0
                and any(port == "wsn" and by_id[upstream].get("behavior") == "gateway"
                        for upstream, port in adjacency[key])
                or by_id[key].get("behavior") == "radio_relay" and
                radio_joined(by_id[key],adjacency[key],by_id) and signal >= read_parameter(by_id[key],"threshold")
            )
            for key, kind in neighbors
        )
        channel, capacity, unit = LOAD_OUTPUTS[device]
        value = (params.get("capacity", capacity) if energized else 0) if unit else energized
        return {"energized": energized, "channel": channel, "output": value, "unit": unit}
    joined = radio_joined(node,neighbors,by_id)
    result = {"joined": joined, "protocol": protocol, "sample": None}
    if role == "analog_input":
        channel, unit, low, high = RADIO_SENSORS[device]
        value = min(high, max(low, low + (high - low) * signal / 100 + params["offset"]))
        result.update(channel=channel, unit=unit, sample=round(value, 2) if joined else None)
    elif role == "digital_input":
        result.update(channel=DIGITAL_INPUTS[device], sample=signal >= params["threshold"] if joined else None)
    elif role == "climate_input":
        if joined:
            result["sample"] = {"temperature_C": round(10 + signal * 0.25 + params["temp_offset"], 2),
                                "humidity_pct": round(25 + signal * 0.6, 2)}
    elif role == "agriculture_input":
        if joined:
            result["sample"] = {"air_C": round(15 + signal * 0.17, 2),
                                "soil_moisture_pct": round(15 + signal * 0.6, 2),
                                "probe_depth_cm": params["probe_depth"]}
    elif role == "numeric_display":
        result["display"] = f"{signal:.{int(params['decimal_places'])}f}" if joined else None
    elif role == "curtain_motor":
        result["position_cm"] = round(params["travel"] * signal / 100, 2) if joined else None
    elif role == "radio_socket":
        result["energized"] = joined and signal > 0
        result["power_W"] = params["load_w"] if result["energized"] else 0
    elif role == "radio_relay":
        result["on"] = joined and signal >= params["threshold"]
    elif role == "encoder":
        result["pulses"] = round(signal * int(params["ppr"]) / 100) if joined else None
    elif role == "soil_input" and joined:
        result["sample"] = {"temperature_C":round(10 + signal * .32,2),
                            "moisture_pct":round(max(0,min(100,signal + params["dry_offset"])),2)}
    return result
