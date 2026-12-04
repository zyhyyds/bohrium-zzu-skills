# 文献翻译

把文献段落切成语义完整的翻译单元，用 token 锚点保证原文与译文逐段对齐，并先建术语表统一全文译法。用于论文翻译、双语对照出版、译稿质检。保留原文段落边界与字符偏移；术语无法确定时保留原文并登记undecided，不硬译；不合并段落、不省略公式与引用编号。

调用方式与字段规范见 `SKILL.md`、`references/usage.md`、`references/schema.md`。

```bash
python3 scripts/solve.py --input /input --output /app/output
```
