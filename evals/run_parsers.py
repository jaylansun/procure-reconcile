"""按固定样本对照原生读取和扫描路径，不将规则提取算作模型调用。"""

import argparse
import io
import json
import resource
import sys
from pathlib import Path
from time import perf_counter

from samples import MANIFEST, ROOT, generate, rows, scan, truth

sys.path.insert(0, str(ROOT / "server"))
from app.common.ai.candidates import by_rules, verify  # noqa: E402
from app.common.documents.reader import parse  # noqa: E402


def score(candidate, answer, evidence):
    keys = ["supplier", "number", "document_date"]
    hits = sum(candidate.get(k) == answer[k] for k in keys)
    fields = len(keys)
    correct_rows = 0
    unknown = 0
    for index, row in enumerate(answer["lines"]):
        actual = candidate["lines"][index] if index < len(candidate["lines"]) else {}
        matches = sum(actual.get(k) == v for k, v in row.items())
        hits += matches
        fields += len(row)
        correct_rows += int(matches == len(row))
        refs = set(actual.get("evidence_ids", []))
        cited = [e for e in evidence if e["id"] in refs]
        if not any(
            row["material"] in e["text"]
            and (
                e.get("page") == index + 1
                or e.get("sheet") in (f"Page{index + 1}", f"第{index + 1}页")
            )
            for e in cited
        ):
            unknown += 1
    return {
        "fields_correct": hits,
        "fields": fields,
        "lines_correct": correct_rows,
        "lines": len(answer["lines"]),
        "line_delta": len(candidate["lines"]) - len(answer["lines"]),
        "location_miss": unknown,
        "review_flags": len(verify(candidate, evidence)),
    }


def compare(case, data, name):
    start = perf_counter()
    result = parse(data, name)
    ms = round((perf_counter() - start) * 1000)
    found = result["evidence"]
    candidate = by_rules(found)
    output = {
        "name": name,
        "read_ms": ms,
        "bytes": len(data),
        "evidence": len(found),
        **score(candidate, truth(case), found),
    }
    output["warnings"] = result["issues"]
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse", type=Path, help="读取同一批原件，跨平台比较")
    source = parser.parse_args().reuse
    target = ROOT / ".local" / "samples"
    target.mkdir(parents=True, exist_ok=True)
    results = []
    for case in MANIFEST["cases"]:
        data = (source / case["name"]).read_bytes() if source else generate(case)
        if not source:
            (target / case["name"]).write_bytes(data)
        output = compare(case, data, case["name"])
        print(json.dumps(output, ensure_ascii=False), flush=True)
        results.append(output)
    # 对照组在同一份文字 PDF 上逐页栅格化及 OCR，保持标准答案不变。
    case = MANIFEST["cases"][2]
    buf = io.BytesIO()
    images = [scan(row) for row in rows(case)]
    images[0].save(buf, "PDF", save_all=True, append_images=images[1:])
    reference = "03-OCR对照.pdf"
    if not source:
        (target / reference).write_bytes(buf.getvalue())
    baseline = compare(
        case, (source / reference).read_bytes() if source else buf.getvalue(), reference
    )
    print(json.dumps(baseline, ensure_ascii=False))
    results.append(baseline)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print("peak_rss_mib", round(rss / (1024**2 if sys.platform == "darwin" else 1024), 2))
    (target / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
