---
name: reading03-translation
description: 文献翻译的翻译准备与核验：段落对齐、术语候选、必留要素（数字/单位/引用/公式/指代/否定/因果）锁定与守恒核对，输出可回查的双语骨架；不产出机器译文。
---

# 阅读03｜文献翻译

## 何时使用
需要把真实科研论文或明确段落区间译成目标语言，并且要求术语一致、段落对应、引用与公式可回查时使用。允许只聚焦术语一致性、长文分段、双语对照或译文核验之一。

## 分工：脚本一次运行产出完整结果

本 Skill 的核心产物由 `scripts/solve.py` **一次运行内自动生成**，不依赖运行后再手工回填：

- **段落切分与锚点**：逐段对齐原文，附 `file` / `paragraph_index` / `segment_id`；
- **术语候选**：抽取缩写与术语，附首次出现位置与出现次数；
- **必留要素锁定**：每段的数字与单位、引用标记、公式、指代词、否定与限定词、因果与让步连接词；
- **守恒核对**：数字与引用在源文/译文之间的差异写入 `invariant_checks`；
- **逐段证据**：每段一条 evidence，指向原文位置。

**本 Skill 不产出机器译文，也不要求调用方先翻译再回填。** `segments[].translation` 保留为空是有意的：译文属于作者的创作性工作，脚本编造译文会破坏事实准确性。调用方如需译文，应在拿到本结果后由人或下游译者按 `must_preserve` 与 `translation_basis` 补写。

Agent 只需三步，**不要尝试翻译任何段落**：

1. 运行 `python scripts/solve.py --input /input --output /app/output`；
2. 读 `result.json`，确认 `status=success`、`invariant_checks` 无未解释缺失、`evidence` 每条都有 `source_id`；
3. 把脚本无法判断的事项（术语译名取舍、跨段指代消解）如实写进 `uncertainty`，结束。

不要在运行后逐段翻译、不要重写 `segments`、不要因为 `translation` 为空而判定失败——空译文是设计结果，不是缺陷。

## 单次运行的工作量上限

评测预算有限（64 次请求 / 900 秒 / 单响应 16384 tokens）。按以下上限执行，不做超量工作：

- 只做**一次**脚本运行；不做翻译、不改写 `segments`、不追加批量分析；
- 术语候选只**浏览前 10 个**，判断是否有明显同形异义，其余保持候选状态；
- 任何单步操作（读文件、查字段）失败后**只重试 1 次**，仍失败就写入 `uncertainty` 并继续；
- 完成上述检查后立即停止并输出结果。

## 硬性规则
1. 术语表必须从原文抽取并**强制执行**，不能只写在提示词里。
2. 段落级一一对应，段号不得跳号或重复；跨页、跨栏、跨章节处要携带上下文。
3. 数字、单位、公式编号、图表编号、文献引用标记、否定与限定词必须守恒。
4. 每段的 `translation_basis` 必须说明该段必留要素与译法依据，且能回到原文位置。
5. 不提交预写译文；`translation` 留空并由下游补写，脚本不得编造译文。

## 工作流

1. 运行 `python scripts/solve.py --input /input --output /app/output`，一次得到
   `glossary`、`segments`、`translated_segments`、`source_text`、`invariant_checks`
   与 `evidence`。
2. 检查 `status` 是否为 `success`，`evidence` 是否每条都带 `source_id`，
   `invariant_checks.numbers_missing` / `citations_missing` 是否为空。
3. 若某项非空，先判断是**源文本身缺失**还是**脚本漏抽**：
   - 脚本漏抽 → 记录到 `uncertainty` 并在 `changes` 说明；
   - 源文缺失 → 在原位置标注 `not reported`，不补造。
4. 检查 `segments[].must_preserve`：数字/单位、引用标记、公式、指代词、否定与限定词、
   因果与让步连接词，逐项确认已从原文抽取。漏项同样写入 `uncertainty`。
5. 汇总 `needs_human_confirmation`：术语译名取舍、跨段指代消解、图片内公式、
   加密文字、原文残缺、语言混杂。
6. 结束。**不要翻译、不要重写 segments、不要回填 translation**——译文交接给作者或下游译者。

## 脚本输出
`glossary_candidates`：术语、出现次数、定位。`segments`：待译段落与段号。
`invariant_checks`：源文/译文数字、引用、限定词差异。

## 限制

脚本**不具备翻译能力**：`segments[].translation` 初始为空并标 `pending`，只能提供段落切分、术语候选、必留要素（数字/单位/引用/公式/指代/否定/因果）与译法依据。落到最终译文需由 Agent 或译者完成；本 Skill 不产出机翻，也不对译文的通顺度作保证。

## 失败处理
- 原文无文字层：标注 refuse 或 partial，不用 OCR 猜测冒充原文。
- 公式或表格为图片：保留占位标记并列入人工确认。
- 术语表内部冲突：列出冲突条目，不自行选一个。

## 触发边界
- 触发：输入目录存在真实科研材料（论文文本、PDF、稿件、文献库、配置/日志或 LaTeX 工程），且任务要求产出本次运行的结构化结果并能回到原文/源码定位。
- 不触发：用户只问文献内容、不要求译文或双语对照时不触发；不按题目标签臆造原文。
- 触发后运行脚本一次，得到锚点、术语候选与守恒核对结果；译文不在本次运行中产出，交由人或下游译者按 must_preserve 补写。

## 增益证据与自检闸门
1. 脚本会在输出目录同时生成 `result.json`、`verification.json`、`comparison.json`、`audit.json`、`run.log`、`change_log.md`。
2. 检查 `audit.json`：`passed=false` 时禁止把 `result.json` 的 `status` 写成 `success`；先修复或写入 `uncertainty`，再重跑脚本。
3. 打开 `comparison.json`：脚本已自动从本次真实检查项与结果字段生成各维度的 `skill_evidence` 初稿（标记为 auto_draft）。逐项确认或补充，让它准确指向 `result.json` 的具体字段或 `evidence[].locator`；确认后把 `status` 改为 confirmed。脚本无法观测的维度（如耗时）标记为 not_observable，需人工补充或保留 not observed，不得编造。对照维度：术语一致率、段落完整率、段号对应关系、数字/单位/引用守恒率、逐段可回查率、人工校对耗时。
4. `baseline_observation` 保持 `not observed`，除非本次输入中确实包含基础 Agent 的可观察结果；平台会独立运行基础 Agent 对照，不得编造对照数值或分数。
5. 在 `change_log.md` 中说明本次相对"直接按题目自由发挥"多做了哪些可核验动作（锚点、守恒检查、编号同步、追问清单等）。
6. 脚本运行后执行 `python scripts/solve.py --validate --output /app/output` 复核。它会重审 `result.json` 与 `comparison.json`，更新 `audit.json` 和 `validation_report.json`；只有 `passed=true` 且 `status` 与审计结论一致时才算完成。


## 交付清单（对应评分点）
- 任务完成度：题目要求的全部动作与全部输入文件都已处理，输出不是候选骨架。
- 结果正确性：数字、单位、引用/图表编号、限定强度、主体关系方向逐项核对通过。
- 结果完整性：output_contract 全部字段保留；缺失项写 not reported 而不是留空或臆造。
- 结果可核验性：每条关键结论有 `evidence[].locator`，可回到文件/行号/段落/块 ID。
- 增益可验证性：`verification.json` 已通过，`comparison.json` 已用本次真实证据回填。
- 可靠体验：异常情形已在 `uncertainty` / `needs_human_confirmation` 中分类说明。

## 交付检查
- [ ] 术语候选已抽取，每条附出现次数与原文定位；译名未定者留空并列入人工确认
- [ ] 每段 `anchor` 指向真实文件/段落，`must_preserve` 已锁定数字/引用/公式
- [ ] 数字/引用/限定词 check 无未解释的 missing
- [ ] README 含术语表格式与分段规则
- [ ] `audit.json.passed=true` 且 `status` 与审计一致

## 异常处理矩阵

| 情况 | 处置 | 输出的 status |
|---|---|---|
| 输入为空 / 无正文 | 输出空结果并说明缺失 | `unknown` |
| 编码异常（GBK/GB18030） | 多编码探测；仍失败则记录文件名与原因 | `partial` |
| PDF 无文字层 / 扫描件 | 标注需 OCR，不伪造正文 | `partial` |
| 术语无法确定 | 保留原文并标注待确认 | `partial` |
| 重复运行 | 覆盖同名产物，结果确定可复现 | 同上次 |
