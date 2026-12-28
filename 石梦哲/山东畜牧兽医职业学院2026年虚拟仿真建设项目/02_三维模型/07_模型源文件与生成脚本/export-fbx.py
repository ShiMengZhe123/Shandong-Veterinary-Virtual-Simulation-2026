"""Export the hospital's static glTF assets to editable FBX 7.4 ASCII.

The GLB remains the PBR reference. FBX carries named transforms, polygon
geometry, UVs, vertex normals, material assignments and relative color maps.
"""
import csv
import hashlib
import json
import math
import re
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE.parent
INDEX = MODELS / "08_完整模型交付清单"
FOLDERS = ("01_医院建筑与公共空间", "02_十一科室场景", "03_医疗设备", "04_家具及辅助陈设")
TYPES = {5120:"b",5121:"B",5122:"h",5123:"H",5125:"I",5126:"f"}
WIDTHS = {"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4}


def array(name,values,level=2):
    depth="\t"*level
    values=list(values)
    numbers=",".join(f"{value:.8g}" if isinstance(value,float) else str(value) for value in values)
    return f"{depth}{name}: *{len(values)} {{\n{depth}\ta: {numbers}\n{depth}}}"


def block(name, fields, level=1):
    margin="\t"*level
    return f"{margin}{name} {{\n" + "\n".join(fields) + f"\n{margin}}}"


def field(name, kind, value, flags=""):
    if isinstance(value,(list,tuple)):
        value=",".join(str(v) for v in value)
    elif isinstance(value,str):
        value=f'"{value}"'
    return f'\t\t\tP: "{name}", "{kind}", "", "{flags}",{value}'


def label(name, default):
    return re.sub(r'[\x00-\x1f"\\:]',"_",name or default)


def rotation_angles(q):
    x,y,z,w=q
    # Intrinsic XYZ, the default FBX Euler order.
    xx,yy,zz=x*x,y*y,z*z
    a=1-2*(yy+zz)
    b=2*(x*y-z*w)
    c=2*(x*z+y*w)
    d=2*(y*z-x*w)
    e=1-2*(xx+yy)
    if abs(c)<.9999999:
        return [math.degrees(math.atan2(-d,e)),math.degrees(math.asin(c)),math.degrees(math.atan2(-b,a))]
    return [math.degrees(math.atan2(2*(y*z+x*w),1-2*(xx+zz))),math.copysign(90,c),0]


class Model:
    def __init__(self,path):
        self.path=path
        content=path.read_bytes()
        magic,version,total,size,chunk=struct.unpack_from("<4sIII4s",content)
        assert (magic,version,total,chunk)==(b"glTF",2,len(content),b"JSON"),path
        self.data=json.loads(content[20:20+size])
        self.buffer=content[28+size:]
        self.counter=50000
        self.objects=[]
        self.links=[]
        self.tris=self.meshes=self.normals=self.uvs=0
        self.textures={}
        self.active_mats=set()

    def next(self):
        self.counter+=1
        return self.counter

    def connect(self,child,parent,channel=None):
        self.links.append(f'\tC: "OP",{child},{parent},"{channel}"' if channel else f'\tC: "OO",{child},{parent}')

    def accessor(self,key):
        accessor=self.data["accessors"][key]
        view=self.data["bufferViews"][accessor["bufferView"]]
        assert not accessor.get("sparse"), self.path
        layout=struct.Struct("<"+TYPES[accessor["componentType"]]*WIDTHS[accessor["type"]])
        stride=view.get("byteStride",layout.size)
        start=view.get("byteOffset",0)+accessor.get("byteOffset",0)
        rows=[layout.unpack_from(self.buffer,start+i*stride) for i in range(accessor["count"])]
        if accessor.get("normalized"):
            limit={5120:127,5121:255,5122:32767,5123:65535}[accessor["componentType"]]
            return [tuple(max(-1,value/limit) for value in row) for row in rows]
        return rows

    def image(self,index):
        img=self.data["images"][index]
        view=self.data["bufferViews"][img["bufferView"]]
        offset=view.get("byteOffset",0)
        content=self.buffer[offset:offset+view["byteLength"]]
        ext={"image/png":"png","image/jpeg":"jpg","image/webp":"webp"}[img["mimeType"]]
        folder=MODELS/"05_材质与纹理"
        folder.mkdir(exist_ok=True)
        assert folder.resolve()==folder
        name=hashlib.sha256(content).hexdigest()[:20]+"."+ext
        dst=folder/name
        assert dst.resolve()==dst
        dst.write_bytes(content)
        return "../05_材质与纹理/"+name

    def texture(self,definition,material):
        texture=self.data["textures"][definition["index"]]
        index=texture["source"]
        transform=definition.get("extensions",{}).get("KHR_texture_transform",{})
        key=(index,tuple(transform.get("offset",[0,0])),tuple(transform.get("scale",[1,1])))
        if key not in self.textures:
            path=self.image(index)
            video,ref=self.next(),self.next()
            self.objects.append(block(f'Video: {video}, "Video::Image_{index}", "Clip"',[
                '\t\tType: "Clip"',f'\t\tFilename: "{path}"',f'\t\tRelativeFilename: "{path}"']))
            self.objects.append(block(f'Texture: {ref}, "Texture::Image_{index}", ""',[
                '\t\tType: "TextureVideoClip"', '\t\tVersion: 202',
                f'\t\tFileName: "{path}"', f'\t\tRelativeFilename: "{path}"',
                block("Properties70:",[field("Translation","Vector",(*key[1],0)),
                                        field("Scaling","Vector",(*key[2],1)),
                                        field("UVSet","KString","UVMap")],2)]))
            self.connect(video,ref)
            self.textures[key]=ref
        self.connect(self.textures[key],material,"DiffuseColor")

    def material(self,index):
        mid=1000+index
        if index in self.active_mats:
            return mid
        self.active_mats.add(index)
        mat=self.data["materials"][index]
        pbr=mat.get("pbrMetallicRoughness",{})
        base=pbr.get("baseColorFactor",[1,1,1,1])
        name=label(mat.get("name"),f"Material_{index}")
        self.objects.append(block(f'Material: {mid}, "Material::{name}", ""',[
            '\t\tVersion: 102','\t\tShadingModel: "phong"','\t\tMultiLayer: 0',
            block("Properties70:",[
                field("DiffuseColor","Color",base[:3]),field("DiffuseFactor","double",1),
                field("TransparencyFactor","double",1-base[3]),
                field("Shininess","double",round((1-pbr.get("roughnessFactor",1))*80,5)),
                field("SpecularFactor","double",pbr.get("metallicFactor",0)),
                field("EmissiveColor","Color",mat.get("emissiveFactor",[0,0,0])),
                field("PBRRoughness","double",pbr.get("roughnessFactor",1)),
                field("PBRMetalness","double",pbr.get("metallicFactor",0))],2)]))
        if pbr.get("baseColorTexture"):
            self.texture(pbr["baseColorTexture"],mid)
        for attr in ("normalTexture","occlusionTexture","emissiveTexture"):
            if attr in mat:
                self.image(self.data["textures"][mat[attr]["index"]]["source"])
        if pbr.get("metallicRoughnessTexture"):
            self.image(self.data["textures"][pbr["metallicRoughnessTexture"]["index"]]["source"])
        return mid

    def model(self,key,parent,name,translation,rotation,scale,kind):
        attrs=[field("Lcl Translation","Lcl Translation",translation,"A"),
               field("Lcl Rotation","Lcl Rotation",rotation,"A"),
               field("Lcl Scaling","Lcl Scaling",scale,"A"),
               # Maya needs the active attribute index to attach the geometry to the model.
               '\t\t\tP: "DefaultAttributeIndex", "int", "Integer", "",0',
               field("RotationOrder","enum",5),field("InheritType","enum",1)]
        self.objects.append(block(f'Model: {key}, "Model::{name}", "{kind}"',[
            '\t\tVersion: 232',block("Properties70:",attrs,2),'\t\tShading: T','\t\tCulling: "CullingOff"']))
        self.connect(key,parent)

    def primitive(self,parent,name,source):
        assert source.get("mode",4)==4, self.path
        group=self.next()
        self.model(group,parent,name,[0,0,0],[0,0,0],[1,1,1],"Mesh")
        index=self.next()
        attr=source["attributes"]
        pos=self.accessor(attr["POSITION"])
        order=[value[0] for value in self.accessor(source["indices"])] if "indices" in source else list(range(len(pos)))
        assert len(order)%3==0 and pos
        poly=[(-value-1 if i%3==2 else value) for i,value in enumerate(order)]
        layers=[]
        geometry=["\t\tGeometryVersion: 124",array("Vertices",(v for xyz in pos for v in xyz)),
                  array("PolygonVertexIndex",poly)]
        self.tris+=len(order)//3
        self.meshes+=1
        for kind,attribute,name_key in (("Normal","NORMAL","Normals"),("UV","TEXCOORD_0","UV")):
            if attribute not in attr:
                continue
            data=self.accessor(attr[attribute])
            if kind=="UV":
                data=[(u,1-v) for u,v in data]
                self.uvs+=1
            else:self.normals+=1
            layer="LayerElement"+kind
            geometry.append(block(layer+": 0", ['\t\t\tVersion: 101','\t\t\tName: "UVMap"' if kind=="UV" else '\t\t\tName: ""',
                '\t\t\tMappingInformationType: "ByPolygonVertex"',
                '\t\t\tReferenceInformationType: "Direct"',
                array(name_key,(v for i in order for v in data[i]),3)],2))
            layers.append(layer)
        material=source.get("material")
        if material is not None:
            geometry.append(block("LayerElementMaterial: 0",['\t\t\tVersion: 101','\t\t\tName: ""',
                '\t\t\tMappingInformationType: "AllSame"','\t\t\tReferenceInformationType: "IndexToDirect"',
                array("Materials",[0],3)],2))
            layers.append("LayerElementMaterial")
        geometry.append(block("Layer: 0",['\t\t\tVersion: 100',*[block("LayerElement:",[
            f'\t\t\t\tType: "{layer}"','\t\t\t\tTypedIndex: 0'],3) for layer in layers]],2))
        self.objects.append(block(f'Geometry: {index}, "Geometry::{name}", "Mesh"',geometry))
        self.connect(index,group)
        if material is not None:
            self.connect(self.material(material),group)

    def walk(self,index,parent):
        node=self.data["nodes"][index]
        assert "matrix" not in node and "skin" not in node, (self.path,index)
        name=label(node.get("name"),f"Node_{index}")
        key=self.next()
        self.model(key,parent,name,node.get("translation",[0,0,0]),rotation_angles(node.get("rotation",[0,0,0,1])),
                   node.get("scale",[1,1,1]),"Null")
        if "mesh" in node:
            for i,primitive in enumerate(self.data["meshes"][node["mesh"]]["primitives"]):
                self.primitive(key,f"{name}_mesh_{i}",primitive)
        for i in node.get("children",[]):
            self.walk(i,key)

    def export(self):
        for i in self.data["scenes"][self.data["scene"]]["nodes"]:
            self.walk(i,0)
        self.model(self.next(),0,"Scene_Origin",[0,0,0],[0,0,0],[1,1,1],"Null")
        counts={
            "Geometry":self.meshes,
            "Model":len(self.data["nodes"])+self.meshes+1,
            "Material":len(self.active_mats),
            "Texture":len(self.textures),
            "Video":len(self.textures),
        }
        settings=[field(key,"int",v) for key,v in {"UpAxis":1,"UpAxisSign":1,"FrontAxis":2,"FrontAxisSign":-1,
                "CoordAxis":0,"CoordAxisSign":1,"OriginalUpAxis":1,"OriginalUpAxisSign":1}.items()]
        header=['; FBX 7.4.0 project file',
            'FBXHeaderExtension:  {\n\tFBXHeaderVersion: 1003\n\tFBXVersion: 7400\n\tCreator: "Hospital GLB exchange"\n}',
            'GlobalSettings: {\n\tVersion: 1000\n'+block('Properties70:',[v[1:] for v in settings]+[
                field("UnitScaleFactor","double",100)[1:],field("OriginalUnitScaleFactor","double",100)[1:]])+'\n}',
            'Documents: {\n\tCount: 1\n\tDocument: 1, "Scene", "Scene" {\n\t\tRootNode: 0\n\t}\n}',
            'Definitions: {\n\tVersion: 100\n\tCount: '+str(sum(counts.values()))+'\n'+'\n'.join(
                f'\tObjectType: "{kind}" {{\n\t\tCount: {count}\n\t}}' for kind,count in counts.items() if count)+'\n}',
            'Objects: {\n'+'\n'.join(self.objects)+'\n}',
            'Connections: {\n'+'\n'.join(self.links)+'\n}']
        target=self.path.with_suffix(".fbx")
        assert target.resolve()==target
        target.write_text("\n".join(header)+"\n",encoding="utf8",newline="\n")
        return {"asset":self.path.stem,"glb":str(self.path.relative_to(MODELS)),
                "fbx":str(target.relative_to(MODELS)),"fbx_bytes":target.stat().st_size,
                "mesh_count":self.meshes,"triangles":self.tris,"normals":self.normals,"uvs":self.uvs,
                "color_maps":len(self.textures),"glb_embedded_images":len(self.data.get("images",[])),
                "animations":len(self.data.get("animations",[])),"unit":"m","model_status":"方案模型或局部图谱"}


def main():
    INDEX.mkdir(exist_ok=True)
    assert INDEX.resolve()==INDEX
    rows=[]
    for folder in FOLDERS:
        for path in sorted((MODELS/folder).glob("*.glb")):
            assert path.resolve()==path
            result=Model(path).export()
            rows.append(result)
            print(result["asset"],result["mesh_count"],result["triangles"],flush=True)
    assert rows,"No captured GLB assets"
    with (INDEX/"模型导出清单.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__=="__main__":
    main()
