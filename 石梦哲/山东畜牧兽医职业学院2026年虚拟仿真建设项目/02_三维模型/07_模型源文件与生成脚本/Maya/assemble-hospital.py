"""Assemble native Maya floor plan and exact equipment instances for delivery."""
import importlib.util
import runpy
import json
import math
import os
from pathlib import Path
import sys

import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds,mel
from maya.api import OpenMaya as om

ROOT=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
WORK=Path(os.environ["HOSPITAL_MAYA_WORK"]).resolve()
EVIDENCE=Path(os.environ["HOSPITAL_MAYA_EVIDENCE"]).resolve()
MODELS=ROOT/"02_三维模型"
APP=ROOT/"01_软件系统/宠物医院漫游虚拟仿真"
ARCH=MODELS/"01_医院建筑与公共空间/Maya整改"
DEV=MODELS/"03_医疗设备/Maya整改"
SUITES=MODELS/"02_十一科室场景/Maya整改"
DELIVERY=MODELS/"08_完整模型交付清单"
PATHS=(ARCH,DEV,SUITES,DELIVERY)
for path in PATHS:assert path.resolve().is_relative_to(ROOT)
cmds.workspace((WORK/"workspace").as_posix(),openWorkspace=True)
manifest=json.loads((APP/"web/asset_manifest.json").read_bytes())
with (APP/"web/assets/maya/hospital.glb").open("rb") as stream:
    import struct
    header=stream.read(20)
    size=struct.unpack_from("<I",header,12)[0]
    doors=json.loads(stream.read(size))["extras"]["doors"]
devices=json.loads((EVIDENCE/"Maya设备资产验证.json").read_bytes())
cmds.loadPlugin("fbxmaya",quiet=True)
spec=importlib.util.spec_from_file_location("maya_gltf",Path(__file__).with_name("maya-gltf.py"))
writer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)
def save_file(out):
    cmds.file(rename=out.as_posix())
    cmds.file(save=True,type="mayaAscii",force=True)
def open_file(src):
    cmds.file(src.as_posix(),open=True,force=True,executeScriptNodes=False)
    cmds.currentTime(1)
def assets(room,root):
    for k,device in enumerate(room["devices"]):
        asset=device["asset"]
        spec=room.get("scale_instance") if asset=="A06" else device
        namespace=f'{room["id"]}_{asset}_{k}'
        new=cmds.file((DEV/(asset+".ma")).as_posix(),i=True,type="mayaAscii",namespace=namespace,
             returnNewNodes=True,executeScriptNodes=False,ignoreVersion=True)
        node=next(n for n in new if n.endswith(":"+asset+"_Source") and cmds.nodeType(n)=="transform")
        node=cmds.parent(node,root)[0]
        cmds.xform(node,worldSpace=True,t=tuple(v*100 for v in spec["position"]))
        yaw=device.get("yaw",math.pi if room["id"]=="reception" and asset in ("A02","A03") else 0)
        cmds.xform(node,worldSpace=True,ro=(0,math.degrees(yaw),0))
        attr="teachingPlacement"
        cmds.addAttr(node,longName=attr,dataType="string")
        cmds.setAttr(node+"."+attr,device["id"],type="string")
def export_fbx(groups,dest):
    cmds.select(groups,r=True)
    mel.eval('FBXResetExport')
    mel.eval('FBXExportInputConnections -v true')
    mel.eval('FBXExportEmbeddedTextures -v false')
    mel.eval('FBXExport -f "'+dest.as_posix()+'" -s')
def shape_list(nodes):
    return [n for n in cmds.listRelatives(nodes,ad=True,type='mesh',fullPath=True) or []
            if not cmds.getAttr(n+".intermediateObject")]
def query_materials(meshes):
    materials={}
    for shape in meshes:
        mat=cmds.getAttr(shape+".hospitalFinish")
        sg=next(g for g in cmds.listConnections(shape,type="shadingEngine") if g!="initialShadingGroup")
        shader=cmds.listConnections(sg+".surfaceShader")[0]
        mat=shader.split("|")[-1]
        if mat not in materials:
            col=cmds.getAttr(shader+".baseColor")[0]
            tr=cmds.getAttr(shader+".opacity")[0][0]
            data={"name":mat,"linear":col,"metal":cmds.getAttr(shader+".metalness"),
              "rough":cmds.getAttr(shader+".specularRoughness"),"alpha":tr}
            if cmds.getAttr(shader+".emission")>0:
                data["emission"]=cmds.getAttr(shader+".emissionColor")[0]
            file=cmds.listConnections(shader+".baseColor",type="file")
            if file:
                path=Path(cmds.getAttr(file[0]+".fileTextureName"))
                if not path.is_absolute():
                    path=MODELS/path
                assert path.is_file() and path.resolve().is_relative_to(MODELS),path
                data["base_map"]=path
                if "Porcelain" in mat or mat.startswith("Sign_"):
                    data["linear"]=[1,1,1]
                prefix=path.stem.removesuffix("_base")
                if "Porcelain" in mat:
                    data["normal_map"]=path.with_name("porcelain_normal.png")
                    data["rough_map"]=path.with_name("porcelain_roughness.png")
                    data["ao_map"]=path.with_name("porcelain_ao.png")
                elif path.with_name(prefix+"_normal.png").is_file():
                    data["normal_map"]=path.with_name(prefix+"_normal.png")
                    data["rough_map"]=path.with_name(prefix+"_metal_rough.png")
            materials[mat]=data
        cmds.setAttr(shape+".hospitalFinish",mat,type="string")
    return materials

def export_standard(groups,folder,stem,copy_glb=True):
    sources=shape_list(groups)
    if copy_glb:
        materials=query_materials(sources)
        output=writer.export_glb(cmds,om,sources,folder/(stem+".glb"),materials,{"doors":doors},keep_mesh_hierarchy=True)
    else:output={}
    ma=folder/(stem+".ma")
    fbx=folder/(stem+".fbx")
    save_file(ma)
    if fbx.stem.endswith("-Assembled"):
        helper = runpy.run_path(str(Path(__file__).with_name("assembled_skin.py")))
        helper["prepare_assembled_skins"]()
    export_fbx(groups,fbx)
    return {"maya":ma.relative_to(ROOT).as_posix(),"fbx":fbx.relative_to(ROOT).as_posix(),
            "glb":(folder/(stem+".glb")).relative_to(ROOT).as_posix(),"meshCount":len(sources),**output}

def within(shape,zone):
    xa,za,xb,zb=zone
    minx,_,minz,maxx,_,maxz=cmds.exactWorldBoundingBox(shape)
    return minx>=xa and maxx<=xb and minz>=za and maxz<=zb

def simple_panel(name,size,pos,shader,parent):
    node=cmds.polyCube(name=name,width=size[0],height=size[1],depth=size[2],ch=False)[0]
    node=cmds.parent(node,parent)[0]
    cmds.xform(node,ws=True,t=pos)
    shape=cmds.listRelatives(node,s=True,f=True)[0]
    cmds.sets(shape,e=True,forceElement=shader+"SG")
    for key,value in (("hospitalFinish",shader),("hospitalData","{}")):
        cmds.addAttr(shape,longName=key,dataType="string")
        cmds.setAttr(shape+"."+key,value,type="string")
    return shape


def porcelain_uv(shape):
    selected=om.MSelectionList()
    selected.add(shape)
    dag=selected.getDagPath(0)
    mesh=om.MFnMesh(dag)
    points=mesh.getPoints(om.MSpace.kWorld)
    counts,vertices=mesh.getVertices()
    mesh.clearUVs("map1")
    mesh.setUVs(om.MFloatArray([p.x/280 for p in points]),
                om.MFloatArray([p.z/280 for p in points]),"map1")
    mesh.assignUVs(counts,vertices,"map1")


suites_only=sys.argv[1:]==["--suites-only"]
if sys.argv[1:] and not suites_only:
    raise ValueError("Expected --suites-only or no arguments")
summary=EVIDENCE/"Maya整院科室装配.json"
report={"all":json.loads(summary.read_bytes())["all"]} if suites_only else {}
if not suites_only:
    open_file(ARCH/"Hospital-Maya.ma")
    models=cmds.group(empty=True,name="Teaching_Equipment")
    for room in manifest["rooms"]:
        group=cmds.group(empty=True,name=room["id"]+"_devices",parent=models)
        assets(room,group)
    report["all"]=export_standard(["PetHospital_Maya",models],ARCH,"Hospital-Assembled")

public_nodes=("|PetHospital_Maya|public","|PetHospital_Maya|reception")
for room in manifest["rooms"]:
    section=room["id"]
    open_file(ARCH/"Hospital-Assembled.ma")
    if section=="reception":minimum=(-300,-200,600,500)
    else:
        left,right,back,front=room["bounds"]
        minimum=(left*100,back*100,right*100,front*100)
    left,back,right,front=minimum
    shell=cmds.group(empty=True,name=section+"_FullArchitecture")
    original=cmds.ls("|PetHospital_Maya|"+section,long=True)[0]
    cmds.parent(original,shell)
    for shape in shape_list(public_nodes[:1]):
        if any(code in shape for code in ("ceiling_perimeter","corridor_wall","facade_wall")):
            continue
        if within(shape,(left-11,back-11,right+11,front+11)):
            tr=cmds.listRelatives(shape,p=True,f=True)[0]
            dupe=cmds.duplicate(tr,rr=True)[0]
            cmds.parent(dupe,shell)
    if section=="reception":
        plate=simple_panel("Reception_floor",(right-left,4,front-back),
                           ((left+right)/2,-2,(back+front)/2),"Porcelain",shell)
        porcelain_uv(plate)
        simple_panel("Reception_ceiling",(900,12,700),(150,319,150),"CeilingWhite",shell)
        for edge in (-200,500):
            for start,end in ((-300,-89),(89,511),(689,900)):
                if start>=600:continue
                end=min(600,end)
                simple_panel("Reception_corridor_partition",(end-start,315,17),((end+start)/2,157.5,edge),"WallWarm",shell)
    else:
        w,d=right-left,front-back
        x,z=(left+right)/2,(front+back)/2
        simple_panel("Suite_ceiling",(w,12,d),(x,319,z),"CeilingWhite",shell)
        # The omitted long shared walls terminate at this standalone footprint.
        for edge in (left,right):
            if not any("suite_partition" in n and abs(cmds.xform(n,q=True,ws=True,t=True)[0]-edge)<.01
                       for n in cmds.listRelatives(shell,ad=True,type="transform")):
                simple_panel("Suite_side_wall",(17,315,d),(edge,157.5,z),"WallWarm",shell)
        door=room["door_z"]*100
        center=room["navigation_position"][0]*100
        for a,b in ((left,center-89),(center+89,right)):
            simple_panel("Suite_corridor_partition",(b-a,315,17),((a+b)/2,157.5,door),"WallWarm",shell)
        exterior=back if door==front else front
        for a,b in ((left,center-99),(center+99,right)):
            simple_panel("Suite_facade_wall",(b-a,315,17),((a+b)/2,157.5,exterior),"WallWarm",shell)
    group=cmds.parent("|Teaching_Equipment|"+section+"_devices",world=True)[0]
    cmds.delete("PetHospital_Maya","Teaching_Equipment")
    report[section]=export_standard([shell,group],SUITES,section+"-Assembled")
    print(section,report[section]["meshCount"],len(room["devices"]),flush=True)
for key,item in report.items():
    if suites_only and key=="all":
        continue
    cmds.file(new=True,force=True);cmds.currentUnit(linear="cm")
    cmds.file((ROOT/item["fbx"]).as_posix(),i=True,type="FBX",executeScriptNodes=False)
    nodes=cmds.ls(type="mesh")
    assert len(nodes)==item["meshCount"],(key,len(nodes),item)
    item["fbxReimport"]={"meshes":len(nodes),"uvMeshes":sum(bool(cmds.polyEvaluate(n,uvcoord=True)) for n in nodes)}
    print(key,"FBX",len(nodes),flush=True)
summary.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
maya.standalone.uninitialize()
