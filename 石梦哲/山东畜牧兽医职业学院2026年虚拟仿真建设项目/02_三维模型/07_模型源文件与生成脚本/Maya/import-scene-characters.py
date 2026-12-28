"""Convert selected CC0, skinned GLB fixtures into Maya source and authored display clips."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import sys

import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds, mel
from maya.api import OpenMaya as om, OpenMayaAnim as oma

ROOT = Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
WORK = Path(os.environ["HOSPITAL_MAYA_WORK"]).resolve()
STAGE = WORK.parent / "住院导航"
assert STAGE.resolve().is_relative_to(ROOT)
cmds.loadPlugin("fbxmaya", quiet=True)
cmds.workspace((WORK/"workspace").as_posix(), openWorkspace=True)

def dag(name):
    selection = om.MSelectionList()
    selection.add(name)
    return selection.getDagPath(0)

def actor(asset, label, production=False):
    raw = (STAGE/(asset+".glb")).read_bytes()
    magic, version, length, size, chunk = struct.unpack_from("<4sIII4s", raw)
    assert (magic,version,length,chunk)==(b"glTF",2,len(raw),b"JSON")
    doc = json.loads(raw[20:20+size])
    binary = bytearray(raw[28+size:])
    assert doc.get("skins") and set(doc.get("extensionsUsed",[]))<={"KHR_materials_specular"}
    animals=asset in {"canine-companion","animal_cat","animal_owl"}
    author="Vuena" if asset in {"animal_cat","animal_owl"} else "Quaternius"
    nodes = doc["nodes"]
    cmds.file(new=True,force=True)
    cmds.currentUnit(linear="cm",time="film")
    source = cmds.group(empty=True,name=asset.replace("-","_")+"_Source")
    cmds.fileInfo("sourceLicense",author+" CC0 1.0; adapted for teaching observation")
    cmds.fileInfo("displayName",label)
    bones = {index for skin in doc["skins"] for index in skin["joints"]}
    native = {}
    def spawn(i,parent):
        node = nodes[i]
        name = re.sub(r"[^A-Za-z0-9_]","_",node.get("name","Part"))
        current = cmds.createNode("joint" if i in bones else "transform",name=name,parent=parent)
        current = cmds.ls(current,long=True)[0]
        native[i] = current
        if i in bones:
            cmds.setAttr(current+".segmentScaleCompensate",False)
            cmds.setAttr(current+".radius",.3)
        cmds.setAttr(current+".translate",*(x*100 for x in node.get("translation",[0,0,0])))
        cmds.setAttr(current+".scale",*node.get("scale",[1,1,1]))
        rotation=om.MQuaternion(*node.get("rotation",[0,0,0,1])).asEulerRotation()
        cmds.setAttr(current+".rotate",*(math.degrees(v) for v in (rotation.x,rotation.y,rotation.z)))
        for child in node.get("children",[]):
            spawn(child,current)
    for node in doc["scenes"][doc.get("scene",0)]["nodes"]:
        spawn(node,source)

    def read(index):
        row = doc["accessors"][index]
        view = doc["bufferViews"][row["bufferView"]]
        code = {5121:"B",5123:"H",5125:"I",5126:"f"}[row["componentType"]]
        count = {"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16}[row["type"]]
        start = view.get("byteOffset",0)+row.get("byteOffset",0)
        spec = struct.Struct("<"+code*count)
        stride = view.get("byteStride",spec.size)
        return [spec.unpack_from(binary,start+i*stride) for i in range(row["count"])]

    if asset=="care-worker":
        # Convert the source workwear palette and hard-hat silhouette to a modest scrub cap.
        colors={0:[.13,.29,.34],1:[.135,.28,.30],2:[.19,.33,.34],
                4:[.045,.065,.071],5:[.067,.095,.101],9:[.10,.20,.225],10:[.10,.20,.225]}
        for number,color in colors.items():
            doc["materials"][number]["pbrMetallicRoughness"]["baseColorFactor"]=[*color,1]
        head=next(row for row in doc["meshes"] if row["name"]=="Worker_Head")
        cap=next(row for row in head["primitives"] if row["material"]==0)
        row=doc["accessors"][cap["attributes"]["POSITION"]]
        view=doc["bufferViews"][row["bufferView"]]
        start=view.get("byteOffset",0)+row.get("byteOffset",0)
        stride=view.get("byteStride",12)
        for i,(x,y,z) in enumerate(read(cap["attributes"]["POSITION"])):
            struct.pack_into("<3f",binary,start+i*stride,x*.92,max(y,-.00155),.01745+(z-.01745)*.55)
        if production:
            palette={0:[.52,.70,.72],1:[.66,.81,.83],2:[.70,.82,.82],
                     4:[.12,.20,.22],5:[.52,.66,.67],8:[.67,.85,.84],9:[.59,.74,.75],10:[.58,.73,.75]}
            for slot,color in palette.items():
                doc["materials"][slot]["pbrMetallicRoughness"]["baseColorFactor"]=[*color,1]
            # Cloth face covering, with its edge straps bound to the original head skin.
            template=next(prim for prim in head["primitives"] if prim["material"]==8)
            attributes=template["attributes"]
            node_index=next(i for i,n in enumerate(nodes) if n.get("name")=="Head")
            head_node=next(n for n in nodes if n.get("name")=="Worker_Head")
            joint_index=doc["skins"][head_node["skin"]]["joints"].index(node_index)
            points=[
                (-.00069,-.00140,.01686), (0,-.00184,.01686), (.00069,-.00140,.01686),
                (-.00068,-.00144,.01586), (0,-.00190,.01592), (.00068,-.00144,.01586),
                (-.00087,-.00103,.01662), (.00087,-.00103,.01662),
            ]
            def packed(values,code,kind,component):
                binary.extend(bytes((-len(binary))%4))
                offset=len(binary)
                for row in values:
                    binary.extend(struct.pack("<"+code*len(row),*row))
                view=len(doc["bufferViews"])
                doc["bufferViews"].append({"buffer":0,"byteOffset":offset,"byteLength":len(binary)-offset})
                index=len(doc["accessors"])
                doc["accessors"].append({"bufferView":view,"componentType":component,"count":len(values),"type":kind})
                return index
            attributes.clear()
            count=len(points)
            attributes.update(POSITION=packed(points,"f","VEC3",5126),
                              NORMAL=packed([(0,-1,0)]*count,"f","VEC3",5126),
                              TEXCOORD_0=packed([(0,0),(0.5,0),(1,0),(0,1),(.5,1),(1,1),(0,0),(1,0)],"f","VEC2",5126),
                              JOINTS_0=packed([(joint_index,0,0,0)]*count,"H","VEC4",5123),
                              WEIGHTS_0=packed([(1,0,0,0)]*count,"f","VEC4",5126))
            triangles=(0,3,1,1,3,4,1,4,2,2,4,5,0,6,3,2,5,7)
            template["indices"]=packed([(i,) for i in triangles],"H","SCALAR",5123)
            doc["materials"][8]["name"]="Cleanroom_FaceCover"
            doc["materials"][8]["doubleSided"]=True
            # Gloves use the hand primitive with the original fingers and weights.
            glove=next(prim for prim in doc["meshes"][0]["primitives"] if prim["material"]==3)
            gloves=dict(doc["materials"][8],name="Cleanroom_Gloves",doubleSided=False)
            glove["material"]=len(doc["materials"])
            doc["materials"].append(gloves)

    shades=[]
    for i,material in enumerate(doc["materials"]):
        spec=material["pbrMetallicRoughness"]
        color=spec.get("baseColorFactor",[1,1,1,1])[:3]
        shader=cmds.shadingNode("standardSurface",asShader=True,name=f"RoleMaterial_{i+1:02}")
        cmds.setAttr(shader+".baseColor",*color,type="double3")
        cmds.setAttr(shader+".specularRoughness",max(.52,spec.get("roughnessFactor",.52)))
        sg=cmds.sets(renderable=True,noSurfaceShader=True,empty=True,name=shader+"SG")
        cmds.connectAttr(shader+".outColor",sg+".surfaceShader")
        if "baseColorTexture" in spec:
            image=doc["images"][doc["textures"][spec["baseColorTexture"]["index"]]["source"]]
            image_view=doc["bufferViews"][image["bufferView"]]
            pos=image_view.get("byteOffset",0)
            ext={"image/png":".png","image/jpeg":".jpg"}[image["mimeType"]]
            texture_name=asset+"_albedo"+ext
            texture_folder=ROOT/"02_三维模型/05_材质与纹理/Maya整改"
            assert texture_folder.resolve().is_relative_to(ROOT)
            (texture_folder/texture_name).write_bytes(binary[pos:pos+image_view["byteLength"]])
            texture=cmds.shadingNode("file",asTexture=True,name=asset+"Albedo")
            cmds.setAttr(texture+".fileTextureName","05_材质与纹理/Maya整改/"+texture_name,type="string")
            cmds.connectAttr(texture+".outColor",shader+".baseColor")
        shades.append(sg)

    meshes=[]
    for i,node in enumerate(nodes):
        if "mesh" not in node:
            continue
        skin=doc["skins"][node["skin"]]
        joints=[native[j] for j in skin["joints"]]
        for p,primitive in enumerate(doc["meshes"][node["mesh"]]["primitives"],1):
            a=primitive["attributes"]
            verts=[om.MPoint(x*100,y*100,z*100) for x,y,z in read(a["POSITION"])]
            faces=[row[0] for row in read(primitive["indices"])]
            assert len(faces)%3==0
            transform=cmds.createNode("transform",name=f"surface_{p}",parent=native[i])
            fn=om.MFnMesh()
            shape=fn.create(verts,[3]*(len(faces)//3),faces,parent=dag(transform).node())
            path=om.MDagPath.getAPathTo(shape)
            name=path.fullPathName()
            if "NORMAL" in a:
                fn.setVertexNormals([om.MVector(*v) for v in read(a["NORMAL"])],list(range(len(verts))))
            if "TEXCOORD_0" in a:
                uv=read(a["TEXCOORD_0"])
                fn.setUVs([v[0] for v in uv],[1-v[1] for v in uv])
                fn.assignUVs([3]*(len(faces)//3),faces)
            if "COLOR_0" in a:
                colors=[om.MColor((*v[:3],1)) for v in read(a["COLOR_0"])]
                fn.setVertexColors(colors,list(range(len(colors))))
            cmds.sets(name,edit=True,forceElement=shades[primitive.get("material",0)])
            cluster=cmds.skinCluster(joints,name,toSelectedBones=True,normalizeWeights=1)[0]
            sel=om.MSelectionList();sel.add(cluster)
            sk=oma.MFnSkinCluster(sel.getDependNode(0))
            influence_ids={v.fullPathName():k for k,v in enumerate(sk.influenceObjects())}
            ordered=[influence_ids[j] for j in joints]
            component=om.MFnSingleIndexedComponent()
            vertices=component.create(om.MFn.kMeshVertComponent)
            component.addElements(list(range(len(verts))))
            weights=[]
            for indices,values in zip(read(a["JOINTS_0"]),read(a["WEIGHTS_0"])):
                row=[0.0]*len(joints)
                for slot,value in zip(indices,values):
                    row[ordered[slot]]+=value
                weights.extend(row)
            sk.setWeights(path,vertices,om.MIntArray(range(len(joints))),om.MDoubleArray(weights),True)
            meshes.append(name)

    def append_accessor(values, kind):
        while len(binary)%4:binary.append(0)
        start=len(binary)
        for row in values:
            binary.extend(struct.pack("<"+"f"*len(row),*row))
        view=len(doc["bufferViews"])
        doc["bufferViews"].append({"buffer":0,"byteOffset":start,"byteLength":len(binary)-start})
        a={"bufferView":view,"componentType":5126,"count":len(values),"type":kind}
        if kind=="SCALAR":
            a.update(min=[values[0][0]],max=[values[-1][0]])
        doc["accessors"].append(a)
        return len(doc["accessors"])-1

    # Rebase converted FBX meshes into common model-space bind coordinates.
    # The input GLBs carry wrapper rotations and scale which differ per skinned mesh.
    for skin in doc["skins"]:
        matrices=[]
        for index in skin["joints"]:
            values=cmds.xform(native[index],q=True,ws=True,matrix=True)
            values[12:15]=[value/100 for value in values[12:15]]
            matrices.append(tuple(om.MMatrix(values).inverse()))
        skin["inverseBindMatrices"]=append_accessor(matrices,"MAT4")
    used_meshes=set()
    for index,row in enumerate(nodes):
        if "mesh" not in row:continue
        assert row["mesh"] not in used_meshes
        used_meshes.add(row["mesh"])
        values=cmds.xform(native[index],q=True,ws=True,matrix=True)
        values[12:15]=[v/100 for v in values[12:15]]
        matrix=om.MMatrix(values)
        normal_matrix=matrix.inverse().transpose()
        for primitive in doc["meshes"][row["mesh"]]["primitives"]:
            attrs=primitive["attributes"]
            positions=[om.MPoint(*v)*matrix for v in read(attrs["POSITION"])]
            coords=[tuple(p)[:3] for p in positions]
            i=append_accessor(coords,"VEC3")
            doc["accessors"][i].update(min=[min(c[k] for c in coords) for k in range(3)],
                                       max=[max(c[k] for c in coords) for k in range(3)])
            attrs["POSITION"]=i
            if "NORMAL" in attrs:
                normals=[(om.MVector(*v)*normal_matrix).normal() for v in read(attrs["NORMAL"])]
                attrs["NORMAL"]=append_accessor([tuple(n)[:3] for n in normals],"VEC3")
        for prop in ("translation","rotation","scale"):
            row.pop(prop,None)

    desired = (
        {"Head":("Y",(0,4,0,-4,0)), "Chest":("X",(0,1.3,0,-1,0))}
        if not animals else
        {next(n["name"] for n in nodes if re.search(r"head",n.get("name",""),re.I)):("Y",(0,4,0,-4,0)),
         **{n["name"]:("Y",(0,3,0,-3,0)) for n in nodes if n.get("name","").lower()=="tail_1"}})
    frames=(1,13,25,37,49)
    if not animals:
        for side in ("L","R"):
            index=next(j for j in bones if nodes[j].get("name")=="UpperArm."+side)
            child=next(j for j in nodes[index]["children"] if nodes[j].get("name")=="LowerArm."+side)
            joint=native[index]
            original=om.MQuaternion(*nodes[index].get("rotation",[0,0,0,1]))
            initial=om.MVector(*cmds.getAttr(native[child]+".translate")[0])
            world=om.MMatrix(cmds.xform(joint,q=True,ws=True,matrix=True))
            shoulder=om.MPoint(*cmds.xform(joint,q=True,ws=True,translation=True))
            side_direction=1 if shoulder.x>0 else -1
            target=om.MVector(.13*side_direction,-1,.12)
            adjustment=initial.rotateTo(target*world.inverse())
            lowered=adjustment*original
            euler=lowered.asEulerRotation()
            cmds.setAttr(joint+".rotate",*(math.degrees(v) for v in (euler.x,euler.y,euler.z)))
            nodes[index]["rotation"]=[lowered.x,lowered.y,lowered.z,lowered.w]
    clock=append_accessor([((frame-1)/24,) for frame in frames],"SCALAR")
    channels=[]
    samplers=[]
    for index in bones:
        name=nodes[index].get("name")
        if name not in desired:
            continue
        axis,offsets=desired[name]
        joint=native[index]
        channel="rotate"+axis
        rest=cmds.getAttr(joint+"."+channel)
        for frame,offset in zip(frames,offsets):
            cmds.setKeyframe(joint,attribute=channel,time=frame,value=rest+offset)
        cmds.keyTangent(joint,attribute=channel,itt="linear",ott="linear")
        values=[]
        for frame in frames:
            angles=cmds.getAttr(joint+".rotate",time=frame)[0]
            q=om.MEulerRotation(*(math.radians(x) for x in angles)).asQuaternion()
            values.append((q.x,q.y,q.z,q.w))
        channels.append({"sampler":len(samplers),"target":{"node":index,"path":"rotation"}})
        samplers.append({"input":clock,"output":append_accessor(values,"VEC4"),"interpolation":"LINEAR"})
    assert channels,asset
    doc["animations"]=[{"name":"ReceptionIdle" if asset=="receptionist" else "QuietIdle","channels":channels,"samplers":samplers}]
    last_frame=49
    if production:
        def bone(name):
            return next(index for index in bones if nodes[index].get("name")==name)

        def world_rotation(name, axis, angle):
            index=bone(name)
            joint=native[index]
            parent=cmds.listRelatives(joint,parent=True,fullPath=True)[0]
            matrix=om.MMatrix(cmds.xform(parent,query=True,worldSpace=True,matrix=True))
            local=(om.MVector(*axis)*matrix.inverse()).normal()
            rest=om.MQuaternion(*nodes[index].get("rotation",(0,0,0,1)))
            return index, rest*om.MQuaternion(math.radians(angle),local)

        def author_motion(label, poses):
            nonlocal last_frame
            steps=(0,9,18,27,36)
            start=last_frame+12
            t=append_accessor([(frame/24,) for frame in steps],"SCALAR")
            channels, samplers=[], []
            cmds.currentTime(1)
            for name, axis, offsets in poses:
                values=[]
                for frame,offset in zip(steps,offsets):
                    index,q=world_rotation(name,axis,offset)
                    e=q.asEulerRotation()
                    if values and sum(a*b for a,b in zip(values[-1],(q.x,q.y,q.z,q.w)))<0:
                        values.append((-q.x,-q.y,-q.z,-q.w))
                    else:
                        values.append((q.x,q.y,q.z,q.w))
                    for channel,angle in zip(("rotateX","rotateY","rotateZ"),e):
                        cmds.setKeyframe(native[index],attribute=channel,time=start+frame,value=math.degrees(angle))
                cmds.keyTangent(native[index],attribute=("rotateX","rotateY","rotateZ"),itt="linear",ott="linear")
                channels.append({"sampler":len(samplers),"target":{"node":index,"path":"rotation"}})
                samplers.append({"input":t,"output":append_accessor(values,"VEC4"),"interpolation":"LINEAR"})
            doc["animations"].append({"name":label,"channels":channels,"samplers":samplers})
            cmds.playbackOptions(animationEndTime=start+steps[-1])
            last_frame=start+steps[-1]

        pitch=(1,0,0)
        yaw=(0,1,0)
        forward=(0,-23,0,23,0)
        backward=(0,23,0,-23,0)
        author_motion("Walk",[(limb+"."+side,pitch, pattern)
                     for side,step,counter in (("L",forward,backward),("R",backward,forward))
                     for limb,pattern in (("UpperLeg",step),("LowerLeg",(4,18,4,1,4) if side=="L" else (4,1,4,18,4)),
                                          ("UpperArm",tuple(value*.45 for value in counter)))])
        author_motion("Turn",[("Chest",yaw,(0,8,14,5,0)),("Head",yaw,(0,13,21,10,0))])
        author_motion("Inspect",[("Chest",pitch,(0,7,13,10,0)),("Head",pitch,(0,10,22,18,0))])
        author_motion("Operate",[("UpperArm.R",pitch,(0,-35,-63,-53,0)),("LowerArm.R",pitch,(0,-26,-40,-32,0)),
                                 ("Head",pitch,(0,4,16,9,0))])
        author_motion("Carry",[("UpperArm."+side,pitch,(-26,-26,-26,-26,-26)) for side in ("L","R")]+
                              [("LowerArm."+side,pitch,(-62,-63,-62,-63,-62)) for side in ("L","R")])
        author_motion("Load",[("Chest",pitch,(0,11,22,15,0))]+
                             [("UpperArm."+side,pitch,(-25,-41,-66,-36,-25)) for side in ("L","R")])
        author_motion("Record",[("UpperArm.L",pitch,(-19,-30,-34,-30,-19)),
                               ("LowerArm.L",pitch,(-38,-58,-62,-58,-38)),
                               ("UpperArm.R",pitch,(0,-32,-34,-32,0)),("Head",pitch,(0,15,21,15,0))])
        author_motion("Push",[("Chest",pitch,(5,7,5,7,5)),
                             ("UpperArm.L",pitch,(-54,-55,-54,-55,-54)),
                             ("UpperArm.R",pitch,(-54,-56,-54,-56,-54)),
                             ("UpperLeg.L",pitch,forward),("UpperLeg.R",pitch,backward)])
    doc["buffers"][0]["byteLength"]=len(binary)
    head=json.dumps(doc,ensure_ascii=False,separators=(",",":")).encode()
    head+=b" "*((-len(head))%4)
    glb=STAGE/(asset+"-runtime.glb")
    glb.write_bytes(struct.pack("<4sII",b"glTF",2,28+len(head)+len(binary))+
        struct.pack("<I4s",len(head),b"JSON")+head+struct.pack("<I4s",len(binary),b"BIN\0")+binary)
    cmds.playbackOptions(minTime=1,maxTime=last_frame)
    cmds.currentTime(1)
    bbox=cmds.exactWorldBoundingBox(meshes)
    assert 10 < bbox[4]-bbox[1] < 350, (asset,bbox)
    stem="制药洁净服工作人员" if production else asset
    ma=STAGE/(stem+".ma")
    fbx=STAGE/(stem+".fbx")
    cmds.file(rename=ma.as_posix())
    cmds.file(save=True,type="mayaAscii",force=True)
    cmds.select(source,replace=True)
    mel.eval("FBXResetExport")
    mel.eval("FBXExportBakeComplexAnimation -v true")
    mel.eval("FBXExportBakeComplexStart -v 1")
    mel.eval("FBXExportBakeComplexEnd -v "+str(last_frame))
    mel.eval('FBXExport -f "'+fbx.as_posix()+'" -s')
    cmds.file(ma.as_posix(),open=True,force=True,executeScriptNodes=False)
    curves=len(cmds.ls(type="animCurve") or [])
    assert curves>=len(channels) and len(cmds.ls(type="skinCluster"))==len(meshes)
    cmds.file(new=True,force=True)
    cmds.file(fbx.as_posix(),i=True,type="FBX",executeScriptNodes=False)
    assert len(cmds.ls(type="skinCluster"))==len(meshes) and cmds.ls(type="animCurve")
    if production:
        destination=ROOT/"02_三维模型/药物制剂生产技术"
        rollback=ROOT/"07_测试验收/归档回滚/第三批动态生产续做前"
        for file, extension in ((ma,".ma"),(fbx,".fbx"),(glb,".glb")):
            target=destination/(stem+extension)
            if target.exists() and not (rollback/target.name).exists():
                shutil.copy2(target,rollback/target.name)
            if file==glb:
                target.write_bytes(file.read_bytes())
            else:
                shutil.copy2(file,target)
    return {"meshes":len(meshes),"joints":len(bones),"skins":len(meshes),"curves":curves,
            "frames":[1,last_frame],"bounds_cm":bbox,"glb_animations":len(doc["animations"])}

results={}
if "--pharma" in sys.argv:
    # Keep all previous character fixtures and reports intact.
    STAGE=WORK/"pharma-characters"
    STAGE.mkdir(exist_ok=True)
    original=ROOT/"07_测试验收/.work/phase8/住院导航/care-worker.glb"
    shutil.copy2(original,STAGE/"care-worker.glb")
    results["制药洁净服工作人员"]=actor("care-worker","制药洁净服工作人员",production=True)
    (STAGE/"pharma-worker-report.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")
    print(results,flush=True)
    maya.standalone.uninitialize()
    sys.exit(0)
for name,label in (("receptionist","前台接待员"),("care-worker","护理工作人员"),("canine-companion","候诊犬外观样件"),
                   ("animal_cat","猫外观观察样件"),("animal_owl","鸟类外观观察样件")):
    if (STAGE/(name+".glb")).is_file():
        results[name]=actor(name,label)
        print(name,results[name],flush=True)
        (STAGE/"角色母件复核.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")
maya.standalone.uninitialize()
