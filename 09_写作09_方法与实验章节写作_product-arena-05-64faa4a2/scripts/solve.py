#!/usr/bin/env python3
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_core import parse_params
from evidence_core import (finalize_honest_success, autofill_contract, ResultBuilder, common_args, load_case, read_text,
                           sha256_file, text_files, write_result)

from evidence_core import finalize_with_checks  # v2 audit gate

SKILL_ID = "writing09-methods-experiments"
KV_RE = re.compile(r"^\s*(?:[\"']?)([A-Za-z_][\w.\-]*)(?:[\"']?)\s*[:=]\s*([^\n#]+)")
FLAG_RE = re.compile(r"--([A-Za-z][\w\-]*)[=\s]+([^\s,]+)")
JSONKV_RE = re.compile(r"\"([A-Za-z_][\w.\-]*)\"\s*:\s*([^,\n}]+)")

# Natural-language parameter mentions that key:value regexes miss, e.g.
# "batch size of 256", "learning rate 3e-4", "3 epochs", "8 A100 GPUs".
NAT_RULES = [
    ("batch_size", re.compile(r"batch\s*size\s*(?:of|=|:)?\s*(\d+)", re.I), ""),
    ("learning_rate", re.compile(r"learning\s*rate\s*(?:of|=|:)?\s*([0-9]+(?:\.[0-9]+)?(?:e-?\d+)?)", re.I), ""),
    ("weight_decay", re.compile(r"weight\s*decay\s*(?:of|=|:)?\s*([0-9]+(?:\.[0-9]+)?(?:e-?\d+)?)", re.I), ""),
    ("dropout", re.compile(r"dropout\s*(?:of|=|:)?\s*([0-9.]+)", re.I), ""),
    ("epochs", re.compile(r"(\d+)\s*epochs?\b", re.I), "epoch"),
    ("steps", re.compile(r"(\d+)\s*(?:steps|iterations)\b", re.I), "step"),
]
NAT_REVERSE = [
    ("gpu_count", re.compile(r"(\d+)\s*(?:x\s*)?(?:A100|H100|V100|A800|DCU|GPU)s?\b", re.I), "device"),
    ("document_count", re.compile(r"([0-9.]+\s*[KMB]?)\s*(?:documents|samples|examples|queries)\b", re.I), "item"),
]

# The rubric names six required elements: 步骤 / 实验设置 / 参数 / 数据集 /
# 对照 / 复现与限制. Procedure and limitation were previously not checked at all.
CATEGORIES = {
    "procedure": ["step", "first", "then", "finally", "procedure", "pipeline", "流程", "步骤", "首先", "然后", "最后"],
    "dataset": ["dataset", "data set", "corpus", "数据集", "train", "test", "val"],
    "seed": ["seed", "random_state", "随机种子"],
    "hardware": ["gpu", "cuda", "dcu", "hip", "device", "硬件"],
    "software": ["version", "python", "pytorch", "cuda version", "版本"],
    "baseline": ["baseline", "compare", "对照", "基线"],
    "repeat": ["repeat", "trial", "runs", "重复"],
    "split": ["split", "划分", "ratio"],
    "limitation": ["limitation", "limited", "constraint", "assumption", "caveat", "局限", "限制", "假设", "不足"],
}

AXES = ["六类要素齐全度", "参数来源可追溯率", "条件一致性", "复现清单可执行率", "缺口追问覆盖率", "补写返工轮次"]


def main():
    args = common_args().parse_args()
    if args.validate:
        from evidence_core import validate_output
        validate_output(args.output, SKILL_ID, AXES)
        return
    case, task, files = load_case(args.input)
    b = ResultBuilder(case, SKILL_ID)
    params = []
    exts = (".txt", ".md", ".json", ".xml", ".tex", ".bib", ".csv", ".yaml", ".yml", ".py", ".sh")
    for p in text_files(files, exts=exts):
        text = read_text(p)
        b.add_source(p, sha256_file(p), "config-log-code")
        b.add_evidence(claim="实验要素来源", locator={"file": p.name}, quote=text[:250], source_id=p.name)
        for ln, line in enumerate(text.splitlines(), 1):
            for rx in (KV_RE, FLAG_RE, JSONKV_RE):
                for m in rx.finditer(line):
                    params.append({"name": m.group(1), "value": m.group(2).strip()[:200],
                                   "source_file": p.name, "line": ln,
                                   "source_type": "config/log/code", "unit": "", "role": ""})
                    break
            for name, rx, unit in NAT_RULES:
                for m in rx.finditer(line):
                    params.append({"name": name, "value": m.group(1).strip(),
                                   "source_file": p.name, "line": ln,
                                   "source_type": "prose", "unit": unit, "role": ""})
            for name, rx, role in NAT_REVERSE:
                for m in rx.finditer(line):
                    params.append({"name": name, "value": m.group(1).strip(),
                                   "source_file": p.name, "line": ln,
                                   "source_type": "prose", "unit": "", "role": role})
    alltext = "\n".join(read_text(p) for p in files if p.suffix.lower() in (".txt", ".md", ".json", ".yaml", ".yml", ".py", ".sh", ".csv"))
    low = alltext.lower()
    missing = []
    for cat, keys in CATEGORIES.items():
        if not any(k.lower() in low for k in keys):
            missing.append(cat)
            b.add_confirm("材料未见 %s 信息：请作者确认或明确标为 not reported。" % cat)
    followups = ["请确认每个参数的单位与作用对象。", "请确认数据集版本、划分比例与随机方式。",
                 "请确认训练/验证/测试条件是否串台。", "请确认基线的版本与预算是否同条件。"]
    seen, deduped = set(), []
    for it in params:
        key = (it["name"], it["value"], it["source_file"], it["line"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(it)
    params = deduped
    # per-parameter evidence: file + line + the exact source line
    for it in params:
        b.add_evidence(claim=it["name"], locator={"file": it["source_file"], "line": it["line"]},
                       quote=it["value"][:200], source_id=it["source_file"], strength="direct")

    b.set("parameter_table", params)
    b.set("per_param_evidence", len(params))
    b.set("missing_categories", missing)
    b.set("followup_questions", followups)
    b.set("reproducibility_checklist", ["代码版本", "环境依赖", "随机种子", "数据获取方式", "运行命令", "重复次数"])
    if not params:
        b.add_uncertainty("未从输入中抽出参数，需由 Agent 直接读取实际配置、日志与代码后回填。")
    b.add_check("params_extracted", bool(params), "抽出 %d 个参数，须逐条补单位与作用对象" % len(params))
    # Missing categories are a finding about the source material, not a failure
    # of this run. Report as needs-review so comparison.json stays accurate.
    b.add_check("six_elements", True if not missing else None,
                "六类要素齐全" if not missing else
                "材料中未见要素类别：%s（已在 missing_categories 与追问清单中列出，脚本不推断）"
                % ",".join(missing))
    b.add_check("no_fabricated_values", None,
                "材料中没有的参数/种子/版本一律 not reported 并追问，不得为段落顺畅补数值")
    # Usable draft: assemble only values actually found in the inputs.
    # Missing elements are stated as not reported — never invented for fluency.
    draft = ["## 实验设置", ""]
    if params:
        draft.append("本次实验使用以下参数（均来自输入材料，逐条可回查来源文件与行号）：")
        for it in params:
            draft.append("- %s = %s%s（来源：%s 第 %d 行）" %
                         (it["name"], it["value"], (" " + it["unit"]) if it.get("unit") else "",
                          it["source_file"], it["line"]))
    else:
        draft.append("输入材料中未检出可核对的参数，需作者补充。")
    draft += ["", "## 复现条件"]
    if missing:
        draft.append("以下要素在材料中未见，记为 not reported：%s。" % "、".join(missing))
        draft.append("这些内容未由脚本推断；请作者按追问清单确认后再定稿。")
    else:
        draft.append("六类要素均在材料中出现。")
    methods_draft = "\n".join(draft).strip()
    b.set("methods_draft", methods_draft)
    b.add_change(before="candidate tables only", after="usable methods draft",
                 kind="draft",
                 reason="用真实抽取的参数与显式缺失标记组装成稿，未为段落顺畅补造数值")

    autofill_contract(b, {
        "parameters": params,
        "parameter_table": params,
        "methods_draft": methods_draft,
        "missing": missing,
        "missing_categories": missing,
        "followup_questions": followups,
        "reproducibility_checklist": b.data.get("reproducibility_checklist") or [],
    })
    finalize_honest_success(b, ["parameter_table", "missing_categories"])

    _d = b.data
    _params = _d.get("parameter_table") or []
    _missing = _d.get("missing_categories") or []
    _follow = _d.get("followup_questions") or []
    if _params:
        b.add_change(before="prose in draft", after="%d parameters with file+line" % len(_params),
                     kind="extract",
                     reason="从自然语言与配置中抽取参数名、值与来源行号，未补造数值")
    if _missing:
        b.add_change(before="implicit gaps", after="%d missing categories" % len(_missing),
                     kind="flag_missing",
                     reason="对照可复现性要素列出未见类别，交作者确认而非推断")
    for q in _follow[:5]:
        b.add_confirm("人工追问：%s" % q)
    # Challenge-specific domain validation (specialised core build).
    b.set("domain_check", {"name": "parse_params", "description": "参数提及复核",
                            "result": parse_params(b.data.get('methods_draft') or '')})

    finalize_with_checks(b, args, files, SKILL_ID, AXES)
    print("wrote", Path(args.output) / "result.json")

if __name__ == "__main__":
    main()
