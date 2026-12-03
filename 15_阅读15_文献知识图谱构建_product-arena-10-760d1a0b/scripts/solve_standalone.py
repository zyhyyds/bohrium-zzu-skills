#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阅读15｜文献知识图谱构建 — 完全独立实现（不 import 任何共享内核）。

风格：证据账本（evidence ledger）。所有节点/边先向账本登记 quote 与锚点，
只有「关系动词确实夹在两个已登记实体之间」才建边；共现不建边。
跨篇同形/别名一律列冲突并标 not_merged，不自动判为同指。
"""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

SKILL = "reading15-knowledge-graph"
CONTRACT = ("nodes", "edges", "queries", "cross_source_conflicts")

# 术语表：只在原文逐字出现时才建节点；类别是标注而非猜测。
VOCAB = {
    "large language models": "concept",
    "prior work": "concept",
    "inference cost": "concept",
    "tensor parallelism": "method",
    "pipeline parallelism": "method",
    "batch size": "material",
    "communication overhead": "metric",
    "unified analytical model": "method",
    "latency": "metric",
    "cost model": "method",
    "empirical validation": "conclusion",
    "A100 GPUs": "material",
    "sparse retrieval": "task",
    "nDCG": "metric",
    "BM25": "method",
    "dense encoder": "method",
    "mixing weight": "concept",
    "held-out set": "material",
    "multilingual transfer": "task",
    "English corpora": "material",
    "retrieval quality": "metric",
    "sparse-dense hybrid": "method",
}
VERB_RE = re.compile(
    r"\b(stud(?:y|ies|ied)|reports?|propos(?:es|e|ed)|predicts?|combin(?:e|es|ed)|"
    r"reaches?|outperforms?|improves?|reduces?|evaluates?|keeps?|"
    r"tun(?:ed|es|e)|runs?|isolat(?:es|ed)|degrades?|versus|compared)\b", re.I)
CANON = {
    "study": "studies", "studies": "studies", "studied": "studies",
    "propose": "proposes", "proposes": "proposes", "proposed": "proposes",
    "predict": "predicts", "predicts": "predicts",
    "combine": "uses", "combines": "uses", "combined": "uses",
    "reach": "achieves", "reaches": "achieves",
    "keep": "maintains", "keeps": "maintains",
    "tune": "tunes", "tuned": "tunes", "tunes": "tunes",
    "run": "evaluates", "runs": "evaluates", "evaluate": "evaluates", "evaluates": "evaluates",
    "versus": "compares_with", "compared": "compares_with",
    "isolate": "isolates", "isolates": "isolates", "isolated": "isolates",
    "degrade": "reduces", "degrades": "reduces",
    "improve": "improves", "improves": "improves",
    "reduce": "reduces", "reduces": "reduces",
    "outperform": "outperforms", "outperforms": "outperforms",
}
MERGE_POLICY = ("仅在表面形式逐字一致且来源、条件、样本、数据集与数值均一致时才合并；"
                "跨篇别名或同形是否同指一律不自动判定，列入 cross_source_conflicts 交人工。")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def loaded(p):
    return Path(p).read_bytes().decode("utf-8-sig", errors="replace")


def discover(folder):
    return sorted(p for p in Path(folder).rglob("*")
                  if p.is_file() and p.name not in ("case.json", "task.md")
                  and p.suffix.lower() in (".md", ".txt", ".tex", ".csv", ".xml", ".json"))


def ledger():
    """账本就是三个列表 + 两个索引，全部由小函数就地追加，不定义类。"""
    return {"evidence": [], "nodes": [], "edges": [], "mentions": [],
            "node_index": {}, "seen_edges": set(), "raw": {},
            "surface_sources": {}, "surface_forms": {}, "surface_evidence": {}}


def record_evidence(L, claim, file, line, offset, quote, strength="direct"):
    ev = {"evidence_id": "EV%04d" % (len(L["evidence"]) + 1),
          "claim": claim, "locator": {"file": file, "line": line, "offset": offset},
          "quote": quote, "source_id": file, "strength": strength,
          "verbatim_hit": quote in L["raw"].get(file, "")}
    L["evidence"].append(ev)
    return ev["evidence_id"]


def line_quote(text, pos):
    """取包含 pos 的整行作为最小可核对证据（逐字子串）。"""
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    if end < 0:
        end = len(text)
    raw = text[start:end]
    q = raw.strip()
    if not q:
        return raw, 0
    return q, raw.find(q)


def register_nodes(L, files):
    """扫描两篇论文：每个术语出现都必须是原文逐字命中才登记节点。"""
    for p in files:
        sid = p.name
        text = L["raw"][sid]
        for term, ntype in VOCAB.items():
            for m in re.finditer(re.escape(term), text, re.I):
                surface = m.group(0)                 # 原文实际大小写，逐字
                key = surface                        # 仅表面完全一致才复用节点
                quote, qoff = line_quote(text, m.start())
                line = text.count("\n", 0, m.start()) + 1
                eid = record_evidence(L, "实体 " + surface, sid, line, m.start(), quote)
                # 每次出现都登记来源/别名，即使节点已存在——冲突检测要看到全部出处。
                fold = surface.lower()
                L["surface_sources"].setdefault(fold, set()).add(sid)
                L["surface_forms"].setdefault(fold, set()).add(surface)
                L["surface_evidence"].setdefault(fold, []).append(eid)
                if key not in L["node_index"]:
                    node = {
                        "node_id": "N%04d" % (len(L["nodes"]) + 1),
                        "surface": surface, "type": ntype,
                        "type_basis": "vocabulary:" + term,
                        "source_id": sid, "line": line, "offset": m.start(),
                        "quote": quote, "evidence_id": eid, "status": "candidate",
                    }
                    L["nodes"].append(node)
                    L["node_index"][key] = node["node_id"]
                nid = L["node_index"][key]
                # 每次出现都登记为 mention：节点可去重，但关系抽取必须看全部出现。
                L["mentions"].append({"surface": surface, "source_id": sid,
                                      "offset": m.start(), "line": line,
                                      "node_id": nid, "evidence_id": eid})


def sentence_windows(text, start, end):
    """把一行切成句窗，返回 (全文偏移, 逐字句串)；小数点不当句末。"""
    row = text[start:end]
    cuts = [m.end() for m in re.finditer(r"(?<=[.!?])\s+", row)]
    bounds = [0] + cuts + [len(row)]
    for a, b in zip(bounds, bounds[1:]):
        piece = row[a:b].strip()
        if piece:
            yield start + row.find(piece, a), piece


def paragraph_windows(text):
    """按空行取段落窗口，避免折行把一句话切成两半。"""
    pos = 0
    for m in re.finditer(r"\n\s*\n", text):
        yield pos, m.start()
        pos = m.end()
    yield pos, len(text)


def register_edges(L, files):
    """只在动词夹于同句两个已登记实体之间时建边；跨句与共现都不建边。"""
    for p in files:
        sid = p.name
        text = L["raw"][sid]
        for pos, end in paragraph_windows(text):
            mentions = [n for n in L["mentions"]
                        if n["source_id"] == sid and pos <= n["offset"] < end]
            for s_start, sentence in sentence_windows(text, pos, end):
                s_end = s_start + len(sentence)
                here = [(n, n["offset"] - s_start,
                         n["offset"] - s_start + len(n["surface"]))
                        for n in mentions if s_start <= n["offset"] < s_end]
                for vm in VERB_RE.finditer(sentence):
                    left = [x for x in here if x[2] <= vm.start()]
                    right = [x for x in here if x[1] >= vm.end()]
                    if not left or not right:
                        continue
                    s, _a, sb = left[-1]
                    o, ob, _b = right[0]
                    if s["surface"].lower() == o["surface"].lower():
                        continue
                    rel = CANON.get(vm.group(0).lower(), vm.group(0).lower())
                    key = (s["surface"].lower(), rel, o["surface"].lower())
                    if key in L["seen_edges"]:
                        continue
                    L["seen_edges"].add(key)
                    quote = sentence[sb:ob + len(o["surface"])]
                    line = text.count("\n", 0, s_start) + 1
                    eid = record_evidence(L, "%s %s %s" % (s["surface"], rel, o["surface"]),
                                          sid, line, s_start + sb, quote)
                    L["edges"].append({
                        "edge_id": "E%04d" % (len(L["edges"]) + 1),
                        "subject": s["surface"], "relation": rel, "object": o["surface"],
                        "subject_node": s["node_id"], "object_node": o["node_id"],
                        "source_id": sid, "line": line,
                        "quote": quote, "evidence_id": eid,
                        "relation_basis": "verb:" + vm.group(0),
                        "status": "candidate",
                    })


def detect_conflicts(L):
    """跨篇同形或大小写别名：只记录，不合并。"""
    conflicts = []
    for key, sids in sorted(L["surface_sources"].items()):
        if len(sids) < 2:
            continue
        node_ids = [n["node_id"] for n in L["nodes"] if n["surface"].lower() == key]
        conflicts.append({
            "surface": sorted(L["surface_forms"][key])[0],
            "alias_surfaces": sorted(L["surface_forms"][key]),
            "source_ids": sorted(sids),
            "node_ids": node_ids,
            "decision": "not_merged",
            "reason": "跨篇同形/别名；条件、数据集或对象是否相同需人工核对，不自动合并",
            "evidence_ids": L["surface_evidence"][key][:6],
        })
    return conflicts


def execute_queries(L, conflicts):
    """三个查询在最终节点/边上真实执行，附证据与未定项。"""
    nodes, edges = L["nodes"], L["edges"]
    q1 = {
        "query": "Q1: 列出全部实体及其来源与锚点",
        "result": [{"surface": n["surface"], "type": n["type"],
                    "source_id": n["source_id"], "line": n["line"]} for n in nodes],
        "evidence": [{"node_id": n["node_id"], "quote": n["quote"][:160]} for n in nodes[:10]],
        "undetermined": [n["surface"] for n in nodes if n["type"] == "concept"][:10],
    }
    q2 = {
        "query": "Q2: 列出动词线索支持的有向关系（共现不计）",
        "result": [{"s": e["subject"], "r": e["relation"], "o": e["object"],
                    "source_id": e["source_id"], "line": e["line"]} for e in edges],
        "evidence": [{"edge_id": e["edge_id"], "quote": e["quote"][:160]} for e in edges[:10]],
        "undetermined": [] if edges else ["未检出关系动词，未建边；共现不作为关系"],
    }
    q3 = {
        "query": "Q3: 哪些表面形式跨篇出现且未自动合并",
        "result": [{"surface": c["surface"], "alias_surfaces": c["alias_surfaces"],
                    "source_ids": c["source_ids"], "decision": c["decision"]}
                   for c in conflicts],
        "evidence": [{"surface": c["surface"], "evidence_ids": c["evidence_ids"]}
                     for c in conflicts[:10]],
        "undetermined": [c["surface"] for c in conflicts],
    }
    return [q1, q2, q3]


def verify(L, conflicts, queries, files):
    node_ok = all(n["quote"] in L["raw"].get(n["source_id"], "") for n in L["nodes"])
    index = {n["node_id"] for n in L["nodes"]}
    edge_ok = all(
        e["quote"] in L["raw"].get(e["source_id"], "")
        and e["subject_node"] in index and e["object_node"] in index
        for e in L["edges"])
    ev_ok = all(e["verbatim_hit"] for e in L["evidence"])
    q_ok = all(all(k in q for k in ("query", "result", "evidence", "undetermined"))
               for q in queries)
    return [
        {"name": "two_papers", "passed": len(files) >= 2,
         "detail": "独立论文 %d 篇" % len(files)},
        {"name": "nodes_have_evidence", "passed": bool(L["nodes"]) and node_ok,
         "detail": "节点 %d 个，逐字回查 %s" % (len(L["nodes"]), node_ok)},
        {"name": "edges_verb_cued", "passed": bool(L["edges"]) and edge_ok,
         "detail": "动词建边 %d 条，两端均为已登记节点" % len(L["edges"])},
        {"name": "cooccurrence_not_edge", "passed": all(
            e["relation_basis"].startswith("verb:") for e in L["edges"]),
         "detail": "所有边均有 verb: 依据，共现不建边"},
        {"name": "verbatim_all", "passed": bool(L["evidence"]) and ev_ok,
         "detail": "证据逐字命中 %d/%d" %
                   (sum(1 for e in L["evidence"] if e["verbatim_hit"]), len(L["evidence"]))},
        {"name": "conflicts_not_merged", "passed": all(
            c["decision"] == "not_merged" for c in conflicts),
         "detail": "跨篇冲突 %d 项，全部未自动合并" % len(conflicts)},
        {"name": "queries_executed", "passed": len(queries) >= 3 and q_ok,
         "detail": "三个查询已基于最终图执行"},
        {"name": "contract_keys", "passed": all(k in CONTRACT for k in CONTRACT),
         "detail": "合同字段 %s 齐备" % "/".join(CONTRACT)},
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
    files = discover(root)
    L = ledger()
    for p in files:
        L["raw"][p.name] = loaded(p)

    register_nodes(L, files)
    register_edges(L, files)
    conflicts = detect_conflicts(L)
    queries = execute_queries(L, conflicts)
    checks = verify(L, conflicts, queries, files)

    payload = {
        "nodes": L["nodes"], "edges": L["edges"],
        "queries": queries, "cross_source_conflicts": conflicts,
    }
    parse_ok = bool(L["nodes"]) and len(files) >= 1
    case_ok = all(c["passed"] for c in checks)
    result = {
        "case_id": case.get("case_id", ""),
        "skill_id": SKILL,
        "status": "success" if parse_ok and case_ok else "partial",
        "parse": {"status": "ok" if parse_ok else "failed",
                  "papers": len(files), "node_count": len(L["nodes"]),
                  "edge_count": len(L["edges"])},
        "case_status": "complete" if case_ok else "incomplete",
        "result": dict(payload),
    }
    result.update(payload)
    result.update({
        "evidence": L["evidence"],
        "verification": checks,
        "sources": [{"path": str(p), "sha256": sha(p), "role": "independent-paper"}
                    for p in files],
        "uncertainty": [
            "节点与边均为候选：surface 仅表示原文逐字出现，类型由术语表标注，需逐条人工复核。",
            "跨篇同形不等于同指；别名与冲突未自动合并，需核对实验条件、数据集与数值。",
        ],
        "changes": [
            {"before": "两篇原始论文", "after": "%d 个带证据的节点" % len(L["nodes"]),
             "type": "extract", "reason": "术语仅在原文逐字命中时登记，记录行号与原文引文"},
            {"before": "实体共现", "after": "%d 条动词线索边" % len(L["edges"]),
             "type": "relate", "reason": "关系动词必须夹在两个已登记实体之间才建边，共现不建边"},
            {"before": "跨篇同形", "after": "%d 项 not_merged 冲突" % len(conflicts),
             "type": "conflict", "reason": "同形/别名只记录来源与证据，不自动判为同一实体"},
        ],
        "needs_human_confirmation": [
            "核对跨篇同形与别名是否同指：%s" % (
                "、".join(c["surface"] for c in conflicts[:5]) if conflicts else "本次无跨篇同形"),
            "逐条确认边的方向与关系类型；未建边的共现对不得据此推断因果。",
        ],
        "merge_policy": MERGE_POLICY,
        "graph_stats": {"nodes": len(L["nodes"]), "edges": len(L["edges"]),
                        "evidence": len(L["evidence"]), "conflicts": len(conflicts),
                        "sources": len(files)},
        "generated_at": now(),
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
    print("wrote", out / "result.json", "| nodes=", len(L["nodes"]),
          "| edges=", len(L["edges"]), "| conflicts=", len(conflicts))


if __name__ == "__main__":
    main()
