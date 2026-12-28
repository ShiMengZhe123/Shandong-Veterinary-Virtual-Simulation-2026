"""Publish editable worker placements and runtime coordinates for the production areas."""
import json
import os
from pathlib import Path
import shutil

import maya.standalone
maya.standalone.initialize()
from maya import cmds

root = Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
models = root / "02_三维模型/药物制剂生产技术"
work = Path(os.environ["HOSPITAL_MAYA_WORK"]) / "pharma-staff-placement"
backup = root / "07_测试验收/归档回滚/第三批动态生产续做前"
for folder in (models, work, backup):
    if not folder.resolve().is_relative_to(root):
        raise ValueError(folder)
work.mkdir(exist_ok=True)
modules = {
    "m01": ("安瓿处理工位", (0, -420)),
    "m02": ("配液过滤工位", (-1250, -420)),
    "m03": ("拉丝灌封工位", (1250, -420)),
    "m04": ("灭菌检漏工位", (-1250, 340)),
    "m05": ("口服液灌装工位", (1250, 340)),
    "m06": ("冻干工位", (-1250, 1100)),
    "m07": ("提取浓缩工位", (1250, 1100)),
}
homes = [(-350, 0, -5), (350, 0, -65)]
manifest = {}
published = []
try:
    for module, (stem, bay) in [*modules.items(), ("factory", ("虚拟制药工厂", (0, 0)))]:
        final = models / (stem + ".ma")
        cmds.file(final.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
        if cmds.objExists("ProductionStaffAnchors"):
            cmds.delete("ProductionStaffAnchors")
        group = cmds.group(empty=True, name="ProductionStaffAnchors")
        bays = modules if module == "factory" else {module: (stem, (0, 0))}
        anchors = {}
        for key, (_, (x, z)) in bays.items():
            anchors[key] = []
            for index, position in enumerate(homes):
                node = cmds.spaceLocator(name=f"StaffAnchor_{key}_{index+1}")[0]
                node = cmds.parent(node, group)[0]
                px, py, pz = position
                cmds.xform(node, translation=(x + px, py, z + pz), worldSpace=True)
                cmds.setAttr(node + ".rotateY", 180)
                values = {"instanceId": f"pharma-operator-{key}" + ("-qc" if index else ""),
                          "role": ("设备操作员", "物料与质量检查员")[index],
                          "actorAsset": "药物制剂生产技术/制药洁净服工作人员.ma"}
                for field, value in values.items():
                    cmds.addAttr(node, longName=field, dataType="string")
                    cmds.setAttr(node + "." + field, value, type="string")
                locator = cmds.listRelatives(node, shapes=True, fullPath=True)[0]
                for axis in "XYZ":
                    cmds.setAttr(locator + ".localScale" + axis, 12)
                anchors[key].append({**values, "position": [
                    value / 100 for value in cmds.xform(node, query=True, worldSpace=True, translation=True)]})
        target = work / final.name
        cmds.file(rename=target.as_posix())
        cmds.file(save=True, type="mayaAscii", force=True)
        cmds.file(target.as_posix(), open=True, force=True, prompt=False, executeScriptNodes=False)
        assert len(cmds.listRelatives("ProductionStaffAnchors", children=True)) == len(bays) * 2
        manifest[module] = anchors if module == "factory" else anchors[module]
        published.append((target, final))
    for source, target in published:
        if not (backup / target.name).exists():
            shutil.copy2(target, backup / target.name)
        os.replace(source, target)
    config = models / "生产角色布置.json"
    staged = work / config.name
    staged.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    if config.exists() and not (backup / config.name).exists():
        shutil.copy2(config, backup / config.name)
    os.replace(staged, config)
    print(f"Verified {len(published)} MA sources, seven classroom pairs and fourteen factory layout anchors.")
finally:
    maya.standalone.uninitialize()
