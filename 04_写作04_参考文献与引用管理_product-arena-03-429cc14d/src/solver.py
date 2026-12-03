# -*- coding: utf-8 -*-
"""参考文献与引用管理 求解器适配层。

把 legacy_solver（上一代已验证的提取实现）包装成 solve(case, ...) 函数接口：
  - 统一异常边界，任何失败都返回带 reasons 的结构化结果，不抛裸异常
  - 保证返回值含 case_id / parse / case_status / result 与全部 output_contract 字段
  - 不向调用方暴露 legacy 的 CLI 细节
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

CONTRACT_FIELDS = ["references", "citations", "numbering_map", "duplicates"]


def _blank(case_id, reasons):
    r = {"case_id": case_id}
    for f in CONTRACT_FIELDS:
        r[f] = {}
    r["parse"] = {"status": "failed", "reasons": reasons}
    r["case_status"] = "failed"
    r["result"] = dict((k, r[k]) for k in CONTRACT_FIELDS)
    return r


def solve(case, material_text=None, material_path=None):
    case = case or {}
    case_id = case.get("case_id", "unknown")
    td = tempfile.mkdtemp(prefix="skillrun-")
    try:
        indir = os.path.join(td, "input")
        outdir = os.path.join(td, "output")
        os.makedirs(indir)
        os.makedirs(outdir)
        with open(os.path.join(indir, "case.json"), "w", encoding="utf-8") as fh:
            json.dump(case, fh, ensure_ascii=False)
        if material_path and os.path.exists(material_path):
            # 材料可能不止一个文件（如 main.tex + refs.bib）：整目录带入，
            # 但排除契约与任务说明，避免 solver 把它们当正文材料。
            src_dir = os.path.dirname(os.path.abspath(material_path))
            skip = {"case.json", "task.md"}
            for name in sorted(os.listdir(src_dir)):
                fp = os.path.join(src_dir, name)
                if os.path.isfile(fp) and name not in skip:
                    shutil.copy2(fp, os.path.join(indir, name))
        elif material_text:
            with open(os.path.join(indir, "material.txt"), "w", encoding="utf-8") as fh:
                fh.write(material_text)

        import legacy_solver
        old_argv = sys.argv
        sys.argv = ["legacy_solver", "--input", indir, "--output", outdir]
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                legacy_solver.main()
        finally:
            sys.argv = old_argv

        rp = os.path.join(outdir, "result.json")
        if not os.path.exists(rp):
            return _blank(case_id, ["legacy produced no result.json",
                                    "stdout_tail=" + buf.getvalue()[-400:]])
        with open(rp, encoding="utf-8") as fh:
            r = json.load(fh)
        if not isinstance(r, dict):
            return _blank(case_id, ["result.json is not an object"])
    except Exception as exc:
        return _blank(case_id, ["%s: %s" % (type(exc).__name__, exc)])
    finally:
        shutil.rmtree(td, ignore_errors=True)

    r.setdefault("case_id", case_id)
    for f in CONTRACT_FIELDS:
        r.setdefault(f, {})
    # 状态归一化：各题历史实现分别用 ok/complete/done，统一到 success，避免同一评分器下语义漂移
    parse = r.get("parse")
    if isinstance(parse, dict):
        pst = str(parse.get("status", "")).lower()
        if pst in ("ok", "complete", "done", "passed"):
            parse["status"] = "success"
        elif pst in ("error", "exception"):
            parse["status"] = "failed"
    r["result"] = dict((k, r.get(k)) for k in CONTRACT_FIELDS)
    # 路径归一化：把本次运行的临时目录绝对路径抹掉，改为相对的 input/xxx。
    # 否则同一输入两次运行会因临时目录不同而产出不同结果，且产物会带本地路径痕迹。
    return _relativize(r, td)


def _relativize(obj, td):
    """递归把字符串里的临时目录前缀替换为相对形式。"""
    if isinstance(obj, dict):
        return dict((k, _relativize(v, td)) for k, v in obj.items())
    if isinstance(obj, list):
        return [_relativize(v, td) for v in obj]
    if isinstance(obj, str):
        if td and td in obj:
            s = obj.replace(td + os.sep, "").replace(td + "/", "").replace(td, ".")
            return s.replace(chr(92), "/")
        return obj
    return obj
