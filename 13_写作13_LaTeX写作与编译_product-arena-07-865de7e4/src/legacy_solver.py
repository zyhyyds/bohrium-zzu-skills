#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""写作13｜LaTeX 写作与编译 — 完全独立实现（不 import evidence_core.py）。

风格：静态诊断 + 可回退修复。
- Diagnostician 按环境配对、交叉引用、文献键、模板必填、编码与图片六类做静态扫描；
- 每条 issue 带 file/line/quote，quote 逐字回查原文；
- Patch 只做「原文片段→TODO 占位」的确定性替换，并保存 before/after，
  revert(apply(text)) == text 被作为 verification 的一条硬检查；
- 不编造文献键、不删除原内容、不假称已真实编译；compile_plan 与
  environment_record 只记录工程里观察到的事实。
"""
import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

SKILL_ID = "writing13-latex-compile"
INPUTS = {"case.json", "task.md"}
SRC_EXT = {".tex", ".bib", ".cls", ".sty", ".bst"}

CITE_RE = re.compile(r"\\cite(?:\[[^\]]*\])*\{([^}]*)\}")
REF_RE = re.compile(r"\\ref\{([^}]*)\}")
LABEL_RE = re.compile(r"\\label\{([^}]*)\}")
BEGIN_RE = re.compile(r"\\begin\{([^}]*)\}")
END_RE = re.compile(r"\\end\{([^}]*)\}")
BIB_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)", re.I)
IMAGE_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])*\{([^}]*)\}")
CLASS_RE = re.compile(r"\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}")
PKG_RE = re.compile(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}")
MOJIBAKE = ("Ã", "â€", "ï¿½", "\ufffd")


def read_text(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def first_line(text):
    for ln in text.splitlines():
        if ln.strip():
            return ln.strip()[:300]
    return ""


class Diagnostician:
    """静态诊断器：每条 finding 都绑定真实源码行作为 quote。"""

    def __init__(self, tex_files, bib_files, corpus):
        self.tex = tex_files
        self.bib = bib_files
        self.corpus = corpus
        self.findings = []
        self.labels = {}
        self.refs = {}
        self.cites = {}
        self.bibkeys = set()
        self.classes = set()
        self.packages = set()

    def _emit(self, file, line, severity, kind, detail, quote):
        text = self.corpus[file]
        hit = bool(quote) and quote in text
        self.findings.append({
            "file": file, "line": line, "severity": severity,
            "type": kind, "detail": detail, "quote": quote,
            "locator": {"file": file, "line": line}, "verbatim_hit": hit,
        })

    def scan_bib(self):
        for p in self.bib:
            for key in BIB_RE.findall(self.corpus[p.name]):
                self.bibkeys.add(key.strip())

    def scan_tex(self):
        for p in self.tex:
            text = self.corpus[p.name]
            self.classes.update(x.strip() for x in CLASS_RE.findall(text))
            for grp in PKG_RE.findall(text):
                self.packages.update(x.strip() for x in grp.split(","))

            opens = BEGIN_RE.findall(text)
            closes = END_RE.findall(text)
            for env in sorted(set(opens)):
                a, b = opens.count(env), closes.count(env)
                if a != b:
                    self._emit(p.name, 0, "error", "environment_mismatch",
                               "%s: begin=%d end=%d" % (env, a, b), first_line(text))

            for lineno, line in enumerate(text.splitlines(), 1):
                if line.count("{") != line.count("}"):
                    self._emit(p.name, lineno, "warning", "brace_balance",
                               line.strip()[:200], line.strip()[:300])
                for key in LABEL_RE.findall(line):
                    self.labels.setdefault(key.strip(), []).append((p.name, lineno))
                for key in REF_RE.findall(line):
                    self.refs.setdefault(key.strip(), []).append((p.name, lineno, line.strip()[:300]))
                for group in CITE_RE.findall(line):
                    for key in group.split(","):
                        k = key.strip()
                        if k:
                            self.cites.setdefault(k, []).append((p.name, lineno, line.strip()[:300]))
                for img in IMAGE_RE.findall(line):
                    if not any(Path(f).name == Path(img).name for f in self.corpus):
                        self._emit(p.name, lineno, "warning", "missing_figure",
                                   img, line.strip()[:300])

            if not CLASS_RE.search(text):
                self._emit(p.name, 0, "warning", "missing_documentclass",
                           "未找到 \\documentclass", first_line(text))
            for field in ("title", "author"):
                m = re.search(r"\\%s\{([^}]*)\}" % field, text, re.I)
                if not m or not m.group(1).strip() or "TODO" in m.group(1).upper():
                    anchor = r"\begin{document}"
                    ln = next((i for i, x in enumerate(text.splitlines(), 1) if anchor in x), 1)
                    self._emit(p.name, ln, "warning", "template_required_field",
                               "%s 字段缺失或为 TODO" % field,
                               next((x.strip()[:300] for x in text.splitlines() if anchor in x), first_line(text)))
            for encoding_marker in MOJIBAKE:
                if encoding_marker in text:
                    self.emit_encoding(p.name, encoding_marker)
            for key, places in self.labels.items():
                if len(places) > 1:
                    self._emit(p.name, places[1][1], "error", "duplicate_label",
                               "%s 定义 %d 次: %s" % (key, len(places), places),
                               first_line(text))
                if key not in self.refs:
                    self._emit(p.name, places[0][1], "info", "unused_label", key, first_line(text))

    def emit_encoding(self, file, marker):
        self._emit(file, 0, "warning", "mojibake_suspect", "疑似乱码字符 " + marker,
                   first_line(self.corpus[file]))

    def audit_crossrefs(self):
        for key, places in self.refs.items():
            if key not in self.labels:
                for file, ln, quote in places:
                    self._emit(file, ln, "error", "undefined_ref", key, quote)
        for key in sorted(set(self.cites) - self.bibkeys):
            for file, ln, quote in self.cites[key]:
                self._emit(file, ln, "error", "missing_bib_key", key, quote)
        return sorted(set(self.refs) - set(self.labels)), sorted(set(self.cites) - self.bibkeys)


class Patch:
    """一次可回退的确定性替换；保存 before/after 以便逐步撤销。"""

    def __init__(self, file, before, after, reason):
        self.file, self.before, self.after, self.reason = file, before, after, reason

    def as_dict(self):
        return {"file": self.file, "before": self.before, "after": self.after,
                "reason": self.reason, "type": "reversible_replace"}

    @staticmethod
    def apply(text, patches):
        out = text
        for patch in patches:
            out = out.replace(patch.before, patch.after, 1)
        return out

    @staticmethod
    def revert(text, patches):
        out = text
        for patch in reversed(patches):
            out = out.replace(patch.after, patch.before, 1)
        return out


def build_plan(tex_files, bib_files):
    if not tex_files:
        return ["no .tex found; 待确认工程入口"]
    driver = "pdflatex -interaction=nonstopmode %s"
    plan = [driver % tex_files[0].name]
    if bib_files:
        plan.append("bibtex %s" % tex_files[0].stem)
        plan += [driver % tex_files[0].name, driver % tex_files[0].name]
    return plan


def build_env(diag, tex_files, bib_files, engine):
    facts = [
        ("tex_files", [p.name for p in tex_files], "observed"),
        ("bib_files", [p.name for p in bib_files], "observed"),
        ("documentclass", sorted(diag.classes) or ["not reported"], "observed"),
        ("packages_detected", sorted(diag.packages)[:40] or ["not reported"], "observed"),
        ("entry_file", tex_files[0].name if tex_files else "not reported", "observed"),
        ("labels", sorted(diag.labels), "observed"),
        ("tex_engine_detected", engine or "none", "observed"),
        ("compiler_version", "not reported（需 TeX 环境执行 --version 回填）", "not_observed"),
        ("compile_status", "not attempted（本脚本仅静态诊断，未假称编译成功）", "not_observed"),
    ]
    return [{"key": k, "value": v, "source": src} for k, v, src in facts]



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
    all_files = [p for p in sorted(indir.rglob("*")) if p.is_file() and p.name not in INPUTS]
    corpus = {p.name: read_text(p) for p in all_files if p.suffix.lower() in SRC_EXT}
    tex_files = [p for p in all_files if p.suffix.lower() == ".tex"]
    bib_files = [p for p in all_files if p.suffix.lower() == ".bib"]
    sources = [{"path": str(p), "sha256": sha256(p),
                "role": "tex" if p.suffix.lower() == ".tex" else "bib"}
               for p in all_files if p.suffix.lower() in SRC_EXT]

    diag = Diagnostician(tex_files, bib_files, corpus)
    diag.scan_bib()
    diag.scan_tex()
    missing_refs, missing_cites = diag.audit_crossrefs()
    issues = diag.findings

    patches = []
    for p in tex_files:
        text = corpus[p.name]
        if not re.search(r"\\title\{[^}]*\}", text):
            patches.append(Patch(p.name, r"\begin{document}",
                                 "%% TODO: 模板必填项缺失，请作者填写\n\\title{TODO: title}\n"
                                 + r"\begin{document}",
                                 "只插入 TODO 占位，不替作者撰写标题"))
        if not re.search(r"\\author\{[^}]*\}", text):
            patches.append(Patch(p.name, r"\begin{document}",
                                 "%% TODO: 模板必填项缺失，请作者填写\n\\author{TODO: author}\n"
                                 + r"\begin{document}",
                                 "只插入 TODO 占位，不替作者填写作者"))
        for key in missing_refs:
            before = r"\ref{%s}" % key
            if before in text:
                patches.append(Patch(p.name, before, "TODO:undefined-ref(%s)" % key,
                                     "无对应 \\label，改为 TODO 文本避免编译报错；可原样回退"))
    # 缺失的 \cite 键不改写：不删除、不编造，只作为 issue 与人工确认项。

    fixed = {}
    for p in tex_files:
        local = [x for x in patches if x.file == p.name]
        if local:
            patched = Patch.apply(corpus[p.name], local)
            restored = Patch.revert(patched, local)
            fixed[p.name] = {"original": corpus[p.name], "fixed": patched,
                             "roundtrip_ok": restored == corpus[p.name],
                             "patch_count": len(local)}

    engine = next((x for x in ("latexmk", "pdflatex", "xelatex", "lualatex")
                   if shutil.which(x)), None)
    plan = build_plan(tex_files, bib_files)
    env_records = build_env(diag, tex_files, bib_files, engine)
    env_map = {item["key"]: item["value"] for item in env_records}

    evidence = [{
        "claim": f["type"] + ": " + str(f["detail"])[:60],
        "locator": f["locator"], "quote": f["quote"],
        "source_id": f["file"], "verbatim_hit": f["verbatim_hit"],
    } for f in issues]
    if bib_files:
        first_bib = bib_files[0].name
        line = first_line(corpus[first_bib])
        evidence.append({"claim": "bib snapshot", "locator": {"file": first_bib, "line": 1},
                         "quote": line, "source_id": first_bib, "verbatim_hit": line in corpus[first_bib]})
    if tex_files:
        line = first_line(corpus[tex_files[0].name])
        evidence.append({"claim": "tex snapshot", "locator": {"file": tex_files[0].name, "line": 1},
                         "quote": line, "source_id": tex_files[0].name,
                         "verbatim_hit": line in corpus[tex_files[0].name]})

    def gate(name, passed, detail):
        return {"name": name, "passed": bool(passed), "detail": str(detail)}

    checks = [
        gate("tex_found", len(tex_files) > 0, "发现 %d 个 .tex" % len(tex_files)),
        gate("issues_classified",
             bool(issues) and all(f.get("file") and f.get("type") and f.get("severity")
                                  and f.get("locator") for f in issues),
             "分类问题 %d 条" % len(issues)),
        gate("undefined_refs_audited",
             all(any(f["type"] == "undefined_ref" and f["detail"] == k for f in issues)
                 for k in missing_refs),
             "未定义 \\ref: %s" % missing_refs),
        gate("missing_bib_keys_audited",
             all(any(f["type"] == "missing_bib_key" and f["detail"] == k for f in issues)
                 for k in missing_cites),
             "缺失文献键: %s" % missing_cites),
        gate("verbatim_all", bool(evidence) and all(e["verbatim_hit"] for e in evidence),
             "逐字回查 %d/%d" % (sum(1 for e in evidence if e["verbatim_hit"]), len(evidence))),
        gate("patches_reversible", bool(fixed) and all(v["roundtrip_ok"] for v in fixed.values()),
             "回退往返 %s" % {k: v["roundtrip_ok"] for k, v in fixed.items()}),
        gate("plan_and_env_present", bool(plan) and bool(env_records),
             "编译计划 %d 步，环境记录 %d 项" % (len(plan), len(env_records))),
        gate("contract_fields_present",
             isinstance(issues, list) and isinstance(plan, list) and isinstance(env_records, list),
             "issues/compile_plan/environment_record 均为列表"),
    ]
    parse_ok = bool(tex_files) and bool(corpus)
    all_pass = all(c["passed"] for c in checks)

    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)
    for name, payload in fixed.items():
        (outdir / (Path(name).stem + ".fixed.tex")).write_text(payload["fixed"], encoding="utf-8")
    (outdir / "undo.json").write_text(json.dumps(
        {"reversible": all(v["roundtrip_ok"] for v in fixed.values()),
         "patches": [x.as_dict() for x in patches],
         "howto": "按 patches 逆序把 after 替换回 before 即可撤销"},
        ensure_ascii=False, indent=2), encoding="utf-8")

    result = {
        "case_id": case.get("case_id", ""),
        "skill_id": SKILL_ID,
        "status": "success" if parse_ok and all_pass else "partial",
        "parse": {"status": "ok" if parse_ok else "failed",
                  "tex_files": len(tex_files), "bib_files": len(bib_files),
                  "source_files": len(corpus)},
        "case_status": "complete" if all_pass else "incomplete",
        "issues": issues,
        "compile_plan": plan,
        "environment_record": env_records,
        "result": {"issues": issues, "compile_plan": plan,
                   "environment_record": env_records},
        "environment_record_map": env_map,
        "undefined_refs": missing_refs,
        "missing_bib_keys": missing_cites,
        "fixed_tex": [{"file": k, "text": v["fixed"], "changed": v["fixed"] != v["original"],
                       "patch_count": v["patch_count"]} for k, v in fixed.items()],
        "repair_actions": [x.as_dict() for x in patches],
        "undo_artifact": "undo.json",
        "evidence": evidence,
        "verification": checks,
        "sources": sources,
        "uncertainty": [
            "未检测到 TeX 引擎或未执行真实编译，compiler_version/compile_status 标记 not reported，不编造编译日志。",
            "issues 中的 warning/info 是静态诊断结论，是否阻塞编译需在实际发行版中确认。",
        ],
        "changes": [
            {"before": "original .tex", "after": "%d reversible patches in main.fixed.tex" % len(patches),
             "type": "repair", "reason": "仅补 TODO 占位、把未定义 \\ref 改为 TODO 文本；不编造文献键、不删原内容"},
            {"before": "unknown build order", "after": "%d-step compile_plan" % len(plan),
             "type": "plan", "reason": "依据工程中的 .bib 依赖给出 pdflatex/bibtex 多遍顺序"},
            {"before": "unclassified LaTeX warnings", "after": "%d classified issues" % len(issues),
             "type": "diagnose", "reason": "逐条给文件、行号、严重级别与原文引用"},
        ],
        "needs_human_confirmation": [
            "在 TeX 环境执行 compile_plan 并回填真实编译日志与宏包/字体版本。",
            "为缺失文献键 %s 补充真实 .bib 条目；脚本未编造。" % missing_cites,
            "为未定义引用 %s 补 \\label 或确认删除；当前只做可回退 TODO 替换。" % missing_refs,
            "请作者填写 title/author 两个模板必填项。",
        ],
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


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
