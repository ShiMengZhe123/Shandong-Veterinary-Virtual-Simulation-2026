"""Build a reusable Maya teaching kit mounted on existing station bounds in Three.js."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil

import maya.standalone
maya.standalone.initialize()
from maya import cmds, mel
from maya.api import OpenMaya as om

root=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
work=Path(os.environ["HOSPITAL_MAYA_WORK"])/"第六批制药部件"
work.mkdir(exist_ok=True)
target=root/"02_三维模型/药物制剂生产技术"
spec=importlib.util.spec_from_file_location("maya_gltf",Path(__file__).with_name("maya-gltf.py"))
writer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)
name_spec=importlib.util.spec_from_file_location("pharma_display_names",Path(__file__).with_name("pharma_display_names.py"))
display_names=importlib.util.module_from_spec(name_spec)
name_spec.loader.exec_module(display_names)
cmds.file(new=True,force=True)
cmds.currentUnit(linear="cm",time="film")
cmds.loadPlugin("fbxmaya",quiet=True)
finishes={}
groups={}
for name,color,metal,rough in [
    ("steel",(.54,.59,.62),.65,.32),("dark",(.036,.050,.066),.24,.4),
    ("orange",(.96,.39,.11),.14,.36),("green",(.07,.65,.47),.16,.38),
    ("glass",(.34,.68,.72),.13,.2),("amber",(.89,.45,.16),.16,.32),
]:
    finishes[name]=dict(name=name,linear=color,metal=metal,rough=rough,alpha=1)
    mat=cmds.shadingNode("standardSurface",asShader=True,name=name+"_CourseMat")
    cmds.setAttr(mat+".baseColor",*color,type="double3")
    cmds.setAttr(mat+".metalness",metal)
    cmds.setAttr(mat+".specularRoughness",rough)
    group=cmds.sets(renderable=True,noSurfaceShader=True,empty=True,name=name+"_CourseSG")
    cmds.connectAttr(mat+".outColor",group+".surfaceShader")
    groups[name]=group

meshes=[]
def part(name,module,station,operation,kind,size,position,finish,**motion):
    if kind=="box":
        node=cmds.polyCube(name=name,w=size[0],h=size[1],d=size[2],ch=False)[0]
        cmds.polyBevel3(node,offset=min(size)*.09,segments=2,constructionHistory=False)
    elif kind=="pipe":
        node=cmds.polyPipe(name=name,r=size[0],h=size[1]*2,t=.45,sa=32,ch=False)[0]
    else:
        node=cmds.polyCylinder(name=name,r=size[0],h=size[1],sx=32,sy=2,sz=2,ch=False)[0]
    cmds.xform(node,t=position)
    mesh=cmds.listRelatives(node,shapes=True,fullPath=True)[0]
    cmds.sets(node,e=True,forceElement=groups[finish])
    if motion.get("travelY"):
        motion["motion"]="lower" if motion["travelY"]<0 else "raise"
    elif motion.get("travelZ"):
        motion["motion"]="feed" if motion["travelZ"]>0 else "load"
    elif motion.get("turn"):
        motion["motion"]="valve_turn"
    elif motion.get("reject"):
        motion["motion"]="reject_transfer"
    for field,value in {
        "hospitalFinish":finish,
        "hospitalData":json.dumps(dict(exportName=name,kitModule=module,targetStation=station,
                                processStep=operation,**motion),ensure_ascii=False),
    }.items():
        cmds.addAttr(mesh,ln=field,dt="string")
        cmds.setAttr(mesh+"."+field,value,type="string")
    meshes.append(mesh)
    if motion.get("travelY"):
        y=position[1]
        for frame,offset in ((1,0),(24,motion["travelY"]*100),(48,0)):
            cmds.setKeyframe(node,at="translateY",t=frame,v=y+offset)
    for field,attribute,index,scale in (
        ("travelZ","translateZ",2,100),("turn","rotateY",None,180/3.141592653589793),
    ):
        if motion.get(field):
            base=position[index] if index is not None else 0
            for frame,offset in ((1,0),(24,motion[field]*scale),(48,0)):
                cmds.setKeyframe(node,at=attribute,t=frame,v=base+offset)
    if motion.get("reject"):
        for frame,y,z in ((1,0,0),(12,14,0),(30,14,30),(48,1.6,30)):
            cmds.setKeyframe(node,at="translateY",t=frame,v=position[1]+y)
            cmds.setKeyframe(node,at="translateZ",t=frame,v=position[2]+z)
    return node

for ident,module,station in (("ampoule","m03","qc_station"),
                            ("leak","m04","inspection_table"),("oral","m05","qc_station")):
    part(ident+"_reject_tray",module,station,"","box",(42,1.6,19),(0,0.8,30),"orange")
    for sign in (-1,1):
        part(ident+"_reject_tray_rail_"+str(sign+1),module,station,"","box",(42,3,1.3),
             (0,2.3,30+sign*9),"dark")

part("washer_filter_base","m01","washer","","box",(33,3,18),(20,-41,18),"steel")
part("washer_filter_socket","m01","washer","","cylinder",(6,3),(20,-38,18),"dark")
part("washer_filter_insert","m01","washer","install_filter","cylinder",(4,18),(20,-20,18),"steel",travelY=-.10)
part("washer_spray_valve","m01","washer","spray_valve","box",(12,3,3),(-13,-33,18),"green",turn=1.57)
part("solution_filter_cartridge","m02","pump_filter","transfer_valve","cylinder",(5,18),(0,-35,16),"steel",travelY=-.03)
part("solution_sample_gauge","m02","qc_station","make_to_volume","box",(9,12,4),(0,9,0),"green",travelY=.05)
for name,body,tip,offset,finish,reject in [
    ("normal",12,5,-14,"glass",False),("burnt",12,4,-7,"dark",True),
    ("bulb",12,5,0,"amber",True),("unsealed",12,3,7,"glass",True),
    ("underfill",7,5,14,"amber",True),
]:
    part("ampoule_"+name+"_body","m03","qc_station","reject_ampoules","cylinder",(1.6,body),(offset,body/2,0),"glass",reject=reject)
    radius=2.4 if name=="bulb" else .8
    part("ampoule_"+name+"_tip","m03","qc_station","reject_ampoules","cylinder",(radius,tip),(offset,body+tip/2,0),finish,reject=reject)
part("sterilizer_sample_carriage","m04","sterilizer_cart","cart_into_cabinet","box",(48,3,28),(0,-1.5,-13),"steel",travelZ=-.14,returnStep="unload_cart")
part("leak_reject_sample","m04","inspection_table","leak_reject","cylinder",(2,10),(0,5,0),"orange",reject=True)
part("oral_passing_sample","m05","qc_station","oral_volume","cylinder",(2.8,12),(-5,6,0),"amber")
part("oral_reject_sample","m05","qc_station","oral_reject","cylinder",(2.8,12),(5,6,0),"orange",reject=True)
part("oral_start_button","m05","oral_filler","","box",(6,6,3),(30,-83,17),"green")
part("freeze_press_impactor","m06","shelf_stack","hydraulic_stop","cylinder",(5,20),(0,18,0),"steel",travelY=-.08)
part("freeze_sample_transfer","m06","shelf_stack","aseptic_transfer","box",(16,3,10),(-32,-44,50),"green",travelZ=.16)
part("freeze_tray_guide","m06","shelf_stack","","box",(58,3,44),(-32,-52,38),"steel")
for x in (-54,-10):
    part("freeze_guide_leg","m06","shelf_stack","","box",(4,108,4),(x,-107,53),"dark")
part("freeze_training_tray","m06","shelf_stack","","box",(42,3,27),(-32,-49,39),"steel")
part("extract_condensate_valve","m07","evaporator_controls","drain_condensate","box",(10,3,4),(0,8,0),"green",turn=1.57)
part("extract_holding_tank","m07","holding_tank","concentrate_transfer","cylinder",(5,12),(0,7,0),"amber",travelY=.04)

# Coordinates relative to the existing machine mesh centres, in Maya centimetres.
# The two drain legs terminate at the machine deck. No measured installation dimensions.
for name,x,height in (("washer_overflow",-54,21),("washer_discharge",-40,13)):
    part(name,"m01","washer","","pipe",(3.2,height),(x,height/2-1.5,57),"steel",anchorMesh="washer_basin")
    part(name+"_coupling","m01","washer","","pipe",(3.7,6),(x,3,57),"dark",anchorMesh="washer_basin")
part("washer_fill_handle","m01","washer","fill","box",(13,2,3),(48,18,57),"green",
     anchorMesh="washer_basin",turn=1.570796,returnStep="verify_fill")
part("washer_fill_stem","m01","washer","","cylinder",(2,18.5),(48,7.75,57),"steel",anchorMesh="washer_basin")
part("feed_guard","m03","feed_line","","box",(119,18,1.5),(0,16.5,26),"glass",anchorMesh="belt")
for name,step,x,finish in (("gas","gas_valve",-66,"orange"),("oxygen","oxygen_valve",-40,"green")):
    part(name+"_post","m03","seal_machine","","cylinder",(3,14),(x,36,52),"steel",anchorMesh="sealer_base")
    part(name+"_handle","m03","seal_machine",step,"box",(14,3,3),(x,44.5,52),finish,anchorMesh="sealer_base",turn=1.570796)
# The paired indicators show confirmation only, with no manufacturing scale.
for channel,x,finish in (("seal",-20,"orange"),("oxygen",-7,"green")):
    gauge=channel+"_flow_gauge"
    part(gauge,"m03","seal_machine","","box",(9,30,3),(x,44,49),"dark",anchorMesh="sealer_base")
    part(channel+"_flow_float","m03","seal_machine","flowmeter","box",(5,2,2),(x,34,51.5),finish,
         anchorMesh="sealer_base",contactPart=gauge,travelY=.17)
part("seal_burner","m03","seal_machine","","cylinder",(4,12),(8,35,49),"steel",anchorMesh="sealer_base")
part("seal_indicator","m03","seal_machine","flame_enable","cylinder",(2,2),(8,42,49),"dark",
     anchorMesh="sealer_base",indicator=True,contactPart="seal_burner")
part("seal_adjust_ring","m03","seal_machine","adjust_flame","pipe",(4.5,4),(8,32,49),"orange",
     anchorMesh="sealer_base",travelY=.04,contactPart="seal_adjust_ring")
part("broken_sample","m04","inspection_table","broken_ampoule","cylinder",(2,4),(-8,2,0),"amber",reject=True)

stem=work/"制药专业操作教学部件"
cmds.currentTime(1)
display_names.label_maya_shapes(cmds,meshes,"kit")
cmds.file(rename=stem.with_suffix(".ma").as_posix())
cmds.file(save=True,type="mayaAscii",force=True)
report=writer.export_glb(cmds,om,meshes,stem.with_suffix(".glb"),finishes,
    {"purpose":"教学交互部件","usePartTravel":True,"deviceMotions":{"lower":["translation",1,-.08],"raise":["translation",1,.04],
         "feed":["translation",2,.16],"load":["translation",2,-.14],
         "valve_turn":["rotation",1,1.57],"reject_transfer":["translation",2,.30]}})
mel.eval("FBXResetExport")
mel.eval("FBXExportBakeComplexAnimation -v true")
cmds.file(stem.with_suffix(".fbx").as_posix(),exportAll=True,type="FBX export",force=True)
cmds.file(stem.with_suffix(".ma").as_posix(),open=True,force=True,executeScriptNodes=False)
assert len(cmds.ls(type="mesh",noIntermediate=True))==len(meshes)
cmds.file(new=True,force=True)
cmds.file(stem.with_suffix(".fbx").as_posix(),i=True,type="FBX",executeScriptNodes=False)
assert len(cmds.ls(type="mesh",noIntermediate=True))==len(meshes)==report["meshCount"]
checks={}
for shape in cmds.ls(type="mesh",noIntermediate=True,long=True):
    dag=om.MSelectionList()
    dag.add(shape)
    mesh=om.MFnMesh(dag.getDagPath(0))
    parent=cmds.listRelatives(shape,parent=True)[0]
    checks[parent]=[mesh.numVertices,mesh.numNormals,mesh.numUVs(),len(cmds.listConnections(shape,type="shadingEngine") or [])]
    assert min(checks[parent])>0, (parent,checks[parent])
assert {"washer_overflow","washer_discharge","gas_handle","oxygen_handle",
        "seal_flow_gauge","oxygen_flow_gauge","seal_adjust_ring"} <= set(checks)
for node,travel in (("seal_flow_float",17),("oxygen_flow_float",17),("seal_adjust_ring",4)):
    values=[cmds.getAttr(node+".translateY",time=t) for t in (1,24,48)]
    assert abs(values[1]-values[0]-travel)<.001 and abs(values[2]-values[0])<.001, (node,values)
report.update(reimport=checks)
report.update(maya=cmds.about(version=True),maReopened=True,fbxReimported=True,files={})
for extension in ("ma","fbx","glb"):
    source=stem.with_suffix("."+extension)
    published=target/source.name
    temporary=published.with_suffix(".pending")
    shutil.copy2(source,temporary)
    temporary.replace(published)
    report["files"][published.relative_to(root).as_posix()]=hashlib.sha256(published.read_bytes()).hexdigest()
(work/"export.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
print(report,flush=True)
maya.standalone.uninitialize()
