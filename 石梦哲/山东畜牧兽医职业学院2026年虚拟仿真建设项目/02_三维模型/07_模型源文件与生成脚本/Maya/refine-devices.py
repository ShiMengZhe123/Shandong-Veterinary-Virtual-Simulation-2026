"""Edit actual teaching device geometry in Maya and export all device masters."""
import hashlib
from collections import defaultdict
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import struct
import sys

import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds, mel
from maya.api import OpenMaya as om

ROOT=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
WORK=Path(os.environ["HOSPITAL_MAYA_WORK"]).resolve()
EVIDENCE=Path(os.environ["HOSPITAL_MAYA_EVIDENCE"]).resolve()
MODELS=ROOT/"02_三维模型"
SOURCE=MODELS/"03_医疗设备"
OUT=SOURCE/"Maya整改"
MAPS=MODELS/"05_材质与纹理/Maya整改"
APP=ROOT/"01_软件系统/宠物医院漫游虚拟仿真"
WEB=APP/"web/assets/maya"
for path in (OUT,MAPS,WEB):
    assert path.resolve().is_relative_to(ROOT)
    path.mkdir(parents=True,exist_ok=True)
manifest=json.loads((APP/"web/asset_manifest.json").read_bytes())
spec=importlib.util.spec_from_file_location("maya_gltf",Path(__file__).with_name("maya-gltf.py"))
writer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)
cmds.workspace((WORK/"workspace").as_posix(),openWorkspace=True)
cmds.loadPlugin("fbxmaya",quiet=True)
mel.eval('FBXResetExport')
mel.eval('FBXExportInputConnections -v true')
mel.eval('FBXExportSmoothMesh -v false')

def mark(shape, mat, data):
    for key,value in (("hospitalFinish",mat),("hospitalData",json.dumps(data,ensure_ascii=False))):
        cmds.addAttr(shape,longName=key,dataType="string")
        cmds.setAttr(shape+"."+key,value,type="string")

def safe_name(value):
    result=re.sub(r"[^A-Za-z0-9_]+","_",value)
    return result if result and not result[0].isdigit() and result not in ("top","front","side","persp") else "part_"+result

def mat_setup(name, rgb, rough, metal, alpha=1, glow=None, tex=None, normal=None, rough_map=None):
    shader=cmds.shadingNode("standardSurface",asShader=True,name=safe_name(name))
    cmds.setAttr(shader+".baseColor",*rgb,type="double3")
    cmds.setAttr(shader+".specularRoughness",rough)
    cmds.setAttr(shader+".metalness",metal)
    if alpha<1:cmds.setAttr(shader+".opacity",alpha,alpha,alpha,type="double3")
    if glow:
        cmds.setAttr(shader+".emission",1)
        cmds.setAttr(shader+".emissionColor",*glow,type="double3")
    sg=cmds.sets(renderable=True,noSurfaceShader=True,empty=True,name=shader+"SG")
    cmds.connectAttr(shader+".outColor",sg+".surfaceShader",force=True)
    def image(path,label,raw=False):
        node=cmds.shadingNode("file",asTexture=True,name=shader+label)
        cmds.setAttr(node+".fileTextureName",path.as_posix(),type="string")
        if raw:cmds.setAttr(node+".colorSpace","Raw",type="string")
        return node
    if tex:
        node=image(tex,"BaseColor")
        multiply=cmds.shadingNode("multiplyDivide",asUtility=True,name=shader+"Tint")
        cmds.setAttr(multiply+".input2",*rgb,type="double3")
        cmds.connectAttr(node+".outColor",multiply+".input1",force=True)
        cmds.connectAttr(multiply+".output",shader+".baseColor",force=True)
    if normal:
        node=image(normal,"NormalMap",True)
        bump=cmds.shadingNode("bump2d",asUtility=True,name=shader+"Normal")
        cmds.setAttr(bump+".bumpInterp",1)
        cmds.setAttr(bump+".bumpDepth",.38)
        cmds.connectAttr(node+".outAlpha",bump+".bumpValue",force=True)
        cmds.connectAttr(bump+".outNormal",shader+".normalCamera",force=True)
    if rough_map:
        node=image(rough_map,"MetalRough",True)
        for channel,factor,key in (("G",rough,"specularRoughness"),("B",metal,"metalness")):
            scale=cmds.shadingNode("multDoubleLinear",asUtility=True,name=shader+key)
            cmds.setAttr(scale+".input2",factor)
            cmds.connectAttr(node+".outColor"+channel,scale+".input1",force=True)
            cmds.connectAttr(scale+".output",shader+"."+key,force=True)
    return {"name":name,"linear":rgb,"rough":rough,"metal":metal,"alpha":alpha,"sg":sg,
            "emission":glow,"base_map":tex,"normal_map":normal,"rough_map":rough_map}

class GLB:
    def __init__(self,path):
        raw=path.read_bytes()
        magic,ver,size,header=struct.unpack_from("<4sIII",raw)
        assert (magic,ver,size)==(b"glTF",2,len(raw)),path
        self.data=json.loads(raw[20:20+header])
        self.buf=raw[28+header:]
        self.materials={}
        self.meshes=[]
        self.transforms={}
    def values(self,id):
        spec=self.data["accessors"][id]
        view=self.data["bufferViews"][spec["bufferView"]]
        tp=spec["componentType"]
        sizes={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}
        unpack=struct.Struct("<"+{5120:"b",5121:"B",5122:"h",5123:"H",5125:"I",5126:"f"}[tp]*sizes[spec["type"]])
        stride=view.get("byteStride",unpack.size)
        offset=view.get("byteOffset",0)+spec.get("byteOffset",0)
        vals=[unpack.unpack_from(self.buf,offset+i*stride) for i in range(spec["count"])]
        if spec.get("normalized"):
            maximum={5120:127,5121:255,5122:32767,5123:65535}[tp]
            vals=[tuple(max(-1,v/maximum) for v in row) for row in vals]
        return vals
    def image(self,index):
        if not index:return None
        source=self.data["textures"][index["index"]]["source"]
        img=self.data["images"][source]
        bv=self.data["bufferViews"][img["bufferView"]]
        offset=bv.get("byteOffset",0)
        bytes=self.buf[offset:offset+bv["byteLength"]]
        ext=".png" if img["mimeType"]=="image/png" else ".jpg"
        path=MAPS/(hashlib.sha256(bytes).hexdigest()[:18]+ext)
        if not path.exists():path.write_bytes(bytes)
        return path
    def material(self,num):
        key=f"Material_{num}"
        if key in self.materials:return key
        mat=self.data.get("materials",[{}])[num] if num is not None else {}
        pbr=mat.get("pbrMetallicRoughness",{})
        r,g,b,a=pbr.get("baseColorFactor",[.5,.5,.5,1])
        name=mat.get("name",key)
        rough=pbr.get("roughnessFactor",.72)
        metal=pbr.get("metallicFactor",0)
        text=name.lower()
        if any(word in text for word in ("steel","铝","金属")):
            metal=max(metal,.51)
            rough=max(.34,min(rough,.5))
        elif any(word in text for word in ("rubber","grip","橡胶","密封")):
            metal=min(metal,.09)
            rough=max(rough,.76)
        elif any(word in text for word in ("enamel","white","shell","外壳")):
            rough=max(.36,min(.74,rough))
        tex=self.image(pbr.get("baseColorTexture"))
        normal=self.image(mat.get("normalTexture"))
        rough_map=self.image(pbr.get("metallicRoughnessTexture"))
        if metal>.45 and (MAPS/"brushed_base.png").is_file():
            tex=tex or MAPS/"brushed_base.png"
            normal=normal or MAPS/"brushed_normal.png"
            rough_map=rough_map or MAPS/"brushed_metal_rough.png"
        self.materials[key]=mat_setup(name,[r,g,b],rough,metal,a,mat.get("emissiveFactor"),tex,normal,rough_map)
        return key
    def primitive(self, p, transform, name, extras):
        assert p.get("mode",4)==4
        attrs=p["attributes"]
        points=self.values(attrs["POSITION"])
        vertex_ids=[i[0] for i in self.values(p["indices"])] if "indices" in p else list(range(len(points)))
        clean=[]
        for index in range(0,len(vertex_ids),3):
            face=vertex_ids[index:index+3]
            if len(set(face))!=3:continue
            one,two,three=(om.MPoint(*points[n]) for n in face)
            if ((two-one)^(three-one)).length()<=1e-12:continue
            clean.extend(face)
        # Keep source shading/UV seams, but split disconnected polygon fans sharing
        # a point and separate any edge used by more than two faces.
        edge_faces=defaultdict(list)
        vertex_faces=defaultdict(list)
        for face in range(len(clean)//3):
            ids=clean[3*face:3*face+3]
            for i,v in enumerate(ids):
                vertex_faces[v].append(face)
                edge_faces[tuple(sorted((v,ids[(i+1)%3])))].append(face)
        neighbors=defaultdict(set)
        bad_edges=set()
        for (left,right),faces in edge_faces.items():
            if len(faces)==2:
                fa,fb=faces
                for v in (left,right):
                    neighbors[v,fa].add(fb)
                    neighbors[v,fb].add(fa)
            elif len(faces)>2:
                for face in faces:
                    bad_edges.update(((left,face),(right,face)))
        used=[]
        mapping={}
        for v,faces in vertex_faces.items():
            pending=set(faces)
            while pending:
                start=pending.pop()
                queue=[start]
                index=len(used)
                used.append(v)
                while queue:
                    face=queue.pop()
                    mapping[v,face]=index
                    if (v,face) in bad_edges:
                        continue
                    connected={n for n in neighbors[v,face]&pending if (v,n) not in bad_edges}
                    pending.difference_update(connected)
                    queue.extend(connected)
        vectors=[om.MPoint(*(x*100 for x in points[index])) for index in used]
        connect=[mapping[v,i//3] for i,v in enumerate(clean)]
        counts=[3]*(len(connect)//3)
        dag=om.MSelectionList();dag.add(transform)
        fn=om.MFnMesh();fn.create(vectors,counts,connect,parent=dag.getDependNode(0))
        shape=fn.fullPathName()
        if "NORMAL" in attrs:
            normals=self.values(attrs["NORMAL"])
            fn.setFaceVertexNormals([om.MVector(*normals[index]) for index in clean],
                [i//3 for i in range(len(clean))],connect,om.MSpace.kObject)
        if "TEXCOORD_0" in attrs:
            uv=self.values(attrs["TEXCOORD_0"])
            fn.createUVSetWithName("map1") if fn.numUVSets==0 else None
            fn.setUVs([uv[index][0] for index in used],[1-uv[index][1] for index in used])
            fn.assignUVs(counts,connect)
        else:
            # The scale source omits UVs on a few tiny CC0 shell pieces.
            uv=[(p.x*.01,p.z*.01) for p in vectors]
            fn.setUVs([q[0] for q in uv],[q[1] for q in uv])
            fn.assignUVs(counts,connect)
        mat=self.material(p.get("material"))
        cmds.sets(shape,e=True,forceElement=self.materials[mat]["sg"])
        mark(shape,mat,{**extras,"exportName":name})
        self.meshes.append(shape)
    def node(self,index,parent):
        n=self.data["nodes"][index]
        name=n.get("name") or f"Node_{index}"
        tr=cmds.createNode("transform",name=safe_name(name),parent=parent)
        tr=parent+"|"+tr.split("|")[-1]
        assert cmds.objExists(tr),tr
        m=om.MTransformationMatrix()
        if n.get("matrix"):
            matrix=n["matrix"].copy();matrix[12:15]=[100*v for v in matrix[12:15]]
            m=om.MTransformationMatrix(om.MMatrix(matrix))
        else:
            m.setTranslation(om.MVector(*(100*v for v in n.get("translation",[0,0,0]))),om.MSpace.kTransform)
            m.setRotation(om.MQuaternion(*n.get("rotation",[0,0,0,1])))
            m.setScale(n.get("scale",[1,1,1]),om.MSpace.kTransform)
        cmds.xform(tr,matrix=list(m.asMatrix()),objectSpace=True)
        self.transforms[name]=tr
        if "mesh" in n:
            items=self.data["meshes"][n["mesh"]]["primitives"]
            for j,p in enumerate(items):
                if j==0:
                    obj=tr
                else:
                    obj=cmds.group(empty=True,name=safe_name(name)+f"_surface_{j}",parent=tr)
                self.primitive(p,obj,name if j==0 else name+f"_surface_{j}",n.get("extras",{}))
        for child in n.get("children",[]):self.node(child,tr)
    def read(self,root):
        for node in self.data["scenes"][self.data["scene"]]["nodes"]:self.node(node,root)
    def accent(self,name,rgb,rough,metal=0):
        self.materials[name]=mat_setup(name,rgb,rough,metal)

def milled(model,name,parent,dimensions,pos,material,part,edge=.35,angle=0,display_name=None):
    group=cmds.polyCube(name=name,w=dimensions[0],h=dimensions[1],d=dimensions[2],ch=False)[0]
    cmds.polyBevel3(group+".e[*]",offset=edge,offsetAsFraction=False,segments=3,ch=False)
    cmds.polySoftEdge(group,angle=32,ch=False)
    group=cmds.parent(group,parent)[0]
    cmds.xform(group,worldSpace=True,t=pos)
    if angle:cmds.xform(group,worldSpace=True,ro=(0,angle,0))
    shape=cmds.listRelatives(group,shapes=True,fullPath=True)[0]
    cmds.sets(shape,e=True,forceElement=model.materials[material]["sg"])
    metadata={"exportName":name}
    if part is not None:metadata["part"]=part
    if display_name:
        metadata["displayName"]=display_name
        cmds.addAttr(group,longName="displayName",dataType="string")
        cmds.setAttr(group+".displayName",display_name,type="string")
    mark(shape,material,metadata)
    model.meshes.append(shape)

def smooth(model,key,names,angle):
    for name in names:
        tr=model.transforms.get(name)
        if tr and cmds.listRelatives(tr,shapes=True):
            cmds.polyNormalPerVertex(tr,unFreezeNormal=True)
            cmds.polySoftEdge(tr,angle=angle,ch=False)

def resurface_gantry(model,asset):
    tr=model.transforms["gantry"]
    old=cmds.listRelatives(tr,shapes=True,fullPath=True)[0]
    finish=cmds.getAttr(old+".hospitalFinish")
    extras=json.loads(cmds.getAttr(old+".hospitalData"))
    model.meshes.remove(old)
    cmds.delete(old)
    # Analytic torus based on the existing concept envelope, without changing bore or travel.
    major=72.27 if asset=="A32" else 64.97
    minor=25.245 if asset=="A32" else 22.695
    height=119 if asset=="A32" else 109
    depth=59 if asset=="A32" else 31.5
    around,profile=80,40
    points=[];uv=[];counts=[];indices=[]
    for u in range(around):
        a=math.tau*u/around
        for v in range(profile):
            b=math.tau*v/profile
            radius=major+minor*math.cos(b)
            profile_depth = math.sin(b)
            if asset == "A31":
                # Broaden the service faces while retaining the bore radius and outer envelope.
                profile_depth = math.copysign(abs(profile_depth) ** .65, profile_depth)
            points.append(om.MPoint(radius*math.cos(a),height+radius*math.sin(a),depth*profile_depth))
    def vertex(u,v):return (u%around)*profile+v%profile
    for u in range(around):
        for v in range(profile):
            polygon=((u,v),(u+1,v),(u+1,v+1),(u,v+1))
            counts.append(4)
            indices.extend(vertex(i,j) for i,j in polygon)
            uv.extend((i/around,j/profile) for i,j in polygon)
    dag=om.MSelectionList();dag.add(tr)
    mesh=om.MFnMesh();mesh.create(points,counts,indices,parent=dag.getDependNode(0))
    shape=mesh.fullPathName()
    mesh.setUVs([p[0] for p in uv],[p[1] for p in uv])
    mesh.assignUVs(counts,list(range(len(uv))))
    cmds.polySoftEdge(tr,angle=180,ch=False)
    shape=cmds.listRelatives(tr,s=True,f=True)[0]
    cmds.sets(shape,e=True,forceElement=model.materials[finish]["sg"])
    mark(shape,finish,extras)
    model.meshes.append(shape)

def face_overlay(model,parent_name,label,part,mat,spec):
    node=model.transforms.get(parent_name)
    if not node:return
    lo_x,lo_y,lo_z,hi_x,hi_y,hi_z=cmds.exactWorldBoundingBox(node)
    w,h,d=hi_x-lo_x,hi_y-lo_y,hi_z-lo_z
    if min(w,h,d)<1.7:return
    style,ratio_w,ratio_h=spec
    x,y,z=(lo_x+hi_x)/2,(lo_y+hi_y)/2,lo_z
    if style=="rear":
        panel_w,panel_h=w*ratio_w,h*ratio_h
        milled(model,label,node,(panel_w,panel_h,1.0),(x,y,z-.36),mat,part,.22)
    if style=="underside":
        panel_w,panel_d=w*ratio_w,d*ratio_h
        milled(model,label,node,(panel_w,1.2,panel_d),(x,lo_y+.25,(lo_z+hi_z)/2),mat,part,.22)

def service_details(asset):
    """External finish details in centimetres, with existing part IDs intact."""
    return {
        "A05":[("frame","directory_edge_retainer",(53,1.2,1),(0,14.7,1.1),"导视框上沿压条")],
        "A06":[("scale_body","scale_cable_retain",(5,2,2.2),(-29,5,-15),"秤座理线卡扣")],
        "A07":[("box","aid_case_hinge",(8,2.5,1.6),(5,18,-7.5),"急救箱后合页")],
        "A08":[("grip","water_bowl_grip_tab",(3,1.2,1.9),(0,1,13.6),"饮水盆防滑圈抓握凸耳")],
        "A09":[("bag-dispenser-shell","bag_case_join",(4,1.2,0.75),(0,4.2,-4),"拾便盒接缝卡扣")],
        "A10":[("wipes","wipe_case_rear_clip",(5,0.9,0.75),(11.8,3.2,-4.1),"湿巾盒背部卡扣")],
        "A11":[("hinge","clinical_bin_hinge_cap",(6,1.7,1.25),(0,35.8,-14.2),"医疗废物桶合页后盖")],
        "A12":[("pedal","waste_pedal_rib",(7,0.5,0.7),(0,2.52,15.8),"生活垃圾桶踏板防滑筋")],
        "A13":[("column","exam_column_joint_cover",(15,7,1.3),(0,30,-22),"诊断台立柱接合盖")],
        "A14":[("hinge","opener_hinge_cap",(1.2,0.4,1.2),(0,3.64,0),"开口器轴盖")],
        "A15":[("diaphragm","stethoscope_head_join",(1.3,0.58,1.3),(8.7,1.62,-0.35),"听诊膜头接合件")],
        "A16":[("body","thermometer_end_joint",(1.8,0.8,0.46),(0,0.94,6.34),"体温计尾盖接边")],
        "A17":[("tray","needle_tray_reinforcement",(17,1,0.55),(0,1.7,-9.91),"针具盘外沿加强条")],
        "A18":[("column","therapy_column_joint_cover",(16,7,1.1),(0,36,-22.8),"治疗台立柱检修盖")],
        "A37":[("body","clipper_cord_joint",(2,1.1,1.2),(0,1.7,8.59),"电推剪尾部接合件")],
        "A38":[("pin","scissors_pivot_cap",(0.69,0.28,0.68),(-3,1.58,2.7),"美容剪转轴盖")],
        "A02":[("monitor_case","monitor_rear_cable_guide",(7,1.2,0.9),(0,21,-3.65),"显示器背部理线条")],
        "A03":[("body","printer_service_edge",(19,1.1,0.9),(0,6,-14.65),"打印机后部检修边")],
        "A04":[("queue_case","queue_case_trim",(29,0.9,0.65),(0,5,-1.65),"叫号屏背壳收边")],
        "A23":[("left","cabinet_shelf_stop",(1.3,2.2,20),(-47.2,56,5),"药架层板挡条")],
        "A24":[("splashback","worktop_splash_cap",(101,0.9,2.5),(0,102.5,-32),"配药台挡水封边")],
        "A25":[("chassis","centrifuge_mount_ring",(12,1.1,0.9),(0,4,-13.25),"离心机背壳接合条")],
        "A26":[("enclosure","hematology_service_cover",(16,6,1),(0,12,-23.6),"血常规仪器检修盖")],
        "A27":[("enclosure","urine_service_cover",(10,4,1),(0,8,-19.6),"尿液分析仪检修盖")],
        "A28":[("stand","microscope_arm_cover",(3.2,4,0.9),(0,15,-11.5),"显微镜弯臂后盖")],
        "A29":[("enclosure","chemistry_service_cover",(14,5,1),(0,12,-21.6),"血液生化仪检修盖")],
        "A33":[("monitor_case","endoscope_monitor_cable_guide",(8,1,0.9),(0,105,3.65),"内窥镜显示器线缆导槽")],
        "A34":[("splashback","ward_splash_cap",(114,0.9,2.6),(0,102.5,-32),"护理台挡水封边")],
        "A36":[("deck_frame","grooming_deck_edge",(23,1.25,1.1),(0,75,50.8),"美容台台架端部包边")],
        "A39":[("back_1","bath_splash_cap",(74,1.2,4.5),(0,110,-29),"洗护池挡水封边")],
        "A40":[("door","dryer_door_lower_edge",(31,1.4,0.95),(0,17,34.55),"烘干箱门下沿防护条")],
        "A41":[("door","sterilizer_door_lower_edge",(25,1.4,0.95),(0,18,28.05),"消毒柜门下沿防护条")],
        "A01":[("shell","desk_cable_grommet",(15,.8,5),(37,85.85,-17),"接待台走线孔盖")],
        "A19":[("plinth","plinth_seam_trim",(37,1.0,1.1),(0,4.1,-52.4),"固定底座收边")],
        "A20":[("swing_arm","arm_joinery_trim",(6,1.1,5.1),(24,31,3.32),"无影灯悬臂接缝压条")],
        "A21":[("column","service_cover_lip",(19,1.1,1.4),(0,66,-21.05),"麻醉机检修盖收边")],
        "A22":[("housing","rear_access_lip",(16,1.1,1.1),(0,113,-5.35),"监护仪后盖收边")],
        "A30":[("mast","mast_access_trim",(14,1.2,1.1),(-37,142,-13.45),"DR立柱检修口收边")],
        "A31":[("bed_base","bed_column_trim",(25,1.1,1.3),(0,53,172.2),"CT床座检修盖收边")],
        "A32":[("bed_base","bed_column_trim",(25,1.1,1.3),(0,59,172.2),"MRI床座检修盖收边")],
        "A35":[("housing","rear_access_lip",(13,1.1,1.1),(0,98,-5.35),"住院监测设备后盖收边")]
    }.get(asset, ())

def refine(asset,model,root):
    dark="ServicePolymer"
    steel="BrushedSteel"
    rubber="IsolationRubber"
    for name,rgb,rough,metal in ((dark,[.16,.19,.2],.66,.07),(steel,[.44,.49,.51],.34,.52),(rubber,[.08,.10,.105],.86,0)):
        model.accent(name,rgb,rough,metal)
    items=model.transforms
    overlays={
        "A01":("shell","recessed_joinery_kick_panel","台体",dark,("rear",.87,.19)),
        "A19":("plinth","plinth_access_panel","底座",dark,("rear",.58,.43)),
        "A20":("swing_arm","lamp_arm_bottom_rail","摆臂",steel,("underside",.63,.58)),
        "A21":("column","anesthesia_rear_service_panel","机身",dark,("rear",.62,.42)),
        "A22":("housing","surgery_monitor_backplate","机壳",dark,("rear",.67,.56)),
        "A30":("head","dr_access_plate","球管外壳",steel,("rear",.57,.44)),
        "A35":("housing","ward_monitor_backplate","机壳",dark,("rear",.67,.56)),
    }
    if asset in overlays:face_overlay(model,*overlays[asset])
    if asset in ("A31","A32"):
        resurface_gantry(model,asset)
        smooth(model,asset,["entrance","inner_trim","bed","bed_base"],41)
        body=items["gantry"]
        rear=-57 if asset=="A32" else -29
        # Pair of side service panels. Entire envelope stays well outside the aperture.
        for sign in (-1,1):
            x=(73 if asset=="A32" else 66)*sign
            milled(model,f"service_access_{sign+1}",body,(17,34,1.6),(x,108,rear),dark,"扫描孔机架",.45)
            milled(model,f"flush_service_latch_{sign+1}",body,(5,1.6,1.7),(x,96,rear-1),steel,"扫描孔机架",.25)
        slide=items["slide"]
        y=104 if asset=="A32" else 94
        for sign in (-1,1):
            milled(model,f"guide_stop_{sign+1}",slide,(2.1,2.7,5.3),(sign*17.2,y,168),rubber,"床体滑轨",.40)
    elif asset=="A30":
        smooth(model,asset,["head","collimator","table","mast","detector"],37)
        milled(model,"head_service_seam",items["head"],(29,.73,24),(34,151,0),rubber,"射线管头",.15)
        milled(model,"detector_inner_handle",items["detector"],(13,1.45,1.8),(26,82.4,19),steel,"探测板",.28)
    elif asset=="A19":
        smooth(model,asset,["top","top_frame","lift_base","lift_upper","plinth"],43)
        for sign in (-1,1):
            milled(model,f"topframe_end_guard_{sign+1}",items["top_frame"],(47,2.3,2.7),(0,71,sign*75.2),rubber,"台架",.42)
        milled(model,"column_rear_inspection_cover",items["lift_base"],(17,27,1.4),(0,32,-17.3),steel,"升降外柱",.4)
    elif asset=="A20":
        smooth(model,asset,["head","diffuser","handle","joint","drop"],46)
        milled(model,"lamp_arm_recessed_panel",items["swing_arm"],(21,1.4,4.2),(14,34,0),dark,"摆臂",.31)
    elif asset=="A21":
        smooth(model,asset,["column","reservoir","tank_top_0","tank_top_1","dashboard_case"],42)
        milled(model,"anesthesia_mount_enclosure",items["column"],(24,9,1.5),(0,62,-20.4),steel,"机身",.42)
    elif asset in ("A22","A35"):
        smooth(model,asset,["housing","fascia","shaft","shaft_joint"],40)
        y=113 if asset=="A22" else 99
        milled(model,"monitor_connector_recess",items["housing"],(8,2.4,1.9),(10,y,-3.4),dark,"机壳",.32)
    elif asset=="A05":
        milled(model,"directory_bottom_retainer",root,(80,1.6,2.8),(0,.1,.8),steel,"导视面板",.4)
    elif asset=="A09":
        milled(model,"dispenser_cover_hinge",root,(10,1.6,1.8),(0,7.7,-4.3),dark,"拾便袋卷",.35)
    elif asset=="A10":
        milled(model,"non_skid_wipe_case_foot",root,(10,.75,4.9),(12.7,.72,0),rubber,"湿巾盒",.22)
    elif asset in ("A13","A36"):
        smooth(model,asset,["base","deck","deck_frame","column"],43)
        for end in (-1,1):
            mat=steel if asset=="A13" else rubber
            milled(model,f"deck_end_cap_{end+1}",items["deck_frame"],(41,2.6,1.4),(0,77 if asset=="A13" else 75,end*(80 if asset=="A13" else 48)),mat,"台架",.3)
    elif asset=="A06":
        # Keep the four existing hit targets unchanged and refine their surface seams.
        milled(model,"scale_display_lip",items["scale_display"],(28,1.55,1.25),(-30,90,-3.35),steel,"显示屏",.28)
        milled(model,"scale_column",root,(5.4,83,5.8),(-29,52,-11),steel,"秤身",.71)
        milled(model,"scale_column_bracket",root,(13,8.5,9.4),(-29,10.4,-8.5),dark,"秤身",1.05)
    elif asset in ("A25","A26","A27","A28","A29"):
        smooth(model,asset,["hood","chassis","enclosure","base","visor"],39)
    elif asset in ("A34","A39","A40","A41"):
        smooth(model,asset,["worktop","basin","rim_0","rim_1","mullion","door_0","door_1"],39)
    details=service_details(asset)
    if details:
        model.accent("ServiceTrimSteel", [.33,.39,.42], .40, .48)
    for parent,key,dimensions,pos,label in details:
        node=items[parent]
        shape=cmds.listRelatives(node,shapes=True,fullPath=True,type="mesh")[0]
        part=json.loads(cmds.getAttr(shape+".hospitalData")).get("part")
        milled(model,asset+"_"+key,node,dimensions,pos,"ServiceTrimSteel",part,
               min(.22,min(dimensions)/5),display_name=label)

keys=[p.stem for p in SOURCE.glob("*.glb") if re.fullmatch(r"A\d{2}|anatomy-(canine|feline)-organs",p.stem)]
summary_path=EVIDENCE/"Maya设备资产验证.json"
requested=set(sys.argv[1:])
if requested:
    assert requested.issubset(keys)
    keys=[key for key in keys if key in requested]
summary=json.loads(summary_path.read_bytes()) if requested and summary_path.exists() else {}
for asset in sorted(keys):
    cmds.file(new=True,force=True)
    cmds.currentUnit(linear="cm")
    root="|"+cmds.group(empty=True,name=safe_name(asset)+"_Source")
    model=GLB(SOURCE/(asset+".glb"))
    model.read(root)
    previous=len(model.meshes)
    if asset=="A06":
        legacy=model.transforms.get("vet-scale-platform")
        if legacy:
            model.meshes=[mesh for mesh in model.meshes if not mesh.startswith(legacy+"|")]
            cmds.delete(legacy)
    if not asset.startswith("anatomy"):
        refine(asset,model,root)
    filename=OUT/(asset+".ma")
    cmds.file(rename=filename.as_posix())
    cmds.file(save=True,type="mayaAscii",force=True)
    fbx=OUT/(asset+".fbx")
    cmds.select(root,r=True)
    mel.eval('FBXExport -f "'+fbx.as_posix()+'" -s')
    deploy=asset.startswith("A")
    glb=(WEB if deploy else OUT)/(asset+".glb")
    expected=writer.export_glb(cmds,om,model.meshes,glb,model.materials,keep_mesh_hierarchy=True)
    original_bounds=cmds.exactWorldBoundingBox(root)
    input_nodes={cmds.listRelatives(x,parent=True)[0] for x in model.meshes}
    cmds.file(new=True,force=True)
    cmds.currentUnit(linear="cm")
    cmds.file(fbx.as_posix(),i=True,type="FBX",executeScriptNodes=False)
    shapes=cmds.ls(type="mesh",long=True)
    bounds=cmds.exactWorldBoundingBox(shapes)
    if len(shapes)!=expected["meshCount"]:
        names={cmds.listRelatives(x,parent=True)[0] for x in shapes}
        raise RuntimeError((asset,input_nodes-names,names-input_nodes))
    assert max(abs(a-b) for a,b in zip(original_bounds,bounds))<.015,(asset,original_bounds,bounds)
    if asset in ("A19","A31","A35"):
        required=manifest["device_operations"][asset].get("nodes",[])
        if asset=="A35":required=[manifest["device_operations"][asset]["screen"]]
        names={node.split("|")[-1] for node in cmds.ls(type="transform",long=True)}
        assert all(safe_name(node) in names for node in required),(asset,required,names)
    summary[asset]={"source":filename.relative_to(ROOT).as_posix(),"fbx":fbx.relative_to(ROOT).as_posix(),
                    "glb":glb.relative_to(ROOT).as_posix(),**expected,
                    "nativeMeshCountBeforeRefine":previous,"fbxReimport":{"meshCount":len(shapes),"boundsCm":bounds,
                    "meshesWithUV":sum(bool(cmds.polyEvaluate(shape,uvcoord=True)) for shape in shapes),
                    "meshCountMatches":len(shapes)==expected["meshCount"]},
                    "runtimeReplacement":deploy}
    (EVIDENCE/"Maya设备资产验证.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf8")
    print(asset,previous,expected["meshCount"],len(shapes),deploy,flush=True)
print("Maya native FBX reimports:",len(summary))
maya.standalone.uninitialize()
