# 示例说明

## 输入

`case.json` 提供 `case_id` 与 `output_contract`。待译材料以纯文本或 Markdown 放在同一输入目录，
脚本按空行与标题切分段落。

## 输出

一次运行写出：

- `result.json` — 主结果，顶层八键 + `result` 内业务内容
- `execution/results/result.json` — 同一份文档的副本，便于按两种约定查找

## 最小可跑示例

```bash
python run.py --input /input --output /tmp/out
```

预期：`result.segment_count` 与源文段落数一致，`result.translation_audit.counts.masked_tokens > 0`，
`result.self_check.parse_status` 为 `ok`，`status` 与 `self_check.case_status` 一致
（译文位尚未由 Agent 补齐时为 `partial`），审计 `issues` 中包含 `empty_translation`。

`examples/expected_output.json` 是真实跑出的截断样例，供字段结构参考。
