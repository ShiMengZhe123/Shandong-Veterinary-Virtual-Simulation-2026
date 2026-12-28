"""Collect interchange texture parameters and save project-relative Maya file nodes."""
import hashlib
import json
import os
import re
from pathlib import Path
import struct
import maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds,mel

root=Path(os.environ["HOSPITAL_PROJECT_ROOT"]).resolve()
project=root/"02_三维模型"
e=Path(os.environ["HOSPITAL_MAYA_EVIDENCE"]).resolve()
workspace=project/"workspace.mel"
if not workspace.exists():
    workspace.write_text('workspace -fr "sourceImages" "05_材质与纹理/Maya整改";\n',encoding="utf8")
cmds.workspace(project.as_posix(),openWorkspace=True)
cmds.loadPlugin("fbxmaya",quiet=True)
texture_dir=project/"05_材质与纹理/Maya整改"
texture_hash={hashlib.sha256(p.read_bytes()).hexdigest():p.relative_to(project).as_posix()
    for p in texture_dir.iterdir() if p.is_file()}
rows=[]
for name,filename in [("建筑","Maya建筑资产验证.json"),("设备","Maya设备资产验证.json"),
    ("装配","Maya整院科室装配.json"),("构件","Maya独立建筑家具模块.json")]:
    for id,item in json.loads((e/filename).read_bytes()).items():
        ma=root/(item.get("maya") or item["source"])
        fbx=root/item["fbx"]; glb=root/item["glb"]
        data=glb.read_bytes()
        assert ma.resolve().is_relative_to(root) and fbx.resolve().is_relative_to(root) and glb.resolve().is_relative_to(root)
        with fbx.open("rb") as stream:assert stream.read(18)==b"Kaydara FBX Binary"
        title,version,size,n=struct.unpack_from("<4sIII",data)
        assert (title,version,size)==(b"glTF",2,len(data))
        desc=json.loads(data[20:20+n])
        blob=data[28+n:]
        references={}
        for i,picture in enumerate(desc.get("images",[])):
            buffer=desc["bufferViews"][picture["bufferView"]]
            offset=buffer.get("byteOffset",0)
            binary=blob[offset:offset+buffer["byteLength"]]
            digest=hashlib.sha256(binary).hexdigest()
            relative=texture_hash.get(digest)
            if relative is None:
                extension=".png" if picture["mimeType"]=="image/png" else ".jpg"
                texture=texture_dir/(digest[:18]+extension)
                if not texture.exists():texture.write_bytes(binary)
                relative=texture.relative_to(project).as_posix()
                texture_hash[digest]=relative
            references[i]=relative
        def path_for(material,key):
            ref=material.get(key)
            return references[desc["textures"][ref["index"]]["source"]] if ref else None
        materials=[]
        for entry in desc["materials"]:
            pbr=entry.get("pbrMetallicRoughness",{})
            materials.append({"name":entry.get("name"),"baseColor":pbr.get("baseColorFactor",[1,1,1,1]),
                "metallic":pbr.get("metallicFactor",1),"roughness":pbr.get("roughnessFactor",1),
                "baseMap":path_for(pbr,"baseColorTexture"),"metalRoughMap":path_for(pbr,"metallicRoughnessTexture"),
                "normalMap":path_for(entry,"normalTexture"),"normalStrength":entry.get("normalTexture",{}).get("scale",1),
                "occlusionMap":path_for(entry,"occlusionTexture"),"occlusionStrength":entry.get("occlusionTexture",{}).get("strength",1),
                "emissive":entry.get("emissiveFactor",[0,0,0]),"alphaMode":entry.get("alphaMode","OPAQUE")})
        cmds.file(ma.as_posix(),open=True,force=True,executeScriptNodes=False)
        files=[]
        for node in cmds.ls(type="file"):
            value=cmds.getAttr(node+".fileTextureName")
            if not value:continue
            source=Path(value) if Path(value).is_absolute() else project/value
            assert source.is_file() and source.resolve().is_relative_to(project),(ma,value)
            relative=source.relative_to(project).as_posix()
            if value!=relative:cmds.setAttr(node+".fileTextureName",relative,type="string")
            files.append(relative)
        if files:
            raw=ma.read_bytes()
            for encoding in ("mbcs","utf8"):
                base=project.as_posix().encode(encoding)
                raw=re.sub(re.escape(base)+rb"/+",b"",raw)
            ma.write_bytes(raw)
            cmds.file(ma.as_posix(),open=True,force=True,executeScriptNodes=False)
            for node in cmds.ls(type="file"):
                value=cmds.getAttr(node+".fileTextureName")
                if value:
                    resolved=Path(value) if Path(value).is_absolute() else project/value
                    assert resolved.is_file() and resolved.resolve().is_relative_to(project),(ma,value)
            for path in files:
                assert path.encode("mbcs") in raw or path.encode("utf8") in raw,(ma,path)
        rows.append({"category":name,"asset":id,"maya":ma.relative_to(root).as_posix(),"fbx":item["fbx"],"glb":item["glb"],
           "nativeTexturePaths":sorted(set(files)),"materials":materials,"embeddedTextures":len(references),
           "unitMaya":"cm","unitGlb":"m","doorAnimations":[c["name"] for c in desc.get("animations",[])]})
        print(name,id,len(materials),len(references),flush=True)
assert len(rows)==81,len(rows)
(project/"08_完整模型交付清单/PBR材质与贴图索引.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
maya.standalone.uninitialize()
