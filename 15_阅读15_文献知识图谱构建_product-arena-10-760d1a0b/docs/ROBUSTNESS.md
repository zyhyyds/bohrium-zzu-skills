# 异常与降级

## 失效模式

| 条件 | 处置 | case_status |
|---|---|---|
| 实体仅字符串相似 | 不合并，登记 candidate_alias 待人工确认 | `partial` |
| 同一关系方向矛盾 | 两条边并存并标 conflict，不择一 | `partial` |
| 文献超长截断 | 记录处理页范围，未覆盖部分写入 uncovered_ranges | `partial` |

## 设计原则

1. **不猜**：读不出的内容写 `uncertainty`，不靠上下文补全。
2. **不中断**：单文件失败不影响其余文件，失败信息带文件指纹。
3. **可接管**：所有失败都给出人工接管的入口位置（哪个文件、哪一页、哪一行）。

## 已验证的适用范围

见 `characterization.json` 的 `envelope`：其中 `tested` 字段记录实际跑过的范围，未测范围不写入。
