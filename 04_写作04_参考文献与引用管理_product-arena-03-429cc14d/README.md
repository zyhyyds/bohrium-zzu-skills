# 参考文献与引用管理

建立正文引用与参考文献条目的双向映射，检测编号断链、孤立条目与重复文献，输出可回滚的编号迁移方案。用于投稿前引用核查、参考文献整理、改投期刊时的格式与编号迁移。保留每个引用的正文位置与条目字段；重复条目给相似度而不擅自合并；不臆造缺失的作者或年份。

调用方式与字段规范见 `SKILL.md`、`references/usage.md`、`references/schema.md`。

```bash
python3 scripts/solve.py --input /input --output /app/output
```
