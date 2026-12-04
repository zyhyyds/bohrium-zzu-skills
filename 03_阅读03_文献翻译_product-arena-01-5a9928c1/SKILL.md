---
name: reading03-translation
description: 术语表驱动的段落级文献翻译，保留数字单位与引用标记，输出双语对照与逐段核验记录。脚本一次运行产出切分、术语定稿、掩码锚点与审计结论；调用方按预算分档补齐译文，不重译全文。
---

# 阅读03｜文献翻译

## 用途与调用

本 Skill 用于把科研论文或指定范围翻译为可逐段核对的译文，重点保障术语一致、长文段落完整、
逻辑关系和数字公式不变。接到论文翻译、段落翻译、双语对照或译文核验任务时调用。
以 `/input/task.md` 的语种、范围、体裁和格式为准，按 `/input/case.json` 中 `output_contract` 交付。
先读取 `/input` 实际文件，不从标题、摘要或外部猜补缺页。

评测环境中实际可用的工具见 `environment/resources.yaml`，必须先读其来源、版本和使用说明。
无需安装未声明依赖。临时产物放 `/app/work`，契约要求的最终文件放 `/app/output`。

## 入口

```bash
python run.py --topic 01-translate
```

入口脚本是 `run.py`（见 `environment/resources.yaml`）。它调用 `scripts/solve.py` 完成一次
确定性运行，并把结果同时写到 `/app/output/result.json` 与
`/app/output/execution/results/result.json`。

## 自动产出优先

本 Skill 的核心产物由 `scripts/solve.py` **一次运行内自动生成，零模型请求**：

- 段落切分 `result.segments`：按空行与标题切分，每段带 `id`（S001 起连续）、`section`、
  `anchor`（段落序号 + 所属章节）；
- 术语表 `result.glossary`：抽取候选并**自动定稿标准译法**（`rendering`，`locked=true`），无需逐条翻译；
- 掩码锚点 `source_masked` / `token_map`：数字、百分数、带单位数量、引用编号、行内公式替换为
  `⟦Snnn⟧`，译文侧原样保留；
- 数字索引 `result.numbers_index` 与引用表 `result.citation_map`：逐段可回查；
- 自检 `result.self_check`：含 `parse_status`、`case_status`、`verification` 与六轴度量；
- 审计 `result.translation_audit`：标记守恒、目标侧数字越界、术语未定稿、段号连续性。

调用方的职责是**核对与补正**，不是重译：抽查译文与原文一致、补齐脚本无法判断的段落、
把不确定处写入 `uncertainty`。

## 预算分档（重要）

评测环境的请求数上限 64、墙钟上限 900 秒（见 `self_check.axes.cost`）。
**逐段翻译整篇会耗尽预算并被中止。** 按以下优先级执行，先保证交付物完整可读，再谈打磨：

1. **必须做**：跑一次入口脚本得到 `segments` / `glossary` / `self_check`；
   核对掩码标记是否原样保留；确认 `result.json` 顶层八键与 `result` 内字段齐全。
   `status` 与 `case_status` 必须一致。
2. **优先做**：补齐 `abstract`、`introduction`、`results` 三类关键段的 `target`；
   为 `glossary` 中 `locked=false` 的术语补上 `rendering`。
3. **可延后**：其余段落的译文精修、风格统一、逐段译法依据说明。

若预算确实不足：**宁可交付「关键段已译 + 其余段标注 pending + 待办清单」，
也不要因为逐段翻译而中断运行。** 交付物必须完整可读。

## 翻译工作流

1. 运行 `python run.py --topic 01-translate`，得到 `result.json`。
2. 读 `result.translation_audit.issues`：先修 `token_loss` 与 `number_not_in_source`，
   这两类会破坏数值可信度。
3. 按预算分档补齐 `segments[].target`。译文里所有 `⟦Snnn⟧` 标记必须**原样保留**，
   不得改写为数字本身。
4. 回填 `glossary[].rendering` 中尚未定稿的条目，改动译法必须回改全文同名词。
5. 更新 `status` 与 `self_check.case_status`，二者必须一致；
   存在 `empty_translation` 时不得标 `success`。
6. 输出 `uncertainty` 与 `needs_human_confirmation`：图片内公式、加密文字、原文残缺、语言混杂。

## 核对清单

- `/app/output/result.json`：顶层 `case_id` / `status` / `result` / `evidence` / `sources` /
  `uncertainty` / `changes` / `notes` 八个固定键齐全。
- 双语对照：每段 `source` 与 `target` 一一对应，`id`、顺序、范围一致。
- 术语表：`term` / `rendering` / `count` / `locked` 齐全，同一概念全篇译名一致。
- 译文核验：数字、单位、公式、引文、否定和限制条件均已对照；未读清内容不作补译。
- 自检：`parse_status` 为 `ok`；`verification` 各项 `result` 有明确取值。

## 失败处理

- 原文无文字层：标注 refuse 或 partial，不用 OCR 猜测冒充原文。
- 公式或表格为图片：保留占位标记并列入人工确认。
- 术语表内部冲突：列出冲突条目，不自行选一个。
- 原文为空或不可读：`status` 写 partial 并说明原因，不产出空壳 `success`。

## 触发边界

- 触发：输入目录存在真实科研材料（论文文本、PDF、稿件、文献库、配置/日志或 LaTeX 工程），
  且任务要求产出本次运行的结构化结果并能回到原文/源码定位。
- 不触发：用户只问文献内容、不要求译文或双语对照时不触发；不按题目标签臆造原文。

## 硬性规则

1. 术语表必须来自真实原文抽取，译法必须定稿，不能只写在提示词里。
2. 译文里的数字、单位、引用编号、公式必须与原文逐一对齐；掩码标记原样保留。
3. 不得凭印象补译原文没有的句子；读不出的段落标 pending 并列入待办。
4. `status` 必须与 `self_check.case_status` 一致：存在 `empty_translation` 时不得标 success。
5. 不输出与本次运行无关的中间产物。

## 最小调用示例

```text
输入：示意句 “We measured temperature at 4 °C.”；task.md 要求英译中
调用：python run.py --topic 01-translate
示意输出：S001 | source: 示意句 | target: 我们在 4 °C 下测量了温度。
```

示例只说明双语对齐，不得作为正式案例译文。最终字段名与文件清单必须遵循输入契约。
