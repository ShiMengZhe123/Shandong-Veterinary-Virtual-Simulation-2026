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

models=root/'02_三维模型'
c.workspace(models.as_posix(),openWorkspace=True)
folder=work/'中文交付'
plan=json.loads((work/'配套任务.json').read_text('utf8'))
source_stats={x['path']:x for x in map(json.loads,(out/'源模型.jsonl').read_text('utf8').splitlines()) if 'path' in x}
rooms=dict(public='公共区域',reception='候诊前台',canine='犬科',feline='猫科',exotic='异宠',tcm='中兽医',surgery='手术室',pharmacy='药房',lab='化验室',imaging='影像科',ward='住院部',grooming='美容区')
terms=dict(window_mullion='窗竖梃',window_transom='窗横梃',air_return_slot='回风口格栅缝',air_return_mount='回风口安装框',seat_arm_support='座椅扶手支架',seat_tapered_leg='座椅锥形支腿',detail_vent_slot='散热槽',vent='通风口',castor='脚轮',castor_mount='脚轮支架',protection_rail='防护栏',sanitary_skirt='卫生踢脚线',seat_arm='座椅扶手',glass_panel='玻璃面板',window_sill='窗台',window_sill_wall='窗下墙',detail_oak_slat='橡木饰条',window_head_wall='窗上墙',corridor_wall='走廊墙体',facade_wall='外墙',inset_luminaire_sleeve='嵌入灯具外框',inset_opal_diffuser='嵌入灯具漫射罩',bottle='瓶体',shelf_runner='搁板导轨',detail_outer_bolt='外侧螺栓',hinge_plate='铰链板',comb_tooth='梳齿',sliding_sash='推拉窗扇',sliding_stile='推拉扇竖框',pipe='管道',support_frame='支撑架',conveyor_slat='输送链板',Worker_Body='工作人员身体',PetHospital_Maya='宠物医院建筑',PharmaWorkshop='制药车间',skin='外皮',skeleton='骨骼',muscles='肌肉',visceral='内脏',DoorSeal='门封条',steel='钢材',grip='握柄',BrushedSteel='拉丝钢材',ServiceTrimSteel='钢制收边',FrameSteel='钢制框架',IsolationRubber='隔振橡胶',ServicePolymer='聚合物',Skirting='踢脚线',glass='玻璃',white='白色饰面',rubber='橡胶',wood='木材',amber='琥珀色饰面',blue='蓝色饰面',red='红色饰面',accent='装饰色',enamel='搪瓷',display='显示屏',pad='衬垫',FrameGraphite='石墨色框架',CounterSolid='实心台面',JoineryCream='乳白色木作')

terms.update(dict(door_lever='门把手',door_push_plate='推门板',jamb_stop='门框止口',suite_coved_skirting='弧形踢脚线',suite_guard='墙面防护条',door_leaf='门扇',frame_head='门框横梁',rebated_jamb='带止口门框',rebated_jambL='左侧带止口门框',threshold='门槛',lettered_external_sign='门外科室标牌',room_sign_back='科室标牌背板',door_transom_wall='门上墙',inner_sign_back='室内标牌背板',lettered_internal_sign='室内标牌',suite_floor='室内地坪',suite_partition='室内隔墙',console_key='控制台按键',tank_leg='罐体支腿',Suite_corridor_partition='走廊隔墙',Suite_facade_wall='外墙',wipeable_splashback='防溅背板',seat_back_frame='靠背框架',seat_back_pad='靠背软垫',seat_pad='座垫',seat_pan='座板',door_front_seal='前门密封条',spray_nozzle='喷淋喷嘴',sample='样品',sample_tray='样品托盘',tunnel_vent='隧道通风口',slide_jamb='滑动门框',ampoule_body='安瓿瓶身',ampoule_neck='安瓿瓶颈',sample_vial='样品瓶',Suite_side_wall='侧墙',handle='把手',door='门扇',detail_flange_fastener='法兰紧固件',detail_drain_slot='排水槽',base='底座',entry_sliding_glazing='入口移门玻璃',glazing_visibility_band='玻璃警示带',sliding_pull='移门拉手',support_feet='支脚',detail_underdeck_reinforcement='台面底部加强筋',tank_baffle='罐内挡板',rack_ampoule='架上安瓿',Suite_ceiling='顶棚',caster_spoke='脚轮轮辐',wheel='车轮',monitor_indicator='监护仪指示灯',console_indicator='控制台指示灯',chamber_side='腔体侧板',door_front_cross='前门横档',door_front_frame='前门门框',door_front_rail='前门导轨',door_rear_seal='后门密封条',outer_entry_wall='入口外墙',deck_end_cap='台板端盖',shelf='搁板',detail_floor_pad='落地垫脚',bay_sign='分区标牌',washer_spray_nozzle='清洗机喷嘴',washer_spray_tip='清洗机喷头',console_column='控制台立柱',console_head='控制台上部组件',console_screen='控制台屏幕',floor='地面',switch='开关',detail_fixed_support_shoe='固定支座',detail_slide_strip='滑条',detail_guide_channel='导向槽',detail_deck_grip='台板握把',controls_button='操作按钮',conveyor_support='输送机支架',rail='导轨',roller='滚轮',roller_bearing='滚轮轴承',cart_tray_guard='推车托盘护栏',cart_tray_rail='推车托盘导轨',mesh_scale_body='秤体',mesh_scale_display='称重显示屏',mesh_scale_platform='称重平台',mesh_scale_post='秤体立柱',mesh_scale_zero='归零按钮',mesh_vet_scale_platform='动物称重平台分区'))
for k,v in dict(instrument_counter='器械台',front_care_station='护理台',front_supply_display='用品展示柜',ward_chart_storage='病历柜',analyzer_counter='分析仪工作台',sterile_storage='无菌物品柜').items():
 for p,q in dict(carcass='柜体',solid_surface='台面',recessed_plinth='内缩底座',drawer='抽屉',pull='拉手',door='柜门').items():terms[k+'_'+p]=v+q
body=dict(ShibaInu='柴犬',cat_LOD0='猫精细层',cat_LOD1='猫简化层',owl_LOD0='鸟类精细层',owl_LOD1='鸟类简化层')
for k,v in dict(Worker='工作人员',Suit='接待人员').items():
 for p,q in dict(Body='躯干',Legs='腿部',Head='头部',Feet='足部').items():body[k+'_'+p]=v+q
texmap=json.loads((work/'贴图路径.json').read_text('utf8'))

def translated(node,record):
 key=node.split('|')[-1]
 leaf=key.split(':')[-1]
 for a in ('displayName','teachingPart','label'):
  if c.attributeQuery(a,node=node,exists=True):
   val=c.getAttr(node+'.'+a)
   if isinstance(val,str) and re.search('[一-龥]',val) and '�' not in val:return val
 label=record['labels'].get(key)
 if label:return label
 if leaf in ('top1','front1','side1','back1') and leaf[:-1] in record['labels']:return record['labels'][leaf[:-1]]
 if leaf.startswith('mesh_vet_scale_platform_'):return '动物称重平台分区'+str(int(leaf.split('_')[-2])+1)
 if leaf in rooms:return rooms[leaf]
 bare=leaf.rstrip('0123456789').rstrip('_')
 prefix,sep,detail=bare.partition('_')
 room=rooms.get(prefix,'') if sep else ''
 term=terms.get(detail if room or prefix=='mat' else bare)
 if term:return room+term+leaf[len(bare):].strip('_')
 if bare=='surface' and node.count('|')>1:
  part=body.get(node.split('|')[-2].split(':')[-1])
  if part:return part+'表面分区'+leaf[len(bare):].strip('_')
 if bare=='foot':return '支脚'+leaf[4:]
 if leaf in body:return body[leaf]
 if re.fullmatch('[一-龥0-9]+',leaf):return leaf
 return ''
def put(node,attr,label,value):
 if not c.attributeQuery(attr,node=node,exists=True):
  c.addAttr(node,ln=attr,nn=label,dt='string')
 c.setAttr(node+'.'+attr,value,type='string')
def build(r):
 source=root/r['source']
 assert digest(source)==r['sha']
 base=folder/r['target']
 assert base.resolve().is_relative_to(work)
 base.parent.mkdir(exist_ok=True,parents=True)
 ma=base.with_suffix('.ma')
 fbx=base.with_suffix('.fbx')
 c.workspace(models.as_posix(),openWorkspace=True)
 load(source)
 c.workspace(folder.as_posix(),openWorkspace=True)
 for file_node in c.ls(type='file'):
  plug=file_node+'.fileTextureName'
  name=texmap[Path(c.getAttr(plug)).name]
  c.setAttr(plug,'材质与纹理/'+name,type='string')
  put(file_node,'deliveryName','交付名称',Path(name).stem+'贴图')
 roots=[n for n in c.ls(assemblies=True,long=True) if n not in ('|persp','|top','|front','|side')]
 paths=source_stats[r['source']]['nodes']
 labels={}
 unresolved=[]
 for node in c.ls(type='transform',long=True):
  if node in ('|persp','|top','|front','|side'):continue
  title=translated(node,r)
  if not title and node in roots and len(roots)==1:title=r['title']
  if title:labels[node]=title
  else:unresolved.append(node)
 for mat in c.ls(materials=True):
  if mat in ('lambert1','standardSurface1','particleCloud1'):continue
  title=translated(mat,r)
  if title:labels[mat]=title+'材质'
  else:unresolved.append(mat)
 for node,title in list(labels.items()):
  if node.startswith('|'):
   for shape in c.listRelatives(node,shapes=True,noIntermediate=True,type='mesh',fullPath=True) or []:
    labels[shape]=title+'网格'
 for node,title in labels.items():
  put(node,'deliveryName','交付名称',title)
  if node.startswith('|') and c.objectType(node,isAType='transform'):put(node,'deliveryNameUtf8','交付名称编码',title.encode('utf8').hex())
 c.file(rename=ma.as_posix())
 c.file(save=True,type='mayaAscii',force=True)
 load(ma)
 for node,title in labels.items():
  assert c.getAttr(node+'.deliveryName')==title,(node,title)
 stat=inspect_scene()
 before=source_stats[r['source']]
 for key in ('counts','bbox','nodes','up','unit'):
  if before[key]!=stat[key]:raise ValueError(('保存后变化',key,[(k,v,stat[key].get(k)) for k,v in before[key].items() if stat[key].get(k)!=v][:2] if isinstance(stat[key],dict) else ''))
 result={'path':r['source'],'target':r['target'],'sha256':digest(ma),'labeledMeshes':sum(n in labels for n in paths),'labels':labels,'unresolved':unresolved}
 try:
  for node in c.ls(type=['transform','mesh','file'],long=True)+c.ls(materials=True):
   for attr in c.listAttr(node,userDefined=True) or []:
    plug=node+'.'+attr
    if c.getAttr(plug,type=True)=='string':
     value=c.getAttr(plug) or ''
     if not value.isascii():
      c.setAttr(plug,'utf8:'+value.encode('utf8').hex(),type='string')
  c.select(roots,replace=True)
  export(fbx)
  load(fbx)
  check=inspect_scene()
  check.update(sha256=digest(fbx))
  result['reimport']=check
  decoded=collections.Counter(bytes.fromhex(c.getAttr(n+'.deliveryNameUtf8')).decode('utf8') for n in c.ls(type='transform',long=True) if c.attributeQuery('deliveryNameUtf8',node=n,exists=True))
  result['lostLabels']=sum((collections.Counter(labels[n] for n in paths if n in labels)-decoded).values())
  result['differences']={k:[stat['counts'][k],check['counts'].get(k)] for k in ('meshes','triangles','uvMeshes','joint','skinCluster','keys','blendShape','animCurve','missingTextures') if stat['counts'][k]!=check['counts'].get(k)}
 except Exception:result['fbxError']=traceback.format_exc()[-550:]
 return result
try:
 report=out/'称重母件复核.jsonl'
 done=set()
 if report.exists():
  done={x["path"] for x in map(json.loads,report.read_text('utf8').splitlines()) if 'error' not in x and 'fbxError' not in x}
 with report.open('a',encoding='utf8') as log:
  for r in plan[int(sys.argv[1]):int(sys.argv[2])]:
   if r['source'] in done:continue
   try:result=build(r)
   except Exception:result={'path':r['source'],'error':traceback.format_exc()[-650:]}
   log.write(json.dumps(result,ensure_ascii=False)+'\n')
   log.flush()
finally:
 maya.standalone.uninitialize()
