"""Audit and publish Chinese labels without touching pharmaceutical GLB geometry."""
import argparse
from collections import Counter
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if ROOT.name != "山东畜牧兽医职业学院2026年虚拟仿真建设项目（1224）(二次)":
    raise ValueError("Unexpected project root")
MODELS = ROOT / "02_三维模型/药物制剂生产技术"
EVIDENCE = ROOT / "07_测试验收/本轮证据/全平台中文本地化"
ROLLBACK = ROOT / "07_测试验收/归档回滚/全平台中文本地化前_20261215"
spec = importlib.util.spec_from_file_location("pharma_display_names", HERE / "pharma_display_names.py")
names = importlib.util.module_from_spec(spec)
spec.loader.exec_module(names)


def inside(path):
    resolved = path.resolve()
    if not resolved.is_relative_to(ROOT):
        raise ValueError("Asset path outside project")
    for parent in (resolved, *resolved.parents):
        if parent == ROOT.parent:
            break
        if parent.is_symlink():
            raise ValueError("Reparse asset path")
    return resolved


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_glb(path):
    raw = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", raw)
    if magic != b"glTF" or version != 2 or length != len(raw):
        raise ValueError("Invalid GLB")
    chunks = []
    offset = 12
    while offset < len(raw):
        size, kind = struct.unpack_from("<I4s", raw, offset)
        offset += 8
        chunks.append((kind, raw[offset:offset + size]))
        offset += size
    if not chunks or chunks[0][0] != b"JSON":
        raise ValueError("GLB JSON chunk missing")
    document = json.loads(chunks[0][1].decode("utf-8").rstrip(" \0"))
    return raw, chunks, document


def strip_labels(document):
    result = copy.deepcopy(document)
    for node in result.get("nodes", []):
        extras = node.get("extras")
        if extras is not None:
            extras.pop("label", None)
            if not extras:
                node.pop("extras", None)
    return result


def records(document, module):
    return [
        {"name": node.get("name", ""), "data": node.get("extras", {}), "module": module,
         "center": node.get("translation", node.get("matrix", [0] * 16)[12:15])}
        for node in document.get("nodes", []) if "mesh" in node
    ]


def encode(chunks, document):
    data = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    data += b" " * (-len(data) % 4)
    encoded = [(b"JSON", data), *chunks[1:]]
    body = b"".join(struct.pack("<I4s", len(value), kind) + value for kind, value in encoded)
    return struct.pack("<4sII", b"glTF", 2, len(body) + 12) + body


def audit(path, module, publish):
    before, chunks, document = read_glb(path)
    original = copy.deepcopy(document)
    candidates = records(document, module)
    labels = names.assign_labels(candidates)
    changed = 0
    for node, label in zip((node for node in document.get("nodes", []) if "mesh" in node), labels):
        extras = node.setdefault("extras", {})
        if extras.get("label") != label:
            extras["label"] = label
            changed += 1
    missing = []
    grouped = Counter()
    for record, label in zip(candidates, labels):
        resolved_module, station, _ = names.context(record["name"], record["data"], module)
        if station:
            grouped[(resolved_module, station, label)] += 1
        if not names.CHINESE.search(label):
            missing.append(record["name"])
    duplicates = ["/".join(key) for key, count in grouped.items() if count > 1]
    result = {
        "file": path.relative_to(ROOT).as_posix(),
        "meshCount": len(candidates), "labelChanges": changed,
        "missing": missing, "duplicates": duplicates,
        "beforeSha256": sha(before), "binaryChunkSha256": [sha(value) for _, value in chunks[1:]],
        "nameTransformAnimationInvariant": strip_labels(original) == strip_labels(document),
    }
    if missing or duplicates or not result["nameTransformAnimationInvariant"]:
        raise ValueError(json.dumps(result, ensure_ascii=False))
    after = encode(chunks, document)
    if publish and changed:
        backup = inside(ROLLBACK / path.relative_to(ROOT))
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            backup.write_bytes(before)
        path.write_bytes(after)
    actual, after_chunks, actual_document = read_glb(path)
    baseline = ROLLBACK / path.relative_to(ROOT)
    if baseline.exists():
        baseline_raw, baseline_chunks, baseline_document = read_glb(baseline)
        result["baselineSha256"] = sha(baseline_raw)
        result["baselineLabelChanges"] = sum(
            prior.get("extras", {}).get("label") != current.get("extras", {}).get("label")
            for prior, current in zip(baseline_document.get("nodes", []), actual_document.get("nodes", []))
        )
        result["baselineBinaryChunkInvariant"] = (
            [value for _, value in baseline_chunks[1:]] == [value for _, value in after_chunks[1:]]
        )
        result["baselineNameTransformAnimationInvariant"] = (
            strip_labels(baseline_document) == strip_labels(actual_document)
        )
    result["published"] = publish
    result["sha256"] = sha(actual)
    result["binaryChunkInvariant"] = [value for _, value in chunks[1:]] == [value for _, value in after_chunks[1:]]
    result["actualNameTransformAnimationInvariant"] = strip_labels(original) == strip_labels(actual_document)
    actual_records = records(actual_document, module)
    result["actualMissing"] = [
        record["name"] for record in actual_records
        if not names.CHINESE.search(record["data"].get("label", ""))
    ]
    actual_groups = Counter(
        (*names.context(record["name"], record["data"], module)[:2], record["data"].get("label", ""))
        for record in actual_records
        if record["data"].get("station") or record["data"].get("targetStation")
    )
    result["actualDuplicates"] = ["/".join(key) for key, count in actual_groups.items() if count > 1]
    result["mappingAlignment"] = all(
        record["data"].get("label") == label for record, label in zip(actual_records, labels)
    )
    result["passed"] = (
        result["binaryChunkInvariant"] and result["actualNameTransformAnimationInvariant"]
        and not result["actualMissing"] and not result["actualDuplicates"] and result["mappingAlignment"]
        and result.get("baselineBinaryChunkInvariant", True)
        and result.get("baselineNameTransformAnimationInvariant", True)
    )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    for directory in (MODELS, EVIDENCE, ROLLBACK):
        inside(directory).mkdir(parents=True, exist_ok=True)
    rows = []
    for path in sorted(MODELS.glob("*.glb")):
        module = names.MODULES.get(path.stem)
        if module is None:
            continue
        rows.append(audit(inside(path), module, args.publish))
    result = {
        "mapping": names.MAPPING_PATH.relative_to(ROOT).as_posix(),
        "mappingSha256": sha(names.MAPPING_PATH.read_bytes()),
        "files": rows, "passed": all(row["passed"] for row in rows),
    }
    report = EVIDENCE / ("pharma-glb-publish.json" if args.publish else "pharma-glb-audit.json")
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"report": str(report), "files": len(rows), "labelChanges": sum(row["labelChanges"] for row in rows), "passed": result["passed"]}, ensure_ascii=False))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

