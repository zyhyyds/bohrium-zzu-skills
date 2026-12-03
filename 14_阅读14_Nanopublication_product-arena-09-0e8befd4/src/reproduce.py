# -*- coding: utf-8 -*-
"""Nanopublication 统一复现入口。

用法：
  python src/reproduce.py --input input/case.json [--material input/paper.pdf] [--workdir .] [--output output]

产出（相对 --workdir）：
  execution/run.txt                 真实运行日志（非空）
  execution/results/result.json     正式输出（含全部 output_contract 字段与 case_id）
  execution/results/baseline.json   baseline 条件输出
  execution/results/compare.json    客观指标对照
退出码：0 结果可用；1 解析失败（仍落盘可诊断产物）。
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _read_material(path):
    if not path or not os.path.exists(path):
        return ""
    if path.lower().endswith(".pdf"):
        try:
            from pypdf import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
        except Exception:
            return ""
    return open(path, encoding="utf-8", errors="replace").read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--material", default="")
    ap.add_argument("--workdir", default=".")
    ap.add_argument("--output", default="output")
    a = ap.parse_args()

    wd = os.path.abspath(a.workdir)
    res_dir = os.path.join(wd, "execution", "results")
    os.makedirs(res_dir, exist_ok=True)
    log_path = os.path.join(wd, "execution", "run.txt")
    lines = []

    def log(msg):
        lines.append(str(msg))
        print(msg)

    started = time.time()
    log("== run start ==")
    log("ran_at=" + time.strftime("%Y-%m-%dT%H:%M:%S"))
    log("python=" + platform.python_version() + " platform=" + platform.platform())
    log("case=" + os.path.abspath(a.input))
    log("material=" + (os.path.abspath(a.material) if a.material else "(none)"))

    case = json.load(open(a.input, encoding="utf-8"))
    fields = list((case.get("output_contract") or {}).keys())
    log("output_contract=" + json.dumps(fields, ensure_ascii=False))

    text = _read_material(a.material) if a.material else ""
    # 材料目录里可能不止一个正文文件（如 paper_a+paper_b、main.tex+refs.bib）。
    # quote 回源校验必须覆盖全部材料，否则第二个文件的引用会被误判为"未命中"。
    if a.material and os.path.exists(a.material):
        mdir = os.path.dirname(os.path.abspath(a.material))
        main_abs = os.path.abspath(a.material)
        extra = 0
        for name in sorted(os.listdir(mdir)):
            fp = os.path.join(mdir, name)
            if name in ("case.json", "task.md") or not os.path.isfile(fp):
                continue
            if os.path.abspath(fp) == main_abs:
                continue
            t = _read_material(fp)
            if t:
                text += "\n" + t
                extra += 1
        if extra:
            log("material_extra_files=" + str(extra) + " (merged for quote verification)")
    material_missing = False
    if a.material and not text:
        log("ERROR: material produced no text layer or path is unreadable: " + os.path.abspath(a.material))
        log("       (possible scan/encrypted PDF, non-existent path, or binary format)")
        material_missing = True
    log("material_chars=" + str(len(text)))

    rc = 0
    try:
        import solver
        t0 = time.time()
        skill = solver.solve(case, material_text=text, material_path=a.material or None)
        t_skill = time.time() - t0
        log("solver ok: parse.status=" + str((skill.get("parse") or {}).get("status"))
            + " case_status=" + str(skill.get("case_status")))
        if (skill.get("parse") or {}).get("status") == "failed":
            log("WARN: solver reported parse.status=failed; result is diagnostic only")
            rc = 1
        if material_missing:
            rc = 1
    except Exception:
        t_skill = 0.0
        skill = {"case_id": case.get("case_id"), "parse": {"status": "failed"}, "case_status": "failed"}
        log("solver FAILED")
        log(traceback.format_exc())
        rc = 1

    try:
        import baseline
        t0 = time.time()
        base = baseline.run(case, material_text=text, material_path=a.material or None)
        t_base = time.time() - t0
        log("baseline ok: paragraphs=" + str(len(base.get("paragraphs") or [])))
    except Exception:
        t_base = 0.0
        base = {}
        log("baseline FAILED")
        log(traceback.format_exc())

    try:
        import metrics
        cmp_ = metrics.compare(skill, base, fields, text, t_skill, t_base)
        log("compare=" + json.dumps(cmp_, ensure_ascii=False))
    except Exception:
        cmp_ = {}
        log("metrics FAILED")
        log(traceback.format_exc())

    for name, obj in (("result.json", skill), ("baseline.json", base), ("compare.json", cmp_)):
        p = os.path.join(res_dir, name)
        json.dump(obj, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        log("wrote " + p + " (" + str(os.path.getsize(p)) + " bytes)")

    out_dir = os.path.join(wd, a.output)
    os.makedirs(out_dir, exist_ok=True)
    outp = os.path.join(out_dir, "result.json")
    json.dump(skill, open(outp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("wrote " + outp + " (" + str(os.path.getsize(outp)) + " bytes)")

    log("wall_time_s=%.3f" % (time.time() - started))
    log("exit_code=" + str(rc))
    log("== run end ==")
    open(log_path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
