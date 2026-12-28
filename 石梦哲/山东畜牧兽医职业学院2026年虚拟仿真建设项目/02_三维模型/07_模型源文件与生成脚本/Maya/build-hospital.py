"""Native Maya project for the hospital shell and phased architectural modules."""
import hashlib
import importlib.util
import runpy
import json
import math
import os
from pathlib import Path
import random
import shutil
import struct
import sys
import zlib

import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds, mel
from maya.api import OpenMaya as om

ROOT=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
WORK=Path(os.environ["HOSPITAL_MAYA_WORK"]).resolve()
EVIDENCE=Path(os.environ["HOSPITAL_MAYA_EVIDENCE"]).resolve()
APP=ROOT/"01_软件系统/宠物医院漫游虚拟仿真"
MODELS=ROOT/"02_三维模型"
SHELL=MODELS/"01_医院建筑与公共空间/Maya整改"
ROOMS=MODELS/"02_十一科室场景/Maya整改"
MAPS=MODELS/"05_材质与纹理/Maya整改"
OUTPUT=APP/"web/assets/maya"
UPDATE_ROOMS={"reception","pharmacy","lab","tcm","surgery"}
REPOSITION_SCALE=sys.argv[1:]==["--reposition-reception-scale"]
REFINE_WINDOWS=sys.argv[1:]==["--refine-window-glazing"]
VERIFY_EXCHANGE=sys.argv[1:]==["--verify-room-exchanges"]
FIT_DOORS=sys.argv[1:]==["--fit-doors"]
SYNC_DOOR_GRIPS=sys.argv[1:]==["--sync-door-grips"]
WARD_CARE=sys.argv[1:]==["--ward-care"]
SCENE_ACTORS=sys.argv[1:2]==["--scene-actors"]
ACTOR_ROOM_FILTER=set(sys.argv[2:]) if SCENE_ACTORS else set()
RECEPTION_LAYOUT=sys.argv[1:]==["--reception-layout"]
RECEPTION_TRAFFIC=sys.argv[1:]==["--reception-traffic-layout"]
RECEPTION_CABINET_X=-208
FIXTURE_MODE=sys.argv[1] if len(sys.argv)>=2 and sys.argv[1] in {
    "--bind-fixtures","--sync-fixtures","--verify-fixture-sync","--refine-pharmacy-plinth"} else None
REFINE_PHARMACY=FIXTURE_MODE=="--refine-pharmacy-plinth"
PHARMACY_TARGETS=("药品展示柜","Hospital-Maya","Hospital-Assembled","pharmacy","pharmacy-Assembled")
PHARMACY_BATCH=[("药品展示柜" if arg=="display-cabinet" else arg) for arg in sys.argv[2:]] if REFINE_PHARMACY else []
if PHARMACY_BATCH and (len(PHARMACY_BATCH)!=1 or PHARMACY_BATCH[0] not in (*PHARMACY_TARGETS,"--publish-staged")):
    raise ValueError(("无效的药房同步选项",PHARMACY_BATCH))
PHARMACY_STAGE_ONLY=bool(PHARMACY_BATCH and PHARMACY_BATCH[0]!="--publish-staged")
PHARMACY_PUBLISH=PHARMACY_BATCH==["--publish-staged"]
INCREMENTAL=sys.argv[1:] in (["--refresh-room-fixtures"],["--reposition-reception-scale"],
    ["--refine-window-glazing"],["--verify-room-exchanges"],["--fit-doors"]) or FIXTURE_MODE is not None or WARD_CARE or SCENE_ACTORS or RECEPTION_LAYOUT or RECEPTION_TRAFFIC or SYNC_DOOR_GRIPS
for path in (SHELL,ROOMS,MAPS,OUTPUT):
    assert path.resolve().is_relative_to(ROOT)
    path.mkdir(parents=True,exist_ok=True)

spec=importlib.util.spec_from_file_location("maya_gltf",Path(__file__).with_name("maya-gltf.py"))
writer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)
exchange_spec=importlib.util.spec_from_file_location("exchange",Path(__file__).with_name("restore-exchange-materials.py"))
exchange=importlib.util.module_from_spec(exchange_spec)
exchange_spec.loader.exec_module(exchange)
manifest=json.loads((APP/"web/asset_manifest.json").read_bytes())
rooms=manifest["rooms"]
cmds.workspace((WORK/"workspace").as_posix(),openWorkspace=True)
cmds.file(new=True,force=True)
cmds.currentUnit(linear="cm")
cmds.upAxis(axis="y")
cmds.loadPlugin("fbxmaya",quiet=True)
cmds.fileInfo("delivery","Pet hospital concept model; physical dimensions pending verification")
materials={}
finish_inputs={}
parts=[]
colliders=[]
portals={}
animated=[]
sections={}
current="public"
root=cmds.group(empty=True,name="PetHospital_Maya")
left,right,rear,front=-300,2700,-800,1200
hall_n,hall_s=-200,500
height=315
thickness=17.0
opening=178
door_height=231

def linear(v):
    return ((v+.055)/1.055)**2.4 if v>.04045 else v/12.92

def rgb(hex):
    return [linear(int(hex[i:i+2],16)/255) for i in range(0,6,2)]

def png(path,size,pixel):
    if INCREMENTAL and path.is_file():
        return path
    def chunk(name,data):
        return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data)&0xffffffff)
    scan=[]
    for y in range(size):
        scan.append(bytes([0])+bytes(v for x in range(size) for v in pixel(x,y)))
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",size,size,8,2,0,0,0))+
        chunk(b"IDAT",zlib.compress(b"".join(scan),9))+chunk(b"IEND",b""))
    return path

def floor_texture():
    # Four-by-four atlas with continuous seams. UVs stay aligned across room boundaries.
    size, pitch = 512, 128
    rng = random.Random(8232)
    batches = [(rng.randint(-7, 6), rng.randint(0, 360)) for _ in range(16)]
    def grout(x, y):
        return x % pitch == 0 or y % pitch == 0
    def surface(x, y):
        if grout(x, y):
            return (179, 182, 176)
        tone, phase = batches[x // pitch + 4 * (y // pitch)]
        grain = (x * 137 + y * 247 + x * y * 17) % 11 - 5
        cloud = 1.8 * math.sin((x + phase) / 21) * math.cos((y - phase) / 34)
        return tuple(round(channel + tone + grain * .38 + cloud) for channel in (208, 212, 207))
    def normal_pixel(x, y):
        u, v = x % pitch, y % pitch
        return (117 if u == 1 else 139 if u == pitch - 1 else 128,
                117 if v == 1 else 139 if v == pitch - 1 else 128, 254)
    base = png(MAPS/"porcelain_warm_gray.png", size, surface)
    normal = png(MAPS/"porcelain_normal.png", size, normal_pixel)
    rough = png(MAPS/"porcelain_roughness.png", size,
                lambda x, y: (0, 246 if grout(x, y) else 218 + (x * 7 + y * 5) % 13, 0))
    return base, normal, rough

def finish(key,color,rough,metal=0,alpha=1,glow=None,maps=None,plaque=None,ao=None):
    finish_inputs[key]=(color,rough,metal,alpha,glow,maps,plaque,ao)
    shader=cmds.shadingNode("standardSurface",asShader=True,name=key)
    cmds.setAttr(shader+".baseColor",*rgb(color),type="double3")
    cmds.setAttr(shader+".specularRoughness",rough)
    cmds.setAttr(shader+".metalness",metal)
    if alpha<1:
        cmds.setAttr(shader+".opacity",alpha,alpha,alpha,type="double3")
    if glow:
        cmds.setAttr(shader+".emission",1)
        cmds.setAttr(shader+".emissionColor",*rgb(glow),type="double3")
    set_name=cmds.sets(renderable=True,noSurfaceShader=True,empty=True,name=key+"SG")
    cmds.connectAttr(shader+".outColor",set_name+".surfaceShader",force=True)
    data={"name":key,"linear":rgb(color),"rough":rough,"metal":metal,"alpha":alpha,"sg":set_name}
    if maps or plaque:
        base,normal,roughness=maps or (plaque,None,None)
        tex=cmds.shadingNode("file",asTexture=True,name=key+"Color")
        texture_path=base.resolve().relative_to(MODELS.resolve()).as_posix()
        cmds.setAttr(tex+".fileTextureName",texture_path,type="string")
        cmds.connectAttr(tex+".outColor",shader+".baseColor",force=True)
        if normal:
            node=cmds.shadingNode("file",asTexture=True,name=key+"NormalMap")
            cmds.setAttr(node+".fileTextureName",normal.as_posix(),type="string")
            cmds.setAttr(node+".colorSpace","Raw",type="string")
            bump=cmds.shadingNode("bump2d",asUtility=True,name=key+"Normal")
            cmds.setAttr(bump+".bumpInterp",1)
            cmds.setAttr(bump+".bumpDepth",.38)
            cmds.connectAttr(node+".outAlpha",bump+".bumpValue",force=True)
            cmds.connectAttr(bump+".outNormal",shader+".normalCamera",force=True)
        if roughness:
            node=cmds.shadingNode("file",asTexture=True,name=key+"Roughness")
            cmds.setAttr(node+".fileTextureName",roughness.as_posix(),type="string")
            cmds.setAttr(node+".colorSpace","Raw",type="string")
            scale=cmds.shadingNode("multDoubleLinear",asUtility=True,name=key+"RoughScale")
            cmds.connectAttr(node+".outColorG",scale+".input1",force=True)
            cmds.setAttr(scale+".input2",rough)
            cmds.connectAttr(scale+".output",shader+".specularRoughness",force=True)
        data.update(base_map=base,normal_map=normal,rough_map=roughness)
        if plaque:data["emission"]=[.12,.12,.12]
    if glow:data["emission"]=rgb(glow)
    if ao:data["ao_map"]=ao
    materials[key]=data

def material_maps(kind):
    count=128
    rng=random.Random({"oak":834,"woven":371,"paint":229,"brushed":640}[kind])
    noise=[[rng.uniform(-1,1) for x in range(count)] for y in range(count)]
    def variation(x,y):
        if kind=="oak":
            grain=(y/128)*math.tau*8+.58*math.sin(x*math.tau/128)+.19*math.sin(4*x*math.tau/128)
            return (.54*math.sin(grain)+.21*math.sin(grain*3)+noise[y][x]*.18)
        if kind=="woven":return .31*math.cos(x*math.tau/8)+.31*math.sin(y*math.tau/8)+noise[y][x]*.14
        if kind=="brushed":return math.cos(y*math.tau/4)*.32+noise[y][x]*.22
        return noise[y][x]*.29
    def clamp(v):return max(0,min(255,round(v)))
    a=png(MAPS/(kind+"_base.png"),count,lambda x,y:[clamp(246+variation(x,y)*({"oak":13,"woven":12}.get(kind,5)))]*3)
    b=png(MAPS/(kind+"_normal.png"),count,lambda x,y:[clamp(128+(variation((x+1)%count,y)-variation(x,y))*11),
        clamp(128+(variation(x,(y+1)%count)-variation(x,y))*11),255])
    c=png(MAPS/(kind+"_metal_rough.png"),count,lambda x,y:[255,clamp(233+variation(x,y)*12),255])
    return a,b,c

maps={id:material_maps(id) for id in ("oak","woven","paint","brushed")}
surface={"WallWarm":"paint","WallSoft":"paint","Timber":"oak","OakDark":"oak","Upholstery":"woven","FrameSteel":"brushed"}
for row in [("WallWarm","f1efe9",.82),("WallSoft","dbddd7",.86),("CeilingWhite","f7f6ed",.87),
            ("ShadowReveal","777e7d",.76),("DoorSeal","313a3d",.80),("FrameSteel","9ca6a7",.31,.55),
            ("FrameGraphite","485457",.54,.27),("Skirting","b9bfba",.71),("Rubber","4c5759",.91),
            ("Timber","ba9876",.65),("OakDark","8a715c",.65),("Upholstery","6d8077",.84),
            ("CounterSolid","e1e3dd",.44),("JoineryCream","d7d9d3",.64),("Pavement","b9c1bd",.87),
            ("Spandrel","c4c9c6",.64),("AirGrille","a5aca6",.74),("GlassClear","cae2e3",.15,.06,.29),
            ("GlassFrost","c3d5d0",.30,.03,.56),("PanelGlow","f5f3e9",.54,.03,1,"d2c4a0")]:
    finish(*row,maps=maps.get(surface.get(row[0])))
floor_ao=png(MAPS/"porcelain_ao.png",512,lambda x,y:
    [238 if x%128==0 or y%128==0 else 255]*3)
finish("Porcelain","ffffff",.83,0,maps=floor_texture(),ao=floor_ao)
finish("WindowClear","dceaf2",.24,.02,.24)

for room in rooms:
    accent=room["id"]+"_accent"
    muted={"reception":"74908d","canine":"82938b","feline":"9a8990","exotic":"869780","tcm":"9d8b76",
           "surgery":"7a8b91","lab":"839794","imaging":"808e9d","pharmacy":"8f9887","ward":"849c91","grooming":"99868d"}
    finish(accent,muted[room["id"]],.78)
for id in ("main_entry","side_entry",*(room["id"] for room in rooms)):
    picture=MAPS/("sign_"+id+".png")
    assert picture.is_file(),picture
    finish("Sign_"+id,"ffffff",.74,plaque=picture)
wayfinding_texture=MAPS/"候诊导视_基础颜色.png"
assert wayfinding_texture.is_file(),wayfinding_texture
finish("Sign_ReceptionWayfinding","ffffff",.82,plaque=wayfinding_texture)
materials["Sign_ReceptionWayfinding"].pop("emission",None)
finish("Sign_hospital_name","ffffff",.74,plaque=MAPS/"医院主标识_基础颜色.png")
for room_id, label in {
    "reception":"候诊前台-医院介绍",
    "canine":"犬科诊室-诊疗分区图",
    "feline":"猫科诊室-观察分区图",
    "exotic":"异宠物诊室-设施图",
}.items():
    finish("FourSign_"+room_id,"ffffff",.70,plaque=MAPS/(label+".png"))
    materials["FourSign_"+room_id]["emission"]=[.04,.06,.05]
for room_id in sorted(UPDATE_ROOMS-{"reception"}):
    finish("FixtureSign_"+room_id,"ffffff",.78,plaque=MAPS/("sign_教学分区-"+room_id+".png"))
for name in ("public","reception",*(room["id"] for room in rooms if room.get("bounds"))):
    sections[name]=cmds.group(empty=True,name=name, parent=root)

def mount(name,dims,pos,finish_name,bevel=0,solid=False,turn=0,tag=None,group=None,leaf=None,kind="box",display_name=None):
    w,h,d=dims
    assert min(dims)>0
    parent=group or sections[current]
    key=f"{current}_{name}"
    if name=="landscape_tree_crown":
        node=cmds.polySphere(n=key,r=1,sx=12,sy=8,ch=False)[0]
        cmds.scale(w/2,h/2,d/2,node)
        cmds.makeIdentity(node,apply=True,s=True)
        cmds.polySoftEdge(node,angle=70,ch=False)
    elif kind=="oval":
        node=cmds.polySphere(n=key,r=1,sx=20,sy=12,ch=False)[0]
        cmds.scale(w/2,h/2,d/2,node)
        cmds.makeIdentity(node,apply=True,s=True)
    elif kind in ("tube","shade"):
        primitive=cmds.polyCylinder if kind=="tube" else cmds.polyCone
        node=primitive(n=key,r=w/2,h=h,sx=20,ch=False)[0]
    elif kind=="ring":
        node=cmds.polyTorus(n=key,radius=w/2,sectionRadius=min(d/2,h/6),axis=(0,0,1),
                           subdivisionsAxis=20,subdivisionsHeight=8,ch=False)[0]
        cmds.scale(1,h/w,1,node)
        cmds.makeIdentity(node,apply=True,s=True)
    elif kind=="screen":
        node=cmds.polyPlane(n=key,width=w,height=h,axis=(0,0,1),
                            subdivisionsX=1,subdivisionsY=1,ch=False)[0]
    elif name=="landscape_tree_trunk":
        node=cmds.polyCone(n=key,r=w/2,h=h,sx=10,sy=1,ch=False)[0]
    elif name=="arrival_ramp":
        node=cmds.polyCube(n=key,width=w,height=d+4,depth=h,ch=False)[0]
        for vertex in cmds.ls(node+".vtx[*]",flatten=True):
            x,y,z=cmds.xform(vertex,q=True,os=True,t=True)
            height=(0 if (x<0)==(pos[0]>0) else -17) if y>0 else -24
            cmds.xform(vertex,os=True,t=(x,height-pos[1],z))
    else:
        node=cmds.polyCube(name=key,width=w,height=h,depth=d,ch=False)[0]
    if bevel:
        cmds.polyBevel3(node+".e[*]",offset=bevel,offsetAsFraction=False,segments=3,ch=False)
        cmds.polySoftEdge(node,angle=34,ch=False)
    node=cmds.parent(node,parent)[0]
    cmds.xform(node,ws=True,t=pos)
    if turn:cmds.xform(node,ws=True,ro=(0,turn,0))
    shape=cmds.listRelatives(node,shapes=True,fullPath=True)[0]
    if not cmds.objExists(materials[finish_name]["sg"]):
        finish(finish_name,*finish_inputs[finish_name])
    cmds.sets(shape,e=True,forceElement=materials[finish_name]["sg"])
    tags={"section":current}
    if display_name:
        cmds.addAttr(node,longName="displayName",dataType="string")
        cmds.setAttr(node+".displayName",display_name,type="string")
        tags["displayName"]=display_name
        if name.startswith("room_screen_"):
            tags["environmentScreen"]=name.removeprefix("room_screen_")
        if name=="room_motion_drop":
            tags["environmentMotion"]="iv-drop"
    if tag:tags["kind"]=tag
    if kind=="screen":tags["kind"]="screen"
    if leaf:tags["doorLeaf"]=leaf
    for attr,value in (("hospitalFinish",finish_name),("hospitalData",json.dumps(tags))):
        cmds.addAttr(shape,longName=attr,dataType="string")
        cmds.setAttr(shape+"."+attr,value,type="string")
    parts.append((current,shape))
    if solid:
        values=cmds.exactWorldBoundingBox(node)
        colliders.append({"id":shape.split("|")[-1].removesuffix("Shape"),"section":current,
                          "bounds":[round(v/100,5) for v in values]})
    return node

def lettered_plate(name,id,pos,width,height,angle=0):
    panel=mount(name,(width,height,.25),pos,"Sign_"+id,turn=angle,tag="sign")
    shape=cmds.listRelatives(panel,shapes=True,fullPath=True)[0]
    sign_uv(shape,width,height)


def sign_uv(shape,width,height):
    obj=om.MSelectionList();obj.add(shape)
    dag=obj.getDagPath(0)
    mesh=om.MFnMesh(dag)
    uvs=[(p.x/width+.5,p.y/height+.5) for p in mesh.getPoints(om.MSpace.kObject)]
    it=om.MItMeshPolygon(dag)
    indices=[];counts=[]
    while not it.isDone():
        names=it.getVertices()
        indices.extend(names);counts.append(len(names));it.next()
    mesh.clearUVs("map1")
    mesh.setUVs(om.MFloatArray([u for u,v in uvs]),om.MFloatArray([v for u,v in uvs]),"map1")
    mesh.assignUVs(om.MIntArray(counts),om.MIntArray(indices),"map1")


def tile(name,x1,x2,z1,z2):
    tile=mount(name,(x2-x1,4,z2-z1),((x1+x2)/2,-2,(z1+z2)/2),"Porcelain")
    shape=cmds.listRelatives(tile,shapes=True,fullPath=True)[0]
    selected=om.MSelectionList();selected.add(shape)
    dag=selected.getDagPath(0)
    mesh=om.MFnMesh(dag)
    it=om.MItMeshPolygon(dag)
    values_u=[];values_v=[];indices=[];counts=[]
    for position in mesh.getPoints(om.MSpace.kWorld):
        values_u.append(position.x/280);values_v.append(position.z/280)
    while not it.isDone():
        vertices=it.getVertices();indices.extend(vertices);counts.append(len(vertices));it.next()
    mesh.clearUVs("map1")
    mesh.setUVs(om.MFloatArray(values_u),om.MFloatArray(values_v),"map1")
    mesh.assignUVs(om.MIntArray(counts),om.MIntArray(indices),"map1")

def horizontal(name,start,end,z,base=0,top=height,material="WallWarm",solid=True):
    if end-start<.01:return
    mount(name,(end-start,top-base,thickness),((end+start)/2,(top+base)/2,z),material,solid=solid,tag="wall")

def vertical(name,start,end,x,base=0,top=height,material="WallWarm",solid=True):
    if end-start<.01:return
    mount(name,(thickness,top-base,end-start),(x,(top+base)/2,(end+start)/2),material,solid=solid,tag="wall")

def lower_trim(start,end,z,side):
    if end-start<5:return
    for name,y,h,t,mat in [("sanitary_skirt",6,12,2,"Skirting"),("protection_rail",87,11,2.2,"WallSoft")]:
        mount(name,(end-start,h,t),((start+end)/2,y,z+side*(thickness/2+t/2-.05)),mat,.35)

def door(room,x,z,inward):
    current=room["id"]
    leaf_length=83
    for sign in (-1,1):
        # Cutout is 178 cm; the jambs touch its outer edges.
        lateral=x+sign*(opening/2+.45)
        mount("rebated_jamb"+str(sign).replace("-","L"),(4.2,door_height,22.5),(lateral,door_height/2,z),"FrameGraphite",.8,True,tag="jamb")
        mount("jamb_stop",(1.45,door_height-3,3.4),(lateral-sign*1.5,door_height/2,z-inward*5),"DoorSeal",.25)
    mount("frame_head",(opening+7,4.2,22.5),(x,door_height+2,z),"FrameGraphite",.65,tag="head")
    horizontal("door_transom_wall",x-opening/2,x+opening/2,z,door_height+4.2,height,solid=False)
    mount("threshold",(opening-5,.5,20),(x,.25,z),"FrameSteel",.1)
    double=current=="surgery"
    signs=(-1,1) if double else (1,)
    leaf_length=83 if double else 164
    name=room["label"]
    portals[current]={"label":name,"center":[x/100,1.15,z/100],"leaves":{}}
    for sign in signs:
        id=current+("_L" if sign<0 else "_R")
        hinge_x=x+sign*(opening/2-3.8)
        inside=z+inward*13
        piv=cmds.group(empty=True,name=id+"_DoorHinge",parent=sections[current])
        cmds.xform(piv,ws=True,t=(hinge_x,0,inside))
        leaf_z=inside+inward*leaf_length/2
        rotation=-90*sign*inward
        portals[current]["leaves"][id]={"pivot":[hinge_x/100,0,inside/100],"rotation":math.radians(rotation),
            "center":[0,inward*leaf_length/200],"size":[.042,leaf_length/100]}
        animated.append((piv,"rotateY",0,rotation))
        mount("door_leaf",(4.2,217,leaf_length),(hinge_x,111,leaf_z),"JoineryCream",1.05,
            tag="moving-door",group=piv,leaf=id)
        for y in (24,110,189):
            mount("hinge_plate",(4.6,7.2,3.4),(hinge_x,y,inside),"FrameSteel",.5,group=piv,leaf=id)
        end=inside+inward*(leaf_length-11)
        for side in (-1,1):
            mount("door_push_plate",(1.3,17,9),(hinge_x+side*2.45,102,end),"FrameSteel",.45,group=piv,leaf=id)
            mount("door_lever",(5.8,2.1,11),(hinge_x+side*5.0,104,end+inward*2),"FrameSteel",.65,group=piv,leaf=id)
    plaque_z=z-inward*11.4
    mount("room_sign_back",(143,29,3.4),(x,269,plaque_z),"FrameGraphite",1.15,tag="room-plaque")
    mount("inner_sign_back",(113,26,2.6),(x,265,z+inward*10.5),"FrameGraphite",.8,tag="room-plaque")
    lettered_plate("lettered_external_sign",current,(x,269,plaque_z-inward*2.0),136,26,0 if inward<0 else 180)
    lettered_plate("lettered_internal_sign",current,(x,265,z+inward*12.1),108,23,180 if inward<0 else 0)

def facade(z,inside):
    cursor=left
    for x in (0,600,1200,1800,2400):
        half=99
        horizontal("facade_wall",cursor,x-half,z)
        horizontal("window_sill_wall",x-half,x+half,z,0,116)
        horizontal("window_head_wall",x-half,x+half,z,246,height,solid=False)
        mount("glass_panel",(193,126,2.1),(x,181,z),"GlassFrost",0,True,tag="window")
        for y in (117,245):
            mount("window_transom",(202,5.4,13),(x,y,z+inside*1),"FrameGraphite",.6,tag="frame")
        for dx in (-98,0,98):
            mount("window_mullion",(4.6,127,13),(x+dx,181,z),"FrameGraphite",.55,tag="frame")
        mount("window_sill",(212,4.4,26),(x,114.6,z+inside*4),"CounterSolid",.8)
        cursor=x+half
    horizontal("facade_wall",cursor,right,z)

def entrance(x,z,w,side):
    he=240
    vertical("outer_entry_wall",rear,z-w/2,x)
    vertical("outer_entry_wall",z+w/2,front,x)
    vertical("outer_entry_header",z-w/2,z+w/2,x,he,height,solid=False)
    id="main-entry" if side>0 else "side-entry"
    portals[id]={"label":"主入口" if side>0 else "次入口","center":[x/100,1.15,z/100],"leaves":{}}
    panel_width=w/2-1
    glass_x=x+side*13.5
    for ed in (-1,1):
        p=z+ed*w/2
        mount("slide_jamb",(21,he,5.5),(x,he/2,p+ed*2),"FrameGraphite",.72,True,tag="jamb")
        leaf=id+("_L" if ed<0 else "_R")
        offset=p+ed*(panel_width/2+3)
        travel=-ed*(w/2+3)
        piv=cmds.group(empty=True,name=leaf.replace("-","_")+"_SlideCarriage",parent=sections[current])
        cmds.xform(piv,ws=True,t=(glass_x,0,offset))
        portals[id]["leaves"][leaf]={"pivot":[glass_x/100,0,offset/100],"travelZ":travel/100,
            "center":[0,0],"size":[.049,panel_width/100]}
        animated.append((piv,"translateZ",offset,offset+travel))
        mount("entry_sliding_glazing",(2.2,211,panel_width-3),(glass_x,111,offset),"GlassClear",.25,
              tag="moving-door",group=piv,leaf=leaf)
        for bar in (-1,1):
            mount("sliding_stile",(4.4,217,4.2),(glass_x,111,offset+bar*(panel_width/2-2)),"FrameSteel",.4,group=piv,leaf=leaf)
        for y in (5,218):
            mount("sliding_sash",(4.4,4.2,panel_width),(glass_x,y,offset),"FrameSteel",.4,group=piv,leaf=leaf)
        mount("glazing_visibility_band",(2.4,5,panel_width-12),(glass_x+side*.1,113,offset),"GlassFrost",group=piv,leaf=leaf)
        mount("sliding_pull",(3.6,26,3.6),(glass_x+side*3.1,105,offset-ed*(panel_width/2-9)),"FrameSteel",.7,group=piv,leaf=leaf)
    mount("sliding_track",(33,13,w*2+16),(x+side*3,he+5,z),"FrameGraphite",1)
    mount("entry_threshold",(50,.65,w-6),(x,0.2,z),"FrameSteel")
    mount("entry_canopy",(140,20,w+150),(x+side*62,261,z),"FrameGraphite",2.3)
    mount("entry_soffit",(117,7,w+122),(x+side*62,250,z),"CeilingWhite",.85)
    mount("entry_underlight",(15,1.8,w*.59),(x+side*63,245.5,z),"PanelGlow",.42)
    lettered_plate("entry_identifier","main_entry" if side>0 else "side_entry",(x+side*10.2,290,z),min(264,w+37),31,side*90)

def ceiling_panel(x,z,w=155,d=45):
    mount("inset_luminaire_sleeve",(w+3,2.8,d+3),(x,309.5,z),"ShadowReveal",.45)
    mount("inset_opal_diffuser",(w,1.4,d),(x,308.2,z),"PanelGlow",.5)

def diffuser(x,z):
    mount("air_return_mount",(46,2.1,20),(x,309.8,z),"AirGrille",.55)
    for i in range(6):
        mount("air_return_slot",(38,.7,1.15),(x,308.4,z+(i-2.5)*2.7),"FrameGraphite",.18)

def cabinet(name,x,z,w,d,h,front_sign=1,drawers=False,accent="JoineryCream"):
    mount(name+"_recessed_plinth",(w-8,7,d-8),(x,3.5,z),"DoorSeal",1.2)
    mount(name+"_carcass",(w,h-9,d),(x,(h+7)/2,z),accent,1.0,True,tag="joinery")
    mount(name+"_solid_surface",(w+4,4,d+4),(x,h-2,z),"CounterSolid",1.15)
    face=z+front_sign*(d/2+1.6)
    if drawers:
        for i in range(3):
            y=11+(h-18)*(i+.5)/3
            mount(name+"_drawer",(w-5,(h-18)/3-1.4,3.1),(x,y,face),"JoineryCream",.72)
            mount(name+"_pull",(16,2.1,3.2),(x,y+4,face+front_sign*2.9),"FrameSteel",.47)
    else:
        for ed in (-1,1):
            mount(name+"_door",(w/2-3,h-19,3.1),(x+ed*w/4,(h+4)/2,face),"JoineryCream",.82)
            mount(name+"_pull",(2,15,3),(x+ed*6,h*.55,face+front_sign*2.9),"FrameSteel",.55)

def seating(x,z):
    # Separate load-bearing structure, arm rests and removable rounded upholstery.
    for nx in (-25,25):
        for nz in (-20,20):
            mount("seat_tapered_leg",(4.4,43,4.4),(x+nx,21.5,z+nz),"FrameGraphite",.55)
        mount("seat_arm",(4.9,4.1,47),(x+nx,64,z+1),"Timber",1.1)
        for nz in (-18,20):
            mount("seat_arm_support",(3.3,24,3.4),(x+nx,52,z+nz),"FrameGraphite",.62)
    mount("seat_pan",(57,5.6,51),(x,43,z),"OakDark",1.9)
    mount("seat_pad",(51,9,47),(x,49,z),"Upholstery",3.5,True,tag="furniture")
    mount("seat_back_frame",(54,38,5.4),(x,72,z-24),"Timber",1.5)
    mount("seat_back_pad",(48,31,8.6),(x,72,z-20),"Upholstery",3.15)

def finish_public_spaces(room_id, mount, plaque):
    """Existing hospital shell coordinates in Maya centimetres."""
    if room_id == "public":
        for edge, side, center, width, apron in ((2700,1,135,240,270),(-300,-1,320,165,215)):
            prefix = "main_arrival" if side == 1 else "side_arrival"
            mount(prefix+"_landing",(apron,16,width+20),(edge+side*apron/2,-8,center),"Pavement",.65)
            mount(prefix+"_lower_step",(26,8,width+20),(edge+side*(apron+13),-12,center),"CounterSolid",.65)
            mount(prefix+"_threshold_mat",(64,.65,width-26),(edge+side*52,.34,center),"Rubber",.22)
            mount(prefix+"_fascia",(18,47,width+129),(edge+side*137,274,center),"FrameGraphite",1.8)
            mount(prefix+"_soffit_strip",(78,1.7,10),(edge+side*82,243.6,center),"PanelGlow",.45)
            for end in (-1,1):
                z=center+end*(width/2+36)
                mount(prefix+"_canopy_hidden_cleat",(103,9,8),(edge+side*66,245,z),"FrameSteel",.7)
                mount(prefix+"_fascia_end",(22,47,4),(edge+side*137,274,center+end*(width+129)/2),"FrameSteel",.7)
            if side==1:
                plaque("facade_hospital_name","hospital_name",(edge+147,274,center),340,37,90)
        for wall,side in ((-800,-1),(1200,1)):
            for x in (0,600,1200,1800,2400):
                mount("exterior_window_sill",(213,5,18),(x,113,wall+side*12),"FrameSteel",.65)
                mount("exterior_window_head_flashing",(213,4,15),(x,250,wall+side*12),"FrameGraphite",.55)
            mount("facade_roof_drip",(3000,7,16),(1200,320,wall+side*11),"FrameGraphite",.6)
            for x in (-150,300,900,1500,2100,2550):
                mount("rainscreen_panel",(115,220,6),(x,135,wall+side*10),"Spandrel",.8)
                for dx in (-50,50):
                    mount("rainscreen_seam",(1.8,211,.9),(x+dx,135,wall+side*13.2),"WallSoft",.18)
        for x,z in ((318,-188),(926,-188),(1530,-188),(2138,-188),(-184,488),(402,488),(1002,488),(1602,488),(2202,488)):
            mount("corridor_wall_light_back",(26,62,3),(x,211,z),"FrameGraphite",.9)
            mount("corridor_wall_light_diffuser",(19,48,2.5),(x,211,z+(-2 if z>0 else 2)),"PanelGlow",.7)
        return
    if room_id == "reception":
        for dx in range(8):
            mount("reception_brand_oak_batten",(2.5,107,2.4),(-273+dx*5.1,178,-185.1),"OakDark",.35)
        mount("reception_brand_lower_light",(125,1.9,2.5),(-179,232,-181.1),"PanelGlow",.32)
        mount("reception_notice_top_trim",(88,2.1,3.2),(179,181,-184.5),"FrameSteel",.52)
        mount("reception_queue_display_mount",(66,26,2.8),(-120,208,-184.4),"FrameGraphite",1.2)
        return

    # Wall furniture stays above the slab and away from door swings and window openings.
    elements = {
        "canine":[("leash_storage_backplate",(3,52,98),(285,134,-450),"JoineryCream",.7),
                  ("leash_storage_mounting_rail",(7,4,86),(280,145,-450),"FrameSteel",.45)],
        "feline":[("quiet_room_acoustic_backing",(3,124,122),(885,181,-460),"OakDark",.65),
                  *[("quiet_room_acoustic_slat",(2.4,119,5.4),(882,181,-510+i*11),"Timber",.34) for i in range(10)]],
        "exotic":[("observation_wall_backboard",(3,75,130),(1485,161,-444),"JoineryCream",.55),
                  ("observation_wall_task_light",(11,4.5,108),(1480,196,-444),"PanelGlow",.72),
                  ("observation_wall_lens",(1.8,40,98),(1481,164,-444),"GlassFrost",.3)],
        "tcm":[("treatment_supply_wall_panel",(3,59,130),(2084,167,-446),"Timber",.8),
               ("treatment_supply_divider",(9,2.8,108),(2078,166,-446),"CounterSolid",.55)],
        "surgery":[("surgical_service_rail",(6,7,174),(2681,181,-475),"FrameSteel",.75),
                   *[("surgical_service_blank",(2.4,11,11),(2676,181,-535+i*40),"JoineryCream",.45) for i in range(4)]],
        "pharmacy":[("dispensary_stock_wallboard",(3.2,58,132),(-284,163,748),"JoineryCream",.85),
                    ("dispensary_stock_channels",(7,5,121),(-279,162,748),"FrameSteel",.45)],
        "lab":[("lab_utility_raceway",(7,12,152),(884,132,788),"WallSoft",.9),
               *[("lab_utility_port_blank",(4,6,11),(879,132,733+i*34),"FrameSteel",.35) for i in range(4)]],
        "imaging":[("imaging_room_status_back",(3.8,29,55),(914,205,731),"FrameGraphite",1.2),
                   ("imaging_room_status_diffuser",(2.5,10,43),(917,209,731),"PanelGlow",.6)],
        "ward":[("ward_chart_rail",(5,8,139),(2084,158,736),"FrameSteel",.75),
                *[("ward_chart_holder",(8,36,30),(2079,135,694+i*42),"JoineryCream",.8) for i in range(3)]],
        "grooming":[("grooming_washable_splash_panel",(3.5,70,142),(2684,125,744),"WallSoft",1),
                    ("grooming_hanger_rail",(7,4,115),(2679,152,744),"FrameSteel",.55)],
    }
    for args in elements[room_id]:
        mount(*args)


def add_hospital_furnishings(room_id, mount):
    """Site and furniture components. Positions and extents are in centimetres."""
    if room_id == "public":
        for x, z, span, rise in ((3040, 135, 140, 20), (-566, 320, 102, 18)):
            mount("arrival_ramp", (span, 160, rise), (x, -rise, z), "Pavement")
        mount("forecourt_walk", (130, 3, 1120), (3168, -15.8, 134), "CounterSolid")
        mount("forecourt_road", (48, 2, 1260), (3243, -16, 180), "ShadowReveal")
        for x, z in ((3070, -186), (3070, 452), (-552, 70)):
            mount("landscape_planter", (132, 34, 85), (x, 0, z), "Spandrel", True)
            mount("planter_planting_bed", (118, 4, 71), (x, 17, z), "Skirting")
            mount("landscape_tree_trunk", (12, 154, 12), (x, 96, z), "OakDark")
            for dx, y, dz, size in ((0, 170, 0, 95), (-24, 208, 8, 82), (21, 205, -9, 77), (0, 234, 0, 61)):
                mount("landscape_tree_crown", (size, size*.8, size), (x+dx, y, z+dz), "Upholstery")
        for x,z in ((3070,-320),(3070,588),(-552,530)):
            mount("walkway_light_post",(11,89,11),(x,28,z),"FrameGraphite",True)
            mount("walkway_light_cap",(19,5,19),(x,75,z),"FrameGraphite")
            mount("walkway_light_lens",(14,8,14),(x,69,z),"PanelGlow")
        return
    if room_id in ("reception", "feline", "exotic"):
        x,y,z,w,d,h = {
            "reception":(-215,0,-119,58,46,42),
            "feline":(839,0,-449,91,59,110),
            "exotic":(1421,0,-460,111,57,115),
        }[room_id]
        prefix={"reception":"carrier","feline":"cat_observation","exotic":"exotic_observation"}[room_id]
        floor = h*.52 if room_id!="reception" else 4
        mount(prefix+"_base",(w,8,d),(x,floor,z),"DoorSeal",True)
        if room_id!="reception":
            mount(prefix+"_plinth",(w-9,5,d-9),(x,2.5,z),"DoorSeal")
        mount(prefix+"_top",(w,4,d),(x,h,z),"JoineryCream")
        for face in (-1,1):
            mount(prefix+"_frame",(3,h-floor,d),(x+face*(w-3)/2,(h+floor)/2,z),"FrameGraphite")
            if room_id!="reception":
                for offset in (-1,1):
                    mount(prefix+"_leg",(4,floor,4),(x+face*(w/2-4),floor/2,z+offset*(d/2-4)),"FrameSteel")
        mount(prefix+"_rear",(w-5,h-floor,3),(x,(h+floor)/2,z-d/2+2),"JoineryCream")
        if room_id=="exotic":
            mount(prefix+"_front_glazing",(w-7,h-floor-7,2),(x,(h+floor)/2,z+d/2-2),"GlassClear")
            mount(prefix+"_thermometer_holder",(16,10,4),(x+w/2-18,h-9,z+d/2),"FrameGraphite")
        else:
            for n in range(7):
                mount(prefix+"_door_bar",(1.3,h-floor-5,1.4),(x+(n-3)*(w-8)/8,(h+floor)/2,z+d/2-2),"FrameSteel")
            mount(prefix+"_door_latch",(7,3,4),(x+w/2-8,(h+floor)/2,z+d/2),"FrameGraphite")
        return
    furniture = {
        "canine":("leash_supply_shelf",(30,3.5,95),(266,106,-445),"CounterSolid"),
        "tcm":("herbal_drawer_case",(27,56,105),(2065,130,-442),"Timber"),
        "surgery":("instrument_tray",(38,4,57),(2667,102,-485),"FrameSteel"),
        "pharmacy":("inventory_bin_shelf",(30,3.5,104),(-267,145,748),"CounterSolid"),
        "lab":("sample_rack_shelf",(28,3.5,73),(872,112,782),"CounterSolid"),
        "imaging":("console_wall_shelf",(32,4,85),(927,112,736),"CounterSolid"),
        "ward":("care_wall_shelf",(27,4,110),(2070,121,736),"CounterSolid"),
        "grooming":("grooming_tool_shelf",(30,4,90),(2669,112,744),"CounterSolid"),
    }
    name,size,center,finish=furniture[room_id]
    mount(name,size,center,finish)
    for dz in (-1,1):
        x,y,z=center
        mount(name+"_bracket",(size[0]*.72,12,3.1),(x,y-7,z+dz*(size[2]/2-9)),"FrameSteel")

def add_specialized_room_assets(room_id):
    """Scheme-level fixtures in centimetres. Existing teaching meshes are kept."""
    def part(label, size, pos, finish_name, solid=False, kind="box", key="teaching_fixture", yaw=0):
        bevel=min(.65, *(v/8 for v in size)) if kind=="box" else 0
        if label=="玻璃分类储药柜底座":
            bevel=1.35
        node=mount(key,size,pos,finish_name,bevel,solid,yaw,kind=kind,display_name=label)
        if kind=="sign":sign_uv(cmds.listRelatives(node,shapes=True,fullPath=True)[0],*size[:2])
        return node

    def cabinet(label,x,z,w,d,h,face,glass=False):
        part(label+"底座",(w-6,9,d-6),(x,4.5,z),"DoorSeal",True)
        part(label+"背板",(w,h-9,3),(x,(h+9)/2,z-face*(d/2-1.5)),"JoineryCream")
        for side in (-1,1):
            part(label+"侧框",(3,h-9,d),(x+side*(w/2-1.5),(h+9)/2,z),"JoineryCream")
        levels=(12,h*.34,h*.64,h-2)
        for y in levels:
            part(label+"层板",(w-5,3,d-4),(x,y,z),"CounterSolid")
        for side in (-1,1):
            dx=side*w/4
            if glass:
                for offset in (-1,1):
                    part(label+"门框",(2.5,h-13,2.4),(x+dx+offset*(w/4-2),(h+9)/2,z+face*d/2),"FrameGraphite")
                part(label+"玻璃门",(w/2-7,h-16,1),(x+dx,(h+9)/2,z+face*d/2),"GlassClear")
            else:
                part(label+"门板",(w/2-4,h-14,2.4),(x+dx,(h+9)/2,z+face*d/2),"JoineryCream")
            part(label+"拉手",(2.6,16,4),(x+side*7,h*.52,z+face*(d/2+3)),"FrameSteel")
        return levels

    def table(label,x,z,w,d,h):
        part(label+"台面",(w,4,d),(x,h,z),"CounterSolid",True)
        for dx in (-w/2+6,w/2-6):
            for dz in (-d/2+6,d/2-6):
                part(label+"支腿",(4,h-2,4),(x+dx,(h-2)/2,z+dz),"FrameSteel")

    def bottle(label,x,y,z,r,h,finish_name="GlassFrost"):
        part(label+"瓶身",(2*r,h,2*r),(x,y+h/2,z),finish_name,kind="tube")
        part(label+"瓶盖",(1.55*r,3,1.55*r),(x,y+h+1.5,z),"FrameGraphite",kind="tube")
        part(label+"教学色标",(2*r+.15,3.8,2*r+.15),(x,y+h*.5,z),room_id+"_accent",kind="tube")

    def display(label,key,x,y,z,w,h,face=1):
        part(label+"外框",(w+3,h+3,4),(x,y,z),"FrameGraphite")
        part(label,(w,h,.55),(x,y,z+face*2.05),"FrameGraphite",
             key="room_screen_"+key,kind="screen",yaw=180 if face<0 else 0)

    def sign(label,x,y,z,w,face):
        part(label+"底板",(w+4,34,3),(x,y,z),"FrameGraphite")
        part(label,(w,30,.6),(x,y,z+face*1.9),"FixtureSign_"+room_id,kind="sign",yaw=180 if face<0 else 0)

    def cart(label,x,z,w,d,h):
        table(label,x,z,w,d,h)
        part(label+"下层板",(w-5,3,d-5),(x,25,z),"FrameSteel")
        for side in (-1,1):
            part(label+"托盘收边",(2,6,d),(x+side*w/2,h+2,z),"FrameSteel")
        for dx in (-w/2+6,w/2-6):
            for dz in (-d/2+6,d/2-6):
                part(label+"脚轮",(6,6,6),(x+dx,3,z+dz),"Rubber",kind="oval")

    if room_id=="pharmacy":
        levels=cabinet("玻璃分类储药柜",-202,1140,128,48,180,-1,True)
        for i,y in enumerate(levels[:-1]):
            for j in range(5):
                x=-248+j*22; w=10+(i+j)%3*3; h=11+(i+j)%4*2.5
                if j%2:
                    bottle("通用教学空药瓶",x,y+1.5,1135,w*.34,h)
                else:
                    part("通用教学药盒",(w,h,10),(x,y+1.5+h/2,1135),"CeilingWhite")
                    part("通用教学药盒色标",(w-2,4,.4),(x,y+3+h/2,1129.8),"pharmacy_accent")
        cabinet("药品冷藏柜",216,1136,88,51,162,-1)
        display("冷藏教学温度屏","pharmacy-cold",216,132,1106,43,20,-1)
        table("配药准备工作台",190,743,121,52,80)
        for x in (150,167):
            bottle("配药区分类收纳瓶",x,82,747,4,11)
        part("处方文件夹",(23,1,16),(214,82.5,735),"pharmacy_accent")
        part("办公终端底座",(29,2,19),(217,83,753),"FrameGraphite")
        part("办公终端支架",(5,18,5),(217,92,754),"FrameSteel")
        display("配药教学终端","pharmacy-desk",217,113,754,43,25,-1)
        part("打印机壳体",(30,12,24),(237,88,732),"CeilingWhite")
        part("打印机出纸口",(23,2,1),(237,90,719.7),"DoorSeal")
        sign("药房分类标识",-202,211,1129,127,-1)
    elif room_id=="lab":
        cabinet("试剂收纳柜",382,1140,100,44,157,-1,True)
        cabinet("实验室壁柜",814,1140,123,44,172,-1)
        table("样品准备台",386,739,130,52,81)
        part("试管架底层",(37,2.5,19),(365,84.25,739),"FrameSteel")
        for dx in (-17,17):
            part("试管架侧板",(2,15,19),(365+dx,92,739),"FrameSteel")
        for i in range(5):
            bottle("样品试管",352+i*6.5,85.5,740,2.5,13,"GlassClear")
        for dx in (0,12):
            part("培养皿",(10,2.8,10),(391+dx,84.4,731),"GlassClear",kind="tube")
        part("移液器架",(19,2,13),(429,84,747),"FrameGraphite")
        for i in range(2):
            x=425+i*8
            part("移液器握柄",(4,15,4),(x,94,747),"lab_accent",kind="tube")
            part("移液器细杆",(1.5,6,1.5),(x,86,747),"CeilingWhite",kind="tube")
        table("实验水槽底柜",816,730,96,48,82)
        part("实验水槽边缘",(57,3,37),(810,85.5,730),"FrameSteel")
        part("实验水槽内衬",(48,1,29),(810,87,730),"FrameGraphite")
        part("实验水槽立管",(3,21,3),(830,94.5,747),"FrameSteel",kind="tube")
        part("实验水槽出水嘴",(3,3,13),(830,105,741),"FrameSteel")
        display("化验室教学终端","lab-desk",410,124,761,37,22,-1)
        part("化验室终端支柱",(4,30,4),(410,99,761),"FrameSteel")
        sign("化验区域标识",814,199,1125,126,-1)
    elif room_id=="tcm":
        x,z=1578,-741
        part("中药百子柜柜架",(122,159,48),(x,79.5,z),"Timber",True)
        for row in range(5):
            for col in range(6):
                dx=(col-2.5)*18;y=29+row*25
                part("百子柜分格抽屉",(16,21,3),(x+dx,y,z+25),"OakDark")
                part("抽屉教学标签",(8,4,.8),(x+dx,y+5,z+27),"CeilingWhite")
                part("抽屉拉手",(5,2,3),(x+dx,y-3,z+27.8),"FrameSteel")
        levels=cabinet("药材及器械展示柜",2012,-744,110,42,176,1,True)
        for col in range(4):
            bottle("中药材教学容器",1979+col*21,levels[1]+1.5,-744,6,21)
        table("器械准备和药材研磨台",1585,-398,105,51,80)
        part("教学研钵",(24,14,24),(1560,89,-393),"OakDark",kind="oval")
        part("研磨杵",(6,21,6),(1565,97,-394),"FrameSteel",kind="tube")
        part("针灸器械空盒",(31,5,16),(1602,84.5,-400),"FrameGraphite")
        part("理疗展示终端底座",(24,2,15),(1615,83,-408),"FrameSteel")
        part("理疗展示终端立柱",(4,17,4),(1615,92,-409),"FrameSteel")
        display("中兽医理疗模拟屏","tcm-demo",1615,111,-409,39,23)
        sign("中兽医教学区域标识",1578,198,-719,133,1)
    elif room_id=="surgery":
        cart("手术器械车",2642,-372,77,43,87)
        cart("无菌器械托盘车",2158,-748,74,39,90)
        for i in range(4):
            part("无菌器械盒",(11,4,20),(2620+i*14,91,-373),"CeilingWhite")
        cabinet("无菌用品收纳柜",2238,-753,80,41,138,1)
        x,z=2644,-558
        for dx,dz in ((-14,0),(14,0),(0,-14),(0,14)):
            part("输液架底腿",(16,4,9),(x+dx,4,z+dz),"FrameSteel",True,yaw=90 if dz else 0)
        part("输液架伸缩立杆",(4,163,4),(x,85.5,z),"FrameSteel",kind="tube")
        part("输液瓶挂臂",(30,4,4),(x-11,167,z),"FrameSteel")
        part("输液瓶外壳",(13,24,13),(x-22,151,z),"GlassFrost",kind="tube")
        part("滴液观察腔",(4,13,4),(x-22,131,z),"GlassClear",kind="tube")
        part("滴液模拟液滴",(1.4,1.8,1.4),(x-22,136,z),"lab_accent",kind="oval",key="room_motion_drop")
        part("教学输液管",(1.5,43,1.5),(x-22,103,z),"GlassFrost",kind="tube")
        display("手术室教学计时屏","surgery-wall",2568,205,-270,73,36,-1)
        sign("手术器械准备标识",2178,205,-724,131,1)

def furnish_four_rooms(room, add):
    """Centimetres. Each fixture is placed against a measured wall or work surface."""
    def box(name, size, pos, finish, solid=False, yaw=0):
        add(name,size,pos,finish,solid,yaw,"box")
    def oval(name,size,pos,finish,yaw=0):
        add(name,size,pos,finish,False,yaw,"oval")
    def tube(name,size,pos,finish,yaw=0):
        add(name,size,pos,finish,False,yaw,"tube")
    def board(name,x,y,z,w,h):
        box(name+"框",(w+6,h+6,3.5),(x,y,z-1.8),"OakDark")
        add(name,(w,h,.35),(x,y,z), "FourSign_"+room,False,0,"sign")
    def shelf(name,x,z,w,d,h):
        box(name+"下柜",(w,h-7,d),(x,(h-7)/2+3,z),"JoineryCream",True)
        box(name+"台面",(w+4,4,d+4),(x,h,z),"CounterSolid")
        for dx in (-w/4,w/4):
            box(name+"柜门",(w/2-3,h-14,2.2),(x+dx,h/2,z+d/2+1),"Timber")
            box(name+"拉手",(13,1.9,3.4),(x+dx,h-17,z+d/2+3),"FrameSteel")
    def carrier(name,x,y,z,w,h,d):
        box(name+"底托",(w,4,d),(x,y+2,z),"DoorSeal")
        box(name+"箱顶",(w-2,5,d-2),(x,y+h-2.5,z),"JoineryCream")
        box(name+"背板",(w-3,h-6,2),(x,y+h/2,z-d/2+1),"JoineryCream")
        for side in (-1,1):
            box(name+"侧壳",(2.8,h-6,d-2),(x+side*(w/2-1.4),y+h/2,z),"JoineryCream")
        for offset in (-2,-1,0,1,2):
            box(name+"通风门栅",(1,h-7,1.5),(x+offset*(w-6)/5,y+h/2,z+d/2-1),"FrameSteel")
        add(name+"提手",(13,6,13),(x,y+h+2,z),"DoorSeal",False,0,"ring")
    if room=="reception":
        board("医院介绍墙",363,171,-181,115,48)
        for z in (-167,-117,-67,-17):
            box("品牌木饰转角条",(2.6,108,2.6),(-287,187,z),"Timber")
        box("接待台电话座",(17,3.3,12),(-222,96.6,90),"FrameGraphite")
        oval("电话听筒",(15,3.5,4),(-222,99,94),"DoorSeal")
        oval("办公鼠标",(5,2.1,7),(-158,96.2,42),"FrameGraphite")
        for i in range(3):
            box("登记文件夹",(22,.55,15),(-254,95.5+i*.65,79+i),"CeilingWhite")
        box("登记文件架背",(26,14,2),(-250,102,58),"Timber")
        box("登记文件架底",(26,1.8,12),(-250,95,64),"OakDark")
        box("候诊茶几台面",(61,4,37),(233,46,-67),"Timber")
        for x in (209,257):
            for z in (-79,-55):tube("候诊茶几支腿",(4,44,4),(x,22,z),"FrameGraphite")
        box("候诊茶几底架",(54,4,31),(233,17,-67),"FrameSteel",True)
        shelf("饮水设备",489,-73,35,34,98)
        tube("饮水设备水桶",(25,34,25),(489,117,-73),"GlassFrost")
        box("饮水机接水托盘",(19,2,12),(489,70,-50),"FrameGraphite")
        box("前台吊顶灯槽",(182,9,26),(-199,303,50),"FrameGraphite")
        box("前台吊顶线性灯",(175,2.5,17),(-199,297.5,50),"PanelGlow")
        return

    center={"canine":0,"feline":600,"exotic":1200}[room]
    for dx in (-89,89):
        box("窗侧竖向收边",(4,125,11),(center+dx,181,-783),"CeilingWhite")
    for i in range(9):
        box("窗内固定百叶",(171,2.7,6),(center,236-i*3.2,-777),"CeilingWhite")
    for dx in (-149,149):
        box("侧向医疗灯带",(14,3,88),(center+dx,299,-555),"PanelGlow")
    box("墙面电源面板",(11,7,1.5),(center-244,112,-785),"CeilingWhite")
    for dx in (-2,2):
        box("电源孔位饰件",(1.1,2.3,.6),(center-244+dx,112,-784),"FrameGraphite")
    if room=="canine":
        board("犬科分区图",-181,197,-785,142,60)
        shelf("犬科医生工作台",-214,-449,116,56,77)
        box("医生显示器外壳",(48,28,4),(-227,105,-466),"FrameGraphite")
        box("医生显示器屏面",(43,23,.8),(-227,105,-463.6),"reception_accent")
        tube("医生显示器支座",(8,15,8),(-227,84,-467),"FrameSteel")
        box("医生键盘",(29,1.5,11),(-228,80,-438),"DoorSeal")
        tube("医生椅立柱",(5,42,5),(-215,21,-387),"FrameSteel")
        oval("医生椅坐垫",(41,8,38),(-215,46,-387),"Upholstery")
        oval("医生椅靠背",(41,36,8),(-215,64,-369),"Upholstery")
        for dx in (-14,14):
            for dz in (-12,12):box("医生椅底脚",(16,4,6),(-215+dx,3,-387+dz),"FrameGraphite")
        shelf("犬科洗手池柜",-197,-740,72,43,87)
        oval("犬科水池外圈",(47,4,30),(-197,90,-741),"FrameSteel")
        oval("犬科水池内胆",(40,1.5,24),(-197,91.6,-741),"FrameGraphite")
        add("洗手池弯管",(17,20,4),(-197,101,-758),"FrameSteel",False,0,"ring")
        tube("洗手池消毒瓶",(8,15,8),(-222,96,-752),"GlassFrost")
        box("牵引存放护板",(2,36,50),(272,126,-443),"CounterSolid")
        for z in (-459,-443,-427):
            add("牵引环",(15,15,3),(269,128,z),"FrameSteel",False,90,"ring")
        return
    if room=="feline":
        board("猫科分区图",430,202,-784,123,52)
        shelf("猫科航空箱置物台",787,-736,114,54,90)
        carrier("猫科航空箱",782,92,-736,51,32,40)
        carrier("猫科躲避箱",838,92,-737,30,34,40)
        shelf("猫科独立检查工作台",745,-499,111,45,82)
        box("猫科软垫",(74,5,34),(738,86.5,-498),"feline_accent")
        box("猫科观察隔音背板",(3,75,80),(880,116,-446),"Timber")
        box("小型秤静态训练样件",(31,4,24),(767,88,-493),"JoineryCream")
        oval("小型秤托盘",(27,3,20),(767,91,-493),"feline_accent")
        box("小型秤显示窗",(10,.9,3),(767,90,-482),"FrameGraphite")
        return
    board("异宠设施分区图",1027,200,-784,127,53)
    shelf("异宠独立检查工作台",1295,-740,119,49,88)
    box("异宠检查台软托",(70,4,34),(1277,92,-737),"exotic_accent")
    shelf("爬宠环境柜",1386,-352,130,54,66)
    box("爬宠展示底盘",(127,7,50),(1386,71,-352),"DoorSeal")
    box("爬宠环境底材",(118,2,43),(1386,75,-352),"OakDark")
    for dx in (-61,61):
        for dz in (-22,22):
            box("爬宠箱立框",(3.3,62,3.3),(1386+dx,103,-352+dz),"FrameGraphite")
        box("爬宠箱侧玻璃",(1.4,59,41),(1386+dx,104,-352),"GlassClear")
    for z in (-374,-330):
        box("爬宠箱横框",(125,3.6,3),(1386,134,z),"FrameGraphite")
        box("爬宠箱透明面板",(119,59,1.4),(1386,103,z),"GlassClear")
    for i in range(9):
        box("爬宠箱顶通风条",(2,2.6,41),(1338+i*12,135,-352),"FrameSteel")
    oval("爬宠箱内遮蔽岩台",(46,14,26),(1371,81,-351),"Spandrel")
    oval("爬宠箱内水盘",(27,3.5,20),(1422,78,-351),"FrameSteel")
    box("环境温湿度显示外壳",(23,15,5),(1431,122,-326),"FrameGraphite")
    box("环境温湿度面板",(18,9,1),(1431,122,-323),"PanelGlow")
    tube("展示灯支杆",(3,36,3),(1431,153,-366),"FrameSteel")
    add("展示灯罩",(25,13,25),(1418,146,-361),"FrameGraphite",False,0,"shade")
    oval("展示灯透光面",(21,3,21),(1418,141,-361),"PanelGlow")
    carrier("鸟类转运箱",1334,91,-741,35,32,31)

def furnish(name,dims,pos,finish_name,solid=False):
    bevel=0 if name=="arrival_ramp" or name.startswith("landscape_tree_") else min(.8,*(v/8 for v in dims))
    return mount(name,dims,pos,finish_name,bevel,solid)

def mount_four_room_fixture(label,dims,pos,finish_name,solid,yaw,kind):
    bevel=min(.65,*(value/8 for value in dims)) if kind=="box" else 0
    node=mount("fixture",dims,pos,finish_name,bevel,solid,yaw,kind=kind,display_name=label)
    if kind=="sign":
        sign_uv(cmds.listRelatives(node,shapes=True,fullPath=True)[0],*dims[:2])

def export(selection, path, mode, reimport_count=None):
    cmds.select(selection,replace=True)
    if mode=="ma":
        cmds.file(path.as_posix(),exportSelected=True,type="mayaAscii",force=True,constructionHistory=False,
                  constraints=False,channels=True,expressions=False,shader=True)
    else:
        labels={}
        for node in cmds.ls(type="transform",long=True):
            if not cmds.attributeQuery("displayName",node=node,exists=True):continue
            text=cmds.getAttr(node+".displayName")
            if not text or text.isascii():continue
            labels[node]=text
            if not cmds.attributeQuery("hospitalDisplayNameUtf8",node=node,exists=True):
                cmds.addAttr(node,longName="hospitalDisplayNameUtf8",dataType="string")
            cmds.setAttr(node+".hospitalDisplayNameUtf8",text.encode("utf-8").hex(),type="string")
            cmds.deleteAttr(node+".displayName")
        target=path.as_posix()
        mel.eval('FBXResetExport')
        mel.eval('FBXExportInputConnections -v true')
        mel.eval('FBXExportSmoothMesh -v false')
        mel.eval('FBXExportBakeComplexAnimation -v true')
        mel.eval('FBXExportBakeComplexStart -v 1')
        mel.eval('FBXExportBakeComplexEnd -v 49')
        mel.eval('FBXExportEmbeddedTextures -v false')
        try:
            mel.eval('FBXExport -f "'+target+'" -s')
        finally:
            for node,text in labels.items():
                cmds.addAttr(node,longName="displayName",dataType="string")
                cmds.setAttr(node+".displayName",text,type="string")
                cmds.deleteAttr(node+".hospitalDisplayNameUtf8")



def fit_door_leaves(metadata):
    """Fit existing moving meshes to the geometric jambs, retaining hinge axes."""
    shapes = [n for n in cmds.ls(type="mesh", long=True)
              if cmds.attributeQuery("hospitalData", node=n, exists=True)]
    details = [(node, json.loads(cmds.getAttr(node + ".hospitalData"))) for node in shapes]
    edits = {}

    def bounds(nodes):
        return cmds.exactWorldBoundingBox(nodes)

    def resize(node, axis, origin, target, ratio):
        count = cmds.polyEvaluate(node, vertex=True)
        selection = om.MSelectionList()
        selection.add(node)
        mesh = om.MFnMesh(selection.getDagPath(0))
        points = mesh.getPoints(om.MSpace.kWorld)
        for point in points:
            setattr(point, axis, target + (getattr(point, axis) - origin) * ratio)
        assert len(points) == count
        mesh.setPoints(points, om.MSpace.kWorld)

    for door_id, door in metadata["doors"].items():
        cx, _, cz = [v * 100 for v in door["center"]]
        slide = any("travelZ" in leaf for leaf in door["leaves"].values())
        axis = 2 if slide else 0
        axis_name = "z" if slide else "x"
        center = cz if slide else cx
        across = 0 if slide else 2
        across_center = cx if slide else cz
        jambs = []
        for shape, tags in details:
            if tags.get("kind") != "jamb":
                continue
            box = bounds(shape)
            mid = (box[axis] + box[axis + 3]) / 2
            normal = (box[across] + box[across + 3]) / 2
            if abs(normal - across_center) < 5 and 55 < abs(mid - center) < 190:
                jambs.append((mid, box))
        panels = {
            leaf_id: [n for n, tags in details if tags.get("doorLeaf") == leaf_id]
            for leaf_id in door["leaves"]
        }
        if not any(panels.values()):
            continue
        left_boxes = [box for mid, box in jambs if mid < center]
        right_boxes = [box for mid, box in jambs if mid > center]
        if not left_boxes or not right_boxes:
            raise ValueError((door_id, "missing jambs", jambs))
        lo = max(box[axis + 3] for box in left_boxes)
        hi = min(box[axis] for box in right_boxes)
        ceiling = min(box[4] for _, box in jambs)
        assert hi - lo > 110 and ceiling > 200, (door_id, lo, hi, ceiling)
        door["passageHalfWidth"] = (hi - lo) / 200
        door["sensorAxis"] = "x" if slide else "z"
        old = {}
        new = {}
        for leaf_id, leaf in door["leaves"].items():
            components = panels[leaf_id]
            assert components, leaf_id
            left_leaf = leaf_id.endswith("_L")
            split = len(panels) == 2
            panel = components if slide else [n for n in components if "_door_leaf" in n]
            assert panel, leaf_id
            cmds.currentTime(25)
            closed = bounds(panel)
            old[leaf_id] = [round(v, 3) for v in closed]
            lower = lo + .45 if not split or left_leaf else center + .35
            upper = hi - .45 if not split or not left_leaf else center - .35
            floor = 1.25
            top = ceiling - .6
            for mesh in components:
                resize(mesh, "y", closed[1], floor, (top - floor) / (closed[4] - closed[1]))
            if slide:
                scale = (upper - lower) / (closed[axis + 3] - closed[axis])
                for mesh in components:
                    resize(mesh, axis_name, closed[axis], lower, scale)
                closed_pivot = (lower + upper) / 2
                original_pivot = leaf["pivot"][2] * 100 + leaf["travelZ"] * 100
                leaf["center"][1] = (closed_pivot - original_pivot) / 100
                leaf["size"][1] = (upper - lower) / 100
            else:
                # Keep the hinge edge fixed and fit the far edge in the closed coordinate system.
                hinge = leaf["pivot"][0] * 100
                old_far = closed[3] if left_leaf else closed[0]
                new_far = upper if left_leaf or not split and hinge < center else lower
                if not split and hinge < center:
                    old_far = closed[3]
                scale = (new_far - hinge) / (old_far - hinge)
                assert .8 < scale < 1.3, (leaf_id, scale, closed, lo, hi)
                for mesh in components:
                    if "_hinge_plate" not in mesh:
                        resize(mesh, axis_name, hinge, hinge, scale)
                closed = bounds(panel)
                sign = 1 if leaf["center"][1] > 0 else -1
                length = closed[3] - closed[0]
                leaf["center"][1] = sign * length / 200
                leaf["size"][1] = length / 100
            closed = bounds(panel)
            new[leaf_id] = [round(v, 3) for v in closed]
            assert abs(closed[1] - floor) < .02 and abs(closed[4] - top) < .02, leaf_id
        cmds.currentTime(1)
        edits[door_id] = {"opening_cm": [lo, hi, ceiling], "before": old, "closed": new}
    return edits


def build_ward_care():
    """Editable ward fixtures in centimetres, placed behind the teaching stations."""
    group=cmds.group(empty=True,name="Ward_Care_Stations",parent=sections["ward"])
    bounds={}
    def piece(key,label,size,position,material,parent=group,kind="box"):
        return mount(key,size,position,material,min(.6,min(size)*.2) if kind=="box" else 0,
                     group=parent,kind=kind,display_name=label)
    for i,x in enumerate((1585,1760,1960),1):
        z=1090
        bay=cmds.group(empty=True,name=f"ward_care_bay_{i:02}",parent=group)
        def add(key,label,size,pos,material,kind="box"):
            return piece(f"care_{i:02}_{key}",f"{i:02} {label}",size,pos,material,bay,kind)
        add("platform","护理床盘",(122,9,92),(x,44,z),"FrameSteel")
        add("mattress","防滑护理软垫",(111,6,80),(x,51,z),"ward_accent")
        for dx in (-54,54):
            for dz in (-38,38):
                add("leg","框架支脚",(5,35,5),(x+dx,21.5,z+dz),"FrameSteel")
                add("foot","防滑脚垫",(7,4,7),(x+dx,2,z+dz),"Rubber","tube")
        add("brace","框架背部横撑",(116,5,6),(x,15,z+38),"FrameSteel")
        add("rear","观察位背板",(122,81,4),(x,89,z+45),"JoineryCream")
        for side in (-1,1):
            add("side","侧护板",(3,54,88),(x+side*59,73,z),"JoineryCream")
            add("trim","侧护板收边",(4,4,89),(x+side*59,101,z),"FrameSteel")
        add("tray_handle","护理盘拉手",(29,3,4),(x,44,z-48),"FrameSteel")
        add("drinking_bowl","护理饮水碗",(21,5,21),(x+35,56,z+23),"FrameSteel","tube")
        add("drinking_water","饮水面",(16,.6,16),(x+35,58.7,z+23),"GlassFrost","tube")
        if i==1:
            add("iv_pole","输液立杆",(3.8,171,3.8),(x-61,88,z+37),"FrameSteel","tube")
            add("iv_crossbar","输液横杆",(27,3,4),(x-49,167,z+37),"FrameSteel")
            add("iv_bottle","透明输液瓶",(11,24,11),(x-40,150,z+37),"GlassClear","tube")
            add("iv_chamber","滴液观察腔",(4.5,13,4.5),(x-40,132,z+37),"GlassClear","tube")
            add("iv_tubing","输液管示意件",(1.5,40,1.5),(x-40,106,z+37),"GlassFrost","tube")
            node=mount("ward_iv_drop",(1.35,1.85,1.35),(x-40,136,z+37),"ward_accent",
                       group=bay,kind="oval",display_name="住院输液 · 教学模拟滴液")
            shape=cmds.listRelatives(node,shapes=True,fullPath=True)[0]
            tags=json.loads(cmds.getAttr(shape+".hospitalData"))
            tags["environmentMotion"]="ward-iv-drop"
            cmds.setAttr(shape+".hospitalData",json.dumps(tags),type="string")
        bounds[f"ward_care_bay_{i:02}"]=[(x-64)/100,0,(z-51)/100,(x+63)/100,1.77,(z+47)/100]
    piece("care_panel_back","住院信息板外框",(133,53,4),(1760,168,1133),"FrameGraphite")
    panel=piece("room_screen_ward-board","住院教学信息板",(126,46,.4),(1760,168,1130.8),"FrameGraphite",kind="screen")
    cmds.xform(panel,worldSpace=True,rotation=(0,180,0))
    return group,bounds


def install_character_assets(scope,anchors_only=False):
    """Import the same independently editable skinned sources as the runtime placements."""
    library=MODELS/"04_家具及辅助陈设/Maya整改"
    labels={"receptionist":"前台接待员","care-worker":"护理工作人员","canine-companion":"犬外观观察样件",
            "animal_cat":"猫外观观察样件","animal_owl":"鸟类外观观察样件"}
    records=[]
    for row in manifest.get("scene_characters",[]):
        if row["room"] not in scope:
            continue
        key=row["id"].replace("-","_")
        path=(library/(labels[row["asset"]]+".ma")).resolve(strict=True)
        assert path.is_relative_to(library.resolve())
        existing=cmds.ls("SceneActor_"+key,type="transform",long=True)
        if existing:
            cmds.delete(existing)
        anchor=cmds.ls("ActorAnchor_"+key,type="transform",long=True)
        if anchor:
            cmds.delete(anchor)
        namespace="actor_"+key
        if cmds.namespace(exists=namespace):
            cmds.namespace(removeNamespace=namespace,deleteNamespaceContent=True)
        parent=cmds.group(empty=True,name="ActorAnchor_"+key,parent=sections[row["room"]])
        cmds.xform(parent,ws=True,t=[v*100 for v in row["position"]],ro=(0,math.degrees(row["yaw"]),0))
        for attr,value in (("anchorId",row["id"]),("supportSurface",row.get("support_surface","floor"))):
            cmds.addAttr(parent,longName=attr,dataType="string")
            cmds.setAttr(parent+"."+attr,value,type="string")
        if anchors_only:
            records.append({"id":row["id"],"anchor":parent,"position":row["position"]})
            continue
        new=cmds.file(path.as_posix(),i=True,type="mayaAscii",namespace=namespace,
                      returnNewNodes=True,executeScriptNodes=False)
        root_name=row["asset"].replace("-","_")+"_Source"
        node=next(n for n in new if n.endswith(":"+root_name))
        source_world=om.MMatrix(cmds.xform(node,q=True,ws=True,m=True))
        shapes=[n for n in cmds.listRelatives(node,ad=True,type="mesh",fullPath=True)
                if not cmds.getAttr(n+".intermediateObject")]
        bounds=cmds.exactWorldBoundingBox(shapes)
        scale=row["height"]*100/(bounds[4]-bounds[1])
        children_root=cmds.group(empty=True,name="SceneActor_"+key,parent=parent)
        node=cmds.parent(node,children_root,relative=True)[0]
        cmds.setAttr(node+".scale",scale,scale,scale)
        cmds.setAttr(node+".translateY",-bounds[1]*scale)
        # Move the bind matrices into the same assembled space as the source root.
        placement=source_world.inverse()*om.MMatrix(cmds.xform(node,q=True,ws=True,m=True))
        inverse=placement.inverse()
        for skin in cmds.ls(new,type="skinCluster"):
            geometry=om.MMatrix(cmds.getAttr(skin+".geomMatrix"))
            cmds.setAttr(skin+".geomMatrix",*(geometry*placement),type="matrix")
            for index in cmds.getAttr(skin+".bindPreMatrix",multiIndices=True):
                plug=f"{skin}.bindPreMatrix[{index}]"
                rest=om.MMatrix(cmds.getAttr(plug))
                cmds.setAttr(plug,*(inverse*rest),type="matrix")
        assembled_shapes=[n for n in cmds.listRelatives(node,ad=True,type="mesh",fullPath=True)
                          if not cmds.getAttr(n+".intermediateObject")]
        actual=cmds.exactWorldBoundingBox(assembled_shapes)
        if abs(actual[1]-row["position"][1]*100)>.2 or abs(actual[4]-actual[1]-row["height"]*100)>.2:
            raise ValueError((row["id"],"装配蒙皮坐标",actual))
        for attr,value in (("actorId",row["id"]),("displayName",row["role"])):
            cmds.addAttr(children_root,longName=attr,dataType="string")
            cmds.setAttr(children_root+"."+attr,value,type="string")
        records.append({"id":row["id"],"source":path.relative_to(ROOT).as_posix(),"meshes":len(shapes),
                        "heightM":row["height"],"position":row["position"]})
    return records


def door_grip_dimensions():
    """Read editable independent mother geometry, before processing any assembly."""
    library=MODELS/"04_家具及辅助陈设/Maya整改"
    dimensions={}
    pairs=(("B01-DoubleDoor","surgery","_door_lever"),("B06-ClinicDoor","swing","_door_lever"),
           ("B07-SlidingGlassEntry","slide","_sliding_pull"))
    for asset,key,part in pairs:
        path=(library/(asset+".ma")).resolve(strict=True)
        assert path.is_relative_to(library.resolve())
        cmds.file(path.as_posix(),open=True,force=True,executeScriptNodes=False)
        cmds.currentTime(1)
        measures=[]
        for shape in cmds.ls(type="mesh",long=True):
            if part not in shape.rsplit("|",1)[-1]:continue
            box=cmds.exactWorldBoundingBox(shape)
            measures.append(box[4]-box[1])
        assert len(measures) in (2,4) and max(measures)-min(measures)<.001, (asset,measures)
        assert .5<measures[0]<35, (asset,measures)
        dimensions[key]=measures[0]
    return dimensions


def sync_door_grips(metadata,dimensions):
    """Transfer grip height to current assemblies while retaining leaf IDs and transforms."""
    catalog={leaf:door for door,row in metadata["doors"].items() for leaf in row["leaves"]}
    result={}
    for shape in cmds.ls(type="mesh",long=True):
        name=shape.rsplit("|",1)[-1]
        if not any(piece in name for piece in ("_door_lever","_sliding_pull")):continue
        if not cmds.attributeQuery("hospitalData",node=shape,exists=True):continue
        leaf=json.loads(cmds.getAttr(shape+".hospitalData")).get("doorLeaf")
        if leaf not in catalog:continue
        door=catalog[leaf]
        motion="slide" if door.endswith("-entry") else "surgery" if door=="surgery" else "swing"
        box=cmds.exactWorldBoundingBox(shape)
        lo,hi=box[1],box[4]
        target=dimensions[motion]
        if abs((hi-lo)-target)<.01:continue
        selection=om.MSelectionList()
        selection.add(shape)
        mesh=om.MFnMesh(selection.getDagPath(0))
        points=mesh.getPoints(om.MSpace.kWorld)
        center=(lo+hi)/2
        for i in range(len(points)):
            point=points[i]
            point.y=center+(point.y-center)*target/(hi-lo)
            points[i]=point
        mesh.setPoints(points,om.MSpace.kWorld)
        after=cmds.exactWorldBoundingBox(shape)
        assert abs((after[4]-after[1])-target)<.01, (shape,after,target)
        result.setdefault(door,[]).append({"part":name,"heightBeforeCm":hi-lo,"heightAfterCm":target})
    return result


def refresh_room_fixtures():
    """Edit the original Maya scenes, then validate staged exchanges before replacing them."""
    target_dirs=(SHELL,ROOMS,OUTPUT)
    for folder in target_dirs:
        assert folder.resolve(strict=True).is_relative_to(ROOT), folder
    stage=WORK/("门体母件同步" if SYNC_DOOR_GRIPS else "前台布置导出" if RECEPTION_LAYOUT else "角色装配导出" if SCENE_ACTORS else "住院护理导出" if WARD_CARE else "设施装配同步" if FIXTURE_MODE else "门扇交换" if FIT_DOORS else "科室设施导出")
    rollback=ROOT/"07_测试验收/归档回滚/候诊导视与助手"/(
        "门体母件把手同步前" if SYNC_DOOR_GRIPS else "前台饮水区调整前" if RECEPTION_LAYOUT else "角色装配前" if SCENE_ACTORS else "住院护理建设前" if WARD_CARE else "设施母件同步前" if FIXTURE_MODE else "全院门扇适配前" if FIT_DOORS else
        "窗外景观精修前" if REFINE_WINDOWS else "科室设施增补前")
    if REFINE_PHARMACY:
        stage=WORK/"第五批药房展柜同步"
        rollback=ROOT/"07_测试验收/归档回滚/第五批药房展柜倒角前"
    if SCENE_ACTORS:
        rollback=ROOT/"07_测试验收/归档回滚/角色空间锚点整改前"
    if RECEPTION_TRAFFIC:
        stage=WORK/"前台通行整改导出"
        rollback=ROOT/"07_测试验收/归档回滚/前台通行整改前"
    for folder in (stage,rollback):
        assert folder.resolve().is_relative_to(ROOT)
        folder.mkdir(parents=True,exist_ok=True)
    tracked=[]
    reports={}
    previous_specs=dict(materials)
    dimensions=door_grip_dimensions() if SYNC_DOOR_GRIPS else {}
    if FIXTURE_MODE:
        spec=importlib.util.spec_from_file_location("fixture_sync",Path(__file__).with_name("fixture-sync.py"))
        fixture_sync=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixture_sync)
        binding_file=MODELS/"08_完整模型交付清单/设施母件装配索引.json"
        library=MODELS/"04_家具及辅助陈设/Maya整改"
        assert binding_file.resolve().is_relative_to(ROOT) and library.resolve().is_relative_to(ROOT)
        if FIXTURE_MODE=="--bind-fixtures":
            if binding_file.exists():
                raise ValueError("绑定索引已存在")
            cmds.file((SHELL/"Hospital-Maya.ma").as_posix(),open=True,force=True,executeScriptNodes=False)
            cmds.currentTime(1)
            bindings={}
            report=fixture_sync.transplant(cmds,om,library,bindings,UPDATE_ROOMS,{},bind=True)
            if any(row["updated"] for row in report.values()):
                raise ValueError(("初次绑定需与正式建筑现状一致",report))
            binding_file.write_text(json.dumps(bindings,ensure_ascii=False,indent=2),encoding="utf8")
            print(report,flush=True)
            return
        bindings=json.loads(binding_file.read_bytes())

    def read_glb(path):
        with path.open("rb") as stream:
            header=stream.read(20)
            document=json.loads(stream.read(struct.unpack_from("<I",header,12)[0]))
            stream.read(8)
            return document,stream.read()

    def refine_pharmacy_master():
        asset="药品展示柜"
        source=library/(asset+".ma")
        ma,fbx,out=(stage/(asset+extension) for extension in (".ma",".fbx",".glb"))
        original_glb=source.with_suffix(".glb")
        cmds.file(source.as_posix(),open=True,force=True,executeScriptNodes=False)
        cmds.currentTime(1)
        meshes=cmds.ls(type="mesh",long=True,noIntermediate=True)
        key=fixture_sync.DISPLAY_PLINTH
        shape=fixture_sync.parts(cmds,meshes,fixture_sync.FIXTURES[asset][1])[key][0]
        before=fixture_sync.mesh_snapshot(cmds,om,shape)
        authored=fixture_sync.round_display_plinth(cmds,om,shape)
        after=fixture_sync.mesh_snapshot(cmds,om,shape)
        if not authored["changedVertices"]:
            return library
        fixture_sync.assert_same_mesh_contract(before,after)
        targets=[node for node in cmds.ls(assemblies=True,long=True)
                 if cmds.listRelatives(node,allDescendents=True,type="mesh")]
        cmds.file(rename=ma.as_posix())
        cmds.file(save=True,type="mayaAscii",force=True)
        patch=fixture_sync.patch_fixture_glb(cmds,om,writer,original_glb,out,{key:shape})
        export(targets,fbx,"fbx")
        results=fixture_sync.validate_exchanges(cmds,om,exchange,ma,fbx,{key:after},len(meshes))
        reports[asset]={**authored,**patch,**results,"motherDAG":shape}
        tracked.extend(zip((ma,fbx,out),(source,source.with_suffix(".fbx"),original_glb)))
        return stage

    def inherited_specs(doc,binary):
        output={}
        def image(texture):
            record=doc["images"][doc["textures"][texture["index"]]["source"]]
            view=doc["bufferViews"][record["bufferView"]]
            offset=view.get("byteOffset",0)
            data=binary[offset:offset+view["byteLength"]]
            suffix=".png" if record["mimeType"]=="image/png" else ".jpg"
            name=Path(record["name"]+suffix).name
            original=MAPS/name
            if original.is_file() and original.read_bytes()==data:return original
            path=stage/name
            if not path.exists() or path.read_bytes()!=data:path.write_bytes(data)
            return path
        for old in doc["materials"]:
            pbr=old["pbrMetallicRoughness"]
            color=pbr["baseColorFactor"]
            data={"name":old["name"],"linear":color[:3],"alpha":color[3],
                  "metal":pbr["metallicFactor"],"rough":pbr["roughnessFactor"]}
            for source,key in ((pbr,"baseColorTexture"),(pbr,"metallicRoughnessTexture"),
                               (old,"normalTexture"),(old,"occlusionTexture")):
                if key in source:
                    field={"baseColorTexture":"base_map","metallicRoughnessTexture":"rough_map",
                           "normalTexture":"normal_map","occlusionTexture":"ao_map"}[key]
                    data[field]=image(source[key])
            if "emissiveFactor" in old:data["emission"]=old["emissiveFactor"]
            output[old["name"]]=data
        return output

    def add_landscape():
        global current
        current="public"
        for wall,side in ((front,1),(rear,-1)):
            for x in (0,600,1800,2400):
                z=wall+side*94
                mount("window_planter_body",(124,29,54),(x,15,z),"Spandrel",.7,True,
                      display_name="窗外常绿景观花槽")
                mount("window_planter_lip",(132,3.2,60),(x,31,z),"CounterSolid",
                      display_name="窗外景观花槽收边")
                for offset in (-42,0,42):
                    mount("window_plant_trunk",(5,57,5),(x+offset,61,z+side*7),"Timber",
                          kind="tube",display_name="窗外绿化树干")
                    mount("window_plant_crown",(56,58,50),(x+offset,104,z+side*12),"Upholstery",
                          kind="oval",display_name="窗外常绿树冠")

    def replace_window_glass():
        if not cmds.objExists("WindowClearSG"):
            finish("WindowClear",*finish_inputs["WindowClear"])
        count=0
        for shape in cmds.ls(type="mesh",long=True):
            if not cmds.attributeQuery("hospitalData",node=shape,exists=True):continue
            data=json.loads(cmds.getAttr(shape+".hospitalData"))
            if data.get("kind")!="window":continue
            cmds.sets(shape,e=True,forceElement="WindowClearSG")
            cmds.setAttr(shape+".hospitalFinish","WindowClear",type="string")
            count+=1
        if count<8:raise ValueError("未找到足够的原建筑窗玻璃网格")
        return count

    def adjust_reception(metadata):
        shifts=(
            ((-236,242),(130,-139)),
            ((-236,402),(194,-139)),
            ((202,48),(258,-139)),
            ((270,48),(322,-139)),
        )
        updates={}
        nodes=cmds.listRelatives(sections["reception"],children=True,type="transform",fullPath=True) or []
        for node in nodes:
            leaf=node.split("|")[-1]
            shapes=cmds.listRelatives(node,shapes=True,fullPath=True) or []
            if not shapes or not cmds.attributeQuery("hospitalData",node=shapes[0],exists=True):continue
            data=json.loads(cmds.getAttr(shapes[0]+".hospitalData"))
            x,y,z=cmds.xform(node,q=True,ws=True,t=True)
            if leaf.startswith("reception_seat_"):
                for (sx,sz),(tx,tz) in shifts:
                    if abs(x-sx)<32 and abs(z-sz)<30:
                        updates[leaf]=(tx-sx,tz-sz)
                        break
            if data.get("displayName","").startswith("候诊茶几"):updates[leaf]=(422,-388)
            if leaf in updates:
                dx,dz=updates[leaf]
                cmds.xform(node,ws=True,t=(x+dx,y,z+dz))
        for box in metadata.get("colliders",[]):
            if box["id"] not in updates:continue
            dx,dz=updates[box["id"]]
            for offset in (0,3):
                box["bounds"][offset]+=dx/100
                box["bounds"][offset+2]+=dz/100
        if not any(cmds.objExists(sections["reception"]+"|reception_room_water_bowl"+suffix) for suffix in ("","1")):
            for name,dim,location,material in (
                ("宠物饮水区水碗",(21,6,21),(523,3,-68),"FrameSteel"),
                ("宠物饮水区碗内水面",(16,.8,16),(523,5.8,-68),"GlassFrost")):
                mount("room_water_bowl",dim,location,material,kind="tube",display_name=name)

    def move_reception_fixtures(metadata,assembled):
        nodes=cmds.listRelatives(sections["reception"],children=True,type="transform",fullPath=True) or []
        cabinet=[node for node in nodes if node.split("|")[-1].startswith("reception_front_care_station_")]
        body=[node for node in cabinet if node.endswith("_carcass")]
        if len(body)!=1:
            raise ValueError(("前台三斗柜",body))
        shift=RECEPTION_CABINET_X-cmds.xform(body[0],q=True,ws=True,t=True)[0]
        for node in cabinet:
            x,y,z=cmds.xform(node,q=True,ws=True,t=True)
            cmds.xform(node,ws=True,t=(x+shift,y,z))
        removed=[]
        for node in nodes:
            if not cmds.attributeQuery("displayName",node=node,exists=True):
                continue
            label=cmds.getAttr(node+".displayName")
            if label and label.startswith(("候诊盆栽","宠物饮水区水碗","宠物饮水区碗内水面")):
                removed.append(node.split("|")[-1])
                cmds.delete(node)
        if "colliders" in metadata:
            metadata["colliders"]=[box for box in metadata["colliders"] if box["id"] not in removed]
            for box in metadata["colliders"]:
                if box["id"]=="reception_front_care_station_carcass":
                    for index in (0,3):
                        box["bounds"][index]=round(box["bounds"][index]+shift/100,6)
        if assembled:
            room=next(row for row in rooms if row["id"]=="reception")
            placements={row["id"]:row["position"] for row in room["devices"]
                        if row["asset"] in {"A06","A08","A09","A10","A12"}}
            for instance_id,position in placements.items():
                matches=[node for node in cmds.ls(type="transform",long=True)
                         if cmds.attributeQuery("teachingPlacement",node=node,exists=True)
                         and cmds.getAttr(node+".teachingPlacement")==instance_id]
                if len(matches)!=1:
                    raise ValueError((instance_id,matches))
                cmds.xform(matches[0],ws=True,t=[value*100 for value in position])
        return {"cabinetShiftCm":shift,"removed":removed}

    if PHARMACY_PUBLISH:
        directories={PHARMACY_TARGETS[0]:library, "Hospital-Maya":SHELL,"Hospital-Assembled":SHELL,
                     "pharmacy":ROOMS,"pharmacy-Assembled":ROOMS}
        for stem in PHARMACY_TARGETS:
            outputs=[directories[stem]/(stem+ext) for ext in (".ma",".fbx",".glb")]
            if stem=="Hospital-Maya":
                outputs[-1]=OUTPUT/"hospital.glb"
            summary=stage/(stem+".validation.json")
            verified=json.loads(summary.read_bytes())
            files=[stage/out.name for out in outputs] if stem!="Hospital-Maya" else [
                stage/(stem+ext) for ext in (".ma",".fbx",".glb")]
            for source,destination,row in zip(files,outputs,verified["files"],strict=True):
                for path in (source,destination):
                    if not path.resolve(strict=True).is_relative_to(ROOT):
                        raise ValueError(("药房发布路径超出项目范围",path))
                if row!={"name":source.name,"sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
                         "productionBefore":hashlib.sha256(destination.read_bytes()).hexdigest()}:
                    raise ValueError(("待提交文件或正式版本在暂存后发生变化",source,destination))
                tracked.append((source,destination))
            reports[stem]=verified["report"]
    master_stage=None
    if not PHARMACY_PUBLISH and REFINE_PHARMACY:
        if not PHARMACY_STAGE_ONLY or PHARMACY_BATCH==[PHARMACY_TARGETS[0]]:
            master_stage=refine_pharmacy_master()
        else:
            master=stage/(PHARMACY_TARGETS[0]+".ma")
            record=json.loads((stage/(PHARMACY_TARGETS[0]+".validation.json")).read_bytes())
            if record["files"][0]["sha256"]!=hashlib.sha256(master.read_bytes()).hexdigest():
                raise ValueError("待同步药房母件版本不一致")
            master_stage=stage

    def edit_scene(folder,stem,glb,scope):
        source=folder/(stem+".ma")
        assert all(path.resolve(strict=True).is_relative_to(ROOT) for path in (source,source.with_suffix(".fbx"),glb))
        cmds.file(source.as_posix(),open=True,force=True,executeScriptNodes=False)
        cmds.currentTime(1)
        doc,binary=read_glb(glb)
        metadata=doc.get("extras",{})
        fixture_report={}
        if FIXTURE_MODE:
            updated_meshes={}
            if REFINE_PHARMACY:
                preserve_extras=json.dumps(metadata,sort_keys=True)
            fixture_report=fixture_sync.transplant(
                cmds,om,library,bindings,scope,metadata,
                verify=FIXTURE_MODE=="--verify-fixture-sync",
                staged_library=master_stage,
                updated_meshes=updated_meshes,
            )
            if REFINE_PHARMACY and json.dumps(metadata,sort_keys=True)!=preserve_extras:
                raise ValueError((stem,"底座精修改变了原有碰撞或运行数据"))

            if not any(row["updated"] for row in fixture_report.values()):
                reports[stem]={"fixtures":fixture_report,"unchanged":True}
                return
        door_measurements=(fit_door_leaves(metadata) if FIT_DOORS else
                           sync_door_grips(metadata,dimensions) if SYNC_DOOR_GRIPS else {})
        if (FIT_DOORS or SYNC_DOOR_GRIPS) and not door_measurements:
            return
        materials.clear()
        materials.update(previous_specs)
        for key,mat in inherited_specs(doc,binary).items():
            materials.setdefault(key,mat)
        parts.clear()
        colliders.clear()
        if REPOSITION_SCALE:
            scale_nodes=[node for node in cmds.ls(type="transform",long=True)
                         if cmds.attributeQuery("teachingPlacement",node=node,exists=True)
                         and cmds.getAttr(node+".teachingPlacement")=="2-22.Z01.06"]
            if len(scale_nodes)!=1:raise ValueError((stem,"候诊秤实例数量",scale_nodes))
            position=next(room["scale_instance"]["position"] for room in rooms if room["id"]=="reception")
            cmds.xform(scale_nodes[0],ws=True,t=tuple(value*100 for value in position))
        for section in sorted(scope):
            global current
            current=section
            group=cmds.ls(section,type="transform",long=True)
            if len(group)!=1:raise ValueError((stem,section,group))
            sections[section]=group[0]
            if REPOSITION_SCALE or VERIFY_EXCHANGE or FIXTURE_MODE or WARD_CARE or SCENE_ACTORS or RECEPTION_LAYOUT or RECEPTION_TRAFFIC:continue
            if any("_teaching_fixture" in node for node in (cmds.listRelatives(group[0],children=True) or [])):
                raise ValueError("场景已经包含本批增补节点，避免重复生成："+stem)
            if section=="reception":adjust_reception(metadata)
            else:add_specialized_room_assets(section)
        if WARD_CARE:
            component=stage/"住院护理位.ma"
            assert not cmds.ls("*Ward_Care_Stations",type="transform"), stem
            if stem=="Hospital-Maya":
                group,bounds=build_ward_care()
                cmds.select(group,replace=True)
                cmds.file(component.as_posix(),exportSelected=True,type="mayaAscii",shader=True,force=True)
                (stage/"护理位碰撞.json").write_text(json.dumps(bounds),encoding="utf8")
                destination=MODELS/"04_家具及辅助陈设/Maya整改/住院护理位.ma"
                assert not destination.exists()
                tracked.append((component,destination))
            else:
                imported=cmds.file(component.as_posix(),i=True,type="mayaAscii",namespace="wardCare",
                                   returnNewNodes=True,executeScriptNodes=False)
                group=next(n for n in imported if n.endswith(":Ward_Care_Stations"))
                cmds.parent(group,sections["ward"])
                bounds=json.loads((stage/"护理位碰撞.json").read_bytes())
            if "colliders" in metadata:
                metadata["colliders"].extend({"id":key,"section":"ward","bounds":box}
                                               for key,box in bounds.items())
            for node in cmds.ls("reception_room_water_bowl*",type="transform",long=True):
                # A08 already provides the reusable, interactive drinking bowl.
                cmds.delete(node)
        if RECEPTION_LAYOUT:
            room=next(row for row in rooms if row["id"]=="reception")
            placement=next(row for row in room["devices"] if row["asset"]=="A08")
            nodes=[n for n in cmds.ls(type="transform",long=True)
                   if cmds.attributeQuery("teachingPlacement",node=n,exists=True)
                   and cmds.getAttr(n+".teachingPlacement")==placement["id"]]
            assert len(nodes)==1,(stem,placement,nodes)
            cmds.xform(nodes[0],ws=True,t=[v*100 for v in placement["position"]])
            for node in cmds.ls("reception_room_water_bowl*",type="transform",long=True):
                cmds.delete(node)
        traffic_report=move_reception_fixtures(metadata,"Assembled" in stem) if RECEPTION_TRAFFIC else None
        actor_report=install_character_assets(scope,anchors_only=SCENE_ACTORS and "Assembled" not in stem) if SCENE_ACTORS or RECEPTION_LAYOUT else []
        glass_count=0
        if REFINE_WINDOWS:
            sections["public"]=cmds.ls("public",type="transform",long=True)[0]
            glass_count=replace_window_glass()
            if not cmds.ls("public_window_planter_body*",type="transform"):
                add_landscape()
        if "colliders" in metadata:metadata["colliders"].extend(colliders)
        meshes=[n for n in cmds.ls(type="mesh",long=True) if not cmds.getAttr(n+".intermediateObject")
                and cmds.attributeQuery("hospitalFinish",node=n,exists=True)]
        unknown={cmds.getAttr(n+".hospitalFinish") for n in meshes}-materials.keys()
        if unknown:raise ValueError((stem,unknown))
        targets=[n for n in cmds.ls(assemblies=True,long=True)
                 if cmds.listRelatives(n,ad=True,type="mesh")]
        ma,fbx,out=(stage/(stem+ext) for ext in (".ma",".fbx",".glb"))
        texture_paths=set()
        texture_locations={}
        for node in cmds.ls(type="file"):
            value=cmds.getAttr(node+".fileTextureName")
            if not value:continue
            relative=texture_locations.get(value)
            if relative is None:
                original=Path(value)
                path=original if original.is_absolute() else MODELS/original
                path=path.resolve(strict=True)
                assert path.is_relative_to(MODELS),(stem,value,path)
                relative=path.relative_to(MODELS).as_posix()
                texture_locations[value]=relative
            if relative!=value:
                cmds.setAttr(node+".fileTextureName",relative,type="string")
            texture_paths.add(relative)
        cmds.file(rename=ma.as_posix())
        if REFINE_PHARMACY:
            print(stem,"saving native Maya",flush=True)
        cmds.file(save=True,type="mayaAscii",force=True)
        if REFINE_PHARMACY:
            print(stem,"exporting FBX",flush=True)
        if fbx.stem.endswith("-Assembled"):
            helper = runpy.run_path(str(Path(__file__).with_name("assembled_skin.py")))
            helper["prepare_assembled_skins"]()
        export(targets,fbx,"fbx")
        if REFINE_PHARMACY:
            print(stem,"patching GLB and reopening files",flush=True)
            target=bindings["药品展示柜"][fixture_sync.DISPLAY_PLINTH]
            if set(updated_meshes)!={target}:
                raise ValueError((stem,"出现展柜底座以外的变化",list(updated_meshes)))
            patch=fixture_sync.patch_fixture_glb(cmds,om,writer,glb,out,updated_meshes)
            snapshots={key:fixture_sync.mesh_snapshot(cmds,om,shape) for key,shape in updated_meshes.items()}
            expected_meshes=len(cmds.ls(type="mesh",long=True,noIntermediate=True))
            checks=fixture_sync.validate_exchanges(cmds,om,exchange,ma,fbx,snapshots,expected_meshes)
            reports[stem]={**patch,**checks,"fixtures":fixture_report,"fixtureDAG":updated_meshes}
            print(stem,reports[stem],flush=True)
            tracked.extend(zip((ma,fbx,out),(source,source.with_suffix(".fbx"),glb)))
            return
        if SCENE_ACTORS or RECEPTION_LAYOUT:
            report={"sceneActors":actor_report,"separateSkinnedGLB":True}
            tracked.extend(zip((ma,fbx),(source,source.with_suffix(".fbx"))))
        else:
            report=writer.export_glb(cmds,om,meshes,out,materials,metadata,keep_mesh_hierarchy="Assembled" in stem)
            tracked.extend(zip((ma,fbx,out),(source,source.with_suffix(".fbx"),glb)))
        cmds.file(ma.as_posix(),open=True,force=True,executeScriptNodes=False)
        expected_meshes=sum(not cmds.getAttr(n+".intermediateObject") for n in cmds.ls(type="mesh",long=True))
        cmds.file(new=True,force=True)
        cmds.file(fbx.as_posix(),i=True,type="FBX",executeScriptNodes=False)
        recovered=exchange.restore_chinese_labels(cmds)
        exported=[m for m in cmds.ls(type="mesh",long=True) if not cmds.getAttr(m+".intermediateObject")]
        if len(exported)!=expected_meshes:raise ValueError((stem,len(exported),expected_meshes))
        reports[stem]={**report,"fbxMeshes":len(exported),
                       "chineseLabelsRecovered":recovered,"relativeTexturePaths":sorted(texture_paths)}
        if REFINE_WINDOWS:reports[stem]["windowMeshes"]=glass_count
        if FIT_DOORS or SYNC_DOOR_GRIPS:reports[stem]["doors"]=door_measurements
        if FIXTURE_MODE:reports[stem]["fixtures"]=fixture_report
        if traffic_report:reports[stem]["receptionTraffic"]=traffic_report
        print(stem, reports[stem],flush=True)

    if PHARMACY_PUBLISH:
        pass
    elif PHARMACY_BATCH==[PHARMACY_TARGETS[0]]:
        pass
    elif PHARMACY_STAGE_ONLY:
        selected=PHARMACY_BATCH[0]
        if selected=="Hospital-Maya":
            edit_scene(SHELL,selected,OUTPUT/"hospital.glb",{"pharmacy"})
        elif selected=="Hospital-Assembled":
            edit_scene(SHELL,selected,SHELL/(selected+".glb"),{"pharmacy"})
        else:
            edit_scene(ROOMS,selected,ROOMS/(selected+".glb"),{"pharmacy"})
    elif RECEPTION_TRAFFIC:
        edit_scene(SHELL,"Hospital-Maya",OUTPUT/"hospital.glb",{"reception"})
        for stem in ("Public-Corridor","Hospital-Assembled"):
            edit_scene(SHELL,stem,SHELL/(stem+".glb"),{"reception"})
        for stem in ("reception","reception-Assembled"):
            edit_scene(ROOMS,stem,ROOMS/(stem+".glb"),{"reception"})
    elif RECEPTION_LAYOUT:
        edit_scene(SHELL,"Hospital-Assembled",SHELL/"Hospital-Assembled.glb",{"reception"})
        edit_scene(ROOMS,"reception-Assembled",ROOMS/"reception-Assembled.glb",{"reception"})
    elif SCENE_ACTORS:
        scope={row["room"] for row in manifest["scene_characters"]}
        if ACTOR_ROOM_FILTER:
            if not ACTOR_ROOM_FILTER<=scope:
                raise ValueError(("角色装配科室",ACTOR_ROOM_FILTER))
            scope=ACTOR_ROOM_FILTER
        edit_scene(SHELL,"Hospital-Assembled",SHELL/"Hospital-Assembled.glb",scope)
        for room in sorted(scope):
            stem=room+"-Assembled"
            edit_scene(ROOMS,stem,ROOMS/(stem+".glb"),{room})
        for room in sorted(scope&{"canine","lab","pharmacy","exotic","grooming"}):
            edit_scene(ROOMS,room,ROOMS/(room+".glb"),{room})
    elif WARD_CARE:
        edit_scene(SHELL,"Hospital-Maya",OUTPUT/"hospital.glb",{"ward"})
        edit_scene(SHELL,"Hospital-Assembled",SHELL/"Hospital-Assembled.glb",{"ward"})
        for stem in ("ward","ward-Assembled"):
            edit_scene(ROOMS,stem,ROOMS/(stem+".glb"),{"ward"})
    elif FIXTURE_MODE:
        scope={"pharmacy"} if REFINE_PHARMACY else UPDATE_ROOMS-{"reception"}
        edit_scene(SHELL,"Hospital-Maya",OUTPUT/"hospital.glb",scope)
        edit_scene(SHELL,"Hospital-Assembled",SHELL/"Hospital-Assembled.glb",scope)
        for room in sorted(scope):
            for stem in (room,room+"-Assembled"):
                edit_scene(ROOMS,stem,ROOMS/(stem+".glb"),{room})
        if FIXTURE_MODE=="--verify-fixture-sync":
            tracked.clear()
    elif FIT_DOORS or SYNC_DOOR_GRIPS:
        edit_scene(SHELL,"Hospital-Maya",OUTPUT/"hospital.glb",set())
        edit_scene(SHELL,"Public-Corridor",SHELL/"Public-Corridor.glb",set())
        edit_scene(SHELL,"Hospital-Assembled",SHELL/"Hospital-Assembled.glb",set())
        for room in rooms:
            for stem in (room["id"], room["id"]+"-Assembled"):
                edit_scene(ROOMS,stem,ROOMS/(stem+".glb"),set())
    elif not REPOSITION_SCALE:
        edit_scene(SHELL,"Hospital-Maya",OUTPUT/"hospital.glb",set() if REFINE_WINDOWS else UPDATE_ROOMS)
        edit_scene(SHELL,"Public-Corridor",SHELL/"Public-Corridor.glb",set() if REFINE_WINDOWS else {"reception"})
        if not REFINE_WINDOWS:
            for section in sorted(UPDATE_ROOMS):
                edit_scene(ROOMS,section,ROOMS/(section+".glb"),{section})
    if not FIT_DOORS and not SYNC_DOOR_GRIPS and not FIXTURE_MODE and not WARD_CARE and not SCENE_ACTORS and not RECEPTION_LAYOUT and not RECEPTION_TRAFFIC:
        edit_scene(SHELL,"Hospital-Assembled",SHELL/"Hospital-Assembled.glb",
                   set() if REFINE_WINDOWS else {"reception"} if REPOSITION_SCALE else UPDATE_ROOMS)
    if not FIT_DOORS and not SYNC_DOOR_GRIPS and not REFINE_WINDOWS and not FIXTURE_MODE and not WARD_CARE and not SCENE_ACTORS and not RECEPTION_LAYOUT and not RECEPTION_TRAFFIC:
        for section in (["reception"] if REPOSITION_SCALE else sorted(UPDATE_ROOMS)):
            stem=section+"-Assembled"
            edit_scene(ROOMS,stem,ROOMS/(stem+".glb"),{section})
    if PHARMACY_STAGE_ONLY:
        stem,=PHARMACY_BATCH
        if len(tracked)!=3 or stem not in reports:
            raise ValueError(("药房单场景暂存成果不完整",stem))
        summary=stage/(stem+".validation.json")
        summary.write_text(json.dumps({"report":reports[stem],"files":[
            {"name":source.name,"sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
             "productionBefore":hashlib.sha256(destination.read_bytes()).hexdigest()}
            for source,destination in tracked]},ensure_ascii=False,indent=2),encoding="utf-8")
        return
    for _,destination in tracked:
        saved=rollback/destination.relative_to(ROOT)
        assert saved.resolve().is_relative_to(ROOT)
        saved.parent.mkdir(parents=True,exist_ok=True)
        if destination.exists() and not saved.exists():shutil.copy2(destination,saved)
    if REFINE_PHARMACY and (master_stage==stage or PHARMACY_PUBLISH) and len(tracked)!=15:
        raise ValueError(("15 个文件须全部完成暂存验证",len(tracked)))
    committed=[]
    try:
        for source,destination in tracked:
            os.replace(source,destination)
            committed.append(destination)
    except OSError:
        for destination in reversed(committed):
            saved=rollback/destination.relative_to(ROOT)
            if saved.exists():
                shutil.copy2(saved,destination)
        raise
    summary=stage/"导出核验.json"
    if REPOSITION_SCALE or REFINE_WINDOWS or (ACTOR_ROOM_FILTER and summary.exists()):
        previous=json.loads(summary.read_text(encoding="utf-8"))
        reports={**previous["scenes"],**reports}
    summary.write_text(json.dumps({
        "maya":cmds.about(version=True),"fbx":cmds.pluginInfo("fbxmaya",q=True,version=True),
        "scenes":reports,
        **({"files":[{"path":destination.relative_to(ROOT).as_posix(),
                     "sha256":hashlib.sha256(destination.read_bytes()).hexdigest()}
                    for _,destination in tracked]} if REFINE_PHARMACY else {})
    },ensure_ascii=False,indent=2),encoding="utf-8")



if INCREMENTAL:
    refresh_room_fixtures()
    maya.standalone.uninitialize()
    sys.exit(0)


tile("public_floor",left,right,hall_n,hall_s)
mount("slab",(3000,16,2000),(1200,-12,200),"Pavement")
mount("entrance_plaza",(4000,6,2600),(1200,-20,200),"Pavement")
mount("ceiling",(3004,12,2004),(1200,319,200),"CeilingWhite")
mount("weather_roof",(3048,16,2040),(1200,333,200),"Spandrel",1.15)
facade(rear,1)
facade(front,-1)
entrance(right,135,240,1)
entrance(left,320,165,-1)
finish_public_spaces(current,mount,lettered_plate)
add_hospital_furnishings(current,furnish)
for z,row in ((hall_n,[r for r in rooms if r.get("door_z")==-2]),(hall_s,[r for r in rooms if r.get("door_z")==5])):
    cursor=left
    direction=-1 if z==hall_n else 1
    for room in row:
        x=room["navigation_position"][0]*100
        next_edge=x-opening/2
        horizontal("corridor_wall",cursor,next_edge,z)
        lower_trim(cursor+4,next_edge-4,z,-direction)
        current=room["id"]
        door(room,x,z,direction)
        current="public"
        cursor=x+opening/2
    horizontal("corridor_wall",cursor,right,z)
    lower_trim(cursor+4,right-4,z,-direction)
mount("corridor_service_raceway", (2840, 6, 68), (1200, 310, 127), "WallSoft", .6)
for x in (-136,180,480,780,1080,1380,1680,1980,2280,2580):
    ceiling_panel(x,127,173,45)
for x in (460,1050,1650,2240):
    diffuser(x,296)
for z in (-157,459):
    mount("ceiling_perimeter_reveal",(3000,2.8,3.5),(1200,312,z),"ShadowReveal",.25)
current="reception"
for x,z in [(130,-139),(194,-139),(258,-139),(322,-139)]:
    seating(x,z)
cabinet("front_care_station",RECEPTION_CABINET_X,459,91,57,81,front_sign=-1,drawers=True,accent="reception_accent")
cabinet("front_supply_display",425,-151,119,41,104,accent="Timber")
mount("reception_sign_back",(179,36,3.7),(-188,253,-186),"FrameGraphite",1.15,tag="room-plaque")
lettered_plate("reception_brand_sign","reception",(-188,253,-183.85),170,31)
mount("reception_wallwork",(175,75,3.1),(-188,130,-188),"Timber",1.1)
mount("reception_visitor_information",(85,57,4),(179,151,-186),"JoineryCream",1.15)
for y in (125.5,176.5):
    mount("information_rule",(59,.65,.8),(179,y,-183.85),"FrameGraphite")
face=cmds.polyPlane(name="reception_wayfinding_face",width=80,height=50,axis=(0,0,1),
                    subdivisionsX=1,subdivisionsY=1,ch=False)[0]
face=cmds.parent(face,sections["reception"])[0]
cmds.xform(face,ws=True,t=(179,151,-183.7))
shape=cmds.listRelatives(face,shapes=True,fullPath=True)[0]
cmds.sets(shape,e=True,forceElement=materials["Sign_ReceptionWayfinding"]["sg"])
for node,key,value in ((face,"displayName","候诊导视"),(shape,"hospitalFinish","Sign_ReceptionWayfinding"),
                       (shape,"hospitalData",json.dumps({"section":"reception","kind":"sign","displayName":"候诊导视"},ensure_ascii=False))):
    cmds.addAttr(node,longName=key,dataType="string")
    cmds.setAttr(node+"."+key,value,type="string")
sign_uv(shape,80,50)
parts.append(("reception",shape))
finish_public_spaces(current,mount,lettered_plate)
add_hospital_furnishings(current,furnish)
furnish_four_rooms(current,mount_four_room_fixture)

for room in rooms:
    if not room.get("bounds"):continue
    current=room["id"]
    l,r,b,f=(v*100 for v in room["bounds"])
    x=room["navigation_position"][0]*100
    z=room["door_z"]*100
    deep=b+20 if z==hall_n else f-20
    inward=-1 if z==hall_n else 1
    if l!=left:vertical("suite_partition",b,f,l)
    tile("suite_floor",l+7,r-7,b,f)
    for edge in (l+10,r-10):
        mount("suite_coved_skirting",(2.9,10,f-b-18),(edge,5,(f+b)/2),"Skirting",.7)
        mount("suite_guard",(3.3,13,f-b-26),(edge,87,(f+b)/2),"WallSoft",.7)
    for offset in (-89,89):
        ceiling_panel(x+offset,(b+f)/2,144,41)
    diffuser(x,inward*97+z)
    # No decorative freestanding columns or wall panels over glazed areas.
    if current in ("canine","feline","exotic","tcm","lab","grooming"):
        cx=x+(-155 if current=="lab" else 190 if current=="tcm" else -195)
        cz=977 if current=="lab" else 883 if current=="grooming" else -652
        cabinet("instrument_counter",cx,cz,117,190 if current=="lab" else 62,88,-inward,True,current+"_accent")
        mount("wipeable_splashback",(107,21,3),(cx,96,cz+inward*(96 if current=="lab" else 31)),"WallSoft",.8)
    if current=="lab":
        cabinet("analyzer_counter",x+192,949,114,227,89,-1,True,"lab_accent")
    if current=="surgery":
        cabinet("sterile_storage",x+199,-738,113,41,96,1,False,"surgery_accent")
    if current=="imaging":
        # The restricted-area plaque is attached to the wall, outside the door cutout.
        mount("imaging_indicator_back",(48,21,4),(x-166,182,z+inward*12.3),"FrameGraphite",1.3)
        mount("imaging_indicator_lens",(39,10,1.6),(x-166,182,z+inward*15.0),"GlassFrost",.35)
    if current=="ward":
        cabinet("ward_chart_storage",x+56,1157,78,38,95,-1,True,"ward_accent")
    if current=="pharmacy":
        mount("pharmacy_inventory_rail",(113,6,3),(x+150,150,1175),"FrameSteel",.75)
    finish_public_spaces(current,mount,lettered_plate)
    add_hospital_furnishings(current,furnish)
    add_specialized_room_assets(current)
    if current in ("canine","feline","exotic"):
        furnish_four_rooms(current,mount_four_room_fixture)

# Maya-only daylight and inspection cameras. Neither is baked into the runtime geometry.
def camera(name,location,target):
    cam=cmds.camera(name=name,focalLength=25)[0]
    cmds.xform(cam,ws=True,t=location)
    helper=cmds.spaceLocator()[0]
    cmds.xform(helper,ws=True,t=target)
    cmds.delete(cmds.aimConstraint(helper,cam,aimVector=(0,0,-1),upVector=(0,1,0),worldUpType="scene"))
    cmds.delete(helper)
    return cam
camera("ReceptionInspection",(65,168,280),(-82,145,-195))
camera("SurgeryDoorInspection",(2400,161,80),(2400,140,-420))
camera("CorridorInspection",(2230,171,227),(50,142,218))
cmds.playbackOptions(minTime=1,maxTime=49,animationStartTime=1,animationEndTime=49)
for pivot,attribute,opened,closed in animated:
    for frame,value in ((1,opened),(25,closed),(49,opened)):
        cmds.setKeyframe(pivot,attribute=attribute,time=frame,value=value)
    cmds.keyTangent(pivot,attribute=attribute,inTangentType="auto",outTangentType="auto")
cmds.currentTime(1)
cmds.select(clear=True)
master=SHELL/"Hospital-Maya.ma"
cmds.file(rename=master.as_posix())
cmds.file(save=True,type="mayaAscii",force=True)


summary={}
targets=[("hospital",SHELL,"Hospital-Maya",list(sections)),("public",SHELL,"Public-Corridor",["public","reception"])]
targets.extend((r["id"],ROOMS,r["id"],[r["id"]]) for r in rooms)
for key,folder,stem,scope in targets:
    expected=[shape for section,shape in parts if section in scope]
    selection=[sections[source] for source in scope]
    ma=master if key=="hospital" else folder/(stem+".ma")
    if key!="hospital":export(selection,ma,"ma")
    fbx=folder/(stem+".fbx")
    export(selection,fbx,"fbx")
    glb=(OUTPUT/"hospital.glb") if key=="hospital" else folder/(stem+".glb")
    data={"wallThickness":thickness/100,"unit":"m","designPlan":True,
          "doors":{id:value for id,value in portals.items() if id in scope or ("public" in scope and id.endswith("-entry"))}}
    if key=="hospital":data["colliders"]=colliders
    summary[key]={"maya":ma.relative_to(ROOT).as_posix(),"fbx":fbx.relative_to(ROOT).as_posix(),
                  "glb":glb.relative_to(ROOT).as_posix(),
                  **writer.export_glb(cmds,om,expected,glb,materials,data)}
    print(key,summary[key]["meshCount"],summary[key]["triangles"],flush=True)

def check_fbx(path):
    cmds.file(new=True,force=True)
    cmds.currentUnit(linear="cm")
    cmds.file(path.as_posix(),i=True,type="FBX",executeScriptNodes=False,ignoreVersion=True)
    meshes=[m for m in cmds.ls(type="mesh",long=True) if not cmds.getAttr(m+".intermediateObject")]
    return {"meshes":len(meshes),"faces":sum(cmds.polyEvaluate(m,face=True) for m in meshes),
            "uv_meshes":sum(bool(cmds.polyEvaluate(m,uvcoord=True)) for m in meshes),
            "animatedCurves":len(cmds.ls(type="animCurve") or []),
            "non_manifold":sum(bool(cmds.polyInfo(m,nonManifoldEdges=True) or cmds.polyInfo(m,nonManifoldVertices=True)) for m in meshes),
            "bounds_cm":cmds.exactWorldBoundingBox(meshes),
            "header":path.read_bytes()[:20].decode("ascii")}
for key,info in summary.items():
    actual=check_fbx(ROOT/info["fbx"])
    info["fbxReimport"]=actual
    assert actual["meshes"]==info["meshCount"] and actual["uv_meshes"]==actual["meshes"], (key,actual)
(EVIDENCE/"Maya建筑资产验证.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf8")
print("Maya",cmds.about(version=True),len(parts),"geometry pieces; Maya FBX reimport",len(summary),flush=True)
maya.standalone.uninitialize()
