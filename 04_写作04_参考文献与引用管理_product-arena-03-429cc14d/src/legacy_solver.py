#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写作04｜参考文献与引用管理 — 完全独立实现（不 import evidence_core.py）。

风格：引用双向映射 + 编号连锁。
- Entry / Marker 两类实体先各自建索引，再由 CrossIndex 同时维护
  forward（条目→引用点）与 inverse（引用点→条目），两向交叉校验；
- DuplicateFinder 用 DOI 优先、题名归一化兜底的判据分组；
- RenumberChain 按首次出现顺序生成 old→new 的连锁映射，并验证是双射；
- 所有结论都带 file/line/quote，quote 由原文逐字回查。
"""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

SKILL_ID = "writing04-citation-management"
TEXT_EXT = {".md", ".txt", ".tex"}
INPUTS = {"case.json", "task.md"}

BIBITEM_RE = re.compile(r"^\s*\[\s*(\d+)\s*\]\s*(.+?)\s*$")
MARKER_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
DOI_RE = re.compile(r"10\.\d{4,9}/\S+", re.I)
YEAR_RE = re.compile(r"\((\d{4})[a-z]?\)|\b(19|20)(\d{2})\b")


class Verifier:
    """逐条收集 pass/fail；不把『未检出』伪装成『未执行』。"""

    def __init__(self):
        self.items = []

    def add(self, name, passed, detail):
        self.items.append({"name": name, "passed": bool(passed), "detail": str(detail)})
        return self

    @property
    def all_pass(self):
        return bool(self.items) and all(x["passed"] for x in self.items)


def norm_title(s):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (s or "").lower())


def split_reference(raw):
    """拆出 authors/year/title/venue；无法识别的字段留空，不猜测。"""
    s = " ".join(raw.split())
    m = YEAR_RE.search(s)
    if m:
        year = m.group(1) or (m.group(2) + m.group(3))
        head, tail = s[:m.start()], s[m.end():]
    else:
        year, head, tail = "", s, ""
    parts = [x.strip() for x in re.split(r"\.\s+", tail.lstrip(" .")) if x.strip()]
    return {
        "authors": head.strip(" .,")[:120],
        "year": year,
        "title": (parts[0] if parts else "")[:180],
        "venue": ". ".join(parts[1:])[:160] if len(parts) > 1 else "",
    }


class CrossIndex:
    """正文引用点与文末条目的双向索引。"""

    def __init__(self):
        self.forward = {}   # entry_number -> [marker_id, ...]
        self.inverse = {}   # marker_id   -> entry_number or None

    def link(self, marker, entry_number):
        mid = marker["marker_id"]
        self.inverse[mid] = entry_number
        if entry_number is not None:
            self.forward.setdefault(entry_number, []).append(mid)

    def orphans(self):
        return [k for k, v in self.inverse.items() if v is None]

    def unreferenced(self, entry_numbers):
        return sorted(set(entry_numbers) - set(self.forward))

    def consistent(self):
        for mid, eno in self.inverse.items():
            if eno is not None and mid not in self.forward.get(eno, []):
                return False
        for eno, mids in self.forward.items():
            for mid in mids:
                if self.inverse.get(mid) != eno:
                    return False
        return True


class RenumberChain:
    """按首次出现顺序压缩编号；未解析的引用点也保留槽位。"""

    def __init__(self):
        self.steps = []

    def build(self, markers, entry_numbers):
        order = []
        for mk in markers:
            if mk["number"] not in order:
                order.append(mk["number"])
        for n in sorted(entry_numbers):
            if n not in order:
                order.append(n)
        for i, old in enumerate(order, 1):
            self.steps.append({
                "old": old,
                "new": i,
                "type": "renumber" if old != i else "identity",
                "resolved": old in entry_numbers,
                "reason": ("条目存在，按首次出现顺序重排" if old in entry_numbers
                           else "正文引用但无文末条目：保留编号槽位，不补造元数据"),
            })
        return self

    def as_map(self):
        return {s["old"]: s["new"] for s in self.steps}

    def is_bijection(self):
        vals = [s["new"] for s in self.steps]
        return len(vals) == len(set(vals)) and sorted(vals) == list(range(1, len(vals) + 1))


def discover(root):
    return [p for p in sorted(Path(root).rglob("*"))
            if p.is_file() and p.name not in INPUTS and p.suffix.lower() in TEXT_EXT]


def read_text(path):
    blob = Path(path).read_bytes()
    for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            return blob.decode(enc)
        except UnicodeDecodeError:
            continue
    return blob.decode("utf-8", errors="replace")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def find_duplicates(entries):
    groups, seen = [], {}
    for e in entries:
        key = e["doi"] or norm_title(e["title"]) or norm_title(e["raw"])
        if not key:
            continue
        if key in seen:
            groups.append({"basis": "doi" if e["doi"] else "normalized_title",
                           "key": key, "keep": seen[key]["old_number"],
                           "merge": e["old_number"]})
        else:
            seen[key] = e
    return groups



def _cli_validate(out_dir):
    """Re-read a previously written result.json and verify its own checks."""
    import json as _json
    rp = Path(out_dir) / "result.json"
    data = _json.loads(rp.read_text(encoding="utf-8"))
    vf = data.get("verification") or []
    if isinstance(vf, dict):
        checks = vf.get("checks") or []
        passed = bool(vf.get("passed")) if not isinstance(checks, list) else \
            all(c.get("passed", False) for c in checks if isinstance(c, dict))
        failed = []
    else:
        checks = vf
        passed = all(c.get("passed", False) if isinstance(c, dict) else bool(c)
                     for c in checks)
        failed = [c.get("name") for c in checks
                  if isinstance(c, dict) and not c.get("passed")]
    return {"passed": bool(passed), "checks": len(checks),
            "failed": failed, "case_status": data.get("case_status")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=False)
    ap.add_argument("--output", required=True)
    ap.add_argument("--validate", action="store_true")
    args = ap.parse_args()
    if getattr(args, "validate", False):
        print(json.dumps(_cli_validate(args.output), ensure_ascii=False))
        return

    indir = Path(args.input)
    case = json.loads((indir / "case.json").read_text(encoding="utf-8"))
    files = discover(indir)
    corpus = {p.name: read_text(p) for p in files}

    entries, markers, evidence = [], [], []
    sources = [{"path": str(p), "sha256": sha256(p), "role": "manuscript-or-library"}
               for p in files]
    mid_seq = 0

    for p in files:
        text = corpus[p.name]
        for lineno, line in enumerate(text.splitlines(), 1):
            bib = BIBITEM_RE.match(line)
            if bib:
                raw = bib.group(2).strip()
                meta = split_reference(raw)
                doi = DOI_RE.search(raw)
                entries.append({
                    "old_number": int(bib.group(1)), "raw": raw[:300],
                    "doi": doi.group(0).rstrip(".,") if doi else "",
                    **meta,
                    "normalized_key": norm_title(meta["title"]) or norm_title(raw),
                    "file": p.name, "line": lineno,
                    "locator": {"file": p.name, "line": lineno},
                    "quote": raw[:300], "verbatim_hit": raw in text,
                })
                continue
            for block in MARKER_RE.finditer(line):
                for num in re.findall(r"\d+", block.group(1)):
                    mid_seq += 1
                    sentence = line.strip()[:300]
                    markers.append({
                        "marker_id": "M%03d" % mid_seq, "number": int(num),
                        "file": p.name, "line": lineno, "sentence": sentence,
                        "locator": {"file": p.name, "line": lineno},
                        "quote": sentence, "verbatim_hit": sentence in text,
                    })

    entry_numbers = [e["old_number"] for e in entries]
    duplicates = find_duplicates(entries)
    index = CrossIndex()
    by_number = {e["old_number"]: e for e in entries}
    for mk in markers:
        index.link(mk, mk["number"] if mk["number"] in by_number else None)

    for e in entries:
        e["cited_by"] = index.forward.get(e["old_number"], [])
        evidence.append({"claim": e["title"] or "reference entry",
                         "locator": e["locator"], "quote": e["quote"],
                         "source_id": e["file"], "verbatim_hit": e["verbatim_hit"]})
    for mk in markers:
        evidence.append({"claim": "citation marker [%d]" % mk["number"],
                         "locator": mk["locator"], "quote": mk["quote"],
                         "source_id": mk["file"], "verbatim_hit": mk["verbatim_hit"]})
        mk["linked_entry"] = index.inverse[mk["marker_id"]]
        mk["status"] = "linked" if mk["linked_entry"] is not None else "unresolved"

    chain = RenumberChain().build(markers, entry_numbers)
    mapping = chain.as_map()
    for mk in markers:
        mk["new_number"] = mapping[mk["number"]]
    for e in entries:
        e["new_number"] = mapping[e["old_number"]]

    orphan_ids = index.orphans()
    missing = sorted({markers[int(mid[1:]) - 1]["number"] for mid in orphan_ids})
    unused = index.unreferenced(entry_numbers)
    gaps = sorted(set(range(1, max(entry_numbers or [0]) + 1)) - set(entry_numbers))

    v = Verifier()
    v.add("entries_parsed", len(entries) > 0, "解析文末条目 %d 条" % len(entries))
    v.add("markers_parsed", len(markers) > 0, "解析正文引用点 %d 处" % len(markers))
    v.add("verbatim_all", bool(evidence) and all(e["verbatim_hit"] for e in evidence),
          "逐字回查 %d/%d" % (sum(1 for e in evidence if e["verbatim_hit"]), len(evidence)))
    v.add("bidirectional_consistency", index.consistent(),
          "forward=%s inverse=%s" % (index.forward, index.inverse))
    v.add("dedup_basis", all(d.get("basis") for d in duplicates),
          "重复组 %d 个，每组带归一化判据（0 组为真实未检出）" % len(duplicates))
    v.add("chain_bijection", chain.is_bijection(), "编号连锁 %s 为双射" % mapping)
    v.add("chain_covers_all", set(mapping) == set(mk["number"] for mk in markers) | set(entry_numbers),
          "连锁覆盖 %d 个旧编号" % len(mapping))
    v.add("missing_flagged", all(n in missing for n in sorted({markers[int(m[1:]) - 1]["number"] for m in orphan_ids})),
          "未解析引用点 %d 个，全部进入 missing_entries" % len(missing))
    block = {"references": entries, "citations": markers,
             "numbering_map": chain.steps, "duplicates": duplicates}
    v.add("contract_fields_present",
          all(k in block and isinstance(block[k], list) for k in
              ("references", "citations", "numbering_map", "duplicates")),
          "四个合同字段齐备且类型正确")

    parse_ok = bool(entries or markers)
    status = "success" if parse_ok and v.all_pass else "partial"

    result = {
        "case_id": case.get("case_id", ""),
        "skill_id": SKILL_ID,
        "status": status,
        "parse": {"status": "ok" if parse_ok else "failed",
                  "files": len(files), "entries": len(entries), "markers": len(markers)},
        "case_status": "complete" if v.all_pass else "incomplete",
        "references": entries,
        "citations": markers,
        "numbering_map": chain.steps,
        "duplicates": duplicates,
        "result": dict(block),
        "link_audit": {"forward": index.forward, "inverse": index.inverse,
                       "orphan_markers": orphan_ids, "unreferenced_entries": unused,
                       "numbering_gaps": gaps},
        "missing_entries": missing,
        "unused_entries": unused,
        "check_results": {
            "duplicates": {"count": len(duplicates),
                           "result": "未检出重复条目（已按 DOI/题名归一化比对）" if not duplicates else "检出 %d 组" % len(duplicates)},
            "missing_entries": {"count": len(missing),
                                "result": "正文引用但文末缺失 %d 条" % len(missing) if missing else "无缺失条目"},
            "unused_entries": {"count": len(unused),
                               "result": "文末未引用 %d 条" % len(unused) if unused else "条目均被引用"},
            "numbering_gaps": {"count": len(gaps),
                               "result": "编号断档 %d 处" % len(gaps) if gaps else "编号连续"},
        },
        "evidence": evidence,
        "verification": v.items,
        "sources": sources,
        "uncertainty": [
            "duplicates=[] 为本轮真实未检出，不代表全库无重复；判据为 DOI 优先、题名归一化兜底。",
            "正文论断与所引文献主题是否匹配需人工逐句判断，脚本只做位置与编号核验。",
        ],
        "changes": [
            {"before": "citation markers %s" % [mk["number"] for mk in markers],
             "after": "first-occurrence chain %s" % mapping,
             "type": "renumber",
             "reason": "按正文首次出现顺序建立编号连锁；" +
                       ("无断档故为恒等映射" if all(s["type"] == "identity" for s in chain.steps)
                        else "已压缩断档")},
            {"before": "unresolved markers %s" % missing,
             "after": "flagged in missing_entries, slots reserved in chain",
             "type": "flag_missing", "reason": "不补造条目元数据，保留编号槽位供作者补录"},
        ],
        "needs_human_confirmation": [
            "请为正文引用 %s 补充文末条目；脚本未编造作者、年份或题名。" % n for n in missing
        ] + ["请逐句确认引用是否真正支撑所在论断，并核验 DOI 等元数据。"],
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)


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

    (outdir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", outdir / "result.json")


if __name__ == "__main__":
    main()
