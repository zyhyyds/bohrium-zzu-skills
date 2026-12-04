# 示例说明

## 输入

`case.json` 提供 `case_id` 与 `output_contract`（必须包含 `glossary` / `segments` /
`translated_segments` / `source_text` 四个字段）。待译材料以纯文本或 Markdown 放在同一输入目录，
脚本按空行与标题切分段落。

## 输出

一次运行写出：

- `result.json` — 主结果，含四个合同字段与 `translation_audit`
- `verification.json` / `audit.json` / `comparison.json` — 自检、合同审计与六轴对比
- `batches/batch-*.json` — 每批 5 段的交付切片
- `run.log` / `change_log.md` — 运行与变更记录

## 最小可跑示例

```bash
python3 scripts/solve.py --input examples/input --output /tmp/out
```

预期：`segments` 数量与源文段落数一致，`translation_audit.counts.masked_tokens > 0`，
`status` 为 `partial`（因译文位尚未由 Agent 补齐），审计 `issues` 中包含 `empty_translation`。

`examples/expected_output.json` 是真实跑出的截断样例，供字段结构参考。
