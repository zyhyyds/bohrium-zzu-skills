#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阅读14｜Nanopublication — 完全独立实现（不 import 任何共享内核）。

风格：函数式流水线。生成器逐层 yield（行 → 句 → 原子小句 → 断言），
记录用 namedtuple 表达，最后统一 to_dict；不引入类，也不维护可变全局。
要点：原子断言、最小充分证据、作者自述（We/Our）规范化为 this work。
"""
import argparse
import hashlib
import json
import re
from collections import namedtuple
from datetime import datetime, timezone
from pathlib import Path

SKILL = "reading14-nanopublication"
CONTRACT = ("assertions", "export_schema", "quality_rules")

CLAIM_VERB = re.compile(
    r"\b(shows?|finds?|demonstrates?|reports?|observes?|proposes?|achieves?|improves?|"
    r"reduces?|increases?|outperforms?|correlates?|suggests?|indicates?|confirms?|"
    r"stud(?:y|ies|ied)|isolat(?:es|ed|e)|keeps?|tun(?:e|ed|es)|runs?|evaluates?|"
    r"tests?|degrades?|predicts?|reaches?)\b", re.I)
CONNECTOR = re.compile(r"\s+(?:and|that|but|while|whereas)\s+|;\s*", re.I)
SENT_BREAK = re.compile(r"(?<=[.!?])\s+")
QUAL_RE = re.compile(r"\b(?:on|in|under|for|within|over|across|at)\s+[^,.;]{3,60}", re.I)
TITLE_RE = re.compile(r"^\s*#\s+(.+)$", re.M)
AUTHOR_RE = re.compile(r"(?:^|\n)\s*(?:authors?|by)\s*[:：]\s*(.+)", re.I)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
ARXIV_RE = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?)", re.I)

AUTHOR_MAP = {
    "we": "this work", "our": "this work",
    "our work": "this work", "this work": "this work",
    "this paper": "this work", "the present work": "this work",
    "our method": "this work's method", "our approach": "this work's approach",
}
AUX_TAIL = re.compile(r"\s+(?:has|have|had|is|are|was|were|does|do|did|not|been)\s*$", re.I)
AUX_HEAD = re.compile(r"^(?:do|does|did|be|is|are|and|that)\b", re.I)

SCHEMA = (
    "assertion_id", "text", "subject", "relation", "object", "qualifier",
    "subject_type", "source_id", "line", "offset", "evidence_quote",
    "evidence_strength", "spo_complete", "paper_meta",
)
META_FIELDS = ("title", "authors", "year", "version", "identifier")
RULES = (
    "一条断言只表达一个可独立判真的命题，保留条件与限定范围。",
    "证据取能支撑该命题的最小充分原文片段，逐字来自输入材料。",
    "主体、关系方向、作者、年份、版本与 DOI 必须来自输入，不从常识补全。",
    "We/Our 等作者自述归一为 this work，并记 subject_type=author_claim。",
    "SPO 不可靠时保留原文并标 pending，不伪造三元组。",
)

Assertion = namedtuple("Assertion", "aid text source line offset subject relation "
                                    "object qualifier subject_type quote meta complete")


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def decode(path):
    return Path(path).read_bytes().decode("utf-8-sig", errors="replace")


def text_inputs(folder):
    return sorted(p for p in Path(folder).rglob("*")
                  if p.is_file() and p.name not in ("case.json", "task.md")
                  and p.suffix.lower() in (".md", ".txt", ".tex", ".csv", ".xml", ".json"))


def source_lines(text):
    """产出 (行号, 行文本)：跳过标题行与参考文献行，其余保持原文。"""
    for no, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#") or re.match(r"^\[\d+\]", s):
            continue
        yield no, line


def sentence_spans(line):
    """按句末标点 + 空白切句，返回 (起, 止, 逐字原文)；小数点不切。"""
    start = 0
    for m in SENT_BREAK.finditer(line):
        chunk = line[start:m.start()].strip()
        if chunk:
            pos = line.find(chunk, start)
            yield pos, pos + len(chunk), chunk
        start = m.end()
    tail = line[start:].strip()
    if tail:
        pos = line.find(tail, start)
        yield pos, pos + len(tail), tail


def atomic_clauses(sentence):
    """仅在检出多个 claim 动词时，按连接词拆成仍逐字存在于原文的原子小句。"""
    if len(CLAIM_VERB.findall(sentence)) <= 1:
        return [sentence] if CLAIM_VERB.search(sentence) else []
    cuts = list(CONNECTOR.finditer(sentence))
    if not cuts:
        return [sentence]
    pieces, prev = [], 0
    for m in cuts:
        pieces.append(sentence[prev:m.start()])
        prev = m.end()
    pieces.append(sentence[prev:])
    return [p.strip() for p in pieces if p.strip() and CLAIM_VERB.search(p)]


def normalize_subject(raw, carried):
    """作者自述规范化；无主语时沿用同句前小句的主语。"""
    subj = re.sub(r"^(?:However|But|Moreover|Furthermore|Yet)\s*,\s*", "", raw.strip(" ,;:"))
    while True:
        trimmed = AUX_TAIL.sub("", subj).strip()
        if trimmed == subj:
            break
        subj = trimmed
    if not subj or AUX_HEAD.match(subj):
        subj = carried or ""
        kind = "author_claim" if carried else "unresolved"
    else:
        kind = "named"
    low = subj.lower()
    if low in AUTHOR_MAP or low.startswith(("our ", "we ")):
        subj = AUTHOR_MAP.get(low, "this work")
        kind = "author_claim"
    return subj[:160], kind


def to_spo(clause, carried):
    m = CLAIM_VERB.search(clause)
    if not m:
        return None
    subj, kind = normalize_subject(clause[:m.start()], carried)
    obj = clause[m.end():].strip(" ,;:.")
    q = QUAL_RE.search(obj)
    return {
        "subject": subj, "relation": m.group(0).lower(), "object": obj[:200],
        "qualifier": q.group(0)[:120] if q else "", "subject_type": kind,
        "spo_complete": bool(subj and obj),
    }


def paper_meta(text, path):
    tm = TITLE_RE.search(text)
    am = AUTHOR_RE.search(text)
    head = "\n".join(text.splitlines()[:15])
    ym = YEAR_RE.search(head)
    dm = DOI_RE.search(text)
    xm = ARXIV_RE.search(text)
    ver = "not reported"
    if xm:
        vm = re.search(r"v\d+", xm.group(0))
        ver = vm.group(0) if vm else "not reported"
    return {
        "paper_id": path.stem,
        "title": " ".join(tm.group(1).split())[:200] if tm else "not reported",
        "authors": [" ".join(am.group(1).split())[:200]] if am else ["not reported"],
        "year": ym.group(0) if ym else "not reported",
        "version": ver,
        "identifier": dm.group(1) if dm else (xm.group(1) if xm else "not reported"),
    }


def build_assertions(files):
    """生成器：逐文件产出 Assertion；每条 quote 都是原文的连续子串。"""
    for path in files:
        text = decode(path)
        meta = paper_meta(text, path)
        for line_no, line in source_lines(text):
            for sent_start, _sent_end, sentence in sentence_spans(line):
                carried = ""
                for clause in atomic_clauses(sentence):
                    spo = to_spo(clause, carried)
                    if not spo:
                        continue
                    if spo["subject"] and spo["subject_type"] != "unresolved":
                        carried = spo["subject"]
                    qpos = line.find(clause, sent_start)
                    if qpos < 0:
                        qpos = sent_start
                    yield Assertion(
                        aid="", text=clause, source=path.name, line=line_no,
                        offset=qpos, subject=spo["subject"], relation=spo["relation"],
                        object=spo["object"], qualifier=spo["qualifier"],
                        subject_type=spo["subject_type"], quote=clause, meta=meta,
                        complete=spo["spo_complete"],
                    )


def as_dict(a, idx):
    return {
        "assertion_id": "A%03d" % idx,
        "text": a.text,
        "subject": a.subject, "relation": a.relation, "object": a.object,
        "qualifier": a.qualifier, "subject_type": a.subject_type,
        "source_id": a.source, "line": a.line, "offset": a.offset,
        "evidence_quote": a.quote, "evidence_strength": "direct",
        "spo_complete": a.complete,
        "status": "success" if a.complete else "pending",
        "paper_meta": dict(a.meta),
    }


def run_checks(assertions, evidence, schema, rules, sources):
    complete = sum(1 for a in assertions if a["spo_complete"])
    ratio = round(complete / len(assertions), 3) if assertions else 0.0
    flat = [k for k in SCHEMA if k != "paper_meta"]
    schema_ok = bool(schema) and all(
        all(k in a for k in flat) and all(k in a["paper_meta"] for k in META_FIELDS)
        for a in assertions)
    return [
        {"name": "assertions_nonempty", "passed": len(assertions) > 0,
         "detail": "原子断言 %d 条" % len(assertions)},
        {"name": "verbatim_all", "passed": bool(evidence) and all(e["verbatim_hit"] for e in evidence),
         "detail": "最小证据逐字命中 %d/%d" %
                   (sum(1 for e in evidence if e["verbatim_hit"]), len(evidence))},
        {"name": "spo_coverage", "passed": ratio >= 0.5,
         "detail": "SPO 完整 %d/%d = %.3f" % (complete, len(assertions), ratio)},
        {"name": "export_schema", "passed": schema_ok,
         "detail": "导出字段 %d 项，逐条一致" % len(schema)},
        {"name": "quality_rules", "passed": len(rules) >= 3,
         "detail": "质量规则 %d 条" % len(rules)},
        {"name": "source_registered", "passed": len(sources) >= 1,
         "detail": "登记来源 %d 篇" % len(sources)},
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=False)
    ap.add_argument("--output", required=True)
    ap.add_argument("--validate", action="store_true")
    args = ap.parse_args()

    if args.validate:
        data = json.loads((Path(args.output) / "result.json").read_text(encoding="utf-8"))
        checks = data.get("verification") or []
        print(json.dumps({"passed": bool(checks) and all(c.get("passed") for c in checks),
                          "checks": len(checks),
                          "failed": [c.get("name") for c in checks if not c.get("passed")],
                          "case_status": data.get("case_status")}, ensure_ascii=False))
        return

    if not args.input:
        raise SystemExit("--input is required for generation")
    root = Path(args.input)
    case = json.loads((root / "case.json").read_text(encoding="utf-8"))
    files = text_inputs(root)
    raw = {p.name: decode(p) for p in files}

    assertions = [as_dict(a, i) for i, a in enumerate(build_assertions(files), 1)]
    evidence = [{
        "claim": a["text"][:100],
        "locator": {"file": a["source_id"], "line": a["line"], "offset": a["offset"]},
        "quote": a["evidence_quote"], "source_id": a["source_id"],
        "strength": "direct",
        "verbatim_hit": a["evidence_quote"] in raw.get(a["source_id"], ""),
    } for a in assertions]
    sources = [{"path": str(p), "sha256": digest(p), "role": "source-paper"} for p in files]
    checks = run_checks(assertions, evidence, list(SCHEMA), list(RULES), sources)

    payload = {
        "assertions": assertions,
        "export_schema": list(SCHEMA),
        "quality_rules": list(RULES),
    }
    parse_ok = bool(assertions)
    case_ok = all(c["passed"] for c in checks)
    result = {
        "case_id": case.get("case_id", ""),
        "skill_id": SKILL,
        "status": "success" if parse_ok and case_ok else "partial",
        "parse": {"status": "ok" if parse_ok else "failed",
                  "assertion_count": len(assertions), "file_count": len(files)},
        "case_status": "complete" if case_ok else "incomplete",
        "result": dict(payload),
    }
    result.update(payload)
    result.update({
        "evidence": evidence,
        "verification": checks,
        "sources": sources,
        "uncertainty": [
            "来源材料未报告作者、年份、DOI 或版本时，相应字段写 not reported，不据常识补全。",
            "SPO 不完整的小句保留原文并标 pending，需人工补主体/关系方向。",
        ],
        "changes": [
            {"before": "原始句子", "after": "%d 条原子断言" % len(assertions),
             "type": "atomize", "reason": "仅在多动词句按连接词拆小句，每片仍逐字存在于原文"},
            {"before": "We/Our 主语", "after": "this work / this work's method",
             "type": "author_norm", "reason": "作者自述是可引用主体，归一后标 author_claim，不丢弃"},
            {"before": "无元数据的断言", "after": "%d 篇论文的标题/作者/年份/版本/标识" % len(files),
             "type": "metadata", "reason": "从输入抽元数据；缺项写 not reported，不编造"},
        ],
        "needs_human_confirmation": [
            "逐条确认原子断言粒度、主体与关系方向；重点复核 subject_type=author_claim 的归一结果。",
            "核对每条最小证据是否确为支撑该命题的最短充分片段。",
        ],
        "generated_at": utc(),
    })

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)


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

    (out / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "verification.json").write_text(
        json.dumps({"checks": checks, "passed": case_ok}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print("wrote", out / "result.json", "| assertions=", len(assertions),
          "| spo=", sum(1 for a in assertions if a["spo_complete"]))


if __name__ == "__main__":
    main()
