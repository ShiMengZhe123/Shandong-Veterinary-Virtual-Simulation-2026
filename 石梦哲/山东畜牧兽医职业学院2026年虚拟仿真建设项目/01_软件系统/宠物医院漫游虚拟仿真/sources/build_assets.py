"""Build the project-owned scale and OBJ bridges for static source models."""
from pathlib import Path
import json
import struct
import math

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT.parent / "web" / "assets"
PARTS = {
    "scale_body": ((0, .065, 0), (1.12, .13, .78), (.29,.40,.42)),
    "scale_platform": ((0,.145,.03), (1.04,.05,.68), (.58,.67,.67)),
    "scale_post": ((-.32,.51,-.26), (.072,.84,.08), (.36,.46,.47)),
    "scale_display": ((-.32,.99,-.24), (.37,.20,.095), (.10,.22,.20)),
    "scale_zero": ((-.20,.95,-.182), (.10,.08,.04), (.05,.70,.40)),
}
VERTS = [(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
         (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]
TRIS = [(0,3,2),(0,2,1),(4,5,6),(4,6,7),(0,4,7),(0,7,3),
        (1,2,6),(1,6,5),(0,1,5),(0,5,4),(3,7,6),(3,6,2)]

def build():
    geom = bytearray()
    doc = dict(asset={"version":"2.0","generator":"Pet hospital prototype"}, scene=0,
               scenes=[{"nodes":[0]}], nodes=[{"name":"scale","children":list(range(1,6))}],
               meshes=[],materials=[],accessors=[],bufferViews=[],buffers=[])
    for index,(name,(pos,size,color)) in enumerate(PARTS.items()):
        length = len(geom)
        vertices = [tuple(v[i]*size[i]/2 for i in range(3)) for v in VERTS]
        for face in TRIS:
            for vertex in face:
                geom += struct.pack("<3f",*vertices[vertex])
        doc["bufferViews"].append({"buffer":0,"byteOffset":length,"byteLength":len(geom)-length})
        doc["accessors"].append(dict(bufferView=index,componentType=5126,count=36,type="VEC3",
                                     min=[-i/2 for i in size],max=[i/2 for i in size]))
        doc["materials"].append(dict(pbrMetallicRoughness=dict(baseColorFactor=[*color,1],metallicFactor=0,roughnessFactor=.75)))
        doc["meshes"].append(dict(primitives=[dict(attributes={"POSITION":index},material=index)]))
        doc["nodes"].append(dict(name=name,mesh=index,translation=pos))
    doc["buffers"]=[{"byteLength":len(geom)}]
    raw=json.dumps(doc,separators=(",",":")).encode()
    raw+=b" "*(-len(raw)%4)
    (ASSETS/"scale-local.glb").write_bytes(struct.pack("<4sII",b"glTF",2,28+len(raw)+len(geom))
       +struct.pack("<I4s",len(raw),b"JSON")+raw+struct.pack("<I4s",len(geom),b"BIN\0")+geom)

def bridge(source):
    raw=source.read_bytes()
    json_bytes=int.from_bytes(raw[12:16],"little")
    doc=json.loads(raw[20:20+json_bytes])
    binary=raw[28+json_bytes:]
    fmt={5120:"b",5121:"B",5122:"h",5123:"H",5125:"I",5126:"f"}
    def getter(index):
        a=doc["accessors"][index]
        view=doc["bufferViews"][a["bufferView"]]
        count={"VEC3":3,"SCALAR":1}[a["type"]]
        kind=a["componentType"]
        layout=struct.Struct("<"+fmt[kind]*count)
        offset=view.get("byteOffset",0)+a.get("byteOffset",0)
        stride=view.get("byteStride",layout.size)
        for i in range(a["count"]):
            values=layout.unpack_from(binary,offset+i*stride)
            if a.get("normalized"):
                values=tuple(max(-1,v/32767) for v in values)
            yield values
    def transformed(p,node):
        s=node.get("scale",(1,1,1))
        x,y,z=(p[i]*s[i] for i in range(3))
        qx,qy,qz,qw=node.get("rotation",(0,0,0,1))
        tx,ty,tz=2*(qy*z-qz*y),2*(qz*x-qx*z),2*(qx*y-qy*x)
        bx,by,bz=node.get("translation",(0,0,0))
        return (x+qw*tx+qy*tz-qz*ty+bx,y+qw*ty+qz*tx-qx*tz+by,z+qw*tz+qx*ty-qy*tx+bz)
    target=ROOT/source.with_suffix(".obj").name
    base=1
    with target.open("w", encoding="utf8") as f:
        f.write("# glTF meters converted to Maya centimeters. Geometry-only bridge.\n")
        def traverse(i, parents):
            nonlocal base
            node=doc["nodes"][i]
            chain=[node]+parents
            if "mesh" in node:
                for part,primitive in enumerate(doc["meshes"][node["mesh"]]["primitives"]):
                    name=node.get("name",str(i)).replace("-","_").replace("/","_")
                    name=f"mesh_{name}_{part}"
                    f.write(f"o {name}\ng {name}\n")
                    points=list(getter(primitive["attributes"]["POSITION"]))
                    for point in points:
                        for step in chain: point=transformed(point,step)
                        f.write("v {:.6f} {:.6f} {:.6f}\n".format(*(v*100 for v in point)))
                    ids=[v[0] for v in getter(primitive["indices"])] if "indices" in primitive else list(range(len(points)))
                    for idx in range(0,len(ids),3):
                        f.write("f {} {} {}\n".format(*(v+base for v in ids[idx:idx+3])))
                    base+=len(points)
            for child in node.get("children",[]): traverse(child,chain)
        for i in doc["scenes"][doc.get("scene",0)]["nodes"]: traverse(i,[])
    print(target.name,base-1,"vertices")

if __name__=="__main__":
    build()
    for filename in ("scale-local.glb","clinic-scale-v1.glb","clinic-pack.glb"):
        bridge(ASSETS/filename)
