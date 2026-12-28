"""Convert selected CC0 Cornell NIfTI masks to named Maya and GLB surface meshes."""
from array import array
from io import BytesIO
from collections import defaultdict
from gzip import GzipFile
from math import sqrt
import hashlib
import json
from pathlib import Path
import struct
from urllib.request import Request,urlopen
from zipfile import ZipFile

from refine_lab_maya import Model,SOURCES,ASSETS,cmds,om,maya

REFS={
    "canine":("https://doi.org/10.7298/4t8z-aw34.2","dd1636eb-b542-4cf8-9789-cbd7b7cd0ea5","canine-cortical-atlas",
        "Philippa J. Johnson、Erica F. Barry；Cornell University Library eCommons",
        [("frontal_lobe_mask.nii.gz","frontal","额叶区域","accent"),
         ("parietal_lobe_mask.nii.gz","parietal","顶叶区域","blue"),
         ("occipital_lobe_mask.nii.gz","occipital","枕叶区域","amber")]),
    "feline":("https://doi.org/10.7298/X48W3BHQ.2","90277b70-b77e-402b-99ee-fc9bb92da4b5","feline-white-matter-atlas",
        "Philippa J. Johnson、Erica F. Barry、Wenming Luh、Ashish Raj、Sofia Cerda-Gonzalez；Cornell University Library eCommons",
        [("CC.nii.gz","corpus_callosum","胼胝体","enamel"),("Cingulum_L.nii.gz","cingulum_left","左扣带束","blue"),
         ("Cingulum_R.nii.gz","cingulum_right","右扣带束","accent")])
}

# Each face is oriented outward in the right-handed voxel grid.
FACES=[
 ((-1,0,0),[(0,0,0),(0,0,1),(0,1,1),(0,1,0)]),((1,0,0),[(1,0,0),(1,1,0),(1,1,1),(1,0,1)]),
 ((0,-1,0),[(0,0,0),(1,0,0),(1,0,1),(0,0,1)]),((0,1,0),[(0,1,0),(0,1,1),(1,1,1),(1,1,0)]),
 ((0,0,-1),[(0,0,0),(0,1,0),(1,1,0),(1,0,0)]),((0,0,1),[(0,0,1),(1,0,1),(1,1,1),(0,1,1)])
]


def affine(header):
    qform,sform=struct.unpack_from("<hh",header,252)
    if sform:
        values=struct.unpack_from("<12f",header,280)
        return [values[i:i+4] for i in (0,4,8)]
    if not qform:
        raise ValueError("NIfTI physical orientation metadata is missing")
    pixdim=struct.unpack_from("<8f",header,76)
    b,c,d,x,y,z=struct.unpack_from("<6f",header,256)
    a=sqrt(max(0,1-b*b-c*c-d*d))
    if a<1e-7:
        norm=sqrt(b*b+c*c+d*d)
        b,c,d=b/norm,c/norm,d/norm
        a=0
    basis=((a*a+b*b-c*c-d*d,2*(b*c-a*d),2*(b*d+a*c)),
           (2*(b*c+a*d),a*a+c*c-b*b-d*d,2*(c*d-a*b)),
           (2*(b*d-a*c),2*(c*d+a*b),a*a+d*d-b*b-c*c))
    factors=(pixdim[1],pixdim[2],pixdim[3]*(-1 if pixdim[0]<0 else 1))
    return [[col*factors[i] for i,col in enumerate(row)]+[origin] for row,origin in zip(basis,(x,y,z))]


def decode(data, stride=2):
    with GzipFile(fileobj=BytesIO(data)) as f:
        header=f.read(352)
        if len(header)!=352 or struct.unpack_from("<i",header)[0]!=348 or header[344:348]!=b"n+1\0":
            raise ValueError("Unsupported NIfTI header")
        dims=struct.unpack_from("<8h",header,40)
        if dims[0]!=3 or any(not 1<=n<=300 for n in dims[1:4]):
            raise ValueError("Unsupported NIfTI shape")
        if header[123]&7 != 2:
            raise ValueError("Expected millimeter NIfTI units")
        x,y,z=dims[1:4]
        datatype=struct.unpack_from("<h",header,70)[0]
        encoding={4:"h",16:"f"}.get(datatype)
        if not encoding:
            raise ValueError("Unsupported label mask type")
        values=array(encoding)
        expected=x*y*z*values.itemsize
        offset=int(struct.unpack_from("<f",header,108)[0])
        if offset<352 or offset>1024*1024:
            raise ValueError("Invalid volume offset")
        f.read(offset-352)
        payload=f.read(expected+1)
        if len(payload)!=expected:
            raise ValueError("Truncated volume")
        values.frombytes(payload)
    dense=defaultdict(int)
    for index,value in enumerate(values):
        if value>.5:
            dense[((index%x)//stride,((index//x)%y)//stride,(index//(x*y))//stride)]+=1
    cells={cell for cell,count in dense.items() if count>=2}
    if not cells:
        raise ValueError("The selected structure mask has no usable voxels")
    return cells,affine(header),stride


def surface(cells, transform, stride):
    index_by_point={}
    lattice=[]
    faces=[]
    neighbors=defaultdict(set)
    for cell in sorted(cells):
        i,j,k=cell
        for (di,dj,dk),corners in FACES:
            if (i+di,j+dj,k+dk) in cells:
                continue
            face=[]
            for a,b,c in corners:
                point=(i+a,j+b,k+c)
                if point not in index_by_point:
                    index_by_point[point]=len(lattice)
                    lattice.append(point)
                face.append(index_by_point[point])
            faces.append(face)
            for start,end in zip(face,face[1:]+face[:1]):
                neighbors[start].add(end)
                neighbors[end].add(start)
    smooth=[list(point) for point in lattice]
    for weight in (.28,-.29):
        smooth=[[p[axis]+weight*(sum(smooth[n][axis] for n in neighbors[i])/len(neighbors[i])-p[axis])
                 for axis in range(3)] for i,p in enumerate(smooth)]
    physical=[]
    for point in smooth:
        mm=[sum(row[i]*(stride*point[i]-.5) for i in range(3))+row[3] for row in transform]
        physical.append((mm[0]/10,mm[2]/10,-mm[1]/10))
    uvs=[]
    for face in faces:
        points=[lattice[i] for i in face]
        axes=[axis for axis in range(3) if len({point[axis] for point in points})>1]
        for point in points:
            uvs.append([point[axis]*stride/220 for axis in axes])
    # A reflected NIfTI affine requires winding correction after transforming.
    a,b,c=transform
    determinant=(a[0]*(b[1]*c[2]-b[2]*c[1])-a[1]*(b[0]*c[2]-b[2]*c[0])+a[2]*(b[0]*c[1]-b[1]*c[0]))
    if determinant<0:
        faces=[list(reversed(face)) for face in faces]
        uvs=[uv for offset in range(0,len(uvs),4) for uv in reversed(uvs[offset:offset+4])]
    return physical,faces,uvs


def maya_surface(model,key,label,material,vertices,faces,uvs,origin):
    node=cmds.createNode("transform",name=key)
    selection=om.MSelectionList()
    selection.add(node)
    handle=om.MFnMesh()
    points=[om.MPoint(*(value-center for value,center in zip(vertex,origin))) for vertex in vertices]
    corners=[pos for face in faces for pos in face]
    sizes=[len(face) for face in faces]
    handle.create(points,sizes,corners,parent=selection.getDependNode(0))
    handle.setUVs([uv[0] for uv in uvs],[uv[1] for uv in uvs])
    handle.assignUVs(sizes,list(range(len(corners))))
    cmds.polySoftEdge(node,angle=80,constructionHistory=False)
    model.add(node,key,label,material,(0,0,0))


def run():
    manifest_file=ASSETS.parent/"asset_manifest.json"
    manifest=json.loads(manifest_file.read_text(encoding="utf8"))
    for room,(source,bitstream,stem,author,parts) in REFS.items():
        request=Request(f"https://ecommons.cornell.edu/server/api/core/bitstreams/{bitstream}/content",
                        headers={"User-Agent":"Mozilla/5.0"})
        with urlopen(request,timeout=18) as response:
            data=response.read(8*1024*1024+1)
        if len(data)>8*1024*1024:
            raise ValueError("Selected Cornell archive exceeds the resource limit")
        with ZipFile(BytesIO(data)) as arc:
            meshes=[]
            for base,identifier,label,material in parts:
                matches=[name for name in arc.namelist() if name.rsplit("/",1)[-1]==base]
                if len(matches)!=1 or arc.getinfo(matches[0]).file_size>512*1024:
                    raise ValueError(base)
                volume=arc.read(matches[0])
                meshes.append((identifier,label,material,*surface(*decode(volume))))
        envelope=[point for _,_,_,points,_,_ in meshes for point in points]
        origin=[(min(p[i] for p in envelope)+max(p[i] for p in envelope))/2 for i in range(3)]
        model=Model()
        for key,label,material,vertices,faces,uvs in meshes:
            maya_surface(model,key,label,material,vertices,faces,uvs,origin)
        model.export(stem)
        metadata={"id":"organs","label":"内脏 · 局部脑图谱","file":f"/assets/{stem}.glb",
                  "source":source,
                  "author":author,"license":"CC0 1.0","scope":"仅为原 MRI 分区掩膜生成的局部解剖表面，非完整内脏层，待专业审校",
                  "reviewed":False,"source_sha256":hashlib.sha256(data).hexdigest(),
                  "maya_source":f"sources/{stem}.ma","parts":[{"node":key,"label":label} for _,key,label,_ in parts]}
        manifest["anatomy"][room]=[metadata if layer["id"]=="organs" else layer for layer in manifest["anatomy"][room]]
        with manifest_file.open("r+",encoding="utf8") as f:
            json.dump(manifest,f,ensure_ascii=False,indent=2);f.write("\n");f.truncate()
        print(room,[len(points) for _,_,_,points,_,_ in meshes],flush=True)


try:
    run()
finally:
    maya.standalone.uninitialize()
