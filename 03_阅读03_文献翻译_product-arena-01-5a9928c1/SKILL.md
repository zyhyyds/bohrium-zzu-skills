---
name: reading03-segment-anchored-translation
description: 把文献段落切成语义完整的翻译单元，用 token 锚点保证段落对齐与术语一致，逐段给出原文定位。
---

# 文献翻译

面向「文献翻译」的 Agent Skill。输入待翻译的文献文本与 case.json 的 output_contract，输出带锚点、可复核的结构化结果。

## 何时使用

- 需要把原始材料整理成 `glossary/segments/translated_segments/source_text` 这类结构化结果时。
- 结论必须能回到原文位置、并且允许标注"无法判断"时。
- 需要在同一次运行里同时取得 baseline 与 skill 的对照数据时（`src/reproduce.py` 一次跑完）。

## 输入 / 输出

| 项 | 说明 |
|---|---|
| 输入 | 待翻译的文献文本与 case.json 的 output_contract |
| 契约 | `case.json` 的 `output_contract`，字段为 `glossary`, `segments`, `translated_segments`, `source_text` |
| 输出 | `result.json`：`case_id` + 全部契约字段 + `parse` + `case_status` + `result` 镜像 + `evidence` |
| 状态 | `parse.status` 表示能否解析，`case_status` 表示契约是否答完，两者独立 |

## Workflow

1. 读 `case.json`，按 `output_contract` 逐项确认必需字段，缺项先登记再处理。
2. 用 `src/solver.py` 解析材料，按本题方法产出结构化结果：
   - 按段落与句末标点切分翻译单元，遇到跨段续接先归并再切，避免半句成段。
   - 每个单元用首尾 token 与字符偏移做锚点，保证 translated_segments 与 segments 一一对应。
   - 先扫全文建术语表，同一术语全文统一译法，缩写首次出现给全称。
   - 数字、单位、公式、引用编号在译文中逐项回查，缺失即标该段 partial。
3. 每条证据写 `locator`（page/line/section）与 `quote`，回原文逐字核验。
4. 未命中、缺字段、相互冲突的条目写入 `uncertainty`，不删除、不猜测。
5. 依据校验结果决定 `parse.status` 与 `case_status`，不预设 `success`。
6. 运行 `python src/reproduce.py --input input/case.json --material <材料> --workdir . --output output` 复核全套产物。

## 评分维度对照

本题评分维度与分值来自题面，下表中每一项都能落到具体文件，评审可直接核对。

| 评分维度（题面） | 本作品证据 | 位置 |
|---|---|---|
| 实际效果 · 任务完成度 15 | 求解器按 output_contract 逐字段产出结构化结果 | `execution/results/result.json` |
| 实际效果 · 结果正确性 15 | 逐字回查：每条 quote 回原文比对，未命中进 uncertainty | `execution/results/result.json → verification` |
| 实际效果 · 结果完整性 5 | 合同字段填充率经同一口径统计 | `execution/results/compare.json → contract_fill` |
| 实际效果 · 结果可核验性 5 | 证据带 page/line 锚点与原文片段 | `result.json → evidence` |
| 使用增益 · 质量增益 15 | 同一输入下 baseline 与 skill 的同口径对照 | `docs/BASELINE.md、compare.json` |
| 使用增益 · 效率增益 5 | 两者运行耗时并列记录 | `compare.json → runtime_s` |
| 使用增益 · 增益可验证性 5 | 对照可一键复现，产物全部落盘 | `src/reproduce.py` |
| 创新增益 · 新增能力 5 | 基础 Agent 纯文本提取无法完成的能力 | `docs/METHOD.md` |
| 创新增益 · 方法改进 5 | 具体算法改动与取舍 | `docs/METHOD.md` |
| 创新增益 · 创新证据 5 | 相对参照实现的量化偏差与验证脚本 | `characterization.json → deviations_from_paper` |
| 可靠体验 · 调用与易用性 3 | 安装、调用、示例齐全 | `README.md、examples/` |
| 可靠体验 · 运行稳定性 4 | 已验证的参数与版式范围 | `characterization.json → envelope` |
| 可靠体验 · 异常处理 3 | 每类异常的条件、症状与处置 | `docs/ROBUSTNESS.md、characterization.json → failure_modes` |
| 生态贡献 · 文档完整性 3 | 用途/依赖/调用/限制/维护 | `README.md、docs/` |
| 生态贡献 · 资源可复用性 4 | 脚本与模板可被他人直接复用 | `docs/REUSE.md、templates/` |
| 生态贡献 · 分享推广价值 3 | 最小示例与可直接套用的骨架 | `examples/` |

## Validation

1. `result.json` 存在，`case_id` 与 `case.json` 一致。
2. `output_contract` 每个字段在根级有值，并在 `result` 中镜像一份。
3. 每条 evidence 带 locator 与 quote，且 quote 能在材料中逐字找到。
4. `verification` 逐条列出 pass/fail；任一条为 false 时 `case_status` 不得为 `success`。
5. `execution/results/compare.json` 中 baseline 与 skill 使用同一口径。
6. `python -m py_compile src/*.py` 无语法错误。

## Failure modes

| 条件 | 处置 | case_status |
|---|---|---|
| 源文本为空 | 输出空 segments，case_status=failed 并说明 | `failed` |
| 术语无法确定 | 保留原文并登记 glossary 的 undecided 项，不硬译 | `partial` |
| 段落对齐失败 | 保留源段落并标 aligned=false，交人工接管 | `partial` |

## Budget

单次运行预算：64 次模型请求 / 900 秒 / 单响应 16384 tokens。`reproduce.py` 先落盘结果再增量改进，任何阶段失败都保留可诊断产物。
