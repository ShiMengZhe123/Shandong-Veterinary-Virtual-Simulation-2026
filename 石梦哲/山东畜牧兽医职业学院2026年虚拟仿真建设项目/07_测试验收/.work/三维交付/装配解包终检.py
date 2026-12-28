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

import runpy
models=root/'02_三维模型'
folder=work/'跨目录复验'
c.workspace(folder.as_posix(),openWorkspace=True)
restore=runpy.run_path(str(folder/'恢复中文交付属性.py'))['restore']
jobs=json.loads((work/'配套任务.json').read_text('utf8'))
def check(r):
 f=folder/r['target']
 data=dict(path=r['source'])
 try:
  load(f.with_suffix('.ma'))
  textures=[]
  for n in c.ls(type='file'):
   tex=Path(c.workspace(expandName=c.getAttr(n+'.fileTextureName'))).resolve()
   assert tex.is_file() and tex.is_relative_to(folder),str(tex)
   textures.append(tex.name)
  ma=inspect_scene()
  labels=collections.Counter(c.getAttr(n+'.deliveryName')for n in ma['nodes'] if c.attributeQuery('deliveryName',node=n,exists=True))
  load(f.with_suffix('.fbx'))
  data['restored']=restore()
  fbx=inspect_scene()
  data['lost']=sum((labels-collections.Counter(c.getAttr(n+'.deliveryName')for n in fbx['nodes'] if c.attributeQuery('deliveryName',node=n,exists=True))).values())
  data['textureFiles']=len(textures)
  data['textureMissing']=fbx['counts']['missingTextures']
  data['foreignTextures']=[Path(c.getAttr(n+'.fileTextureName')).name for n in c.ls(type='file') if not Path(c.workspace(expandName=c.getAttr(n+'.fileTextureName'))).resolve().is_relative_to(folder)]
  data['delta']=max(abs(x-y) for x,y in zip(ma['bbox'],fbx['bbox']))
  data['diff']={k:[ma['counts'][k],fbx['counts'][k]] for k in ('meshes','triangles','uvMeshes','joint','skinCluster','keys','animCurve','blendShape') if ma['counts'][k]!=fbx['counts'][k]}
  data['axis']=ma['up']==fbx['up'] and ma['unit']==fbx['unit']
  data['hierarchyDelta']=len(set(ma['nodes']).symmetric_difference(fbx['nodes']))
  data['pivotDelta']=max((abs(t-u) for n in ma['nodes'].keys() & fbx['nodes'].keys() for idx in (2,3,4) for t,u in zip(ma['nodes'][n][idx],fbx['nodes'][n][idx])),default=None)
  data['materialCounts']=[ma['counts']['materials'],fbx['counts']['materials']]
  data['uvCounts']=[ma['counts']['uvCount'],fbx['counts']['uvCount']]
  data['uvDeltaMeshes']=sum((ma['nodes'][n][1]>0)!=(fbx['nodes'][n][1]>0) for n in ma['nodes'].keys() & fbx['nodes'].keys())
 except Exception:data['error']=traceback.format_exc()[-420:]
 return data
try:
 report=out/'装配解包终检.jsonl'
 with report.open('a',encoding='utf8') as log:
  done={x['path']for x in map(json.loads,report.read_text('utf8').splitlines()) if 'error'not in x}
  for row in jobs:
   if 'Assembled.ma' not in row['source'] or row['source'] in done:continue
   data=check(row)
   log.write(json.dumps(data,ensure_ascii=False)+'\n')
   log.flush()
finally:maya.standalone.uninitialize()
