"""Update assembly exchange anchors without altering GLB geometry or skins."""
from pathlib import Path
import json
import shutil
import struct

ROOT=Path(__file__).resolve().parents[3]
WORK=ROOT/"07_测试验收/.work/phase-current-review"
WEB=ROOT/"01_软件系统/宠物医院漫游虚拟仿真/web"
ROOMS=ROOT/"02_三维模型/02_十一科室场景/Maya整改"
ARCH=ROOT/"02_三维模型/01_医院建筑与公共空间/Maya整改"
ROWS=json.loads((WEB/"asset_manifest.json").read_bytes())["scene_characters"]

def publish(path, rows):
    path=path.resolve(strict=True)
    if not path.is_relative_to(ROOT):
        raise ValueError(path)
    raw=path.read_bytes()
    n,=struct.unpack_from("<I",raw,12)
    doc=json.loads(raw[20:20+n])
    data=raw[20+n:]
    doc.setdefault("extras",{})["characterInstances"]=[
        {"id":r["id"],"room":r["room"],"anchor":r["position"],"yawRadians":r["yaw"],
         "asset":r["asset"],"heightMeters":r["height"],"riggedGLB":r["file"],
         "supportSurface":r.get("support_surface","floor")} for r in rows]
    block=json.dumps(doc,ensure_ascii=False,separators=(",",":")).encode()
    block+=b" "*((-len(block))%4)
    output=raw[:8]+struct.pack("<II",20+len(block)+len(data),len(block))+b"JSON"+block+data
    if output==raw:return
    backup=WORK/"spatial-glb-backup"/path.relative_to(ROOT)
    assert backup.resolve().is_relative_to(ROOT)
    backup.parent.mkdir(parents=True,exist_ok=True)
    if not backup.exists():shutil.copy2(path,backup)
    temp=path.with_suffix(".glb.pending")
    temp.write_bytes(output)
    assert temp.read_bytes()[20+len(block):]==data
    temp.replace(path)

if __name__=="__main__":
    publish(ARCH/"Hospital-Assembled.glb",ROWS)
    for room in sorted({r["room"] for r in ROWS}):
        rows=[r for r in ROWS if r["room"]==room]
        publish(ROOMS/(room+"-Assembled.glb"),rows)
        if room in {"canine","lab","pharmacy","exotic","grooming"}:
            publish(ROOMS/(room+".glb"),rows)

