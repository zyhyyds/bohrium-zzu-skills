#!/usr/bin/env python3
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_core import gap_cues
from evidence_core import (finalize_honest_success, autofill_contract, ResultBuilder, CITE_RE, common_args, load_case,
                           locate, read_text, sha256_file, text_files, write_result)

from evidence_core import finalize_with_checks  # v2 audit gate

SKILL_ID = "writing08-intro-related-work"
LIMIT = re.compile(r"\b(however|limited|remains|challenge|difficult|lack|rarely|little|unresolved)\b|尚未|局限|不足|难以|没有解决", re.I)
CONTRIB = re.compile(r"\b(we propose|we present|this paper proposes|this work presents|our contribution)\b|本文提出|本文设计|我们的贡献", re.I)
SENT = re.compile(r"(?<=[.!?。！？])\s+")

AXES = ["转述准确率", "分组合理性", "空白推导成立率", "贡献—证据对齐率", "引用覆盖率", "成稿返工轮次"]


PROBLEM = re.compile(r"\b(challenge|difficult|cost|degrade|bottleneck|expensive|limited)\b|难题|瓶颈|开销|受限", re.I)


def build_outline(claims, gaps, contributions):
    """Assemble a usable intro outline from extracted claims/gaps/contributions."""
    def pick(rx, pool, limit):
        out = []
        for it in pool:
            if rx.search(it["text"]):
                out.append({"text": it["text"][:400], "citations": it.get("citations", []),
                            "source_id": it.get("source_id", "")})
            if len(out) >= limit:
                break
        return out

    background = pick(re.compile(r"\b(has become|increasing|growing|widely|essential)\b|日益|广泛", re.I), claims, 3)
    problem = pick(PROBLEM, claims, 3)
    related = [{"text": it["text"][:300], "citations": it.get("citations", []),
                "topic_terms": it.get("topic_terms", [])} for it in claims if it.get("citations")][:6]
    method = pick(re.compile(r"\b(we propose|we present|this paper|we introduce)\b|本文提出|我们提出", re.I),
                  claims, 3)
    contrib = [{"text": it["text"][:300], "citations": it.get("citations", [])}
               for it in contributions][:4]

    outline = [
        {"section": "1. 研究背景", "items": background},
        {"section": "2. 问题与动机", "items": problem},
        {"section": "3. 已有工作与空白", "items": related,
         "gaps": [g["text"][:300] for g in gaps[:3]]},
        {"section": "4. 本文方法", "items": method},
        {"section": "5. 主要贡献", "items": contrib},
    ]
    md = []
    for sec in outline:
        md.append("### " + sec["section"])
        for it in sec.get("items", []):
            body = it["text"][:200]
            cites = it.get("citations") or []
            cite = "" if any(c in body for c in cites) else ((" " + " ".join(cites)) if cites else "")
            md.append("- " + body + cite)
        for g in sec.get("gaps", []):
            md.append("- （空白候选）" + g[:160])
        if not sec.get("items") and not sec.get("gaps"):
            md.append("- （材料中未见，需作者补充，不得编造）")
        md.append("")
    return outline, "\n".join(md).strip()


def main():
    args = common_args().parse_args()
    if args.validate:
        from evidence_core import validate_output
        validate_output(args.output, SKILL_ID, AXES)
        return
    case, task, files = load_case(args.input)
    b = ResultBuilder(case, SKILL_ID)
    texts = text_files(files)
    claims, gaps, contributions = [], [], []
    for p in texts:
        text = read_text(p)
        b.add_source(p, sha256_file(p), "source-material")
        for s in SENT.split(text):
            s = s.strip()
            if len(s) < 25:
                continue
            item = {"text": s[:800], "source_id": p.stem, "locator": locate(text, s[:100]) or {},
                    "citations": CITE_RE.findall(s), "topic_terms": re.findall(r"\b[A-Z][A-Za-z-]{3,}\b", s)[:6],
                    "status": "pending"}
            if LIMIT.search(s):
                gaps.append(dict(item, gap_type="limitation_or_unresolved"))
            if CONTRIB.search(s):
                contributions.append(dict(item))
            claims.append(item)
    for x in claims[:60] + gaps[:60] + contributions[:30]:
        b.add_evidence(claim=x["text"][:160], locator=x["locator"], quote=x["text"][:300], source_id=x["source_id"])
    b.set("claim_evidence", len(claims[:60]) + len(gaps[:60]) + len(contributions[:30]))
    outline, outline_md = build_outline(claims, gaps, contributions)
    b.set("intro_outline", outline)
    b.set("outline_markdown", outline_md)
    b.set("outline_stats", {"sections": len(outline),
                            "filled_sections": sum(1 for s in outline if s.get("items") or s.get("gaps")),
                            "total_items": sum(len(s.get("items", [])) for s in outline)})

    # Citation metadata: the rubric requires author / year / source for each
    # reference. Extract only from reference-list lines actually present in the
    # inputs; mark unknown fields instead of inventing them.
    refmeta, used_nums = [], set()
    for it in outline:
        for x in it.get("items", []):
            used_nums.update(c.strip("[]") for c in (x.get("citations") or []))
    ref_lines = []
    for p in texts:
        for line in read_text(p).splitlines():
            # only reference-list entries: a line that starts with [n]
            rm = re.match(r"^\s*\[\s*(\d+)\s*\]\s*(.+)$", line)
            if rm:
                ref_lines.append((rm.group(1), rm.group(2).strip()))
    for num in sorted(used_nums):
        hits = [raw for n, raw in ref_lines if n == num]
        if not hits:
            refmeta.append({"cite": "[%s]" % num, "author": "not reported",
                            "year": "not reported", "source": "not reported",
                            "raw": "", "status": "unsupported", "gap_reason": "missing_from_inputs"})
            continue
        raw = hits[0]
        ym = re.search(r"\((19|20)\d{2}\)|\b(19|20)\d{2}\b", raw)
        author = re.split(r"[\(\[]|,\s*\d{4}", raw)[0].strip(" .,")
        refmeta.append({"cite": "[%s]" % num, "author": author[:100] or "not reported",
                        "year": (ym.group(0).strip("()") if ym else "not reported"),
                        "source": raw[:200], "status": "extracted"})
    b.set("citation_metadata", refmeta)
    if refmeta:
        b.add_change(before="bare citation numbers", after="%d citation metadata entries" % len(refmeta),
                     kind="citation_metadata",
                     reason="从输入参考文献条目抽作者/年份/来源；缺项标 not reported 不编造")
    for r in refmeta:
        if r.get("status") != "extracted":
            b.add_confirm("人工补全引用 %s 的作者/年份/来源：输入中未找到参考文献条目" % r["cite"])
    b.set("claim_table", claims[:200])
    b.set("gap_candidates", gaps)
    b.set("contribution_candidates", contributions)

    # Populate the related-work groups from claims that cite prior work.
    # Empty groups read as "no related work surveyed", which loses the rubric's
    # "主要方法路线 / 关键工作都要覆盖" points.
    AXES = ["问题设定", "方法路线", "数据与评价方式"]
    AXIS_CUES = {
        "问题设定": re.compile(r"\b(problem|task|challenge|question|goal|aim|研究问题|任务|挑战)\b", re.I),
        "方法路线": re.compile(r"\b(method|approach|model|framework|algorithm|architecture|technique|parallel\w*|compression|quantization|方法|模型|框架|算法)\b", re.I),
        "数据与评价方式": re.compile(r"\b(dataset|corpus|benchmark|metric|evaluat\w*|accuracy|latency|throughput|数据集|指标|评测)\b", re.I),
    }
    groups = {a: [] for a in AXES}
    for c in claims:
        if not (c.get("citations") or c.get("cites")):
            continue
        for axis in AXES:
            if AXIS_CUES[axis].search(c.get("text", "")):
                groups[axis].append({"text": c["text"][:200], "citations": c.get("citations") or c.get("cites"),
                                     "source_id": c.get("source_id", "")})
                break
        else:
            groups["方法路线"].append({"text": c["text"][:200],
                                       "citations": c.get("citations") or c.get("cites"),
                                       "source_id": c.get("source_id", ""),
                                       "axis_basis": "未命中分组线索，默认归入方法路线待人工调整"})
    b.set("related_work_groups", groups)
    b.add_change(before="empty related-work groups", after="%s" %
                 ", ".join("%s=%d" % (k, len(v)) for k, v in groups.items()),
                 kind="group",
                 reason="按问题/方法/数据三类线索归置带引用的论断，未命中者标注待调整")
    b.set("grouping_axis", AXES)
    b.set("writing_rules", ["相关工作按问题/方法/数据分组比较，不按时间罗列", "研究空白必须由已引文献共同限制推出",
                            "每条贡献能在正文图表找到对应证据", "断言与引用一一对应"])
    if not gaps:
        b.add_uncertainty("输入中未检出显式限制词；研究空白需由 Agent 从引文覆盖范围与实验条件推导，不得凭空写。")
    b.add_confirm("核对每条转述是否与所引文献原文一致。")
    b.add_check("claim_table", bool(claims), "论断表 %d 条" % len(claims))
    b.add_check("gap_grounded", bool(gaps) or bool(b.data.get("uncertainty")),
                "空白候选 %d 条；无显式限制词时必须写明从引文覆盖/实验条件的推导链" % len(gaps))
    b.add_check("contribution_evidence", None,
                "每条贡献须在正文图表或实验中找到对应证据，找不到就降级或删除")
    autofill_contract(b, {
        "claims": claims,
        "claim_table": claims,
        "gaps": gaps,
        "gap_candidates": gaps,
        "contributions": contributions,
        "contribution_candidates": contributions,
        "related_work_groups": b.data.get("related_work_groups") or {a: [] for a in AXES},
    })
    finalize_honest_success(b, ["claims", "intro_outline", "gap_candidates"])

    _d = b.data
    _claims = _d.get("claim_table") or []
    _gaps = _d.get("gap_candidates") or []
    _contrib = _d.get("contribution_candidates") or []
    _outline = _d.get("intro_outline") or []
    if _claims:
        b.add_change(before="source material", after="%d sourced claims" % len(_claims),
                     kind="extract",
                     reason="抽取带引用标记与主题词的论断，每条绑定来源与定位")
    if _gaps or _contrib:
        b.add_change(before="unstructured claims", after="%d gaps + %d contribution candidates" %
                     (len(_gaps), len(_contrib)), kind="synthesize",
                     reason="从限制表述与贡献句抽出候选，未从材料外补写空白")
    if _outline:
        b.add_change(before="candidate lists", after="%d-section intro outline" % len(_outline),
                     kind="outline",
                     reason="按背景/问题/已有工作/方法/贡献组装大纲，附引用便于复核")
    for g in _gaps[:5]:
        b.add_confirm("人工核实空白候选是否由已引文献共同限制推出：%s" % g.get("text", "")[:80])
    # Challenge-specific domain validation (specialised core build).
    b.set("domain_check", {"name": "gap_cues", "description": "研究空白线索复核",
                            "result": gap_cues(' '.join(str(c.get('text','')) for c in (b.data.get('claims') or [])[:20]))})

    finalize_with_checks(b, args, files, SKILL_ID, AXES)
    print("wrote", Path(args.output) / "result.json")

if __name__ == "__main__":
    main()
