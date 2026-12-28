"""Shared Chinese display names for pharmaceutical Maya metadata and GLB assets."""
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
MAPPING_PATH = ROOT / "01_软件系统/宠物医院漫游虚拟仿真/web/display-names.zh-CN.json"
MODULES = {
    "安瓿处理工位": "m01", "安瓿清洗机": "m01", "干燥灭菌隧道": "m01",
    "安瓿输送机": "m01", "配液过滤工位": "m02", "拉丝灌封工位": "m03",
    "灭菌检漏工位": "m04", "灭菌检漏柜": "m04", "口服液灌装工位": "m05",
    "冻干工位": "m06", "冷冻干燥机箱体": "m06", "提取浓缩工位": "m07",
    "虚拟制药工厂": "factory", "制药专业操作教学部件": "kit",
}
CHINESE = re.compile(r"[\u3400-\u9fff]")


@lru_cache(maxsize=1)
def mapping():
    return json.loads(MAPPING_PATH.read_text(encoding="utf-8"))["pharma"]


def normalize_name(name):
    name = str(name).rsplit("|", 1)[-1].rsplit(":", 1)[-1]
    return re.sub(r"^m0[1-7]_", "", name)


def context(name, data, module):
    name = str(name)
    prefix = re.match(r"^(m0[1-7])_", name)
    resolved_module = data.get("kitModule") or data.get("bay")
    if not resolved_module:
        resolved_module = prefix.group(1) if prefix else module
    station = data.get("station") or data.get("targetStation") or ""
    return resolved_module, station, normalize_name(name)


def display_name(name, module, station, existing=None):
    definitions = mapping()
    normalized = normalize_name(name)
    scoped = "/".join((module or "", station or "", normalized))
    exact = definitions["overrides"].get(scoped)
    if exact:
        return exact
    parts = definitions["parts"]
    if normalized in parts:
        return parts[normalized]
    base = re.sub(r"\d+$", "", normalized)
    if base in parts:
        return parts[base]
    if existing and CHINESE.search(str(existing)):
        return str(existing)
    raise ValueError("Missing Chinese display mapping for " + scoped)


def assign_labels(records):
    """Return labels in original record order, qualified within their actual station."""
    definitions = mapping()
    contexts = [
        context(record["name"], record.get("data", {}), record.get("module", ""))
        for record in records
    ]
    instances = Counter()
    labels = []
    for record, (module, station, name) in zip(records, contexts):
        key = (module, station, name)
        instances[key] += 1
        scoped = "/".join((module or "", station or "", name))
        instance_key = scoped + "#" + str(instances[key])
        exact = definitions["overrides"].get(instance_key)
        labels.append(exact or display_name(
            name, module, station, record.get("data", {}).get("label")
        ))
    groups = defaultdict(list)
    for index, ((module, station, _), label) in enumerate(zip(contexts, labels)):
        groups[(module, station, label)].append(index)
    for indexes in groups.values():
        if len(indexes) < 2:
            continue
        ordered = sorted(indexes, key=lambda index: (
            contexts[index][2],
            tuple(records[index].get("center", ())),
            index,
        ))
        for ordinal, index in enumerate(ordered, 1):
            labels[index] += " " + str(ordinal)
    return labels


def label_maya_shapes(cmds, shapes, module):
    records = []
    selected = []
    for shape in shapes:
        if not cmds.attributeQuery("hospitalData", node=shape, exists=True):
            continue
        raw = cmds.getAttr(shape + ".hospitalData")
        data = json.loads(raw)
        parent = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
        name = data.get("exportName") or parent.rsplit("|", 1)[-1]
        records.append({
            "name": name,
            "data": data,
            "module": module,
            "center": cmds.xform(parent, query=True, worldSpace=True, translation=True),
        })
        selected.append(shape)
    labels = assign_labels(records)
    changed = 0
    for shape, record, label in zip(selected, records, labels):
        data = record["data"]
        if data.get("label") == label:
            continue
        data["label"] = label
        cmds.setAttr(shape + ".hospitalData", json.dumps(data, ensure_ascii=False), type="string")
        changed += 1
    return changed

