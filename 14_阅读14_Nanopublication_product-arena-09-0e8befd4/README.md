# Nanopublication

把文献结论拆成可发布的 nanopublication 断言：主张、证据、来源三层分离，逐条带原文引用与质量规则。用于知识图谱入库、断言级检索、结论可信度审计。无原文引用的主张降级为 hypothesis；同一主张多来源冲突时拆成多条各自带来源；不合并相互矛盾的结论、不替作者提高主张强度。

调用方式与字段规范见 `SKILL.md`、`references/usage.md`、`references/schema.md`。

```bash
python3 scripts/solve.py --input /input --output /app/output
```
