---
name: reading03-translation
description: 术语表驱动的段落级文献翻译，保留数字单位与引用标记，输出双语对照与逐段核验记录。脚本一次运行产出切分、术语定稿、掩码锚点与题面要求覆盖登记；调用方按预算分档补齐译文，不重译全文。
---

# 文献翻译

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
确定性运行（**零模型请求**），并把结果同时写到 `/app/output/result.json` 与
`/app/output/execution/results/result.json`。

## 自动产出优先

`scripts/solve.py` 一次运行内产出全部结构化产物：

- **段落切分** `segments`：每段带 `id`（S001 起连续）、`section`、`anchor`（段落序号 + 章节）；
- **术语表** `glossary`：`term` / `rendering`（标准译名）/ `count` / `locked` / `locator`，
  常见术语由内置词表**自动定稿**，无需逐条翻译；
- **掩码锚点** `source_masked` / `token_map`：数字、百分数、带单位数量、引用编号、行内公式
  替换为 `⟦Snnn⟧`，译文侧原样保留；
- **数字索引** `numbers_index`、**引用表** `citation_map`：逐段可回查；
- **题面要求覆盖** `request_summary` / `request_coverage` / `request_coverage_summary`：
  从 `output_contract` 的每个字段推出一条要求，逐条登记回答状态、对应字段、匹配度与原文引用；
- **无法直译登记** `literal_gaps`：专有名词、习语、符号型单位逐条记录原因；
- **翻译任务书** `translation_brief` / `baseline`：规则、已定译名术语表、待回填段号；
- **回填模板** `audit_template`：必填字段与「无法翻译的条目保留 id 并写明原因」的约定；
- **自检** `self_check`：`parse_status` / `case_status` / `verification` / 六轴度量。

调用方的职责是**核对与补正**，不是重译。

## 预算分档（重要）

评测环境的请求数上限 64、墙钟上限 900 秒（见 `self_check.axes.cost`）。
**逐段翻译整篇会耗尽预算并被中止。** 按以下优先级执行：

1. **必须做**：跑一次入口脚本得到 `segments` / `glossary` / `request_coverage` / `self_check`；
   核对掩码标记是否原样保留；确认 `result.json` 顶层八键与 `output_contract` 四字段齐全；
   `status` 与 `self_check.case_status` 必须一致。
2. **优先做**：补齐 `abstract`、`introduction`、`results` 三类关键段的 `target`；
   为 `glossary` 中 `locked=false` 的术语补上 `rendering`。
3. **可延后**：其余段落的译文精修、风格统一、逐段译法依据说明。

若预算确实不足：**宁可交付「关键段已译 + 其余段标注 pending + 待办清单」，
也不要因为逐段翻译而中断运行。** 交付物必须完整可读。

## 翻译工作流

1. 盘点文件和任务范围。按原文顺序确定语种、目标语、要翻译的章节，并读 `output_contract`
   明确要交付哪些字段。若输入缺段或不可读，标明缺口而不代填。
2. 依原文形成稳定段落 ID（`S001` 起连续），保留章节号与图表编号。跨页断句仅在语法与版面
   连续时合并，避免重复和漏译。脚本已切分，**不要重新编号**。
3. 术语表已由脚本抽取并对常见术语自动定稿。回填 `glossary[].rendering` 中尚未定稿的条目；
   同形异义按含义分别锁定；改动译法必须回改全文同名词。
4. 按段翻译，维持原段落边界、编号、引文、公式、变量、单位与图表引用。
   保留否定、条件、比较范围、因果/让步、量词、时态和指代对象。
   不得为了流畅改变结论强度或把相关说成因果。
   所有 `⟦Snnn⟧` 标记**原样保留**，不得改写为数字本身。
5. 以源段 ID 列表为准核对有序对照，找出缺段、重复和错序。逐段比对数字、单位、公式、引文，
   再单独核对否定、条件和限定词。将缺失、错译及无法辨认的内容回写到对应段，保留未译原因。
6. 按原 `output_contract` 原样保留所有契约字段并在 `/app/output/result.json` 写入 `case_id`。
   对未翻译、未报告和无法判断分别说明，不能用省略号伪装完整。

## 核对清单

- `/app/output/result.json`：顶层 `case_id` / `status` / `result` / `evidence` / `sources` /
  `uncertainty` / `changes` / `notes` 八个固定键齐全。
- 契约字段：`glossary` / `segments` / `translated_segments` / `source_text` 四项都在 `result` 内。
- 双语对照：每段 `source` 与 `target` 一一对应，`id`、顺序、范围一致。
- 术语表：`term` / `rendering` / `count` / `locked` 齐全，同一概念全篇译名一致。
- 译文核验：数字、单位、公式、引文、否定和限制条件均已对照；未读清内容不作补译。
- 题面要求：`request_coverage` 中每条要求状态为 `answered` 或 `partial`，
  `partial` 必须在 `notes` 写明原因。
- 无法直译：`literal_gaps` 逐条有原因，译文保留原文。
- 自检：`parse_status` 为 `ok`；`verification` 各项 `result` 有明确取值。

## 失败处理

- 原文无文字层：标注 refuse 或 partial，不用 OCR 猜测冒充原文。
- 公式或表格为图片：保留占位标记并列入 `literal_gaps`。
- 术语表内部冲突：列出冲突条目，不自行选一个。
- 原文为空或不可读：`status` 写 partial 并说明原因，不产出空壳 `success`。

## 触发边界

- 触发：输入目录存在真实科研材料（论文文本、PDF、稿件、文献库、配置/日志或 LaTeX 工程），
  且任务要求产出本次运行的结构化结果并能回到原文/源码定位。
- 不触发：用户只问文献内容、不要求译文或双语对照时不触发；不按题目标签臆造原文。

## 硬性规则

1. 术语表必须来自真实原文抽取，译名必须定稿，不能只写在提示词里。
2. 译文里的数字、单位、引用编号、公式必须与原文逐一对齐；掩码标记原样保留。
3. 不得凭印象补译原文没有的句子；读不出的段落保留 `id` 并在 `notes` 写明原因。
4. `status` 必须与 `self_check.case_status` 一致：存在 `empty_translation` 时不得标 `success`。
5. 只输出题面与运行时契约要求的文件与字段，不添加无关产物。

## 最小调用示例

以下为**虚构翻译示意**，用于说明接口而非固定案例答案。

```text
输入：示意句 “We measured temperature at 4 °C.”；task.md 要求英译中
调用：python run.py --topic 01-translate
示意输出：S001 | source: 示意句 | target: 我们在 4 °C 下测量了温度。
```

示例只说明双语对齐，不得作为正式案例译文。最终字段名与文件清单必须遵循输入契约。
