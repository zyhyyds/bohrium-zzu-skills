# 异常与降级

## 失效模式

| 条件 | 处置 | case_status |
|---|---|---|
| 无文字层 / 扫描件 | parse.status=failed，写明缺 OCR 层，输出空 blocks 并保留页码范围 | `failed` |
| 加密或权限受限 PDF | 记录加密标志，尝试空密码解密，失败则 failed 并给出文件指纹 | `failed` |
| 字体映射缺失导致乱码 | 保留原始码位并标 replacement=True，不猜字符 | `partial` |
| 合同字段无法填出 | 写 not_reported 并说明缺哪类版式，case_status=partial | `partial` |

## 设计原则

1. **不猜**：读不出的内容写 `uncertainty`，不靠上下文补全。
2. **不中断**：单文件失败不影响其余文件，失败信息带文件指纹。
3. **可接管**：所有失败都给出人工接管的入口位置（哪个文件、哪一页、哪一行）。

## 已验证的适用范围

见 `characterization.json` 的 `envelope`：其中 `tested` 字段记录实际跑过的范围，未测范围不写入。
