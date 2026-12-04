#!/usr/bin/env python3
"""阅读03 文献翻译｜独立入口。

用法：
    python run.py --topic 01-translate
    python run.py --input /input --output /app/output

本脚本是本提交的 entry point（见 environment/resources.yaml）。
纯标准库实现，不访问网络，不发起任何模型请求；全部产物由一次确定性运行产出，
以保证在评测的请求数/时长预算内完成。
"""
import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "scripts"))

from solve import build_payload  # noqa: E402


def default_input():
    for p in ("/input", str(HERE / "input")):
        if Path(p).is_dir():
            return p
    return "/input"


def default_output():
    for p in ("/app/output", "/app/outputs"):
        if Path(p).is_dir():
            return p
    return "/app/output"


def write_all(output_dir, payload):
    """把 result.json 写到约定的两个位置：输出根与 execution/results/。"""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    doc = json.dumps(payload, ensure_ascii=False, indent=2)

    (out / "result.json").write_text(doc + "\n", encoding="utf-8", newline="\n")

    exec_dir = out / "execution" / "results"
    exec_dir.mkdir(parents=True, exist_ok=True)
    (exec_dir / "result.json").write_text(doc + "\n", encoding="utf-8", newline="\n")

    work = Path("/app/work")
    if work.is_dir():
        (work / "result.json").write_text(doc + "\n", encoding="utf-8", newline="\n")
    return out / "result.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default="01-translate")
    ap.add_argument("--input", default=None)
    ap.add_argument("--output", default=None)
    args = ap.parse_args()

    inp = args.input or default_input()
    out = args.output or default_output()

    if not Path(inp).is_dir():
        # 输入不可读时仍写出结构完整的 result.json，不让提交变成空壳
        payload = {
            "case_id": "",
            "status": "refuse",
            "result": {
                "segments": [], "glossary": [], "segment_count": 0,
                "untranslated_regions": {"input_unreadable": 1},
                "requested_scope": {"input_dir": str(inp)},
                "summary": "输入目录不可读，未产出译文。",
                "self_check": {
                    "parse_status": "ok", "parse_status_reasons": [],
                    "case_status": "incomplete", "case_status_reasons": ["输入目录不可读"],
                    "verification": [],
                },
                "run": {"status": "success", "elapsed_seconds": 0.0, "artifacts": []},
            },
            "evidence": [], "sources": [], "uncertainty": ["输入目录不可读"],
            "changes": [], "notes": ["未读取到输入，已如实标注。"],
        }
    else:
        payload = build_payload(inp, out)

    path = write_all(out, payload)
    print("wrote", path)
    print("segments=%d status=%s" % (
        payload.get("result", {}).get("segment_count", 0), payload.get("status")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
