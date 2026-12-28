"""Synchronize editable fixture geometry through stable Maya transform names."""
from collections import Counter
from copy import deepcopy
import json
import math
import struct


DISPLAY_PLINTH = "pharmacy_teaching_fixture84"


FIXTURES = {
    "药品展示柜": ("pharmacy", ("玻璃分类储药柜",), (-202, 0, 1140)),
    "药品冷藏柜": ("pharmacy", ("药品冷藏柜", "冷藏教学温度屏"), (216, 0, 1136)),
    "化验室试管架": ("lab", ("试管架", "样品试管"), (365, 83, 739)),
    "中药百子柜": ("tcm", ("中药百子柜", "百子柜", "抽屉教学标签", "抽屉拉手"), (1578, 0, -741)),
    "手术器械托盘车": ("surgery", ("无菌器械托盘车",), (2158, 0, -748)),
}


def read_shape(cmds, om, shape):
    selection = om.MSelectionList()
    selection.add(shape)
    return om.MFnMesh(selection.getDagPath(0))


def parts(cmds, shapes, prefixes):
    result = {}
    for shape in shapes:
        if cmds.getAttr(shape+".intermediateObject") or not cmds.attributeQuery("hospitalData",node=shape,exists=True):
            continue
        tags = json.loads(cmds.getAttr(shape+".hospitalData"))
        label=tags.get("displayName","")
        if not label.startswith(prefixes):
            continue
        transform = cmds.listRelatives(shape,parent=True,fullPath=True)[0]
        short = transform.rsplit("|",1)[-1].rsplit(":",1)[-1]
        if short in result:
            raise ValueError("设施部件名称重复 "+short)
        result[short] = (shape, transform, tags["displayName"])
    return result


def round_display_plinth(cmds, om, shape):
    """Increase the three-segment edge radius while retaining the original box."""
    mesh = read_shape(cmds, om, shape)
    points = mesh.getPoints(om.MSpace.kObject)
    bounds = [(min(point[axis] for point in points), max(point[axis] for point in points))
              for axis in range(3)]
    if tuple(round(hi-lo, 2) for lo, hi in bounds) != (122, 9, 42) or mesh.numVertices != 72:
        raise ValueError("展示柜底座尺寸或倒角拓扑有变 " + shape)
    clearances = [min(point[axis]-lo, hi-point[axis])
                  for point in points for axis, (lo, hi) in enumerate(bounds)]
    old_radius = max(clearances)
    new_radius = 1.35
    if abs(old_radius-new_radius) < .001:
        return {"changedVertices":0,"radiusCm":new_radius}
    if abs(old_radius-.65) > .001:
        raise ValueError(("底座原有倒角范围异常",shape,old_radius))
    changed = 0
    for index, point in enumerate(points):
        original = om.MPoint(point)
        for axis, (lo, hi) in enumerate(bounds):
            radius = lo if point[axis] < (lo+hi)/2 else hi
            point[axis] = radius+(point[axis]-radius)*new_radius/old_radius
        points[index] = point
        changed += (point-original).length() > .002
    mesh.setPoints(points,om.MSpace.kObject)
    return {"radiusBeforeCm":round(old_radius,3),"radiusCm":new_radius,"changedVertices":changed}


def mesh_snapshot(cmds, om, shape):
    mesh = read_shape(cmds,om,shape)
    selector = om.MSelectionList()
    selector.add(shape)
    dag = selector.getDagPath(0)
    groups, slots = mesh.getConnectedShaders(dag.instanceNumber())
    points = [tuple(point)[:3] for point in mesh.getPoints(om.MSpace.kWorld)]
    return {"shape":shape, "points":points, "topology":tuple(list(row) for row in mesh.getVertices()),
            "uvAssignment":tuple(list(row) for row in mesh.getAssignedUVs()),
            "uv":tuple(list(row) for row in mesh.getUVs()),
            "slots":[groups[index].apiTypeStr for index in slots if index >= 0],
            "finish":cmds.getAttr(shape+".hospitalFinish")}


def assert_same_mesh_contract(before,after):
    for key in ("shape","topology","uvAssignment","uv","slots","finish"):
        if before[key] != after[key]:
            raise ValueError((after["shape"],key,"模型装配数据有变"))
    for axis in range(3):
        left = [point[axis] for point in before["points"]]
        right = [point[axis] for point in after["points"]]
        if max(abs(min(left)-min(right)),abs(max(left)-max(right))) > .002:
            raise ValueError((after["shape"],axis,"底座包围盒有变"))


def read_glb(path):
    data = path.read_bytes()
    magic, version, total, length, json_kind = struct.unpack_from("<4sIII4s",data)
    end = 20+length
    if (magic,version,total,json_kind) != (b"glTF",2,len(data),b"JSON"):
        raise ValueError(("GLB 文件头异常",path))
    binary_length, binary_kind = struct.unpack_from("<I4s",data,end)
    if binary_kind != b"BIN\x00" or end+8+binary_length != len(data):
        raise ValueError(("GLB 二进制块异常",path))
    return json.loads(data[20:end]), data[end+8:]


def accessor_bytes(doc, data, index):
    accessor = doc["accessors"][index]
    view = doc["bufferViews"][accessor["bufferView"]]
    if view.get("byteStride") or accessor.get("byteOffset"):
        raise ValueError(("GLB 几何缓冲区采用交错布局",index))
    offset = view.get("byteOffset",0)
    return data[offset:offset+view["byteLength"]]


def patch_fixture_glb(cmds,om,writer,original,target,shapes):
    """Replace the selected mesh streams and preserve all other runtime data."""
    if not shapes:
        raise ValueError("未指定待同步的设施网格")
    doc, binary = read_glb(original)
    base = deepcopy(doc)
    scratch = target.with_suffix(".geometry.glb")
    specs = {}
    for shape in shapes.values():
        key = cmds.getAttr(shape+".hospitalFinish")
        specs[key] = {"name":key,"linear":[1,1,1],"metal":0,"rough":1}
    writer.export_glb(cmds,om,list(shapes.values()),scratch,specs)
    updated, updated_data = read_glb(scratch)
    geometry = bytearray(binary)
    patched = {}
    for key in shapes:
        old_nodes = [node for node in doc["nodes"] if node.get("name")==key and "mesh" in node]
        new_nodes = [node for node in updated["nodes"] if node.get("name")==key and "mesh" in node]
        if len(old_nodes)!=1 or len(new_nodes)!=1:
            raise ValueError((key,"GLB 网格重名或缺失",len(old_nodes),len(new_nodes)))
        old_node, new_node = old_nodes[0], new_nodes[0]
        old_mesh = doc["meshes"][old_node["mesh"]]
        if sum(node.get("mesh")==old_node["mesh"] for node in doc["nodes"])!=1:
            raise ValueError((key,"GLB 网格被多个实例共享"))
        old_primitive, = old_mesh["primitives"]
        new_primitive, = updated["meshes"][new_node["mesh"]]["primitives"]
        if old_primitive["attributes"].keys()!=new_primitive["attributes"].keys():
            raise ValueError((key,"GLB 需要保持顶点属性"))
        old_refs = {**old_primitive["attributes"],"indices":old_primitive["indices"]}
        fresh_refs = {**new_primitive["attributes"],"indices":new_primitive["indices"]}
        old_position = doc["accessors"][old_refs["POSITION"]]
        new_position = updated["accessors"][fresh_refs["POSITION"]]
        if any(abs(a-b)>.00002 for name in ("min","max")
               for a,b in zip(old_position[name],new_position[name])):
            raise ValueError((key,"GLB 底座包围盒有变"))
        if (doc["materials"][old_primitive["material"]]["name"]!=
                updated["materials"][new_primitive["material"]]["name"]):
            raise ValueError((key,"GLB 材质名有变"))
        old_uv = Counter(struct.iter_unpack("<2f",accessor_bytes(doc,binary,old_refs["TEXCOORD_0"])))
        new_uv = Counter(struct.iter_unpack("<2f",accessor_bytes(updated,updated_data,fresh_refs["TEXCOORD_0"])))
        if set(old_uv)!=set(new_uv):
            raise ValueError((key,"GLB UV 坐标有变"))
        for semantic, index in old_refs.items():
            src_index = fresh_refs[semantic]
            accessor = deepcopy(updated["accessors"][src_index])
            src_view = updated["bufferViews"][accessor["bufferView"]]
            content = accessor_bytes(updated,updated_data,src_index)
            old_accessor = doc["accessors"][index]
            if semantic == "indices" and old_accessor["count"] != accessor["count"]:
                raise ValueError((key,"GLB 三角形个数有变"))
            old_view_index = old_accessor["bufferView"]
            old_view = doc["bufferViews"][old_view_index]
            if sum(row["bufferView"]==old_view_index for row in doc["accessors"])!=1:
                raise ValueError((key,"GLB 缓冲区与其他网格共享",semantic))
            offset = old_view.get("byteOffset",0)
            if len(content)==old_view["byteLength"]:
                geometry[offset:offset+len(content)] = content
                view = deepcopy(old_view)
            else:
                # Retain every unrelated buffer offset even if the vertex split count changes.
                geometry.extend(b"\0"*((-len(geometry))%4))
                view = {**src_view,"byteOffset":len(geometry)}
                geometry.extend(content)
            accessor["bufferView"] = old_view_index
            doc["bufferViews"][old_view_index] = view
            doc["accessors"][index] = accessor
        if accessor_bytes(base,binary,old_refs["POSITION"]) == accessor_bytes(doc,geometry,old_refs["POSITION"]):
            raise ValueError((key,"GLB 顶点未更新"))
        patched[key] = {"indexCount":doc["accessors"][old_refs["indices"]]["count"],
                        "positions":new_position["count"],"minM":new_position["min"],"maxM":new_position["max"]}
    assert all(base[key]==doc[key] for key in base if key not in {"bufferViews","accessors","buffers"})
    doc["buffers"][0]["byteLength"] = len(geometry)
    chunk = json.dumps(doc,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    chunk += b" "*((-len(chunk))%4)
    geometry.extend(b"\0"*((-len(geometry))%4))
    target.write_bytes(struct.pack("<4sIII4s",b"glTF",2,28+len(chunk)+len(geometry),len(chunk),b"JSON")
                       +chunk+struct.pack("<I4s",len(geometry),b"BIN\x00")+geometry)
    saved_doc, saved_binary = read_glb(target)
    if saved_doc!=doc or saved_binary!=geometry:
        raise ValueError(("GLB 写入回读不符",target))
    return {"glbMeshes":len(doc["meshes"]),"glbAnimations":len(doc.get("animations",[])),
            "glbFixtures":patched,"otherGlbMetadataPreserved":True}


def validate_exchanges(cmds,om,exchange,ma,fbx,expected,expected_meshes):
    cmds.file(ma.as_posix(),open=True,force=True,executeScriptNodes=False)
    cmds.currentTime(1)
    for shape in expected.values():
        actual = mesh_snapshot(cmds,om,shape["shape"])
        assert_same_mesh_contract(shape,actual)
        if max(math.dist(a,b) for a,b in zip(shape["points"],actual["points"]))>.002:
            raise ValueError((ma,"Maya 回读后顶点有变",shape["shape"]))
    cmds.file(new=True,force=True)
    cmds.file(fbx.as_posix(),i=True,type="FBX",executeScriptNodes=False)
    cmds.currentTime(1)
    recovered = exchange.restore_chinese_labels(cmds)
    meshes = cmds.ls(type="mesh",long=True,noIntermediate=True)
    if len(meshes)!=expected_meshes:
        raise ValueError((fbx,"FBX 回读网格数异常",len(meshes),expected_meshes))
    report = {}
    for key, item in expected.items():
        parents = cmds.ls(key,type="transform",long=True)
        shapes = [shape for parent in parents
                  for shape in (cmds.listRelatives(parent,shapes=True,fullPath=True,noIntermediate=True) or [])]
        if len(shapes)!=1:
            raise ValueError((fbx,key,"FBX 底座网格数量异常",shapes))
        mesh = read_shape(cmds,om,shapes[0])
        actual_points = [tuple(point)[:3] for point in mesh.getPoints(om.MSpace.kWorld)]
        expected_points = item["points"]
        delta = max(max(min(math.dist(a,b) for b in right) for a in left)
                    for left,right in ((actual_points,expected_points),(expected_points,actual_points)))
        faces = len(item["topology"][0])
        if delta>.003 or mesh.numPolygons!=faces or not mesh.numUVs or not mesh.numNormals:
            raise ValueError((fbx,key,delta,mesh.numPolygons,faces,mesh.numUVs,mesh.numNormals))
        fbx_uv = set(zip(*[list(row) for row in mesh.getUVs()]))
        maya_uv = set(zip(*item["uv"]))
        uv_delta = max(max(min(math.dist(a,b) for b in right) for a in left)
                       for left,right in ((fbx_uv,maya_uv),(maya_uv,fbx_uv)))
        if uv_delta > .00003:
            raise ValueError((fbx,key,"底座 UV 坐标有变",uv_delta))
        groups, slots = mesh.getConnectedShaders(0)
        names = [om.MFnDependencyNode(group).name() for group in groups]
        if not names or not all(index>=0 for index in slots):
            raise ValueError((fbx,key,"底座材质未正确分配"))
        report[key] = {"fbxDAG":shapes[0],"positionDeltaCm":delta,"faceCount":faces,
                       "uvCount":int(cmds.polyEvaluate(shapes[0],uvcoord=True)),"uvMaxDelta":uv_delta,
                       "normalCount":len(mesh.getNormals()),
                       "materials":names}
    return {"mayaReopened":True, "mayaMeshes":expected_meshes,"fbxMeshes":len(meshes),
            "fbxChineseLabelsRecovered":recovered,"fbxFixtures":report}


def transplant(cmds, om, folder, bindings, scope, metadata, *, bind=False, verify=False,
               staged_library=None, updated_meshes=None):
    """Use the original placements, material slots, UVs, collider IDs and runtime tags."""
    changes = {}
    colliders = {record["id"]:record for record in metadata.get("colliders",())}
    for asset, (section, prefixes, anchor) in FIXTURES.items():
        if section not in scope:
            continue
        selected = staged_library if staged_library and (staged_library/(asset+".ma")).is_file() else folder
        path = (selected/(asset+".ma")).resolve(strict=True)
        if not path.is_relative_to(selected.resolve()):
            raise ValueError("设施母件路径超出目录")
        ns = "fixtureSync_" + section
        if cmds.namespace(exists=ns):
            raise ValueError("装配命名空间被占用 "+ns)
        original = parts(cmds, cmds.ls(type="mesh", long=True), prefixes)
        geometry = {}
        try:
            cmds.file(path.as_posix(), i=True,type="mayaAscii",namespace=ns,executeScriptNodes=False)
            master = parts(cmds, cmds.ls(ns+":*",type="mesh",long=True), prefixes)
            if not master:
                raise ValueError("母件缺少可同步几何 "+asset)
            if bind:
                mapping = {}
                for name,(shape,transform,label) in master.items():
                    if not label.startswith(prefixes):
                        raise ValueError((asset,name,label))
                    pos = cmds.xform(transform,q=True,ws=True,t=True)
                    expected = [v+a for v,a in zip(pos,anchor)]
                    candidates = []
                    for target,(_,node,other_label) in original.items():
                        if label != other_label or not target.startswith(section+"_"):
                            continue
                        actual = cmds.xform(node,q=True,ws=True,t=True)
                        if max(abs(a-b) for a,b in zip(expected,actual)) < .03:
                            candidates.append(target)
                    if len(candidates)!=1 or candidates[0] in mapping.values():
                        raise ValueError((asset,name,candidates))
                    mapping[name] = candidates[0]
                bindings[asset] = mapping
            mapping = bindings[asset]
            if set(master) != set(mapping):
                raise ValueError("母件部件名称有变，需要重新核对绑定 "+asset)
            for name,(shape,_,label) in master.items():
                target = original.get(mapping[name])
                if not target or target[2]!=label:
                    raise ValueError((asset,name,mapping[name],"目标部件不存在或已改名"))
                dest, transform,_ = target
                mesh = read_shape(cmds, om, shape)
                base = read_shape(cmds, om, dest)
                topology = tuple(list(values) for values in mesh.getVertices())
                uv_assignment = tuple(list(values) for values in mesh.getAssignedUVs())
                if (topology!=tuple(list(values) for values in base.getVertices()) or
                        uv_assignment!=tuple(list(values) for values in base.getAssignedUVs())):
                    raise ValueError("母件拓扑或 UV 分配已变，需要重新绑定 "+name)
                if any(list(a)!=list(b) for a,b in zip(mesh.getUVs(),base.getUVs())):
                    raise ValueError("母件 UV 坐标已变，需要专项 UV 更新 "+name)
                if cmds.getAttr(shape+".hospitalFinish")!=cmds.getAttr(dest+".hospitalFinish"):
                    raise ValueError("母件材质槽已变，需要专项材质更新 "+name)
                world = mesh.getPoints(om.MSpace.kWorld)
                before = base.getPoints(om.MSpace.kWorld)
                if verify and not geometry:
                    representative = world[0]
                    representative.x += .25
                    world[0] = representative
                updated = om.MPointArray([om.MPoint(point.x+anchor[0],point.y+anchor[1],point.z+anchor[2])
                                          for point in world])
                if any((a-b).length()>.002 for a,b in zip(before,updated)):
                    geometry[dest]=(base,updated,transform)
        finally:
            if cmds.namespace(exists=ns):
                cmds.namespace(removeNamespace=ns,deleteNamespaceContent=True)
        for dest,(base,points,transform) in geometry.items():
            base.setPoints(points,om.MSpace.kWorld)
            after=base.getPoints(om.MSpace.kWorld)
            if any((a-b).length()>.002 for a,b in zip(after,points)):
                raise ValueError("设施顶点回读不一致 "+dest)
            short=transform.rsplit("|",1)[-1]
            if updated_meshes is not None:
                updated_meshes[short]=dest
            if short in colliders:
                bounds=[v/100 for v in cmds.exactWorldBoundingBox(dest)]
                if max(abs(a-b) for a,b in zip(bounds,colliders[short]["bounds"]))>.00002:
                    colliders[short]["bounds"]=bounds
        changes[asset]={"bound":len(bindings[asset]),"updated":len(geometry)}
    return changes
