"""Update only hospitalData.label in editable pharmaceutical Maya sources."""
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import shutil

import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds

ROOT = Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
if ROOT.name != "山东畜牧兽医职业学院2026年虚拟仿真建设项目（1224）(二次)":
    raise ValueError("Unexpected project root")
MODELS = ROOT / "02_三维模型/药物制剂生产技术"
ROLLBACK = ROOT / "07_测试验收/归档回滚/全平台中文本地化前_20261215"
EVIDENCE = ROOT / "07_测试验收/本轮证据/全平台中文本地化"
spec = importlib.util.spec_from_file_location(
    "pharma_display_names", Path(__file__).with_name("pharma_display_names.py"))
names = importlib.util.module_from_spec(spec)
spec.loader.exec_module(names)


def inside(path):
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT):
        raise ValueError(path)
    for item in (resolved, *resolved.parents):
        if item == ROOT.parent:
            break
        if item.is_symlink():
            raise ValueError("Reparse path")
    return resolved


rows = []
try:
    for path in sorted(MODELS.glob("*.ma")):
        module = names.MODULES.get(path.stem)
        if module is None:
            continue
        path = inside(path)
        backup = inside(ROLLBACK / path.relative_to(ROOT))
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            shutil.copy2(path, backup)
        cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
        shapes = [
            shape for shape in cmds.ls(type="mesh", long=True) or []
            if not cmds.getAttr(shape + ".intermediateObject")
            and cmds.attributeQuery("hospitalData", node=shape, exists=True)
        ]
        before = len(shapes)
        changed = names.label_maya_shapes(cmds, shapes, module)
        if changed:
            cmds.file(save=True, type="mayaAscii", force=True)
            cmds.file(path.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
        current = [
            shape for shape in cmds.ls(type="mesh", long=True) or []
            if not cmds.getAttr(shape + ".intermediateObject")
            and cmds.attributeQuery("hospitalData", node=shape, exists=True)
        ]
        missing = []
        for shape in current:
            data = json.loads(cmds.getAttr(shape + ".hospitalData"))
            if not names.CHINESE.search(data.get("label", "")):
                missing.append(shape)
        if len(current) != before or missing:
            raise ValueError((path.name, before, len(current), missing))
        rows.append({"file": path.relative_to(ROOT).as_posix(), "meshCount": before,
                     "labelChanges": changed,
                     "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "passed": True})
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    report = EVIDENCE / "pharma-ma-label-publish.json"
    report.write_text(json.dumps({
        "mapping": names.MAPPING_PATH.relative_to(ROOT).as_posix(),
        "mappingSha256": hashlib.sha256(names.MAPPING_PATH.read_bytes()).hexdigest(),
        "files": rows, "passed": all(row["passed"] for row in rows)},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"report": str(report), "files": len(rows),
                      "labelChanges": sum(row["labelChanges"] for row in rows),
                      "passed": True}, ensure_ascii=False), flush=True)
finally:
    maya.standalone.uninitialize()

