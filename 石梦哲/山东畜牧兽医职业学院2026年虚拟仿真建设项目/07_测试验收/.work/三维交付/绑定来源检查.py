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

folder=work/'中文交付'
c.workspace(folder.as_posix(),openWorkspace=True)
def sync_bind():
 updated=set()
 for skin in c.ls(type='skinCluster'):
  for i in c.getAttr(skin+'.matrix',multiIndices=True):
   src=c.listConnections(skin+'.matrix[%d]'%i,s=True,d=False) or []
   if not src:continue
   node=src[0]
   if node in updated:continue
   mat=om.MMatrix(c.getAttr(skin+'.bindPreMatrix[%d]'%i)).inverse()
   if c.objExists(node+'.bindPose'):
    c.setAttr(node+'.bindPose',*mat,type='matrix')
    updated.add(node)
  for shape in c.skinCluster(skin,q=True,geometry=True) or []:
   n=c.listRelatives(shape,parent=True,fullPath=True)[0]
   if c.objExists(n+'.bindPose'):c.setAttr(n+'.bindPose',*c.getAttr(skin+'.geomMatrix'),type='matrix')
 return len(updated)
def boxes():
 return {n:c.exactWorldBoundingBox(n) for n in c.ls(type="mesh",long=True,noIntermediate=True) if 'surface' in n.lower()}
try:
 f=folder/'带设备完整装配/犬科诊室设备总装.ma'
 load(f)
 b=boxes()
 poses=c.ls(type='dagPose')
 print('REPORT',len(poses),c.currentTime(q=True),list(b)[:1],flush=True)
 c.delete(poses)
 print('REPORT',sync_bind(),flush=True)
 c.select([n for n in c.ls(assemblies=True,long=True) if n not in ('|persp','|top','|front','|side')],r=True)
 test=work/'pose.fbx'
 export(test)
 for g in (test,):
  load(g)
  check=inspect_scene()
  cmp=boxes()
  print('REPORT',g.name,check['bbox'],len(cmp),c.currentTime(q=True),list(cmp)[:1],flush=True)
  print('REPORT',[(n[-40:],rounded(v[:3]))for n,v in sorted(cmp.items(),key=lambda i:i[1][0])[:2]],flush=True)
 print('REPORT',[(n[-40:],rounded(v[:3]))for n,v in sorted(b.items(),key=lambda i:i[1][0])[:2]],flush=True)
finally:maya.standalone.uninitialize()