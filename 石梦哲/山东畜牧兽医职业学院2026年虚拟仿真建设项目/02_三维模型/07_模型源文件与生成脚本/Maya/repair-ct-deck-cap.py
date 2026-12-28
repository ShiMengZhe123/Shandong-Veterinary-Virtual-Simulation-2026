"""Synchronize a CT trim clearance correction to the existing Maya and runtime assets."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import sys

import maya.standalone


def safe(path):
    assert path.resolve().is_relative_to(ROOT), path
    for candidate in [path, *path.parents]:
        if candidate.is_relative_to(ROOT) and candidate.exists():
            assert not candidate.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT, path
    return path


def sha(path):
    with path.open("rb") as source:
        value = hashlib.sha256()
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
        return value.hexdigest()


def patch_glb(original, target):
    contents = original.read_bytes()
    magic, version, total, json_size, fmt = struct.unpack_from("<4sIII4s", contents)
    assert (magic, version, total, fmt) == (b"glTF", 2, len(contents), b"JSON")
    split = 20 + json_size
    tree = json.loads(contents[20:split])
    caps = [node for node in tree["nodes"] if node.get("name") == "detail_deck_endcap"
            and node.get("matrix") and abs(node["matrix"][13] - 1.012) < .000001]
    assert len(caps) == 1, original
    cap = caps[0]
    minimum = tree["accessors"][tree["meshes"][cap["mesh"]]["primitives"][0]["attributes"]["POSITION"]]["min"][1]
    cap["matrix"][13] += RAISE_CM / 100
    assert cap["matrix"][13] + minimum > .99
    metadata = json.dumps(tree, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    metadata += b" " * ((-len(metadata)) % 4)
    binary = contents[split:]
    target.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 20 + len(metadata) + len(binary),
                                   len(metadata), b"JSON") + metadata + binary)
    return {"capMatrixY": cap["matrix"][13], "capBottomM": cap["matrix"][13] + minimum,
            "glbBinaryPreserved": target.read_bytes().endswith(binary)}


def patch_native(original, target):
    source = original.read_bytes()
    pattern = (rb'(createNode transform -n "(?:imaging_A31_1:)?detail_deck_endcap"[^\r\n]*\r?\n'
               rb'[^\r\n]*\r?\n\s*setAttr "\.t" -type "double3" 0 )101\.2( 183\.9 ;)')
    edited, count = re.subn(pattern, rb'\g<1>101.7\g<2>', source)
    assert count == 1 and len(edited) == len(source), original
    target.write_bytes(edited)


def patch_exchange(original, target):
    data = original.read_bytes()
    # Existing binary FBX fixtures use version 7700 and a 64-bit node header.
    assert data.startswith(b"Kaydara FBX Binary  ") and struct.unpack_from("<I", data, 23)[0] == 7700
    header = "<QQQB"
    size = struct.calcsize(header)

    def entries(start, limit):
        while start + size <= limit:
            end, _, property_length, name_length = struct.unpack_from(header, data, start)
            if not end:
                return
            name_start = start + size
            properties = name_start + name_length
            yield data[name_start:properties], properties, properties + property_length, end
            start = end

    def string(value):
        return b"S" + struct.pack("<I", len(value)) + value

    _, _, objects_start, objects_end = next(row for row in entries(27, len(data)) if row[0] == b"Objects")
    asset = b"detail_deck_endcap\x00\x01Model"
    names = (string(asset), string(b"imaging_A31_1:" + asset))
    models = [(child, end) for name, props, child, end in entries(objects_start, objects_end)
              if name == b"Model" and any(value in data[props:child] for value in names)]
    assert len(models) == 1, original
    child, end = models[0]
    fields = b"".join(string(label) for label in (b"Lcl Translation", b"Lcl Translation", b"", b"A"))
    coords = fields + b"D" + struct.pack("<d", 0) + b"D" + struct.pack("<d", 101.2)
    offset = data.find(coords, child, end)
    assert offset > 0 and data.find(coords, offset+1, end) == -1, original
    offset += len(coords) - 8
    target.write_bytes(data[:offset] + struct.pack("<d", 101.7) + data[offset+8:])


def stage_scene(cmds, source, archive_glb, stage):
    relative = source.relative_to(ROOT)
    baseline = RECOVERY / relative
    cmds.file(baseline.as_posix(), open=True, force=True, executeScriptNodes=False)
    caps = [node for node in cmds.ls(type="transform", long=True)
            if node.endswith(("|detail_deck_endcap", ":detail_deck_endcap"))]
    caps = [node for node in caps if abs(cmds.getAttr(node + ".translateY") - 101.2) < .001
            and ("A31" in node or source.stem == "A31")]
    assert len(caps) == 1, (source, caps)
    cap, = caps
    before = cmds.exactWorldBoundingBox(cap)
    source_count = len(cmds.ls(type="mesh", noIntermediate=True))
    cmds.setAttr(cap + ".translateY", cmds.getAttr(cap + ".translateY") + RAISE_CM)
    after = cmds.exactWorldBoundingBox(cap)
    assert abs(after[1] - before[1] - RAISE_CM) < .001
    native = stage / source.name
    patch_native(baseline, native)
    cmds.file(native.as_posix(), open=True, force=True, executeScriptNodes=False)
    assert max(abs(x - y) for x, y in zip(cmds.exactWorldBoundingBox(cap), after)) < .001
    assert len(cmds.ls(type="mesh", noIntermediate=True)) == source_count
    fbx = stage / (source.stem + ".fbx")
    patch_exchange(baseline.with_suffix(".fbx"), fbx)
    runtime = stage / archive_glb.name
    glb_details = patch_glb(RECOVERY / archive_glb.relative_to(ROOT), runtime)
    cmds.file(new=True, force=True)
    cmds.currentUnit(linear="cm")
    cmds.file(fbx.as_posix(), i=True, type="FBX", executeScriptNodes=False)
    meshes = cmds.ls(type="mesh", noIntermediate=True, long=True)
    assert len(meshes) == source_count, (source, source_count, len(meshes))
    recovered = []
    for node in cmds.ls(type="transform", long=True):
        if node.endswith("detail_deck_endcap"):
            a = cmds.exactWorldBoundingBox(node)
            if max(abs(x - y) for x, y in zip(a, after)) < .02:
                recovered.append(node)
    assert recovered, (source, after)
    return {source: native, source.with_suffix(".fbx"): fbx, archive_glb: runtime}, {
        "native": relative.as_posix(), "ctCap": cap, "beforeBoundsCm": before,
        "afterBoundsCm": after, "fbxReimportMeshes": len(meshes), "matchedFbxCap": recovered[0],
        "fbxUvMeshes": sum(bool(cmds.polyEvaluate(mesh, uvcoord=True)) for mesh in meshes),
        "remainingMaBytesPreserved": True, "remainingFbxBytesPreserved": True,
        **glb_details,
    }


ROOT = Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
WORK = safe(ROOT / "07_测试验收/.work/phase-current-review/workbench-ct-cap")
RECOVERY = safe(ROOT / "07_测试验收/归档回滚/医院工作台运动层级整改前")
PROOF = safe(ROOT / "07_测试验收/本轮证据/综合实景复核/三个采购包第六批/form-hospital-motion")
MODEL = ROOT / "02_三维模型"
SOURCE = MODEL / "03_医疗设备/Maya整改/A31.ma"
IMAGING = MODEL / "02_十一科室场景/Maya整改/Imaging-Assembled.ma"
HOSPITAL = MODEL / "01_医院建筑与公共空间/Maya整改/Hospital-Assembled.ma"
GLB = ROOT / "01_软件系统/宠物医院漫游虚拟仿真/web/assets/maya/A31.glb"
RAISE_CM = .5


def run():
    from maya import cmds

    WORK.mkdir(exist_ok=True)
    cmds.loadPlugin("fbxmaya", quiet=True)
    staged = {}
    report = {"maya": cmds.about(version=True), "raiseMm": RAISE_CM * 10, "scenes": [], "files": {}}
    destinations = ((SOURCE, GLB), (IMAGING, IMAGING.with_suffix(".glb")),
                    (HOSPITAL, HOSPITAL.with_suffix(".glb")))
    for source, glb in destinations:
        for path in (source, source.with_suffix(".fbx"), glb):
            saved = safe(RECOVERY / path.relative_to(ROOT))
            saved.parent.mkdir(parents=True, exist_ok=True)
            if not saved.exists():
                shutil.copy2(safe(path), saved)
        source_updates, measurements = stage_scene(cmds, safe(source), safe(glb), WORK)
        report["scenes"].append(measurements)
        staged.update(source_updates)
    for path, source in staged.items():
        relative = path.relative_to(ROOT)
        report["files"][relative.as_posix()] = {"before": sha(RECOVERY / relative), "after": sha(source)}
    if sys.argv[1:] == ["--publish"]:
        replaced = []
        try:
            for path, source in staged.items():
                temp = safe(path.with_name(path.name + ".ct-clearance-stage"))
                shutil.copy2(source, temp)
                temp.replace(path)
                replaced.append(path)
            assert all(sha(path) == report["files"][path.relative_to(ROOT).as_posix()]["after"] for path in staged)
        except BaseException:
            for path in replaced:
                shutil.copy2(RECOVERY / path.relative_to(ROOT), path)
            raise
    report["published"] = sys.argv[1:] == ["--publish"]
    output = PROOF / "workbench-sweep-ct-source-synchronization.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    maya.standalone.initialize()
    try:
        run()
    finally:
        maya.standalone.uninitialize()
