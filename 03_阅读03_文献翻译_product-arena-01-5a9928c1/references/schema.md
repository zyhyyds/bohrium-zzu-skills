# 输出字段说明

`result.json` 顶层是平台约定的固定八键，业务内容收在 `result` 内。

## 顶层固定键

| 字段 | 类型 | 说明 |
|---|---|---|
| `case_id` | string | 取自 `case.json` |
| `status` | string | `success` / `partial` / `refuse`，必须与 `result.self_check.case_status` 一致 |
| `result` | dict | 业务内容，见下 |
| `evidence` | list | 每条结论的锚点与来源 |
| `sources` | list | 输入文件清单（名称、类型、字节数、sha256） |
| `uncertainty` | list | 不确定项 |
| `changes` | list | 变更记录（kind / before / after / where / reason） |
| `notes` | list | 交付说明 |

## result 内字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `segments` | list | 段落对照。`id`（S001 起连续）、`section`、`source` 原文、`source_masked` 掩码文本、`token_map` 标记→字面值映射、`target` 译文、`anchor` 段落序号与章节、`status` 段落状态 |
| `translation_units` | list | 精简版逐段对照（`id` / `section` / `target`） |
| `glossary` | list | 术语表。`term` 原文术语，`rendering` 定稿译名，`count` 出现次数，`locked` 是否已定稿，`locator` 原文定位 |
| `glossary_size` | int | 术语条数 |
| `numbers_index` | list | 逐段数字索引。`id` / `section` / `values` |
| `citation_map` | list | 源文中的引用标记 |
| `untranslated_regions` | dict | 未译区域统计 |
| `requested_scope` | dict | 本次请求的范围（输入目录、任务文件、覆盖章节） |
| `translation_audit` | dict | 四类机械审计：`passed` / `issues` / `counts` |
| `markdown` | string | 逐段对照的可读 Markdown |
| `summary` | string | 一句话摘要 |
| `self_check` | dict | 自检，见下 |
| `run` | dict | 本次运行状态、耗时与产物清单 |

## self_check

| 字段 | 说明 |
|---|---|
| `parse_status` | `ok` 表示结果文档解析正常 |
| `parse_status_reasons` | 解析问题清单 |
| `case_status` | `complete` / `partial`，必须与顶层 `status` 一致 |
| `case_status_reasons` | 未完成原因（对应审计问题类型） |
| `verification` | 逐项核对记录：`check` / `result`（pass / fail / warn）/ `detail` |
| `axes.completion` | 段落完成率与空段清单 |
| `axes.verifiability` | 锚点率、数字率、引用率 |
| `axes.coverage` | 段落、章节、引用、词数覆盖 |
| `axes.correctness` | 正确性能否自测及原因（无标准答案时如实写明，不以猜测填充） |
| `axes.cost` | 耗时、模型请求数与预算余量 |

## 掩码标记

`⟦S001⟧`、`⟦S002⟧` …… 依次对应源文中的字面值：

```
原文：report a 12.5% nDCG gain over BM25 on three benchmarks
掩码：report a ⟦S001⟧ nDCG gain over BM25 on three benchmarks
映射：{"⟦S001⟧": "12.5%"}
```

译文必须原样保留这些标记。审计会检查标记守恒（`token_loss`）以及
译文是否出现源文没有的数字（`number_not_in_source`）。

## 审计问题类型

| type | 含义 | 处置 |
|---|---|---|
| `empty_translation` | 该段译文为空 | 必须补齐才能标 success |
| `token_loss` | 译文丢失掩码标记 | 补回原标记 |
| `number_not_in_source` | 译文出现源文没有的数字 | 核对来源或删除 |
| `glossary_unlocked` | 术语未定稿译名 | 填 `glossary[].rendering` |
| `segment_id_gap` | 段号不连续 | 按顺序重排 |
