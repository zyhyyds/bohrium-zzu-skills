# 异常与降级

## 失效模式

| 条件 | 处置 | case_status |
|---|---|---|
| 参数无出处 | 不写入 parameters，转入 missing_categories 并生成追问 | `partial` |
| 单位缺失 | 保留数值并标 unit=null，不猜量纲 | `partial` |
| 同一参数多处取值冲突 | 全部保留并标 conflict，按位置列出 | `partial` |

## 设计原则

1. **不猜**：读不出的内容写 `uncertainty`，不靠上下文补全。
2. **不中断**：单文件失败不影响其余文件，失败信息带文件指纹。
3. **可接管**：所有失败都给出人工接管的入口位置（哪个文件、哪一页、哪一行）。

## 已验证的适用范围

见 `characterization.json` 的 `envelope`：其中 `tested` 字段记录实际跑过的范围，未测范围不写入。
