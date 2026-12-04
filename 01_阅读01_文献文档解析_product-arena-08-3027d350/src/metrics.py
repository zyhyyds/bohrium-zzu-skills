# -*- coding: utf-8 -*-
"""客观指标：skill 与 baseline 用同一套口径，结果写入 compare.json。"""
from __future__ import annotations

import json
import re


def _walk(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k), v
            for x in _walk(v):
                yield x
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield "[%d]" % i, v
            for x in _walk(v):
                yield x


def count_evidence(result):
    """带 locator 与 quote 的证据条目数。"""
    n = 0
    for k, v in _walk(result):
        if k in ("evidence", "evidence_items", "mentions") and isinstance(v, list):
            for e in v:
                if isinstance(e, dict):
                    has_loc = any(x in e for x in ("page", "line", "locator", "section", "chapter"))
                    has_q = bool(e.get("quote") or e.get("text") or e.get("span"))
                    if has_loc and has_q:
                        n += 1
    return n


def contract_stats(result, fields):
    """区分 present（字段是否给出）与 non_empty（是否有值）。

    空数组是有效答案：duplicates=[] 表示"查过，未发现重复"，不是"没做"。
    """
    present = 0
    nonempty = 0
    for f in fields:
        if f in result:
            present += 1
        v = result.get(f)
        if isinstance(v, (list, dict, str)):
            if len(v) > 0:
                nonempty += 1
        elif v is not None:
            nonempty += 1
    return {"present": present, "non_empty": nonempty, "total": len(fields)}


def quote_hit_rate(result, source):
    """逐字回查命中率：把结果里每条 quote 去空白后回源文本查找前缀。

    这才是"逐字可核验"的真实口径；拿整段 JSON 去比原文没有意义。
    返回 None 表示结果里没有可回查的 quote。
    """
    quotes = []
    ev = result.get("evidence") or result.get("evidence_items") or []
    if isinstance(ev, list):
        for e in ev:
            if isinstance(e, dict):
                q = e.get("quote") or e.get("span") or e.get("verbatim")
                if isinstance(q, str) and len(re.sub(r"\s+", "", q)) >= 12:
                    quotes.append(q)
    if not quotes:
        for k, v in _walk(result):
            if k in ("quote", "span", "verbatim") and isinstance(v, str):
                if len(re.sub(r"\s+", "", v)) >= 12:
                    quotes.append(v)
    if not quotes:
        return None
    src = re.sub(r"\s+", "", (source or "").lower())
    if not src:
        return 0.0
    hit = 0
    for q in quotes:
        qq = re.sub(r"\s+", "", q.lower())
        if qq[:40] and qq[:40] in src:
            hit += 1
    return round(hit / len(quotes), 4)


def structure_counts(result):
    sec = result.get("sections") or []
    tab = result.get("tables") or []
    rows = 0
    for t in (tab if isinstance(tab, list) else []):
        if isinstance(t, dict):
            rows += len(t.get("rows") or t.get("cells") or [])
    return {"sections": len(sec) if isinstance(sec, list) else 0,
            "tables": len(tab) if isinstance(tab, list) else 0,
            "table_rows": rows}


def compare(skill, baseline, fields, source_text, t_skill, t_base):
    return {
        "contract_fill": {"skill": contract_stats(skill, fields),
                          "baseline": contract_stats(baseline, fields)},
        "evidence_items": {"skill": count_evidence(skill), "baseline": count_evidence(baseline)},
        "structure": {"skill": structure_counts(skill), "baseline": structure_counts(baseline)},
        "quote_hit_rate": {"skill": quote_hit_rate(skill, source_text)},
        "runtime_s": {"skill": round(t_skill, 3), "baseline": round(t_base, 3)},
        "note": "同一输入、同一机器、同一口径；baseline 不做结构化，结构化计数为 0 属预期。",
    }
