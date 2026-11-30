# 最小调用示例（非正式案例答案）

> 下文的字段名来自本 Skill 的真实输出契约；具体取值一律省略并标注为示例，
> 不冒充任何正式案例的运行结果。

## 1. 输入

`/input/case.json`、`/input/*.md|*.tex`（正文 + 文末条目）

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
    "references": "…（示例值省略，按实际案例填写）",
    "citation_points": "…（示例值省略，按实际案例填写）",
    "numbering_map": "…（示例值省略，按实际案例填写）",
    "check_results": "…（示例值省略，按实际案例填写）",
    "duplicates": "…（示例值省略，按实际案例填写）",
  "evidence": [
    {"claim": "…", "locator": {"file": "example.md", "line": 1}, "quote": "…"}
  ],
  "uncertainty": ["…"],
  "changes": [{"before": "…", "after": "…", "type": "…", "reason": "…"}],
  "needs_human_confirmation": ["…"]
}
```

输出条目结构、正文引用点、编号重排映射，以及重复/缺失/未引用的检查结论。

字段的完整定义见 `docs/FIELD_DICTIONARY.md`。
