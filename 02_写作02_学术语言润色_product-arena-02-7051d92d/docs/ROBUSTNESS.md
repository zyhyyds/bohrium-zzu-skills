# 异常与降级

## 失效模式

| 条件 | 处置 | case_status |
|---|---|---|
| 文本为空或过短 | 返回原文并把 changes 置空，case_status=partial | `partial` |
| 不变量被破坏 | 该句回退为原文，在 changes 里标 reverted=true 与原因 | `partial` |
| 术语表冲突 | 以原文首次出现为准，冲突登记到 uncertainty | `partial` |

## 设计原则

1. **不猜**：读不出的内容写 `uncertainty`，不靠上下文补全。
2. **不中断**：单文件失败不影响其余文件，失败信息带文件指纹。
3. **可接管**：所有失败都给出人工接管的入口位置（哪个文件、哪一页、哪一行）。

## 已验证的适用范围

见 `characterization.json` 的 `envelope`：其中 `tested` 字段记录实际跑过的范围，未测范围不写入。
