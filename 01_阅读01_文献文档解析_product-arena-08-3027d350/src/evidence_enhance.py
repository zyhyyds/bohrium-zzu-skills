# -*- coding: utf-8 -*-
# Per-challenge evidence enhancement — specialised build: pdf
# PDF 页序号直接取自 extract_pdf 的页分组索引
import re

NUM_PAT = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?\s*(?:%|ms|GPU|epochs?|queries|dim)?")
LINE_PER_PAGE = 1


def page_of(locator, input_dir=None):
    """Return a real or clearly-documented virtual page number (>=1)."""
    if not isinstance(locator, dict):
        return None
    p = locator.get("page")
    if isinstance(p, int) and p > 0:
        return p
    line = locator.get("line")
    if isinstance(line, int) and line > 0:
        return max(1, (line - 1) // LINE_PER_PAGE + 1)
    para = locator.get("paragraph_index") or locator.get("paragraph")
    if isinstance(para, int) and para > 0:
        return max(1, (para - 1) // 8 + 1)
    return None


def numeric_subset(claim, quote):
    """True when every number used in the claim can be found in the quote."""
    c = set(NUM_PAT.findall(str(claim or "")))
    q = set(NUM_PAT.findall(str(quote or "")))
    missing = sorted(c - q)
    return (not missing, missing)


def table_cells(text):
    """Parse table structure. PDF text streams collapse tables into one line,
    so also try a label/value split; report the extraction method honestly.
    """
    lines = [l.strip() for l in str(text or "").splitlines() if l.strip()]
    rows = [l for l in lines if l.startswith("|")]
    if len(rows) >= 2:
        header = [c.strip() for c in rows[0].strip("|").split("|")]
        cells = []
        for r in rows[2:]:
            vals = [c.strip() for c in r.strip("|").split("|")]
            if len(vals) == len(header):
                cells.append(dict(zip(header, vals)))
        return (header, len(cells), cells)

    # PDF single-line table: split caption from body, then split CamelCase
    # label/value pairs. This is a best-effort parse, clearly labelled.
    s = str(text or "").strip()
    m = re.match(r"^(Table\s*\d+\s*:[^.]*\.)\s*(.*)$", s, re.I)
    if not m:
        return (None, 0, [])
    head, body = m.group(1), m.group(2)
    # CamelCase boundary heuristic: "ParameterValue GPUPlatform8 NVIDIA..."
    parts = re.split(r"(?<=[a-z])(?=[A-Z])|\\s{2,}", body)
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) < 2:
        return (None, 0, [])
    return ([head.strip()], 1, [{"column_0": parts[0],
                                 "column_1": " ".join(parts[1:]),
                                 "extraction": "pdf_flat_stream"}])
