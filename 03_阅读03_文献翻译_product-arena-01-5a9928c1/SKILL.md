---
name: scientific-literature-translator
description: 把科研文献按段落切成可对齐的翻译单元，用 ⟦Snnn⟧ 掩码锁住数字、引用编号、单位与公式，先冻结术语表再逐段翻译，最后用可复现的审计检查标记守恒与数字越界。用于文献翻译、双语对照、图表题注翻译、长文续译，以及给定译稿的复核。保留原文定位与段落边界；读不出的片段标 gap 而不猜；不做脱离原文的发挥，不擅自增删数值与引用。
---

# 阅读03｜文献翻译

主结果由脚本生成**骨架与掩码**，译文必须由调用方 Agent 逐段回填。
**空 `translation` 一律视为未完成，不得以 `pending` 状态交付。**

## 路径约定

| 变量 | 含义 | 默认 |
|---|---|---|
| `$S` | Skill 安装目录 | `/skills/weekly-skill` |
| `$I` | 输入目录（`case.json`、`task.md`、待译材料） | `/input` |
| `$W` | 工作目录 | `/app/work` |
| `$O` | 输出目录 | `/app/output` |

评测器的候选输出根包含 `/app/output` 与 `/app/outputs`（复数）。**以题面实际给出的输出根为准**：
若环境中存在 `/app/output`，写入它；否则写入 `/app/outputs`。两者都可用时优先 `/app/output`。
`result.json` 必须落在该根目录下，不要写到 Skill 安装目录、工作目录或仓库目录。

全程把关键动作追加到 `$W/changes.jsonl`，每行一个 JSON：

```json
{"step": "translate", "segment": "S003", "action": "filled translation"}
```

## 流程（目标：≤ 20 次工具调用、≤ 12 分钟）

### 1. 看清输入与范围（1 次调用）

```bash
cat "$I/case.json"; ls -la "$I"
```

确认 `output_contract`：`glossary`、`segments`、`translated_segments`、`source_text`。
记录目标语言、要求覆盖的章节、以及是否属于「复核已有译稿」任务。

### 2. 生成骨架与掩码（1 次调用）

```bash
python3 "$S/scripts/solve.py" --input "$I" --output "$O"
```

产出 `$O/result.json` 与 `$O/batches/batch-*.json`。此时磁盘上已有可提交结构，但译文为空。

**脚本做的事**：按段切分、抽术语候选、把字面值替换成 `⟦Snnn⟧` 并给出 `token_map`。

### 3. 冻结术语（1–2 次调用）

读 `result.json` 的 `glossary_candidates`，为每个术语填写 `suggested_translation`。
**先定死再动笔**：术语一旦确定，后文所有段必须沿用；若中途改译，要回改前面已经译完的段。

无法确定的术语（如新造词、缩写歧义）保留原文，并在 `uncertainty` 登记 `undecided`，不要硬译。

### 4. 逐段翻译（主要工作量，5–15 次调用）

按 `batches/batch-*.json` 分批处理。每段：

1. 读 `source`（原文）与 `source_masked`（掩码版），对照 `token_map` 理解每个标记代表什么；
2. 只翻译自然语言部分，**所有 `⟦Snnn⟧` 标记原样保留、位置不跨段**；
3. 把译文写回该段的 `translation`，`status` 改为 `done`；
4. 有争议或原文质量问题时写 `notes`。

**必须逐段完成**：交付前 `translated_segments` 里不允许有空的 `translation`。

### 5. 审计与修复（1–3 次调用）

```bash
python3 "$S/scripts/solve.py" --input "$I" --output "$O" --validate
```

脚本做四类检查：

| 检查 | 判定 | 修复方式 |
|---|---|---|
| `empty_translation` | 有段未填译文 | 回到第 4 步补译 |
| `token_loss` | 译文丢了 `⟦Snnn⟧` | 重读原文，把标记补回原位置 |
| `number_not_in_source` | 译文出现源文没有的数字 | 核对原句，删除或改回原值 |
| `glossary_unlocked` | 术语未逐条锁定 | 补 `suggested_translation` |

**修复靠重读原文重写该句，不能随便粘贴一个数字凑数。**

### 6. 收尾自查（1 次调用）

确认三件事：`translated_segments` 无空译文；`segments` 与 `translated_segments` 的 `segment_id` 一一对应且连续；`case_id` 与输入一致。

## 掩码规则

`⟦Snnn⟧` 是本 Skill 的核心机制，用于锁住**不该被翻译**的字面值：

| 掩码对象 | 示例 |
|---|---|
| 引用编号 | `[1]`、`[2,3]`、`[4-6]` |
| 百分数 | `12.5%` |
| 带单位数量 | `8 A100`、`300 ms`、`64 layers` |
| 行内公式 | `$O(n^2)$` |
| LaTeX 命令 | `\alpha{x}` |

**规则**：

1. 标记必须**原样**出现在译文的对应位置，不得改写、合并、删除。
2. 标记所在句子若被拆分或合并，标记归入语义上对应它的那一句。
3. 不得把标记「翻译」成具体数值——那是脚本回填的事。
4. 译文里出现的数字，必须能在该段 `source` 中找到；否则审计会报 `number_not_in_source`。

## 高风险句复核（七项）

以下七类最容易翻错，命中任一项时逐条对照原文核：

| # | 检查项 | 常见错误 |
|---|---|---|
| 1 | 指代对象 | 把 `it`/`this` 指错对象 |
| 2 | 否定与范围 | `not all` 译成「所有都不」 |
| 3 | 因果方向 | 把 A 导致 B 译反 |
| 4 | 比较方向 | `higher than` 译成「低于」 |
| 5 | 不确定性表述 | `may`/`suggest` 译成确定断言 |
| 6 | 分母与单位 | 漏掉「per token」「/GPU」 |
| 7 | 实验条件 | 丢掉 `on 8×A100`、`zero-shot` 等限定 |

发现错误时，在 `notes` 里写「原译 → 改译 + 依据」，不要静默覆盖。

## 输出字段

| 字段 | 说明 |
|---|---|
| `glossary` | 术语表，`suggested_translation` 必须逐条填写 |
| `segments` | 源段落，含 `source`、`source_masked`、`token_map`、`anchor` |
| `translated_segments` | 与 `segments` 一一对应，`translation` 必须非空 |
| `source_text` | 拼接后的原文，供回查 |
| `translation_audit` | 四类审计结果与计数 |
| `evidence` | 每条含 locator 与 quote |
| `uncertainty` | 读不出的片段、未定译法、原文质量问题 |
| `status` | 全部检查通过才可为 `success` |

字段定义见 `references/schema.md`，调用方式见 `references/usage.md`。

## 规则

1. 所有译文必须能回到原文段落（`segment_id` + `anchor`），不能回链的不进结果。
2. 读不出的片段写 `gap` 并给位置与原因，不猜测内容。
3. 术语全文统一；改译必须回改已译段落。
4. 交付前 `translated_segments` 不得有空 `translation`。
5. 不擅自增删数值、引用编号、单位与公式标识符。
6. 单次运行控制在 64 次模型请求 / 900 秒内，预算不足时完成当前批次并标注未完成范围。

## 异常处置

| 症状 | 处置 |
|---|---|
| 材料无文字层（扫描件） | `status=failed`，写明需 OCR，不生成占位译文 |
| 段落切分错乱（PDF 双栏） | 按语义边界人工重切，并在 `uncertainty` 记录重切依据 |
| 术语在文中前后不一致 | 以首次定义为准，冲突处并列并标 `term_conflict` |
| 某段源文残缺 | 标 `gap`，不补写 |
| 审计报 `number_not_in_source` | 重读原句改回，不要直接删数字了事 |

## 最小调用示例

```bash
# 1) 生成骨架与掩码
python3 "$S/scripts/solve.py" --input /input --output /app/output

# 2) 看分批与术语
ls /app/output/batches
python3 -c "import json;d=json.load(open('/app/output/result.json'));print(len(d['segments']),'segments')"

# 3) 回填译文后复核
python3 "$S/scripts/solve.py" --input /input --output /app/output --validate
```
