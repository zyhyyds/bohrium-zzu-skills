# 阅读03｜文献翻译

术语表驱动的段落级文献翻译 Skill：一次运行产出段落切分、术语锁定、掩码锚点与机械审计，
调用方按预算分档补齐译文即可交付。

## 快速开始

```bash
python3 scripts/solve.py --input /input --output /app/output
python3 scripts/solve.py --input /input --output /app/output --validate
```

评测环境中若 `/app/output` 不存在，改为 `/app/outputs`。两者都可用时优先 `/app/output`。

## 输出物

| 文件 | 内容 |
|---|---|
| `result.json` | 主结果，含 `glossary` / `segments` / `translated_segments` / `source_text` 四个合同字段 |
| `verification.json` | 确定性自检记录（每项检查的 passed 状态） |
| `audit.json` | 合同字段与证据的交叉审计 |
| `comparison.json` | 六轴对比（术语一致率、段落完整率、段号对应关系、数值守恒率、逐段可回查率、人工校对耗时） |
| `batches/batch-*.json` | 每批 5 段的交付切片 |
| `run.log` / `change_log.md` | 运行记录与变更记录 |

## 设计要点

- **掩码锚点**：数字、百分数、带单位数量、引用编号、行内公式在 `source_masked` 中替换为
  `⟦Snnn⟧`，译文侧原样保留，从机制上防止译文擅自改动字面值。
- **术语先锁定**：`glossary[].suggested_translation` 由脚本按标准译法自动填充，
  `translation_locked=true` 表示已锁定；改译必须回改全文同名词。
- **机械审计**：`translation_audit` 检查标记守恒、目标侧数字越界、术语未锁定、段号连续性，
  以及译文缺失。任一不通过都会落到 `needs_human_confirmation`，不静默通过。
- **预算分档**：评测环境有请求数与时间上限，逐段重译全文会耗尽预算被中止。
  Skill 明确要求先补齐摘要/引言/结果三类关键段，其余段落标注 pending 并列入待办，
  保证交付物完整可读。

## 目录结构

```
SKILL.md              Skill 说明与执行规则
scripts/solve.py      主脚本：一次运行产出全部结构化产物
scripts/evidence_core.py  通用输出构建、审计与校验框架
references/schema.md  输出字段说明
references/usage.md   调用与常见问题
examples/             输入样例与期望输出
```
