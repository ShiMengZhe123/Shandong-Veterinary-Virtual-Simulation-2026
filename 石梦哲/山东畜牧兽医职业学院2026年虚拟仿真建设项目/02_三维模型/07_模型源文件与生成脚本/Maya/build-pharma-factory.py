"""Author industrial teaching cells and compose their original Maya geometry into the factory."""
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import sys

import maya.standalone
maya.standalone.initialize()
from maya import cmds, mel
from maya.api import OpenMaya as om

ROOT=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
WORK=Path(os.environ["HOSPITAL_MAYA_WORK"]).resolve()/"pharma-factory"
DEST=ROOT/"02_三维模型/药物制剂生产技术"
sterile_loading="--sterile-loading" in sys.argv
ROLLBACK=ROOT/"07_测试验收/归档回滚"/("灭菌装卸整改前" if sterile_loading else "第三批动态生产续做前")
for folder in (WORK,DEST,ROLLBACK):
    assert folder.resolve().is_relative_to(ROOT)
    folder.mkdir(parents=True,exist_ok=True)
spec=importlib.util.spec_from_file_location("gltf",Path(__file__).with_name("maya-gltf.py"))
writer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)
name_spec=importlib.util.spec_from_file_location("pharma_display_names",Path(__file__).with_name("pharma_display_names.py"))
display_names=importlib.util.module_from_spec(name_spec)
name_spec.loader.exec_module(display_names)
cmds.loadPlugin("fbxmaya",quiet=True)
cmds.workspace((WORK.parent/"workspace").as_posix(),openWorkspace=True)

PALETTE={
 "floor":((.53,.56,.54),.06,.77,1),"wall":((.83,.82,.75),0,.81,1),
 "steel":((.57,.62,.65),.64,.28,1),"frame":((.055,.11,.13),.24,.53,1),
 "wash":((.035,.33,.31),.33,.33,1),"hot":((.49,.25,.095),.38,.35,1),
 "glass":((.42,.76,.79),.04,.14,.37),"deck":((.18,.22,.23),.31,.66,1),
 "water":((.05,.46,.49),.05,.31,.64),"accent":((.94,.65,.12),.06,.45,1),
 "lamp":((.61,.81,.77),.05,.3,1),"seal":((.032,.058,.062),.1,.68,1),
 "amber":((.46,.185,.043),.05,.27,.82),
}
finishes={key:dict(name=key,linear=value[0],metal=value[1],rough=value[2],alpha=value[3])
          for key,value in PALETTE.items()}
finishes["lamp"]["emission"]=[.09,.24,.20]
FINISH_ALIASES={"floor":"floor","wall":"wall","steel":"steel","frame":"frame","wash":"wash",
 "hot":"hot","glass":"glass","deck":"deck","water":"water","accent":"accent","lamp":"lamp","seal":"seal"}
REPORTS={}
BAYS={"m01":(0,-420),"m02":(-1250,-420),"m03":(1250,-420),"m04":(-1250,340),
      "m05":(1250,340),"m06":(-1250,1100),"m07":(1250,1100)}
FILES={"m01":"安瓿处理工位","m02":"配液过滤工位","m03":"拉丝灌封工位","m04":"灭菌检漏工位",
       "m05":"口服液灌装工位","m06":"冻干工位","m07":"提取浓缩工位"}
ROOM_LABELS={"m01":"安瓿清洗与干燥灭菌","m02":"配液与过滤","m03":"拉丝灌封","m04":"灭菌与检漏",
             "m05":"口服液灌装","m06":"冷冻干燥","m07":"中药提取与浓缩"}
MOTIONS={"rotate":("rotation",1,math.pi),"lift":("translation",1,.12),
         "travel":("translation",0,.43),"slide":("translation",0,.34),
         "liquid":("scale",1,.56),"pulse":("scale",1,.15),
         "cabinet_front":("translation",0,-1.78),"cabinet_rear":("translation",0,-1.78),
         "freeze_door":("translation",0,-1.64),"roller":("rotation",2,math.pi),
         "sterile_rack":("translation",2,[-1.18,-2.36])}
DOOR_MOTIONS={"cabinet_front","cabinet_rear","freeze_door"}
CHAMBERS={
    "autoclave":("灭菌检漏柜",246,True),
    "lyophilizer":("冷冻干燥机箱体",249,False),
}
STERILE_CART_AXLES=(-17,0,17)
STERILE_RAIL_X=(-26,26)
STERILE_RAIL_HEIGHT=90

class Workshop:
    def __init__(self):
        cmds.file(new=True,force=True)
        cmds.currentUnit(linear="cm",time="film")
        cmds.upAxis(axis="y")
        self.root=cmds.group(empty=True,name="PharmaWorkshop")
        self.materials={}
        self.parts=[]
        for key,(color,metal,rough,alpha) in PALETTE.items():
            shade=cmds.shadingNode("standardSurface",asShader=True,name=key+"_Mat")
            cmds.setAttr(shade+".baseColor",*color,type="double3")
            cmds.setAttr(shade+".metalness",metal)
            cmds.setAttr(shade+".specularRoughness",rough)
            if alpha<1:cmds.setAttr(shade+".opacity",alpha,alpha,alpha,type="double3")
            group=cmds.sets(renderable=True,noSurfaceShader=True,empty=True,name=key+"_SG")
            cmds.connectAttr(shade+".outColor",group+".surfaceShader")
            self.materials[key]=group
        self.parent=self.root
        self.station=None
        self.z=-195
        self.colliders=[]
        self.motions=[]
    def group(self,id):
        self.station=id
        self.parent=cmds.group(empty=True,name=id,parent=self.root)
        return self.parent
    def tag(self,node,label,material,position,part=None,motion=None,cover=False,solid=False):
        node=cmds.parent(node,self.parent)[0]
        cmds.xform(node,ws=True,t=position)
        shape=cmds.listRelatives(node,shapes=True,fullPath=True)[0]
        data=dict(exportName=node.rsplit("|",1)[-1],label=label)
        if self.station:data["station"]=self.station
        if part:data["part"]=part
        if cover:data["cover"]=True
        if solid:data["solid"]=True
        if motion:
            data["motion"]=motion
            if motion in DOOR_MOTIONS:
                attr,amount="translateX",MOTIONS[motion][2]*100
                data["travelX"]=MOTIONS[motion][2]
                if motion!="cabinet_rear":
                    position=(position[0]+amount,position[1],position[2])
                    cmds.xform(node,ws=True,t=position)
                    amount=-amount
                else:
                    data["travelX"]=MOTIONS[motion][2]
            elif motion=="sterile_rack":
                attr,amount="translateZ",-118
            else:
                attr,amount={"rotate":("rotateY",180),"lift":("translateY",12),"travel":("translateX",50),
                             "slide":("translateX",40),"liquid":("scaleY",.6),"pulse":("scaleY",.28),
                             "roller":("rotateZ",180)}[motion]
            start=cmds.getAttr(node+"."+attr)
            final=start+2*amount if motion=="sterile_rack" else start
            for frame,value in ((1,start),(25,start+amount),(49,final)):
                cmds.setKeyframe(node,attribute=attr,time=frame,value=value)
                if motion=="sterile_rack":
                    cmds.keyTangent(node,attribute=attr,time=(frame,frame),inTangentType="linear",outTangentType="linear")
            self.motions.append(data["exportName"])
        cmds.sets(shape,e=True,forceElement=self.materials[material])
        for key,val in (("hospitalFinish",material),("hospitalData",json.dumps(data,ensure_ascii=False))):
            cmds.addAttr(shape,longName=key,dataType="string")
            cmds.setAttr(shape+"."+key,val,type="string")
        self.parts.append(shape)
        return node
    def box(self,name,position,dimensions,material,label=None,**data):
        w,h,d=dimensions
        node=cmds.polyCube(name=name,w=w,h=h,d=d,ch=False)[0]
        if min(dimensions)>6 and material not in ("floor","wall"):
            cmds.polyBevel3(node+".e[*]",offset=min(1.6,min(dimensions)*.12),segments=2,
                            offsetAsFraction=False,ch=False)
        return self.tag(node,label or name,material,position,**data)
    def cyl(self,name,position,radius,height,material,label=None,axis=(0,1,0),**data):
        node=cmds.polyCylinder(name=name,r=radius,h=height,ax=axis,sx=24,ch=False)[0]
        return self.tag(node,label or name,material,position,**data)
    def pipe(self,start,end,radius=4,material="steel"):
        vector=om.MVector(*(b-a for a,b in zip(start,end)))
        center=tuple((a+b)/2 for a,b in zip(start,end))
        self.cyl("pipe",center,radius,vector.length(),material,"卫生管段",axis=tuple(vector.normal()))
    def valve(self,x,y,z):
        self.cyl("valve_body",(x,y,z),8,18,"steel","模拟阀体",axis=(1,0,0))
        self.cyl("valve_stem",(x,y+11,z),3,14,"steel","阀杆")
        self.box("valve_grip",(x,y+20,z),(19,4,8),"accent","阀柄")
    def support(self,x,z,width,depth):
        for dx in (-width*.42,width*.42):
            for dz in (-depth*.40,depth*.40):
                self.cyl("foot",(x+dx,8,z+dz),5,16,"seal","调平支脚")
        self.box("support_frame",(x,24,z),(width,20,depth),"frame","机架")
    def console(self,x,z):
        self.support(x,z,64,43)
        self.box("console_column",(x,60,z),(28,63,27),"steel","控制台支柱")
        self.box("console_head",(x,108,z),(65,43,34),"wash","控制器壳体")
        self.box("console_screen",(x,114,z+18),(47,23,3),"lamp","教学屏幕",part="screen")
        for i,key in enumerate(("wash","accent","hot")):
            self.cyl("console_key",(x-15+i*15,98,z+19),4,4,key,"面板按钮",axis=(0,0,1))
    def tank(self,x,z,radius=50,height=140):
        for a in range(0,360,90):
            angle=math.radians(a)
            self.cyl("tank_leg",(x+radius*.70*math.cos(angle),23,z+radius*.70*math.sin(angle)),5,46,"steel","支腿")
        self.cyl("tank_body",(x,40+height/2,z),radius,height,"steel","罐体夹套",cover=True)
        self.cyl("tank_ring",(x,40+height,z),radius+3,6,"wash","上盖法兰",cover=True)
        self.cyl("tank_lid",(x,46+height,z),radius-2,9,"steel","上盖",cover=True)
        self.cyl("agitator_motor",(x,65+height,z),15,29,"frame","搅拌驱动器")
        self.cyl("agitator_shaft",(x,50+height*.46,z),3,height*.78,"steel","搅拌轴")
        self.box("agitator_blade",(x,54+height*.39,z),(radius*1.23,5,15),"accent","搅拌桨",motion="rotate")
        self.cyl("agitator_hub",(x,60+height*.39,z),7,12,"steel","搅拌桨轮毂",motion="rotate")
        for side in (-1,1):
            self.box("tank_baffle",(x+side*(radius-8),62+height*.46,z),(4,height*.57,14),"steel","罐内挡板")
        self.cyl("shaft_seal",(x,52+height,z),20,6,"seal","驱动轴密封座")
        self.cyl("process_liquid",(x,69,z),radius-8,36,"water","模拟液位",motion="liquid")
        self.cyl("sight_tube",(x+radius*.69,105,z+radius*.73),6,72,"glass","液位观察管")
        self.cyl("tank_port",(x+radius+6,52,z),8,16,"wash","出料法兰",axis=(1,0,0))
    def bench(self,x,z,inspection=False):
        self.support(x,z,107,56)
        self.box("bench_cabinet",(x,57,z),(106,48,54),"wash","工作台柜体")
        self.box("bench_surface",(x,85,z),(118,8,66),"steel","检查台面")
        for i in range(3):
            self.box("sample_tray",(x-36+i*36,92,z),(29,4,39),"frame","抽检托盘")
            self.cyl("sample",(x-36+i*36,102,z),6,16,"amber" if inspection else "glass","教学样本")
        self.box("sample_lamp",(x,118,z-26),(77,5,7),"lamp","检查照明")
    def conveyor(self,x,z,width=245,amber=False):
        self.support(x,z,width,56)
        self.box("belt",(x,72,z),(width,15,55),"deck","输送网带")
        for side in (-1,1):
            self.box("rail",(x,94,z+side*29),(width,5,4),"steel","两侧导轨")
            self.cyl("roller",(x+side*(width/2-6),73,z),10,61,"steel","输送滚轮",axis=(0,0,1),motion="roller")
            self.cyl("roller_bearing",(x+side*(width/2-6),73,z+32),14,9,"frame","滚轮轴承座",axis=(0,0,1))
        for offset in range(-int(width/2)+15,int(width/2)-25,17):
            self.cyl("bottle",(x+offset,90,z),4.3 if amber else 3.3,16,
                     "amber" if amber else "glass","料瓶",motion="travel")
            self.cyl("mouth",(x+offset,102,z),2.8,8,"steel" if amber else "glass","瓶口",motion="travel")
    def chamber(self,x,z,width,pass_through):
        self.support(x,z,width,132)
        self.box("chamber_bottom",(x,56,z),(width,39,133),"steel","承载底盘")
        self.box("chamber_top",(x,206,z),(width,21,140),"wash","箱体顶盖")
        for side in (-1,1):
            self.box("chamber_side",(x+side*(width/2-8),136,z),(15,121,139),"steel","双层箱体侧板",cover=True)
            for level in (90,117,144,171):
                self.box("shelf_runner",(x+side*(width/2-30),level,z),(13,4,108),"steel","不锈钢托盘导轨")
        self.chamber_door(x,z,1,"cabinet_front" if pass_through else "freeze_door")
        if pass_through:
            self.chamber_door(x,z,-1,"cabinet_rear")
            self.loading_rails(x,z-68,z+68,"rack_rail_chamber")
            for side in (-1,1):
                self.pipe((x+side*64,186,z-47),(x+side*64,186,z+48),3,"steel")
                for offset in (-40,-10,20,43):
                    self.cyl("spray_nozzle",(x+side*64,180,z+offset),3.2,8,"accent","教学喷淋喷嘴")
        else:
            self.box("chamber_rear",(x,136,z-66),(width-25,121,8),"steel","箱体固定后板",cover=True)
            for level in (100,124,148,172):
                self.pipe((x-67,level,z-55),(x+67,level,z-55),3)
            self.cyl("vacuum_flange",(x+62,178,z-72),9,9,"wash","真空连接法兰",axis=(0,0,1))

    def loading_rails(self,x,start,end,name):
        for dx in STERILE_RAIL_X:
            self.box(name,(x+dx,STERILE_RAIL_HEIGHT-2,(start+end)/2),
                     (8,4,end-start),"steel","载架轮轨",part="sterile_rail")

    def docking_carriage(self,x,z,start,end,side):
        self.loading_rails(x,start,end,"rack_rail_"+side)
        self.box("dock_"+side+"_table",(x,83,z),(73,8,end-start-4),"steel","对接转运车平台")
        self.box("dock_"+side+"_base",(x,25,z),(71,8,end-start-13),"frame","转运车底架")
        for dx in (-28,28):
            for dz in (-23,23):
                self.box("dock_"+side+"_post",(x+dx,55,z+dz),(6,54,6),"steel","转运车支柱")
                self.cyl("dock_"+side+"_caster",(x+dx,8,z+dz),8,5,"seal","锁止脚轮",axis=(1,0,0))
        self.box("dock_"+side+"_latch",(x+39,87,z),(8,10,16),"accent","已对接的机械锁扣")

    def loading_rack(self,x,z):
        props={"motion":"sterile_rack","part":"sterile_rack"}
        self.box("rack_base",(x,105,z),(70,8,43),"frame","入柜载架基座",**props)
        for dx in STERILE_RAIL_X:
            for dz in STERILE_CART_AXLES:
                self.cyl("rack_wheel",(x+dx,STERILE_RAIL_HEIGHT+6,z+dz),6,5,"frame","载架滚轮",axis=(1,0,0),
                         motion="sterile_rack",part="sterile_wheel")
        for dx in (-31,31):
            for dz in (-18,18):
                self.box("rack_post",(x+dx,121,z+dz),(4,28,4),"steel","载架立柱",**props)
        self.box("rack_tray",(x,127,z),(64,4,40),"steel","安瓿装载托盘",**props)
        for dx in (-20,-10,0,10,20):
            for dz in (-9,9):
                self.cyl("rack_ampoule",(x+dx,134,z+dz),2.9,10,"glass","安瓿教学样件",**props)

    def chamber_door(self,x,z,side,motion):
        face=z+side*75
        travel=abs(MOTIONS[motion][2])*100
        part="door_front" if side>0 else "door_rear"
        for level in (77,195):
            self.box(part+"_rail",(x-travel*.5,level,face+side*5),(160+travel,5,8),"frame","门体平移导轨")
        for offset in (-76,76):
            self.box(part+"_seal",(x+offset,135,face-side*8),(5,111,4),"seal","箱口纵向密封")
        for level in (81,189):
            self.box(part+"_seal",(x,level,face-side*8),(152,5,4),"seal","箱口横向密封")
        for offset in (-59,59):
            self.box(part+"_frame",(x+offset,136,face),(41,112,9),"wash","可移动门体侧板",
                     part=part,motion=motion,cover=True)
        for level in (92,180):
            self.box(part+"_cross",(x,level,face),(78,24,9),"steel","可移动门框",
                     part=part,motion=motion,cover=True)
        self.box(part+"_window",(x,136,face),(78,64,5),"glass","门体观察窗",
                 part=part,motion=motion,cover=True)
        self.box(part+"_handle",(x+65,137,face+side*8),(8,31,5),"steel","门体操作把手",
                 part=part,motion=motion,cover=True)
    def shell(self):
        self.station=None; self.parent=self.root
        self.box("industrial_floor",(0,-6,50),(1200,12,900),"floor","洁净教学地面")
        self.box("back_wall",(0,150,-394),(1200,300,15),"wall","暖白墙面",solid=True)
        for side in (-1,1):
            self.box("side_partition",(side*596,147,26),(12,294,824),"wall","车间隔断",solid=True)
            self.box("guide_line",(side*514,.14,95),(4,.28,690),"accent","步行边线")
            self.box("skirt",(side*586,13,26),(5,24,820),"steel","卫生踢脚线")
        for x in (-420,-210,0,210,420):
            self.box("industrial_light",(x,289,-95),(138,8,171),"lamp","工业照明")
        for x in (-360,0,360):
            self.box("observer_glass",(x,162,-380),(310,108,4),"glass","观察玻璃")
        self.pipe((-500,258,-335),(500,258,-335),11)
        for x in (-480,-240,0,240,480):
            self.box("duct_hanger",(x,276,-335),(5,28,29),"steel","通风支架")

def stage():
    cmds.currentTime(1)
    cmds.fileInfo("scope","药物制剂教学方案级。设备外型、洁净分区及工艺参数待校方审核。")

def export(workshop,label,metadata):
    display_names.label_maya_shapes(cmds,workshop.parts,metadata.get("module",""))
    stage()
    stem=WORK/label
    cmds.file(rename=stem.with_suffix(".ma").as_posix())
    cmds.file(save=True,type="mayaAscii",force=True)
    cmds.select(workshop.root,r=True)
    mel.eval("FBXResetExport")
    mel.eval("FBXExportBakeComplexAnimation -v true")
    mel.eval("FBXExportBakeComplexStart -v 1")
    mel.eval("FBXExportBakeComplexEnd -v 49")
    mel.eval('FBXExport -f "'+stem.with_suffix(".fbx").as_posix()+'" -s')
    motions={**MOTIONS,"cabinet_front":("translation",0,1.78),"freeze_door":("translation",0,1.64)}
    report=writer.export_glb(cmds,om,workshop.parts,stem.with_suffix(".glb"),finishes,
                             {**metadata,"unit":"m","motionNodes":workshop.motions,"deviceMotions":motions})
    cmds.file(stem.with_suffix(".ma").as_posix(),open=True,force=True,executeScriptNodes=False)
    source_count=count()
    cmds.file(new=True,force=True)
    cmds.file(stem.with_suffix(".fbx").as_posix(),i=True,typ="FBX",executeScriptNodes=False)
    assert source_count==count()==report["meshCount"],(label,source_count,count(),report)
    REPORTS[label]={**report,"fbxMeshes":source_count,"motionNodes":len(workshop.motions)}

def count():
    return sum(not cmds.getAttr(n+".intermediateObject") for n in cmds.ls(type="mesh",long=True))

def import_chamber(w,station,x,z):
    label=CHAMBERS[station][0]
    nodes=cmds.file((WORK/(label+".ma")).as_posix(),i=True,namespace=station+"_source",
                    returnNewNodes=True,executeScriptNodes=False)
    prefix=station+"_source:"
    root=next(node for node in nodes if node.rsplit("|",1)[-1]==prefix+"PharmaWorkshop")
    instance=cmds.parent(root,w.parent,relative=True)[0]
    cmds.setAttr(instance+".translateX",x)
    cmds.setAttr(instance+".translateZ",z)
    for shape in cmds.listRelatives(instance,ad=True,type="mesh",fullPath=True) or []:
        w.parts.append(shape)
        extras=json.loads(cmds.getAttr(shape+".hospitalData"))
        if extras.get("motion"):
            w.motions.append(extras["exportName"])

def module_two(w):
    w.group("tank_concentrate");w.tank(-365,-201,57,146)
    w.group("pump_filter")
    w.support(-133,-203,131,96)
    for off in (-30,25):
        w.cyl("filter_shell",(-133+off,117,-203),18,135,"steel","过滤器壳体",cover=True)
        w.cyl("filter_core",(-133+off,110,-203),10,103,"water","滤芯观察",motion="pulse")
        w.cyl("filter_lid",(-133+off,186,-203),21,8,"wash","过滤器法兰")
    w.cyl("pump",(-127,56,-160),20,36,"wash","输送泵",axis=(1,0,0),motion="rotate")
    w.valve(-178,54,-160)
    w.valve(-25,54,-160)
    for a,b in [((-302,54,-201),(-202,54,-201)),((-202,54,-201),(-202,54,-160)),((-202,54,-160),(-127,54,-160)),
                ((-111,54,-160),(26,54,-160)),((26,54,-160),(26,54,-201))]:
        w.pipe(a,b)
    w.group("tank_dilute");w.tank(103,-201,69,159)
    w.group("qc_station");w.bench(329,-189)
    w.console(452,-198)
def module_three(w):
    w.group("feed_line");w.conveyor(-347,-193,190)
    w.group("seal_machine");w.support(-35,-201,204,138)
    w.box("sealer_base",(-35,62,-201),(204,58,128),"wash","灌封机底座")
    w.box("sealer_cap",(-35,190,-201),(207,23,131),"frame","灌封机上盖")
    for off in (-98,98):
        w.box("sealer_post",(-35+off,139,-201),(11,91,127),"steel","防护框架")
    w.box("sealer_guard",(-35,138,-135),(181,84,4),"glass","透明防护窗",cover=True)
    w.box("sealer_drive_beam",(-35,174,-203),(178,9,40),"steel","封口机构传动梁")
    w.box("sealer_slide_track",(-35,163,-194),(153,5,17),"frame","封口头导向梁")
    for i in range(5):
        w.cyl("seal_jaw",(-89+i*24,136,-194),7,37,"hot","拉丝头",motion="lift")
        w.cyl("seal_guide",(-89+i*24,154,-194),8.4,9,"steel","拉丝导套")
    w.group("filling_head")
    for i in range(5):
        w.cyl("fill_needle",(-105+i*26,146,-168),2.6,50,"steel","灌装针",motion="lift")
    w.console(149,-190)
    w.group("qc_station");w.conveyor(257,-210,205);w.bench(435,-190)
def module_four(w):
    w.group("autoclave");import_chamber(w,"autoclave",-257,-221)
    w.box("cycle_indicator",(-257,203,-148),(99,9,3),"lamp","柜体循环指示灯",motion="pulse")
    w.group("sterilizer_cart")
    w.box("cart_base",(-57,25,-183),(94,14,72),"frame","灭菌托盘车底架")
    for x in (-99,-15):
        for z in (-214,-152):
            w.box("cart_post",(x,68,z),(5,84,5),"steel","托盘车承重立柱")
    for x in (-94,-20):
        for z in (-207,-159):
            w.cyl("cart_wheel",(x,10,z),10,6,"seal","带锁止脚轮",axis=(1,0,0))
    for y in (51,77,103):
        w.box("cart_tray",(-57,y,-183),(75,5,58),"steel","可抽取灭菌托盘")
        for x in (-96,-18):
            w.box("cart_tray_rail",(x,y-4.5,-183),(3,4,58),"frame","托盘承托导轨")
            w.box("cart_tray_guard",(x,y+6,-183),(3,7,52),"steel","托盘侧向限位")
        for z in (-214,-152):
            w.box("cart_tray_stop",(-57,y+6,z),(75,7,4),"steel","托盘防滑限位")
    for x in (-99,-15):
        w.box("cart_handle_arm",(x,110,-144.5),(5,5,15),"steel","扶手连接臂")
    w.box("cart_handle_grip",(-57,110,-137),(84,6,6),"frame","双手推车扶手",part="cart_handle")
    w.box("cart_lock_pedal",(-94,19,-145),(18,5,12),"accent","脚轮锁止踏板")
    w.group("sterilizer_dock")
    w.docking_carriage(-257,-103,-139,-67,"front")
    w.docking_carriage(-257,-339,-373,-302,"rear")
    w.loading_rack(-257,-103)
    w.group("autoclave_controls");w.console(103,-205)
    w.cyl("service_riser_base",(49,20,-233),9,8,"frame","公用工程立管底座")
    w.cyl("service_riser",(49,91,-233),4,134,"steel","控制台公用工程立管")
    for y in (67,111,155):
        w.pipe((49,y,-233),(92,y,-233))
        w.cyl("service_branch_collar",(49,y,-233),7,7,"wash","公用工程分配接头",axis=(1,0,0))
    w.group("inspection_table");w.bench(327,-198,True)
def module_five(w):
    w.group("bottle_feed");w.conveyor(-320,-201,244,True)
    w.group("oral_filler");w.support(-34,-205,180,129)
    w.box("fill_base",(-34,67,-205),(180,62,124),"wash","灌装机底座")
    w.pipe((-106,184,-199),(40,184,-199),5)
    w.box("fill_crosshead",(-40,178,-199),(149,8,31),"steel","灌装头托架")
    for i in range(4):
        w.cyl("oral_filling_head",(-95+i*36,156,-199),5,48,"steel","多头灌装喷嘴",motion="lift")
        w.cyl("oral_head_guide",(-95+i*36,174,-199),8,11,"frame","灌装喷嘴导套")
    w.box("filler_guard",(-34,149,-139),(176,96,3),"glass","灌装防护罩",cover=True)
    w.console(82,-203)
    w.group("capper");w.support(211,-204,148,116)
    w.cyl("capper_rotary_table",(211,83,-204),62,22,"steel","轧盖转盘",motion="rotate")
    w.cyl("capper_head",(211,145,-204),34,48,"wash","轧盖头",motion="lift")
    w.cyl("capper_shaft",(211,177,-204),7,25,"steel","轧盖头驱动轴",motion="lift")
    w.box("capper_bridge",(211,190,-216),(112,11,49),"steel","轧盖头支撑梁")
    for off in (-49,49):w.cyl("capper_column",(211+off,119,-233),6,123,"steel","导向柱")
    w.group("qc_station");w.bench(411,-195,True)
def module_six(w):
    w.group("lyophilizer");import_chamber(w,"lyophilizer",-213,-218)
    w.group("shelf_stack")
    for i in range(4):
        w.box("lyo_shelf",(-213,91+i*20,-212),(152,3,84),"steel","冻干搁板",motion="lift")
        for x in (-250,-213,-176):w.cyl("sample_vial",(x,97+i*20,-211),4,10,"glass","教学样瓶")
    w.group("lyophilizer_controls");w.console(40,-209)
    w.support(271,-215,190,128)
    w.cyl("vacuum_pump",(245,89,-208),32,85,"wash","真空泵外观",axis=(1,0,0),motion="rotate")
    w.cyl("condenser",(305,136,-224),45,153,"steel","冷凝箱外观",cover=True)
    w.cyl("condenser_window",(305,143,-175),27,6,"glass","冷凝观察窗",axis=(0,0,1))
    w.pipe((95,147,-229),(305,147,-229),6)
def module_seven(w):
    w.group("extractor");w.tank(-389,-220,60,170)
    w.group("extractor_controls");w.console(-279,-190)
    w.group("filter_vessel")
    w.support(-167,-203,84,78)
    w.cyl("extract_filter",(-167,122,-203),30,148,"steel","提取液过滤器外壳",cover=True)
    w.cyl("extract_filter_core",(-167,114,-203),19,125,"wash","内部滤芯",motion="pulse")
    w.pipe((-328,55,-220),(-167,55,-203))
    w.valve(-253,55,-212)
    w.group("holding_tank");w.tank(-50,-220,45,101)
    w.pipe((-137,55,-203),(-96,55,-220))
    w.group("evaporator");w.tank(120,-223,57,175)
    w.pipe((-5,57,-220),(65,57,-223))
    w.valve(37,57,-222)
    w.cyl("evaporator_separator",(155,231,-241),14,47,"steel","蒸汽分离观察构件",cover=True)
    w.group("evaporator_controls");w.console(236,-187)
    w.group("qc_station");w.bench(395,-202,True)

chambers_only="--chambers" in sys.argv
mechanics_only="--mechanics" in sys.argv
if not mechanics_only:
    for station,(label,width,pass_through) in CHAMBERS.items():
        if sterile_loading and station!="autoclave":
            continue
        w=Workshop();w.group(station);w.chamber(0,0,width,pass_through)
        export(w,label,{"module":station,"sourceKind":"device"})
for module,build in zip(tuple(FILES)[1:],(module_two,module_three,module_four,module_five,module_six,module_seven)):
    if sterile_loading and module!="m04":
        continue
    if chambers_only and module not in ("m04","m06"):
        continue
    if mechanics_only and module in ("m04","m06"):
        continue
    w=Workshop();w.shell();build(w)
    export(w,FILES[module],{"module":module,"bounds":[-5.7,5.7,-3.6,4.72],"spawn":[0,1.63,3.45]})

w=Workshop()
w.box("factory_floor",(0,-7,300),(4040,14,2790),"floor","全厂教学地面")
w.box("factory_back",(0,173,-1090),(4020,347,22),"wall","工厂外墙",solid=True)
for side in (-1,1):
    w.box("factory_side",(side*2008,173,300),(20,347,2790),"wall","工厂外墙",solid=True)
    w.box("entry_wing_plinth",(side*1160,43,1689),(1690,86,19),"wall","入口侧立面下墙",solid=True)
    w.box("entry_wing_band",(side*1160,294,1689),(1690,105,19),"wall","入口上部立面",solid=True)
    for x in range(430,1971,220):
        w.box("facade_mullion",(side*x,163,1689),(13,160,15),"frame","玻璃立柱",solid=True)
    for x in range(540,1951,220):
        w.box("facade_window",(side*x,163,1689),(207,158,5),"glass","大厅外窗",solid=True)
    for z in (-880,-610,-340,-70,200,470,740,1010,1280,1530):
        w.box("window",(side*1995,224,z),(4,124,183),"glass","外立面玻璃")
    w.box("walkway",(side*360,.22,290),(5,.44,2630),"accent","中央教学走道线")
for x in range(-1750,1751,350):
    w.box("truss",(x,337,300),(12,20,2760),"frame","工业屋架")
    for z in (-850,-250,350,950,1520):w.box("factory_light",(x,323,z),(162,8,67),"lamp","工业照明")
w.box("entry_header",(0,300,1689),(650,75,30),"wash","工厂入口门楣")
w.box("roof_shell",(0,352,300),(4040,24,2790),"frame","工厂屋面")
w.box("entry_canopy",(0,273,1765),(660,14,174),"steel","入口雨棚")
w.box("arrival_forecourt",(0,-9,1920),(4250,14,455),"floor","入口广场")
for side in (-1,1):
    w.box("entry_threshold",(side*300,2,1770),(7,4,236),"accent","入口导向线")
for x in (-1300,-950,950,1300):
    w.box("planter",(x,22,1835),(232,44,60),"frame","入口花池",solid=True)
    w.box("planting_bed",(x,47,1835),(216,8,49),"wash","花池绿化")
w.box("reception_desk",(0,54,1430),(420,108,89),"wash","接待与导览台",solid=True)
w.box("reception_counter",(0,111,1430),(433,6,100),"steel","接待台面")
for side in (-1,1):
    w.box("locker_base",(side*702,12,1460),(298,24,71),"frame","更衣柜底座",solid=True)
    w.box("locker",(side*702,101,1460),(298,165,68),"steel","更衣设施",solid=True)
    for i in range(6):
        x=side*702-122+i*49
        w.box("locker_door",(x,103,1495),(43,143,3),"wash","更衣柜门")
        w.box("locker_handle",(x+12,109,1500),(3,18,5),"steel","柜门把手")
    w.pipe((side*1910,300,-880),(side*1910,300,1445),15)
for module,(x,z) in BAYS.items():
    w.station=module
    w.parent=cmds.group(empty=True,name="Bay_"+module,parent=w.root)
    w.box("bay_sign",(x,244,z-326),(421,77,8),"wash",ROOM_LABELS[module],part="sign")
    for offset in (-475,475):
        w.box("observation_post",(x+offset,112,z-307),(9,222,9),"frame","隔断框",solid=True)
    for offset in (-305,0,305):
        w.box("observation_glass",(x+offset,117,z-307),(292,191,5),"glass","工位观察隔断",solid=True)
    source_folder=WORK if FILES[module] in REPORTS else DEST
    src=source_folder/(FILES[module]+".ma")
    imported=cmds.file(src.as_posix(),i=True,namespace=module,returnNewNodes=True,executeScriptNodes=False)
    candidates=[node for node in imported if cmds.nodeType(node)=="transform" and
                node.rsplit("|",1)[-1] in (module+":PharmaWorkshop",module+":AmpouleTeachingStation")]
    assert len(candidates)==1,(module,candidates)
    assembly=cmds.parent(candidates[0],w.parent)[0]
    cmds.setAttr(assembly+".translateX",x)
    cmds.setAttr(assembly+".translateZ",z)
    for shape in cmds.listRelatives(assembly,ad=True,type="mesh",fullPath=True) or []:
        if cmds.getAttr(shape+".intermediateObject"):continue
        extras=json.loads(cmds.getAttr(shape+".hospitalData"))
        if not extras.get("station"):
            cmds.delete(cmds.listRelatives(shape,p=True,f=True)[0])
            continue
        extras["exportName"]=module+"_"+extras["exportName"]
        extras["bay"]=module
        if module=="m01":extras["label"]=extras.get("label",extras["exportName"])
        cmds.setAttr(shape+".hospitalData",json.dumps(extras,ensure_ascii=False),type="string")
        w.parts.append(shape)
w.station=None
w.parent=w.root
export(w,"虚拟制药工厂",{"module":"factory","bounds":[-19.8,19.8,-10.6,16.5],"spawn":[0,1.63,16.15],
                       "bays":{key:[x*.01,z*.01] for key,(x,z) in BAYS.items()}})
for label in (() if "--stage-only" in sys.argv else REPORTS):
    for ext in (".ma",".fbx",".glb"):
        target=(DEST/label).with_suffix(ext)
        if target.exists():
            backup=ROLLBACK/target.name
            if not backup.exists():shutil.copy2(target,backup)
        os.replace((WORK/label).with_suffix(ext),target)
(WORK/"export.json").write_text(json.dumps(REPORTS,ensure_ascii=False,indent=2),encoding="utf-8")
print(REPORTS,flush=True)
maya.standalone.uninitialize()

