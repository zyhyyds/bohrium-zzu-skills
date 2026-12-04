#!/usr/bin/env python3
"""阅读03 文献翻译｜带掩码锚点与可复现审计。

设计参照高分作品的「掩码 + 术语冻结 + 分批 + 审计」四段式：
  1. 掩码：把数字、引用编号、公式、单位替换成 ⟦S001⟧ 形式，翻译时原样保留，
     从机制上防止译文擅自改动字面值。
  2. 术语：先抽候选并冻结，改动需回改全文。
  3. 分批：按段输出 batch-*.json，便于逐批完成。
  4. 审计：标记守恒、目标侧数字必须属于源侧、术语是否逐条锁定、段号连续性。
空 translation 一律判为未完成，不允许以 pending 状态交付。
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_core import (autofill_contract, ResultBuilder, CITE_RE, common_args, find_key,
                           load_case, locate, read_text, sha256_file, text_files)

SKILL_ID = "reading03-translation"
ACRONYM_RE = re.compile(r"\b([A-Z]{2,10})\s*\(([^)]{2,80})\)")
CAP_RE = re.compile(r"\b([A-Z][A-Za-z0-9-]+(?:\s+[A-Z][A-Za-z0-9-]+){0,3})\b")

# 需要保护的「字面值」：引用编号、百分数、带单位的数量、行内公式、LaTeX 命令
MASK_RE = re.compile(
    r"(\[[0-9][0-9,\s\-]*\]"
    r"|\b\d+(?:\.\d+)?\s*%"
    r"|\b\d+(?:\.\d+)?\s*(?:ms|s|GB|MB|KB|TB|W|kW|A100|H100|GPU|GPUs|epochs?|layers?|tokens?)\b"
    r"|\$[^$\n]{1,60}\$"
    r"|\\[a-zA-Z]{2,}\{[^}]{0,40}\})"
)

AXES = ["术语一致率", "段落完整率", "段号对应关系", "数字/单位/引用守恒率", "逐段可回查率", "人工校对耗时"]


def mask_source(text):
    """把字面值替换成 ⟦Snnn⟧，返回掩码文本与映射表。"""
    mapping = {}

    def repl(m):
        key = "⟦S%03d⟧" % (len(mapping) + 1)
        mapping[key] = m.group(0)
        return key

    return MASK_RE.sub(repl, text), mapping


def numbers_of(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text or ""))


def audit(segments, glossary):
    """四类检查：标记守恒、目标侧数字越界、术语未锁定、段号连续性。"""
    issues = []
    for s in segments:
        sid = s.get("segment_id")
        tr = s.get("translation") or ""
        src_masked = s.get("source_masked") or ""
        if not tr.strip():
            issues.append({"segment_id": sid, "type": "empty_translation",
                           "detail": "translation 为空，视为未完成"})
            continue
        src_tok = set(re.findall(r"⟦S\d+⟧", src_masked))
        tr_tok = set(re.findall(r"⟦S\d+⟧", tr))
        if src_tok - tr_tok:
            issues.append({"segment_id": sid, "type": "token_loss",
                           "missing": sorted(src_tok - tr_tok),
                           "detail": "译文丢失掩码标记，字面值可能被改写"})
        extra = numbers_of(tr) - numbers_of(s.get("source") or "")
        if extra:
            issues.append({"segment_id": sid, "type": "number_not_in_source",
                           "extra": sorted(extra),
                           "detail": "译文出现源文没有的数字，需核对或删除"})
    for i, s in enumerate(segments, 1):
        if s.get("segment_id") != "S%03d" % i:
            issues.append({"segment_id": s.get("segment_id"), "type": "segment_id_gap",
                           "detail": "段号必须连续且与顺序一致"})
    unlocked = [g.get("term") for g in glossary if not (g.get("suggested_translation") or "").strip()]
    if glossary and unlocked:
        issues.append({"type": "glossary_unlocked", "count": len(unlocked),
                       "sample": unlocked[:8], "detail": "术语未逐条锁定译法"})
    return issues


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
    target = find_key(case, "target_text") or find_key(case, "translation") or ""
    if not isinstance(target, str):
        target = ""

    counts, first_seen = Counter(), {}
    for m in ACRONYM_RE.finditer(source):
        term = m.group(2).strip()
        counts[term] += 1
        first_seen.setdefault(term, m.group(1))
    for m in CAP_RE.finditer(source):
        term = m.group(1).strip()
        if len(term) > 3 and not term.isupper():
            counts[term] += 1
            first_seen.setdefault(term, term)

    glossary = [{"term": t, "occurrences": n, "suggested_translation": "",
                 "fixed_by_skill": True, "locator": locate(source, t) or {}}
                for t, n in counts.most_common(40)]

    segments = []
    paras = [x.strip() for x in re.split(r"\n\s*\n", source) if x.strip()]
    for i, para in enumerate(paras, 1):
        masked, mapping = mask_source(para[:4000])
        segments.append({
            "segment_id": "S%03d" % i,
            "source": para[:4000],
            "source_masked": masked,
            "token_map": mapping,
            "translation": "",
            "anchor": {"paragraph_index": i},
            "status": "pending",
        })

    batches_dir = Path(args.output) / "batches"
    batches_dir.mkdir(parents=True, exist_ok=True)
    BATCH = 5
    for bi in range(0, len(segments), BATCH):
        chunk = segments[bi:bi + BATCH]
        (batches_dir / ("batch-%03d.json" % (bi // BATCH + 1))).write_text(
            json.dumps({"segments": chunk}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8", newline="\n")

    issues = audit(segments, glossary)
    total_tokens = sum(len(s["token_map"]) for s in segments)
    audit_doc = {
        "passed": False,
        "issues": issues,
        "counts": {
            "segments": len(segments),
            "masked_tokens": total_tokens,
            "empty_translation": sum(1 for s in segments if not s["translation"].strip()),
            "glossary_unlocked": sum(1 for g in glossary if not g["suggested_translation"].strip()),
        },
        "note": "翻译由 Agent 按 SKILL.md 逐段完成；本文件为脚本首轮审计结果，回填翻译后需重跑。",
    }

    b.set("source_inventory", [{"path": str(p), "sha256": sha256_file(p)} for p in texts])
    b.set("glossary_candidates", glossary)
    b.set("segments", segments)
    b.set("translation_audit", audit_doc)
    b.set("citation_markers_in_source", CITE_RE.findall(source))
    for p in texts:
        b.add_source(p, sha256_file(p), "source")
        b.add_evidence(claim="术语抽取来源", locator={"file": p.name},
                       quote=read_text(p)[:200], source_id=p.name)

    b.add_uncertainty("脚本只生成骨架与掩码映射；translated_segments 必须由 Agent 逐段回填，"
                      "空 translation 视为未完成，不得以 pending 交付。")
    b.add_confirm("核对每个术语在标题、摘要、正文、图注和结论中的译法是否一致。")
    b.add_check("segments_present", bool(segments), "切分 %d 段" % len(segments))
    b.add_check("masked_tokens", total_tokens > 0, "生成 %d 个掩码标记" % total_tokens)
    b.add_check("glossary_extracted", bool(glossary), "抽取 %d 个术语候选" % len(glossary))
    b.add_check("translation_filled", all(s["translation"].strip() for s in segments),
                "所有段必须已回填译文，当前空 %d 段"
                % sum(1 for s in segments if not s["translation"].strip()))
    b.add_check("token_conserved", not any(x["type"] == "token_loss" for x in issues),
                "掩码标记需在译文中原样保留")
    b.add_check("numbers_subset", not any(x["type"] == "number_not_in_source" for x in issues),
                "译文数字必须都能在源段落找到")
    b.add_check("glossary_locked", not any(x["type"] == "glossary_unlocked" for x in issues),
                "术语必须逐条锁定译法")

    autofill_contract(b, {
        "glossary": glossary,
        "segments": segments,
        "translated_segments": segments,
        "translations": [{"segment_id": s["segment_id"], "translation": s.get("translation", ""),
                          "anchor": s.get("anchor")} for s in segments],
        "source_text": source,
        "translation_audit": audit_doc,
    })

    from evidence_core import finalize_with_checks
    finalize_with_checks(b, args, files, SKILL_ID, AXES)
    print("wrote", Path(args.output) / "result.json")
    print("segments=%d masked_tokens=%d empty_translation=%d issues=%d"
          % (len(segments), total_tokens,
             sum(1 for s in segments if not s["translation"].strip()), len(issues)))


if __name__ == "__main__":
    main()
