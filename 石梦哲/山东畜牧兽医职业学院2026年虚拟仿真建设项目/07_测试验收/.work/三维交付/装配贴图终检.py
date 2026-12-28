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
tools=models/'07_模型源文件与生成脚本/Maya'
prepare=runpy.run_path(str(tools/'assembled_skin.py'))['prepare_assembled_skins']
folder=work/'迁移核验'
plan=json.loads((work/'配套任务.json').read_text('utf8'))
dest=work/'装配路径修正'
dest.mkdir(exist_ok=True)
def sample():
 meshes=[n for n in c.ls(type='mesh',long=True,noIntermediate=True) if 'SceneActor_' in n]
 frames={}
 for frame in [1,12,24]:
  c.currentTime(frame)
  frames[frame]={n.rsplit('|',1)[0]:rounded(c.exactWorldBoundingBox(n)) for n in meshes}
 c.currentTime(1)
 return frames
def one(row,prod):
 path=(root/row['source']) if prod else (folder/row['target']).with_suffix('.ma')
 target=path.with_name(path.stem+'-local.fbx')
 assert not target.exists() and target.resolve().is_relative_to(root)
 c.workspace((models if prod else folder).as_posix(),openWorkspace=True)
 load(path)
 for file_node in c.ls(type='file'):
  plug=file_node+'.fileTextureName'
  tex=Path(c.workspace(expandName=c.getAttr(plug))).resolve()
  assert tex.is_file() and tex.is_relative_to(folder)
  c.setAttr(plug,tex.as_posix(),type='string')
 before=inspect_scene()
 source=sample()
 changes=prepare()
 assert changes and len(source[1])
 roots=[n for n in c.ls(assemblies=True,long=True) if n not in ('|persp','|top','|front','|side')]
 for node in c.ls(type=['transform','mesh','file'],long=True)+c.ls(materials=True):
  for attr in c.listAttr(node,userDefined=True) or []:
   plug=node+'.'+attr
   if c.getAttr(plug,type=True)=='string':
    value=c.getAttr(plug) or ''
    if not value.isascii():
     if attr=='displayName' and not c.attributeQuery('hospitalDisplayNameUtf8',node=node,exists=True):
      c.addAttr(node,ln='hospitalDisplayNameUtf8',dt='string')
      c.setAttr(node+'.hospitalDisplayNameUtf8',value.encode('utf8').hex(),type='string')
     c.setAttr(plug,'utf8:'+value.encode('utf8').hex(),type='string')
 c.select(roots,r=True)
 export(target)
 load(target)
 check=inspect_scene()
 restored=sample()
 checks={}
 for frame in source:
  a=source[frame]
  b=restored[frame]
  assert a.keys()==b.keys(),(len(a),len(b),list(a.keys()-b.keys())[:1])
  checks[frame]=max(abs(v-u)for k in a for v,u in zip(a[k],b[k]))
 delta=max(abs(v-u)for v,u in zip(before['bbox'],check['bbox']))
 diff={k:[before['counts'][k],check['counts'][k]] for k in ['meshes','triangles','uvMeshes','joint','skinCluster','keys','blendShape','animCurve'] if before['counts'][k]!=check['counts'][k]}
 check['sha256']=digest(target)
 assert not check['counts']['missingTextures'] and not diff and delta<.01 and max(checks.values())<.1,(check['counts']['missingTextures'],diff,delta,max(checks.values()))
 target.rename(dest/path.with_suffix('.fbx').name)
 return dict(joints=changes,scope='正式' if prod else '中文',meshes=len(source[1]),maxErrorCm=checks,bboxDeltaCm=delta,differences=diff,reimport=check,output=path.with_suffix('.fbx').name)
try:
 logpath=out/'装配贴图终检.jsonl'
 with logpath.open('a',encoding='utf8') as log:
  done={(r['path'],r['scope']) for r in map(json.loads,logpath.read_text('utf8').splitlines()) if 'error' not in r}
  for row in plan:
   if 'Assembled.ma' not in row['source']:continue
   for prod in (False,):
    data=dict(path=row['source'],scope='正式' if prod else '中文')
    if (data['path'],data['scope']) in done:continue
    try:data.update(one(row,prod))
    except Exception:data['error']=traceback.format_exc()[-600:]
    log.write(json.dumps(data,ensure_ascii=False)+'\n')
    log.flush()
finally:maya.standalone.uninitialize()
