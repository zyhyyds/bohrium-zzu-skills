# 示例

## 最小输入

`case.json`：

```json
{"case_id": "EXAMPLE-NOT-A-FORMAL-CASE",
 "output_contract": {"polished_text": [], "...": []}}
```

## 调用

```bash
python3 "$S/scripts/solve.py" --input examples --output /tmp/out
```

## 说明

`case.json` 的 `case_id` 故意写成 `EXAMPLE-NOT-A-FORMAL-CASE`，表示它不是平台正式案例。
示例输出见 `expected_output.json`，是在本地示例输入上真实运行的结果，**不是**平台正式案例的答案。
