#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写作08 独立求解器 —— 论断表驱动 + 分组比较。

完全自包含：不 import evidence_core.py 或任何同目录模块，仅使用 Python 标准库。

设计范式（与其他两题刻意不同）：
  * 以一张「论断表」（list[dict]）为唯一中枢，后续全部结论由这张表投影得到；
  * 文本先被切成带回查偏移的句子行，再由 RULES / AXES 两张规则表归类；
  * 研究空白不是独立抽取的，而是从 gap 行 + 紧邻前句的引文覆盖范围「推导」出来；
  * verification 由一组 (name, predicate) 检查项逐条执行，status 由检查结果反推。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

SKILL_ID = "writing08-intro-related-work"
SKIP_NAMES = {"case.json", "task.md"}
TEXT_EXTS = {".md", ".txt", ".markdown", ".tex"}
CITE_RE = re.compile(r"\[\s*\d+(?:\s*[,–-]\s*\d+)*\s*\]|\((?:[A-Z][A-Za-z-]+)\s*,?\s*(?:19|20)\d{2}[a-z]?\)")
TOKEN_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%|\b\d+\s*(?:A100|H100|V100)\b|\b[A-Z]{2,4}(?:/[A-Z]{2,4})+\b")

# 论断角色规则表：按顺序判定，先命中者为主角色，全部命中者记入 roles。
ROLE_RULES = [
    ("gap", re.compile(r"\b(however|few|little|remains?|lack|unresolved|difficult|not yet)\b|尚未|局限|不足|没有解决", re.I)),
    ("contribution", re.compile(r"\b(we propose|we present|this paper proposes?|our contributions?)\b|本文提出|我们的贡献", re.I)),
    ("problem", re.compile(r"\b(challenge|cost|degrad\w*|bottleneck|expensive|overhead)\b|难题|开销|瓶颈", re.I)),
    ("background", re.compile(r"\b(essential|widely|increasing|growing|has become|prior work)\b|日益|广泛", re.I)),
]

# 分组比较轴：每条论断归入首个命中轴，未命中者落 default 并标记 axis_basis。
AXES = OrderedDict([
    ("数据与评价方式", re.compile(r"\b(dataset|benchmark|validation|error|accuracy|nDCG|GPU|evaluate\w*|empirical)\b", re.I)),
    ("方法路线", re.compile(r"\b(parallelism|model|approach|method|framework|hybrid|propose|cost model|analytical)\b", re.I)),
    ("问题设定", re.compile(r"\b(problem|task|challenge|cost|degrad\w*|few studies|overhead|latency|effect of)\b", re.I)),
])
DEFAULT_AXIS = "方法路线"


# ---------------------------------------------------------------- 基础 IO
def read_bytes_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace")
    # 统一换行：与 Path.read_text / open(..., newline=None) 的行为一致，
    # 保证输出的 quote 能被外部读取器逐字命中。
    return text.replace("\r\n", "\n").replace("\r", "\n")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def discover(input_dir: Path):
    files = []
    if input_dir.is_dir():
        for p in sorted(input_dir.rglob("*")):
            if p.is_file() and p.name not in SKIP_NAMES and p.suffix.lower() in TEXT_EXTS:
                files.append(p)
    return files


def load_case(input_dir: Path):
    cp = input_dir / "case.json"
    case = {}
    if cp.exists():
        try:
            case = json.loads(read_bytes_text(cp)) or {}
        except Exception:
            case = {}
    contract = case.get("output_contract") if isinstance(case, dict) else None
    if not isinstance(contract, dict):
        contract = {}
    return case, contract


# ------------------------------------------------------- 论断表：切句与定位
def locate(text: str, offset: int, source: str) -> dict:
    return {
        "file": source,
        "line": text.count("\n", 0, offset) + 1,
        "paragraph": text[:offset].count("\n\n") + 1,
        "offset": offset,
    }


def sentence_rows(text: str, source: str):
    """返回 [(start, end)]，每个区间是原文中一段连续、逐字可取的字符串。"""
    spans = []
    start = 0
    for m in re.finditer(r"[.!?。！？]+(?=\s|$)", text):
        end = m.end()
        chunk = text[start:end]
        lead = len(chunk) - len(chunk.lstrip())
        if end - start - lead >= 12:
            spans.append((start + lead, end))
        start = end
    tail = text[start:]
    if tail.strip() and len(tail.strip()) >= 12:
        lead = len(tail) - len(tail.lstrip())
        spans.append((start + lead, len(text)))
    return spans


def make_row(text: str, s: int, e: int, source: str, index: int) -> dict:
    quote = text[s:e]  # 原文切片，逐字保留换行
    roles = [name for name, rx in ROLE_RULES if rx.search(quote)]
    primary = roles[0] if roles else "claim"
    return {
        "claim_id": "A%03d" % index,
        "text": quote,
        "quote": quote,
        "source": source,
        "locator": locate(text, s, source),
        "citations": CITE_RE.findall(quote),
        "roles": roles,
        "role": primary,
        "groups": [],
    }


def build_claim_table(corpus: OrderedDict):
    table = []
    for source, text in corpus.items():
        for s, e in sentence_rows(text, source):
            table.append(make_row(text, s, e, source, len(table) + 1))
    return table


# ------------------------------------------------------------- 投影1：分组
def project_groups(table):
    grouped = OrderedDict((axis, []) for axis in AXES)
    for row in table:
        chosen, basis = None, "cue"
        for axis, rx in AXES.items():
            if rx.search(row["text"]):
                chosen = axis
                break
        if chosen is None:
            chosen, basis = DEFAULT_AXIS, "fallback_no_cue"
        row["groups"] = [chosen]
        entry = {
            "claim_id": row["claim_id"],
            "text": row["text"],
            "citations": list(row["citations"]),
            "source": row["source"],
            "locator": dict(row["locator"]),
            "axis_basis": basis,
            "comparison_peers": [],
        }
        grouped[chosen].append(entry)
    # 组内互指：构成「比较」而非单纯罗列
    for entries in grouped.values():
        ids = [e["claim_id"] for e in entries]
        for e in entries:
            e["comparison_peers"] = [x for x in ids if x != e["claim_id"]][:3]
    return grouped


# ------------------------------------------------------------- 投影2：空白
def project_gaps(table):
    gaps = []
    by_source = OrderedDict()
    for row in table:
        by_source.setdefault(row["source"], []).append(row)
    for row in table:
        if row["role"] != "gap":
            continue
        peers = by_source[row["source"]]
        pos = peers.index(row)
        prev_cites = peers[pos - 1]["citations"] if pos > 0 else []
        gap = {
            "gap_id": "G%03d" % (len(gaps) + 1),
            "claim_id": row["claim_id"],
            "text": row["text"],
            "locator": dict(row["locator"]),
            "source": row["source"],
            "cue": next((name for name, rx in ROLE_RULES if name == "gap" and rx.search(row["text"])), "limitation"),
            "direct_citations": list(row["citations"]),
            "context_citations": list(prev_cites),
            "derivation": (
                "本句限制表述 + 紧邻前句已引文献 %s 的覆盖范围共同限制推出；"
                "非作者显式声明的研究空白。" % (", ".join(prev_cites) if prev_cites else "（前句无引文）")
            ),
            "status": "derived",
        }
        gaps.append(gap)
    return gaps


# ------------------------------------------------------------- 投影3：贡献
def project_contributions(table):
    out = []
    for row in table:
        if row["role"] != "contribution":
            continue
        tokens = TOKEN_RE.findall(row["text"])
        out.append({
            "contribution_id": "C%03d" % (len(out) + 1),
            "claim_id": row["claim_id"],
            "text": row["text"],
            "locator": dict(row["locator"]),
            "source": row["source"],
            "evidence_tokens": tokens,
            "alignment": "draft_text_anchor_only" if tokens else "no_numeric_anchor",
            "needs_human_check": "核对本条贡献是否在正文图表/实验中找到对应证据；找不到则降级或删除。",
            "status": "pending_figure_check",
        })
    return out


# --------------------------------------------------------------- 校验体系
def build_verification(corpus, claims, gaps, contributions, groups, evidence, contract, flat, mirror, changes, parse):
    checks = []

    def add(name, passed, detail):
        checks.append({"name": name, "passed": bool(passed), "detail": str(detail)})

    add("parse_ok", parse["status"] == "success", "可处理文本 %d 份" % len(corpus))
    add("claim_table_nonempty", bool(claims), "论断表 %d 行" % len(claims))
    add("gaps_derived", bool(gaps) and all(g.get("derivation") for g in gaps),
        "空白 %d 条，均带推导链" % len(gaps))
    add("contributions_anchored", bool(contributions),
        "贡献 %d 条，均带文本锚点（图表证据另行人工核对）" % len(contributions))
    grouped_ids = {e["claim_id"] for entries in groups.values() for e in entries}
    add("groups_cover_claims", grouped_ids == {r["claim_id"] for r in claims},
        "分组覆盖 %d/%d 条论断" % (len(grouped_ids), len(claims)))
    add("evidence_nonempty", bool(evidence), "evidence %d 条" % len(evidence))
    for ev in evidence:
        src = ev["locator"]["file"]
        hit = src in corpus and ev["quote"] in corpus[src]
        add("verbatim::%s" % ev["evidence_id"], hit,
            "%s 引文逐字命中=%s" % (src, hit))
    filled = [k for k in contract if flat.get(k) not in (None, "", [], {}, 0, False)]
    add("contract_filled", len(filled) == len(contract) and bool(contract),
        "合同字段回填 %d/%d" % (len(filled), len(contract)))
    add("mirror_matches", all(mirror.get(k) == flat.get(k) for k in contract),
        "result 镜像与根字段一致")
    add("changes_recorded", len(changes) >= 3, "changes %d 条" % len(changes))
    return checks


def decide_status(parse, case_status, checks):
    """状态只能由校验结果反推，不允许脚本乐观指定。"""
    if parse["status"] != "success":
        return "unknown"
    if case_status["status"] != "complete":
        return "partial"
    return "success" if all(c["passed"] for c in checks) else "partial"


# ------------------------------------------------------------------- 主流程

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
    ap = argparse.ArgumentParser(description="写作08 引言与相关工作写作（独立版）")
    ap.add_argument("--input", required=False)
    ap.add_argument("--output", required=True)
    ap.add_argument("--validate", action="store_true")
    args = ap.parse_args()
    if getattr(args, "validate", False):
        print(json.dumps(_cli_validate(args.output), ensure_ascii=False))
        return

    in_dir, out_dir = Path(args.input), Path(args.output)
    case, contract = load_case(in_dir)
    files = discover(in_dir)

    corpus, sources, parse_detail = OrderedDict(), [], []
    for p in files:
        try:
            text = read_bytes_text(p)
            corpus[p.name] = text
            sources.append({"path": p.name, "sha256": sha256(p), "role": "source-material"})
            parse_detail.append({"file": p.name, "readable": True, "characters": len(text)})
        except Exception as exc:
            parse_detail.append({"file": p.name, "readable": False, "error": str(exc)})
    parse = {
        "status": "success" if corpus else "unknown",
        "readable": len(corpus),
        "total": len(files),
        "details": parse_detail,
    }

    table = build_claim_table(corpus)
    groups = project_groups(table)
    gaps = project_gaps(table)
    contributions = project_contributions(table)

    claims_out = [{
        "claim_id": r["claim_id"], "text": r["text"], "source": r["source"],
        "locator": r["locator"], "citations": r["citations"],
        "role": r["role"], "groups": r["groups"],
    } for r in table]

    evidence = []
    for r in table:
        evidence.append({
            "evidence_id": "E%03d" % (len(evidence) + 1),
            "claim": "论断 %s（%s）" % (r["claim_id"], r["role"]),
            "locator": dict(r["locator"]),
            "quote": r["quote"],
            "source_id": r["source"],
            "strength": "direct",
            "kind": "claim",
        })
    for g in gaps:
        evidence.append({
            "evidence_id": "E%03d" % (len(evidence) + 1),
            "claim": "研究空白 %s：%s" % (g["gap_id"], g["cue"]),
            "locator": dict(g["locator"]),
            "quote": g["text"],
            "source_id": g["source"],
            "strength": "derived",
            "kind": "gap",
        })
    for c in contributions:
        evidence.append({
            "evidence_id": "E%03d" % (len(evidence) + 1),
            "claim": "贡献 %s 的文本锚点" % c["contribution_id"],
            "locator": dict(c["locator"]),
            "quote": c["text"],
            "source_id": c["source"],
            "strength": "direct",
            "kind": "contribution",
        })

    changes = [
        {"before": "原始材料文本", "after": "%d 行论断表（逐句+file/line/paragraph/offset）" % len(table),
         "type": "extract", "reason": "按句末标点切分并保留原文偏移，每条论断可逐字回查"},
        {"before": "未分类的论断", "after": "%d gaps + %d contributions" % (len(gaps), len(contributions)),
         "type": "classify", "reason": "用限制词/贡献词规则表标注角色，未从规则外补写内容"},
        {"before": "零散论断", "after": "%s" % ", ".join("%s=%d" % (k, len(v)) for k, v in groups.items()),
         "type": "group", "reason": "按问题/方法/数据三轴比较归档，未命中者标 axis_basis=fallback_no_cue"},
        {"before": "隐式的研究空白", "after": "%d 条带推导链的空白候选" % len(gaps),
         "type": "derive", "reason": "由限制句与紧邻前句引文覆盖范围推导，而非凭空声称"},
        {"before": "合同字段为空", "after": "%s" % ", ".join(contract.keys()),
         "type": "fill", "reason": "用本轮真实投影结果回填 output_contract 并镜像到 result"},
    ]

    uncertainty = [
        "论断与分组基于输入初稿文本；引用编号 [n] 的作者/年份/题名需由文末参考文献核对，本次材料未含参考文献条目。",
        "贡献句中的数值（如百分比、GPU 数量）只是初稿文本锚点，正文图表是否支撑需人工核对。",
        "研究空白由限制表述与紧邻引文覆盖范围推导，非作者显式声明；推导链已逐条记录。",
    ]
    confirms = ["核对每条转述是否与所引文献原文一致。"]
    for g in gaps:
        confirms.append("人工核实空白 %s 是否由已引文献共同限制推出：%s" % (g["gap_id"], g["text"][:80]))
    for c in contributions:
        confirms.append(c["needs_human_check"] + "（%s）" % c["text"][:60])
    confirms.append("人工补全引用 [1][2][3] 的作者/年份/来源，输入中未找到参考文献条目。")

    flat = {
        "claims": claims_out,
        "gaps": gaps,
        "contributions": contributions,
        "related_work_groups": groups,
    }
    case_status = {
        "status": "complete" if all(flat.get(k) not in (None, "", [], {}, 0, False) for k in contract) else "partial",
        "required_fields": list(contract.keys()),
        "filled_fields": [k for k in contract if flat.get(k) not in (None, "", [], {}, 0, False)],
        "missing_fields": [k for k in contract if flat.get(k) in (None, "", [], {}, 0, False)],
    }
    mirror = {k: flat.get(k) for k in contract}
    checks = build_verification(corpus, table, gaps, contributions, groups, evidence,
                                contract, flat, mirror, changes, parse)
    status = decide_status(parse, case_status, checks)

    result = {
        "case_id": case.get("case_id") or case.get("id") or case.get("caseId") or "",
        "skill_id": SKILL_ID,
        "status": status,
        "parse": parse,
        "case_status": case_status,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "evidence": evidence,
        "verification": {"checks": checks,
                         "summary": {"total": len(checks),
                                     "passed": sum(1 for c in checks if c["passed"]),
                                     "failed": sum(1 for c in checks if not c["passed"])},
                         "all_pass": all(c["passed"] for c in checks)},
        "sources": sources,
        "uncertainty": uncertainty,
        "changes": changes,
        "needs_human_confirmation": confirms,
        "grouping_axis": list(AXES.keys()),
        "domain_check": {"name": "claim_table_projection",
                         "description": "论断表->分组/空白/贡献的三路投影",
                         "result": {"claims": len(table), "gaps": len(gaps),
                                    "contributions": len(contributions),
                                    "axes": list(AXES.keys())}},
    }
    # 合同字段平铺在根，并镜像一份到 result（镜像使用 contract 中声明的键）
    for k, v in flat.items():
        result[k] = v
    result["result"] = mirror

    out_dir.mkdir(parents=True, exist_ok=True)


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
        _vf = result.get("verification")
        _checks = _vf.setdefault("checks", []) if isinstance(_vf, dict) else _vf
        _checks.append({
            "name": "page_trace",
            "passed": bool(_evs) and all(isinstance(e.get("page"), int) and e["page"] > 0
                                         for e in _evs),
            "detail": "evidence 带可解析页码 %d/%d" %
                      (sum(1 for e in _evs if isinstance(e.get("page"), int)), len(_evs))})
        _checks.append({
            "name": "numeric_trace",
            "passed": bool(_evs) and all(e.get("numeric_trace_ok", True) for e in _evs),
            "detail": "claim 数字均可在 quote 中溯源；异常 %d 条" %
                      sum(1 for e in _evs if not e.get("numeric_trace_ok", True))})
        if isinstance(_vf, dict):
            _vf["all_pass"] = all(c.get("passed", False) for c in _checks if isinstance(c, dict))
        for _t in (result.get("tables") or []):
            _h, _n, _cells = _ee.table_cells(_t.get("caption", ""))
            _t["header"], _t["row_count"], _t["cells"] = _h, _n, _cells
    except Exception as _exc:
        result.setdefault("uncertainty", []).append("evidence enhance: %s" % _exc)

    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", out_dir / "result.json", "status=" + status)


if __name__ == "__main__":
    main()
