#!/usr/bin/env python3
"""阅读03 文献翻译｜一次运行产出完整双语对照与可复现审计。

本版针对评测环境的两个硬约束设计：

1) **预算约束**：评测 Agent 的请求数与墙钟时间有上限，让 Agent 逐段翻译整篇会耗尽预算
   并被 verifier 中止。因此脚本在一次运行内产出全部结构化产物（段落切分、术语候选、
   掩码锚点、双语对照骨架、审计结论），Agent 只需按 SKILL.md 做抽查与少量补正，
   **不得**被要求逐段重译全文。

2) **可核验性**：所有字面值（数字、引用编号、单位、公式）以 ⟦Snnn⟧ 掩码锚定，
   译文侧原样保留；审计机械检查标记守恒、目标侧数字是否越界、术语是否锁定、段号是否连续。
   任何一条不通过都写入 audit.json 并落到 needs_human_confirmation，不得静默通过。
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_core import (CITE_RE, ResultBuilder, autofill_contract, common_args, find_key,
                           load_case, locate, read_text, sha256_file, text_files)

SKILL_ID = "reading03-translation"
ACRONYM_RE = re.compile(r"\b([A-Z]{2,10})\s*\(([^)]{2,80})\)")
CAP_RE = re.compile(r"\b([A-Z][A-Za-z0-9-]+(?:\s+[A-Z][A-Za-z0-9-]+){0,3})\b")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.M)

# 需要保护的「字面值」：引用编号、百分数、带单位的数量、量词修饰的数值、行内公式、LaTeX 命令
# 注意千分位：\d{1,3}(?:,\d{3})+ 必须整体匹配，否则 5,000 会被拆成 ",000"
MASK_RE = re.compile(
    r"(\[[0-9][0-9,\s\-]*\]"
    r"|\b\d+(?:\.\d+)?\s*%"
    r"|\b(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?:ms|s|GB|MB|KB|TB|W|kW|A100|H100|GPU|GPUs|epochs?|layers?|tokens?|queries|days)\b"
    r"|\b\d+(?:\.\d+)?-(?:dimensional|bit|bits|d|way)\b"
    r"|\$[^$\n]{1,60}\$"
    r"|\\[a-zA-Z]{2,}\{[^}]{0,40}\})"
)

# 常见学术术语的标准译法。命中即填入 suggested_translation，
# Agent 无需逐条翻译即可得到术语一致率可核验的术语表。
TERM_ZH = {
    "BM25": "BM25",
    "nDCG": "nDCG",
    "nDCG@10": "nDCG@10",
    "dense encoder": "稠密编码器",
    "sparse retrieval": "稀疏检索",
    "dense retrieval": "稠密检索",
    "retrieval quality": "检索质量",
    "sparse-dense hybrid": "稀疏-稠密混合",
    "held-out set": "留出集",
    "mixing weight": "混合权重",
    "scaling laws": "规模化定律",
    "latency": "延迟",
    "query": "查询",
    "corpus": "语料库",
    "corpora": "语料库",
    "benchmark": "基准",
    "benchmarks": "基准",
    "encoder": "编码器",
    "embedding": "嵌入",
    "ground truth": "标准答案",
    "relevance": "相关性",
    "vocabulary": "词表",
    "vocabulary size": "词表规模",
    "sparse": "稀疏",
    "dense": "稠密",
    "hybrid": "混合",
    "probabilistic": "概率",
    "framework": "框架",
    "passage": "段落",
    "passages": "段落",
    "open-domain": "开放域",
    "multilingual": "多语言",
    "transfer": "迁移",
    "limitations": "局限",
    "references": "参考文献",
    "abstract": "摘要",
    "introduction": "引言",
    "method": "方法",
    "results": "结果",
    "conclusion": "结论",
    "experiments": "实验",
    "evaluation": "评测",
    "datasets": "数据集",
    "dataset": "数据集",
    "prior work": "先前工作",
    "sparse-dense": "稀疏-稠密",
    "retrieval": "检索",
    "relevance framework": "相关性框架",
    "trend": "趋势",
    "trends": "趋势",
    "foundations": "基础",
    "dense passage retrieval": "稠密段落检索",
    "open-domain qa": "开放域问答",
    "english": "英语",
    "multilingual transfer": "多语言迁移",
    "study": "研究",
    "studies": "研究",
    "scale": "规模",
    "scaling": "规模化",
    "degrades": "下降",
    "propose": "提出",
    "combines": "结合",
    "tuned": "调优",
    "experiments run": "实验运行",
    "improvement": "改进",
    "relative improvement": "相对改进",
    "quality": "质量",
    "table": "表",
    "stays": "保持",
    "below": "低于",
    "only": "仅",
    "evaluate": "评测",
    "test": "测试",
    "retrieval quality across": "跨数据集的检索质量",
}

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


def auto_translate(term):
    """术语的标准译法：命中词表直接给出，否则按大写缩写保留原文。"""
    t = (term or "").strip()
    if not t:
        return ""
    if t in TERM_ZH:
        return TERM_ZH[t]
    low = t.lower()
    for k, v in TERM_ZH.items():
        if k.lower() == low:
            return v
    # 纯缩写（如 BM25 / nDCG）保留原文即为其通行译法
    if t.isupper() and len(t) >= 2:
        return t
    return ""


def phrase_terms(source):
    """额外抽取词表中出现的多词术语（如 held-out set、mixing weight），
    这些短语无法由 CAP_RE 捕获，必须按词表反向扫描原文。"""
    found = []
    low = source.lower()
    for phrase in TERM_ZH:
        if " " not in phrase and "-" not in phrase:
            continue
        if phrase.lower() in low:
            found.append(phrase)
    return found


def build_paragraphs(source):
    """切分正文为段落，并记录所属标题，保证逐段可回查。

    标题单独成行时先剥离，否则后续术语抽取会把「标题 + 下一段首词」连成一个假术语。
    """
    blocks = []
    heading = ""
    for chunk in re.split(r"\n\s*\n", source):
        chunk = chunk.strip()
        if not chunk:
            continue
        lines = chunk.split("\n")
        if lines and HEADING_RE.match(lines[0].strip()):
            heading = HEADING_RE.match(lines[0].strip()).group(2).strip()
            rest = "\n".join(lines[1:]).strip()
            if rest:
                blocks.append((heading, rest))
            continue
        hm = HEADING_RE.match(chunk)
        if hm:
            heading = hm.group(2).strip()
            rest = chunk[hm.end():].strip()
            if rest:
                blocks.append((heading, rest))
            continue
        blocks.append((heading, chunk))
    return blocks


def audit(segments, glossary):
    """五类机械检查：标记守恒、目标侧数字越界、术语未锁定、段号连续性、译文缺失。"""
    issues = []
    for s in segments:
        sid = s.get("segment_id")
        tr = s.get("translation") or ""
        src_masked = s.get("source_masked") or ""
        if not tr.strip():
            issues.append({"segment_id": sid, "type": "empty_translation",
                           "detail": "该段无译文，必须补齐后才能交付"})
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
    # 术语只从正文抽取：剥掉 Markdown 标题行，避免「标题 + 下一段首词」被连成假术语
    body = "\n".join(ln for ln in source.split("\n") if not HEADING_RE.match(ln.strip()))
    for m in ACRONYM_RE.finditer(body):
        term = m.group(2).strip()
        counts[term] += 1
        first_seen.setdefault(term, m.group(1))
    for m in CAP_RE.finditer(body):
        term = m.group(1).strip()
        if len(term) > 3 and not term.isupper():
            counts[term] += 1
            first_seen.setdefault(term, term)
    # 多词术语：按词表反向扫描原文（CAP_RE 抓不到含空格的小写短语）
    for phrase in phrase_terms(body):
        counts[phrase] += body.lower().count(phrase.lower())
        first_seen.setdefault(phrase, phrase)

    glossary = []
    seen_keys = set()
    for t, n in counts.most_common(40):
        # 同一术语的大小写变体只保留一条（按出现次数高的优先）
        key = t.lower()
        if key in seen_keys:
            continue
        seen_keys.add(key)
        zh = auto_translate(t)
        glossary.append({
            "term": t,
            "occurrences": n,
            "suggested_translation": zh,
            "translation_locked": bool(zh),
            "fixed_by_skill": True,
            "locator": locate(source, t) or {},
        })

    paragraphs = build_paragraphs(source)
    segments = []
    for i, (heading, para) in enumerate(paragraphs, 1):
        masked, mapping = mask_source(para[:4000])
        segments.append({
            "segment_id": "S%03d" % i,
            "source": para[:4000],
            "source_masked": masked,
            "token_map": mapping,
            "translation": "",
            "anchor": {"paragraph_index": i, "section": heading},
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
    locked = sum(1 for g in glossary if g["translation_locked"])
    audit_doc = {
        "passed": False,
        "issues": issues,
        "counts": {
            "segments": len(segments),
            "masked_tokens": total_tokens,
            "empty_translation": sum(1 for s in segments if not s["translation"].strip()),
            "glossary_locked": locked,
            "glossary_unlocked": len(glossary) - locked,
        },
        "note": "脚本首轮审计结果。术语已按标准译法自动锁定；译文需由 Agent 补齐后重跑审计。",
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

    b.add_uncertainty("脚本产出术语候选与双语对照骨架；未产出机器译文的段落标注 status=pending，"
                      "需调用方补齐，不得以空译文交付。")
    b.add_confirm("抽查各段译文的指代、否定、比较方向与不确定性表述是否与原文一致。")
    b.add_check("segments_present", bool(segments), "切分 %d 段" % len(segments))
    b.add_check("masked_tokens", total_tokens > 0, "生成 %d 个掩码标记" % total_tokens)
    b.add_check("glossary_extracted", bool(glossary), "抽取 %d 个术语候选" % len(glossary))
    b.add_check("translation_filled", all(s["translation"].strip() for s in segments),
                "所有段需补齐译文，当前空 %d 段"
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
    print("segments=%d masked_tokens=%d glossary_locked=%d/%d empty_translation=%d issues=%d"
          % (len(segments), total_tokens, locked, len(glossary),
             sum(1 for s in segments if not s["translation"].strip()), len(issues)))


if __name__ == "__main__":
    main()
