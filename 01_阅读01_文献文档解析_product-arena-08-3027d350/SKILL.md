---
name: reading01-pdf-parsing
description: 解析真实科研 PDF 为带锚点的结构化块，聚焦一种版式问题，逐字保留原文并标出无法读取处。
---

# 阅读01｜文献文档解析

## 何时使用
给到科研 PDF 或论文文本，要求提取正文、章节、表格、公式、图表题注，并要求结果能回到原文页码或区块时使用。只聚焦一种版式问题（多栏顺序、跨页表格、章节层级、公式符号、扫描件 OCR 之一），不要试图做完整 PDF 系统。

## 自动产出优先（v4）
本 Skill 的分工是明确的：

- **脚本自动完成**：块级正文、章节/图/表/公式计数、阅读顺序自检、文本质量诊断；
- **必须由 Agent 完成**：核对表格行归并是否符合原表、粘连词的分词修正、页眉页脚是否混入正文；这些需读原 PDF 页面图像判断，脚本不猜。

脚本产物是**可核验的骨架**，不是最终答案。只跑脚本不回填，等于交付半成品。自动产出的部分如下：
- 阅读类：块/章节/题注/表格/公式/引用位置直接从真实文件抽取，附页码与 block_id 锚点；
- 写作类：可安全自动化的改写（冗余表达、术语统一、编号连锁更新）直接落到成品文本；
- 结构化类：实体、关系、断言、参数、笔记卡片等由脚本按规则抽取并绑定来源。
Agent 的职责是**核对、修正与回填**：抽查脚本产物与原文是否一致、补齐脚本无法判断的部分（语义、专业译名、作者主张强度、译文）、把不确定项写入 `uncertainty`。
执行顺序按平台建议的**先落盘、再增量**：

1. 先跑脚本，把可交付的 `result.json` 与配套 json 写入 `/app/output`（此时已可提交）；
2. 再按缺口清单逐项回填，每完成一批就重跑脚本或 `--validate`，保证磁盘上始终有一份完整结果；
3. 预算（64 次请求 / 900 秒）不足时**停止回填并保留当前产物**，把未完成项写进 `uncertainty` 与 `needs_human_confirmation`，不要为了做完而导致运行中断或输出为空。

**必须由 Agent 完成的部分仍然要做**，但要按上面的顺序做，而不是一次性做完再落盘。

## 硬性规则
1. 只读 `/input` 里的实际材料；不按题目标签猜内容，不凭常识补原文。
2. 每个解析块都必须带 `source` 与 `block_id` 锚点；不能定位的结论不要写。
3. 图表与公式按结构元素识别，不解释科学含义。
4. 加密、无文字层、乱码、图片型表格分别标注，不混为一类。
5. `status` 用 success / partial / unknown / refuse；部分完成要写明限制。
6. 不提交预写答案，所有结果必须由本次运行在 `/app/output` 生成。

## 工作流
1. 运行 `python scripts/solve.py --input /input --output /app/output`，得到 `inventory`、`blocks`、`structure_summary`。
2. 若输入有 PDF：用平台提供的 pdf-text-tool 读取文字层；低分辨率或扫描页用 pdf-render-tool + ocr-tool；把真实读取结果回填到 `blocks`，不要用脚本的文本清单冒充解析结果。
3. 针对你选的一个版式问题做修正：双栏按版面坐标排序；跨页表格合并行列并标 `continued_from`；章节按多级编号建树；公式保留上下标与希腊字母原文；OCR 结果逐行对照页面图像。
4. 逐块核对：正文、题注、脚注、参考文献是否逐字一致；页眉页脚是否误入正文；相邻段落是否被拼成一句。
5. 在 `result.json` 中回填题目 `output_contract` 要求的全部字段，并把每个解析块写进证据数组，锚点含文件名、页码或区块 ID。
6. 更新 `status` 与 `uncertainty`；无法判断的写 not reported，不写成事实。
7. 写 `README.md` 的适用范围、依赖、版本、限制；`GITHUB_URL.txt` 填公开链接。

## 脚本输出
`blocks`：块 ID、类型、文本、首行、来源文件。`structure_summary`：标题/题注/表格计数。
`order_checks`：标题与题注顺序，用于自检串栏或错序。

## 失败处理
- PDF 无文字层：走 OCR，并在 uncertainty 记录识别置信与人工核对项。
- 加密 PDF：status=refuse，说明无法读取的具体原因。
- 表格跨页：标 `continued_from` 与列对齐依据，不擅自合并不同表。

## 触发边界
- 触发：输入目录存在真实科研材料（论文文本、PDF、稿件、文献库、配置/日志或 LaTeX 工程），且任务要求产出本次运行的结构化结果并能回到原文/源码定位。
- 不触发：纯内容问答、不要求回到原文的改写请求、要求提交预写答案时，不触发本题流程。
- 触发后先运行脚本建立锚点与候选清单，再由 Agent 读取真实材料逐条核对与回填；不得跳过后一步直接交付脚本骨架。

## 增益证据与自检闸门
1. 脚本会在输出目录同时生成 `result.json`、`verification.json`、`comparison.json`、`audit.json`、`run.log`、`change_log.md`。
2. 检查 `audit.json`：`passed=false` 时禁止把 `result.json` 的 `status` 写成 `success`；先修复或写入 `uncertainty`，再重跑脚本。
3. 打开 `comparison.json`：脚本已自动从本次真实检查项与结果字段生成各维度的 `skill_evidence` 初稿（标记为 auto_draft）。逐项确认或补充，让它准确指向 `result.json` 的具体字段或 `evidence[].locator`；确认后把 `status` 改为 confirmed。脚本无法观测的维度（如耗时）标记为 not_observable，需人工补充或保留 not observed，不得编造。对照维度：逐字提取完整率、阅读顺序正确率、表格行列归属准确率、公式符号保真率、锚点可回查率、人工校对耗时。
4. `baseline_observation` 保持 `not observed`，除非本次输入中确实包含基础 Agent 的可观察结果；平台会独立运行基础 Agent 对照，不得编造对照数值或分数。
5. 在 `change_log.md` 中说明本次相对"直接按题目自由发挥"多做了哪些可核验动作（锚点、守恒检查、编号同步、追问清单等）。
6. 回填完成后运行 `python scripts/solve.py --validate --output /app/output`。它会重审 `result.json` 与 `comparison.json`，更新 `audit.json` 和 `validation_report.json`；只有 `passed=true` 且 `status` 与审计结论一致时才算完成。


## 交付清单（对应评分点）
- 任务完成度：题目要求的全部动作与全部输入文件都已处理，输出不是候选骨架。
- 结果正确性：数字、单位、引用/图表编号、限定强度、主体关系方向逐项核对通过。
- 结果完整性：output_contract 全部字段保留；缺失项写 not reported 而不是留空或臆造。
- 结果可核验性：每条关键结论有 `evidence[].locator`，可回到文件/行号/段落/块 ID。
- 增益可验证性：`verification.json` 已通过，`comparison.json` 已用本次真实证据回填。
- 可靠体验：异常情形已在 `uncertainty` / `needs_human_confirmation` 中分类说明。

## 交付检查
- [ ] SKILL.md 有 name/description frontmatter
- [ ] result.json 保留 output_contract 全部字段并含 case_id
- [ ] 每条关键结论有锚点
- [ ] README 含版本、依赖、限制、自查方法
- [ ] GITHUB_URL.txt 已填公开链接（无登录浏览器可打开）

## 异常处理矩阵

| 情况 | 处置 | 输出的 status |
|---|---|---|
| PDF 有文字层 | 直接解析，按页输出块与锚点 | `success` |
| PDF 无文字层 / 扫描件 | 不伪造正文，标注需 OCR 并列出待处理页 | `partial` |
| 加密 PDF | 不尝试解密，说明无法读取的具体原因 | `refuse` |
| PDF 使用对象流 / 交叉引用流 | 解压 ObjStm 后按 /Pages → /Kids 顺序取页 | 同上 |
| 文本粘连（缺空格字符） | 写入 `text_quality.long_token_samples` 与 `uncertainty`，提示人工核对 | `partial` |
| 输入为空或非 PDF/文本 | 输出空结果并说明缺失项 | `unknown` |
