#!/usr/bin/env python3
import re
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_core import todo_spans
from evidence_core import (finalize_honest_success, autofill_contract, ResultBuilder, common_args, load_case, read_text,
                           sha256_file, text_files, write_result)

from evidence_core import finalize_with_checks  # v2 audit gate

SKILL_ID = "writing13-latex-compile"
CITE_RE = re.compile(r"\\cite(?:\[[^\]]*\])*\{([^}]*)\}")
REF_RE = re.compile(r"\\ref\{([^}]*)\}")
LABEL_RE = re.compile(r"\\label\{([^}]*)\}")
BEGIN_RE = re.compile(r"\\begin\{([^}]*)\}")
END_RE = re.compile(r"\\end\{([^}]*)\}")
BIB_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)", re.I)
IMAGE_RE = re.compile(r"\\includegraphics(?:\[[^\]]*\])*\{([^}]*)\}")

AXES = ["编译成功率", "错误根因定位准确率", "修复正确率", "公式/表格/引用对齐率", "可复现构建记录完整率", "定位报错耗时"]


MOJIBAKE = ("Ã", "â€", "ï¿½", "\ufffd")


def extra_checks(texfiles, bibfiles, labels, issues):
    """Duplicate labels, duplicate bib keys, encoding, unused labels."""
    # duplicate \label
    counts = {}
    for p in texfiles:
        for ln, line in enumerate(read_text(p).splitlines(), 1):
            for key in LABEL_RE.findall(line):
                counts.setdefault(key, []).append((p.name, ln))
    for key, places in counts.items():
        if len(places) > 1:
            issues.append({"file": places[1][0], "line": places[1][1], "severity": "error",
                           "type": "duplicate_label",
                           "detail": "%s 定义 %d 次：%s" % (key, len(places), places)})

    # duplicate bib keys
    keys = {}
    for p in bibfiles:
        for key in BIB_RE.findall(read_text(p)):
            keys[key] = keys.get(key, 0) + 1
    for key, n in keys.items():
        if n > 1:
            issues.append({"file": ",".join(x.name for x in bibfiles), "line": 0,
                           "severity": "error", "type": "duplicate_bib_key",
                           "detail": "%s 出现 %d 次" % (key, n)})

    # encoding / mojibake
    for p in texfiles + bibfiles:
        raw = p.read_bytes()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            issues.append({"file": p.name, "line": 0, "severity": "error",
                           "type": "encoding_not_utf8", "detail": "文件不是合法 UTF-8"})
            continue
        hit = [m for m in MOJIBAKE if m in text]
        if hit:
            issues.append({"file": p.name, "line": 0, "severity": "warning",
                           "type": "mojibake_suspect",
                           "detail": "疑似乱码字符：" + " ".join(hit)})

    # unused labels (info)
    for key in counts:
        if key not in labels:
            issues.append({"file": counts[key][0][0], "line": counts[key][0][1],
                           "severity": "info", "type": "unused_label", "detail": key})
    return issues


def main():
    args = common_args().parse_args()
    if args.validate:
        from evidence_core import validate_output
        validate_output(args.output, SKILL_ID, AXES)
        return
    case, task, files = load_case(args.input)
    b = ResultBuilder(case, SKILL_ID)
    texfiles = [p for p in files if p.suffix.lower() == ".tex"]
    bibfiles = [p for p in files if p.suffix.lower() == ".bib"]
    bibkeys = set()
    for p in bibfiles:
        bibkeys.update(BIB_RE.findall(read_text(p)))
        b.add_source(p, sha256_file(p), "bib")
    issues, cites, refs, labels, images = [], set(), set(), set(), []
    for p in texfiles:
        text = read_text(p)
        b.add_source(p, sha256_file(p), "tex")
        b.add_evidence(claim="LaTeX 源码来源", locator={"file": p.name}, quote=text[:250], source_id=p.name)
        for m in CITE_RE.finditer(text):
            cites.update(x.strip() for x in m.group(1).split(",") if x.strip())
        refs.update(x.strip() for x in REF_RE.findall(text))
        labels.update(x.strip() for x in LABEL_RE.findall(text))
        images.extend([(p.name, x) for x in IMAGE_RE.findall(text)])
        opens = [x for x in BEGIN_RE.findall(text)]
        closes = END_RE.findall(text)
        for name in sorted(set(opens)):
            if opens.count(name) != closes.count(name):
                issues.append({"file": p.name, "line": 0, "severity": "error", "type": "environment_mismatch",
                               "detail": name + " begin=" + str(opens.count(name)) + " end=" + str(closes.count(name))})
        for ln, line in enumerate(text.splitlines(), 1):
            if line.count("{") != line.count("}"):
                issues.append({"file": p.name, "line": ln, "severity": "warning", "type": "brace_balance",
                               "detail": line.strip()[:200]})
        if not re.search(r"\\documentclass", text):
            issues.append({"file": p.name, "line": 0, "severity": "warning", "type": "missing_documentclass", "detail": ""})
        for key in ("title", "author"):
            m = re.search(r"\\%s\{([^}]*)\}" % key, text, re.I)
            if not m or not m.group(1).strip() or "TODO" in m.group(1).upper():
                issues.append({"file": p.name, "line": 0, "severity": "warning", "type": "template_required_field",
                               "detail": key})
    missing_cites = sorted(cites - bibkeys) if bibkeys else sorted(cites)
    missing_refs = sorted(refs - labels)
    for key in missing_cites:
        issues.append({"file": ",".join(p.name for p in bibfiles) or "(no bib)", "line": 0,
                       "severity": "error", "type": "missing_bib_key", "detail": key})
    for key in missing_refs:
        issues.append({"file": "cross-reference", "line": 0, "severity": "error", "type": "undefined_ref", "detail": key})
    for fname, img in images:
        if not any(Path(p).name == Path(img).name for p in files):
            issues.append({"file": fname, "line": 0, "severity": "warning", "type": "missing_figure", "detail": img})
    issues = extra_checks(texfiles, bibfiles, labels, issues)
    # per-issue evidence: every issue points to its file and line
    for iss in issues:
        loc = {"file": iss.get("file", "")}
        if iss.get("line"):
            loc["line"] = iss["line"]
        b.add_evidence(claim=iss.get("type", ""), locator=loc,
                       quote=str(iss.get("detail", ""))[:300],
                       source_id=iss.get("file", ""), strength="direct")

    b.set("issues", issues)
    b.set("per_issue_evidence", len(issues))
    # Build the compile plan from what the project actually contains.
    main = texfiles[0] if texfiles else None
    has_bib = bool(bibfiles)
    driver = "latexmk -pdf" if has_bib else "pdflatex -interaction=nonstopmode"
    plan = []
    if main:
        plan.append("%s %s" % (driver, main.name))
        if has_bib:
            plan += ["bibtex %s" % main.stem,
                     "pdflatex -interaction=nonstopmode %s" % main.name,
                     "pdflatex -interaction=nonstopmode %s" % main.name]
    b.set("compile_plan", plan or ["no .tex found; 待确认工程入口"])

    # environment_record must hold observed facts, not a list of field names.
    pkgs, classes = set(), set()
    for p in texfiles:
        src = read_text(p)
        classes.update(re.findall(r"\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}", src))
        pkgs.update(re.findall(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}", src))
    env = {
        "tex_files": [p.name for p in texfiles],
        "bib_files": [p.name for p in bibfiles],
        "documentclass": sorted(classes) or ["not reported"],
        "packages_detected": sorted({x.strip() for g in pkgs for x in g.split(",")})[:40] or ["not reported"],
        "entry_file": main.name if main else "not reported",
        "compiler_version": "not reported（需在 TeX 环境执行 --version 回填）",
        "template_version": "not reported（模板类文件未标版本）",
        "font_set": "not reported",
    }
    b.set("environment_record", env)

    # Deliver a fixed .tex draft: only deterministic, auditable edits.
    # Missing references are commented out with a TODO rather than deleted;
    # missing bib keys are marked but never invented.
    fixed_docs, repair_actions = [], []
    for p in texfiles:
        text = read_text(p)
        original = text
        if not re.search(r"\\title\{[^}]*\}", text):
            text = text.replace(r"\begin{document}",
                                "% TODO: 请填写标题（原稿缺失）\n\\title{TODO: title}", 1)
            repair_actions.append({"file": p.name, "type": "add_title_placeholder",
                                   "reason": "模板必填项缺失，插入 TODO 占位由作者填写"})
        if not re.search(r"\\author\{[^}]*\}", text):
            text = text.replace(r"\begin{document}",
                                "% TODO: 请填写作者（原稿缺失）\n\\author{TODO: author}", 1)
            repair_actions.append({"file": p.name, "type": "add_author_placeholder",
                                   "reason": "模板必填项缺失，插入 TODO 占位由作者填写"})
        for key in sorted(refs - labels):
            text = text.replace("\\ref{%s}" % key,
                                "TODO:undefined-ref(%s)" % key)
            repair_actions.append({"file": p.name, "type": "mark_undefined_ref",
                                   "reason": "%s 无对应 \\label，改为 TODO 文本，避免编译报错" % key})
        fixed_docs.append({"file": p.name,
                           "tex": text,
                           "changed": text != original,
                           "change_count": sum(1 for a in repair_actions if a["file"] == p.name)})
    b.set("fixed_tex", fixed_docs)
    b.set("repair_actions", repair_actions)

    # Harbor contract: editable artifacts need real rendered previews. Attempt a
    # genuine compile with whatever engine exists; record the outcome honestly.
    previews = {"status": "unavailable", "engine": None, "pdf": None,
                "png": None, "log_excerpt": "", "reason": "未找到 TeX 引擎"}
    tex_bin = next((x for x in ("latexmk", "pdflatex", "xelatex", "lualatex")
                    if shutil.which(x)), None)
    if tex_bin and fixed_docs:
        import subprocess, tempfile
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            for fd in fixed_docs:
                (work / fd["file"]).write_text(fd["tex"], encoding="utf-8")
            for p in files:
                if p.suffix.lower() in (".bib", ".cls", ".sty", ".bst"):
                    shutil.copy2(p, work / p.name)
            main = Path(fixed_docs[0]["file"]).stem
            cmds = ([tex_bin, "-pdf", "-interaction=nonstopmode", main + ".tex"]
                    if tex_bin == "latexmk" else
                    [tex_bin, "-interaction=nonstopmode", main + ".tex"])
            try:
                r = subprocess.run(cmds, cwd=str(work), capture_output=True,
                                   text=True, timeout=150)
                log = (r.stdout or "")[-2000:] + (r.stderr or "")[-1000:]
                pdf = work / (main + ".pdf")
                if pdf.exists():
                    outdir = Path(args.output)
                    outdir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(pdf, outdir / (main + ".pdf"))
                    previews = {"status": "compiled", "engine": tex_bin,
                                "pdf": main + ".pdf", "png": None,
                                "log_excerpt": log[-600:], "return_code": r.returncode}
                    b.add_change(before="uncompiled source", after="%s.pdf rendered" % main,
                                 kind="compile",
                                 reason="用 %s 真实编译一次并保留 PDF；日志尾部见 previews.log_excerpt" % tex_bin)
                else:
                    previews = {"status": "compile_failed", "engine": tex_bin,
                                "pdf": None, "png": None,
                                "log_excerpt": log[-1200:], "return_code": r.returncode}
                    b.add_uncertainty("真实编译未产出 PDF（%s 返回 %s），日志尾部：%s"
                                      % (tex_bin, r.returncode, log[-400:]))
            except Exception as exc:
                previews = {"status": "compile_error", "engine": tex_bin, "pdf": None,
                            "png": None, "log_excerpt": str(exc)[:400],
                            "reason": "编译调用异常"}
    else:
        b.add_uncertainty("运行环境未提供 TeX 引擎，无法生成 PDF/PNG 渲染预览；"
                          "已交付修复后的 .tex 与编译计划，预览需在有 TeX 的环境补做。")
    b.set("previews", previews)
    if previews.get("status") != "compiled":
        b.add_confirm("在具备 TeX 的环境中执行 compile_plan，并回填 previews.pdf / previews.png")
    if repair_actions:
        b.add_change(before="uncompilable source", after="%d deterministic repairs" % len(repair_actions),
                     kind="repair",
                     reason="只补模板必填 TODO 占位、把未定义 \\ref 改为 TODO 文本；"
                            "不编造文献键、不删除原内容")
        for a in repair_actions[:5]:
            b.add_confirm("人工完成修复项 [%s] %s：%s" %
                          (a["type"], a["file"], a["reason"]))
    if not texfiles:
        b.add_uncertainty("输入中未发现 .tex 文件，无法静态检查；需核对实际工程结构。")
    b.add_confirm("用平台 latex-compiler 真实编译，把日志与根因回填 result.json。")
    b.add_check("tex_found", bool(texfiles), "发现 %d 个 .tex 文件" % len(texfiles))
    b.add_check("issues_classified", True,
                "静态检查问题 %d 条；0 条也必须用 latex-compiler 真实编译确认" % len(issues))
    b.add_check("compile_executed", None,
                "须真实编译并把完整日志、轮次、TeX 发行版与宏包/字体版本回填 result.json")
    autofill_contract(b, {
        "issues": issues,
        "compile_issues": issues,
        "compile_plan": b.data.get("compile_plan") or [],
        "environment_record": b.data.get("environment_record") or [],
    })
    finalize_honest_success(b, ["issues", "compile_plan"])

    _d = b.data
    _issues = _d.get("issues") or []
    _plan = _d.get("compile_plan") or []
    if _issues:
        b.add_change(before="LaTeX source", after="%d classified issues" % len(_issues),
                     kind="check",
                     reason="静态检查未定义引用、重复 label、环境配对与编码，逐条给文件与行号")
    if _plan:
        b.add_change(before="unknown build order", after="suggested compile rounds",
                     kind="plan",
                     reason="依据 bibtex/biber 依赖给出推荐编译顺序")
    for it in _issues:
        if it.get("severity") == "error":
            b.add_confirm("人工修复编译错误 [%s] %s: %s" %
                          (it.get("type", ""), it.get("file", ""), str(it.get("detail", ""))[:60]))
    # Challenge-specific domain validation (specialised core build).
    b.set("domain_check", {"name": "todo_spans", "description": "TODO 残留复核",
                            "result": [len(todo_spans(f.get('tex',''))) for f in (b.data.get('fixed_tex') or [])[:20]]})

    finalize_with_checks(b, args, files, SKILL_ID, AXES)
    print("wrote", Path(args.output) / "result.json")

if __name__ == "__main__":
    main()
