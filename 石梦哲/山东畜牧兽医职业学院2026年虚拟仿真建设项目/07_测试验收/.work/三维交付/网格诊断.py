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
try:
 f=root/'02_三维模型/03_医疗设备/A07.fbx'
 c.file(new=True,force=True)
 c.polyCube()
 mel.eval('FBXResetExport')
 mel.eval('FBXExportInAscii -v true')
 t=work/'demo.fbx'
 mel.eval('FBXExport -f "'+t.as_posix()+'" -s')
 header=t.read_bytes().split(b'GlobalSettings:')[0]
 ref=f.read_bytes()
 head=ref.split(b'GlobalSettings:')[0]
 suffix=ref[len(head):]
 no_layers=re.sub(rb'\t\tLayerElementNormal:.*?\n\t}',b'\t}',suffix,flags=re.S)
 revised=suffix.replace(b'\t\tGeometryVersion: 124\n',b'')
 geo=re.findall(rb'\tGeometry: .*?\n\t}\n',revised,re.S)
 reordered=re.sub(rb'\tGeometry: .*?\n\t}\n',b'',revised,flags=re.S).replace(b'Objects: {\n',b'Objects: {\n'+b''.join(geo))
 g=re.search(rb'\tGeometry: .*?\n\t}',t.read_bytes(),re.S).group()
 geom=re.sub(rb'Geometry: \d+,',b'Geometry: 50005,',g)
 v1=suffix.replace(geo[0].replace(b'\n\t\tVertices:',b'\n\t\tGeometryVersion: 124\n\t\tVertices:'),geom+b'\n')
 v2=t.read_bytes().replace(g,re.sub(rb'Geometry: \d+,',re.search(rb'Geometry: \d+,',g).group(),geo[0]))
 v3=re.sub(rb'\b(500[0-9]{2})\b',rb'12345678\1',suffix)
 for i,raw in enumerate([header+v1,v2,header+v3,header+suffix.replace(b'Version: 232',b'Version: 232\n\t\tMultiLayer: 0'),header+suffix.replace(b',0,0,0',b',0.0,0.0,0.0'),header+suffix.replace(b'\n\tGeometry:',b'\n\tGeometry:').replace(b'ByPolygonVertex',b'ByPolygonVertex'),header+suffix.replace(b'\n\t}',b'\n\t} ')]):
  target=work/('trial%d.fbx'%i)
  target.write_bytes(raw)
  load(target)
  if i==0:print("REPORT",c.ls(geometry=True),c.ls(type="transform"),flush=True)
  print("REPORT",i,len(c.ls(type='mesh')),len(c.ls(type='transform')),flush=True)
finally:
 maya.standalone.uninitialize()