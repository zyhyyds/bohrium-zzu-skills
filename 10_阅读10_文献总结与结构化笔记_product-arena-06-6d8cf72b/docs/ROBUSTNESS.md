# 异常与降级

## 失效模式

| 条件 | 处置 | case_status |
|---|---|---|
| 章节切分失败 | 退化为按页切分并在 field_dictionary 说明降级依据 | `partial` |
| 字段无定义 | 补入 field_dictionary 后再写该字段，不临时造字段 | `partial` |
| 跨章结论冲突 | 双条并存并标 conflict_chapter，不合并 | `partial` |

## 设计原则

1. **不猜**：读不出的内容写 `uncertainty`，不靠上下文补全。
2. **不中断**：单文件失败不影响其余文件，失败信息带文件指纹。
3. **可接管**：所有失败都给出人工接管的入口位置（哪个文件、哪一页、哪一行）。

## 已验证的适用范围

见 `characterization.json` 的 `envelope`：其中 `tested` 字段记录实际跑过的范围，未测范围不写入。
