---
name: reading15-knowledge-graph
description: 从两篇独立论文抽实体关系、绑定逐边证据，支持至少三个真实查询，并处理跨篇别名与冲突。
---

# 阅读15｜文献知识图谱构建


## Workflow

1. 读取 case.json 的 output_contract 与两篇论文。
2. 运行 scripts/solve_standalone.py 抽取实体并分类。
3. 只在关系动词连接两实体时建边，每条边带 quote 与段落锚点。
4. 共现不建边；跨篇同形列入 cross_source_conflicts 不自动合并。
5. 生成三个真实查询，每个带 result/evidence/undetermined。
6. 确认 parse.status 与 case_status 分离且 verification 全通过。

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

单题预算 64 次模型请求 / 900 秒 / 单响应 16384 tokens。先运行脚本落盘可交付结果，再按缺口清单增量改进；预算不足时保留当前产物并写 uncertainty。
