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
def record(f,log,export_missing=False):
 data={'path':relative(f),'sha256':digest(f)}
 try:
  load(f)
  data.update(inspect_scene())
  if export_missing:
   dest=f.with_suffix('.fbx')
   assert f.parent==sources and data['counts']['meshes']
   roots=[n for n in c.ls(assemblies=True,long=True) if n not in ('|persp','|top','|side','|front')]
   import struct
   glb=(sources.parent/'web/assets'/f.with_suffix('.glb').name).read_bytes()
   names={n['name']:n.get('extras',{}).get('part','') for n in json.loads(glb[20:20+struct.unpack_from('<I',glb,12)[0]])['nodes'] if 'name' in n}
   pairs={}
   for n in c.ls(type='transform',long=True):
    if n in ('|persp','|front','|side','|top'):continue
    leaf=n.split('|')[-1]
    title=names.get(leaf) or (names.get(leaf[:-1]) if leaf in ('top1','front1','side1','back1') else '')
    for attr in c.listAttr(n,userDefined=True) or []:
     plug=n+'.'+attr
     if c.getAttr(plug,type=True)=='string':
      value=c.getAttr(plug) or ''
      if not value.isascii():
       c.setAttr(plug,'utf8:'+value.encode('utf8').hex(),type='string')
    if not title or not re.search('[一-龥]',title):continue
    key='deliveryNameUtf8'
    c.addAttr(n,ln=key,nn='交付名称编码',dt='string')
    pairs[n.split('|')[-1]]=title
    c.setAttr(n+'.'+key,title.encode('utf8').hex(),type='string')
   c.select(roots,replace=True)
   stage=work/dest.name
   export(stage)
   load(stage)
   test=inspect_scene()
   for key in ('meshes','triangles','uvMeshes','joint','skinCluster'):
    if test['counts'][key]!=data['counts'][key]: raise ValueError((key,test['counts'][key],data['counts'][key]))
   assert stage.open('rb').read(18)==b'Kaydara FBX Binary'
   restored={n.split('|')[-1]:bytes.fromhex(c.getAttr(n+'.deliveryNameUtf8')).decode('utf8') for n in c.ls(type='transform',long=True) if c.attributeQuery('deliveryNameUtf8',node=n,exists=True)}
   assert pairs==restored,(len(pairs),len(restored))
   data['labels']=len(pairs)
   if dest.exists():
    assert any(r.get("created")==relative(dest) and r["reimport"]["sha256"]==digest(dest) for r in originals)
   stage.replace(dest)
   test.update(path=relative(dest),sha256=digest(dest))
   data['reimport']=test
   data['created']=relative(dest)
 except Exception:
  data['error']=traceback.format_exc()[-700:]
 log.write(json.dumps(data,ensure_ascii=False)+'\n')
 log.flush()
 print(data['path'],data.get('error','ok'),flush=True)
sources=root/'01_软件系统/宠物医院漫游虚拟仿真/sources'
models=root/'02_三维模型'
c.workspace(models.as_posix(),openWorkspace=True)
try:
 case='源模型'
 originals=[json.loads(line) for line in (out/'源模型.jsonl').read_text('utf8').splitlines()]
 report=out/'补件复核.jsonl'
 with report.open('a',encoding='utf8') as log:
  log.write(json.dumps(info())+'\n')
  done={r.get('sha256') for r in map(json.loads,report.read_text('utf8').splitlines()) if r.get('counts') and 'error' not in r}
  if case=='源模型':
   for row in originals:
    if 'created' in row or 'error' in row:record(root/row['path'],log,True)
  else:
   paths=[*sources.glob('*.fbx'),*models.rglob('*.fbx')]
   for f in sorted(paths,key=lambda p:p.stat().st_size):
    h=digest(f)
    if h not in done:
     record(f,log)
     done.add(h)
 f=models/'03_医疗设备/A07.fbx'
 for i,header in enumerate((b'; FBX 7.4.0 project file', b'; FBX 7.4.0 project file\n; Copyright (C) 1997-2019 Autodesk Inc. and/or its licensors.')):
  t=work/('ascii'+str(i)+'.fbx')
  t.write_bytes(header+b'\n'+f.read_bytes().split(b'\n',1)[1])
  load(t)
  print('REPORT',i,len(c.ls(type="mesh")),flush=True)
finally:
 maya.standalone.uninitialize()
