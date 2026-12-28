"""Read the published factory and hospital Maya scenes without editing them."""
import hashlib
import json
import os
from pathlib import Path

import maya.standalone

maya.standalone.initialize(name="python")
from maya import cmds

root = Path(os.environ["HOSPITAL_PROJECT_ROOT"])
factory = root / "02_三维模型/药物制剂生产技术"
hospital = root / "02_三维模型/01_医院建筑与公共空间/Maya整改/Hospital-Assembled.ma"
stems = ("虚拟制药工厂", "安瓿处理工位", "配液过滤工位", "拉丝灌封工位",
         "灭菌检漏工位", "口服液灌装工位", "冻干工位", "提取浓缩工位")
results = {}
try:
    for scene in [*(factory / (name + ".ma") for name in stems), hospital]:
        cmds.file(scene.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
        meshes = cmds.ls(type="mesh", long=True, noIntermediate=True) or []
        if not meshes:
            raise RuntimeError(f"未读取到可见网格：{scene.name}")
        roots = [item for item in cmds.ls(assemblies=True, long=True)
                 if not any(cmds.nodeType(shape) == "camera"
                            for shape in cmds.listRelatives(item, shapes=True) or ())]
        files = [scene, *(scene.with_suffix(ext) for ext in (".fbx", ".glb"))]
        results[scene.stem] = {
            "file": scene.relative_to(root).as_posix(),
            "meshCount": len(meshes),
            "triangles": sum(cmds.polyEvaluate(mesh, triangle=True) for mesh in meshes),
            "units": cmds.currentUnit(query=True, linear=True),
            "upAxis": cmds.upAxis(query=True, axis=True),
            "groups": roots,
            "worldBounds": cmds.exactWorldBoundingBox(meshes),
            "animationCurves": len(cmds.ls(type="animCurve") or ()),
            "sha256": {file.suffix: hashlib.file_digest(file.open("rb"), "sha256").hexdigest()
                       for file in files if file.is_file()},
        }
        print(f"{scene.name}: {len(meshes)} meshes")
finally:
    maya.standalone.uninitialize()

report = root / "07_测试验收/.work/phase-current-review/batch-three-maya.json"
report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
