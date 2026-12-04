# 文献文档解析

把真实科研 PDF 解析成带页码与区块锚点的结构化结果：正文行序、章节树、表格行列与单元格归属、图表题注、公式位置与参考文献条目。用于 PDF 提取、版式还原、证据回链与文档核验，覆盖英文双栏论文与中文文献。保留 page/block_id/bbox 级定位；无文字层扫描件明确标记 failed 而不猜测内容；不生成幻灯片、不替代人工判读公式语义。

调用方式与字段规范见 `SKILL.md`、`references/usage.md`、`references/schema.md`。

```bash
python3 scripts/solve.py --input /input --output /app/output
```
