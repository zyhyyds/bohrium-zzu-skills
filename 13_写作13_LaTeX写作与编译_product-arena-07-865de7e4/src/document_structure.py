# -*- coding: utf-8 -*-
# document_structure — specialised build: latex / profile latex
# topic108 completeness: every structural item carries a page anchor.
import re

LPP = 60

CAP_RE = re.compile(r"^\s*(Table|Figure|Fig\.|Tab\.)\s*\d+", re.I)
REF_RE = re.compile(r"^\s*\[\d+\]\s+\S")
FORMULA_RE = re.compile(r"\$[^$]{2,80}\$|\\begin\{(equation|align)", re.I)
HEAD_RE = re.compile(r"^\s*(?:#+\s*|\d+(?:\.\d+)*\s+|[IVX]+\.\s*)\S")
KNOWN = {
    "abstract", "introduction", "related work", "method", "methods",
    "experiment", "experiments", "results", "discussion", "conclusion",
    "limitations", "references", "acknowledgments",
}


def _page(idx):
    return max(1, (idx - 1) // LPP + 1)


def _anchor(fname, idx, text):
    return {"file": fname, "line": idx, "page": _page(idx), "quote": text[:300]}


def build_structure(text, fname="source.md"):
    """Return document_structure with page anchors for a latex document."""
    lines = str(text or "").splitlines()
    heads, caps, refs, forms, sections = [], [], [], [], []
    abstract = None
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if not s:
            continue
        if REF_RE.match(s):
            refs.append(_anchor(fname, i, s)); continue
        if CAP_RE.match(s):
            item = {"caption": s[:300], "anchor": _anchor(fname, i, s)}
            if re.match(r"^\s*(Table|Tab\.)", s, re.I):
                item["kind"] = "table"
            else:
                item["kind"] = "figure"
            caps.append(item); continue
        if FORMULA_RE.search(s):
            forms.append(_anchor(fname, i, s)); continue
        if HEAD_RE.match(s) or s.lower().rstrip(".:") in KNOWN:
            a = _anchor(fname, i, s)
            heads.append(a)
            m = re.match(r"^\s*(\d+(?:\.\d+)*)\s+(.*)$", s)
            sections.append({
                "section_id": "SEC%03d" % (len(sections) + 1),
                "number": m.group(1) if m else "",
                "title": (m.group(2) if m else s)[:200],
                "level": (m.group(1).count(".") + 1) if m else 1,
                "anchor": a,
            })
            if re.match(r"^\s*abstract\b", s, re.I):
                paras = [x.strip()[:500] for x in lines[i:i + 8]
                         if x.strip() and not HEAD_RE.match(x.strip())]
                abstract = {"heading": a, "paragraphs": paras[:6]}

    # LaTeX fallback: \section{..} / \subsection{..} / \begin{table}.
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        m = re.match(r"^\\(section|subsection|chapter)\{([^}]+)\}", s)
        if m:
            a = _anchor(fname, i, s)
            heads.append(a)
            sections.append({
                "section_id": "SEC%03d" % (len(sections) + 1),
                "number": "", "title": m.group(2)[:200],
                "level": 1 if m.group(1) in ("section", "chapter") else 2,
                "anchor": a,
            })
        mt = re.match(r"^\\begin\{(table|figure)\}", s)
        if mt:
            caps.append({"caption": s[:300], "kind": mt.group(1),
                         "anchor": _anchor(fname, i, s)})

    return {
        "headings": heads,
        "abstract": abstract,
        "section_tree": sections,
        "captions": caps,
        "figures": [c for c in caps if c.get("kind") == "figure"],
        "tables": [c for c in caps if c.get("kind") == "table"],
        "formulas": forms,
        "references": refs,
        "page_basis": "latex: %d lines per virtual page" % LPP,
    }
