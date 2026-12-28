import json,os
from collections import defaultdict
from pathlib import Path
import maya.standalone
maya.standalone.initialize()
from maya import cmds
from maya.api import OpenMaya as om
root=Path(os.environ["HOSPITAL_PROJECT_ROOT"])
file=root/"02_三维模型/01_医院建筑与公共空间/Maya整改/Hospital-Assembled.ma"
output=root/"07_测试验收/.work/phase-current-review/16-hospital-uuid.json"
messages=[]
callback=om.MCommandMessage.addCommandOutputCallback(lambda message,_kind,_user_data:messages.append(message))
try:
    cmds.file(file.as_posix(),open=True,force=True,executeScriptNodes=False)
    ids=defaultdict(list)
    for node in cmds.ls(long=True):
        values=cmds.ls(node,uuid=True)
        if values:ids[values[0]].append(node)
    result={"maya":cmds.about(version=True),"file":file.relative_to(root).as_posix(),
            "UUIDWarnings":[message for message in messages if "uuid" in message.lower()],
            "duplicates":{k:v for k,v in ids.items() if len(v)>1},
            "references":cmds.file(query=True,reference=True) or [],
            "nodeCount":len(ids)}
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(result,ensure_ascii=False),flush=True)
finally:
    om.MMessage.removeCallback(callback)
    maya.standalone.uninitialize()
