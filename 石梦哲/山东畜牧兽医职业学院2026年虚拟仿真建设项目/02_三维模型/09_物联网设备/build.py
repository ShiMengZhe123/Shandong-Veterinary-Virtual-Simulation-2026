"""Build and re-import two project-owned IoT concept models."""
import importlib.util
import json
import os
from pathlib import Path
from maya import standalone

standalone.initialize(name="python")
from maya import cmds, mel
from maya.api import OpenMaya as om

root = Path(os.environ["HOSPITAL_PROJECT_ROOT"])
dest = Path(__file__).resolve().parent
out = Path(os.environ["HOSPITAL_MAYA_EVIDENCE"])
work = Path(os.environ["HOSPITAL_MAYA_WORK"])
assert all(p.resolve().is_relative_to(root) for p in (dest,out,work))
writer_path = root/"02_三维模型/07_模型源文件与生成脚本/Maya/maya-gltf.py"
spec = importlib.util.spec_from_file_location("maya_gltf",writer_path)
writer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)
cmds.workspace((work/"workspace").as_posix(),openWorkspace=True)
cmds.loadPlugin("fbxmaya",quiet=True)
colors = {"Housing":([.12,.17,.21],.51,.02),"Trim":([.23,.30,.34],.35,.50),
          "Label":([.10,.37,.31],.58,0),"LED":([.12,.74,.41],.26,0),
          "Insulator":([.026,.033,.037],.76,0),"Contact":([.65,.37,.085],.29,.65)}

DISPLAY_NAMES = json.loads((root/"01_软件系统/宠物医院漫游虚拟仿真/web/display-names.zh-CN.json")
                           .read_text(encoding="utf8"))
COMPONENT_LABELS = DISPLAY_NAMES["iot"]["parts"]

def surface():
    specs={}
    for key,(rgb,rough,metal) in colors.items():
        node=cmds.shadingNode("standardSurface",asShader=True,name=key)
        sg=cmds.sets(renderable=True,noSurfaceShader=True,empty=True,name=key+"SG")
        cmds.connectAttr(node+".outColor",sg+".surfaceShader",force=True)
        cmds.setAttr(node+".baseColor",*rgb,type="double3")
        cmds.setAttr(node+".specularRoughness",rough)
        cmds.setAttr(node+".metalness",metal)
        specs[key]={"name":key,"linear":rgb,"rough":rough,"metal":metal,"sg":sg}
    return specs

def build(asset):
    cmds.file(new=True,force=True)
    cmds.currentUnit(linear="cm")
    cmds.fileInfo("license","Original project work; concept, no physical dimensions verified")
    materials=surface()
    group=cmds.group(empty=True,name="RFID_"+asset)
    meshes=[]
    def part(label,size,center,finish,edge=.03):
        node=cmds.polyCube(name=label,w=size[0],h=size[1],d=size[2],ch=False)[0]
        if edge:
            cmds.polyBevel3(node+".e[*]",offset=edge,offsetAsFraction=False,segments=2,ch=False)
            cmds.polySoftEdge(node,angle=45,ch=False)
        node=cmds.parent(node,group)[0]
        instance_id=node.rsplit("|",1)[-1]
        cmds.xform(node,ws=True,t=center)
        shape=cmds.listRelatives(node,s=True,f=True)[0]
        cmds.sets(shape,e=True,forceElement=materials[finish]["sg"])
        display_label=COMPONENT_LABELS.get(instance_id,COMPONENT_LABELS[label])
        for attr,value in (("hospitalFinish",finish),("hospitalData",json.dumps({"component":label,"label":display_label},ensure_ascii=False))):
            cmds.addAttr(shape,ln=attr,dt="string")
            cmds.setAttr(shape+"."+attr,value,type="string")
        meshes.append(shape)
    if asset=="d02-01":
        part("lower_housing",(12,1.15,9),(0,.75,0),"Housing",.38)
        part("joint_gasket",(11.8,.12,8.8),(0,1.33,0),"Insulator",.05)
        part("top_shell",(12,1.12,9),(0,1.91,0),"Housing",.42)
        part("antenna_face",(8.3,.24,5.5),(0,2.46,.25),"Label",.105)
        part("indicator_lens",(.7,.19,.22),(-4.62,2.37,2.1),"LED",.08)
        part("serial_socket",(1.8,.68,.42),(2.8,1.22,-4.5),"Trim",.12)
        part("serial_insert",(1.48,.46,.14),(2.8,1.22,-4.72),"Insulator",.055)
        part("power_socket",(.74,.62,.43),(-3.6,1.22,-4.5),"Trim",.14)
        for index in range(5):
            part("contact_"+str(index+1),(.095,.13,.17),(2.34+index*.23,1.22,-4.79),"Contact",.024)
        for x in (-4.65,4.65):
            for z in (-3.25,3.25):
                part("rubber_foot",(1.05,.25,.86),(x,.13,z),"Insulator",.11)
    else:
        part("laminated_core",(8.55,.106,5.4),(0,.073,0),"Insulator",.035)
        part("front_laminate",(8.53,.025,5.38),(0,.137,0),"Label",.011)
        part("rear_laminate",(8.53,.025,5.38),(0,.013,0),"Housing",.011)
        part("training_stripe",(7.1,.005,.47),(0,.152,1.4),"Trim",.002)
    ma,fbx,glb=[dest/(asset+"."+suffix) for suffix in ("ma","fbx","glb")]
    cmds.file(rename=ma.as_posix())
    cmds.file(save=True,type="mayaAscii",force=True)
    cmds.select(group,replace=True)
    mel.eval('FBXResetExport')
    mel.eval('FBXExport -f "'+fbx.as_posix()+'" -s')
    info=writer.export_glb(cmds,om,meshes,glb,materials,{"assetId":asset,"dimensions":"concept"})
    cmds.file(new=True,force=True)
    cmds.file(fbx.as_posix(),i=True,type="FBX",executeScriptNodes=False)
    shapes=[m for m in cmds.ls(type="mesh",long=True) if not cmds.getAttr(m+".intermediateObject")]
    assert fbx.read_bytes().startswith(b"Kaydara FBX Binary")
    assert len(shapes)==info["meshCount"]
    assert all(cmds.polyEvaluate(m,uvcoord=True)>0 for m in shapes)
    camera,shape=cmds.camera(focalLength=42)
    cmds.xform(camera,ws=True,t=(15,12,18) if asset=="d02-01" else (10,12,11))
    target=cmds.spaceLocator()[0]
    cmds.xform(target,ws=True,t=(0,1.15 if asset=="d02-01" else 0,0))
    cmds.delete(cmds.aimConstraint(target,camera,aimVector=(0,0,-1),upVector=(0,1,0),worldUpType="scene"))
    cmds.delete(target)
    cmds.workspace(fileRule=["images",out.as_posix()])
    cmds.setAttr(shape+".renderable",True)
    cmds.setAttr("defaultRenderGlobals.imageFilePrefix","IoT-"+asset,type="string")
    cmds.setAttr("defaultRenderGlobals.imageFormat",32)
    image=Path(cmds.ogsRender(camera=shape,currentFrame=True,width=1000,height=650)).resolve(strict=True)
    assert image.is_relative_to(out)
    return {"id":asset,"files":[p.relative_to(root).as_posix() for p in (ma,fbx,glb)],
            "fbxMeshes":len(shapes),"viewport":image.relative_to(out).as_posix(),**info}

items=[build(asset) for asset in ("d02-01","d02-02")]
(out/"物联网Maya核验.json").write_text(json.dumps(items,ensure_ascii=False,indent=2),encoding="utf8")
standalone.uninitialize()

