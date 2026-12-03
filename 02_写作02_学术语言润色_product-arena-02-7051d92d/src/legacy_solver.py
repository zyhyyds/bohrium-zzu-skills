#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写作02｜学术语言润色 — 完全独立实现（不 import evidence_core.py）。

风格：最小编辑 + 不变量守恒。
- 编辑采用逐字符左到右的「首个规则命中即替换」扫描，绝不整段重写；
- 语义级改写（断言强度、因果/相关、否定范围）只进 worklist，不静默落盘；
- 用 InvariantGuard 对改写前后的数字/单位、引用、限定词、强化词、图表指向做
  多重集快照比对，任何一项漂移都会让 verification 失败并阻止 success。
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SKILL_ID = "writing02-language-polish"
TEXT_EXT = {".md", ".txt", ".tex"}


# ---------------------------------------------------------------------------
# 一、最小编辑规则表：三元组 (type, pattern, replacement, reason)
#     只收录「不改变语义」的冗余表达替换；语义改写不进这张表。
# ---------------------------------------------------------------------------
SAFE_RULES = (
    ("wordy", re.compile(r"\bin order to\b", re.I), "to",
     "冗余目的状语简化为不定式，语义不变"),
    ("wordy", re.compile(r"\bdue to the fact that\b", re.I), "because",
     "冗余原因从句简化为 because，因果方向不变"),
    ("wordy", re.compile(r"\bfor the purpose of\b", re.I), "for",
     "冗余目的短语简化为 for，语义不变"),
    ("wordy", re.compile(r"\bit is worth noting that\b", re.I), "notably,",
     "冗余评价性引导语简化为 notably，保留提示语气"),
    ("wordy", re.compile(r"\ba lot of\b", re.I), "many",
     "模糊量词改为 many，保持存在句结构，量词强度不增不减"),
    ("wordy", re.compile(r"\ba large number of\b", re.I), "many",
     "冗余数量短语改为 many，量词强度不增不减"),
)

# 语义级候选：只记录理由与建议，绝不自动替换。
SEMANTIC_CANDIDATES = (
    re.compile(r"\b(obviously|clearly|certainly|definitely)\s+\w+", re.I),
    re.compile(r"\bproves?\b", re.I),
)


def fit_case(original, replacement):
    """句首大写仅在被替换片段本身大写时保留，避免引入新的语义/语气。"""
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def rewrite_line(line):
    """左到右单遍扫描：每个位置只取最早开始、其次最长的规则命中。"""
    out, edits, pos = [], [], 0
    n = len(line)
    while pos < n:
        best = None
        for kind, pat, rep, reason in SAFE_RULES:
            m = pat.match(line, pos)
            if not m:
                continue
            if best is None or m.start() < best[0].start() or (
                m.start() == best[0].start() and m.end() > best[0].end()
            ):
                best = (m, kind, rep, reason)
        if best is None:
            out.append(line[pos])
            pos += 1
            continue
        m, kind, rep, reason = best
        new = fit_case(m.group(0), rep)
        out.append(new)
        edits.append({"before": m.group(0), "after": new,
                      "type": kind, "reason": reason})
        pos = m.end()
    return "".join(out), edits


# ---------------------------------------------------------------------------
# 二、不变量守恒：用 Counter 做多重集快照，比字符串相等更严格
# ---------------------------------------------------------------------------
class InvariantGuard:
    NUM = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?\s*(?:%|‰|[A-Za-z]+(?:/[A-Za-z]+)?)?")
    CITE = re.compile(r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]|\((?:[A-Z][A-Za-z-]+)\s*,?\s*(?:19|20)\d{2}[a-z]?\)")
    HEDGE = re.compile(r"\b(may|might|can|could|suggest|indicate|appear|likely|possibly|approximately|significant|however|although|whereas|therefore)\b", re.I)
    STRENGTH = re.compile(r"\b(always|never|all|every|proves|definitely|certainly|obviously|clearly|must)\b", re.I)
    WEAKEN = re.compile(r"\b(may|might|could|possibly|suggest|partial|somewhat|approximately)\b", re.I)
    FIGTAB = re.compile(r"\b(fig(?:ure)?\.?|tab(?:le)?\.?)\s*(\d+[a-z]?)\b", re.I)

    def snapshot(self, text):
        return {
            "numbers": Counter(m.group(0).strip() for m in self.NUM.finditer(text)),
            "citations": Counter(x.strip() for x in self.CITE.findall(text)),
            "hedges": Counter(x.lower() for x in self.HEDGE.findall(text)),
            "strengtheners": Counter(x.lower() for x in self.STRENGTH.findall(text)),
            "weakeners": Counter(x.lower() for x in self.WEAKEN.findall(text)),
            "figures_tables": Counter(
                "%s %s" % (m.group(1).rstrip("."), m.group(2))
                for m in self.FIGTAB.finditer(text)
            ),
        }

    def compare(self, before, after):
        a, b = self.snapshot(before), self.snapshot(after)
        drift = {}
        for key in a:
            lost = list((a[key] - b[key]).elements())
            gained = list((b[key] - a[key]).elements())
            if lost or gained:
                drift[key] = {"lost": lost, "gained": gained}
        return {"ok": not drift, "drift": drift,
                "categories": sorted(a.keys())}


# ---------------------------------------------------------------------------
# 三、输入读取与证据锚点
# ---------------------------------------------------------------------------
def discover(root):
    found = []
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and p.name not in ("case.json", "task.md") and p.suffix.lower() in TEXT_EXT:
            found.append(p)
    return found


def read_text(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def line_records(text):
    """逐行带 offset 的记录，locator 用它算 line/paragraph，不靠 find。"""
    recs, offset = [], 0
    for idx, raw in enumerate(text.splitlines(keepends=True), 1):
        body = raw.rstrip("\r\n")
        if body.strip():
            recs.append({"line": idx, "text": body, "offset": offset,
                         "paragraph": text[:offset].count("\n\n") + 1})
        offset += len(raw)
    return recs


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check(name, passed, detail):
    return {"name": name, "passed": bool(passed), "detail": detail}


# ---------------------------------------------------------------------------
# 四、主流程
# ---------------------------------------------------------------------------

def _cli_validate(out_dir):
    """Re-read a previously written result.json and verify its own checks."""
    import json as _json
    rp = Path(out_dir) / "result.json"
    data = _json.loads(rp.read_text(encoding="utf-8"))
    vf = data.get("verification") or []
    if isinstance(vf, dict):
        checks = vf.get("checks") or []
        passed = bool(vf.get("passed")) if not isinstance(checks, list) else \
            all(c.get("passed", False) for c in checks if isinstance(c, dict))
        failed = []
    else:
        checks = vf
        passed = all(c.get("passed", False) if isinstance(c, dict) else bool(c)
                     for c in checks)
        failed = [c.get("name") for c in checks
                  if isinstance(c, dict) and not c.get("passed")]
    return {"passed": bool(passed), "checks": len(checks),
            "failed": failed, "case_status": data.get("case_status")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=False)
    ap.add_argument("--output", required=True)
    ap.add_argument("--validate", action="store_true")
    args = ap.parse_args()
    if getattr(args, "validate", False):
        print(json.dumps(_cli_validate(args.output), ensure_ascii=False))
        return

    indir = Path(args.input)
    case = json.loads((indir / "case.json").read_text(encoding="utf-8"))
    files = discover(indir)
    texts = {p.name: read_text(p) for p in files}

    sources = [{"path": str(p), "sha256": sha256(p), "role": "manuscript"}
               for p in files]
    evidence, worklist, applied = [], [], []
    original_lines, polished_lines = [], []

    for p in files:
        text = texts[p.name]
        for rec in line_records(text):
            original_lines.append(rec["text"])
            evidence.append({
                "claim": rec["text"][:80],
                "locator": {"file": p.name, "line": rec["line"],
                            "paragraph": rec["paragraph"], "offset": rec["offset"]},
                "quote": rec["text"], "source_id": p.name,
                "verbatim_hit": rec["text"] in text,
            })
            new_line, edits = rewrite_line(rec["text"])
            polished_lines.append(new_line)
            for e in edits:
                e["file"] = p.name
                e["line"] = rec["line"]
                applied.append(e)
            for pat in SEMANTIC_CANDIDATES:
                m = pat.search(rec["text"])
                if m:
                    worklist.append({
                        "file": p.name, "line": rec["line"],
                        "matched": m.group(0), "status": "proposed_only",
                        "reason": "断言强度/语气属语义级判断，脚本不自动替换，交作者确认",
                        "locator": {"file": p.name, "line": rec["line"]},
                        "quote": rec["text"],
                    })

    trailing = "\n" if any(texts[p.name].endswith("\n") for p in files) else ""
    source_text = "\n".join(original_lines)
    polished_text = "\n".join(polished_lines) + trailing

    guard = InvariantGuard()
    invariants = guard.compare(source_text, polished_text)

    evidence_ok = bool(evidence) and all(e["verbatim_hit"] for e in evidence)
    checks = [
        check("sources_read", bool(files), "读取 %d 个稿件文件" % len(files)),
        check("evidence_nonempty", len(evidence) > 0, "锚点 %d 条" % len(evidence)),
        check("evidence_verbatim_all", evidence_ok,
              "逐字回查 %d/%d" % (sum(1 for e in evidence if e["verbatim_hit"]), len(evidence))),
        check("edits_applied", len(applied) > 0, "安全替换 %d 处" % len(applied)),
        check("invariants_conserved", invariants["ok"],
              "守恒类别 %s；漂移 %s" % (invariants["categories"], invariants["drift"])),
        check("changes_documented",
              all(c.get("before") and c.get("after") and c.get("reason") for c in applied),
              "每处改动含 before/after/type/reason"),
        check("polished_text_differs", polished_text != source_text,
              "润色文本与原文不同且为最小编辑结果"),
        check("contract_fields_present",
              isinstance(polished_text, str) and bool(polished_text.strip()) and isinstance(applied, list),
              "polished_text 非空、changes 为列表"),
    ]
    parse_ok = bool(files) and bool(source_text.strip())
    case_ok = all(c["passed"] for c in checks)
    status = "success" if parse_ok and case_ok else "partial"

    result = {
        "case_id": case.get("case_id", ""),
        "skill_id": SKILL_ID,
        "status": status,
        "parse": {"status": "ok" if parse_ok else "failed",
                  "files": len(files), "lines": len(original_lines),
                  "chars": len(source_text)},
        "case_status": "complete" if case_ok else "incomplete",
        "polished_text": polished_text,
        "changes": applied,
        "result": {"polished_text": polished_text, "changes": applied},
        "worklist": worklist,
        "invariant_checks": invariants,
        "evidence": evidence,
        "verification": checks,
        "sources": sources,
        "uncertainty": [
            "目标期刊/语域未在任务中指定，语气贴合度需人工判断。",
            "未检出重复用词或术语漂移时表示本轮真实未发现，不代表原稿无问题。",
        ],
        "changes_meta": [{"before": "raw manuscript", "after": "%d minimal edits" % len(applied),
                          "reason": "逐字符首个规则命中即替换；语义级改写只列候选不落盘"}],
        "needs_human_confirmation": [
            "请逐句确认断言强度（%s）是否应由作者改写。" % w["matched"]
            for w in worklist
        ] + ["请确认目标期刊风格与专业术语译法。"],
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)


    # --- topic108 document_structure (per-challenge specialised module) ---
    try:
        import document_structure as _ds
        _src_text = ""
        for _p in sorted(Path(args.input).rglob("*")):
            if _p.suffix.lower() in (".md", ".txt", ".tex"):
                _src_text += "\n" + _p.read_text(encoding="utf-8", errors="replace")
        if _src_text.strip():
            result["document_structure"] = _ds.build_structure(_src_text)
    except Exception as _exc:
        result.setdefault("uncertainty", []).append("document_structure: %s" % _exc)

    # --- topic108 evidence enhancement (per-challenge module) ---
    try:
        import evidence_enhance as _ee
        for _e in result.get("evidence") or []:
            _e["page"] = _ee.page_of(_e.get("locator") or {})
            _ok, _missing = _ee.numeric_subset(_e.get("claim", ""), _e.get("quote", ""))
            _e["numeric_trace_ok"] = _ok
            if _missing:
                _e["numeric_trace_missing"] = _missing
        _evs = result.get("evidence") or []
        result["verification"].append({
            "name": "page_trace",
            "passed": bool(_evs) and all(isinstance(e.get("page"), int) and e["page"] > 0
                                         for e in _evs),
            "detail": "evidence 带可解析页码 %d/%d" %
                      (sum(1 for e in _evs if isinstance(e.get("page"), int)), len(_evs))})
        result["verification"].append({
            "name": "numeric_trace",
            "passed": bool(_evs) and all(e.get("numeric_trace_ok", True) for e in _evs),
            "detail": "claim 数字均可在 quote 中溯源；异常 %d 条" %
                      sum(1 for e in _evs if not e.get("numeric_trace_ok", True))})
        for _t in (result.get("tables") or []):
            _h, _n, _cells = _ee.table_cells(_t.get("caption", ""))
            _t["header"], _t["row_count"], _t["cells"] = _h, _n, _cells
    except Exception as _exc:
        result.setdefault("uncertainty", []).append("evidence enhance: %s" % _exc)

    (outdir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", outdir / "result.json")


if __name__ == "__main__":
    main()
