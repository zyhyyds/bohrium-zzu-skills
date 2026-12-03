# Bohrium 郑大站十题 Skill 交付包

本文件夹按赛题编号建立十个子目录。每个子目录是一份独立可提交的 Skill，不是答案。
赛期：2026-11-27 至 2026-12-03；正式提交开放时间以赛事通知为准。

| 文件夹 | 题目编号与名称 | Challenge ID | 主攻方向 |
| --- | --- | --- | --- |
| `01_阅读01_文献文档解析_product-arena-08-3027d350` | 阅读01｜文献文档解析 | `product-arena-08-3027d350` | 多栏/表格/公式/章节结构之一，逐块回原文定位 |
| `03_阅读03_文献翻译_product-arena-01-5a9928c1` | 阅读03｜文献翻译 | `product-arena-01-5a9928c1` | 术语表驱动的双语段落对齐与守恒核验 |
| `10_阅读10_文献总结与结构化笔记_product-arena-06-6d8cf72b` | 阅读10｜文献总结与结构化笔记 | `product-arena-06-6d8cf72b` | 按论文章节生成字段化笔记与来源回链 |
| `14_阅读14_Nanopublication_product-arena-09-0e8befd4` | 阅读14｜Nanopublication | `product-arena-09-0e8befd4` | 原子断言拆解、最小证据绑定与机器可读导出 |
| `15_阅读15_文献知识图谱构建_product-arena-10-760d1a0b` | 阅读15｜文献知识图谱构建 | `product-arena-10-760d1a0b` | 双篇论文实体关系抽取、跨篇冲突处理与查询 |
| `02_写作02_学术语言润色_product-arena-02-7051d92d` | 写作02｜学术语言润色 | `product-arena-02-7051d92d` | 最小编辑润色与逐句修改说明，守住限定强度 |
| `04_写作04_参考文献与引用管理_product-arena-03-429cc14d` | 写作04｜参考文献与引用管理 | `product-arena-03-429cc14d` | 引用定位、编号连锁更新、去重与来源核验 |
| `08_写作08_引言与相关工作写作_product-arena-04-4b82ad21` | 写作08｜引言与相关工作写作 | `product-arena-04-4b82ad21` | 相关工作分组、研究空白推导与贡献证据对齐 |
| `09_写作09_方法与实验章节写作_product-arena-05-64faa4a2` | 写作09｜方法与实验章节写作 | `product-arena-05-64faa4a2` | 参数来源表、复现清单与缺口追问清单 |
| `13_写作13_LaTeX写作与编译_product-arena-07-865de7e4` | 写作13｜LaTeX 写作与编译 | `product-arena-07-865de7e4` | 静态检查 + 真实编译闭环与可复现构建记录 |

## 共同结构

每个子目录含：`SKILL.md`、`scripts/evidence_core.py`、`scripts/solve.py`、
`templates/result_template.json`、`examples/mini_example.md`、`README.md`、`GITHUB_URL.txt`。

## 使用顺序

1. 先在 `GITHUB_URL.txt` 填真实公开仓库链接（无登录浏览器验证可见）。
2. 按 `SKILL.md` 的工作流运行 `scripts/solve.py`，它只做确定性盘点和检查。
3. 由 Agent 读取真实输入材料，回填 `result.json` 的实际内容与证据锚点。
4. 按 `README.md` 的提交前检查逐项核对后，用 Playground CLI 提交对应 Challenge ID。

注意：`GITHUB_URL.txt` 当前是占位符，提交前必须替换；模板与示例都不是官方案例答案。

---

## v2 优化说明（2026-11-26）

已按官方 guide 的评分表逐项对照优化，十份 Skill 均保持独立可提交。

### 官方评分结构
实际效果 40（完成度 15 / 正确性 15 / 完整性 5 / 可核验性 5）+ 使用增益 25（质量 15 / 效率 5 / 可验证性 5）+ 创新增益 15 + 可靠体验 10 + 生态贡献 10 = 100；GitHub 公开链接另加最高 5 分。平台用同一案例分别跑基础 Agent 与加载 Skill 的 Agent，三案例综合计分。

### 本次改动
1. **共用内核升级**（`scripts/evidence_core.py`）：新增确定性自检、结果审计、对照证据、终审四组能力；`result.json` 增加 `result` 快照，保留 output_contract 全部字段。
2. **自检闸门**：每次运行额外产出 `verification.json`、`comparison.json`、`audit.json`、`run.log`、`change_log.md`；审计不通过时禁止标 `success`。
3. **终审闭环**：回填完成后运行 `python scripts/solve.py --validate --output /app/output`，复核结构、锚点与对照证据，写出 `validation_report.json`；重复运行不会覆盖已回填证据。
4. **每题专属检查项**：按题面评分点加入 3–4 项确定性检查（如术语锁定、限定强度守恒、编号连续、六类要素、逐边证据、真实编译）。
5. **生态资源**：每题新增 `docs/FIELD_DICTIONARY.md`、`docs/INNOVATION.md`、`docs/QUALITY_RUBRIC.md`、`templates/comparison_template.json`、`examples/case_set.md`；README 增加评分点对照与维护信息。
6. **触发边界**：每题 SKILL.md 增加"触发 / 不触发"与"交付清单（对应评分点）"。

### 推荐运行流程
1. `python scripts/solve.py --input /input --output /app/output` — 生成锚点、候选与审计骨架。
2. Agent 读取真实材料，逐条核对并回填 `result.json` 与 `comparison.json`。
3. `python scripts/solve.py --validate --output /app/output` — 终审；`audit.json` 的 `passed=true` 才算完成。
4. 按 `docs/QUALITY_RUBRIC.md` 六步自查，确认后用 Playground CLI 提交对应 Challenge ID。

### 本地验证记录
十份 Skill 全部通过 Python 编译检查与合成输入试跑；单份资源 12 个文本文件、约 37–39 KB，远低于 50 文件 / 2 MB 上限。初版完整备份在 `_analysis/first_version_backup/`，官方 guide 与评分汇总在 `_analysis/`。

### 唯一待办（影响 5 分）
`GITHUB_URL.txt` 仍是占位符。发布准备已放在 `publish/`：
- `publish/REPO_README.md`：可直接作为公开仓库根 README 使用。
- `publish/PUBLISH_GUIDE.md`：建仓库 → 上传 → 无登录验证 → 填链接 → 提交赛事的完整步骤。
- `publish/fill_github_url.py`：一条命令批量写入十份链接（支持单仓库、多仓库或 `--map` 映射）。
- `publish/.gitignore.example`：忽略内部分析目录的模板。

确认公开仓库 URL 后运行：
```bash
python publish/fill_github_url.py https://github.com/<用户名>/<仓库名>
```
脚本已用临时链接实测通过，随后已恢复占位符，不会误填示例地址。
