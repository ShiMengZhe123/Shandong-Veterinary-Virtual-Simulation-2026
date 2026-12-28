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

def digest(f):
 h=hashlib.sha256()
 with f.open('rb') as stream:
  for chunk in iter(lambda:stream.read(1048576),b''):h.update(chunk)
 return h.hexdigest()
def relative(f):
 assert f.resolve().is_relative_to(root)
 return f.relative_to(root).as_posix()
def rounded(values):
 return [round(v,4) for v in values]
def inspect_scene():
 meshes=c.ls(type='mesh',long=True,noIntermediate=True)
 mats=c.ls(mat=True)
 stats=collections.Counter()
 nodes={}
 for mesh in meshes:
  selection=om.MSelectionList()
  selection.add(mesh)
  fn=om.MFnMesh(selection.getDagPath(0))
  node=mesh.rsplit('|',1)[0]
  stats['faces']+=fn.numPolygons
  stats['triangles']+=fn.numFaceVertices-2*fn.numPolygons
  stats['vertices']+=fn.numVertices
  stats['uvSets']+=fn.numUVSets
  uv=fn.numUVs()
  stats['uvMeshes']+=int(uv>0)
  stats['uvCount']+=uv
  nodes[node]=[fn.numPolygons,uv,rounded(c.xform(node,q=True,rp=True,ws=True)),
               rounded(c.xform(node,q=True,t=True,ws=True)),rounded(c.xform(node,q=True,sp=True,ws=True))]
 stats['meshes']=len(meshes)
 for typ in ['joint','skinCluster','blendShape','animCurve','locator','camera','light','displayLayer','constraint','animLayer','transform','file']:
  stats[typ]=len(c.ls(type=typ))
 stats['keys']=sum(c.keyframe(curve,q=True,keyframeCount=True) or 0 for curve in c.ls(type='animCurve'))
 textures=[c.getAttr(t+'.fileTextureName') or '' for t in c.ls(type='file')]
 stats['materials']=len(mats)
 stats['missingTextures']=sum(not Path(c.workspace(expandName=f)).is_file() for f in textures if f)
 return dict(counts=dict(stats),bbox=rounded(c.exactWorldBoundingBox(meshes)) if meshes else [],
             up=c.upAxis(q=True,axis=True),unit=c.currentUnit(q=True,linear=True),nodes=nodes,
             materials=sorted(mats),textures=sorted(set(Path(t).name for t in textures)))
import csv
models=root/'02_三维模型'
c.workspace(models.as_posix(),openWorkspace=True)
index=models/'08_完整模型交付清单'
def repair(row):
 f=models/row['fbx']
 assert f.resolve().is_relative_to(models)
 data={'path':relative(f),'before':digest(f)}
 try:
  expected=(work/'恢复点'/relative(f))
  assert expected.is_file() and digest(expected)==data['before']
  raw=f.read_bytes()
  assert raw.startswith(b'; FBX 7.4.0 project exchange')
  raw=raw.replace(b'project exchange\nFBXHeaderExtension: {',b'project file\nFBXHeaderExtension:  {',1)
  raw=raw.replace(b'P: "RotationOrder"',b'P: "DefaultAttributeIndex", "int", "Integer", "",0\n\t\t\tP: "RotationOrder"')
  stage=f.with_name(f.stem+'-verified.fbx')
  assert not stage.exists()
  stage.write_bytes(raw)
  load(stage)
  data.update(inspect_scene())
  for k,col in [('meshes','mesh_count'),('triangles','triangles'),('uvMeshes','uvs')]:
   if data['counts'].get(k)!=int(row[col]):raise ValueError((k,data['counts'].get(k),row[col]))
  assert digest(f)==data['before']
  data['sha256']=digest(stage)
  stage.replace(f)
 except Exception:
  data['error']=traceback.format_exc()[-520:]
 return data
try:
 with (out/'早期交换修复.jsonl').open('w',encoding='utf8') as log:
  for row in sorted(csv.DictReader((index/'模型导出清单.csv').open(encoding='utf-8-sig')),key=lambda r:int(r['fbx_bytes'])):
   result=repair(row)
   log.write(json.dumps(result,ensure_ascii=False)+'\n')
   log.flush()
finally:
 maya.standalone.uninitialize()