# 使用增益对照

## 对照设计

同一次运行、同一输入、同一机器，只切换条件：

| 条件 | 实现 | 说明 |
|---|---|---|
| baseline | `src/baseline.py` | pypdf 逐页 extract_text() 直接拼接：不重排多栏、不识别章节、不还原表格，长文常见串栏与段落黏连。 |
| skill | `src/solver.py` | 本题方法（见 `docs/METHOD.md`） |

`src/reproduce.py` 在一次进程内先后执行两个条件，指标由 `src/metrics.py` 用同一口径计算，结果写入 `execution/results/compare.json`。

## 指标口径

| 指标 | 定义 |
|---|---|
| `contract_fill` | output_contract 中非空字段数 / 总字段数 |
| `evidence_items` | 同时具备 locator 与 quote 的证据条目数 |
| `structure` | 识别出的 sections / tables / table_rows 计数 |
| `quote_hit_rate` | 结果中每条 quote 去空白后回源文本命中的比例（逐字可核验口径） |
| `runtime_s` | 各条件实际墙钟耗时 |

## 实测结果

真实数值见 `execution/results/compare.json` 与 `execution/run.log`，本文件不复制数字以免与运行记录不一致。

## 可验证性

```bash
python src/reproduce.py --input input/case.json --material input/paper.pdf --workdir . --output output
```

任何第三方重复上述命令即可得到同一张 `compare.json`。这正是"增益可验证性"要求的证据形式。
