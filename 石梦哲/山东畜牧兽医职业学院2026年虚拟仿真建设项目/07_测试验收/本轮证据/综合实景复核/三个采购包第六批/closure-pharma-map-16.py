"""Map each default process step to procurement, station geometry, interaction, evidence."""
from collections import Counter
import ast
import csv
import json
from pathlib import Path
import re
import sys

work=Path(__file__).resolve().parent
root=work.parents[2]
pharma=root/"01_软件系统/药物制剂生产技术"
evidence=root/"07_测试验收/本轮证据/综合实景复核/三个采购包第六批"
sys.path.insert(0,str(pharma))
import process_curriculum as curriculum
import training

old=ast.parse((work/"publish-pharma-16.py").read_text(encoding="utf8"))
mapping=next(ast.literal_eval(node.value) for node in old.body
             if isinstance(node,ast.Assign) and any(getattr(target,"id",None)=="mapping" for target in node.targets))
kit=training.MODEL_DIR/"制药专业操作教学部件.glb"
nodes=training._glb_parts(kit,kit.stat().st_mtime_ns)
rows=[]
for module,legacy in training.ALL_STEPS.items():
    plan=curriculum.curriculum(module,legacy,curriculum.DEFAULT)
    parts=training.inspection_parts(module)
    for item in plan:
        step=item["id"]
        ids=["P2-3.2-42.M"+key for key,value in mapping.items()
             if key.startswith(module[1:]+".") and step in value.split("、")]
        if not ids:
            ids=["P2-3.2-38" if item["interaction"]=="gmp" else "P2-3.2-42.M"+module[1:]]
        here=[name for name,data in nodes if data.get("kitModule")==module
              and step in (data.get("processStep"),data.get("returnStep"))]
        if item["interaction"]=="inspection":
            if item["part"]:
                assert item["part"] in parts[item["equipment"]],item
            geometry=item["part"] or "工位实际 GLB 节点列表"
            verification="部件选择、服务端核对"
        elif item.get("parameter"):
            geometry=item["equipment"]
            verification="数值输入及误差、单位、记录"
        elif here:
            geometry="、".join(here)
            verification="教学部件连续运动终点，完整运动复核见专项"
        elif item["interaction"] in ("mechanical","material","quality"):
            geometry=item["part"] or item["equipment"]
            verification="工位/样品/操作事件已接入，具体部件动作深度需逐项核验"
        else:
            geometry=item["equipment"]
            verification="工单判断或教学记录"
        rows.append(dict(模块=module,操作ID=step,操作=item["label"],采购条款="、".join(ids),
          原页=training.MODULES[module][4],交互类=curriculum.INTERACTIONS[item["interaction"]],
          工位=item["equipment"],节点或资源=geometry,软件验证范围=verification,
          证据="16-closure-pharma-chrome.json；16-closure-pharma-edge.json"))
assert len(rows)==184
with (evidence/"16-制药184步对应表.csv").open("w",encoding="utf-8-sig",newline="") as out:
    writer=csv.DictWriter(out,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)
print(json.dumps(dict(Counter(row["交互类"] for row in rows)),ensure_ascii=False))
