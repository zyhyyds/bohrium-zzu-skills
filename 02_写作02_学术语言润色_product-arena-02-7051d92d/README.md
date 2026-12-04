# 学术语言润色

对学术文本做最小编辑式润色：只改语言表达，把数字、单位、引用编号、专有名词与结论强度作为不变量逐项守恒。用于论文润色、审稿回复改写、投稿前语言检查。每条改动给出 before/after 与理由标签，改动率超阈值自动回退；不重写论证结构、不新增原文没有的论据、不替作者下结论。

调用方式与字段规范见 `SKILL.md`、`references/usage.md`、`references/schema.md`。

```bash
python3 scripts/solve.py --input /input --output /app/output
```
