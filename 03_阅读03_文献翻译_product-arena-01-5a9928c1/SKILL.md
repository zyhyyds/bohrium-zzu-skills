---
name: scientific-literature-translator
description: 把文献段落切成语义完整的翻译单元，用 token 锚点保证原文与译文逐段对齐，并先建术语表统一全文译法。用于论文翻译、双语对照出版、译稿质检。保留原文段落边界与字符偏移；术语无法确定时保留原文并登记undecided，不硬译；不合并段落、不省略公式与引用编号。
---

# 文献翻译

主结果由脚本生成，定向补写由调用方 Agent 阅读**当前材料**后完成。不要从材料名、领域标签或记忆里猜补数据。

## 路径约定

| 变量 | 含义 | 默认值 |
|---|---|---|
| `$S` | Skill 安装目录，由调用方显式指定 | `/skills/weekly-skill` |
| `$I` | 输入目录，含 `case.json`、`task.md` 与材料 | `/input` |
| `$W` | 工作目录 | `/app/work` |
| `$O` | 输出目录，最终 `result.json` 写在这里 | `/app/output` |

本地调试时用环境变量覆盖三个目录，所有步骤保持一致。全程把关键动作追加到 `$W/changes.jsonl`，每行一个 JSON：

```json
{"step": "parse", "action": "run solve.py", "output": "$O/result.json"}
```

## 流程（目标：≤ 20 次工具调用、≤ 12 分钟）

### 1. 看清输入（1 次调用）

```bash
cat "$I/case.json"
ls -la "$I"
```

确认 `output_contract` 字段：`glossary`、`segments`、`translated_segments`、`source_text`。字段名以 `case.json` 为准，不要按记忆里的名字填。

### 2. 生成主结果（1 次调用）

```bash
python3 "$S/scripts/solve.py" --input "$I" --output "$O"
```

写出 `$O/result.json`。这一步结束时磁盘上已经有一份可提交的结果，后续只做增量补写。

### 3. 按字段核对与补写（3–8 次调用）

1. 按段落与句末标点切分翻译单元，遇到跨段续接先归并再切，避免半句成段。
2. 每个单元用首尾 token 与字符偏移做锚点，保证 translated_segments 与 segments 一一对应。
3. 先扫全文建术语表，同一术语全文统一译法，缩写首次出现给全称。

补写时只读 `$I` 里的真实材料；某字段确实无法确定时写 `not_reported` 并说明缺什么，不要留空。

### 4. 校验与修复（1–3 次调用）

```bash
python3 "$S/scripts/solve.py" --input "$I" --output "$O" --validate
```

看 `verification` 逐条 pass/fail。任一为 false 时按 `uncertainty` 的提示修复后重跑，修不了就保留 fail 状态，不要改判为 pass。

### 5. 收尾自查（1 次调用）

确认三件事：`output_contract` 全部字段非空；每条 evidence 带 locator 与 quote；`case_id` 与输入一致。

## 输出字段

| 字段 | 说明 |
|---|---|
| `glossary` | output_contract 声明的第 1 个字段，见 references/schema.md |
| `segments` | output_contract 声明的第 2 个字段，见 references/schema.md |
| `translated_segments` | output_contract 声明的第 3 个字段，见 references/schema.md |
| `source_text` | output_contract 声明的第 4 个字段，见 references/schema.md |
| `evidence` | 每条含 `locator`（page/line/section）与 `quote`（原文逐字片段） |
| `uncertainty` | 无法判断、未命中、相互冲突的条目 |
| `verification` | 逐条检查项的 pass/fail 与说明 |
| `status` | 本次运行状态；`success` 只在全部检查通过时使用 |

详细字段定义见 `references/schema.md`，调用方式见 `references/usage.md`。

## 字段填写规则

| 字段 | 必填 | 允许空值 | 常见错误 |
|---|---|---|---|
| `glossary` | 是 | `[]` 或 `{}`，并在 `uncertainty` 说明缺什么 | 用通用模板填充、丢失材料自身结构 |
| `segments` | 是 | `[]` 或 `{}`，并在 `uncertainty` 说明缺什么 | 用通用模板填充、丢失材料自身结构 |
| `translated_segments` | 是 | `[]` 或 `{}`，并在 `uncertainty` 说明缺什么 | 用通用模板填充、丢失材料自身结构 |
| `source_text` | 是 | `[]` 或 `{}`，并在 `uncertainty` 说明缺什么 | 用通用模板填充、丢失材料自身结构 |

## 多材料与超长文档

- 输入目录有多份文件时，先 `ls` 确认哪些是正文、哪些是附件；主材料的选择依据写进 `$W/changes.jsonl`。
- 同一结论来自多份材料时，各自保留 locator，不做去重合并；冲突时按异常处置表处理。
- 单份材料超过 60 页或超出预算时，只覆盖能处理的部分，并在 `uncertainty` 写明已覆盖的页码范围，不假装覆盖全文。
- 材料含多语言时保留原文引文，译文另存字段，不把译文当 quote。

## 预算分配

| 阶段 | 建议调用次数 | 说明 |
|---|---|---|
| 看清输入 | 1 | 只读 `case.json` 与目录列表 |
| 生成主结果 | 1 | 跑一次脚本，确保磁盘上先有产物 |
| 字段核对与补写 | 3–8 | 按字段推进，每完成一批就重跑校验 |
| 校验与修复 | 1–3 | 只修 `verification` 明确指出的问题 |
| 收尾自查 | 1 | 核对字段非空、evidence 带 locator |

总预算 64 次模型请求 / 900 秒。任何阶段超预算时，**保留当前产物并写 `uncertainty`**，不要为了做完导致运行中断或输出为空。

## 常见错误

1. 把无法判断的字段留成空字符串 —— 应写 `not_reported` 并在 `uncertainty` 说明缺什么。
2. 用材料名或领域标签推测内容 —— 只读真实文件。
3. `quote` 写成自己转述的句子 —— 必须是原文逐字片段。
4. 校验失败时把 `fail` 改判成 `pass` 以求「全部通过」—— 保留真实状态。
5. 只跑脚本不做补写就提交 —— 脚本产物是可核验的骨架，未补写的字段仍是半成品。

## 规则

1. 所有结论必须能回到原文位置（页码/行号/区块 ID），不能回链的结论不进结果。
2. 读不出的内容写进 uncertainty 并说明原因，不用上下文猜测补全。
3. 同一字段出现相互矛盾的取值时，双方并存并标 conflict，不擅自择一。
4. 运行失败要早期落盘带原因的 failed 结果，不要跑到一半才发现没有产物。
5. 单次运行控制在 64 次模型请求 / 900 秒内，预算不足时保留当前产物并标注未完成项。

## 异常处置

| 症状 | 处置 |
|---|---|
| 源文本为空 | 输出空 segments，case_status=failed 并说明 |
| 术语无法确定 | 保留原文并登记 glossary 的 undecided 项，不硬译 |
| 段落对齐失败 | 保留源段落并标 aligned=false，交人工接管 |
| 输入为空目录 | `status=failed`，写明缺失项，不生成占位内容 |
| 脚本抛异常 | 查看 stderr；修不了则输出带 traceback 摘要的 failed 结果 |

## 最小调用示例

```bash
# 1) 单次生成
python3 "$S/scripts/solve.py" --input /input --output /app/output

# 2) 复核已有结果
python3 "$S/scripts/solve.py" --input /input --output /app/output --validate

# 3) 查看产出
python3 -c "import json;d=json.load(open('/app/output/result.json'));print(sorted(d))"
```
