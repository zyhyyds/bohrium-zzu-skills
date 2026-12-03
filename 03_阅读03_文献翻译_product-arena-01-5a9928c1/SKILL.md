---
name: reading03-translation
description: 文献翻译的翻译准备与核验：段落对齐、术语候选、必留要素（数字/单位/引用/公式/指代/否定/因果）锁定与守恒核对，输出可回查的双语骨架；不产出机器译文。
---

# 阅读03｜文献翻译


## Workflow

1. 读取 case.json 的 output_contract，确认四个必需字段。
2. 运行 scripts/solve_standalone.py 完成段落对齐与术语候选抽取。
3. 每段锁定 must_preserve：数字/单位/引用/公式/指代/否定/因果。
4. 核验每个 token 的原文偏移，结果写入 must_preserve_evidence。
5. translation 留空由人补写，不编造；逐字回查 evidence 的 quote。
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
