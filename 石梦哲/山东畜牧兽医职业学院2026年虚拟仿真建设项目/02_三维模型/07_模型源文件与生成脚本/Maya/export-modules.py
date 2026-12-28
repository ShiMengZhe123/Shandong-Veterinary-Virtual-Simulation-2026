"""Native module library extracted from the verified hospital source."""
import importlib.util,json,os
from pathlib import Path
import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds,mel
from maya.api import OpenMaya as om
root=Path(os.environ["HOSPITAL_PROJECT_ROOT"])
work=Path(os.environ["HOSPITAL_MAYA_WORK"])
proof=Path(os.environ["HOSPITAL_MAYA_EVIDENCE"])
models=root/"02_三维模型"
out=models/"04_家具及辅助陈设/Maya整改"
assert out.resolve().is_relative_to(root)
out.mkdir(exist_ok=True)
source=models/"01_医院建筑与公共空间/Maya整改/Hospital-Maya.ma"
spec=importlib.util.spec_from_file_location("maya_gltf",Path(__file__).with_name("maya-gltf.py"))
writer=importlib.util.module_from_spec(spec);spec.loader.exec_module(writer)
cmds.workspace((work/"workspace").as_posix(),openWorkspace=True)
cmds.loadPlugin("fbxmaya",quiet=True)
# Delivery components taken from the same geometry as the official rooms.
def export_delivery_components():
    fixtures = {
        "药品展示柜": ("pharmacy", ("玻璃分类储药柜",), (-202, 0, 1140)),
        "药品冷藏柜": ("pharmacy", ("药品冷藏柜", "冷藏教学温度屏"), (216, 0, 1136)),
        "化验室试管架": ("lab", ("试管架", "样品试管"), (365, 83, 739)),
        "中药百子柜": ("tcm", ("中药百子柜", "百子柜", "抽屉教学标签", "抽屉拉手"), (1578, 0, -741)),
        "手术器械托盘车": ("surgery", ("无菌器械托盘车",), (2158, 0, -748)),
    }
    stage = work / "独立元件导出"
    stage.mkdir(exist_ok=True)
    assert stage.resolve().is_relative_to(root)
    inventory = {}
    for label, (room, prefixes, anchor) in fixtures.items():
        cmds.file(source.as_posix(), open=True, force=True, executeScriptNodes=False)
        room_group = "|PetHospital_Maya|" + room
        group = cmds.group(empty=True, name="Delivery_" + room)
        cmds.addAttr(group, longName="displayName", dataType="string")
        cmds.setAttr(group + ".displayName", label, type="string")
        meshes = []
        materials = {}
        for original in cmds.listRelatives(room_group, ad=True, type="mesh", f=True):
            transform = cmds.listRelatives(original, parent=True, fullPath=True)[0]
            if not cmds.attributeQuery("displayName", node=transform, exists=True):
                continue
            part_name = cmds.getAttr(transform + ".displayName")
            if not part_name.startswith(prefixes):
                continue
            position = cmds.xform(transform, query=True, worldSpace=True, translation=True)
            copied = cmds.parent(cmds.duplicate(transform, returnRootsOnly=True)[0], group)[0]
            cmds.xform(copied, worldSpace=True, translation=[v - origin for v, origin in zip(position, anchor)])
            shape = cmds.listRelatives(copied, shapes=True, fullPath=True)[0]
            key = cmds.getAttr(shape + ".hospitalFinish")
            if key not in materials:
                spec = {
                    "name": key,
                    "linear": cmds.getAttr(key + ".baseColor")[0],
                    "metal": cmds.getAttr(key + ".metalness"),
                    "rough": cmds.getAttr(key + ".specularRoughness"),
                    "alpha": cmds.getAttr(key + ".opacity")[0][0],
                }
                for slot, attribute in (("base_map", "baseColor"), ("rough_map", "specularRoughness")):
                    maps = cmds.listConnections(key + "." + attribute, type="file") or []
                    if not maps:
                        continue
                    raw = cmds.getAttr(maps[0] + ".fileTextureName")
                    location = root / raw
                    if not location.is_file():
                        location = models / raw
                    assert location.is_file() and location.resolve().is_relative_to(root), raw
                    spec[slot] = location
                    if slot == "base_map":
                        spec["linear"] = [1, 1, 1]
                materials[key] = spec
            meshes.append(shape)
        assert meshes, label
        ma, fbx, glb = [stage / (label + ext) for ext in (".ma", ".fbx", ".glb")]
        cmds.select(group, replace=True)
        cmds.file(ma.as_posix(), exportSelected=True, type="mayaAscii", force=True, shader=True)
        # FBX text attributes use an UTF-8 hex representation for non-ASCII descriptions.
        for node in [group, *(cmds.listRelatives(group, children=True, type="transform", fullPath=True) or [])]:
            part_name = cmds.getAttr(node + ".displayName")
            cmds.deleteAttr(node + ".displayName")
            cmds.addAttr(node, longName="hospitalDisplayNameUtf8", dataType="string")
            cmds.setAttr(node + ".hospitalDisplayNameUtf8", part_name.encode("utf-8").hex(), type="string")
        mel.eval('FBXResetExport')
        mel.eval('FBXExport -f "' + fbx.as_posix() + '" -s')
        data = writer.export_glb(cmds, om, meshes, glb, materials)
        for path, kind in ((ma, "mayaAscii"), (fbx, "FBX")):
            cmds.file(new=True, force=True)
            cmds.file(path.as_posix(), i=True, type=kind, executeScriptNodes=False)
            imported = cmds.ls(type="mesh", long=True)
            assert len(imported) == len(meshes), (path, len(imported), len(meshes))
            assert all(cmds.polyEvaluate(mesh, uvcoord=True) for mesh in imported), path
        inventory[label] = {"room": room, "anchor_cm": anchor, **data}
        print(label, data, flush=True)

    room_directory = models / "02_十一科室场景/Maya整改"
    for room_file in sorted(room_directory.glob("*-Assembled.ma")):
        cmds.file(room_file.as_posix(), open=True, force=True, executeScriptNodes=False)
        meshes = cmds.ls(type="mesh", long=True)
        assert meshes and all(cmds.polyEvaluate(mesh, face=True) for mesh in meshes), room_file
        print(room_file.name, "meshes", len(meshes), "UV", sum(bool(cmds.polyEvaluate(mesh, uvcoord=True)) for mesh in meshes), flush=True)
    print("Maya", cmds.about(version=True), "FBX", cmds.pluginInfo("fbxmaya", query=True, version=True), flush=True)
    (stage / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf8")


if "--delivery-components" in __import__("sys").argv:
    try:
        export_delivery_components()
    finally:
        maya.standalone.uninitialize()
    raise SystemExit(0)

def export_animated_doors(*, refine_grips=False):
    """Extract the verified door geometry and retain each source hinge/slide curve."""
    import math
    import shutil
    import struct

    architecture = root / "01_软件系统/宠物医院漫游虚拟仿真/web/assets/maya/hospital.glb"
    with architecture.open("rb") as stream:
        header = stream.read(20)
        definitions = json.loads(stream.read(struct.unpack_from("<I", header, 12)[0]))["extras"]["doors"]
    templates = {"B01-DoubleDoor": ("surgery", "双开感应门"),
                 "B06-ClinicDoor": ("canine", "单开感应门"),
                 "B07-SlidingGlassEntry": ("main-entry", "入口玻璃感应滑门")}
    stage = work / "独立机械元件"
    backup = root / "07_测试验收/归档回滚" / ("门体母件把手同步前" if refine_grips else "独立机械元件原件")
    for folder in (stage, backup):
        assert folder.resolve().is_relative_to(root)
        folder.mkdir(exist_ok=True)
    report = {}
    for asset, (door_id, label) in templates.items():
        cmds.file(source.as_posix(), open=True, force=True, executeScriptNodes=False)
        cmds.currentTime(1)
        door = definitions[door_id]
        anchor = [v * 100 for v in door["center"]]
        anchor[1] = 0
        moving = door["leaves"]
        category = "public" if door_id.endswith("-entry") else door_id
        static_prefixes = ("slide_jamb", "sliding_track", "entry_threshold") if category == "public" else (
            "rebated_jamb", "jamb_stop", "frame_head", "threshold")
        group = cmds.group(empty=True, name=asset.replace("-", "_"))
        cmds.addAttr(group, longName="displayName", dataType="string")
        cmds.setAttr(group + ".displayName", label, type="string")
        motions = {}
        shapes = []
        materials = {}
        for original in cmds.listRelatives("|PetHospital_Maya|" + category, ad=True, type="mesh", f=True):
            if not cmds.attributeQuery("hospitalData", node=original, exists=True):
                continue
            tags = json.loads(cmds.getAttr(original + ".hospitalData"))
            leaf = tags.get("doorLeaf")
            transform = cmds.listRelatives(original, parent=True, fullPath=True)[0]
            position = cmds.xform(transform, query=True, worldSpace=True, translation=True)
            name = transform.rsplit("|", 1)[-1].removeprefix(category + "_")
            static = name.startswith(static_prefixes) and abs(position[0] - anchor[0]) < 100 and abs(position[2] - anchor[2]) < 130
            if leaf not in moving and not static:
                continue
            parent = group
            if leaf in moving:
                if leaf not in motions:
                    pivot = [v * 100 - axis for v, axis in zip(moving[leaf]["pivot"], anchor)]
                    motion = cmds.group(empty=True, name=leaf.replace("-", "_")+"_Motion", parent=group)
                    cmds.setAttr(motion + ".translate", *pivot)
                    motions[leaf] = (motion, pivot)
                parent = motions[leaf][0]
            copy = cmds.parent(cmds.duplicate(transform, returnRootsOnly=True)[0], parent)[0]
            cmds.xform(copy, worldSpace=True, translation=[v - axis for v, axis in zip(position, anchor)])
            shape = cmds.listRelatives(copy, shapes=True, fullPath=True)[0]
            if refine_grips and name.startswith(("door_lever","sliding_pull")):
                selection=om.MSelectionList()
                selection.add(shape)
                mesh=om.MFnMesh(selection.getDagPath(0))
                points=mesh.getPoints(om.MSpace.kObject)
                lo=min(p.y for p in points)
                hi=max(p.y for p in points)
                target=30 if category=="public" else 3
                for i in range(len(points)):
                    point=points[i]
                    point.y=(lo+hi)/2+(point.y-(lo+hi)/2)*target/(hi-lo)
                    points[i]=point
                mesh.setPoints(points,om.MSpace.kObject)
            key = cmds.getAttr(shape + ".hospitalFinish")
            if key not in materials:
                entry = {"name": key, "linear": cmds.getAttr(key+".baseColor")[0],
                         "metal": cmds.getAttr(key+".metalness"), "rough": cmds.getAttr(key+".specularRoughness"),
                         "alpha": cmds.getAttr(key+".opacity")[0][0]}
                images = cmds.listConnections(key+".baseColor", type="file") or []
                if images:
                    path = (models / cmds.getAttr(images[0]+".fileTextureName")).resolve(strict=True)
                    assert path.is_relative_to(models)
                    entry["base_map"] = path
                    entry["linear"] = [1, 1, 1]
                    for suffix, slot in (("_normal", "normal_map"), ("_metal_rough", "rough_map")):
                        tex = path.with_name(path.stem.removesuffix("_base")+suffix+path.suffix)
                        if tex.is_file():entry[slot] = tex
                materials[key] = entry
            shapes.append(shape)
        assert set(motions) == set(moving) and len(shapes) > len(motions)
        for leaf, (node, pivot) in motions.items():
            values = moving[leaf]
            channel = "rotateY" if "rotation" in values else "translateZ"
            start = 0 if "rotation" in values else pivot[2]
            stop = math.degrees(values["rotation"]) if "rotation" in values else start + values["travelZ"] * 100
            for frame, value in ((1, start), (25, stop), (49, start)):
                cmds.setKeyframe(node, attribute=channel, time=frame, value=value)
            cmds.keyTangent(node, attribute=channel, inTangentType="auto", outTangentType="auto")
        cmds.currentTime(1)
        cmds.select(group, replace=True)
        paths = [stage / (asset + ext) for ext in (".ma", ".fbx", ".glb")]
        ma, fbx, glb = paths
        cmds.file(ma.as_posix(), exportSelected=True, type="mayaAscii", force=True, channels=True, shader=True)
        cmds.deleteAttr(group+".displayName")
        mel.eval("FBXResetExport")
        mel.eval("FBXExportBakeComplexAnimation -v true")
        mel.eval("FBXExportBakeComplexStart -v 1")
        mel.eval("FBXExportBakeComplexEnd -v 49")
        mel.eval('FBXExport -f "' + fbx.as_posix() + '" -s')
        local_door = {**door, "center":[0, door["center"][1], 0], "leaves":{
            key:{**values, "pivot":[v-a/100 for v,a in zip(values["pivot"], anchor)]}
            for key,values in moving.items()}}
        stats = writer.export_glb(cmds, om, shapes, glb, materials, {"doors": {door_id: local_door}})
        for path, kind in ((ma, "mayaAscii"),(fbx,"FBX")):
            cmds.file(new=True, force=True)
            cmds.file(path.as_posix(), i=True, type=kind, executeScriptNodes=False)
            meshes = cmds.ls(type="mesh")
            assert len(meshes) == len(shapes) and all(cmds.polyEvaluate(n, uvcoord=True) for n in meshes), path
            assert len(cmds.ls(type="animCurve")) >= len(motions), path
        report[asset] = {**stats, "sourceDoor":door_id, "movingLeaves":len(motions), "fbxMeshes":len(shapes)}
        print(asset, report[asset], flush=True)
    for asset in templates:
        for ext in (".ma", ".fbx", ".glb"):
            name = asset + ext
            current = out / name
            saved = backup / name
            if not saved.exists():
                shutil.copy2(current, saved)
            (stage / name).replace(current)
    (stage / "自动门母件核验.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")


if set(__import__("sys").argv)&{"--animated-doors","--door-grips"}:
    try:
        export_animated_doors(refine_grips="--door-grips" in __import__("sys").argv)
    finally:
        maya.standalone.uninitialize()
    raise SystemExit(0)


def add_native_equipment_motion():
    """Add editable scheme-level cycles to the existing mechanical parts."""
    import shutil

    devices = models / "03_医疗设备/Maya整改"
    backup = root / "07_测试验收/归档回滚/独立机械元件原件"
    stage = work / "独立机械元件"
    assert all(p.resolve().is_relative_to(root) for p in (devices, backup, stage))
    backup.mkdir(exist_ok=True)
    stage.mkdir(exist_ok=True)
    report = {}
    for asset, key in (("A21", "reservoir"), ("A25", "rotor")):
        src = devices / (asset + ".ma")
        cmds.file(src.as_posix(), open=True, force=True, executeScriptNodes=False)
        cmds.currentTime(1)
        part = cmds.ls(key, type="transform", long=True)
        assert len(part) == 1, part
        part = part[0]
        parent = cmds.listRelatives(part, parent=True, fullPath=True)[0]
        if parent.rsplit("|",1)[-1] == "TeachingMechanicalAxis":
            axis = parent
        else:
            axis = cmds.group(empty=True, name="TeachingMechanicalAxis", parent=parent)
            bounds = cmds.exactWorldBoundingBox(part)
            center = [(bounds[i] + bounds[i + 3]) / 2 for i in range(3)]
            cmds.xform(axis, worldSpace=True, translation=center)
            cmds.addAttr(axis, longName="displayName", dataType="string")
            cmds.setAttr(axis+".displayName", "教学模拟 · 呼吸囊" if asset=="A21" else "教学模拟 · 转子轴", type="string")
            children = [part]
            if asset == "A25":
                children.extend(node for node in cmds.listRelatives(parent, children=True, type="transform", fullPath=True)
                                if node.rsplit("|",1)[-1].startswith("slot_"))
            cmds.parent(children, axis, absolute=True)
        channels = {"scaleX": ((1,1),(13,1.065),(25,1),(37,.935),(49,1)),
                    "scaleZ": ((1,1),(13,1.065),(25,1),(37,.935),(49,1))} if asset=="A21" else {
                    "rotateY": ((1,0),(13,90),(25,180),(37,270),(49,360))}
        for channel, keys in channels.items():
            for frame, value in keys:
                cmds.setKeyframe(axis, attribute=channel, time=frame, value=value)
            tangent = "linear" if asset=="A25" else "spline"
            cmds.keyTangent(axis, attribute=channel, inTangentType=tangent, outTangentType=tangent)
        cmds.playbackOptions(minTime=1,maxTime=49,animationStartTime=1,animationEndTime=49)
        cmds.currentTime(1)
        ma,fbx = (stage / (asset+ext) for ext in (".ma",".fbx"))
        cmds.file(rename=ma.as_posix())
        cmds.file(save=True,type="mayaAscii",force=True)
        count = len(cmds.ls(type="mesh"))
        for node in cmds.ls(type="transform", long=True):
            if not cmds.attributeQuery("displayName", node=node, exists=True):
                continue
            label = cmds.getAttr(node+".displayName")
            if not label or label.isascii():
                continue
            if not cmds.attributeQuery("hospitalDisplayNameUtf8", node=node, exists=True):
                cmds.addAttr(node, longName="hospitalDisplayNameUtf8", dataType="string")
            cmds.setAttr(node+".hospitalDisplayNameUtf8", label.encode("utf8").hex(), type="string")
            cmds.deleteAttr(node+".displayName")
        cmds.select(asset+"_Source", replace=True)
        mel.eval("FBXResetExport")
        mel.eval("FBXExportBakeComplexAnimation -v true")
        mel.eval("FBXExportBakeComplexStart -v 1")
        mel.eval("FBXExportBakeComplexEnd -v 49")
        mel.eval('FBXExport -f "'+fbx.as_posix()+'" -s')
        for path,kind in ((ma,"mayaAscii"),(fbx,"FBX")):
            cmds.file(new=True,force=True)
            cmds.file(path.as_posix(),i=True,type=kind,executeScriptNodes=False)
            assert len(cmds.ls(type="mesh")) == count, path
            for channel,keys in channels.items():
                plug="TeachingMechanicalAxis."+channel
                assert all(abs(cmds.getAttr(plug,time=frame)-value)<.01 for frame,value in keys), (path,plug)
        report[asset] = {"meshes":count,"channels":list(channels),"frames":[1,49],"simulation":True}
        print(asset, report[asset], flush=True)
    for asset in report:
        for ext in (".ma",".fbx"):
            name=asset+ext
            dst=devices/name
            if not (backup/name).exists():
                shutil.copy2(dst, backup/name)
            (stage/name).replace(dst)
    (stage/"设备机械动画核验.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")


if "--equipment-motion" in __import__("sys").argv:
    try:
        add_native_equipment_motion()
    finally:
        maya.standalone.uninitialize()
    raise SystemExit(0)


def publish_facility_component(asset, *, refine_grips=False):
    """Publish exchange assets for an existing independently editable fixture."""
    import shutil
    stage=work/"住院护理导出"
    source=out/(asset+".ma")
    cmds.file(source.as_posix(),open=True,force=True,executeScriptNodes=False)
    cmds.currentTime(1)
    meshes=[shape for shape in cmds.ls(type="mesh",long=True) if not cmds.getAttr(shape+".intermediateObject")]
    handles=[]
    if refine_grips:
        handles=[shape for shape in meshes if json.loads(cmds.getAttr(shape+".hospitalData")).get("displayName")=="药品冷藏柜拉手"]
        assert len(handles)==2
    summary=[]
    for shape in handles:
        selection=om.MSelectionList()
        selection.add(shape)
        mesh=om.MFnMesh(selection.getDagPath(0))
        points=mesh.getPoints(om.MSpace.kObject)
        low=min(p.y for p in points)
        high=max(p.y for p in points)
        center=(low+high)/2
        assert 15.9<high-low<16.1
        for i in range(len(points)):
            point=points[i]
            point.y=center+(point.y-center)*1.1875
            points[i]=point
        mesh.setPoints(points,om.MSpace.kObject)
        summary.append({"part":shape,"beforeCm":high-low,"afterCm":19})
    materials={}
    for shape in meshes:
        key=cmds.getAttr(shape+".hospitalFinish")
        if key in materials:
            continue
        material={"name":key,"linear":cmds.getAttr(key+".baseColor")[0],"alpha":cmds.getAttr(key+".opacity")[0][0],
                  "metal":cmds.getAttr(key+".metalness"),"rough":cmds.getAttr(key+".specularRoughness")}
        node=cmds.listConnections(key+".baseColor",type="file") or []
        if node:
            path=(models/cmds.getAttr(node[0]+".fileTextureName")).resolve(strict=True)
            assert path.is_relative_to(models)
            material["base_map"]=path
            material["linear"]=[1,1,1]
            for suffix,slot in (("_normal","normal_map"),("_metal_rough","rough_map")):
                texture=path.with_name(path.stem.removesuffix("_base")+suffix+path.suffix)
                if texture.exists():material[slot]=texture
        materials[key]=material
    ma,fbx,glb=[stage/(asset+ext) for ext in (".ma",".fbx",".glb")]
    cmds.file(rename=ma.as_posix())
    cmds.file(save=True,type="mayaAscii",force=True)
    groups=[n for n in cmds.ls(assemblies=True,long=True) if cmds.listRelatives(n,ad=True,type="mesh")]
    for node in cmds.ls(type="transform",long=True):
        if not cmds.attributeQuery("displayName",node=node,exists=True):continue
        value=cmds.getAttr(node+".displayName")
        if not value or value.isascii():continue
        cmds.deleteAttr(node+".displayName")
        cmds.addAttr(node,longName="hospitalDisplayNameUtf8",dataType="string")
        cmds.setAttr(node+".hospitalDisplayNameUtf8",value.encode().hex(),type="string")
    cmds.select(groups,replace=True)
    mel.eval("FBXResetExport")
    mel.eval('FBXExport -f "'+fbx.as_posix()+'" -s')
    stats=writer.export_glb(cmds,om,meshes,glb,materials,keep_mesh_hierarchy=True)
    cmds.file(ma.as_posix(),open=True,force=True,executeScriptNodes=False)
    cmds.file(new=True,force=True)
    cmds.file(fbx.as_posix(),i=True,type="FBX",executeScriptNodes=False)
    assert len(cmds.ls(type="mesh"))==len(meshes)
    backup=root/"07_测试验收/归档回滚/候诊导视与助手/住院护理建设前"
    for item in (ma,fbx,glb) if refine_grips else (fbx,glb):
        target=out/item.name
        saved=backup/target.relative_to(root)
        assert saved.resolve().is_relative_to(root) and target.resolve().is_relative_to(root)
        saved.parent.mkdir(parents=True,exist_ok=True)
        if target.exists() and not saved.exists():shutil.copy2(target,saved)
        item.replace(target)
    record="冷藏柜正式母件改动.json" if refine_grips else "住院护理位独立导出.json"
    (stage/record).write_text(json.dumps({"asset":asset,"handles":summary,"export":stats},ensure_ascii=False,indent=2),encoding="utf8")


if set(__import__("sys").argv)&{"--cold-cabinet-grips","--ward-component"}:
    try:
        is_ward="--ward-component" in __import__("sys").argv
        publish_facility_component("住院护理位" if is_ward else "药品冷藏柜",refine_grips=not is_ward)
    finally:
        maya.standalone.uninitialize()
    raise SystemExit(0)


rows={}
entries={
 "F01-WaitingChair":("reception","seat_",(-236,0,242)),
    "F02-PublicCareCounter":("reception","front_care_station_", (-208,0,459)),
 "F03-SupplyDisplay":("reception","front_supply_display_", (425,0,-151)),
 "F04-InstrumentCounter":("canine","instrument_counter_",(-195,0,-652)),
 "B01-DoubleDoor":("surgery",("rebated_jamb","jamb_stop","frame_head","parked_open_door","door_push_plate","door_lever","hinge_plate","threshold"),(2400,0,-200)),
 "B02-ClinicWindow":("public",("glass_panel","window_transom","window_mullion","window_sill"),(0,0,-800)),
 "B03-InsetLuminaire":("public","inset_",(-136,308,127)),
 "B04-ReturnAirGrille":("public","air_return",(460,308,296)),
 "B05-RoomPlaque":("canine",("room_sign_back","lettered_external_sign"),(0,269,-188.6)),
 "B06-ClinicDoor":("canine",("rebated_jamb","jamb_stop","frame_head","parked_open_door","door_push_plate","door_lever","hinge_plate","threshold"),(0,0,-200)),
 "B07-SlidingGlassEntry":("public",("slide_jamb","entry_parked_glazing","sliding_stile","sliding_sash","glazing_visibility_band","sliding_pull","sliding_track","entry_threshold"),(2700,0,135)),
 "B08-CorridorWall":("public",("corridor_wall","sanitary_skirt","protection_rail"),(300,0,-200)),
 "B09-CovedSkirt":("canine","suite_coved_skirting",(290,0,-500)),
}
for id,(category,pattern,anchor) in entries.items():
    cmds.file(source.as_posix(),o=True,f=True,executeScriptNodes=False)
    group=cmds.group(empty=True,name=id.replace("-","_"))
    source_nodes=cmds.listRelatives("|PetHospital_Maya|"+category,ad=True,type="mesh",f=True)
    materials={}
    meshes=[]
    for original in source_nodes:
        tr=cmds.listRelatives(original,p=True,f=True)[0]
        name=tr.rsplit("|",1)[-1]
        if not name.startswith(tuple(category+"_"+k for k in (pattern if isinstance(pattern,tuple) else (pattern,)))):
            continue
        x,y,z=cmds.xform(tr,q=True,ws=True,t=True)
        limit_x,limit_z={
            "B01-DoubleDoor":(100,110),"B02-ClinicWindow":(105,31),"B06-ClinicDoor":(100,110),
            "B07-SlidingGlassEntry":(45,180),"B08-CorridorWall":(50,32)
        }.get(id,(35,31))
        if abs(x-anchor[0])>limit_x or abs(z-anchor[2])>limit_z:continue
        model=cmds.parent(cmds.duplicate(tr,rr=True)[0],group)[0]
        cmds.xform(model,ws=True,t=(x-anchor[0],y-anchor[1],z-anchor[2]))
        shape=cmds.listRelatives(model,s=True,f=True)[0]
        key=cmds.getAttr(shape+".hospitalFinish")
        if key not in materials:
            materials[key]={"name":key,"linear":cmds.getAttr(key+".baseColor")[0],
             "metal":cmds.getAttr(key+".metalness"),"rough":cmds.getAttr(key+".specularRoughness"),
             "alpha":cmds.getAttr(key+".opacity")[0][0]}
            if cmds.getAttr(key+".emission")>0:materials[key]["emission"]=cmds.getAttr(key+".emissionColor")[0]
            image=cmds.listConnections(key+".baseColor",type="file")
            if image:
                location=Path(cmds.getAttr(image[0]+".fileTextureName"))
                assert location.is_file() and location.resolve().is_relative_to(root)
                materials[key]["base_map"]=location
                materials[key]["linear"]=[1,1,1]
        meshes.append(shape)
    assert meshes,id
    ma=out/(id+".ma");fbx=out/(id+".fbx");glb=out/(id+".glb")
    cmds.select(group,r=True)
    cmds.file(ma.as_posix(),exportSelected=True,type="mayaAscii",force=True,shader=True)
    mel.eval('FBXExport -f "'+fbx.as_posix()+'" -s')
    data=writer.export_glb(cmds,om,meshes,glb,materials,keep_mesh_hierarchy=True)
    cmds.file(new=True,force=True)
    cmds.file(fbx.as_posix(),i=True,type="FBX",executeScriptNodes=False)
    reopened=cmds.ls(type="mesh")
    assert len(reopened)==len(meshes),(id,len(reopened),len(meshes))
    rows[id]={"maya":ma.relative_to(root).as_posix(),"fbx":fbx.relative_to(root).as_posix(),
              "glb":glb.relative_to(root).as_posix(),**data,"reimported":len(reopened)}
    print(id,data["meshCount"],flush=True)
(proof/"Maya独立建筑家具模块.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
maya.standalone.uninitialize()
