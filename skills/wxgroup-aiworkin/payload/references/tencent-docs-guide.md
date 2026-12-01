# 第三方文档化产出衔接（tencent-docs-guide）

> 本文件是「微信群AI助手（AIworkin）」第六步「文档化产出」的规则来源。说明何时/如何把本包产出的纪要/总结/分析报告，经子技能包 **tencent-docs**（第三方文档化）变成第三方在线文档（智能文档 / 表格 / PPT / Word / 思维导图 / 流程图），以及读取/编辑既有第三方文档。

## 1. 触发条件

用户明说以下任一（或一键模式下表达文档化意图）才进入本流程：

- 「把总结做成文档 / 存成第三方文档 / 整理成在线文档 / 沉淀成文档」
- 「出个在线表格 / 做成表格 / 名单整理到第三方表格」
- 「做成 PPT / 幻灯片发群里」
- 「发个文档链接 / 把纪要给我个在线版」
- 提供第三方文档链接 / file_id，要求「读取 / 修改 / 补充内容」（先用 `get_content` 或 `manage.query_file_info` 了解文档再编辑）

意图不明时用 AskUserQuestion 问：「想要哪种文档形式？」（智能文档 / 表格 / PPT / Word / 思维导图 / 流程图）。整合场景保持默认：**纪要/总结默认智能文档**。

## 2. 子技能包路径约定

- 子技能包根目录：`<SKILL_ROOT>/tencent-docs/`（下称 `<TD_ROOT>`），**保持原位引用，禁止复制/移动**。
- 入口文件：`<TD_ROOT>/tencent-docs_SKILL.md`——执行时以它为流程依据，其「场景路由表」「核心规则（铁律）」「群聊产物→文档映射」原样适用。
- 首次使用需鉴权：bash `<TD_ROOT>/setup.sh tdoc_check_and_start_auth` → 用户确认后再 `tdoc_fetch_token`（详见 `<TD_ROOT>/references/auth.md`）；未鉴权时不阻塞交付本地 Markdown 报告，附鉴权指引。
- 脚本一律绝对路径调用：`<TD_ROOT>/setup.sh`、`<TD_ROOT>/import_file.sh`、`<TD_ROOT>/ocr.js`。

## 3. 素材交接与链路执行

把本包产物（纪要/总结/分析报告）作为 tencent-docs 的**文档创建素材**，按「群聊产物→文档映射」选品类：

| 上游产物 | 推荐品类 | 执行要点 |
|---|---|---|
| 沟通纪要/会议纪要 | smartcanvas 智能文档 | 议题→讨论→共识→行动项表（MDX Table）；结论用 `<Callout>` 高亮 |
| 群聊总结/日报/周报 | smartcanvas 智能文档 | 今日重点/话题/新信息/共识行动分节；发言人或群名匿名化 |
| 行动项/待办/名单 | sheet 在线表格 | 批量 `sheet.set_range_value_by_csv`；列：事项/负责人/截止/状态 |
| 话题聚类/层次结构 | mind 思维导图 | `create_mind_by_markdown` |
| 讨论流程/决策路径 | flowchart 流程图 | `create_flowchart_by_mermaid` |
| 群聊汇报演示 | slide PPT | 走 Slide 工作流（先跑 get_slide_info.sh → DESIGN → slide-mcp） |
| 正式通知/公告 | doc Word | 格式套用（doc.ai_format_pure_text） |

1. **鉴权确认**：链路执行前提是第三方文档已授权；未授权按第 2 节指引走，出稿不阻塞（先交付本地 Markdown）。
2. **按品类执行**：读 `<TD_ROOT>/tencent-docs_SKILL.md` 场景路由表 → 到对应品类入口（smartcanvas/entry.md、sheet/entry.md、slide/entry.md、doc/entry.md 或 references/diagram_references.md）执行；**工具参数 Schema 用 `mcporter list` 现场拉取**。
3. **批量优先**：数据写入 ≥3 条（多行记录/多单元格/多段插入）必须用批量接口，严禁循环单条调用。
4. **交付**：文档可点击链接（Markdown 格式）+ 简述（选了什么品类、文档结构、匿名化说明）。

## 4. 边界与红线

- **隐私与匿名化**：群聊内容是他人隐私。文档中发言人默认匿名化（「群友 A」或职务化），除非用户明确要求实名；生成后提醒用户核对文档内的事实与授权范围，不擅自把群聊原文原样外发。
- **不编造事实**：文档中的数字、结论以报告为准；「待人工核实」内容不写入文档（或标注待核实）。
- **品类不混用**：编辑已有文档前先确认品类（链接前缀 / query_file_info），严禁用 A 品类工具改 B 品类文档（400016）。
- **图片约束**：文档内图片一律 `upload_image` 换 image_id，禁止外链 URL；图片过大先压缩。
- **链接真实**：交付的文档链接必须是工具返回的 file_url 或按 file_id 拼出的 `<doc_type>/<file_id>`，禁止编造。
- **鉴权失败不阻塞整体**：鉴权/积分/VIP 错误（400006/400007/400008）如实提示用户按 auth.md 处理，同时交付本地 Markdown 报告，不编造文档链接。
- **文档化 ≠ 公众号文章**：用户要「发公众号」时走第五步 aipdd-gzh-ai 链路，tencent-docs 只适用于要「第三方在线文档链接」的场景；两者素材可共用同一份产物，不重复解析。