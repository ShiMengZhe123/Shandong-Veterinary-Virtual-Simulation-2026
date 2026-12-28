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

try:
 print(info(),flush=True)
 f=root/'02_三维模型/09_物联网设备/d02-02.ma'
 load(f)
 print(c.ls(type='transform'),flush=True)
 g=c.rename("RFID_d02_02","射频识别电子标签")
 print(repr(g),flush=True)
 for old,name in [('front_laminate','正面覆膜'),('rear_laminate','背面覆膜'),('laminated_core','层压芯层'),('training_stripe','教学标识条'),('Trim','边饰材质'),('Housing','外壳材质')]:
  print(old,c.rename(old,name),flush=True)
 print(c.ls(type='mesh'),flush=True)
 c.file(rename=(work/'导出验证.ma').as_posix())
 c.file(save=True,type='mayaAscii',force=True)
 load(work/'导出验证.ma')
 print('ma',c.ls(type='transform'),flush=True)
 c.select(g,r=True)
 export(work/'导出验证.fbx')
 load(work/'导出验证.fbx')
 print('fbx',c.ls(type='transform'),c.ls(mat=True),flush=True)
finally:
 maya.standalone.uninitialize()
