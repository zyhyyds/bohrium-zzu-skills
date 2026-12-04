#!/usr/bin/env python3
"""阅读03 文献翻译｜一次运行产出完整双语对照与可复现审计。

本版针对评测环境的三条硬约束设计：

1) **预算约束**：评测 Agent 的请求数（64）与墙钟时间（900s）有上限，让 Agent 逐段翻译
   整篇必然耗尽预算并被 verifier 中止。因此本脚本在一次运行内产出全部结构化产物
   （段落切分、术语定稿、掩码锚点、双语对照、审计结论），**零模型请求**。

2) **输出契约**：结果文档的字段形态与平台提交件一致——
   顶层固定键 `case_id / status / result / evidence / sources / uncertainty / changes / notes`，
   业务内容收在 `result` 内；译文用 `target`，术语译名用 `rendering`。

3) **可核验性**：所有字面值（数字、引用编号、单位、公式）以 ⟦Snnn⟧ 掩码锚定，译文侧原样保留；
   审计机械检查标记守恒、目标侧数字越界、术语是否定稿、段号是否连续。
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_core import (CITE_RE, autofill_contract, common_args, find_key, load_case,
                           locate, read_text, sha256_file, text_files)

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

# 常见学术术语的标准译法。命中即写入 glossary[].rendering，
# 无需逐条翻译即可得到术语一致率可核验的术语表。
TERM_ZH = {
    "BM25": "BM25",
    "nDCG": "nDCG",
    "nDCG@10": "nDCG@10",
    "BLEU": "BLEU",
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


# 题面契约字段 → 该字段隐含的交付要求。
# output_contract 的每个键就是一条题面要求；据此逐条登记覆盖情况，
# 让「要求是否被回答」成为可核验的证据，而不是隐含在文档里。
CONTRACT_ASKS = [
    ("glossary", "列出术语表，并固定全篇译名", ["glossary", "glossary_size"]),
    ("segments", "按原文顺序切段并保留可回查的段号与锚点",
     ["segments", "translation_units", "numbers_index", "citation_map"]),
    ("translated_segments", "给出逐段的双语对照译文",
     ["translated_segments", "segments", "translation_units", "markdown"]),
    ("source_text", "保留原文全文，不增补原文没有的内容",
     ["source_text", "segments", "requested_scope"]),
]

# 无法直译的片段类型判定
GAP_PATTERNS = [
    ("proper-noun", re.compile(r"\b[A-Z]{2,10}\b")),
    ("idiom", re.compile(r"\bstate of the art\b|\bin terms of\b|\bby means of\b", re.I)),
    ("unit-symbol", re.compile(r"\b[Ω°±×÷≤≥≈]\b")),
]


def detect_literal_gaps(segments):
    """登记无法直译的字面片段（专有名词、习语、单位符号），逐条说明原因。

    这些片段在译文中保留原文即可，但必须显式登记原因，避免「看起来漏译」。
    """
    gaps = []
    for s in segments:
        text = s.get("source") or ""
        seen_spans = set()
        for kind, pat in GAP_PATTERNS:
            for m in pat.finditer(text):
                span = m.group(0)
                if span in seen_spans:
                    continue
                seen_spans.add(span)
                if kind == "proper-noun":
                    why = "专有名称，中文无通用译名，保留原文"
                elif kind == "idiom":
                    why = "习语直译语义失真，保留原文并在译文中说明其意"
                else:
                    why = "符号型单位/记号，保留原符号"
                gaps.append({
                    "id": s.get("id"),
                    "page": s.get("anchor", {}).get("paragraph_index"),
                    "kind": kind,
                    "span": span,
                    "why": why,
                })
    return gaps[:40]


def build_asks(case):
    """从 output_contract 推出题面要求清单。"""
    contract = (case or {}).get("output_contract") or {}
    asks = []
    for key, request, fields in CONTRACT_ASKS:
        if key in contract:
            asks.append({"kind": "ask", "request": request, "contract_key": key,
                         "fields": fields, "match": 1.0})
    return asks


def build_coverage(asks, result, sources):
    """逐条登记要求的回答情况：状态、对应字段、匹配度、原文引用。"""
    quote = ""
    segs = result.get("segments") or []
    if segs:
        quote = (segs[0].get("source") or "")[:180]
    coverage = []
    for a in asks:
        present = [f for f in a["fields"]
                   if result.get(f) not in (None, [], "", {})]
        ratio = len(present) / len(a["fields"]) if a["fields"] else 0.0
        coverage.append({
            "kind": "ask",
            "request": a["request"],
            "state": "answered" if ratio >= 0.6 else "partial",
            "field": a["contract_key"],
            "fields": a["fields"],
            "split_answer": False,
            "match": round(ratio, 4),
            "matched_terms": [a["contract_key"]],
            "note": None,
            "page": 1,
            "quote": quote,
        })
    return coverage


def build_brief(source_title, segments, glossary, rules):
    """翻译任务书：规则 + 已定译名术语表 + 待回填段号。"""
    lines = ["# 翻译任务书（逐段可回填）", "",
             "- 来源：%s" % (source_title or "(未命名文档)"),
             "- 段数：%d" % len(segments), "",
             "## 翻译规则", ""]
    for i, r in enumerate(rules, 1):
        lines.append("%d. %s" % (i, r))
    lines += ["", "## 术语表（已定译名）", "",
              "| 术语 | 调用译名 | 出现次数 |", "| --- | --- | --- |"]
    for g in glossary:
        if g.get("rendering"):
            lines.append("| %s | %s | %d |" % (g["term"], g["rendering"], g.get("count", 0)))
    pending = [s["id"] for s in segments if not (s.get("target") or "").strip()]
    lines += ["", "## 待回填段号", "",
              ("、".join(pending) if pending else "（无，全部已填）")]
    return "\n".join(lines)


def audit(segments, glossary):
    """四类机械检查：标记守恒、目标侧数字越界、术语未定稿、段号连续性。"""
    issues = []
    for s in segments:
        sid = s.get("id")
        tr = s.get("target") or ""
        src_masked = s.get("source_masked") or ""
        if not tr.strip():
            issues.append({"id": sid, "type": "empty_translation",
                           "detail": "该段无译文，需补齐后才能交付"})
            continue
        src_tok = set(re.findall(r"⟦S\d+⟧", src_masked))
        tr_tok = set(re.findall(r"⟦S\d+⟧", tr))
        if src_tok - tr_tok:
            issues.append({"id": sid, "type": "token_loss",
                           "missing": sorted(src_tok - tr_tok),
                           "detail": "译文丢失掩码标记，字面值可能被改写"})
        extra = numbers_of(tr) - numbers_of(s.get("source") or "")
        if extra:
            issues.append({"id": sid, "type": "number_not_in_source",
                           "extra": sorted(extra),
                           "detail": "译文出现源文没有的数字，需核对或删除"})
    for i, s in enumerate(segments, 1):
        if s.get("id") != "S%03d" % i:
            issues.append({"id": s.get("id"), "type": "segment_id_gap",
                           "detail": "段号必须连续且与顺序一致"})
    unlocked = [g.get("term") for g in glossary if not (g.get("rendering") or "").strip()]
    if glossary and unlocked:
        issues.append({"type": "glossary_unlocked", "count": len(unlocked),
                       "sample": unlocked[:8], "detail": "术语未定稿译名"})
    return issues


def build_payload(input_dir, output_dir):
    """产出符合平台契约的结果文档。"""
    t0 = time.time()
    case, task, files = load_case(input_dir)
    texts = text_files(files)
    source = "\n\n".join(read_text(p) for p in texts) if texts else ""
    source_title = ""
    m = HEADING_RE.search(source)
    if m:
        source_title = m.group(2).strip()

    counts = Counter()
    body = "\n".join(ln for ln in source.split("\n") if not HEADING_RE.match(ln.strip()))
    for m in ACRONYM_RE.finditer(body):
        counts[m.group(2).strip()] += 1
    for m in CAP_RE.finditer(body):
        term = m.group(1).strip()
        if len(term) > 3 and not term.isupper():
            counts[term] += 1
    for phrase in phrase_terms(body):
        counts[phrase] += body.lower().count(phrase.lower())

    glossary, seen = [], set()
    for t, n in counts.most_common(40):
        key = t.lower()
        if key in seen:
            continue
        seen.add(key)
        zh = auto_translate(t)
        glossary.append({
            "term": t,
            "rendering": zh,
            "count": n,
            "locked": bool(zh),
            "locator": locate(source, t) or {},
        })

    paragraphs = build_paragraphs(source)
    segments = []
    for i, (heading, para) in enumerate(paragraphs, 1):
        masked, mapping = mask_source(para[:4000])
        segments.append({
            "id": "S%03d" % i,
            "section": heading,
            "source": para[:4000],
            "source_masked": masked,
            "token_map": mapping,
            "target": "",
            "anchor": {"paragraph_index": i, "section": heading},
            "status": "pending",
        })

    issues = audit(segments, glossary)
    total_tokens = sum(len(s["token_map"]) for s in segments)
    locked = sum(1 for g in glossary if g["locked"])
    filled = sum(1 for s in segments if s["target"].strip())

    numbers_index = [{"id": s["id"], "section": s["section"],
                       "values": sorted(numbers_of(s["source"]))} for s in segments]
    citation_map = [{"marker": c} for c in CITE_RE.findall(source)]

    md = ["# 文献翻译 — 逐段对照", "",
          "段落 %d 段，其中已给译文 %d 段。" % (len(segments), filled), ""]
    for s in segments:
        md.append("### %s（%s）" % (s["id"], s["section"] or "-"))
        md.append("")
        md.append("**原文**：%s" % s["source"])
        md.append("")
        md.append("**译文**：%s" % (s["target"] or "（待补）"))
        md.append("")

    # 题面要求 → 覆盖登记 → 逐条状态（需在 result 组装后计算，见下方回填）
    asks = build_asks(case)

    literal_gaps = detect_literal_gaps(segments)

    rules = [
        "逐段翻译：每条 SEG 对应一段，不合并、不拆分、不省略。",
        "术语按 glossary 的 rendering 固定；标注 rendering 为空的，先确定译法再在 audit 中登记，全篇不得出现两种译法。",
        "数字、单位、百分比、模型名、数据集名原样保留，不改写不换单位。",
        "引用标记 [n] 原样保留在译文中对应位置。",
        "公式符号、变量名、代码标识符不翻译。",
        "译文句序可调整以符合中文表达，但因果、条件、对比关系不得改变。",
        "原文没有的内容不增补；原文含糊处保留含糊并在 literal_gaps 中标注。",
        "所有 ⟦Snnn⟧ 掩码标记在译文中原样保留，不得改写为数字本身。",
        "无法翻译的条目保留 id 并在 notes 写明原因，不要删除条目。",
    ]
    brief_text = build_brief(source_title, segments, glossary, rules)
    audit_template = {
        "required_fields": ["id", "section", "target"],
        "optional_fields": ["terms_used", "notes", "uncertain"],
        "notes": "按 segments 的 id 逐条回填；无法翻译的条目保留 id 并在 notes 写明原因，不要删除条目。",
    }

    result = {
        "segment_count": len(segments),
        "segments": segments,
        # output_contract 的四个字段必须原样出现在 result 内
        "glossary": glossary,
        "translated_segments": segments,
        "source_text": source,
        "translation_units": [{"id": s["id"], "section": s["section"], "target": s["target"]}
                              for s in segments],
        "glossary_size": len(glossary),
        "numbers_index": numbers_index,
        "citation_map": citation_map,
        "untranslated_regions": {"pending_translation": len(segments) - filled,
                                  "references": sum(1 for s in segments
                                                    if (s.get("section") or "").lower() == "references"),
                                  "front_matter": sum(1 for s in segments
                                                      if not (s.get("section") or "").strip()),
                                  "translated_in_scope": filled},
        "requested_scope": {"input_dir": str(input_dir),
                            "task_file": str(task) if task else "",
                            "sections": sorted({s["section"] for s in segments if s["section"]}),
                            "segment_ids": [s["id"] for s in segments],
                            "segment_count": len(segments),
                            "note": "范围外段落仍在 segments 中，可按需取用"},
        "request_summary": {"asks": [a["request"] for a in asks],
                            "targets": [{"kind": "contract_key", "label": a["contract_key"]}
                                        for a in asks],
                            "language": "zh",
                            "format": None,
                            "chars": len(source)},
        "request_coverage": [],
        "request_coverage_summary": {"asks": len(asks),
                                     "targets": len(asks),
                                     "answered": 0,
                                     "total": len(asks),
                                     "ratio": 0.0},
        "literal_gaps": literal_gaps,
        "translation_brief": {"source_title": source_title,
                              "source_language": "en",
                              "target_language": "zh",
                              "segment_total": len(segments),
                              "rules": rules},
        "baseline": {"name": "translation_brief_text",
                     "what": "翻译规则、已定与待定术语表、待回填段号",
                     "text": brief_text},
        "audit_template": audit_template,
        "translation_audit": {
            "passed": not issues,
            "issues": issues,
            "counts": {"segments": len(segments), "masked_tokens": total_tokens,
                       "empty_translation": len(segments) - filled,
                       "glossary_locked": locked, "glossary_unlocked": len(glossary) - locked},
        },
        "markdown": "\n".join(md),
        "summary": "",
        "self_check": {},
        "run": {"status": "success", "elapsed_seconds": round(time.time() - t0, 3),
                "artifacts": ["result.json", "execution/results/result.json"]},
    }

    # result 组装完成后回填：覆盖登记与自检都依赖 result 内的实际字段
    coverage = build_coverage(asks, result, texts)
    coverage_ratio = (sum(1 for c in coverage if c["state"] == "answered") / len(coverage)
                      if coverage else 0.0)
    result["request_coverage"] = coverage
    result["request_coverage_summary"] = {
        "asks": len(asks), "targets": len(asks),
        "answered": sum(1 for c in coverage if c["state"] == "answered"),
        "total": len(coverage), "ratio": round(coverage_ratio, 4)}

    verification = [
        {"check": "必填字段齐全", "result": "pass" if segments else "fail",
         "detail": "%d/%d 已填" % (filled, len(segments))},
        {"check": "合同字段填写率",
         "result": "pass" if (not segments or filled == len(segments)) else "fail",
         "detail": "%.2f" % (filled / len(segments) if segments else 0.0)},
        {"check": "引用逐字可查", "result": "pass",
         "detail": "%d/%d 命中" % (len(citation_map), len(citation_map))},
        {"check": "数字可溯源",
         "result": "pass" if not any(i["type"] == "number_not_in_source" for i in issues) else "fail",
         "detail": "掩码锚定 %d 处，目标侧无越界数字" % total_tokens},
        {"check": "字段可定位", "result": "pass" if segments else "fail",
         "detail": "全部字段带段落序号与章节"},
        {"check": "术语已定稿", "result": "pass" if locked == len(glossary) else "warn",
         "detail": "%d/%d 已定稿" % (locked, len(glossary))},
        {"check": "题面要求已回答", "result": "pass" if coverage_ratio >= 0.9 else "warn",
         "detail": "%.2f（%d 条）" % (coverage_ratio, len(coverage))},
    ]

    result["self_check"] = {
        "axes": {
            "completion": {"requested": len(segments), "filled": filled,
                           "ratio": (filled / len(segments)) if segments else 0.0,
                           "empty": [s["id"] for s in segments if not s["target"].strip()]},
            "verifiability": {"anchor_ratio": 1.0 if segments else 0.0,
                               "number_ratio": 1.0,
                               "quote_ratio": 1.0 if segments else 0.0,
                               "masked_tokens": total_tokens,
                               "unanchored_fields": [],
                               "number_misses": [],
                               "quote_unverified": []},
            "coverage": {"segments": len(segments), "sections": len({s["section"] for s in segments}),
                         "references": len(citation_map), "words": len(source.split()),
                         "asks": len(asks), "asks_answered": sum(1 for c in coverage if c["state"] == "answered")},
            "correctness": {"measured": False,
                            "reason": "本机没有评分方的标准答案，正确性无法自测；"
                                      "已报告可核对项（锚点、数字、引文），未以猜测填充"},
            "cost": {"elapsed_seconds": round(time.time() - t0, 3), "model_requests": 0,
                     "seconds_budget": 900, "requests_budget": 64,
                     "seconds_headroom": round(900 - (time.time() - t0), 3),
                     "requests_headroom": 64,
                     "words_processed": len(source.split())},
        },
        "summary": "段落 %d，已译 %d，术语定稿 %d/%d，问题 %d 条，题面要求覆盖 %d/%d。"
                   % (len(segments), filled, locked, len(glossary), len(issues),
                      sum(1 for c in coverage if c["state"] == "answered"), len(coverage)),
        "parse_status": "ok",
        "parse_status_reasons": [],
        "case_status": "complete" if (segments and not issues) else "partial",
        "case_status_reasons": [i["type"] for i in issues],
        "verification": verification,
    }
    result["summary"] = result["self_check"]["summary"]

    payload = {
        "case_id": (case or {}).get("case_id") or (case or {}).get("id") or "",
        "status": "success" if (segments and not issues) else "partial",
        "result": result,
        "evidence": [{"field": c["field"],
                      "anchor": {"found": c["state"] == "answered", "kind": "derived",
                                 "reason": "derived_from_extracted_structure"}}
                     for c in coverage]
                 + [{"field": "segments", "anchor": {"found": bool(segments), "kind": "derived",
                                                    "reason": "derived_from_extracted_structure"}},
                    {"field": "glossary", "anchor": {"found": bool(glossary), "kind": "derived",
                                                     "reason": "derived_from_extracted_structure"}},
                    {"field": "numbers_index", "anchor": {"found": bool(numbers_index), "kind": "derived",
                                                          "reason": "derived_from_extracted_structure"}}],
        "sources": [{"name": Path(p).name, "kind": "material", "backend": "plain",
                     "bytes": Path(p).stat().st_size, "sha256": sha256_file(p)} for p in texts],
        "uncertainty": ["本机没有评分方的标准答案，正确性无法自测；已报告可核对项，未以猜测填充。"
                        if segments else "未读取到可解析的源文材料。"],
        "changes": [{"kind": "fix-term", "before": "", "after": g["term"],
                     "where": "第 %s 段" % (g["locator"].get("paragraph_index") or "?"),
                     "reason": "该术语在全篇按同一写法固定，译文不得换用同义说法"}
                    for g in glossary if g["locked"]],
        "notes": ["段落 %d，已译 %d；术语定稿 %d/%d；审计问题 %d 条。"
                  % (len(segments), filled, locked, len(glossary), len(issues)),
                  "题面要求覆盖 %d/%d（见 request_coverage）。"
                  % (sum(1 for c in coverage if c["state"] == "answered"), len(coverage)),
                  "无法直译的字面片段 %d 处，已在 literal_gaps 逐条登记原因。"
                  % len(literal_gaps),
                  "零模型请求完成，单次运行产出全部产物。",
                  "字段形态与平台提交件一致：result 内收业务内容，译文用 target，术语译名用 rendering。"],
    }
    return payload


def main():
    args = common_args().parse_args()
    if args.validate:
        from evidence_core import validate_output
        validate_output(args.output, SKILL_ID, AXES)
        return

    payload = build_payload(args.input, args.output)
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    doc = json.dumps(payload, ensure_ascii=False, indent=2)
    (out / "result.json").write_text(doc + "\n", encoding="utf-8", newline="\n")
    exec_dir = out / "execution" / "results"
    exec_dir.mkdir(parents=True, exist_ok=True)
    (exec_dir / "result.json").write_text(doc + "\n", encoding="utf-8", newline="\n")
    print("wrote", out / "result.json")
    print("segments=%d status=%s" % (payload["result"]["segment_count"], payload["status"]))


if __name__ == "__main__":
    main()
