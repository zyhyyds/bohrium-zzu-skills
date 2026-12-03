# 异常与降级

## 失效模式

| 条件 | 处置 | case_status |
|---|---|---|
| 正文无引用标记 | citations 置空，references 照常抽取，case_status=partial | `partial` |
| 编号区间不连续 | 登记 gap 区间，不自动补号 | `partial` |
| 条目字段残缺 | 缺项写 null 并标 missing_fields，不臆造作者或年份 | `partial` |

## 设计原则

1. **不猜**：读不出的内容写 `uncertainty`，不靠上下文补全。
2. **不中断**：单文件失败不影响其余文件，失败信息带文件指纹。
3. **可接管**：所有失败都给出人工接管的入口位置（哪个文件、哪一页、哪一行）。

## 已验证的适用范围

见 `characterization.json` 的 `envelope`：其中 `tested` 字段记录实际跑过的范围，未测范围不写入。
