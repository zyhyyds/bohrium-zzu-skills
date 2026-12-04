# 输出字段规范

## 顶层

| 字段 | 类型 | 来源 | 说明 |
|---|---|---|---|
| `case_id` | string | 输入 | 与 `case.json` 一致 |
| `blocks` | array/object | 见 output_contract | 根级与 `result.blocks` 各一份 |
| `structure` | array/object | 见 output_contract | 根级与 `result.structure` 各一份 |
| `sections` | array/object | 见 output_contract | 根级与 `result.sections` 各一份 |
| `figures` | array/object | 见 output_contract | 根级与 `result.figures` 各一份 |
| `tables` | array/object | 见 output_contract | 根级与 `result.tables` 各一份 |
| `evidence` | array | 脚本 | 每条 `{locator, quote, source_id, ...}` |
| `uncertainty` | array | 脚本/Agent | 无法判断项 |
| `verification` | array | 脚本 | 逐条检查结果 |
| `status` | string | 脚本 | `success` / `partial` / `failed` |

## 约定

1. 合同字段在根级与 `result` 镜像各出现一次，二者内容必须相同。
2. `locator` 至少含一种定位：`page`、`line`、`section` 或 `block_id`。
3. `quote` 必须是材料中的逐字片段，允许因换行产生的空白差异，不允许改写。
4. 任何 `not_reported` 都要在 `uncertainty` 里对应一条说明。
