import os,sys,json,hashlib,time,traceback,math,collections,re
from pathlib import Path
import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds as c, mel
from maya.api import OpenMaya as om
root=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
work=root/'07_测试验收/.work/三维交付'
out=root/'07_测试验收/本轮证据/三维交付'
c.loadPlugin("fbxmaya",quiet=True)
def info():
 return dict(maya=c.about(version=True),fbx=c.pluginInfo('fbxmaya',q=True,version=True))
def load(f):
 c.file(new=True,force=True)
 if f.suffix=='.ma':
  c.file(f.as_posix(),open=True,force=True,prompt=False,executeScriptNodes=False)
 else:
  c.file(f.as_posix(),i=True,type='FBX',executeScriptNodes=False,prompt=False)
def export(f):
 mel.eval('FBXResetExport')
 mel.eval('FBXExportSkins -v true')
 mel.eval('FBXExportShapes -v true')
 mel.eval('FBXExportAnimationOnly -v false')
 mel.eval('FBXExport -f "'+f.as_posix()+'" -s')

def rename(old,new):
 try:
  l=om.MSelectionList()
  l.add(old)
  return om.MFnDependencyNode(l.getDependNode(0)).setName(new)
 except Exception as e:print('error',repr(e),flush=True)
try:
 f=root/'02_三维模型/09_物联网设备/d02-02.ma'
 load(f)
 print(info(),c.about(codeset=True),flush=True)
 for old,name in [('front_laminate','正面覆膜'),('rear_laminate','部件_背面覆膜'),('laminated_core','tag_层压芯层'),('training_stripe','教学标识条'),('Trim','边饰材质')]:
  print(old,rename(old,name),flush=True)
 c.addAttr('RFID_d02_02',ln='deliveryName',nn='交付名称',dt='string')
 c.setAttr('RFID_d02_02.deliveryName','射频识别电子标签',type='string')
 c.setAttr('RFID_d02_02.notes','射频识别电子标签',type='string') if c.objExists('RFID_d02_02.notes') else None
 c.file(rename=(work/'中文试验.ma').as_posix())
 c.file(save=True,type='mayaAscii',force=True)
 load(work/'中文试验.ma')
 print('ma',c.ls(type='transform'),c.getAttr('RFID_d02_02.deliveryName'),flush=True)
 c.select('RFID_d02_02',r=True)
 export(work/'中文试验.fbx')
 load(work/'中文试验.fbx')
 print('fbx',c.ls(type='transform'),c.ls(mat=True),c.getAttr('RFID_d02_02.deliveryName'),flush=True)
finally:
 maya.standalone.uninitialize()