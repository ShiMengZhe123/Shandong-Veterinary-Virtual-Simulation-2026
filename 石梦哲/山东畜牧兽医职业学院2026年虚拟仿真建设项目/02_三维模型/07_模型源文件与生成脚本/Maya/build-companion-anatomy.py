"""Build original, review-pending carnivore anatomy teaching meshes."""
from collections import defaultdict
import hashlib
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

ROOT = Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
WORK = (Path(os.environ["HOSPITAL_MAYA_WORK"]) / "companion-anatomy").resolve()
WEB = ROOT / "01_软件系统/宠物医院漫游虚拟仿真/web/assets/anatomy"
OUT = ROOT / "02_三维模型/02_十一科室场景/犬猫待审解剖"
REFERENCE = "University of Minnesota College of Veterinary Medicine, Carnivore Dissection Labs"
REFERENCE_URL = "https://vanat.ahc.umn.edu/carnLabs/"
SCAPULA_REFERENCES = (
    {"title":"Geometric Morphometric Analysis of Scapula at Cats and Dogs",
     "url":"https://doi.org/10.9775/kvfd.2024.31683"},
)
FORM_REFERENCES = (
    {"title":"University of Minnesota: Carnivore Anatomy Lab 4, Antebrachium and Manus",
     "url":"https://vanat.ahc.umn.edu/carnLabs/Lab04/Lab04.html"},
    {"title":"University of Minnesota: Carnivore Anatomy Lab 24, Orbit and Eyeball",
     "url":"https://vanat.ahc.umn.edu/carnLabs/Lab24/Lab24.html"},
    {"title":"World Small Animal Veterinary Association: Global Dental Guidelines",
     "url":"https://onlinelibrary.wiley.com/doi/full/10.1111/jsap.13132"},
    {"title":"American Veterinary Dental College: Modified Triadan Tooth Numbering",
     "url":"https://avdc.org/PDF/Triadan_Tooth_Numbering_System.pdf"},
    {"title":"Comparative Anatomy of the Quadruped Skeleton: pelvis",
     "url":"https://carta.anthropogeny.org/sites/default/files/file_fields/pubexchange/pubexchange/Quadruped_Skeleton_Manual.pdf"},
    {"title":"British Small Animal Veterinary Association: Distal limbs – carpus/tarsus and distally",
     "url":"https://www.bsavalibrary.com/content/chapter/10.22233/9781910443293.chap16"},
)
for folder in (WORK, WEB, OUT):
    assert folder.resolve().is_relative_to(ROOT)
    folder.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location("shared_glb", Path(__file__).with_name("maya-gltf.py"))
exporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exporter)
cmds.loadPlugin("fbxmaya", quiet=True)

PALETTE = {
    "fur": (.46,.29,.16), "muzzle": (.68,.47,.31), "dark": (.09,.046,.032),
    "eye": (.28,.36,.15), "pupil": (.027,.022,.019), "inner_pinna": (.49,.24,.19),
    "bone": (.87,.76,.55), "tooth": (.92,.86,.72),
    "pad": (.14,.078,.067), "claw": (.49,.42,.38), "muscle": (.48,.12,.10),
    "tendon": (.57,.18,.14), "lung": (.61,.33,.36), "heart": (.46,.075,.10),
    "liver": (.28,.095,.065), "stomach": (.56,.33,.23), "bowel": (.63,.45,.31),
    "kidney": (.43,.14,.10), "spleen": (.36,.11,.17), "airway": (.54,.46,.57),
}
LAYERS = {"skin":"外皮","skeleton":"骨骼","muscles":"肌肉","visceral":"内脏"}


def interpolate(a, b, c, d, t):
    return tuple(.5*((2*y)+(-x+z)*t+(2*x-5*y+4*z-w)*t*t+(-x+3*y-3*z+w)*t*t*t)
                 for x,y,z,w in zip(a,b,c,d))


def sweep(rings, asymmetric=0, count=22):
    """Loft hand-placed anatomical sections using a locally transported frame."""
    sections = []
    for i in range(len(rings)-1):
        segment = [rings[max(0,i-1)], rings[i], rings[i+1], rings[min(len(rings)-1,i+2)]]
        sections.extend(interpolate(*segment,j/4) for j in range(4))
    sections.append(rings[-1])
    points, uv = [], []
    for i,(x,y,z,width,depth) in enumerate(sections):
        travel = om.MVector(*sections[min(i+1,len(sections)-1)][:3])-om.MVector(*sections[max(0,i-1)][:3])
        travel.normalize()
        axis = om.MVector(0,0,1) if abs(travel.z) < .94 else om.MVector(0,1,0)
        axis = (axis-travel*(travel*axis)).normal()
        across = (axis ^ travel).normal()
        for j in range(count):
            angle = 2*math.pi*j/count
            warp = 1+asymmetric*(.56*math.sin(3*angle)+.44*math.cos(2*angle+i*.24))
            point = (om.MVector(x,y,z) + axis*(max(.04,width)*math.cos(angle)*warp)
                     + across*(max(.04,depth)*math.sin(angle)*warp))
            points.append(om.MPoint(point.x,point.y,point.z))
            uv.append((j/count,i/(len(sections)-1)))
    faces = [(j, j+count, (j+1)%count+count, (j+1)%count) for j in range(count)]
    polygons = [tuple(p+i*count for p in face) for i in range(len(sections)-1) for face in faces]
    polygons += [tuple(range(count)), tuple(reversed(range(len(points)-count,len(points))))]
    return points, polygons, uv


def head_and_trunk(rings, seam, count=40):
    """Generate matching normals and positions on both sides of a selectable boundary."""
    points, _, uv = sweep(rings, 0, count)
    split = seam * 4
    final = len(points) // count - 1
    normals = []
    for j in range(count):
        index = split * count + j
        tangent = points[index + count] - points[index - count]
        around = points[split * count + (j + 1) % count] - points[split * count + (j - 1) % count]
        normals.append((tangent ^ around).normal())

    def section(first, last):
        faces = []
        for i in range(last - first):
            for j in range(count):
                a, b = i * count + j, i * count + (j + 1) % count
                faces.append((a, a + count, b + count, b))
        if not first:
            faces.append(tuple(range(count)))
        if last == final:
            faces.append(tuple(reversed(range((last - first) * count, (last - first + 1) * count))))
        start, end = first * count, (last + 1) * count
        seam_vertices = range((split - first) * count, (split - first + 1) * count)
        return (points[start:end], faces, uv[start:end]), (normals, list(seam_vertices))

    return section(0, split), section(split, final)


def bony_opening(outline, opening, thickness, point_at):
    """Bevel an expandable outline and its aperture into a single closed mesh."""
    count = len(outline)
    vertices, uv = [], []
    for ring, depth in ((outline, -.38), (outline, .38), (opening, .50), (opening, -.50)):
        for i, (u, v) in enumerate(ring):
            vertices.append(om.MPoint(*point_at(u, v, depth * thickness)))
            uv.append((i / count, (len(vertices) - 1) // count / 4))
    faces = []
    for j in range(4):
        for i in range(count):
            a, b = j * count + i, j * count + (i + 1) % count
            faces.append((a, b, (b + count) % len(vertices), (a + count) % len(vertices)))
    return vertices, faces, uv


def polar(count=32):
    for index in range(count):
        angle = 2 * math.pi * index / count
        yield math.cos(angle), math.sin(angle)


def joined_surfaces(*surfaces):
    points, faces, uv = [], [], []
    for patch_points, patch_faces, patch_uv in surfaces:
        start = len(points)
        points.extend(patch_points)
        faces.extend(tuple(start + vertex for vertex in face) for face in patch_faces)
        uv.extend(patch_uv)
    return points, faces, uv


class Animal:
    def __init__(self, species):
        self.species = species
        self.cat = species=="feline"
        self.scale = .64 if self.cat else 1
        self.meshes = defaultdict(list)
        self.parts = defaultdict(list)
        self.mat = {}
        self.materials = {}
        cmds.file(new=True, force=True)
        cmds.currentUnit(linear="cm")
        self.root = cmds.group(empty=True,name=species+"_Anatomy")
        self.groups = {key:cmds.group(empty=True,name=key,parent=self.root) for key in LAYERS}
        for key, color in PALETTE.items():
            color = (.32,.32,.36) if self.cat and key=="fur" else color
            material = cmds.shadingNode("standardSurface",asShader=True,name=key+"_Mat")
            cmds.setAttr(material+".baseColor",*color,type="double3")
            cmds.setAttr(material+".specularRoughness",.69)
            group = cmds.sets(renderable=True,noSurfaceShader=True,empty=True,name=key+"_SG")
            cmds.connectAttr(material+".outColor",group+".surfaceShader")
            self.mat[key] = group
            self.materials[key] = {"name":key,"linear":color,"metal":0,"rough":.69}

    def add(self, layer, id, label, color, rings, description="", asym=.09, surface=None, seam_normals=None):
        points, polygons, uv = surface if surface is not None else sweep(rings,asym)
        transform = cmds.createNode("transform",name=id,parent=self.groups[layer])
        selection = om.MSelectionList().add(transform)
        mesh = om.MFnMesh()
        node = mesh.create([om.MPoint(p.x*self.scale,p.y*self.scale,p.z*self.scale) for p in points],
                           [len(face) for face in polygons], [vertex for face in polygons for vertex in face],
                           parent=selection.getDependNode(0))
        shape = om.MDagPath.getAPathTo(node).fullPathName()
        mesh.setUVs([u for u,_ in uv],[v for _,v in uv])
        mesh.assignUVs([len(face) for face in polygons], [vertex for face in polygons for vertex in face])
        cmds.polySoftEdge(shape,angle=62,constructionHistory=False)
        if seam_normals:
            mesh.setVertexNormals(*seam_normals, om.MSpace.kObject)
        cmds.sets(shape,edit=True,forceElement=self.mat[color])
        part = {"id":self.species+"-"+layer+"-"+id,"node":id,"label":label,
                "description":description or f"{label}的定位示意。形态及边界待兽医专业审校。"}
        for attr,value in (("hospitalFinish",color),("hospitalData",json.dumps({
                "exportName":id,"structureId":part["id"],"label":label},ensure_ascii=False))):
            cmds.addAttr(shape,longName=attr,dataType="string")
            cmds.setAttr(shape+"."+attr,value,type="string")
        self.parts[layer].append(part)
        self.meshes[layer].append(shape)

    def limbs(self, side):
        z = side*(7.2 if self.cat else 9.4)
        return {
            "fore": [(13,43,z),(21,29,z),(15,16,z),(16,6,z),(20,2.5,z)],
            "hind": [(-29,43,z),(-20,29,z),(-32,15,z),(-30,6,z),(-25,2.5,z)],
        }

    def teeth(self, side, tag, label):
        # The feline upper row omits P1. The lower row omits P1 and P2.
        arches = {
            "upper": (3,1,3,1) if self.cat else (3,1,4,2),
            "lower": (3,1,2,1) if self.cat else (3,1,4,3),
        }
        leads = (53.0, 50.1, 47.3, 43.0) if self.cat else (63.0, 58.0, 53.9, 45.3)
        for arch, counts in arches.items():
            upper = arch=="upper"
            for family,total,lead in zip(("incisor","canine","premolar","molar"),counts,leads):
                for number in range(1,total+1):
                    x=lead-(number-1)*({"incisor":.52,"canine":1,"premolar":1.75 if self.cat else 2.45,
                                        "molar":1.48 if self.cat else 1.7}[family])
                    if family=="incisor":
                        z=side*(.45+number*.56)
                        base=(.29,.55)
                        height=.9
                    elif family=="canine":
                        z=side*(2.6 if self.cat else 2.8)
                        base=(.53,.77)
                        height=2.55 if self.cat else 2.8
                    else:
                        z=side*(3.45 if self.cat else 3.65)+(lead-x)*.13*side
                        carnassial=(upper and family=="premolar" and number==total
                                    or not upper and family=="molar" and number==1)
                        base=(.65,1.03) if carnassial else (.54,.76)
                        height=1.56 if carnassial else .94
                    y=(58.75 if upper else 57.76)+(53-x)*.065+(0 if self.cat else .08)
                    direction=-1 if upper else 1
                    if not upper:
                        x-=.55 if family=="canine" else .18
                    radius,depth=base
                    crowns=[
                      (x,y-.27*direction,z,radius*.45,depth*.47),
                      (x,y,z,radius,depth),
                      (x-.21,y+height*.56*direction,z,radius*.72,depth*.71),
                      (x-.38,y+height*direction,z,.08 if family=="canine" else radius*.51,
                                                      .12 if family=="canine" else depth*.35),
                      (x-.41,y+(height+.09)*direction,z,.04,.055),
                    ]
                    cn={"incisor":"切齿","canine":"犬齿","premolar":"前臼齿","molar":"臼齿"}[family]
                    lead_label=label+("上颌" if upper else "下颌")
                    quadrant=(2 if side==1 else 1) if upper else (3 if side==1 else 4)
                    feline_offset=(1 if upper else 2) if self.cat else 0
                    serial={"incisor":number,"canine":4,"premolar":4+number+feline_offset,"molar":8+number}[family]
                    note=f"改良 Triadan 恒牙编号 {quadrant*100+serial}。"
                    if self.cat and family=="premolar":
                        note+=f"解剖命名为 P{serial-4}，列表名称沿用从前向后计数。"
                    surfaces=[sweep(crowns,.12,24)]
                    if family in ("premolar","molar") and carnassial:
                        note+="裂齿，显示剪切齿冠及典型多根布局。"
                        roots=((-.58,.22),(.44,.23),(.40,-.36)) if upper else ((-.52,0),(.48,0))
                        for dx,dz in roots:
                            origin_y=y-.12*direction
                            length=height*(1.02 if self.cat else 1.16)
                            surfaces.append(sweep([
                                (x+dx*.68,origin_y,z+dz*side,.32,.42),
                                (x+dx,origin_y-direction*length*.58,z+dz*side,.24,.28),
                                (x+dx*1.26,origin_y-direction*length,z+dz*side,.045,.060),
                            ],.08,16))
                    self.add("skeleton",f"tooth_{arch}_{family}_{tag}_{number}",f"{lead_label}第{number}{cn}",
                             "tooth",[],note+"比例和咬合形态待兽医审校。",surface=joined_surfaces(*surfaces))

    def distal_skeleton(self, side, tag, label, key, chain):
        is_fore=key=="fore"
        limb_name="前足" if is_fore else "后足"
        pair_name="腕" if is_fore else "跗"
        point=chain[2]
        for row,col in ((0,-1),(0,0),(0,1),(1,-1),(1,0),(1,1)):
            x,y,z=point[0]+row*.52,point[1]-row*.8,point[2]+col*.69
            self.add("skeleton",f"{key}_joint_{tag}_{row}_{col+1}",f"{label}{pair_name}部第{row+1}列骨块 {col+2}",
                     "bone",[(x,y+.48,z,.44,.44),(x+.18,y,z,.55,.62),(x+.22,y-.48,z,.38,.44)],
                     f"{pair_name}部教学分区骨块，排列和亚骨名称待兽医审校。")
        if is_fore:
            x,y,z=point
            self.add("skeleton",f"carpal_accessory_{tag}",label+"副腕骨","bone",[
                (x-1.8,y+.66,z+side*.96,.23,.28),(x-1.06,y+.13,z+side*1.05,.48,.53),
                (x-.52,y-.50,z+side*.82,.29,.36)])
        else:
            x,y,z=point
            self.add("skeleton",f"calcaneus_{tag}",label+"跟骨","bone",[
                (x-1.72,y+2.2,z+side*.25,.29,.36),(x-1.35,y+1.35,z+side*.36,.60,.62),
                (x-.09,y+.28,z+side*.68,.72,.70),(x+.51,y-1.1,z+side*.69,.40,.44)])
            x,y,z=chain[1]
            self.add("skeleton",f"patella_{tag}",label+"髌骨","bone",[
                (x+1.44,y+1.32,z,.34,.29),(x+1.91,y+.52,z,.73,.67),
                (x+1.55,y-.61,z,.63,.49),(x+1.3,y-1.09,z,.17,.20)])
        wrist,paw=chain[2],chain[-1]
        if is_fore:
            inward=-side
            p0=(wrist[0]+.08,wrist[1]-1.71,wrist[2]+inward*.61)
            p1=(paw[0]-1.8,paw[1]+2.88,paw[2]+inward*1.8)
            p2=(paw[0]-.69,paw[1]+2.31,paw[2]+inward*1.91)
            p3=(paw[0]+.12,paw[1]+1.93,paw[2]+inward*1.95)
            self.add("skeleton",f"fore_ray_{tag}_1",label+"前足第一掌骨","bone",
                     [(*p0,.34,.39),(*p1,.26,.31)])
            for index,(a,b) in enumerate(((p1,p2),(p2,p3)),1):
                self.add("skeleton",f"fore_digit_{tag}_1_{index}",f"{label}前足第一趾第{index}趾骨","bone",
                         [(*a,.27,.30),(*b,.16,.22)])
        for i,col in enumerate((-1.5,-.5,.5,1.5),2):
            bias=col*(.54 if self.cat else .68)
            middle=(wrist[0]*.44+paw[0]*.56,wrist[1]*.44+paw[1]*.56,wrist[2]+bias)
            first=(wrist[0]+.35,wrist[1]-1.4,wrist[2]+bias*.52)
            last=(paw[0]-.97,paw[1]+1.7,paw[2]+bias)
            self.add("skeleton",f"{key}_ray_{tag}_{i}",f"{label}{limb_name}第{i}"+("掌骨" if is_fore else "跖骨"),
                     "bone",[(*first,.36,.51),(*middle,.27,.39),(*last,.41,.45)],asym=.09)
            toe=(paw[0]+.7+(1.5-abs(col))*.55,paw[1]+.2,paw[2]+bias)
            segments=((last,toe),(toe,(toe[0]+1.25,2.17,toe[2]*.998)),
                      ((toe[0]+1.25,2.17,toe[2]*.998),(toe[0]+2.28,1.75,toe[2]*.998)))
            for index,(a,b) in enumerate(segments,1):
                self.add("skeleton",f"{key}_digit_{tag}_{i}_{index}",f"{label}{limb_name}第{i}趾第{index}趾骨",
                         "bone",[(*a,.31,.31),(*tuple((u+v)/2 for u,v in zip(a,b)),.25,.30),(*b,.21,.27)],asym=.08)

    def skin(self):
        add = self.add
        muzzle = 57 if self.cat else 67
        body = [
            (-43,42,0,.3,.5),(-39,42,0,5,9),(-29,41,0,11,13),
            (-15,41,0,10,10),(-2,41,0,12,14),(15,43,0,14,15),
            (24,47,0,11,13),(32,53,0,8,9),(38,60,0,5.6,5.8),
        ]
        if self.cat:
            body[2:6] = [(-29,42,0,9.2,11.6),(-15,41.5,0,9,9.8),(-2,41,0,10.2,13),(15,43,0,11.5,13.8)]
        head = [(42,64,0,8.2,8.1),(46,65,0,7.8,7.8),(49,64,0,6.4,6.2),
                (53,61.4,0,4.3,3.6),(56,60.3,0,3,2.4),(57,60,0,.9,1.4)] if self.cat else [
                (42,64.8,0,7.5,8.2),(46,65.2,0,7.3,7.5),(51,62.8,0,5.6,5.7),
                (56,61.2,0,4.7,4.3),(62,60.7,0,4.2,3.6),(66,60.1,0,3.2,2.3),(67,60,0,1.1,1.6)]
        (trunk_surface, trunk_normals), (head_surface, head_normals) = head_and_trunk(body + head, len(body)-1)
        add("skin","body","躯干与颈部","fur",[],surface=trunk_surface,seam_normals=trunk_normals)
        add("skin","head","头部与吻部","fur",[],
            "头颈交界共边，保留可单独选取的头部与吻部。犬猫采用不同吻长及颊部轮廓，待兽医审校。",
            surface=head_surface,seam_normals=head_normals)
        add("skin","nose","鼻镜","dark",[(muzzle-1.5,60.3,0,1.9,1.6),
            (muzzle-.1,60.5,0,2.6 if self.cat else 3,1.55 if self.cat else 1.8),(muzzle+.8,60.25,0,1.94,1.12)])
        tail = [(-38,47,0,3,3),(-46,51,0,3,3),(-53,57,0,2.5,2.7),(-62,63,0,1.8,2.3),
                (-73 if self.cat else -68,66,0,.85,1.1),(-79 if self.cat else -72,64,0,.12,.15)]
        add("skin","tail","尾部","fur",tail)
        for side, tag, label in ((1,"l","左"),(-1,"r","右")):
            for key, joints in self.limbs(side).items():
                widths = (6.4,4.0,2.32,1.69,2.28) if self.cat else (7,5,2.8,2.1,2.7)
                if key=="hind":
                    widths = (7.6,5.1,2.55,1.92,2.32) if self.cat else (8,6,3.2,2.3,2.9)
                rings = [(*point, width,width*1.12) for point,width in zip(joints,widths)]
                rings[0] = (joints[0][0],joints[0][1]+5,joints[0][2]*.8,5,5.5)
                rings.insert(-1,(joints[-1][0]-1.5,3.1,joints[-1][2],2.6,2.2))
                toe=joints[-1]
                rings.append((toe[0]+1.8,2.4,toe[2],2.15 if self.cat else 2.55,1.52))
                rings.append((toe[0]+3.1,2.10,toe[2],1.36,1.1))
                rings.append((toe[0]+3.8,1.92,toe[2],.42,.41))
                add("skin",f"{key}_{tag}",label+("前肢与足" if key=="fore" else "后肢与足"),"fur",rings)
                foot=label+("前足" if key=="fore" else "后足")
                add("skin",f"{key}_main_pad_{tag}",foot+"中央肉垫","pad",
                    [(toe[0]-.88,1.16,toe[2],.91,.18),(toe[0]+.19,1.12,toe[2],1.42,.38),
                     (toe[0]+1.18,1.17,toe[2],1.13,.32)])
                for i,offset in enumerate((-1.24,-.42,.42,1.24),2):
                    x=toe[0]+2.2+.37*(1.25-abs(offset))
                    z=toe[2]+offset
                    breadth=.57 if self.cat else .69
                    add("skin",f"{key}_toe_{tag}_{i}",f"{foot}第{i}趾外形","fur",[
                        (x-.83,2.36,z,breadth,.69),(x+.19,2.14,z,breadth,.62),
                        (x+.92,1.88,z,breadth*.76,.47),(x+1.12,1.81,z,.26,.30)],asym=.035)
                    add("skin",f"{key}_pad_{tag}_{i}",f"{foot}第{i}趾垫","pad",
                        [(x-.54,1.23,z,.29,.12),(x,1.17,z,.39,.25),(x+.61,1.24,z,.25,.16)])
                    if not self.cat:
                        add("skin",f"{key}_claw_{tag}_{i}",f"{foot}第{i}趾爪","claw",
                            [(x+.45,1.82,z,.20,.22),(x+1.12,1.57,z,.16,.17),
                             (x+1.46,1.39,z,.045,.048)],"犬足教学方案近似外露趾爪；猫采用静息收爪外观。")
            ear = [(42,69,side*5,4.2,4.8),(41,73,side*7,3.7,3.8),(40,78,side*9,2.4,2.6),
                   (40,83,side*9,.22,.32)] if self.cat else [
                   (41,68,side*6,3.8,4.5),(40,67,side*10,3.4,4.8),(39,61,side*12,2.8,4.2),
                   (40,55,side*12,1.0,2.6),(41,53,side*11,.2,.24)]
            add("skin",f"pinna_{tag}",label+"耳廓","fur",ear,asym=.035)
            if self.cat:
                add("skin",f"pinna_inner_{tag}",label+"耳廓内面","inner_pinna",[
                    (43.7,70.3,side*6.4,.95,1.3),(44,74.1,side*7.5,1.85,.74),
                    (42.0,78.8,side*8.6,.75,.48),(40.8,81,side*9,.18,.18)],asym=.04)
            x,y,z=(48.7,65.6,5.95) if self.cat else (49.1,65.1,6.13)
            add("skin",f"eye_{tag}",label+"眼部","eye",[(x-.26,y,side*(z-.8),.42,.37),
                (x,y,side*(z+.2),1.17,1.43),(x+.32,y,side*(z+.90),.91,1.11),
                (x+.39,y,side*(z+1.19),.21,.32)],asym=.03)
            add("skin",f"pupil_{tag}",label+"瞳孔","pupil",[
                (x+.41,y,side*(z+1.04),.56,.24 if self.cat else .52),
                (x+.42,y,side*(z+1.21),.52,.20 if self.cat else .44),
                (x+.43,y,side*(z+1.27),.35,.12 if self.cat else .30)],asym=.035)

    def scapula(self, side, tag, label):
        """Model the blade and lateral spine as a closed bone mesh approaching the glenoid."""
        width_axis = 7.2 if self.cat else 9.4
        # Each section describes y, cranial/caudal extent, lateral offset, sheet thickness and spine height.
        sections = [
            (57, 2, -.9, .66, .23, .07),
            (56, 8.8, -5.4, .69, .28, .52),
            (54, 11.0, -6.0, .75, .29, .93),
            (51, 12.7, -2.8, .83, .28, 1.52),
            (48, 13.9, 1.5, .91, .37, 1.92),
            (46, 14.6, 7.8, .97, .56, 1.56),
            (44.4, 14.65, 11.0, 1.01, .9, .73),
            (43.5, 14.5, 11.55, 1.02, 1.20, 0),
            (43.25, 13.85, 12.1, 1.02, .90, 0),
        ]
        if self.cat:
            # A more distinct caudoventral projection represents the felid suprahamate process.
            sections[1:6] = [
                (56, 8.2, -4.2, .68, .24, .60),
                (54, 10.3, -7.4, .73, .25, 1.05),
                (51, 12.9, -3.2, .81, .26, 1.76),
                (48, 14.1, 3.15, .90, .33, 2.06),
                (46, 14.2, 6.45, .97, .50, 2.06),
            ]
        rings=[]
        for i in range(len(sections)-1):
            neighbors=sections[max(0,i-1):i+3]
            if i==0:
                neighbors.insert(0,sections[0])
            if len(neighbors)<4:
                neighbors.append(sections[-1])
            rings.extend(interpolate(*neighbors,step/4) for step in range(4))
        rings.append(sections[-1])
        count=40
        points, uv = [], []
        spine_center=.43 if self.cat else .56
        for i,(y,cranial,caudal,lateral,thickness,ridge) in enumerate(rings):
            for segment in range(count):
                angle=2*math.pi*segment/count
                position=(1+math.cos(angle))/2
                x=caudal+(cranial-caudal)*position
                sheet=math.sin(angle)
                spine=ridge*math.exp(-((position-spine_center)/.16)**2)*max(sheet,0)
                hook=math.exp(-((y-46)/1.15)**2)*math.exp(-((position-.55)/.24)**2)*max(sheet,0)
                if self.cat:
                    x-=hook*2.55
                else:
                    x+=hook*.58
                z=side*(width_axis*lateral+sheet*thickness+spine+(.64 if self.cat else .36)*hook)
                height=43.25+(y-43.25)*.94 if self.cat else y
                points.append(om.MPoint(x,height,z))
                uv.append((segment/count,i/(len(rings)-1)))
        polygons=[]
        for i in range(len(rings)-1):
            for j in range(count):
                a=i*count+j
                b=i*count+(j+1)%count
                polygons.append((a,b,b+count,a+count))
        polygons.extend((tuple(reversed(range(count))),tuple(range(len(points)-count,len(points)))))
        if side<0:
            polygons=[tuple(reversed(face)) for face in polygons]
        # The two sides must both have an outward winding and enclose a finite volume.
        volume=0.0
        for face in polygons:
            a=om.MVector(points[face[0]])
            for start,end in zip(face[1:],face[2:]):
                b,c=(om.MVector(points[index]) for index in (start,end))
                volume+=a*(b^c)/6
        if volume<=0:
            raise ValueError((self.species,tag,"肩胛骨表面绕序有误",volume))
        traits=("肩峰与向尾侧延伸的肩峰上突近似轮廓" if self.cat else "清楚的肩胛冈与向腹侧延伸的肩峰近似轮廓")
        description=("近似显示肩胛骨板、冈上窝、冈下窝、"+traits+"。肩胛盂与肱骨头相邻，"
                     "具体个体比例、关节面和骨性标志仍待兽医审校。")
        self.add("skeleton","scapula_"+tag,label+"肩胛骨","bone",None,description,
                 surface=(points,polygons,uv))

    def bone(self):
        layer="skeleton"
        add=lambda key,label,rings,description="": self.add(layer,key,label,"bone",rings,description,.15)
        muzzle=54 if self.cat else 64
        cranial_rings=[(35,63,0,1.8,2),(39,64,0,5,5.5),(44,65.3,0,6.7,6.1),
                       (48,64.6,0,5.8,5.0),(51,62.9,0,4.6,3.9),(54,60.8,0,2.1,1.65)] if self.cat else [
                       (35,62.5,0,1.8,2.0),(39,63.6,0,4.9,5.1),(44,64.5,0,6.3,5.9),
                       (49,62.8,0,5.5,4.4),(54,61.4,0,4.05,3.28),(59,60.5,0,3.05,2.65),
                       (64,60,0,2.25,1.55),(65,60,0,1.4,1.0)]
        add("cranium","颅骨与上颌",cranial_rings,
            "犬猫分别使用短吻和长吻的颅顶、鼻梁及上颌轮廓。眼眶和鼻腔深层空间待兽医审校。")
        sections = [("cervical","颈椎",[(36-i*2.65,61-i*1.55) for i in range(7)]),
                    ("thoracic","胸椎",[(17-i*2.50,50-i*.095) for i in range(13)]),
                    ("lumbar","腰椎",[(-15-i*2.65,49) for i in range(7)]),
                    ("sacral","骶骨",[(-34,48)]),
                    ("caudal","尾椎",[(-38-i*2.12,48+i*.90-i*i*.016) for i in range(17 if self.cat else 15)])]
        for key, label, places in sections:
            for i,(x,y) in enumerate(places,1):
                radius=max(.42,1.63-i*.058) if key=="caudal" else 1.7
                node=f"{key}_{i:02}"
                name=label+(str(i) if len(places)>1 else "")
                if key=="caudal":
                    add(node,name,[(x-1.02,y,0,radius*.85,radius*.8),(x-.46,y+.32,0,radius,radius),
                                   (x+.8,y,0,radius*.9,radius*.78)])
                    continue
                atlas=key=="cervical" and i==1
                axis=key=="cervical" and i==2
                height=1.88 if atlas else (2.4 if key=="thoracic" else 1.75)
                width=(3.95 if atlas else 2.4) * (.88 if self.cat else 1.0)
                outer=[]
                canal=[]
                for side,up in polar():
                    lateral=1+.13*abs(side) if key in ("cervical","lumbar") else 1
                    spinous=(1.6 if axis else 1.15 if key=="thoracic" else .4)*max(0,up)**8
                    outer.append((width*side*lateral,height*up+spinous))
                    canal.append((.94*side,.76*up+.23))
                body=bony_opening(outer,canal,3.2 if atlas else 2.28,
                                  lambda z,v,depth:(x+depth,y+v,z))
                if axis:
                    dens=sweep([(x+.65,y-.7,0,.62,.51),(x+1.55,y-.53,0,.42,.45),
                                (x+2.39,y-.39,0,.24,.28)],.06,18)
                    body=joined_surfaces(body,dens)
                self.add(layer,node,name,"bone",[],
                         "环状寰椎及椎管示意。" if atlas else
                         "枢椎齿突、背侧棘突及椎管示意。" if axis else "椎管与棘突形态示意，待兽医审校。",
                         surface=body)
        add("sternum","胸骨",[(21,33,0,.56,.5),(17,29.5,0,1.1,.88),(7,27.5,0,1.35,.74),
            (-3,28,0,1.15,.76),(-11,30,0,.45,.38)])
        for side,tag,label in ((1,"l","左"),(-1,"r","右")):
            arch=[(40,65,side*4.65,.67,2.61),(40.15,61,side*4.55,1.16,2.75),
                  (40.6,58.5,side*4.45,1.22,1.95),(42.2,56.9,side*4.17,1.02,1.35),
                  (46.7,56.7,side*3.88,.88,1.02),(50.5,57.1,side*3.2,.87,.81),
                  (muzzle,57.3,side*2.12,.66,.52)] if self.cat else [
                  (40,65,side*4.8,.75,2.9),(40,61,side*4.8,1.25,3.2),
                  (40.6,59.4,side*4.65,1.48,2.1),(42,56.3,side*4.3,1.20,1.6),
                  (45,55.8,side*4.05,1.18,1.12),(51,56.6,side*3.8,1.1,1.1),
                  (muzzle-3,57.4,side*2.8,.95,.75),(muzzle,57.4,side*2.2,.75,.55)]
            self.add(layer,"mandible_"+tag,label+"下颌骨","bone",[],
                "下颌支、下颌角、下颌体及与颞下颌关节衔接的髁突示意，待兽医审校。",
                surface=joined_surfaces(sweep(arch,.14,28),sweep([
                    (39.5,61.1,side*3.80,.41,.53),(38.4,61.3,side*4.65,.72,.69),
                    (38.7,61.2,side*5.7,.45,.48)],.08,20)))
            self.teeth(side,tag,label)
            for i in range(13):
                x=17-i*2.5
                belly=29+i*.16
                add(f"rib_{tag}_{i+1:02}",f"{label}第{i+1}肋骨",[(x,49,side*1.7,.55,.53),
                    (x-.7,46,side*5.7,.48,.58),(x-2.1,40,side*(10.5+i*.10),.48,.59),
                    (x-1.8,34,side*9.3,.39,.58),(x+1.3,belly,side*(1.3 if i<9 else (i-6)*1.38),.28,.36)])
            z=side*(7.2 if self.cat else 9.4)
            self.scapula(side,tag,label)
            wide=1.0 if not self.cat else .88
            outer=[(u*6.7*wide,v*4.45) for u,v in polar()]
            opening=[(u*2.63*wide+.38,v*1.72-.52) for u,v in polar()]
            pelvis=bony_opening(outer,opening,2.4,lambda u,v,d:(-34+u,42+v+u*.25,z*.72+side*(u*.13+d)))
            ilium=sweep([(-25,49,z*.48,1.01,2.75),(-28,47,z*.62,1.73,3.4),
                         (-30.8,44,z*.76,1.13,2.16),(-32.2,43.1,z*.79,.74,1.3)],.13)
            self.add(layer,"pelvis_"+tag,label+"髋骨","bone",[],
                     "闭孔及髂骨翼为独立可编辑拓扑，髋臼及骨盆比例待兽医审校。",
                     surface=joined_surfaces(pelvis,ilium))
            if self.cat:
                add("clavicle_"+tag,label+"小锁骨",[(25,36,z*.5,.26,.28),(26,36,z*.69,.33,.36),(27,35,z*.80,.21,.25)])
            points=self.limbs(side)
            for (key, names) in (
                ("fore",(("humerus","肱骨"),("radius","桡骨"),("metacarpus","掌部主要骨"))),
                ("hind",(("femur","股骨"),("tibia","胫骨"),("metatarsus","跖部主要骨"))),
            ):
                chain = points[key]
                for i,(node,name) in enumerate(names):
                    p,q = chain[i],chain[i+1]
                    radius = (1.85,1.34,.94)[i]
                    between = tuple((a+b)/2 for a,b in zip(p,q))
                    if i==0:
                        delta=tuple((b-a) for a,b in zip(p,q))
                        shoulder=tuple(a+.12*d for a,d in zip(p,delta))
                        junction=tuple(a+.81*d for a,d in zip(p,delta))
                        add(node+"_"+tag,label+name,[
                            (*p,radius*.88,radius*.96),(*shoulder,radius*1.15,radius*1.22),
                            (*between,radius*.57,radius*.67),(*junction,radius*.71,radius*.74),(*q,radius*.92,radius*1.03)])
                    else:
                        add(node+"_"+tag,label+name,[(*p,radius*1.12,radius*1.18),(*between,radius*.63,radius*.73),
                            (*q,radius*.92,radius*1.03)])
                p,q=chain[1:3]
                alt,cn=("ulna","尺骨") if key=="fore" else ("fibula","腓骨")
                add(alt+"_"+tag,label+cn,[(p[0]-1.7,p[1]+.8,p[2]+side*.8,1.2,1.3),
                    ((p[0]+q[0])/2-1.1,(p[1]+q[1])/2,p[2]+side*.7,.68,.76),
                    (q[0]-1.3,q[1],q[2]+side*.5,.57,.6)])
                p=chain[3]
                self.distal_skeleton(side,tag,label,key,chain)

    def muscle(self):
        for side,tag,label in ((1,"l","左"),(-1,"r","右")):
            specs = [
                ("masseter","咬肌",[(42,65,5.1,.8,1.7),(45,61,6.4,1.8,3.9),(46,57,5.1,.6,1.4)]),
                ("brachiocephalicus","臂头肌",[(42,62,4.8,.7,1.2),(31,53,6.8,2.0,2.7),(22,42,9.4,2.1,2.8),(22,35,9.8,.7,.72)]),
                ("trapezius","斜方肌",[(15,53,2.5,.6,1.1),(12,50,6.8,2.0,5.4),(16,45,10.4,1.6,3.3),(20,41,11,.65,.91)]),
                ("latissimus","背阔肌",[(-20,49,4.3,.61,1.5),(-12,46,9,1.7,5.1),(2,41,11,2,6.1),(17,37,10,.9,2.0)]),
                ("triceps","肱三头肌",[(17,43,9.3,1.6,2.1),(17,37,10.2,3.3,4.2),(19,31,10.4,2.2,2.9),(21,28,9.9,.62,.8)]),
                ("pectoral","胸肌",[(15,28,1.3,.75,1.1),(17,30,6.8,2,4.2),(23,37,9,1.2,2.4)]),
                ("oblique","腹外斜肌",[(-20,44,8.2,1.0,3.1),(-16,40,10.3,1.8,6.7),(-9,36,10.5,2,6.6),(2,31,5.2,1.05,2.7)]),
                ("gluteal","臀肌",[(-39,47,6.8,1.3,2.5),(-32,47,8.8,3.0,5.1),(-28,43,11.5,2,4.0),(-26,40,10,.75,1.2)]),
                ("biceps_femoris","股二头肌",[(-37,44,10,1.3,2.1),(-32,37,11.2,3.3,5.0),(-29,31,11,2.7,3.5),(-22,27,9.2,.8,1.2)]),
                ("quadriceps","股四头肌", [(-28,43,8,1.2,1.7),(-24,39,9.8,2.9,3.8),(-20,32,10.3,2.2,2.6),(-20,28,9.3,.6,.72)]),
                ("gastrocnemius","腓肠肌",[(-22,29,9.4,1,1.3),(-29,23,10.5,2.4,2.9),(-32,16,10,1.35,1.6),(-31,8,9.4,.52,.76)]),
                ("infraspinatus","冈下肌",[(1,52,8,.62,.78),(7,51,9.4,1.26,2.6),(11,47,11.2,1.41,2.6),(15,44,11.4,.47,.62)]),
                ("supraspinatus","冈上肌",[(5,54,7.6,.52,.81),(10,52,9.2,1.08,2.3),(14,47,10,1.23,1.55),(16,43,10,.45,.49)]),
                ("biceps_brachii","肱二头肌",[(16,44,8.4,.65,.70),(20,37,9.2,1.65,1.85),(22,30,9.5,1.03,1.28),(20,26,9.3,.31,.42)]),
                ("extensor_digitorum","趾总伸肌",[(20,26,10.3,.59,.63),(19,21,10.5,1.08,1.04),(15,16,9.9,.67,.72),(16,9,9.8,.20,.25)]),
                ("tibialis_cranialis","胫骨前肌",[(-20,27,9,.57,.74),(-25,22,9.9,1.37,1.56),(-31,16,10,1.11,.97),(-30,10,9.8,.36,.38)]),
                ("semitendinosus","半腱肌",[(-38,41,9.1,.6,1.1),(-36,35,10.1,1.63,2.14),(-31,27,10.2,1.08,1.27),(-27,21,9.8,.37,.38)]),
                ("semimembranosus","半膜肌",[(-39,40,6.5,.61,.89),(-34,36,7.5,1.33,2.03),(-28,30,7.4,1.02,1.45),(-23,27,7.9,.40,.47)]),
                ("teres_major","大圆肌",[(4,49,8.3,.54,.70),(9,46,8.7,1.12,1.71),(14,41,8.4,1.03,1.33),(17,38,8.6,.31,.39)]),
                ("soleus","比目鱼肌",[(-28,23,9.6,.39,.50),(-30,19,9.9,.89,1.09),(-31.7,15.8,9.8,.77,.81),(-31.9,12,9.4,.31,.34)]),
            ]
            for key,name,rings in specs:
                if key=="soleus" and not self.cat:
                    continue
                mirror=[(x,y,z*side*(.81 if self.cat else 1),w,h) for x,y,z,w,h in rings]
                self.add("muscles",key+"_"+tag,label+name,"muscle",mirror,asym=.17)
            for key,name,rings in (
                ("calcaneal_tendon","跟总腱",[(-31,16,9.35,.36,.41),(-32,12,9.3,.29,.30),(-31.1,7,9.2,.25,.22)]),
                ("digital_extensor_tendon","趾伸肌腱",[(16,12,9.5,.26,.28),(16.2,6,9.42,.21,.24),(19,3.3,9.42,.18,.21)]),
            ):
                self.add("muscles",key+"_"+tag,label+name,"tendon",
                         [(x,y,z*side*(.81 if self.cat else 1),w,h) for x,y,z,w,h in rings],asym=.07)

    def viscera(self):
        for key, name, color, rings in [
            ("trachea","气管","airway",[(45,59,0,1.2,1.4),(33,51,0,1.4,1.3),(21,44,0,1.45,1.35),(12,39,0,1.4,1.4)]),
            ("lung_l","左肺","lung",[(20,44,3.2,.8,1.2),(15,42,4,3.4,4),(8,39,5.3,4.6,7.1),(0,37,6,4,6.2),(-5,35,6,1.5,2)]),
            ("lung_r","右肺","lung",[(21,44,-3.2,.8,1.2),(15,42,-4,3.4,4),(8,39,-5.4,4.4,7.0),(0,37,-6,4.7,6.3),(-6,35,-5,1.4,2)]),
            ("heart","心脏","heart",[(13,44,-1,1.6,1.8),(12,40,-.8,4.1,4.5),(10,36,0,4.7,4.2),(8,31,1.5,2.8,3.2),(7,29,2,.35,.55)]),
            ("liver_l","肝左侧叶群","liver",[(0,40,0,1,2),(-3,37,2.5,3.75,4.6),(-5,32,4.4,4.2,3.4),(-7,28,4.4,.8,1.2)]),
            ("liver_r","肝右侧叶群","liver",[(1,39,-3,.9,1.3),(-1,35,-5,3.5,5),(-5,33,-5,4.5,4.2),(-8,30,-3.5,.6,1.3)]),
            ("stomach","胃","stomach",[(-2,42,2,1,1.0),(-8,39,5,4,4),(-13,35,6.1,4.6,5),(-11,33,2,3.8,4.6),(-7,34,-2,1.7,2.2)]),
            ("spleen","脾","spleen",[(-10,36,8,.7,1.1),(-15,33,9,1.4,3.1),(-18,29,8.2,1.2,3.3),(-20,27,7,.4,.68)]),
            ("small_intestine","小肠袢","bowel",[(-8,33,-3,1.4,1.4),(-12,29,-5,1.4,1.5),(-22,30,-5,1.58,1.56),
                (-25,34,-1,1.35,1.55),(-21,34,4,1.3,1.4),(-14,31,4,1.3,1.42),(-12,29,1,1.3,1.55),
                (-17,27,0,1.35,1.55),(-25,28,3,1.26,1.42),(-27,31,5,1.1,1.2)]),
            ("large_intestine","结肠与直肠","bowel",[(-27,31,5,1.1,1.15),(-21,38,4.5,1.55,1.65),(-15,40,0,1.8,1.8),
                (-22,40,-2,1.8,1.8),(-30,38,-1.2,1.52,1.58),(-37,38,0,1.05,.97)]),
            ("kidney_l","左肾","kidney",[(-16,44,5,.65,.77),(-18,44,5.4,2.2,2.8),(-22,43.5,5,2.9,3),(-25,43,5,.65,1.06)]),
            ("kidney_r","右肾","kidney",[(-11,44,-5,.7,.82),(-14,44,-5.4,2.2,2.7),(-17,43.8,-5.6,2.7,3.1),(-20,43,-5.3,.72,.91)]),
            ("diaphragm","膈肌","tendon",[(2.2,47,0,.4,.8),(-.6,42,0,4.2,1.5),(-4,36,0,9.1,1.25),(-4.7,29,0,6,.72),(-5,25,0,.7,.22)]),
            ("esophagus","食管","airway",[(47,60,-1,.68,.74),(33,53,-.9,.69,.69),(19,47,-.8,.75,.76),
                (9,44,-.7,.75,.68),(1,41,0,.66,.75),(-5,39,2,.52,.55)]),
            ("aortic_arch","主动脉弓","heart",[(12,39,-1,1.15,1.13),(14,44,-.7,1.03,1.05),(12,47,-.5,.99,1),
                (7,47,-.44,.92,.93),(-2,46,-.3,.72,.85),(-13,46,-.2,.63,.66)]),
            ("ureter_l","左输尿管","airway",[(-22,43.2,3.3,.27,.26),(-24,40.1,2.9,.24,.26),(-26,35,3.1,.23,.24),(-30,30.9,1.8,.21,.22)]),
            ("ureter_r","右输尿管","airway",[(-16,43,-3.45,.26,.27),(-20,40,-3.1,.22,.25),(-25,35,-3.4,.23,.24),(-30,30.9,-1.8,.21,.23)]),
            ("bladder","膀胱","stomach",[(-25,29,0,.42,.51),(-28,28.7,0,2.4,2.6),(-31,29.2,0,2.4,2.2),(-34,30.5,0,.58,.53)]),
            ("main_bronchus_l","左主支气管","airway",[(12,39,0,.88,.87),(11.2,39.9,1.5,.82,.81),(10,40.7,3.2,.66,.65),(8.8,41,4.2,.42,.42)]),
            ("main_bronchus_r","右主支气管","airway",[(12,39,0,.96,.90),(11.5,40.1,-1.7,.87,.82),(10.5,40.7,-3.3,.72,.67),(8.8,41,-4.2,.46,.43)]),
            ("pulmonary_trunk","肺动脉干","heart",[(11,39,1.7,.69,.68),(13.5,42,1.1,.72,.69),(13.7,44,-.3,.63,.62),(12.9,44.4,-1.5,.47,.47)]),
        ]:
            if self.cat and key in ("stomach","spleen","kidney_l","kidney_r","lung_l","lung_r"):
                rings=[(x, y+.35*z*.1, z*.88, w*.94, h*.91) for x,y,z,w,h in rings]
            self.add("visceral",key,name,color,rings,asym=.19)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def publish():
    index, results, staged = {}, {}, []
    selected_layers=("skin","skeleton","assembly") if "--form" in sys.argv else (
        ("muscles","visceral","assembly") if "--connections" in sys.argv else (
        ("skeleton","assembly") if "--skeleton-only" in sys.argv else (
        ("skin","assembly") if "--skin-only" in sys.argv else (*LAYERS,"assembly"))))
    for species in ("canine","feline"):
        animal = Animal(species)
        animal.skin()
        animal.bone()
        animal.muscle()
        animal.viscera()
        cmds.fileInfo("review","Draft teaching approximation, pending veterinary review")
        cmds.fileInfo("reference", REFERENCE_URL)
        index[species] = {}
        for layer in selected_layers:
            stem = f"{species}-{layer}"
            files = {ext:WORK/(stem+"."+ext) for ext in ("ma","fbx","glb")}
            batch = animal.meshes[layer] if layer!="assembly" else [shape for group in animal.meshes.values() for shape in group]
            cmds.select(animal.groups[layer] if layer!="assembly" else animal.root,replace=True)
            cmds.file(files["ma"].as_posix(),exportSelected=True,type="mayaAscii",force=True)
            mel.eval("FBXResetExport")
            mel.eval('FBXExport -f "'+files["fbx"].as_posix()+'" -s')
            stats = exporter.export_glb(cmds,om,batch,files["glb"],animal.materials,
                 {"species":species,"layer":layer,"review":"draft","reference":REFERENCE_URL})
            results[stem] = {**stats,"sha256":{ext:sha(path) for ext,path in files.items()}}
            staged.extend((file,OUT/file.name) for file in files.values())
            if layer in LAYERS:
                staged.append((files["glb"],WEB/files["glb"].name))
                index[species][layer] = {
                    "file":"/assets/anatomy/"+files["glb"].name,"parts":animal.parts[layer],
                    "author":"项目自主建模","reviewed":False,"source":REFERENCE,
                    **({"references":[*SCAPULA_REFERENCES,*FORM_REFERENCES]} if layer=="skeleton" else {}),
                    **({"references":FORM_REFERENCES[:2]} if layer=="skin" else {}),
                    "scope":"待兽医专业审校 · 主要结构位置与形态示意",
                    "framing":[[-.81*animal.scale,0,-.17*animal.scale],[.69*animal.scale,.86*animal.scale,.17*animal.scale]],
                }
    for stem, stats in results.items():
        cmds.file((WORK/(stem+".ma")).as_posix(),open=True,force=True,executeScriptNodes=False)
        assert len(cmds.ls(type="mesh",noIntermediate=True))==stats["meshCount"],stem
        cmds.file(new=True,force=True)
        cmds.file((WORK/(stem+".fbx")).as_posix(),i=True,type="FBX",executeScriptNodes=False)
        shapes=cmds.ls(type="mesh",noIntermediate=True)
        assert len(shapes)==stats["meshCount"],stem
        assert all(cmds.polyEvaluate(shape,uvcoord=True)>0 for shape in shapes),stem
        stats["fbxMeshes"]=len(shapes)
        print(stem,stats["meshCount"],stats["triangles"],flush=True)
    for file, target in staged:
        temp=target.with_suffix(target.suffix+".tmp")
        shutil.copyfile(file,temp)
        os.replace(temp,target)
    layers_file=WEB/"layers.json"
    if layers_file.exists() and len(selected_layers)<len(LAYERS)+1:
        previous=json.loads(layers_file.read_bytes())
        index={species:{**previous[species],**layers} for species,layers in index.items()}
    layers_file.write_text(json.dumps(index,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"来源与待审状态.json").write_text(json.dumps({
        "reference":REFERENCE,"url":REFERENCE_URL,"scapulaReferences":SCAPULA_REFERENCES,"formReferences":FORM_REFERENCES,
        "use":"参考体区、结构名称与比较形态，自主绘制网格。",
        "scale":"同物种各层共用厘米坐标。犬为教学体型，猫采用单独耳鼻轮廓、小锁骨及比例调整。",
        "review":"待兽医教师审校。精修头颈共边外皮、眼耳、各趾轮廓、颅与上下颌、裂齿根、椎管、闭孔和四肢骨。保留原肌群及器官连接。建模比例、真实关节面和完整血管神经网络仍待复核。",
    },ensure_ascii=False,indent=2),encoding="utf-8")
    (WORK/"anatomy-export.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")


try:
    publish()
finally:
    maya.standalone.uninitialize()
