# 使用说明

## 安装

```bash
git clone <repo> && cd <repo>
pip install -r requirements.txt   # 仅 PDF 相关题需要
```

## 目录约定

- `$S`：Skill 安装目录
- `$I`：输入目录（`case.json` + 材料）
- `$W`：工作目录
- `$O`：输出目录

## 三步跑通

```bash
export S=$(pwd)
python3 "$S/scripts/solve.py" --input /input --output /app/output
python3 "$S/scripts/solve.py" --input /input --output /app/output --validate
```

## 输入要求

`case.json` 至少含 `case_id` 与 `output_contract` 两个键；材料放在同一目录，脚本按扩展名识别。

## 输出位置

`/app/output/result.json` 为正式结果；`/app/work` 可放中间产物与 `changes.jsonl`。

## 限制

- 不评价学术价值与方法优劣，只做结构化与核验。
- 无文字层扫描件需要先 OCR，本 Skill 会标记 `failed` 而不是猜测内容。
- 单次运行预算 64 次模型请求 / 900 秒，超长文档可能只覆盖前若干页并在 `uncertainty` 标注范围。

## 维护

改动 `scripts/` 后跑一次 `--validate` 确认 `verification` 仍全通过；新增字段时同步更新 `references/schema.md`。
