from collections import Counter
from pathlib import Path
import json
import os
import re

import maya.standalone
import maya.cmds as cmds
from maya.api import OpenMaya as om

maya.standalone.initialize()
root = Path(os.environ["HOSPITAL_PROJECT_ROOT"])
models = root / "02_三维模型"
architecture = models / "01_医院建筑与公共空间/Maya整改"
rooms = models / "02_十一科室场景/Maya整改"
files = [architecture / name for name in ("Hospital-Assembled.ma", "Hospital-Maya.ma", "Public-Corridor.ma")]
files += [rooms / f"{room}{suffix}.ma" for room in ("reception", "pharmacy", "imaging", "ward", "lab")
          for suffix in ("", "-Assembled")]
pattern = re.compile(r"ward.board|scale|drawer|trash|waste|plant|SceneActor|pharmacy_teaching_fixture84", re.I)
report = {}
for path in files:
    cmds.file(path.as_posix(), open=True, force=True, executeScriptNodes=False)
    transforms = cmds.ls(type="transform", long=True)
    selected = []
    for node in transforms:
        name = node.split("|")[-1]
        if not pattern.search(name) or ":" in name:
            continue
        matrix = cmds.xform(node, query=True, worldSpace=True, matrix=True)
        selected.append({"path": node, "worldCm": matrix[12:15],
                         "determinant": om.MMatrix(matrix).det4x4(),
                         "scale": cmds.getAttr(node + ".scale")[0],
                         "parents": cmds.listRelatives(node, allParents=True, fullPath=True) or []})
    report[path.relative_to(root).as_posix()] = {
        "transforms": len(transforms),
        "duplicateNames": {k: v for k, v in Counter(n.split("|")[-1] for n in transforms).items()
                           if v > 1 and pattern.search(k) and ":" not in k},
        "selected": selected,
    }
    print(path.name, len(transforms), len(selected), flush=True)
output = root / "07_测试验收/.work/phase-current-review/maya-dag.json"
output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
maya.standalone.uninitialize()
