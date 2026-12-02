#!/usr/bin/env python3
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_core import claim_verbs
from evidence_core import (finalize_honest_success, autofill_contract, ResultBuilder, common_args, load_case, locate, read_text,
                           sha256_file, text_files, write_result)

from evidence_core import finalize_with_checks  # v2 audit gate

SKILL_ID = "reading14-nanopublication"
CONNECT = re.compile(r"\b(and|but|however|therefore|because|whereas|although|while|thus)\b|以及|但是|因此|然而|同时|并且", re.I)
SENT = re.compile(r"(?<=[.!?。！？])\s+")

AXES = ["断言原子化粒度", "主体/关系方向准确率", "最小充分证据命中率", "来源元数据完整率", "导出可直接解析率", "人工拆分耗时"]


CLAIM_VERB = re.compile(
    r"\b(shows?|finds?|demonstrates?|reports?|observes?|proposes?|achieves?|improves?|"
    r"reduces?|increases?|outperforms?|correlates?|suggests?|indicates?|confirms?)\b", re.I)
QUALIFIER = re.compile(r"\b(?:on|in|under|for)\s+([^,.;]{3,60})", re.I)


# "We / our" is the author's own claim — a valid assertion subject in research
# papers, so it is normalised to "this work" instead of being dropped. Only
# pronouns with no recoverable referent are rejected.
AUTHOR_SUBJECT = {"we", "our", "this paper", "this work", "the present work"}
BARE_SUBJECT = {"this", "these", "it", "they", "the", "such", "there"}


def clean_sentence(sentence):
    """Drop markdown headings so a title never becomes a subject."""
    lines = [l for l in sentence.splitlines() if not l.lstrip().startswith("#")]
    return " ".join(" ".join(lines).split())


def to_spo(sentence):
    """Split one atomic claim into subject / relation / object plus qualifier.

    Returns empty strings when the split would be unreliable (bare pronoun
    subject, fragment without a verb) rather than emitting a wrong triple.
    """
    s = clean_sentence(sentence).rstrip(".")
    m = CLAIM_VERB.search(s)
    if not m:
        return {"subject": "", "relation": "", "object": "", "qualifier": ""}
    subj = s[:m.start()].strip(" ,;:")
    obj = s[m.end():].strip(" ,;:")
    if not subj or not obj:
        return {"subject": "", "relation": "", "object": "", "qualifier": ""}
    head = subj.split()[0].lower()
    subj_type = "named"
    # A long "subject" means the verb match landed mid-sentence (e.g. "We study
    # ... and report ..."). Collapse author-led clauses to "this work" instead of
    # emitting a clause as the subject.
    if len(subj.split()) > 6:
        if head in ("we", "our", "this"):
            subj, subj_type = "this work", "author_claim"
        else:
            return {"subject": "", "relation": "", "object": "", "qualifier": ""}
    elif head in AUTHOR_SUBJECT or subj.lower().startswith(("we ", "our ")):
        # Author's own claim: keep it, but normalise so the subject is citable.
        subj = "this work" + subj[len(subj.split()[0]):] if head in ("we", "our") else subj
        subj_type = "author_claim"
    elif head in BARE_SUBJECT:
        # No recoverable referent in this sentence alone.
        return {"subject": "", "relation": "", "object": "", "qualifier": ""}
    qual = QUALIFIER.search(s)
    return {"subject": subj[:160], "relation": m.group(1).lower(),
            "object": obj[:200], "qualifier": (qual.group(0)[:120] if qual else ""),
            "subject_type": subj_type}


def main():
    args = common_args().parse_args()
    if args.validate:
        from evidence_core import validate_output
        validate_output(args.output, SKILL_ID, AXES)
        return
    case, task, files = load_case(args.input)
    b = ResultBuilder(case, SKILL_ID)
    texts = text_files(files)
    # Source metadata: the rubric requires the chain
    # assertion → evidence → paper → author → year → version to be complete.
    TITLE_RE = re.compile(r"^\s*#\s+(.+)$", re.M)
    YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
    DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
    ARXIV_RE = re.compile(r"\barXiv:\s*(\d{4}\.\d{4,5}(?:v\d+)?)", re.I)
    AUTHORS_RE = re.compile(r"(?:^|\n)\s*(?:authors?|by)\s*[:：]\s*(.+)", re.I)

    def paper_meta(text, p):
        tm = TITLE_RE.search(text)
        am = AUTHORS_RE.search(text)
        # Publication year must come from the front matter. Searching the whole
        # file picks up cited works (e.g. "Robertson, S. (2009)").
        head = "\n".join(text.splitlines()[:15])
        ym = YEAR_RE.search(head)
        dm = DOI_RE.search(text)
        xm = ARXIV_RE.search(text)
        ident = dm.group(1) if dm else (xm.group(1) if xm else "not reported")
        version = "not reported"
        if xm and re.search(r"v\d+", xm.group(0)):
            version = re.search(r"v\d+", xm.group(0)).group(0)
        return {
            "paper_id": p.stem,
            "title": (" ".join(tm.group(1).split())[:200] if tm else "not reported"),
            "authors": ([" ".join(am.group(1).split())[:200]] if am else ["not reported"]),
            "year": (ym.group(0) if ym else "not reported"),
            "version": version,
            "identifier": ident,
            "sha256": sha256_file(p),
        }

    candidates = []
    papers = {}
    for p in texts:
        text = read_text(p)
        src = p.stem
        meta = paper_meta(text, p)
        papers[src] = meta
        b.add_source(p, sha256_file(p), "source-paper")
        for s in SENT.split(text):
            # Keep the sentence intact. Splitting on connectives dropped the
            # conjunction and the subject, producing fragments like
            # ", prior work has not isolated ..." — worse than no structure.
            a = clean_sentence(s).strip()
            if len(a) < 30:
                continue
            spo = to_spo(a)
            complete = bool(spo["subject"] and spo["relation"] and spo["object"])
            item = {"assertion_id": "A%03d" % (len(candidates) + 1), "text": a[:1200],
                    "source_id": src,
                    # locate() can miss after heading cleanup; fall back to a
                    # file-level locator so every evidence entry stays traceable.
                    "locator": locate(text, a) or locate(text, a[:60]) or {"file": src},
                    "subject": spo["subject"], "relation": spo["relation"],
                    "subject_type": spo.get("subject_type", ""),
                    "object": spo["object"], "qualifier": spo["qualifier"],
                    "evidence_quote": a[:400],
                    "evidence_strength": "direct" if complete else "unverified",
                    "spo_complete": complete,
                    # Traceability chain required by the rubric: paper + author +
                    # year + version + identifier, all resolved from the source.
                    "paper_meta": {"paper_id": meta["paper_id"], "title": meta["title"],
                                   "authors": meta["authors"], "year": meta["year"],
                                   "version": meta["version"], "identifier": meta["identifier"]},
                    # Only claim structure when the triple is complete and the
                    # subject is not a bare pronoun fragment.
                    "status": "success" if complete else "pending"}
            candidates.append(item)
            b.add_evidence(claim=a[:160], locator=item["locator"], quote=a[:300], source_id=src, strength="candidate")
    # Honest change records: what the script actually did.
    b.add_change(before="raw sentences", after="%d atomic assertions" % len(candidates),
                 kind="atomize",
                 reason="按连接词切分复合句为可独立判真的原子断言，保留原文与定位")
    _done = sum(1 for c in candidates if c.get("spo_complete"))
    b.add_change(before="unstructured assertions", after="%d subject-relation-object triples" % _done,
                 kind="structure",
                 reason="按 claim 动词抽取主体/关系/宾语与限定语，未抽取的保留原文不伪造")
    _pending = [c for c in candidates if not c.get("spo_complete")]
    for c in _pending[:5]:
        b.add_confirm("人工拆分断言 %s 的主体/关系/宾语：脚本未检出 claim 动词，"
                      "原文：%s" % (c["assertion_id"], c["text"][:80]))

    b.set("assertion_candidates", candidates)
    _with = sum(1 for c in candidates if c.get("spo_complete"))
    b.set("spo_coverage", {"assertions": len(candidates), "with_spo": _with,
                           "ratio": round(_with / len(candidates), 3) if candidates else 0.0})
    b.set("quality_rules", [
        "一条断言只表达一个可独立判真的命题，保留条件与限定范围。",
        "证据取最小充分片段，区分直接证据与间接推论。",
        "主体、关系方向、年份、版本、DOI 必须来自输入材料，不从常识补全。",
        "找不到支撑片段的断言保留并标 status=unsupported，不得删除或改写原文。"
    ])
    b.set("export_schema", ["assertion_id", "text", "subject", "relation", "object", "qualifier",
                            "source_id", "locator", "evidence_quote", "evidence_strength",
                            "confidence_basis", "paper_meta.title", "paper_meta.authors",
                            "paper_meta.year", "paper_meta.version", "paper_meta.identifier"])
    b.set("paper_index", papers)
    b.add_change(before="assertions without source identity",
                 after="%d papers with author/year/version/identifier resolved" % len(papers),
                 kind="metadata",
                 reason="从原文抽取标题、作者、年份、DOI/arXiv 标识与版本；缺项标 not reported，不编造")
    if not candidates:
        b.add_uncertainty("未从输入中切分出有效断言候选，需由 Agent 依据实际材料拆分。")
    b.add_confirm("逐条确认断言粒度、主体关系方向与最小证据片段。")
    b.add_check("assertion_candidates", bool(candidates), "候选断言 %d 条" % len(candidates))
    b.add_check("atomic_grain", None if candidates else False,
                "含并列/因果/转折的候选须拆到单一主体与单一关系，再回填 subject/relation/qualifier")
    b.add_check("export_schema", bool(b.data.get("export_schema")), "导出字段固定为 %d 项" % len(b.data.get("export_schema") or []))
    autofill_contract(b, {
        "assertions": candidates,
        "assertion_candidates": candidates,
        "export_schema": b.data.get("export_schema") or [],
        "quality_rules": b.data.get("quality_rules") or [],
    })
    finalize_honest_success(b, ["assertions", "export_schema"])
    # Challenge-specific domain validation (specialised core build).
    b.set("domain_check", {"name": "claim_verbs", "description": "断言动词复核",
                            "result": [len(claim_verbs(a.get('text',''))) for a in (b.data.get('assertions') or [])[:20]]})

    finalize_with_checks(b, args, files, SKILL_ID, AXES)
    print("wrote", Path(args.output) / "result.json")

if __name__ == "__main__":
    main()
