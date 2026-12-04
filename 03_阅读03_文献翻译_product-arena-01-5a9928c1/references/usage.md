# 调用说明与常见问题

## 标准调用

```bash
python run.py --topic 01-translate
```

也支持直接指定路径：

```bash
python run.py --input /input --output /app/output
```

输入目录需包含 `case.json`（含 `case_id` 与可选 `output_contract`）与待译材料
（`paper.md` / `*.txt` / `*.tex` 等纯文本或 Markdown）。输出目录会自动创建，
并写入 `result.json` 与 `execution/results/result.json`。

## 输出目录该用哪个

评测环境的候选输出根包含 `/app/output` 与 `/app/outputs`。
**以环境中实际存在的那个为准**：有 `/app/output` 就用它，否则用 `/app/outputs`。
`result.json` 必须落在该根目录下。

## 常见问题

**Q：审计报 `empty_translation` 很多条，`status` 怎么写？**
A：写 `partial`，并与 `self_check.case_status` 保持一致。存在空译文段时标 `success` 属于失实。
优先补齐摘要、引言、结果三类关键段，其余段落保留 `status: pending` 并列入 `uncertainty`。

**Q：`token_loss` 是什么？**
A：译文里没原样保留 `⟦Snnn⟧` 标记。掩码标记是防止译文改动数值的机制，必须补回。

**Q：`number_not_in_source` 是什么？**
A：译文里出现了源段落没有的数字。多半是翻译时把含义写死了（比如把「提升 12.5%」
译成「提升 13%」）。核对原文或删掉该数字。

**Q：术语表需要我逐条翻译吗？**
A：不需要。脚本已按标准译法自动定稿常见术语（`locked=true`）。
只有 `locked=false` 的条目需要你补 `rendering`。

**Q：译文必须译完全文吗？**
A：不必须。评测环境请求数上限 64、时长上限 900 秒（见 `self_check.axes.cost`），
逐段重译全文会耗尽预算并被中止。按 SKILL.md 的预算分档执行：先补关键段，
其余标注 pending，保证交付物完整可读。

**Q：正确性能不能自己验？**
A：不能。本机没有评分方的标准答案。`self_check.axes.correctness.measured` 如实写 `false`
并说明原因，同时报告可核对项（锚点、数字、引文），不以猜测填充。

**Q：原文读不出来怎么办？**
A：标 `pending` 并说明原因，列入 `uncertainty`，不要猜译。
