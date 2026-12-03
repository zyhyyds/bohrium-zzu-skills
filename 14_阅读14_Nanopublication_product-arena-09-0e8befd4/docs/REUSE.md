# 可复用性

assertions 结构对齐 nanopublication 的 assertion/provenance/publication-info 三层，可直接映射发布。

## 可直接复用的部分

| 资源 | 复用方式 |
|---|---|
| `src/metrics.py` | 任何"结构化 vs 朴素"的对照实验都可直接套用同一套指标 |
| `src/baseline.py` | 作为 baseline 条件的现成实现，替换 `_extract_flat` 即可换底层库 |
| `templates/` | 输出骨架，改字段名即可用于同类任务 |
| `examples/` | 最小输入与示意输出，可作为新案例的填写模板 |

## 接入下游

`result.json` 是纯 JSON，字段名稳定，可直接被知识库、标注平台或评测脚本消费；`evidence` 数组提供回原文定位，便于人工抽检。
