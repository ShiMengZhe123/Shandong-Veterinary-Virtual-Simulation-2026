import os, json, traceback
from pathlib import Path
from maya import cmds
from maya.api import OpenMaya as om, OpenMayaUI as ui
root=Path(os.environ['HOSPITAL_PROJECT_ROOT'])
out=root/'07_测试验收/本轮证据/三维交付'
stage=root/'07_测试验收/.work/三维交付/迁移核验'
result={'version':cmds.about(version=True),'batch':cmds.about(batch=True),'scenes':[]}
try:
 assert not result['batch']
 cmds.workspace(stage.as_posix(),openWorkspace=True)
 for name in ('物联网设备/射频识别读写器','药学工艺设备/安瓿清洗机','设备及图谱/诊断台','带设备完整装配/犬科诊室设备总装'):
  source=stage/(name+'.ma')
  cmds.file(source.as_posix(),open=True,prompt=False,force=True,executeScriptNodes=False)
  panel='modelPanel4'
  cmds.lookThru(panel,'persp')
  cmds.modelEditor(panel,edit=True,displayAppearance='smoothShaded',grid=False)
  cmds.select(clear=True)
  cmds.viewFit('persp',animate=False,fitFactor=.86)
  cmds.refresh(force=True)
  img=om.MImage()
  ui.M3dView.getM3dViewFromModelPanel(panel).readColorBuffer(img,True)
  picture=out/(source.stem+'视口.png')
  img.writeToFile(picture.as_posix(),'png')
  meshes=cmds.ls(type='mesh',long=True,noIntermediate=True)
  trees=cmds.getPanel(type='outlinerPanel')
  result['scenes'].append(dict(name=name,meshes=len(meshes),outliners=trees,picture=picture.name,bytes=picture.stat().st_size,scene=Path(cmds.file(q=True,sceneName=True)).samefile(source)))
except Exception:
 result['error']=traceback.format_exc()[-480:]
finally:
 (out/'图形界面打开记录.json').write_text(json.dumps(result,ensure_ascii=False,indent=1),'utf8')
 cmds.quit(force=True)
