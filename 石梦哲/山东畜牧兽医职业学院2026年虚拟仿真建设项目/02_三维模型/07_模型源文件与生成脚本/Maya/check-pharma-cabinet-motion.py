"""Sample the published Maya door assemblies and compare their glTF travel."""
import hashlib
import json
import os
from pathlib import Path
import struct
from collections import defaultdict

import maya.standalone
maya.standalone.initialize()
from maya import cmds

root = Path(os.environ["HOSPITAL_PROJECT_ROOT"])
models = root / "02_三维模型/药物制剂生产技术"
stems = ("灭菌检漏柜", "冷冻干燥机箱体", "灭菌检漏工位", "冻干工位", "虚拟制药工厂")
motions = {"cabinet_front": 178, "cabinet_rear": -178, "freeze_door": 164}
frames = (1, 13, 25, 37, 49)
results = {}


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_gltf(path):
    data = path.read_bytes()
    length, kind = struct.unpack_from("<I4s", data, 12)
    assert data[:4] == b"glTF" and kind == b"JSON"
    return json.loads(data[20:20 + length])


try:
    for stem in stems:
        scene = models / (stem + ".ma")
        cmds.file(scene.as_posix(), open=True, force=True, executeScriptNodes=False)
        groups = defaultdict(list)
        for shape in cmds.ls(type="mesh", long=True, noIntermediate=True):
            if not cmds.attributeQuery("hospitalData", node=shape, exists=True):
                continue
            data = json.loads(cmds.getAttr(shape + ".hospitalData"))
            if data.get("motion") in motions:
                groups[data["motion"]].append((cmds.listRelatives(shape, parent=True, fullPath=True)[0], data))
        assert groups
        samples = {}
        runtime = read_gltf(scene.with_suffix(".glb"))
        gltf_nodes = {node["name"]: node for node in runtime["nodes"]}
        for motion, parts in groups.items():
            assert len(parts) == 6
            positions = []
            for frame in frames:
                cmds.currentTime(frame)
                locations = [cmds.xform(part, query=True, worldSpace=True, translation=True)
                             for part, _ in parts]
                positions.append(locations)
            for index, (part, data) in enumerate(parts):
                start = positions[0][index]
                peak = positions[2][index]
                end = positions[-1][index]
                assert abs(peak[0] - start[0] - motions[motion]) < .01, part
                assert start[1:] == peak[1:] and start == end, part
                assert all(min(start[0], peak[0]) <= points[index][0] <= max(start[0], peak[0])
                           for points in positions), part
                gltf = gltf_nodes[data["exportName"]]
                assert abs(gltf["translation"][0] - start[0] / 100) < .0001
                assert abs(gltf["extras"]["travelX"]) == abs(motions[motion]) / 100
            samples[motion] = {"parts": [part for part, _ in parts], "worldPositionsCm": dict(zip(frames, positions))}
        results[stem] = {"samples": samples, "sha256": {ext: fingerprint(scene.with_suffix(ext))
                                                       for ext in (".ma", ".fbx", ".glb")}}
        print(stem, ", ".join(groups))
finally:
    maya.standalone.uninitialize()

report = root / "07_测试验收/.work/phase-current-review/batch-three-controls-motion.json"
report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
