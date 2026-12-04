# 输出字段说明

`result.json` 顶层包含合同字段与辅助字段两组。

## 合同字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `glossary` | list | 术语表。`term` 原文术语，`suggested_translation` 标准译法，`translation_locked` 是否已锁定，`occurrences` 出现次数，`locator` 原文定位 |
| `segments` | list | 段落切分。`segment_id` 段号（S001 起连续），`source` 原文，`source_masked` 掩码文本，`token_map` 标记→字面值映射，`translation` 译文位，`anchor` 段落序号与所属章节，`status` 段落状态 |
| `translated_segments` | list | 与 `segments` 同构，作为双语对照视图 |
| `source_text` | string | 本次运行的完整源文 |

## 辅助字段

| 字段 | 说明 |
|---|---|
| `translation_audit` | 四类机械审计结果：`issues` 问题清单、`counts` 计数、`passed` 是否全过 |
| `citation_markers_in_source` | 源文中出现的引用标记 |
| `source_inventory` | 输入文件清单与 sha256 |
| `evidence` / `sources` | 证据链：每条结论对应的文件与引用片段 |
| `changes` | 变更记录（before / after / reason） |
| `uncertainty` | 不确定项 |
| `needs_human_confirmation` | 需人工确认项 |
| `status` | `success` / `partial` / `refuse`，必须与审计结论一致 |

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
| `glossary_unlocked` | 术语未锁定译法 | 填 `suggested_translation` |
| `segment_id_gap` | 段号不连续 | 按顺序重排 |
