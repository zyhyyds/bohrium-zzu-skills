# 文献知识图谱构建

从文献构建带证据账本的知识图谱：实体与关系全部保留原文片段与页码，别名归一有据可查，跨文献冲突单独登记。用于文献知识库建设、实体关系抽取、跨文献一致性核查。只合并有证据支持的别名；同一关系方向矛盾时两条边并存并标 conflict；不凭字符串相似合并实体、不做多数表决。

调用方式与字段规范见 `SKILL.md`、`references/usage.md`、`references/schema.md`。

```bash
python3 scripts/solve.py --input /input --output /app/output
```
