# 最小调用示例（非正式案例答案）

> 下文的字段名来自本 Skill 的真实输出契约；具体取值一律省略并标注为示例，
> 不冒充任何正式案例的运行结果。

## 1. 输入

`/input/case.json`、`/input/*`（实验记录、配置、日志、代码片段）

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
    "parameter_table": "…（示例值省略，按实际案例填写）",
    "methods_draft": "…（示例值省略，按实际案例填写）",
    "missing_categories": "…（示例值省略，按实际案例填写）",
    "followup_questions": "…（示例值省略，按实际案例填写）",
    "reproducibility_checklist": "…（示例值省略，按实际案例填写）",
  "evidence": [
    {"claim": "…", "locator": {"file": "example.md", "line": 1}, "quote": "…"}
  ],
  "uncertainty": ["…"],
  "changes": [{"before": "…", "after": "…", "type": "…", "reason": "…"}],
  "needs_human_confirmation": ["…"]
}
```

输出参数表（含来源行号）、方法与实验章节草稿、缺失类别与追问清单。

字段的完整定义见 `docs/FIELD_DICTIONARY.md`。
