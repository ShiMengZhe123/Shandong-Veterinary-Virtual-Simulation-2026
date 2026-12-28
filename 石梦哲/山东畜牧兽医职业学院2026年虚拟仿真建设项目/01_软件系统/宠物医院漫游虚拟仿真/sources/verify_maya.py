from pathlib import Path
import json
import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds, mel

root=Path(__file__).resolve().parent
cmds.loadPlugin("objExport",quiet=True)
cmds.loadPlugin("fbxmaya",quiet=True)
print("Maya",cmds.about(version=True))
for name,expected in (("scale-local",5),("clinic-scale-v1",3),("clinic-pack",76)):
    cmds.file(new=True,force=True)
    cmds.currentUnit(linear="cm")
    cmds.upAxis(axis="y")
    cmds.file((root/(name+".obj")).as_posix(),i=True,type="OBJ",options="mo=1",ignoreVersion=True)
    meshes=cmds.ls(type="mesh",long=True)
    transforms=[cmds.listRelatives(m,parent=True,fullPath=True)[0] for m in meshes]
    assert len(meshes)==expected,(name,len(meshes))
    for mesh in transforms: cmds.select(mesh,replace=True)
    bounds=cmds.exactWorldBoundingBox(transforms)
    data={"asset":name,"mesh_count":len(meshes),"vertices":sum(cmds.polyEvaluate(n,vertex=True) for n in transforms),
          "bounds_cm":bounds,"unit":cmds.currentUnit(q=True,linear=True),
          "uv_count":sum(cmds.polyEvaluate(n,uvcoord=True) for n in transforms),"nodes":transforms[:6]}
    if name!="clinic-pack":
        ma=(root/(name+".ma")).as_posix()
        fbx=(root/(name+".fbx")).as_posix()
        cmds.file(rename=ma);cmds.file(save=True,force=True,type="mayaAscii")
        mel.eval('FBXExport -f "{}"'.format(fbx))
        cmds.file(new=True,force=True)
        cmds.file(fbx,i=True,type="FBX")
        data["fbx_mesh_count"]=len(cmds.ls(type="mesh"))
        assert data["fbx_mesh_count"]==len(meshes),data
    print(json.dumps(data,ensure_ascii=False),flush=True)
maya.standalone.uninitialize()
