# -*- coding: utf-8 -*-
"""朴素对照（baseline 条件）：pypdf 逐页 extract_text() 直接拼接：不重排多栏、不识别章节、不还原表格，长文常见串栏与段落黏连。

刻意不做结构化：只把材料按原始顺序取成纯文本，不重排、不识别、不锚定。
用于与 solver 形成公平对照，指标由 src/metrics.py 用同一口径计算。
"""
from __future__ import annotations

import os
import re


def run(case, material_text=None, material_path=None):
    text = material_text or ""
    if not text and material_path and os.path.exists(material_path):
        text = _extract_flat(material_path)
    text = text or ""
    chunks = [c.strip() for c in re.split(r"\n\s*\n", text) if c.strip()]
    return {
        "case_id": (case or {}).get("case_id", "unknown"),
        "raw_text": text,
        "paragraphs": chunks,
        "structured_fields": 0,
        "evidence": [],
        "sections": [],
        "tables": [],
        "note": "baseline: no layout recovery, no anchoring, no structuring",
    }


def _extract_flat(path):
    if path.lower().endswith(".pdf"):
        try:
            from pypdf import PdfReader
        except Exception:
            return ""
        try:
            return "\n\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
        except Exception:
            return ""
    try:
        return open(path, encoding="utf-8", errors="replace").read()
    except Exception:
        return ""
