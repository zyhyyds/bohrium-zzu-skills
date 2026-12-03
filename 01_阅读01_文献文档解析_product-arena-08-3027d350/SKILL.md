---
name: reading01-pdf-parsing
description: 解析真实科研 PDF 为带锚点的结构化块，聚焦一种版式问题，逐字保留原文并标出无法读取处。
---

# 阅读01｜文献文档解析


## Workflow

1. 读取 case.json 的 output_contract，逐项确认必需 key。
2. 用 scripts/solve_standalone.py 解析输入：PDF 按坐标重组行，文本按行分类。
3. 把每个块写成 block_id/kind/source/line/text，按页与行排序。
4. 脚本回原文逐字核验每个块的 quote，未命中写入 uncertainty。
5. 检查 parse.status 与 case_status：前者看能否解析，后者看合同是否答完。
6. 确认 result.json 根上既有平铺字段也有 result 镜像，evidence 带 locator。

## Validation

1. `result.json` 存在且 case_id 与 case.json 一致。
2. `parse.status` 与 `case_status` 都存在，且状态由校验决定。
3. output_contract 每个字段在结果根有值，并在 `result` 中镜像一份。
4. 每条 evidence 带 locator（file/line 或段落）与 quote。
5. 脚本已回原文逐字核验 quote，未命中项写入 uncertainty。
6. `verification` 逐条列出 pass/fail，全部为 true 才允许 status=success。
7. 运行 `python scripts/solve_standalone.py --validate --output /app/output` 复核。

## Failure modes

| 症状 | 动作 | case_status |
|---|---|---|
| 输入为空 / 无文字层 | parse.status=failed，输出空结构并说明缺失 | `failed` |
| 合同字段无法填出 | 写 not reported 或 missing_information，case_status=blocked | `partial` |
| evidence 逐字回查未命中 | 列出 block_id，写入 uncertainty，不删原文 | `partial` |
| 字段内部冲突（编号/别名/术语） | 列出冲突条目，不自动选一个 | `partial` |

## Budget

单题预算 64 次模型请求 / 900 秒 / 单响应 16384 tokens；先落盘结果，再增量改进。
