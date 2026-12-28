"""Convert Maya static polygon meshes into actual glTF binary exchange data."""
from array import array
from collections import defaultdict
import json
import math
from pathlib import Path
import struct

def export_glb(cmds, om, meshes, path, material_specs, metadata=None, keep_mesh_hierarchy=False):
    binary=bytearray()
    accessors=[]
    views=[]
    nodes=[]
    output_meshes=[]
    materials=[]
    materials_by_name={}
    images=[]
    textures=[]
    images_by_path={}
    indexed={cmds.listRelatives(obj,parent=True,fullPath=True)[0]:i for i,obj in enumerate(meshes)}
    parents={}

    def chunk(content,target=None):
        while len(binary)%4:binary.append(0)
        index=len(views)
        views.append({"buffer":0,"byteOffset":len(binary),"byteLength":len(content)})
        if target:views[-1]["target"]=target
        binary.extend(content)
        return index

    def accessor(values,kind,arity,target,need_bounds=False):
        is_index=target==34963
        short=is_index and max(values)<65536
        data=array("H" if short else "I" if is_index else "f",values)
        output={"bufferView":chunk(data.tobytes(),target),"componentType":5123 if short else 5125 if is_index else 5126,
                "count":len(data)//arity,"type":kind}
        if need_bounds:
            output["min"]=[min(data[k::arity]) for k in range(arity)]
            output["max"]=[max(data[k::arity]) for k in range(arity)]
        accessors.append(output)
        return len(accessors)-1

    def texture(file):
        key=str(file)
        if key not in images_by_path:
            images_by_path[key]=len(textures)
            images.append({"name":file.stem,"mimeType":"image/jpeg" if file.suffix.lower() in (".jpg",".jpeg") else "image/png","bufferView":chunk(file.read_bytes())})
            textures.append({"sampler":0,"source":len(images)-1})
        return {"index":images_by_path[key]}

    def finish(key):
        if key not in materials_by_name:
            spec=material_specs[key]
            name=spec["name"]
            pbr={"baseColorFactor":[*spec["linear"],spec.get("alpha",1)],"metallicFactor":spec["metal"],"roughnessFactor":spec["rough"]}
            doc={"name":name,"pbrMetallicRoughness":pbr}
            if spec.get("base_map"):pbr["baseColorTexture"]=texture(spec["base_map"])
            if spec.get("normal_map"):doc["normalTexture"]={**texture(spec["normal_map"]),"scale":.38}
            if spec.get("ao_map"):doc["occlusionTexture"]={**texture(spec["ao_map"]),"strength":spec.get("ao_strength",.62)}
            if spec.get("rough_map"):pbr["metallicRoughnessTexture"]=texture(spec["rough_map"])
            if spec.get("emission"):doc["emissiveFactor"]=spec["emission"]
            if spec.get("alpha",1)<1:doc.update(alphaMode="BLEND",doubleSided=True)
            materials_by_name[key]=len(materials)
            materials.append(doc)
        return materials_by_name[key]

    for obj in meshes:
        selected=om.MSelectionList();selected.add(obj)
        dag=selected.getDagPath(0)
        geo=om.MFnMesh(dag)
        selected_group, assignments=geo.getConnectedShaders(dag.instanceNumber())
        key=cmds.getAttr(obj+".hospitalFinish")
        if not selected_group or any(index<0 for index in assignments):
            raise ValueError(f"No material assigned: {obj}")
        extras=json.loads(cmds.getAttr(obj+".hospitalData"))
        positions=[]
        normals=[]
        uv=[]
        vertices={}
        indices=[]
        uv_valid=bool(geo.numUVs)
        points=geo.getPoints(om.MSpace.kObject)
        polygon=om.MItMeshPolygon(dag)
        while not polygon.isDone():
            face=polygon.index()
            by_id={v:j for j,v in enumerate(polygon.getVertices())}
            _, corners=polygon.getTriangles(om.MSpace.kObject)
            for v in corners:
                j=by_id[v]
                p=points[v]
                n=geo.getFaceVertexNormal(face,v,om.MSpace.kObject)
                u,t=polygon.getUV(j) if uv_valid else (p.x*.01,p.z*.01)
                data=tuple(round(f,8) for f in (p.x*.01,p.y*.01,p.z*.01,n.x,n.y,n.z,u,1-t))
                index=vertices.get(data)
                if index is None:
                    index=len(vertices)
                    vertices[data]=index
                    positions.extend(data[:3]);normals.extend(data[3:6]);uv.extend(data[6:])
                indices.append(index)
            polygon.next()
        name=extras.pop("exportName",None) or obj.split("|")[-1].removesuffix("Shape")
        transform=cmds.listRelatives(obj,parent=True,fullPath=True)[0]
        matrix=cmds.xform(transform,q=True,ws=True,m=True)
        if keep_mesh_hierarchy:
            parent=next((key for key in indexed if transform.startswith(key+"|") and
                         not any(other!=key and other.startswith(key+"|") and transform.startswith(other+"|")
                                 for other in indexed)),None)
            if parent:
                transform_matrix=om.MMatrix(matrix)*om.MMatrix(cmds.xform(parent,q=True,ws=True,m=True)).inverse()
                matrix=list(transform_matrix)
                parents.setdefault(indexed[parent],[]).append(len(nodes))
        matrix[12:15]=[v*.01 for v in matrix[12:15]]
        data={"name":name,"matrix":matrix,"mesh":len(output_meshes)}
        if extras:data["extras"]=extras
        nodes.append(data)
        attributes={"POSITION":accessor(positions,"VEC3",3,34962,True),
                    "NORMAL":accessor(normals,"VEC3",3,34962),
                    "TEXCOORD_0":accessor(uv,"VEC2",2,34962)}
        output_meshes.append({"name":name,"primitives":[{"attributes":attributes,
            "indices":accessor(indices,"SCALAR",1,34963),"material":finish(key)}]})

    animations=[]
    leaf_nodes=defaultdict(list)
    for index,node in enumerate(nodes):
        if leaf:=node.get("extras",{}).get("doorLeaf"):
            leaf_nodes[leaf].append(index)
    for door_id,door in (metadata or {}).get("doors",{}).items():
        samplers=[];channels=[]
        time=None
        for label,leaf in door["leaves"].items():
            if not leaf_nodes[label]:continue
            children_ids=leaf_nodes[label]
            pivot=leaf["pivot"]
            for index in children_ids:
                for i,val in enumerate(pivot):nodes[index]["matrix"][12+i]-=val
            parent=len(nodes)
            nodes.append({"name":label+"_MayaMotionAxis","translation":pivot,"children":children_ids})
            parents[parent]=children_ids
            if time is None:time=accessor([0,1,2],"SCALAR",1,None,True)
            if "rotation" in leaf:
                radians=leaf["rotation"]/2
                values=[0,0,0,1,0,math.sin(radians),0,math.cos(radians),0,0,0,1]
                target="rotation";kind="VEC4";width=4
            else:
                values=[*pivot,pivot[0],pivot[1],pivot[2]+leaf["travelZ"],*pivot]
                target="translation";kind="VEC3";width=3
            # Animation time is a floating-point scalar, independent of integer mesh indices.
            if accessors[time]["componentType"]!=5126:raise ValueError("Invalid animation clock")
            samplers.append({"input":time,"output":accessor(values,kind,width,None),"interpolation":"LINEAR"})
            channels.append({"sampler":len(samplers)-1,"target":{"node":parent,"path":target}})
        if channels:animations.append({"name":"Door_"+door_id+"_Cycle","samplers":samplers,"channels":channels})
    # Optional device motion. Read the exported local pose before adding glTF TRS channels.
    for motion_kind,motion in (metadata or {}).get("deviceMotions",{}).items():
        property_name,axis,delta=motion
        channels=[];samplers=[]
        clock=None
        for index,node in enumerate(nodes):
            if node.get("extras",{}).get("motion")!=motion_kind:continue
            if (metadata or {}).get("usePartTravel"):
                extra=node["extras"]
                delta=extra.get("turn" if property_name=="rotation" else "travel"+"XYZ"[axis],motion[2])
            values=node.pop("matrix")
            translation=values[12:15]
            transform=om.MTransformationMatrix(om.MMatrix(values))
            quaternion=transform.rotation(asQuaternion=True)
            rotation=[quaternion.x,quaternion.y,quaternion.z,quaternion.w]
            scale=list(transform.scale(om.MSpace.kTransform))
            node.update(translation=translation,rotation=rotation,scale=scale)
            if clock is None:clock=accessor([0,1,2],"SCALAR",1,None,True)
            if property_name=="rotation":
                vector=[0,0,0];vector[axis]=1
                q=quaternion*om.MQuaternion(delta,om.MVector(*vector))
                track=[*rotation,q.x,q.y,q.z,q.w,*rotation]
                kind,width="VEC4",4
            else:
                base=translation if property_name=="translation" else scale
                offsets=delta if isinstance(delta,(list,tuple)) else (delta,0)
                assert len(offsets)==2
                track=base.copy()
                for offset in offsets:
                    target=base.copy()
                    target[axis]+=offset
                    track.extend(target)
                kind,width="VEC3",3
            if (metadata or {}).get("usePartTravel") and node["extras"].get("reject"):
                # Lift clear of the tray rails before travelling to the supported landing.
                x,y,z=translation
                track=[x,y,z,x,y+.14,z,x,y+.14,z+.30,x,y+.016,z+.30]
                clock=accessor([0,11/24,29/24,47/24],"SCALAR",1,None,True)
            channels.append({"sampler":len(samplers),"target":{"node":index,"path":property_name}})
            samplers.append({"input":clock,"output":accessor(track,kind,width,None),"interpolation":"LINEAR"})
        if channels:animations.append({"name":"Device_"+motion_kind,"samplers":samplers,"channels":channels})
    while len(binary)%4:binary.append(0)
    children={j for values in parents.values() for j in values}
    for i,values in parents.items():nodes[i]["children"]=values
    doc={"asset":{"version":"2.0","generator":"Maya 2025 mesh export, cm to m"},
         "scene":0,"scenes":[{"nodes":[i for i in range(len(nodes)) if i not in children]}],"nodes":nodes,"meshes":output_meshes,
         "materials":materials,"buffers":[{"byteLength":len(binary)}],"bufferViews":views,"accessors":accessors}
    if metadata:doc["extras"]=metadata
    if animations:doc["animations"]=animations
    if images:doc.update(images=images,textures=textures,samplers=[{"magFilter":9729,"minFilter":9987,"wrapS":10497,"wrapT":10497}])
    content=json.dumps(doc,ensure_ascii=False,separators=(",",":")).encode()
    content+=b" "*((-len(content))%4)
    path.write_bytes(struct.pack("<4sII",b"glTF",2,28+len(content)+len(binary))+
                     struct.pack("<I4s",len(content),b"JSON")+content+
                     struct.pack("<I4s",len(binary),b"BIN\x00")+binary)
    return {"meshCount":len(output_meshes),"triangles":sum(a["count"]//3 for a in accessors if views[a["bufferView"]].get("target")==34963),
            "materials":len(materials),"images":len(images),"animations":len(animations),"bytes":path.stat().st_size}
