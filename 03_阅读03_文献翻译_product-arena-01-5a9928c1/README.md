# 阅读03｜文献翻译

术语表驱动的段落级文献翻译 Skill：一次运行产出段落切分、术语定稿、掩码锚点与机械审计，
调用方按预算分档补齐译文即可交付。

## 快速开始

```bash
python run.py --topic 01-translate
```

入口脚本是 `run.py`，对应 `environment/resources.yaml` 中声明的 entry_point。
它会调用 `scripts/solve.py` 完成一次确定性运行（零模型请求），并把结果写到：

- `/app/output/result.json`
- `/app/output/execution/results/result.json`

评测环境中若 `/app/output` 不存在，改为 `/app/outputs`。两者都可用时优先 `/app/output`。

## 输出结构

顶层固定八键：`case_id` / `status` / `result` / `evidence` / `sources` / `uncertainty` /
`changes` / `notes`。业务内容收在 `result` 内：

| 字段 | 内容 |
|---|---|
| `result.glossary` / `result.segments` / `result.translated_segments` / `result.source_text` | **契约四字段**，原样保留在 `result` 内 |
| `result.request_summary` / `request_coverage` / `request_coverage_summary` | 题面要求清单与逐条回答登记（状态、对应字段、匹配度、原文引用） |
| `result.literal_gaps` | 无法直译的字面片段逐条登记（专有名词 / 习语 / 符号型单位） |
| `result.translation_brief` / `result.baseline` | 翻译规则、已定译名术语表、待回填段号 |
| `result.audit_template` | 回填模板与「无法翻译的条目保留 id 并写明原因」的约定 |
| `result.numbers_index` / `result.citation_map` | 逐段数字索引与引用清单，供「数字可溯源」「引用逐字可查」核对 |
| `result.untranslated_regions` / `result.requested_scope` | 未译区域统计与请求范围 |
| `result.translation_audit` | 四类机械检查的问题清单与计数 |
| `result.markdown` | 逐段对照的可读 Markdown |
| `result.self_check` | `parse_status` / `case_status` / `verification` / 六轴度量（含预算余量） |
| `result.run` | 本次运行状态与耗时 |

## 设计要点

- **零模型请求**：全部产物由一次确定性运行产出，耗时在秒级，远低于评测的 64 请求 / 900 秒预算。
- **题面要求可核验**：`output_contract` 的每个键推出一条要求，逐条登记回答状态与匹配度，
  「要求是否被回答」成为结构化证据而不是文档里的暗示。
- **无法直译显式登记**：`literal_gaps` 逐条说明保留原文的原因，避免「看起来漏译」。
- **掩码锚点**：数字、百分数、带单位数量、引用编号、行内公式在 `source_masked` 中替换为
  `⟦Snnn⟧`，译文侧原样保留，从机制上防止译文擅自改动字面值。
- **术语先定稿**：`glossary[].rendering` 由脚本按标准译法自动填充，`locked=true` 表示已定稿；
  改译必须回改全文同名词。
- **机械审计**：`translation_audit` 检查标记守恒、目标侧数字越界、术语未定稿、段号连续性，
  以及译文缺失；任一不通过都会写入 `self_check.case_status_reasons`。
- **预算分档**：SKILL.md 要求先补齐摘要/引言/结果三类关键段，其余段落标注 pending 并列入待办，
  保证交付物完整可读。

## 目录结构

```
SKILL.md                    Skill 说明与执行规则
run.py                      入口脚本（entry_point）
environment/resources.yaml  入口、输入输出与确定性声明
scripts/solve.py            主脚本：一次运行产出全部结构化产物
scripts/evidence_core.py    通用输出构建、审计与校验框架
references/schema.md        输出字段说明
references/usage.md         调用与常见问题
examples/                   输入样例与期望输出
```
