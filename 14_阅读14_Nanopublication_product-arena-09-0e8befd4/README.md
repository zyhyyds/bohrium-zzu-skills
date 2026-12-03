# Nanopublication

把文献结论拆成可发布的 nanopublication 断言：主张、证据、来源三层分离，逐条带原文引用与质量规则。

## 目录

```
reading14/
├── SKILL.md                  Skill 本体（触发条件、流程、评分维度对照）
├── README.md                 本文件
├── arm_manifest.json         ARM v1.1 清单：入口、环境、运行证据
├── characterization.json     表征：量化偏差、适用包络、失效模式、敏感度
├── src/
│   ├── solver.py             求解器适配层（统一函数接口与异常边界）
│   ├── legacy_solver.py      提取实现本体
│   ├── baseline.py           baseline 条件（朴素对照）
│   ├── metrics.py            客观指标（两条件同口径）
│   └── reproduce.py          统一入口，一次跑出全部产物
├── execution/
│   ├── run.txt               真实运行日志（非空）
│   └── results/              result.json / baseline.json / compare.json
├── docs/                     METHOD / BASELINE / ROBUSTNESS / REUSE
├── examples/                 最小输入与示意输出（标注为示例）
└── templates/                可直接套用的输出骨架
```

## 依赖

- Python 3.9+
- `pypdf`（仅处理 PDF 时需要）：`pip install pypdf`
- 其余全部使用标准库，无网络依赖

## 调用

```bash
# 一次跑出 skill、baseline、指标对照与运行日志
python src/reproduce.py --input input/case.json --material input/paper.pdf --workdir . --output output
```

只调用求解器：

```python
import sys; sys.path.insert(0, "src")
import solver
result = solver.solve(case, material_path="input/paper.pdf")
```

## 输出

`execution/results/result.json` 的关键字段：

| 字段 | 含义 |
|---|---|
| `case_id` | 与输入一致 |
| `assertions` … | output_contract 全部字段，根级平铺 |
| `result` | 上述字段的镜像，兼容按 `result.xxx` 取值的评测器 |
| `parse.status` | `success` / `partial` / `failed` |
| `case_status` | 契约完成度，与 `parse.status` 独立判定 |
| `evidence` | 每条带 `locator` 与 `quote` |
| `uncertainty` | 无法判断、未命中、冲突项 |

## 限制

- 不替代人工判断：主张的学术价值、方法优劣不由本 Skill 评价。
- 无文字层扫描件需先做 OCR，本 Skill 会标记 `failed` 而不是猜测内容。
- 表格跨页续接合并仅在同一章节内生效，跨章节不自动合并。

## 维护

- 新增版式：在 `src/legacy_solver.py` 的版式分支扩展，并在 `characterization.json` 的 `envelope` 补一行。
- 新增指标：在 `src/metrics.py` 的 `compare()` 中追加，baseline 与 skill 必须同口径。
- 版本记录写在 `docs/METHOD.md` 末尾。
