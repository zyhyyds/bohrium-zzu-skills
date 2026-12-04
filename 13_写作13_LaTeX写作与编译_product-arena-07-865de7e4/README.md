# LaTeX 写作与编译

静态诊断 LaTeX 工程：定位未定义引用、缺包、括号与环境失配，给出可回退的最小补丁与多趟编译计划。用于投稿前编译排错、模板迁移、无人值守批量修复。不依赖 TeX 引擎即可给出行级问题清单；缺 .bib 或图片时登记 missing_asset 并继续诊断；不伪造编译日志、不声称未执行的编译已通过。

调用方式与字段规范见 `SKILL.md`、`references/usage.md`、`references/schema.md`。

```bash
python3 scripts/solve.py --input /input --output /app/output
```
