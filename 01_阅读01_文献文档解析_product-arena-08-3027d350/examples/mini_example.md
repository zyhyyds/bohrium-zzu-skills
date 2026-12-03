# 最小调用示例（非正式案例答案）

> 下文的字段名来自本 Skill 的真实输出契约；具体取值一律省略并标注为示例，
> 不冒充任何正式案例的运行结果。

## 1. 输入

`/input/case.json`（任务与 output_contract）、`/input/*.pdf` 或 `*.txt`（待解析文献）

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
    "blocks": "…（示例值省略，按实际案例填写）",
    "structure": "…（示例值省略，按实际案例填写）",
    "sections": "…（示例值省略，按实际案例填写）",
    "figures": "…（示例值省略，按实际案例填写）",
    "tables": "…（示例值省略，按实际案例填写）",
    "formulas": "…（示例值省略，按实际案例填写）",
    "footnotes": "…（示例值省略，按实际案例填写）",
    "page_furniture": "…（示例值省略，按实际案例填写）",
  "evidence": [
    {"claim": "…", "locator": {"file": "example.md", "line": 1}, "quote": "…"}
  ],
  "uncertainty": ["…"],
  "changes": [{"before": "…", "after": "…", "type": "…", "reason": "…"}],
  "needs_human_confirmation": ["…"]
}
```

输出带 block_id 与 page 的块、章节/图表/公式/脚注计数，以及被分离出的页眉页脚。

字段的完整定义见 `docs/FIELD_DICTIONARY.md`。
