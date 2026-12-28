"""Open a delivery FBX and restore PBR channels from its project-side index in Maya."""
from collections import defaultdict
import json
import os
from pathlib import Path
import re
import sys
import struct

import maya.standalone

ROOT=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
MODELS=ROOT/"02_三维模型"
WORK=Path(os.environ["HOSPITAL_MAYA_WORK"]).resolve()
EVIDENCE=Path(os.environ["HOSPITAL_MAYA_EVIDENCE"]).resolve()
assert WORK.is_relative_to(ROOT) and EVIDENCE.is_relative_to(ROOT)

def safe(name):
    cleaned=re.sub(r"[^A-Za-z0-9_]+","_",name or "")
    return cleaned if cleaned and not cleaned[0].isdigit() else "part_"+cleaned

def map_path(value):
    file=(MODELS/value).resolve(strict=True)
    if not file.is_relative_to(MODELS):raise ValueError(value)
    return str(value).replace("\\","/")

def restore_chinese_labels(cmds):
    restored=0
    for node in cmds.ls(type="transform",long=True):
        if not cmds.attributeQuery("hospitalDisplayNameUtf8",node=node,exists=True):
            continue
        label=bytes.fromhex(cmds.getAttr(node+".hospitalDisplayNameUtf8")).decode("utf-8")
        if not cmds.attributeQuery("displayName",node=node,exists=True):
            cmds.addAttr(node,longName="displayName",dataType="string")
        cmds.setAttr(node+".displayName",label,type="string")
        if cmds.getAttr(node+".displayName")!=label:
            raise ValueError("中文名称恢复失败 "+node)
        restored+=1
    return restored

def create_surface(cmds, entry, suffix):
    shader=cmds.shadingNode("standardSurface",asShader=True,name="exchange_"+suffix)
    r,g,b,a=entry["baseColor"]
    cmds.setAttr(shader+".baseColor",r,g,b,type="double3")
    cmds.setAttr(shader+".metalness",entry["metallic"])
    cmds.setAttr(shader+".specularRoughness",entry["roughness"])
    cmds.setAttr(shader+".opacity",a,a,a,type="double3")
    emission=entry["emissive"]
    cmds.setAttr(shader+".emission",float(any(emission)))
    cmds.setAttr(shader+".emissionColor",*emission,type="double3")

    def texture(field, raw=True):
        value=entry.get(field)
        if not value:return None
        file=cmds.shadingNode("file",asTexture=True,name=shader+"_"+field)
        uv=cmds.shadingNode("place2dTexture",asUtility=True,name=file+"_uv")
        for source,destination in (("outUV","uvCoord"),("outUvFilterSize","uvFilterSize")):
            cmds.connectAttr(uv+"."+source,file+"."+destination,force=True)
        cmds.setAttr(file+".fileTextureName",map_path(value),type="string")
        if raw:cmds.setAttr(file+".colorSpace","Raw",type="string")
        return file

    color=texture("baseMap",raw=False)
    if color:
        multiply=cmds.shadingNode("multiplyDivide",asUtility=True,name=shader+"_tint")
        cmds.connectAttr(color+".outColor",multiply+".input1",force=True)
        cmds.setAttr(multiply+".input2",r,g,b,type="double3")
        cmds.connectAttr(multiply+".output",shader+".baseColor",force=True)
    channels=texture("metalRoughMap")
    if channels:
        for channel,param in (("Roughness","specularRoughness"),("Metallic","metalness")):
            scale=cmds.shadingNode("multDoubleLinear",asUtility=True,name=shader+"_"+param)
            cmds.connectAttr(channels+(".outColorG" if channel=="Roughness" else ".outColorB"),scale+".input1",force=True)
            cmds.setAttr(scale+".input2",entry[channel.lower()])
            cmds.connectAttr(scale+".output",shader+"."+param,force=True)
    normal=texture("normalMap")
    if normal:
        bump=cmds.shadingNode("bump2d",asUtility=True,name=shader+"_normal")
        cmds.setAttr(bump+".bumpInterp",1)
        cmds.setAttr(bump+".bumpDepth",entry.get("normalStrength",.38))
        cmds.connectAttr(normal+".outAlpha",bump+".bumpValue",force=True)
        cmds.connectAttr(bump+".outNormal",shader+".normalCamera",force=True)
    ao=texture("occlusionMap")
    if ao:
        # Keep occlusion available to the DCC and GLB workflow without baking ambient shadow into albedo.
        cmds.addAttr(shader,longName="exchangeOcclusionMap",attributeType="message")
        cmds.connectAttr(ao+".message",shader+".exchangeOcclusionMap",force=True)
    return shader


def restore(cmds, record, destination=None):
    path=(ROOT/record["fbx"]).resolve(strict=True)
    if not path.is_relative_to(MODELS):raise ValueError(path)
    cmds.file(new=True,force=True)
    cmds.currentUnit(linear="cm")
    cmds.file(path.as_posix(),i=True,type="FBX",executeScriptNodes=False)
    labels=restore_chinese_labels(cmds)
    incoming=defaultdict(list)
    for group in cmds.ls(type="shadingEngine"):
        connections=cmds.listConnections(group+".surfaceShader",source=True,destination=False) or []
        if connections and cmds.sets(group,q=True):
            incoming[connections[0]].append(group)
    candidates=defaultdict(list)
    for material in record["materials"]:
        name=":".join(safe(part) for part in (material["name"] or "").split(":"))
        if material not in candidates[name]:candidates[name].append(material)
    geometry_index=None
    def from_geometry(groups):
        nonlocal geometry_index
        if geometry_index is None:
            with (ROOT/record["glb"]).open("rb") as source:
                header=source.read(20)
                gltf=json.loads(source.read(struct.unpack_from("<I",header,12)[0]))
            geometry_index=defaultdict(set)
            for node in gltf["nodes"]:
                if "mesh" in node:
                    material=gltf["meshes"][node["mesh"]]["primitives"][0]["material"]
                    geometry_index[safe(node["name"])].add(material)
        numbers=set()
        for group in groups:
            members=cmds.sets(group,q=True) or []
            for member in members:
                items=cmds.ls(member.split(".")[0],long=True) or []
                for item in items:
                    if cmds.nodeType(item)=="mesh":
                        item=cmds.listRelatives(item,parent=True,fullPath=True)[0]
                    label=item.rsplit("|",1)[-1].rsplit(":",1)[-1]
                    numbers.update(geometry_index.get(label,()))
        return [record["materials"][i] for i in numbers]
    matched={}
    ambiguous=[]
    for name,groups in incoming.items():
        entries=candidates.get(name,[])
        if len(entries)!=1:entries=from_geometry(groups)
        if len(entries)!=1:
            ambiguous.append({"shader":name,"groups":len(groups),"candidates":len(entries)})
            continue
        shader=create_surface(cmds,entries[0],safe(name))
        for group in groups:
            cmds.connectAttr(shader+".outColor",group+".surfaceShader",force=True)
        matched[name]=len(groups)
    result={"asset":record["asset"],"fbx":record["fbx"],"matches":matched,"unresolved":ambiguous,
        "chineseLabelsRecovered":labels,
        "fbxMeshes":len(cmds.ls(type="mesh")),"animationCurves":len(cmds.ls(type="animCurve")),
        "materialGroups":sum(len(groups) for groups in incoming.values())}
    if destination:
        if not destination.resolve().is_relative_to(WORK):raise ValueError(destination)
        cmds.file(rename=destination.as_posix())
        cmds.file(save=True,type="mayaAscii",force=True)
    return result


def main():
    maya.standalone.initialize(name="python")
    from maya import cmds
    try:
        cmds.workspace(MODELS.as_posix(),openWorkspace=True)
        cmds.loadPlugin("fbxmaya",quiet=True)
        records=json.loads((MODELS/"08_完整模型交付清单/PBR材质与贴图索引.json").read_bytes())
        names=sys.argv[1:] or ["hospital","A31","A19"]
        all_assets=names==["--all"]
        selected=records if all_assets else [next(r for r in records if r["asset"]==name and r["category"]!="装配") for name in names]
        result=[]
        filename="FBX材质重建全清单.json" if all_assets else "FBX材质重建回归.json"
        for record in selected:
            name=record["asset"]
            destination=None if all_assets else WORK/(safe(name)+"-pbr-reimport.ma")
            item=restore(cmds,record,destination)
            item["category"]=record["category"]
            result.append(item)
            print(name,sum(item["matches"].values()),item["materialGroups"],
                  "unresolved",len(item["unresolved"]),flush=True)
        (EVIDENCE/filename).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    finally:
        maya.standalone.uninitialize()

if __name__=="__main__":main()
