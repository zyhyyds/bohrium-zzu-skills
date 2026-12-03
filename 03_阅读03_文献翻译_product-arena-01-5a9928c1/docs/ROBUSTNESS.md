# 异常与降级

## 失效模式

| 条件 | 处置 | case_status |
|---|---|---|
| 源文本为空 | 输出空 segments，case_status=failed 并说明 | `failed` |
| 术语无法确定 | 保留原文并登记 glossary 的 undecided 项，不硬译 | `partial` |
| 段落对齐失败 | 保留源段落并标 aligned=false，交人工接管 | `partial` |

## 设计原则

1. **不猜**：读不出的内容写 `uncertainty`，不靠上下文补全。
2. **不中断**：单文件失败不影响其余文件，失败信息带文件指纹。
3. **可接管**：所有失败都给出人工接管的入口位置（哪个文件、哪一页、哪一行）。

## 已验证的适用范围

见 `characterization.json` 的 `envelope`：其中 `tested` 字段记录实际跑过的范围，未测范围不写入。
