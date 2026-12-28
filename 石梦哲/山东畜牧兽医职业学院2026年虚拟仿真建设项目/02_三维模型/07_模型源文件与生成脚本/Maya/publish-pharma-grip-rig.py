"""Add contact sockets and editable finger motion to the existing cleanroom worker."""
import hashlib
import json
import math
import os
from pathlib import Path
import struct

import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds, mel
from maya.api import OpenMaya as om

root = Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve(strict=True)
work = (Path(os.environ["HOSPITAL_MAYA_WORK"]) / "pharma-grip").resolve()
asset = root / "02_三维模型/药物制剂生产技术/制药洁净服工作人员"
assert work.is_relative_to(root) and asset.resolve().is_relative_to(root)
work.mkdir(exist_ok=True)
native = {ext: asset.with_suffix(ext) for ext in (".ma", ".fbx", ".glb")}
staged = {ext: work / path.name for ext, path in native.items()}
source = root / "07_测试验收/归档回滚/最终专项制药手部接触前" / asset.relative_to(root)
cmds.loadPlugin("fbxmaya", quiet=True)

def get_joint(name):
    found = cmds.ls(name.replace(".", "_"), long=True)
    assert len(found) == 1, name
    return found[0]

def loc(name, parent, translate):
    node = cmds.spaceLocator(name=name)[0]
    path = cmds.parent(node, parent, relative=True)[0]
    cmds.setAttr(path+".translate", *translate, type="double3")
    return path

def append_accessor(data, code, kind, values):
    data.extend(bytes((-len(data))%4))
    start = len(data)
    for row in values:
        data.extend(struct.pack("<"+code*len(row), *row))
    i = len(document["bufferViews"])
    document["bufferViews"].append({"buffer":0, "byteOffset":start, "byteLength":len(data)-start})
    entry = {"bufferView":i, "componentType":5126, "count":len(values), "type":kind}
    if kind == "SCALAR":
        entry.update(min=[values[0][0]], max=[values[-1][0]])
    document["accessors"].append(entry)
    return len(document["accessors"])-1

cmds.file(source.with_suffix(".ma").as_posix(), open=True, force=True, executeScriptNodes=False)
cmds.currentTime(1)
skin_count = len(cmds.ls(type="skinCluster"))
original_frames = math.ceil(max(cmds.keyframe(cmds.ls(type="animCurve"), query=True, timeChange=True)))
raw = source.with_suffix(".glb").read_bytes()
magic, version, size, json_bytes, tag = struct.unpack_from("<4sIII4s", raw)
assert (magic, version, size, tag) == (b"glTF",2,len(raw),b"JSON")
document = json.loads(raw[20:20+json_bytes])
payload = bytearray(raw[28+json_bytes:])
nodes = document["nodes"]
by_name = {node["name"]: index for index,node in enumerate(nodes)}
anchors = {}
for side in ("L","R"):
    parent_name = "Hand."+side
    hand = get_joint(parent_name)
    name = "PharmaPalm_"+side
    # Coordinates are local to the glTF hands, whose ancestor already has a 100x scale.
    socket = (0.00005 if side=="L" else -0.00005, .00072, -.00013)
    anchor = loc(name, hand, tuple(v*100 for v in socket))
    nodes[by_name[parent_name]]["children"].append(len(nodes))
    nodes.append({"name":name, "translation":socket})
    anchors[name] = {"parent":parent_name,"local_m_before_ancestor_scale":socket,
                     "pose_cm":cmds.xform(anchor, query=True, worldSpace=True, translation=True)}
for side in ("L","R"):
    name = "PharmaIndexContact_"+side
    index_name = "Index4."+side+"_end"
    anchor = loc(name, get_joint(index_name), (0,0,0))
    nodes[by_name[index_name]].setdefault("children", []).append(len(nodes))
    nodes.append({"name":name})
    anchors[name] = {"parent":index_name,"local_m_before_ancestor_scale":[0,0,0],
                     "pose_cm":cmds.xform(anchor, query=True, worldSpace=True, translation=True)}

frames = [original_frames+12, original_frames+22, original_frames+35, original_frames+48, original_frames+57]
sampling = [0,.5,1,1,0]
times = append_accessor(payload, "f","SCALAR", [((value-frames[0])/24,) for value in frames])
channels, samplers, finger_ranges = [], [], []
for side in ("L","R"):
    for digit in ("Index","Middle","Ring","Pinky","Thumb"):
        for number in (2,3,4) if digit!="Thumb" else (2,3):
            name = f"{digit}{number}.{side}"
            index = by_name[name]
            joint = get_joint(name)
            rest = om.MQuaternion(*nodes[index].get("rotation", (0,0,0,1)))
            max_angle = (28,43,27)[number-2] if digit!="Thumb" else (13,20)[number-2]
            angles = [-math.radians(max_angle)*v for v in sampling]
            values=[]
            for frame, angle in zip(frames,angles):
                q = om.MQuaternion(angle,om.MVector(1,0,0))*rest
                e = q.asEulerRotation()
                values.append((q.x,q.y,q.z,q.w))
                for axis, value in zip("XYZ",e):
                    cmds.setKeyframe(joint, attribute="rotate"+axis, time=frame, value=math.degrees(value))
            cmds.keyTangent(joint, attribute=["rotateX","rotateY","rotateZ"], itt="linear",ott="linear")
            channels.append({"sampler":len(samplers),"target":{"node":index,"path":"rotation"}})
            samplers.append({"input":times,"output":append_accessor(payload,"f","VEC4",values),"interpolation":"LINEAR"})
            finger_ranges.append(name)
assert skin_count and len(channels)==28
document["animations"].append({"name":"PharmaFingerGrip","channels":channels,"samplers":samplers})
document["buffers"][0]["byteLength"] = len(payload)
header = json.dumps(document, ensure_ascii=False,separators=(",",":")).encode()
header += b" "*((-len(header))%4)
staged[".glb"].write_bytes(struct.pack("<4sII",b"glTF",2,28+len(header)+len(payload))+
    struct.pack("<I4s",len(header),b"JSON")+header+struct.pack("<I4s",len(payload),b"BIN\0")+payload)
cmds.playbackOptions(maxTime=frames[-1],animationEndTime=frames[-1])
cmds.fileInfo("pharmaGrip","Palm and index sockets with editable finger closure; workcell contact solved against actual parts at runtime.")
cmds.currentTime(1)
cmds.file(rename=staged[".ma"].as_posix())
cmds.file(save=True,type="mayaAscii",force=True)
cmds.select("care_worker_Source",replace=True)
mel.eval("FBXResetExport")
mel.eval("FBXExportBakeComplexAnimation -v true")
mel.eval("FBXExportBakeComplexStart -v 1")
mel.eval(f"FBXExportBakeComplexEnd -v {frames[-1]}")
mel.eval(f'FBXExport -f "{staged[".fbx"].as_posix()}" -s')
checks={}
for ext in (".ma",".fbx"):
    if ext == ".ma":
        cmds.file(staged[ext].as_posix(),open=True,force=True,executeScriptNodes=False)
    else:
        cmds.file(new=True,force=True)
        cmds.file(staged[ext].as_posix(),i=True,type="FBX",executeScriptNodes=False)
    checked = len(cmds.ls(type="skinCluster"))
    n = len(cmds.ls(type="animCurve"))
    assert checked == skin_count and n >= len(channels) and all(cmds.objExists(key) for key in anchors)
    checks[ext]={"skins":checked,"animationCurves":n,"contactNodes":list(anchors)}
for ext,path in native.items():
    pending=path.with_suffix(ext+".pending")
    assert pending.resolve().is_relative_to(root)
    pending.write_bytes(staged[ext].read_bytes())
    pending.replace(path)
report={"maya":cmds.about(version=True),"checks":checks,"anchors":anchors,"drivenFingerJoints":finger_ranges,
        "editableFrames":frames,"glbClips":[clip["name"] for clip in document["animations"]],
        "hashes":{path.relative_to(root).as_posix():hashlib.sha256(path.read_bytes()).hexdigest() for path in native.values()}}
(work/"pharma-grip-rig.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
print(json.dumps(report,ensure_ascii=False),flush=True)
maya.standalone.uninitialize()
