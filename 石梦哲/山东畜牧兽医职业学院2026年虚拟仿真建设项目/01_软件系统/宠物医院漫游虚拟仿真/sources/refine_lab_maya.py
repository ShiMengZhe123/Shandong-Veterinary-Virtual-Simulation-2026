"""Produce editable Maya and UV-bearing GLB assets for the hospital."""
from pathlib import Path
import json
import math
import struct
import sys
import functools

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds
from maya.api import OpenMaya as om

SOURCES = Path(__file__).resolve().parent
ASSETS = SOURCES.parent / "web" / "assets"
FINISHES = {
    "enamel": ((.81, .88, .88), .48, .05),
    "steel": ((.57, .67, .72), .30, .60),
    "grip": ((.085, .13, .16), .81, .00),
    "glass": ((.36, .65, .70), .29, .18),
    "display": ((.038, .16, .19), .31, .10),
    "accent": ((.20, .54, .52), .45, .05),
    "amber": ((.95,.61,.09), .54, .04),
    "blue": ((.24,.47,.66), .49, .10),
    "red": ((.73,.16,.14), .56, .04),
    "wood": ((.56,.35,.22), .69, .00),
    "pad": ((.25,.47,.48), .78, .00),
    "white": ((.92,.95,.95), .38, .02),
}


def finish(name):
    shader = "mat_" + name
    if not cmds.objExists(shader):
        color, roughness, metalness = FINISHES[name]
        shader = cmds.shadingNode("standardSurface", asShader=True, name=shader)
        cmds.setAttr(shader + ".baseColor", *color, type="double3")
        cmds.setAttr(shader + ".specularRoughness", roughness)
        cmds.setAttr(shader + ".metalness", metalness)
        cmds.sets(name=shader+"SG", empty=True, renderable=True, noSurfaceShader=True)
        cmds.connectAttr(shader+".outColor", shader+"SG.surfaceShader")
    return shader+"SG"


class Model:
    def __init__(self):
        cmds.file(new=True, force=True)
        cmds.currentUnit(linear="cm")
        cmds.upAxis(axis="y")
        self.nodes = []

    def add(self, obj, name, part, finish_id, pos, rotation=(0,0,0), slide=None):
        cmds.xform(obj, translation=pos, rotation=rotation, worldSpace=True)
        cmds.sets(obj, edit=True, forceElement=finish(finish_id))
        cmds.addAttr(obj, longName="teachingPart", dataType="string")
        cmds.setAttr(obj+".teachingPart", part, type="string")
        if slide:
            if len(slide)==3:
                axis,degrees,pivot=slide
                cmds.xform(obj,worldSpace=True,rotatePivot=pivot)
                attribute="rotate"+axis.upper()
                delta=degrees
            else:
                axis,distance=slide
                attribute="translate"+axis.upper()
                delta=distance*100
            base=cmds.getAttr(obj+"."+attribute)
            for frame,value in ((1,base),(13,base+delta),(25,base)):
                cmds.setKeyframe(obj,attribute=attribute,time=frame,value=value)
        self.nodes.append((obj,name,part,finish_id,slide))
        return obj

    def block(self, name, part, size, pos, finish_id, radius=.23, rotation=(0,0,0), slide=None):
        w,h,d=size
        obj=cmds.polyCube(name=name,width=w,height=h,depth=d,constructionHistory=False)[0]
        edges=cmds.ls(obj+".e[*]",flatten=True)
        cmds.polyBevel3(edges,offset=min(radius,min(size)/3),offsetAsFraction=False,segments=2,constructionHistory=False)
        return self.add(obj,name,part,finish_id,pos,rotation,slide)

    def tube(self, name, part, r, h, pos, finish_id, rotation=(0,0,0), slide=None):
        obj=cmds.polyCylinder(name=name,radius=r,height=h,subdivisionsAxis=28,constructionHistory=False)[0]
        cmds.polyBevel3(cmds.ls(obj+".e[*]",flatten=True),offset=min(h*.08,r*.06,.15),
                        offsetAsFraction=False,segments=2,constructionHistory=False)
        return self.add(obj,name,part,finish_id,pos,rotation,slide)

    def oval(self,name,part,radii,pos,finish_id,rotation=(0,0,0),slide=None):
        obj=cmds.polySphere(name=name,radius=1,subdivisionsAxis=26,subdivisionsHeight=14,constructionHistory=False)[0]
        cmds.setAttr(obj+".scale",*radii)
        return self.add(obj,name,part,finish_id,pos,rotation,slide)

    def ring(self,name,part,r,t,pos,finish_id,rotation=(0,0,0),slide=None):
        obj=cmds.polyTorus(name=name,radius=r,sectionRadius=t,subdivisionsX=36,subdivisionsY=12,
                           constructionHistory=False)[0]
        return self.add(obj,name,part,finish_id,pos,rotation,slide)

    def sweep(self,name,part,points,r,finish_id,slide=None):
        coords=[om.MVector(*point) for point in points]
        count=12
        verts,counts,faces=[],[],[]
        for i,p in enumerate(coords):
            axis=(coords[min(i+1,len(coords)-1)]-coords[max(i-1,0)]).normal()
            reference=om.MVector(0,1,0) if abs(axis.y)<.95 else om.MVector(1,0,0)
            u=(axis^reference).normal()
            v=(axis^u).normal()
            for j in range(count):
                angle=math.tau*j/count
                q=p+u*(r*math.cos(angle))+v*(r*math.sin(angle))
                verts.append(om.MPoint(q.x,q.y,q.z))
        # A rectangular UV patch per segment keeps the seam independent.
        us,vs=[],[]
        def face(ids,uvs):
            counts.append(len(ids))
            faces.extend(ids)
            for u,v in uvs:us.append(u);vs.append(v)
        for i in range(len(coords)-1):
            for j in range(count):
                k=(j+1)%count
                face([i*count+j,i*count+k,(i+1)*count+k,(i+1)*count+j],
                     [(j/count,i/(len(coords)-1)),((j+1)/count,i/(len(coords)-1)),
                      ((j+1)/count,(i+1)/(len(coords)-1)),(j/count,(i+1)/(len(coords)-1))])
        for index,order in ((0,list(reversed(range(count)))),(len(coords)-1,list(range(count)))):
            face([index*count+j for j in order],
                 [(.5+.49*math.cos(math.tau*j/count),.5+.49*math.sin(math.tau*j/count)) for j in order])
        obj=cmds.createNode("transform",name=name)
        selection=om.MSelectionList()
        selection.add(obj)
        mesh=om.MFnMesh()
        mesh.create(verts,counts,faces,parent=selection.getDependNode(0))
        mesh.setUVs(us,vs)
        mesh.assignUVs(counts,list(range(len(faces))))
        cmds.polySoftEdge(obj,angle=70,constructionHistory=False)
        return self.add(obj,name,part,finish_id,(0,0,0),slide=slide)

    def export(self, stem):
        source=SOURCES/(stem+".ma")
        runtime=ASSETS/(stem+".glb")
        if source.exists() or runtime.exists():
            raise FileExistsError(stem)
        payload=bytearray()
        doc={"asset":{"version":"2.0","generator":"Maya 2025 hospital asset exporter"},
             "scene":0,"scenes":[{"nodes":[]}],"nodes":[],"meshes":[],
             "materials":[],"accessors":[],"bufferViews":[],"buffers":[]}
        finish_indices={}
        for key,(color,roughness,metalness) in FINISHES.items():
            finish_indices[key]=len(doc["materials"])
            doc["materials"].append({"name":key,"pbrMetallicRoughness":{"baseColorFactor":[*color,1],
                "metallicFactor":metalness,"roughnessFactor":roughness}})

        def write_accessor(values, semantic):
            payload.extend(b"\0"*(-len(payload)%4))
            offset=len(payload)
            component=5126
            if semantic=="indices":
                component=5123 if max(values)<65536 else 5125
                code="H" if component==5123 else "I"
                payload.extend(struct.pack("<"+code*len(values),*values))
                shape,target="SCALAR",34963
            else:
                vector=struct.Struct("<"+"f"*len(values[0]))
                for value in values:
                    payload.extend(vector.pack(*value))
                shape,target="VEC"+str(len(values[0])),34962
            view=len(doc["bufferViews"])
            doc["bufferViews"].append({"buffer":0,"byteOffset":offset,"byteLength":len(payload)-offset,"target":target})
            data={"bufferView":view,"count":len(values),"componentType":component,"type":shape}
            if semantic=="POSITION":
                data["min"]=[min(column) for column in zip(*values)]
                data["max"]=[max(column) for column in zip(*values)]
            doc["accessors"].append(data)
            return len(doc["accessors"])-1

        cmds.currentTime(1,edit=True)
        for obj,name,part,finish_id,slide in self.nodes:
            selection=om.MSelectionList()
            selection.add(cmds.listRelatives(obj,shapes=True,fullPath=True)[0])
            path=selection.getDagPath(0)
            mesh=om.MFnMesh(path)
            points=mesh.getPoints(om.MSpace.kWorld)
            polygons=om.MItMeshPolygon(path)
            positions,normals,uvs,indices=[],[],[],[]
            vertices_by_signature={}
            pivot=slide[2] if slide and len(slide)==3 else (0,0,0)
            while not polygons.isDone():
                _, vertices=polygons.getTriangles(om.MSpace.kWorld)
                local={vertex:i for i,vertex in enumerate(polygons.getVertices())}
                for vertex in vertices:
                    p=points[vertex]
                    normal=polygons.getNormal(local[vertex],om.MSpace.kWorld)
                    u,v=polygons.getUV(local[vertex])
                    position=tuple((value-origin)/100 for value,origin in zip((p.x,p.y,p.z),pivot))
                    unit=(normal.x,normal.y,normal.z)
                    uv=(u,1-v)
                    signature=(vertex,unit,uv)
                    if signature not in vertices_by_signature:
                        vertices_by_signature[signature]=len(positions)
                        positions.append(position)
                        normals.append(unit)
                        uvs.append(uv)
                    indices.append(vertices_by_signature[signature])
                polygons.next()
            attributes={key:write_accessor(values,key) for key,values in (
                ("POSITION",positions),("NORMAL",normals),("TEXCOORD_0",uvs))}
            extras={"part":part}
            node={"name":name,"mesh":len(doc["meshes"]),"extras":extras}
            if slide:
                axis,distance=slide[:2]
                extras["motion"]={"axis":axis,"distance":distance}
                if len(slide)==3:
                    extras["motion"].update(kind="rotation",distance=math.radians(distance))
                    node["translation"]=[value/100 for value in pivot]
            doc["scenes"][0]["nodes"].append(len(doc["nodes"]))
            doc["nodes"].append(node)
            doc["meshes"].append({"primitives":[{"attributes":attributes,"indices":write_accessor(indices,"indices"),
                                                "material":finish_indices[finish_id]}]})
        payload.extend(b"\0"*(-len(payload)%4))
        doc["buffers"]=[{"byteLength":len(payload)}]
        raw=json.dumps(doc,ensure_ascii=False,separators=(",",":")).encode()
        raw+=b" "*(-len(raw)%4)
        cmds.file(rename=source.as_posix())
        cmds.file(save=True,type="mayaAscii")
        with runtime.open("xb") as file:
            file.write(struct.pack("<4sII",b"glTF",2,28+len(raw)+len(payload)))
            file.write(struct.pack("<I4s",len(raw),b"JSON")+raw)
            file.write(struct.pack("<I4s",len(payload),b"BIN\0")+payload)
        print(stem,len(doc["nodes"]),len(payload),flush=True)


def centrifuge():
    m=Model()
    m.tube("chassis","离心机机身",14.5,16,(0,8,0),"enamel")
    m.tube("foot","底座",13.6,2.5,(0,1.28,0),"grip")
    m.tube("rim","上盖边缘",14.6,1.4,(0,16.4,0),"steel")
    m.tube("visor","透明视盖",12.9,1.8,(0,17.7,0),"glass",slide=("y",.085))
    m.tube("rotor","转子可视区",7.2,.65,(0,18.68,0),"accent")
    for index in range(8):
        theta=math.tau*index/8
        m.tube("slot_"+str(index),"转子孔位",.75,.32,
               (5.8*math.cos(theta),19.12,5.8*math.sin(theta)),"grip")
    m.block("controller","控制面板",(13,6,2),(0,9.5,13.4),"grip",.45,(-12,0,0))
    m.block("readout","显示区域",(7,2.5,.5),(-1,10.3,14.65),"display",.22,(-12,0,0))
    m.tube("dial","控制旋钮",1.25,1,(4,9.6,14.7),"accent",(90,0,0))
    m.export("lab-centrifuge")


def microscope():
    m=Model()
    m.block("foot","底座",(23,3.7,30),(0,1.9,0),"grip",1.25)
    m.block("stand","弯臂",(6.6,24,7),(0,14,-8),"enamel",1.7,(-11,0,0))
    m.block("head","镜体",(12,6,13.8),(0,29.3,-.2),"enamel",1.2,(-7,0,0))
    m.block("stage","载物台",(16,2.1,14.5),(0,15,2.5),"grip",.6,slide=("y",.024))
    for x in (-4,4):
        m.block("clip_"+str(x).replace("-","L"),"载物夹",(2.4,.28,7.5),(x,16.2,2.7),"steel",.10)
        m.tube("ocular_"+str(x).replace("-","L"),"目镜",1.7,7,(x*.65,34.8,2.6),"grip",(24,0,0))
    m.tube("turret","物镜组",4.25,1.35,(0,25.2,3.1),"steel")
    for index,(x,z,h) in enumerate(((-2.3,4.0,3.8),(2.3,4.0,5.0),(0,.6,4.6))):
        m.tube("objective_"+str(index),"物镜组",.98,h,(x,24.5-h/2,z),"steel")
        m.tube("lens_"+str(index),"物镜环",1,.52,(x,24.2-h,z),"accent")
    for side in (-1,1):
        m.tube("focus_"+("left" if side<0 else "right"),"调焦旋钮",2.5,1.1,
               (side*4.05,13, -7.7),"grip",(0,0,90))
    m.block("illumination","照明座",(9,2.1,8.5),(0,4.2,2.3),"accent",.65)
    m.export("lab-microscope")


def procedure_table():
    m=Model()
    m.block("plinth","落地底盘",(61,8,105),(0,4,0),"grip",4)
    m.block("lift_base","升降立柱",(29,49,35),(0,32,0),"steel",2)
    m.block("lift_upper","升降立柱",(23,24,27),(0,56,0),"enamel",1.5)
    m.block("top_frame","台架",(66,6.3,155),(0,71,0),"steel",2.1)
    m.block("top","承托台面",(63,5.8,154),(0,77,0),"enamel",1.4,slide=("y",.10))
    for x,side in ((-32,"left"),(32,"right")):
        m.block("rail_"+side,"附件轨",(2.2,3.1,132),(x,71,0),"grip",.4)
        for index,z in enumerate((-48,48)):
            m.block(side+"_rail_mount_"+str(index),"附件轨支座",(5.3,3,4.5),(x*.91,72,z),"steel",.45)
    m.block("foot_control","脚踏区",(18,3,13),(24,7,34),"accent",.8)
    m.export("surgery-table")


def operating_light():
    m=Model()
    m.tube("ceiling_socket","顶座",10,7,(0,58,0),"enamel")
    m.tube("drop","悬臂",2.5,27,(0,43,0),"steel")
    m.block("swing_arm","悬臂",(37,5.6,7.2),(16,31,0),"enamel",1.4)
    m.tube("joint","悬臂关节",4,7,(32,26,0),"steel")
    m.tube("head","灯罩",28,7,(32,19,0),"enamel",slide=("x",.08))
    m.tube("diffuser","灯罩内环",25.7,1.1,(32,15.3,0),"steel",slide=("x",.08))
    for index in range(7):
        angle=math.tau*index/7
        m.tube("lamp_"+str(index),"灯珠",3.8,1.3,
               (32+16*math.cos(angle),14.7,16*math.sin(angle)),"glass",slide=("x",.08))
    m.tube("handle","调节手柄",2.5,10,(32,10,0),"grip",slide=("x",.08))
    m.export("surgery-light")


def monitor(stem, tall):
    m=Model()
    top=121 if tall else 106
    pole_part="移动立柱" if tall else "撑杆"
    m.tube("shaft",pole_part,2.3,top-12,(0,(top-12)/2+8,0),"steel")
    m.tube("shaft_joint",pole_part,3.3,7,(0,top-37,0),"enamel")
    for index in range(5):
        angle=math.tau*index/5
        x,z=17*math.cos(angle),17*math.sin(angle)
        m.block("caster_spoke_"+str(index),"脚架",(28,3.2,3.5),(x*.51,6,z*.51),"steel",
                .72,(0,-index*72,0))
        m.tube("wheel_"+str(index),"脚轮",3.1,3.1,(x,3.4,z),"grip",(0,-index*72,90))
    width=42 if tall else 36
    m.block("rear_mount","支架", (9,15,8),(0,top-10,-4),"steel",1.1)
    m.block("housing","显示器外壳",(width,25,7),(0,top,0),"enamel",1.3)
    m.block("fascia","显示区域",(width-7,18,1),(0,top+1,3.7),"display",.45)
    for index in range(4):
        m.tube("key_"+str(index),"控制按键",.93,.68,(width/2-5,top-8+index*4,4),
               "accent" if index==0 else "grip",(90,0,0))
    m.block("connector","连接线",(3,5,3),(width/2-1,top-12,1),"steel",.46)
    m.tube("cable","连接线",.64,29,(width/2,top-27,1),"grip",(-6,0,0))
    m.export(stem)


def surgery_monitor():
    monitor("surgery-monitor",True)


def ward_monitor():
    monitor("ward-monitor",False)


BUILDERS={
    "lab-centrifuge":centrifuge,"lab-microscope":microscope,"surgery-table":procedure_table,
    "surgery-light":operating_light,"surgery-monitor":surgery_monitor,"ward-monitor":ward_monitor
}
from hospital_asset_recipes import ASSET_RECIPES,recipes


def register_current_assets():
    manifest_file=ASSETS.parent/"asset_manifest.json"
    with manifest_file.open("r+",encoding="utf-8") as file:
        manifest=json.load(file)
        devices=manifest.setdefault("device_models",{})
        assert set(ASSET_RECIPES)<=manifest["device_names"].keys()
        changed=False
        for asset,(stem,*_) in ASSET_RECIPES.items():
            if asset not in devices and (SOURCES/(stem+".ma")).is_file() and (ASSETS/(stem+".glb")).is_file():
                devices[asset]={"file":f"/assets/{stem}.glb","maya_source":f"sources/{stem}.ma",
                                "license":"项目自制","dimensions":"待实物确认"}
                changed=True
        if "architecture_model" not in manifest and (SOURCES/"hospital-interior-kit.ma").is_file() and (ASSETS/"hospital-interior-kit.glb").is_file():
            manifest["architecture_model"]={"file":"/assets/hospital-interior-kit.glb",
                "maya_source":"sources/hospital-interior-kit.ma","license":"项目自制","dimensions":"待实物确认"}
            changed=True
        if changed:
            file.seek(0)
            json.dump(manifest,file,ensure_ascii=False,indent=2)
            file.write("\n")
            file.truncate()


if __name__ == "__main__":
    BUILDERS.update({name:functools.partial(builder,Model) for name,builder in recipes().items()})
    try:
        for key in (sys.argv[1:] or list(BUILDERS)):
            if (SOURCES/(key+".ma")).exists() and (ASSETS/(key+".glb")).exists():
                continue
            BUILDERS[key]()
        register_current_assets()
    finally:
        maya.standalone.uninitialize()
