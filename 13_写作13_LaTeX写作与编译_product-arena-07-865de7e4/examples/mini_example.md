# 最小调用示例（非正式案例答案）

> 下文的字段名来自本 Skill 的真实输出契约；具体取值一律省略并标注为示例，
> 不冒充任何正式案例的运行结果。

## 1. 输入

`/input/case.json`、`/input/*.tex`、`*.bib`、`*.cls`（LaTeX 工程）

## 2. 调用方式

```bash
python scripts/solve.py --input /input --output /app/output
```

运行后可在 `/app/output` 看到 `result.json`、`verification.json`、`comparison.json`、
`audit.json` 与 `change_log.md`。

如需复核已有结果：

```bash
python scripts/solve.py --validate --output /app/output
```

## 3. 示意输出（示例，非真实数据）

```json
{
  "case_id": "example-case-001",
  "status": "success | partial | unknown | refuse",
    "issues": "…（示例值省略，按实际案例填写）",
    "compile_plan": "…（示例值省略，按实际案例填写）",
    "environment_record": "…（示例值省略，按实际案例填写）",
    "fixed_tex": "…（示例值省略，按实际案例填写）",
    "repair_actions": "…（示例值省略，按实际案例填写）",
    "previews": "…（示例值省略，按实际案例填写）",
  "evidence": [
    {"claim": "…", "locator": {"file": "example.md", "line": 1}, "quote": "…"}
  ],
  "uncertainty": ["…"],
  "changes": [{"before": "…", "after": "…", "type": "…", "reason": "…"}],
  "needs_human_confirmation": ["…"]
}
```

输出分类问题、按工程生成的编译计划、真实环境记录、修复后的 .tex，以及编译预览状态。

字段的完整定义见 `docs/FIELD_DICTIONARY.md`。
