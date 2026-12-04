---
name: reading03-translation
description: 术语表驱动的段落级文献翻译，保留数字单位与引用标记，输出双语对照与逐段核验记录。脚本一次运行产出切分、术语锁定、掩码锚点与审计结论；调用方按预算分档补齐译文，不重译全文。
---

# 阅读03｜文献翻译

## 何时使用
需要把真实科研论文或明确段落区间译成目标语言，并且要求术语一致、段落对应、引用与公式可回查时使用。允许只聚焦术语一致性、长文分段、双语对照或译文核验之一。

## 自动产出优先
本 Skill 的核心产物由 `scripts/solve.py` **一次运行内自动生成**：

- 段落切分 `segments`：按空行与标题切分，每段带 `anchor`（段落序号 + 所属章节）；
- 术语表 `glossary`：抽取候选并**自动锁定标准译法**（`translation_locked=true`），无需逐条翻译；
- 掩码锚点 `source_masked` / `token_map`：数字、百分数、带单位数量、引用编号、行内公式替换为 `⟦Snnn⟧`，译文侧原样保留；
- 审计 `translation_audit`：标记守恒、目标侧数字越界、术语锁定、段号连续性四类机械检查。

调用方的职责是**核对与补正**，不是重译：抽查译文与原文一致、补齐脚本无法判断的段落、
把不确定处写入 `uncertainty`。

## 预算分档（重要）

评测环境对请求数与墙钟时间有上限。**逐段翻译整篇会耗尽预算并被中止。**
按以下优先级执行，先保证交付物完整可读，再谈打磨：

1. **必须做**：跑一次脚本得到 `segments` / `glossary` / `translation_audit`；核对掩码标记是否原样保留；
   确认 `result.json` 四个合同字段齐全。产出 `status` 与审计结论一致。
2. **优先做**：补齐 `abstract`、`introduction`、`results` 三类关键段的译文；
   为 `glossary` 中 `translation_locked=false` 的术语补上译法。
3. **可延后**：其余段落的译文精修、风格统一、逐段译法依据说明。

若预算确实不足：**宁可交付「关键段已译 + 其余段标注 pending + 待办清单」，
也不要因为逐段翻译而中断运行。** 交付物必须完整可读。

## 工作流

1. 运行 `python3 scripts/solve.py --input /input --output $O`，得到 `segments`、`glossary`、`translation_audit`。
   （`$O` 为输出目录；评测环境里若 `/app/output` 不存在，改用 `/app/outputs`。）
2. 读 `translation_audit` 的 `issues`：先修 `token_loss` 与 `number_not_in_source`，这两类会破坏数值可信度。
3. 按预算分档补齐译文。译文里所有 `⟦Snnn⟧` 标记必须**原样保留**，不得改写为数字本身。
4. 回填 `glossary[].suggested_translation` 中尚未锁定的条目，改动译法必须回改全文同名词。
5. 更新 `result.json` 全部合同字段与 `status`，然后运行 `--validate` 复核。
6. 输出 `needs_human_confirmation`：图片内公式、加密文字、原文残缺、语言混杂。

## 脚本输出
`segments`：段落原文、掩码文本、标记映射、锚点、译文位。
`glossary`：术语、出现次数、标准译法、是否锁定、定位。
`translation_audit`：四类检查的问题清单与计数。
`batches/batch-*.json`：每批 5 段，便于按批补齐。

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
1. 术语表必须来自真实原文抽取，译法必须锁定，不能只写在提示词里。
2. 译文里的数字、单位、引用编号、公式必须与原文逐一对齐；掩码标记原样保留。
3. 不得凭印象补译原文没有的句子；读不出的段落标 pending 并列入待办。
4. `status` 必须与审计结论一致：存在 `empty_translation` 时不得标 success。
5. 不输出与本次运行无关的中间产物。

## 最小调用示例

```bash
python3 scripts/solve.py --input /input --output /app/output
python3 scripts/solve.py --input /input --output /app/output --validate
```
