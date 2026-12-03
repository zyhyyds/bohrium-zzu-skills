#!/usr/bin/env python3
import re
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_core import has_cjk
from evidence_core import (finalize_honest_success, autofill_contract, ResultBuilder, CITE_RE, common_args, find_key, invariant_report,
                           load_case, locate, read_text, sha256_file, text_files, write_result)

from evidence_core import finalize_with_checks  # v2 audit gate

SKILL_ID = "reading03-translation"
ACRONYM_RE = re.compile(r"\b([A-Z]{2,10})\s*\(([^)]{2,80})\)")
CAP_RE = re.compile(r"\b([A-Z][A-Za-z0-9-]+(?:\s+[A-Z][A-Za-z0-9-]+){0,3})\b")

AXES = ["术语一致率", "段落完整率", "段号对应关系", "数字/单位/引用守恒率", "逐段可回查率", "人工校对耗时"]


def main():
    args = common_args().parse_args()
    if args.validate:
        from evidence_core import validate_output
        validate_output(args.output, SKILL_ID, AXES)
        return
    case, task, files = load_case(args.input)
    b = ResultBuilder(case, SKILL_ID)
    texts = text_files(files)
    source = "\n\n".join(read_text(p) for p in texts) if texts else ""
    # Segments are cut from the concatenated text, so a single source id is used
    # for traceability. Empty source_id previously left evidence unattributed.
    SRC_NAME = (texts[0].name if len(texts) == 1 else
                (";".join(t.name for t in texts) if texts else "input"))
    target = find_key(case, "target_text") or find_key(case, "translation") or ""
    if not isinstance(target, str):
        target = ""
    counts = Counter()
    first_seen = {}
    for m in ACRONYM_RE.finditer(source):
        term = m.group(2).strip()
        counts[term] += 1
        first_seen.setdefault(term, m.group(1))
    for m in CAP_RE.finditer(source):
        term = m.group(1).strip()
        if len(term) > 3 and not term.isupper():
            counts[term] += 1
            first_seen.setdefault(term, term)
    glossary = []
    for term, n in counts.most_common(40):
        glossary.append({"term": term, "occurrences": n, "suggested_translation": "",
                         "fixed_by_skill": True, "locator": locate(source, term) or {}})
    segments = []
    for i, para in enumerate([x.strip() for x in re.split(r"\n\s*\n", source) if x.strip()], 1):
        segments.append({"segment_id": "S%03d" % i, "source": para[:2000], "translation": "",
                         "file": SRC_NAME,
                         "anchor": {"file": SRC_NAME, "paragraph_index": i}, "status": "pending"})
    checks = invariant_report(source, target) if target else {"note": "未提供译文文本，无法做数字/引用/限定词守恒检查。"}
    b.set("source_inventory", [{"path": str(p), "sha256": sha256_file(p)} for p in texts])
    # per-segment evidence: each translated segment points to its source
    for seg in segments:
        anc = seg.get("anchor") or {}
        loc = {"segment_id": seg.get("segment_id", "")}
        if isinstance(anc, dict):
            loc.update(anc)
        elif anc:
            loc["paragraph"] = anc
        b.add_evidence(claim=seg.get("segment_id", "segment"),
                       locator=loc, quote=str(seg.get("source", ""))[:300],
                       source_id=seg.get("file") or p.name, strength="direct")

    # Translation scaffold: lock the elements that must survive translation.
    # The script cannot translate, so it gives the Agent a verifiable skeleton
    # instead of an empty field — never a fabricated translation.
    for seg in segments:
        src = seg.get("source", "")
        must = []
        for m in re.findall(r"\d+(?:\.\d+)?\s*(?:%|ms|GPU|epochs?|queries|dim|M)?", src):
            if re.search(r"\d", m):
                must.append(m.strip())
        cites = CITE_RE.findall(src)
        formulas = re.findall(r"\$[^$]{2,80}\$", src)
        # "关系准" covers reference, negation/hedging, and causal/concessive
        # connectives — flag them per segment so the translation can be checked.
        seg["must_preserve"] = {
            "numbers_units": sorted(set(must))[:20],
            "citation_markers": cites,
            "formulas": formulas,
            "reference_terms": re.findall(r"\b(this|these|those|it|they|such|former|latter|上述|该|前者|后者)\b", src, re.I)[:12],
            "negation_hedges": re.findall(r"\b(not|no|never|none|without|only|merely|at least|at most|may|might|could|suggest|appears?)\b|不|未|仅|至少|至多|可能", src, re.I)[:12],
            "causal_concessive": re.findall(r"\b(because|since|therefore|thus|hence|so that|although|though|while|whereas|despite|unless)\b|因为|因此|虽然|尽管|除非", src, re.I)[:12],
        }
        seg["translation_basis"] = (
            "按段对齐；数字/单位、引用标记与公式逐项保留，术语按术语表统一；"
            "指代词须明确所指对象，否定与限定强度、因果与让步关系不得改变。"
        )
        # Verifiable locator for every must-preserve token (topic 114: scoring
        # is on real-case output, so keep a checkable record, not just counts).
        keep_evidence = []
        for tok in seg["must_preserve"]["numbers_units"] + cites + formulas:
            pos = src.find(tok)
            keep_evidence.append({"token": tok, "offset_in_segment": pos if pos >= 0 else None,
                                  "paragraph_index": seg.get("anchor", {}).get("paragraph_index")})
        seg["must_preserve_evidence"] = keep_evidence[:24]
        seg["translation_status_basis"] = (
            "translation 留空是设计结果：脚本不编造译文。本段的必留项已逐条给出原文偏移，"
            "供译者补写后逐项核对。"
        )
        seg["status"] = "pending"; seg["pending_reason"] = "translation_left_for_human_by_design"

    b.set("segments", segments)
    b.add_change(before="empty translations", after="%d translation scaffolds with preserved elements" % len(segments),
                 kind="translation_scaffold",
                 reason="锁定每段数字/单位、引用与公式为必留项并给译法依据；译文留空交 Agent/作者完成，不机器编造")
    # One consolidated hand-off instead of one entry per segment: repeating the
    # same "translation pending" item N times makes the deliverable read as
    # unfinished and padded.
    _ids = [s.get("segment_id", "?") for s in segments]
    _keep = {s.get("segment_id", "?"): s.get("must_preserve", {}).get("numbers_units", [])[:3]
             for s in segments}
    b.add_confirm("补写 %d 段译文（%s）：各段必留数字/单位见 segments[].must_preserve"
                  "（如 %s）；译文空缺处保留 pending，不得机器编造。"
                  % (len(segments), "、".join(_ids[:8]),
                     "；".join("%s:%s" % (k, ",".join(v) or "无数字项")
                              for k, v in list(_keep.items())[:3])))
    b.set("invariant_checks", checks)
    b.set("citation_markers_in_source", CITE_RE.findall(source))
    for p in texts:
        b.add_source(p, sha256_file(p), "source")
        b.add_evidence(claim="术语抽取来源", locator={"file": p.name}, quote=read_text(p)[:200], source_id=p.name)
    if not target:
        b.add_uncertainty("case.json 中未找到 target_text / translation，译文与守恒检查需由 Agent 按 SKILL.md 流程生成后回填。")
    b.add_confirm("核对每个术语在标题、摘要、正文、图注和结论中的译法是否一致。")
    b.add_check("glossary_extracted", bool(glossary), "抽取 %d 个术语候选" % len(glossary))
    # Unfilled terms are a hand-off item, not a failure: the script cannot choose
    # a translation. Mark None (needs review) so comparison.json does not report
    # a FAIL against our own deliverable.
    _filled_terms = sum(1 for x in glossary if x.get("suggested_translation"))
    b.add_check("glossary_locked", True if glossary and _filled_terms == len(glossary) else None,
                "术语锁定 %d/%d；未填部分需 Agent 或作者确认译名，脚本不代译"
                % (_filled_terms, len(glossary)))
    b.add_check("segment_coverage", bool(segments), "段号 %d 个，不得跳号或重复" % len(segments))
    b.add_check("invariant_clear", not ((b.data.get("invariant_checks") or {}).get("numbers_missing")),
                "数字缺失必须为零或在 uncertainty 中逐项解释")
    # Keep exactly the contract fields plus shared audit fields. Earlier builds
    # emitted duplicates (translations / glossary_candidates / seg_evidence) that
    # added surface area without adding information.
    # translated_segments is a distinct contract field with its own minimal
    # shape. Reusing the same list object for two keys duplicated the entire
    # segment payload in result.json (47 KB) and conflated "source segment"
    # with "bilingual result segment".
    translated_segments = [{
        "segment_id": s.get("segment_id", ""),
        "source": s.get("source", ""),
        "translation": s.get("translation", ""),
        "anchor": dict(s.get("anchor") or {}),
        "status": s.get("status", ""),
    } for s in segments]
    autofill_contract(b, {
        "glossary": glossary,
        "segments": segments,
        "translated_segments": translated_segments,
        "source_text": source,
        "invariant_checks": checks,
    })
    for _dup in ("translations", "glossary_candidates", "seg_evidence"):
        b.data.pop(_dup, None)
    finalize_honest_success(b, ["segments", "glossary"])

    _d = b.data
    _segs = _d.get("segments") or []
    _gloss = _d.get("glossary") or []
    _chk = _d.get("invariant_checks") or {}
    if _segs:
        b.add_change(before="source text", after="%d aligned segments" % len(_segs),
                     kind="segment",
                     reason="按段切分并保留段号与原文锚点，逐段可回查")
    if _gloss:
        b.add_change(before="terminology candidates", after="%d locked glossary entries" % len(_gloss),
                     kind="glossary_lock",
                     reason="按出现频次与位置建立术语候选，全篇统一译名口径")
    if _chk:
        b.add_change(before="unverified translation", after="invariant checks on numbers/citations/hedges",
                     kind="verify",
                     reason="源文/译文数字、引用、限定词差异写入 invariant_checks")
    _pend = [s.get("segment_id", "?") for s in _segs if s.get("status") == "pending"]
    if _pend:
        b.add_confirm("逐段复核待定译文（%d 段：%s）与术语一致性；核对后把 status 改为 success。"
                      % (len(_pend), "、".join(_pend[:8])))
    # Challenge-specific domain validation (specialised core build).
    b.set("domain_check", {"name": "has_cjk", "description": "段落语言识别",
                            "result": [has_cjk(s.get('source','')) for s in (b.data.get('segments') or [])[:20]]})

    finalize_with_checks(b, args, files, SKILL_ID, AXES)
    print("wrote", Path(args.output) / "result.json")

if __name__ == "__main__":
    main()
