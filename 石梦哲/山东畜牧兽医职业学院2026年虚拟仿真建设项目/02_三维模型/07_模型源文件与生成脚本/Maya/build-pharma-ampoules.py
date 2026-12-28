"""Build the editable ampoule preparation teaching station and its GLB exchange."""
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil

import maya.standalone
maya.standalone.initialize()
from maya import cmds, mel
from maya.api import OpenMaya as om

ROOT=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
WORK=Path(os.environ["HOSPITAL_MAYA_WORK"]).resolve()/"pharma-ampoules"
DEST=ROOT/"02_三维模型/药物制剂生产技术"
for path in (WORK,DEST):
    if not path.resolve().is_relative_to(ROOT):
        raise ValueError(path)
    path.mkdir(exist_ok=True,parents=True)
cmds.workspace((WORK.parent/"workspace").as_posix(),openWorkspace=True)
cmds.currentUnit(linear="cm",time="film")
cmds.upAxis(axis="y")
cmds.loadPlugin("fbxmaya",quiet=True)
spec=importlib.util.spec_from_file_location("gltf",Path(__file__).with_name("maya-gltf.py"))
writer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)
name_spec=importlib.util.spec_from_file_location("pharma_display_names",Path(__file__).with_name("pharma_display_names.py"))
display_names=importlib.util.module_from_spec(name_spec)
name_spec.loader.exec_module(display_names)
shaders={}
finishes={}
for key,color,metal,rough,alpha in [
    ("floor",(.53,.56,.54),.1,.72,1),("wall",(.83,.82,.75),0,.85,1),
    ("steel",(.57,.62,.65),.64,.29,1),("frame",(.085,.15,.16),.35,.48,1),
    ("wash",(.08,.39,.36),.44,.34,1),("hot",(.47,.26,.13),.42,.42,1),
    ("glass",(.35,.75,.66),.04,.19,.44),("deck",(.235,.26,.22),.34,.59,1),
    ("water",(.13,.57,.54),.02,.28,.65),("accent",(.87,.69,.16),.20,.45,1),
    ("lamp",(.64,.81,.77),.03,.3,1),("seal",(.032,.058,.062),.1,.68,1),
]:
    shader=cmds.shadingNode("standardSurface",asShader=True,name=key+"_PBR")
    cmds.setAttr(shader+".baseColor",*color,type="double3")
    cmds.setAttr(shader+".metalness",metal)
    cmds.setAttr(shader+".specularRoughness",rough)
    if alpha<1:
        cmds.setAttr(shader+".opacity",alpha,alpha,alpha,type="double3")
    group=cmds.sets(renderable=True,noSurfaceShader=True,empty=True,name=key+"_SG")
    cmds.connectAttr(shader+".outColor",group+".surfaceShader")
    shaders[key]=group
    finishes[key]={"name":key,"linear":color,"metal":metal,"rough":rough,"alpha":alpha}
    if key=="lamp":
        finishes[key]["emission"]=[.04,.22,.15]

root=cmds.group(empty=True,name="AmpouleTeachingStation")
meshes=[]
section=root
station=None

def tag(node,name,finish,xyz):
    cmds.xform(node,ws=True,t=xyz)
    node=cmds.parent(node,section)[0]
    shape=cmds.listRelatives(node,shapes=True,fullPath=True)[0]
    cmds.sets(shape,edit=True,forceElement=shaders[finish])
    data={"exportName":node.rsplit("|",1)[-1]}
    if station:data["station"]=station
    motion={"washer_water":"liquid","washer_rods":"lift","tunnel_air":"pulse",
            "ampoule_body":"travel","ampoule_neck":"travel","tunnel_input_roll":"roller",
            "conveyor_end_roller":"roller"}.get(name)
    if motion:data["motion"]=motion
    labels={"washer_window_front":"清洗机观察窗","washer_spray_manifold":"喷淋汇管",
            "washer_pressure_gauge":"压力表","inspection_bench":"检验台",
            "tunnel_input_roll":"隧道进料滚轮","conveyor_end_roller":"输送端滚轮"}
    if name in labels:data["label"]=labels[name]
    if name in ("washer_window_front","washer_hood","tunnel_door","tunnel_inspection_window","tunnel_hood"):
        data["cover"]=True
    for attr,value in (("hospitalFinish",finish),("hospitalData",json.dumps(data))):
        cmds.addAttr(shape,longName=attr,dataType="string")
        cmds.setAttr(shape+"."+attr,value,type="string")
    meshes.append(shape)
    return node

def box(name,xyz,size,finish):
    w,h,d=size
    node=cmds.polyCube(name=name,w=w,h=h,d=d,ch=False)[0]
    if min(size)>3 and finish not in ("floor","wall"):
        cmds.polyBevel3(node+".e[*]",offset=min(1.2,min(size)*.11),segments=2,
                       offsetAsFraction=False,ch=False)
    return tag(node,name,finish,xyz)

def cylinder(name,xyz,r,h,finish,direction=(0,1,0)):
    node=cmds.polyCylinder(name=name,r=r,h=h,ax=direction,sx=16,ch=False)[0]
    return tag(node,name,finish,xyz)

box("factory_floor",(0,-6,50),(1200,12,900),"floor")
box("factory_rear_wall",(0,150,-398),(1200,300,16),"wall")
for side in (-1,1):
    box("factory_side_wall",(side*598,150,50),(16,300,900),"wall")
    box("factory_skirt",(side*586,12,50),(4,24,900),"steel")
for x in (-410,-175,70,315,515):
    box("lighting",(x,286,35),(94,8,165),"lamp")
for x in (-545,545):
    box("walkway_line",(x,.2,108),(4,.4,690),"accent")

def pads(center):
    for dx in (-77,77):
        for z in (-133,-255):
            cylinder("support_feet",(center+dx,7,z),8,14,"seal")

def panel(center,finish):
    box("controls_housing",(center,125,-144),(49,39,17),finish)
    box("controls_display",(center,132,-134),(30,15,3),"lamp")
    for dx,key in [(-12,"seal"),(0,"accent"),(12,"wash")]:
        cylinder("controls_button",(center+dx,115,-133),3.2,4,key,(0,0,1))

station="washer"
section=cmds.group(empty=True,name="Washer",parent=root)
pads(-255)
box("washer_plinth",(-255,23,-194),(184,24,135),"frame")
box("washer_base",(-255,57,-194),(178,51,126),"steel")
for i,dx in enumerate((-60,0,60)):
    box("washer_service_door",(-255+dx,59,-129),(52,40,4),"wash")
    cylinder("washer_handle",(-255+dx,70,-125),2,17,"steel",(1,0,0))
box("washer_basin",(-256,84,-195),(153,16,104),"steel")
box("washer_water",(-256,92,-195),(135,3,90),"water")
for x in (-337,-175):
    for z in (-246,-144):
        box("washer_window_post",(x,128,z),(8,83,8),"frame")
box("washer_hood",(-256,171,-195),(174,12,120),"wash")
for x in (-338,-174):
    box("washer_window", (x,129,-193),(3,69,94),"glass")
box("washer_window_back",(-256,129,-248),(158,65,3),"glass")
box("washer_window_front",(-256,147,-143),(152,41,2),"glass")
box("washer_handrail",(-256,112,-140),(148,5,6),"steel")
cylinder("washer_spray_manifold",(-256,150,-177),3.5,138,"steel",(1,0,0))
cylinder("washer_pressure_gauge",(-316,132,-137),9,6,"steel",(0,0,1))
cylinder("washer_pressure_dial",(-316,132,-133),7,2,"lamp",(0,0,1))
for k in range(7):
    x=-304+k*15
    cylinder("washer_spray_nozzle",(x,113,-179),1.8,28,"steel")
    cylinder("washer_spray_tip",(x,98,-179),3.1,4,"accent")
box("washer_rods",(-257,128,-179),(113,6,16),"steel")
for x,z in [(-325,-233),(-310,-233),(-295,-233)]:
    cylinder("washer_supply_riser",(x,99,z),3,42,"steel")
    cylinder("washer_supply_valve",(x,124,z),7,3,"accent")
cylinder("washer_filter",(-203,99,-230),8.5,45,"steel")
cylinder("washer_filter_cap",(-203,123,-230),10,4,"wash")
for y in (105,141):
    box("washer_header_mount",(-325,y,-178),(15,9,33),"frame")
    box("washer_header_mount",(-192,y,-178),(15,9,33),"frame")
for x in (-337,-177):
    cylinder("washer_header_joint",(x,150,-177),6,8,"wash",(1,0,0))
panel(-127,"wash")

station="tunnel"
section=cmds.group(empty=True,name="DryHeatTunnel",parent=root)
pads(244)
box("tunnel_plinth",(244,23,-195),(184,24,131),"frame")
box("tunnel_base",(244,55,-195),(180,44,126),"steel")
for dx in (-62,0,62):
    box("tunnel_door",(244+dx,118,-127),(53,64,5),"hot")
    box("tunnel_inspection_window",(244+dx,124,-123),(33,26,3),"glass")
    cylinder("tunnel_door_latch",(265+dx,112,-120),2.2,15,"steel")
box("tunnel_hood",(244,173,-191),(185,26,133),"hot")
box("tunnel_back",(244,116,-258),(180,93,7),"steel")
box("tunnel_air",(244,188,-204),(122,7,70),"lamp")
for dx in (-60,0,60):
    cylinder("tunnel_air_flange",(244+dx,188,-222),14,7,"steel")
    cylinder("tunnel_air_stack",(244+dx,202,-222),11,22,"steel")
for i in range(14):
    box("tunnel_vent",(185+i*9,176,-120),(5,4,3),"seal")
panel(371,"hot")
cylinder("tunnel_input_roll",(149,85,-198),11,54,"steel",(0,0,1))
for x in (149,338):
    cylinder("tunnel_roller_bearing",(x,85,-168),12,10,"frame",(0,0,1))
for x in (166,322):
    box("tunnel_external_handle",(x,109,-117),(22,4,6),"steel")
box("tunnel_status_strip",(244,186,-121),(175,5,4),"lamp")

station="conveyor"
section=cmds.group(empty=True,name="TransferConveyor",parent=root)
for x in (-132,0,132):
    for z in (-181,-215):
        box("conveyor_support",(x,39,z),(8,78,8),"frame")
box("transfer_belt",(0,82,-198),(344,10,45),"deck")
for z in (-171,-224):
    box("conveyor_rail",(0,97,z),(344,5,5),"steel")
for i in range(25):
    box("conveyor_slat",(-163+i*13.5,88,-198),(9,2,42),"steel")
for i in range(12):
    x=-144+i*12
    cylinder("ampoule_body",(x,96,-197),3.6,14,"glass")
    cylinder("ampoule_neck",(x,104,-197),1.8,5,"glass")
box("conveyor_bottles",(-79,105,-213),(130,3,7),"lamp")
for x in (-166,166):
    cylinder("conveyor_end_roller",(x,86,-198),7,52,"steel",(0,0,1))
    cylinder("conveyor_bearing",(x,86,-168),9,9,"frame",(0,0,1))
for x in (-90,90):
    box("conveyor_cross_brace",(x,47,-198),(5,6,52),"steel")
box("inspection_bench",(447,84,-158),(125,9,83),"steel")
for x in (394,500):
    for z in (-185,-131):box("inspection_leg",(x,40,z),(6,80,6),"frame")
for x in (414,453,488):
    box("inspection_tray",(x,91,-158),(31,4,43),"frame")
    cylinder("inspection_vial",(x,101,-158),4,17,"glass")

for node,axis,delta in (("washer_rods","translateY", 8),("conveyor_bottles","translateX",60)):
    baseline=cmds.getAttr(node+"."+axis)
    for frame,value in ((1,baseline),(13,baseline+delta),(25,baseline)):
        cmds.setKeyframe(node,attribute=axis,time=frame,value=value)
for node in cmds.ls("conveyor_end_roller*","tunnel_input_roll",type="transform"):
    for frame,value in ((1,0),(13,180),(25,0)):
        cmds.setKeyframe(node,attribute="rotateZ",time=frame,value=value)
cmds.currentTime(1)
display_names.label_maya_shapes(cmds,meshes,"m01")
cmds.fileInfo("scope","原创方案模型；采购第39页，设备规格与3ds Max写实烘焙待核")
items=(("安瓿处理工位",root),("安瓿清洗机","Washer"),("干燥灭菌隧道","DryHeatTunnel"),("安瓿输送机","TransferConveyor"))
reports={}
for label,node in items:
    stem=WORK/label
    selected=cmds.ls(node,long=True)[0]
    subset=[shape for shape in meshes if shape.startswith(selected+"|")]
    cmds.select(selected,r=True)
    if node==root:
        cmds.file(rename=stem.with_suffix(".ma").as_posix())
        cmds.file(save=True,type="mayaAscii",force=True)
    else:
        cmds.file(stem.with_suffix(".ma").as_posix(),exportSelected=True,type="mayaAscii",force=True)
    mel.eval("FBXResetExport")
    mel.eval('FBXExport -f "'+stem.with_suffix(".fbx").as_posix()+'" -s')
    motion_specs={"rotate":("rotation",1,math.pi),"lift":("translation",1,.12),
                  "travel":("translation",0,.43),"slide":("translation",0,.34),
                  "liquid":("scale",1,.56),"pulse":("scale",1,.15),"roller":("rotation",2,math.pi)}
    reports[label]=writer.export_glb(cmds,om,subset,stem.with_suffix(".glb"),finishes,
        {"unit":"m","status":"原创方案级","deviceMotions":motion_specs})

def mesh_count():
    return sum(not cmds.getAttr(n+".intermediateObject") for n in cmds.ls(type="mesh",long=True))

for label,_ in items:
    stem=WORK/label
    cmds.file(stem.with_suffix(".ma").as_posix(),open=True,force=True,executeScriptNodes=False)
    source_count=mesh_count()
    cmds.file(new=True,force=True)
    cmds.file(stem.with_suffix(".fbx").as_posix(),i=True,type="FBX",executeScriptNodes=False)
    fbx_count=mesh_count()
    if source_count!=fbx_count or source_count!=reports[label]["meshCount"]:
        raise ValueError((label,source_count,fbx_count,reports[label]))
    reports[label]["fbxMeshes"]=fbx_count
for label,_ in items:
    for suffix in (".ma",".fbx",".glb"):
        target=DEST/(label+suffix)
        if target.exists():
            backup=ROOT/"07_测试验收/归档回滚/第三批动态生产续做前"/target.name
            backup.parent.mkdir(exist_ok=True)
            if not backup.exists():shutil.copy2(target,backup)
        os.replace((WORK/label).with_suffix(suffix),target)
(WORK/"export.json").write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding="utf8")
print(reports,flush=True)
maya.standalone.uninitialize()

