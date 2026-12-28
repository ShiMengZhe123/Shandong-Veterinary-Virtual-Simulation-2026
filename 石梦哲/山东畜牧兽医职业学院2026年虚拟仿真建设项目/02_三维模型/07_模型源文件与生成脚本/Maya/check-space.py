"""Sample assembled meshes in Maya world centimeters and report contact candidates."""
import json
import os
from pathlib import Path

import maya.standalone
maya.standalone.initialize()
from maya import cmds
from maya.api import OpenMaya as om

root=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
work=root/"07_测试验收/.work/phase-current-review"
phase=os.environ.get("HOSPITAL_SPATIAL_PHASE","before")
import sys
if len(sys.argv)>1:
    phase=sys.argv[1]
scenes=root/"02_三维模型/02_十一科室场景/Maya整改"
assembly=root/"02_三维模型/01_医院建筑与公共空间/Maya整改/Hospital-Assembled.ma"
manifest=json.loads((root/"01_软件系统/宠物医院漫游虚拟仿真/web/asset_manifest.json").read_bytes())
by_id={r["id"]:r for r in manifest["scene_characters"]}
samples=(1,7,13,19,25,31,37,43,49)

def open_scene(path):
    cmds.file(path.as_posix(),open=True,force=True,executeScriptNodes=False)
    cmds.currentTime(1)

def fnmesh(name):
    s=om.MSelectionList()
    s.add(name)
    return om.MFnMesh(s.getDagPath(0))

def shapes(node):
    return [n for n in cmds.listRelatives(node,ad=True,type="mesh",fullPath=True) or []
            if not cmds.getAttr(n+".intermediateObject")]

def bbox(nodes):
    return cmds.exactWorldBoundingBox(nodes)

def intersection(a,b):
    return [max(0,min(a[k+3],b[k+3])-max(a[k],b[k])) for k in range(3)]

def attr(node,name):
    return cmds.getAttr(node+"."+name) if cmds.attributeQuery(name,node=node,exists=True) else None

def world(node):
    return cmds.xform(node,q=True,ws=True,t=True)

def hit_count(points, candidate, bounds):
    if not points:
        return 0
    mesh=fnmesh(candidate)
    ray=om.MFloatVector(1,.173,.097).normal()
    options=mesh.autoUniformGridParams()
    hits=0
    for p in points:
        if not all(bounds[k]+.2<p[k]<bounds[k+3]-.2 for k in range(3)):
            continue
        try:
            result=mesh.allIntersections(om.MFloatPoint(*p),ray,om.MSpace.kWorld,10000,False,
                                         accelParams=options,sortHits=True)
        except RuntimeError:
            continue
        if result and len(result[0])%2:
            hits+=1
    return hits

def inspect_actors():
    report={}
    for node in [n for n in cmds.ls(type="transform",long=True) if n.rsplit("|",1)[-1].split(":")[-1].startswith("SceneActor_")]:
        actor_id=attr(node,"actorId")
        if actor_id not in by_id:
            continue
        parent=cmds.listRelatives(node,p=True,fullPath=True)[0]
        if parent.rsplit("|",1)[-1].startswith("ActorAnchor_"):
            parent=cmds.listRelatives(parent,p=True,fullPath=True)[0]
        children=cmds.listRelatives(node,c=True,type="transform",fullPath=True)
        others=[s for s in shapes(parent) if "|SceneActor_" not in s]
        actor_shapes=shapes(node)
        joints=cmds.listRelatives(node,ad=True,type="joint",fullPath=True) or []
        joint_roots=[j for j in joints if cmds.nodeType(cmds.listRelatives(j,p=True,fullPath=True)[0])!="joint"]
        anchor=world(node)
        root_pose={"node":node,"local":attr(node,"translate")[0],"world":anchor,"rotation":attr(node,"rotate")[0],
                   "rootScale":attr(children[0],"scale")[0],"bones":joint_roots,"shapeCount":len(actor_shapes)}
        cmds.currentTime(1)
        actor_box=bbox(actor_shapes)
        nearby=[]
        for shape in others:
            b=bbox([shape])
            if all(min(actor_box[k+3]+25,b[k+3])>=max(actor_box[k]-25,b[k]) for k in range(3)):
                nearby.append((shape,b))
        frames=[]
        for f in samples:
            cmds.currentTime(f)
            body=bbox(actor_shapes)
            broad=[(shape,b,intersection(body,b)) for shape,b in nearby
                   if all(depth>.25 for depth in intersection(body,b))]
            points=[(v.x,v.y,v.z) for s in actor_shapes for v in fnmesh(s).getPoints(om.MSpace.kWorld)]
            support_y=anchor[1]
            contact=[p for p in points if abs(p[1]-support_y)<1.0]
            hits=[]
            for shape,b,depth in broad:
                count=hit_count(points,shape,b)
                hits.append({"node":shape,"depthCm":depth,"insideVertices":count,"bounds":b})
            frames.append({"frame":f,"bounds":body,"nearSupportVertices":len(contact),
                           "minRelativeSupportCm":body[1]-support_y,
                           "suspects":hits})
        report[actor_id]={**root_pose,"room":by_id[actor_id]["room"],"frames":frames}
        print(actor_id,"frames",len(frames),"vertex penetrations",sum(h["insideVertices"] for f in frames for h in f["suspects"]),flush=True)
    return report

open_scene(assembly)
actors=inspect_actors()
missing=sorted(set(by_id)-set(actors))
details={}
for room in ("canine","lab"):
    open_scene(scenes/(room+".ma"))
    details[room+"-source"]={"nodes":len(cmds.ls(type="transform",long=True)),
                           "anchors":{t:world(t) for t in cmds.ls("ActorAnchor_*",type="transform",long=True)}}
    open_scene(scenes/(room+"-Assembled.ma"))
    details[room+"-assembly"]={}
    selection=[]
    for t in cmds.ls(type="transform",long=True):
        if any(s in t.rsplit("|",1)[-1] for s in ("lab_analyzer_counter","lab_instrument_counter","SceneActor_")) or attr(t,"teachingPlacement") in ("2-22.Z02.01","2-22.Z08.02"):
            selection.append(t)
    for t in selection:
        details[room+"-assembly"][t]={"node":t,"worldCm":world(t),"bounds":bbox(shapes(t)) if shapes(t) else None}
        if attr(t,"teachingPlacement")=="2-22.Z02.01":
            details[room+"-assembly"][t]["parts"]={s:bbox([s]) for s in shapes(t)}
mechanisms={}
open_scene(assembly)
doors=[n for n in cmds.ls(type="transform",long=True) if attr(n,"doorLeaf") or n.rsplit("|",1)[-1].startswith("DoorPivot_")]
devices=[n for n in cmds.ls(type="transform",long=True)
         if attr(n,"teachingPlacement") in ("2-22.Z02.01","2-22.Z06.01","2-22.Z09.01","2-22.Z09.02","2-22.Z09.03")]
for node in [*doors,*devices]:
    descendants=[node,*(cmds.listRelatives(node,ad=True,type="transform",fullPath=True) or [])]
    animated=[d for d in descendants if cmds.keyframe(d,q=True,keyframeCount=True)]
    for target in animated:
        mesh=shapes(target)
        if not mesh:
            continue
        readings=[]
        for frame in samples:
            cmds.currentTime(frame)
            readings.append({"frame":frame,"world":world(target),"rotation":cmds.xform(target,q=True,ws=True,ro=True),
                             "bounds":bbox(mesh)})
        mechanisms[target]=readings
report={"phase":phase,"units":"cm","frames":samples,"actors":actors,"missingMayaInstances":missing,
        "sourceAndAssembly":details,"mechanismSamples":mechanisms}
(work/("space-"+phase+".json")).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
maya.standalone.uninitialize()

