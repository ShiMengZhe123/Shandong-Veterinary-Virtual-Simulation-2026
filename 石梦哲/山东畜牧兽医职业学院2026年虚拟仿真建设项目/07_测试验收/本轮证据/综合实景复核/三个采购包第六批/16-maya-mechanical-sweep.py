from pathlib import Path
import json, os, sys
from importlib.util import module_from_spec,spec_from_file_location

import maya.standalone
maya.standalone.initialize()
from maya import cmds
from maya.api import OpenMaya as om

root=Path(os.environ["HOSPITAL_PROJECT_ROOT"])
rooms=root/"02_三维模型/02_十一科室场景/Maya整改"
work=root/"07_测试验收/.work/phase-current-review"
web=root/"01_软件系统/宠物医院漫游虚拟仿真/web"
manifest=json.loads((web/"asset_manifest.json").read_bytes())
module_path=root/"02_三维模型/07_模型源文件与生成脚本/Maya/fixture-sync.py"
spec=spec_from_file_location("fixture_io",module_path)
scan=module_from_spec(spec)
spec.loader.exec_module(scan)
hospital,_=scan.read_glb(web/"assets/maya/hospital.glb")
door_config=hospital["extras"]["doors"]

def points(shape):
    mesh=scan.read_shape(cmds,om,shape)
    return [tuple(point)[:3] for point in mesh.getPoints(om.MSpace.kWorld)]

def attr(shape,name):
    return cmds.getAttr(shape+"."+name) if cmds.attributeQuery(name,node=shape,exists=True) else None

def box_of(scene):
    return {shape:cmds.exactWorldBoundingBox(shape) for shape in scene}

def overlap(first,second):
    return all(min(first[axis+3],second[axis+3])-max(first[axis],second[axis])>.2 for axis in range(3))

def inside(vertices,dest,bounds):
    candidate=[]
    for vertex in vertices:
        if all(bounds[axis]+.18<vertex[axis]<bounds[axis+3]-.18 for axis in range(3)):
            candidate.append(vertex)
    if not candidate:return 0
    mesh=scan.read_shape(cmds,om,dest)
    ray=om.MFloatVector(1,.427,.213).normal()
    acceleration=mesh.autoUniformGridParams()
    hits=0
    for point in candidate:
        intersections=mesh.allIntersections(om.MFloatPoint(*point),ray,om.MSpace.kWorld,100000,False,
                                            accelParams=acceleration,sortHits=True)
        if intersections and len(intersections[0])%2:
            hits+=1
    return hits

def penetration(moving,static):
    candidates=[(m,s) for m,moving_box in moving.items() for s,static_box in static.items()
                 if overlap(moving_box,static_box)]
    verified=[]
    for first,second in candidates:
        hit=inside(points(first),second,static[second])+inside(points(second),first,moving[first])
        if hit:
            verified.append([first,second,hit])
    return {"broadPhasePairs":len(candidates),"vertexHits":verified}

def read_room(name):
    scene=rooms/(name+"-Assembled.ma")
    cmds.file(scene.as_posix(),open=True,force=True,executeScriptNodes=False)
    cmds.currentTime(1)
    nodes=cmds.ls(type="mesh",noIntermediate=True,long=True)
    return scene,nodes

def tagged_door(door_id,meshes):
    data={shape:json.loads(attr(shape,"hospitalData")) for shape in meshes if attr(shape,"hospitalData")}
    door=door_config[door_id]
    moving={label:[shape for shape,item in data.items() if item.get("doorLeaf")==label]
            for label in door["leaves"]}
    moving_shapes={shape for mesh in moving.values() for shape in mesh}
    if any(not group for group in moving.values()):
        raise ValueError((door_id,"missing keys"))
    # Door panels, grips and glazing are evaluated as a unit. Adjacent meshes are screened separately.
    moving_parents={shape.rsplit("|",1)[0] for shape in moving_shapes}
    static={shape:bound for shape,bound in box_of(set(meshes)-moving_shapes).items()
            if not any(shape.startswith(parent+"|") for parent in moving_parents)}
    static={shape:bounds for shape,bounds in static.items()
            if all(bounds[axis]-310<=door["center"][axis]*100<=bounds[axis+3]+310 for axis in (0,2))}
    poses={shape:[om.MPoint(*point) for point in points(shape)] for shape in moving_shapes}
    tracked={}
    for label,group in moving.items():
        tracked[label]=[(shape,scan.read_shape(cmds,om,shape)) for shape in group]
    frames=[]
    for step in range(21):
        t=step/20
        amount=2*min(t,1-t)
        for label, group in tracked.items():
            config=door["leaves"][label]
            pivot=om.MPoint(*[axis*100 for axis in config["pivot"]])
            for shape,mesh in group:
                if "rotation" in config:
                    rotation=om.MQuaternion(config["rotation"]*amount,om.MVector.kYaxisVector)
                    updated=[pivot+(point-pivot).rotateBy(rotation) for point in poses[shape]]
                else:
                    vector=om.MVector(0,0,config["travelZ"]*100*amount)
                    updated=[point+vector for point in poses[shape]]
                mesh.setPoints(om.MPointArray(updated),om.MSpace.kWorld)
        bounds=box_of(moving_shapes)
        pairs=penetration(bounds,static)
        frames.append({"t":t,**pairs})
    initial={(first,second) for first,second,_ in frames[0]["vertexHits"]}
    new_pairs={(first,second) for f in frames for first,second,_ in f["vertexHits"]}-initial
    return {"movingShapes":sorted(moving_shapes),"adjacentShapes":len(static),
            "source":"正式科室玛雅网格与运行GLB门扇轴心、位移及角度","frames":frames,
            "newVertexPenetrationPairs":sorted(new_pairs)}

def teaching_mechanisms(meshes,room):
    rows=[]
    transforms=[n for n in cmds.ls(type="transform",long=True) if attr(n,"teachingPlacement")]
    for d in room["devices"]:
        if d["asset"] not in {"A13","A19","A31"}:continue
        top=next((t for t in transforms if attr(t,"teachingPlacement")==d["id"]),None)
        if top is None:
            rows.append({"id":d["id"],"asset":d["asset"],"error":"正式设备实例缺失"})
            continue
        assembly=[shape for shape in meshes if shape.startswith(top+"|")]
        defs=manifest.get("device_operations",{}).get(d["asset"])
        keyed=[n for n in cmds.listRelatives(top,ad=True,type="transform",fullPath=True) or []
               if cmds.keyframe(n,q=True,keyframeCount=True)]
        row={"id":d["id"],"asset":d["asset"],"dag":top,"keyed":keyed}
        if defs is None:
            row["gap"]="正式配置没有诊断台升降的运行通道"
            rows.append(row)
            continue
        names={name if name!="top" else "part_top" for name in defs["nodes"]}
        extras={shape:json.loads(attr(shape,"hospitalData") or "{}") for shape in assembly}
        names.update(name for shape in assembly for name in (extras[shape].get("exportName",""),)
                     if name.startswith(tuple(defs.get("auxiliaryPrefixes",()))))
        def part_name(shape):
            return extras[shape].get("exportName") or shape.split("|")[-2].split(":")[-1]
        moving=[shape for shape in assembly if part_name(shape) in names
                or any(node.split(":")[-1] in names for node in shape.split("|")[:-1])]
        extension=next((shape for shape in assembly if part_name(shape)==defs.get("extension")),None)
        if extension is not None and extension not in moving:
            moving.append(extension)
        if not moving:
            row["error"]="正式配置指定的运动部件在Maya装配中缺失"
            rows.append(row)
            continue
        initial=box_of(moving)
        poses={shape:[om.MPoint(*point) for point in points(shape)] for shape in moving}
        all_static=box_of(set(meshes)-set(moving))
        static={shape:bounds for shape,bounds in all_static.items()
                if any(all(min(box[axis+3]+35,bounds[axis+3])>=max(box[axis]-35,bounds[axis])
                           for axis in range(3)) for box in initial.values())}
        frames=[]
        axis="xyz".index(defs["axis"])
        mesh_by_shape={shape:scan.read_shape(cmds,om,shape) for shape in moving}
        tilt=defs.get("tilt")
        device_transform=om.MMatrix(cmds.xform(top,query=True,worldSpace=True,matrix=True))
        tilt_axis=om.MVector(1,0,0)*device_transform
        tilt_axis.normalize()
        pivot=om.MPoint(*[value*100 for value in tilt["pivot"]])*device_transform if tilt else None
        base_y=min(point.y for point in poses[extension]) if extension else None
        extension_height=max(point.y for point in poses[extension])-base_y if extension else None
        for step in range(21):
            t=step/20
            offset=[0,0,0]
            if tilt:
                travel_amount=min(t*4,1,(1-t)*4)
                tilt_amount=max(0,1-abs(t-.5)*4)
            else:
                travel_amount=2*min(t,1-t)
                tilt_amount=0
            offset[axis]=defs["travel"]*100*travel_amount
            vector=om.MVector(*offset)
            degrees=tilt["degrees"]*tilt_amount if tilt else 0
            for shape,mesh in mesh_by_shape.items():
                track=part_name(shape)
                if degrees and track.replace("part_top","top").startswith(tuple(tilt["nodePrefixes"])):
                    rotation=om.MQuaternion(degrees*3.141592653589793/180,tilt_axis)
                    changed=[pivot+(point-pivot).rotateBy(rotation)+vector for point in poses[shape]]
                elif shape==extension:
                    changed=[om.MPoint(p.x,p.y+(p.y-base_y)/extension_height*offset[axis],p.z) for p in poses[shape]]
                else:
                    changed=[point+vector for point in poses[shape]]
                mesh.setPoints(om.MPointArray(changed),om.MSpace.kWorld)
            frames.append({"t":t,"motionCm":offset,"tiltDegrees":degrees,**penetration(box_of(moving),static)})
        original_pairs={(first,second) for first,second,_ in frames[0]["vertexHits"]}
        new={(first,second) for f in frames for first,second,_ in f["vertexHits"]}-original_pairs
        row.update({"movingShapes":moving,"adjacentShapes":len(static),"axis":defs["axis"],
                    "travelCm":defs["travel"]*100,"frames":frames,"newVertexPenetrationPairs":sorted(new)})
        rows.append(row)
    return rows

output=work/"16-maya-mechanical-sweep.json"
report={"maya":cmds.about(version=True),"units":"cm","samplesPerMotion":21,"rooms":{}}
resume="--resume" in sys.argv
if resume and output.exists():
    report=json.loads(output.read_bytes())
for room in manifest["rooms"]:
    name=room["id"]
    if resume and name in report["rooms"]:
        continue
    scene,meshes=read_room(name)
    row={"file":str(scene.relative_to(root)),"meshCount":len(meshes),"doors":{}}
    if name in door_config and "--devices-only" not in sys.argv:
        row["doors"][name]=tagged_door(name,meshes)
    row["mechanisms"]=teaching_mechanisms(meshes,room)
    report["rooms"][name]=row
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(name,"doors",list(row["doors"]),"devices",len(row["mechanisms"]),flush=True)
covered={door_id for room in report["rooms"].values() for door_id in room["doors"]}
if set(door_config)-covered and "--devices-only" not in sys.argv:
    scene=root/"02_三维模型/01_医院建筑与公共空间/Maya整改/Public-Corridor.ma"
    cmds.file(scene.as_posix(),open=True,force=True,executeScriptNodes=False)
    cmds.currentTime(1)
    meshes=cmds.ls(type="mesh",noIntermediate=True,long=True)
    public=report.setdefault("publicEntrances",{})
    for door_id in sorted(set(door_config)-covered):
        public[door_id]=tagged_door(door_id,meshes)
        print(door_id,len(public[door_id]["frames"]),"frames",flush=True)
output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
maya.standalone.uninitialize()
