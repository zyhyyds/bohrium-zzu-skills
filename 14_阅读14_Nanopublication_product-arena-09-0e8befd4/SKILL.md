---
name: reading14-nanopublication
description: 把论文结论拆成可独立判真的原子断言，绑定最小充分证据与来源元数据，导出机器可读结构。
---

# 阅读14｜Nanopublication


## Workflow

1. 读取 case.json 的 output_contract。
2. 运行 scripts/solve_standalone.py 以完整句为单位拆 assertions。
3. 每条断言绑定最小充分证据与原文位置。
4. 作者自述 We/Our 规范化为 this work 并标 author_claim。
5. 补全 title/authors/year/version/identifier 来源链。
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
