---
name: reading01-pdf-layout-recovery
description: 把真实科研 PDF 解析成带页码锚点的结构化块：按坐标重组多栏阅读顺序，识别章节与表格，逐字保留原文并标出读不出的位置。
---

# 文献文档解析

## Workflow

1. 读 `case.json` 的 `output_contract`，确认必需字段：`blocks`、`structure`、`sections`、`figures`、`tables`。
2. 从 PDF 内容流取 (x, y, text) 三元组，按 y 聚类成行、按 x 判栏，重建阅读顺序而不是按流顺序拼接。
3. 用版式特征（字号、加粗、编号前缀）与标题正则双通道识别章节，交叉验证后才定层级。
4. 表格按行基线切分，再用列 x 区间做单元格归属；跨行跨列合并单元格记录 span 而不展开。
5. 每条证据写 `locator`（page/line/section）与 `quote`，回原文逐字核验，未命中写入 `uncertainty`。
6. 依据校验结果决定 `parse.status` 与 `case_status`，两者独立，不预设 `success`。

## Validation

1. `result.json` 存在，`case_id` 与 `case.json` 一致。
2. `output_contract` 每个字段在根级有值，并在 `result` 中镜像一份。
3. 每条 evidence 带 locator 与 quote，quote 能在材料中逐字找到。
4. `verification` 逐条 pass/fail；任一条 false 时 `case_status` 不得为 `success`。
5. `python src/reproduce.py --input input/case.json --workdir . --output output` 可复现全套产物。
6. `python -m py_compile src/*.py` 无语法错误。

## Failure modes

| 条件 | 处置 | case_status |
|---|---|---|
| 无文字层 / 扫描件 | parse.status=failed，写明缺 OCR 层，输出空 blocks 并保留页码范围 | `failed` |
| 加密或权限受限 PDF | 记录加密标志，尝试空密码解密，失败则 failed 并给出文件指纹 | `failed` |
| 字体映射缺失导致乱码 | 保留原始码位并标 replacement=True，不猜字符 | `partial` |

## Budget

64 次模型请求 / 900 秒 / 单响应 16384 tokens。先落盘结果再增量改进；失败时保留可诊断产物，不编造缺失状态。
