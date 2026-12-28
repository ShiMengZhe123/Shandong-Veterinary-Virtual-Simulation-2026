
"""Extract the tender's device and experiment headings, retaining source-page numbers."""
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "宠物医院漫游虚拟仿真/vendor"))
from pypdf import PdfReader

def page(reader, number):
    value = unicodedata.normalize("NFKC", reader.pages[number - 1].extract_text())
    return re.sub(r"\s+", "", value).translate(str.maketrans("⻔⻙⻆⻓", "门韦角长"))

def entries(text):
    return [value for value in text.strip("。").split("、") if value]

def main():
    source = ROOT / "05_项目文档/01_招标及采购依据/78  山东畜牧兽医职业学院2026年虚拟仿真建设项目（1224）(二次).pdf"
    reader = PdfReader(source)
    devices = [
        {"id": f"d{int(n):02}", "name": label, "items": entries(body), "page": 22}
        for n, label, body in re.findall(
            r"\((\d+)\)([^:：]+)[:：]([^。]+)。", page(reader, 22)
        )
    ]
    text = page(reader, 24).split("9二、", 1)[0].split("9三、", 1)[0]
    groups = []
    matches = list(re.finditer(r"\([1-6]\)([^:：]+)[:：]", text))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end():end].split("。", 1)[0]
        groups.append({"id": f"e{index + 1:02}", "name": match[1], "items": entries(body), "page": 24})
    assert len(devices) == 13 and [len(g["items"]) for g in groups] == [7, 17, 25, 13, 9, 18]
    (HERE / "catalog.json").write_text(json.dumps({"devices": devices, "experiments": groups},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Device entries:", sum(len(g["items"]) for g in devices), "Experiments:", sum(len(g["items"]) for g in groups))

if __name__ == "__main__":
    main()

