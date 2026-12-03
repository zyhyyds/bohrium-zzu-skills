# 示例说明

`case_example.json` 是最小输入骨架，`case_id` 故意写成 `EXAMPLE-NOT-A-FORMAL-CASE`，
表示它不是平台正式案例。

## 调用

```bash
python src/reproduce.py --input examples/case_example.json --workdir . --output output
```

## 示意输出（示例，不是正式案例结果）

```json
{
  "case_id": "EXAMPLE-NOT-A-FORMAL-CASE",
  "polished_text": "…",
  "parse": {"status": "partial", "reasons": ["example input has no material"]},
  "case_status": "partial",
  "result": {"…": "合同字段镜像"}
}
```
