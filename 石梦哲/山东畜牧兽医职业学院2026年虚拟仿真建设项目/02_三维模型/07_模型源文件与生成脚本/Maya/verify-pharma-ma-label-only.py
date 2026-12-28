"""Verify that Maya localization changed only hospitalData.label metadata."""
import hashlib
import json
import os
from pathlib import Path
import struct

import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds
from maya.api import OpenMaya as om

ROOT = Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
MODELS = ROOT / "02_三维模型/药物制剂生产技术"
ROLLBACK = ROOT / "07_测试验收/归档回滚/全平台中文本地化前_20261215"
EVIDENCE = ROOT / "07_测试验收/本轮证据/全平台中文本地化"
FILES = (
    "安瓿处理工位.ma", "安瓿清洗机.ma", "安瓿输送机.ma", "干燥灭菌隧道.ma",
    "制药专业操作教学部件.ma", "配液过滤工位.ma", "拉丝灌封工位.ma",
    "灭菌检漏工位.ma", "灭菌检漏柜.ma", "口服液灌装工位.ma", "冻干工位.ma",
    "冷冻干燥机箱体.ma", "提取浓缩工位.ma", "虚拟制药工厂.ma",
)


def inside(path):
    value = path.resolve()
    if not value.is_relative_to(ROOT):
        raise ValueError(path)
    return value


def rounded(values):
    return [round(float(value), 8) for value in values]


def hash_values(values, kind="d"):
    digest = hashlib.sha256()
    for value in values:
        digest.update(struct.pack("<" + kind, value))
    return digest.hexdigest()


def mesh_signature(shape):
    selection = om.MSelectionList()
    selection.add(shape)
    mesh = om.MFnMesh(selection.getDagPath(0))
    points = mesh.getPoints(om.MSpace.kObject)
    counts, connects = mesh.getVertices()
    normals = mesh.getNormals(om.MSpace.kObject)
    point_values = [coordinate for point in points for coordinate in (point.x, point.y, point.z, point.w)]
    normal_values = [coordinate for normal in normals for coordinate in (normal.x, normal.y, normal.z)]
    uv_sets = {}
    for uv_set in mesh.getUVSetNames():
        u, v = mesh.getUVs(uv_set)
        uv_sets[uv_set] = {
            "u": hash_values([float(value) for value in u]),
            "v": hash_values([float(value) for value in v]),
            "count": len(u),
        }
    data = json.loads(cmds.getAttr(shape + ".hospitalData"))
    data.pop("label", None)
    transform = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
    curves = {}
    for attribute in ("translateX","translateY","translateZ","rotateX","rotateY","rotateZ",
                      "scaleX","scaleY","scaleZ"):
        times = cmds.keyframe(transform, attribute=attribute, query=True, timeChange=True) or []
        values = cmds.keyframe(transform, attribute=attribute, query=True, valueChange=True) or []
        if times:
            curves[attribute] = [rounded(times), rounded(values)]
    return {
        "path": shape, "transform": transform,
        "parent": (cmds.listRelatives(transform, parent=True, fullPath=True) or [None])[0],
        "matrix": rounded(cmds.xform(transform, query=True, objectSpace=True, matrix=True)),
        "worldBBox": rounded(cmds.exactWorldBoundingBox(transform)),
        "vertices": mesh.numVertices, "polygons": mesh.numPolygons,
        "points": hash_values(point_values), "topologyCounts": hash_values([int(value) for value in counts], "i"),
        "topologyConnects": hash_values([int(value) for value in connects], "i"),
        "normals": hash_values(normal_values), "uvSets": uv_sets,
        "shaders": sorted(cmds.listSets(object=shape, type=1) or []),
        "technicalMetadata": data, "curves": curves,
    }


def scene_signature(path):
    cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
    shapes = sorted(
        shape for shape in cmds.ls(type="mesh", long=True) or []
        if not cmds.getAttr(shape + ".intermediateObject")
        and cmds.attributeQuery("hospitalData", node=shape, exists=True)
    )
    labels = {shape: json.loads(cmds.getAttr(shape + ".hospitalData")).get("label") for shape in shapes}
    return [mesh_signature(shape) for shape in shapes], labels


rows = []
try:
    for filename in FILES:
        current = inside(MODELS / filename)
        previous = inside(ROLLBACK / current.relative_to(ROOT))
        before, before_labels = scene_signature(previous)
        after, after_labels = scene_signature(current)
        passed = before == after
        rows.append({"file": current.relative_to(ROOT).as_posix(), "meshCount": len(after),
                     "labelChanges": sum(before_labels.get(shape) != label for shape, label in after_labels.items()),
                     "technicalInvariant": passed})
        if not passed:
            raise ValueError(filename + " changed outside hospitalData.label")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    report = EVIDENCE / "pharma-ma-technical-invariant.json"
    report.write_text(json.dumps({"files": rows, "passed": all(row["technicalInvariant"] for row in rows)},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"report": str(report), "files": len(rows), "passed": True},
                     ensure_ascii=False), flush=True)
finally:
    maya.standalone.uninitialize()

