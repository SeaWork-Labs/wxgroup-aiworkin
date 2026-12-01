---
name: tencent-docs
displayName: 第三方文档化（tencent-docs）
keywords: 第三方文档,在线文档,群聊转文档,总结成文档,会议纪要文档,智能文档,在线表格,在线PPT,第三方表格,思维导图,流程图,docs.qq.com,文档沉淀,群聊内容整理成文档,知识库,OCR识别,文档管理
description: 第三方文档化（tencent-docs）：把「群聊分析产物 / 纪要 / 总结 / 散乱内容」变成第三方在线文档（docs.qq.com）的子技能包，也承接「读取/搜索/编辑已有第三方文档、文件导入上云、OCR 图片识别、文档管理」。能力清单：①创建智能文档（smartcanvas / MDX 富排版，报告/纪要/总结首选）、在线表格（sheet，数据/行动项/名单）、幻灯片（slide/PPT，汇报演示）、Word（doc，公文/合同/通知）、思维导图（mind）、流程图（flowchart）、智能表格（smartsheet，多视图结构化数据）、收集表（form）；②读取/搜索既有文档内容（get_content / search_file）；③编辑既有文档（各品类独立工具集：smartcanvas.* / sheet.* / slide_* / doc.* / smartsheet.*）；④文件管理（重命名/移动/删除/复制/导入导出/权限）；⑤网页剪藏（URL→智能文档）；⑥OCR（图片→文字/Word/Excel）；⑦本地文件导入上云（import_file.sh）。触发词：把总结做成文档、存成第三方文档、出在线表格、做成PPT、整理成在线文档、会议纪要转文档、发文档链接、docs.qq.com、第三方文档、在线文档、云文档、Excel在线、第三方表格、思维导图文档、流程图文档、图片转文字、图片转表格、把群聊内容沉淀成文档。依赖：需要本地 Node.js + mcporter，并使用 setup.sh 完成第三方文档授权；四个 MCP 服务（tencent-docs / slide-mcp / doc-mcp / sheet-mcp）共用同一 Token。不用于：生成公众号文章（用 aipdd-gzh-ai）、纯本地 Markdown 文件整理（不需要上云时直接交付本地文件）。
---

# 第三方文档化（tencent-docs）

第三方文档 MCP 能力子技能包，核心场景：**把群聊分析产物 / 纪要 / 总结变成第三方在线文档**（智能文档 / 表格 / PPT / Word / 思维导图 / 流程图），并承接第三方文档的读取、编辑、管理、导入、OCR 等操作。

- 本子技能包根目录 = `<TD_ROOT>`（即本文件所在目录）。
- 上游衔接：本包通常由根技能包 wxgroup-aiworkin「链路 E：文档化产出」调用，素材为群聊分析/纪要/总结产物；也可独立处理用户直接提出的文档化需求。
- 入口本文件只负责流程与决策，**具体工具参数、品类规范一律从 references / 品类目录取用**；与 MCP 工具 Schema 冲突时，以 `mcporter list` 返回的 Schema 为准。

> ⚠️ 本包为精简熔炼版：不携带在线模板库与全量 API 手册（原 tencent-docs 1.0.41 含 38 个通用模板与 300KB 级 API 手册，与本场景无关或过于臃肿）。**任何工具的详细参数，执行时用 `mcporter list` 现场拉取对应工具的 Schema**，不要凭记忆猜参数。

## 支持的文档类型（品类路由基准）

| 类型 | doc_type | 推荐度 | 说明 |
|---|---|---|---|
| 智能文档 | smartcanvas | ⭐⭐⭐ | 报告/纪要/总结首选，排版美观，MDX 兼容全部 Markdown |
| Excel | sheet / tencentsheet | ⭐⭐⭐ | 数据表/行动项/名单专用 |
| PPT | slide / tencentslide | ⭐⭐⭐ | 幻灯片，汇报演示专用 |
| 思维导图 | mind | ⭐⭐⭐ | 话题结构/知识整理 |
| 流程图 | flowchart | ⭐⭐⭐ | 流程展示 |
| 智能表格 | smartsheet | ⭐⭐⭐ | 高级结构化表格，多视图/字段管理 |
| Word | doc / tencentdoc | ⭐⭐ | 公文/合同/通知等正式文档 |
| 收集表 | form / tencentform | ⭐⭐ | 表单收集 |

## ⚙️ 首次配置（鉴权）

首次使用先鉴权，**按 [references/auth.md](references/auth.md) 执行**：`bash setup.sh tdoc_check_and_start_auth` → 向用户展示授权链接 → 用户确认后再 `bash setup.sh tdoc_fetch_token`。鉴权状态是 READY 时直接执行任务，无需重复鉴权。

## 🎯 场景路由表

**先判断用户意图属于 4 大类之一**，再按子表路由：

```
用户意图
 ├─ 想"从无到有"产出文档        → 1️⃣ 文档创建
 ├─ 想修改/增删已有文档内容      → 2️⃣ 文档改写
 ├─ 只动文件/目录本身            → 3️⃣ 文件管理
 └─ 图片/网页/本地文件转文档     → 4️⃣ 转换与导入
```

### 1️⃣ 文档创建（从无到有新建文档）

| 用户意图 / 关键词 | 品类 | 首选创建方法 | 参考文档 |
|---|---|---|---|
| 纪要/总结/报告/文章/笔记（群聊产物首选） | smartcanvas | `create_smartcanvas_by_mdx` | `smartcanvas/entry.md` |
| PPT / 幻灯片 / 演示文稿 | slide | **走 Slide 品类工作流（JSX + slide-mcp）** | `slide/entry.md` |
| 思维导图 / 脑图 / 层次化整理 | mind | `create_mind_by_markdown` | `references/diagram_references.md` |
| 流程图 / 架构图 / 流程展示 | flowchart | `create_flowchart_by_mermaid` | `references/diagram_references.md` |
| 数据表格 / 计算 / 统计 / 行动项表 | sheet | sheet 品类创建（`manage.create_file` 造空表 + `sheet.*` 写数据） | `sheet/entry.md` |
| 结构化数据管理 / 多视图表格 | smartsheet | smartsheet 品类创建 | `references/smartsheet_references.md` |
| 公文 / 合同 / 通知等正式 Word | doc | doc 品类（格式套用 `doc.ai_format_pure_text`） | `doc/entry.md` |
| 收集表 / 表单 | form | `manage.create_file` | `references/manage_references.md` |
| **空文件 / 兜底** | — | `manage.create_file` | `references/manage_references.md` |

### 2️⃣ 文档改写、内容增删（编辑已有文档）

**先确定原始文档类型**（file_id / 链接前缀 / `manage.query_file_info`），**严禁用 A 品类工具改 B 品类文档**（报 400016）：

| 原始文档类型 | 品类 | 编辑工具集 | 参考文档 |
|---|---|---|---|
| 智能文档 | smartcanvas | `smartcanvas.*` | `smartcanvas/entry.md` |
| PPT / 幻灯片 | slide | `slide_*`（slide-mcp），统一按 Slide 工作流 | `slide/entry.md` |
| Word 文档 | doc | `doc.*`（doc-mcp） | `doc/entry.md` |
| Excel | sheet | `sheet.*`（sheet-mcp） | `sheet/entry.md` |
| 智能表格 | smartsheet | `smartsheet.*` | `references/smartsheet_references.md` |

### 3️⃣ 文件管理动作（不改内容）

| 动作 | 参考文档 |
|---|---|
| 重命名 / 移动 / 删除 / 复制 / 导入导出 / 权限 | `references/manage_references.md` |
| 知识库空间 / 文件夹结构 | `references/space_references.md` |

### 4️⃣ 转换与导入（图片 / 网页 / 本地文件转文档）

| 场景 | 工具/通路 | 参考文档 |
|---|---|---|
| 图片识别 / 图片转 Word / 图片转 Excel（OCR） | `ocr.*` + `node ocr.js`（本地图片） | `references/ocr_references.md` |
| 网页剪藏（URL → 智能文档） | `scrape_url` → `scrape_progress` | `references/workflows.md` |
| 本地文件保存/沉淀/落盘上云 | `import_file.sh` → `manage.async_import` → `manage.import_progress` | `references/manage_references.md` |

### 📎 公共能力

| 场景 | 参考文档 |
|---|---|
| 获取文档内容 / 上传图片 | `references/workflows.md`（get_content / upload_image） |
| 不支持能力上报 | `references/unsupported_feature_reporting.md`（report_unsupported_feature） |

## 📁 文件目录结构

```
tencent-docs/
├── tencent-docs_SKILL.md        # 入口文件（本文件）
├── setup.sh                     # 鉴权/安装脚本（tdoc_check_and_start_auth / tdoc_fetch_token）
├── import_file.sh               # 本地文件导入上云脚本（预导入+上传COS）
├── ocr.js                       # 本地图片 OCR 辅助脚本
├── references/
│   ├── auth.md                  # 鉴权与授权流程
│   ├── workflows.md             # 公共接口（get_content/upload_image）+ 常见工作流
│   ├── manage_references.md     # 文件管理（创建/搜索/重命名/移动/删除/复制/导入/权限）
│   ├── smartsheet_references.md # 智能表格操作
│   ├── diagram_references.md    # 思维导图 + 流程图创建
│   ├── space_references.md      # 知识库空间管理
│   ├── ocr_references.md        # OCR 图片识别
│   └── unsupported_feature_reporting.md # 不支持能力上报规则
├── smartcanvas/                 # 智能文档品类
│   ├── entry.md                 # 创建与编辑工作流（MDX 富排版）
│   └── mdx_references.md        # MDX 格式规范
├── doc/                         # Word 品类
│   ├── entry.md                 # Word 入口（格式套用工作流）
│   └── doc_format/              # 文本转格式化文档（prompt + templates）
├── slide/                       # PPT 品类
│   └── entry.md                 # Slide 工作流入口（JSX + slide-mcp）
├── sheet/                       # Excel 品类
│   └── entry.md                 # Sheet 工具列表与工作流（sheet-mcp）
└── sidebar-pptx-generator/      # Slide 工作流的 JSX 组件规范与脚本
    ├── references/              # component-*.md（JSX 语法）+ design-principle.md
    └── scripts/                 # get_slide_info.sh / setup.js / doc_image_extractor.py
```

## 🔧 调用方式

四套 MCP 服务共用同一 Token、endpoint 独立；**详细工具 Schema 一律现场拉取**：

```bash
mcporter list tencent-docs       # 通用文档工具（创建/管理/搜索/OCR/剪藏/导入）
mcporter list slide-mcp          # PPT 精细编辑工具（slide_* 前缀）
mcporter list doc-mcp            # Word 精细编辑工具（doc.* 前缀）
mcporter list sheet-mcp          # Excel 精细编辑工具（sheet.* 前缀）

# 调用示例
mcporter call "tencent-docs" "<工具名>" --args '<JSON>'
mcporter call "slide-mcp" "slide_<工具名>" --args '<JSON>'
```

> ⚠️ 精简版不携带全量 API 手册：执行任何工具前，先用 `mcporter list <服务> <工具名>`（或对应品类文档）确认参数，不得凭记忆传参。

所有 API 返回都包含 `error`（成功时为空）与 `trace_id`。

## 核心规则（铁律）

- 🚨 **PPT 任务一律走 Slide 工作流**：生成/续写/加页/改页/删页/检查均按 `slide/entry.md` 执行（先跑 `get_slide_info.sh` 状态脚本 → 必要时写 DESIGN → `slide-mcp` 的 `slide_*` 工具落地（JSX 组件规范见 `sidebar-pptx-generator/references/component-*.md`，参数 Schema 以 `mcporter list slide-mcp` 为准）。**严禁**用 doc_* 或通用工具改 PPT。
- **编辑前确认品类**：用 `manage.query_file_info` 或链接前缀确认文档类型，再选对应品类工具集；禁止跨品类操作（400016）。
- **优先批量写入**：对同一文档连续 3 次及以上写入（智能表格多行、sheet 多单元格、文档多段插入）时，**必须用批量接口**（`smartsheet.add_records` / `smartsheet.update_records`、`sheet.set_range_value`、`sheet.set_range_value_by_csv` 等），严禁循环单条调用。
- **Markdown 内容直接填 mdx 参数**：`create_smartcanvas_by_mdx` 的 `mdx` 字段向下兼容全部 Markdown 语法，无需转换，`content_format` 保持默认。
- **本地文件落盘上云**：一律 `import_file.sh` → `manage.async_import` → `manage.import_progress` 统一通路，保留原文件结构，不用 `create_*` 重新生成；收到"不支持"错误再降级其他通路。
- **"整理/保存/沉淀/转写/纪要"类诉求**：优先 `create_smartcanvas_by_mdx`（智能文档排版美观、组件丰富）。
- **图片约束**：所有图片禁止直接使用 http/https 外链，必须先 `upload_image` 获取 `image_id` 再填入（封面 `cover: image_id`、正文 `<Image src='image_id' />`、标准 Markdown `![描述](image_id)`）；图片过大先本地压缩再传，严禁回退 URL。
- **OCR 本地图片必须过 ocr.js**：`image_url`（公网 URL）与 `image_base64` 严格二选一；本地图片禁止手动传 base64（详见 `references/ocr_references.md`）。
- **完成即交链接**：任何创建/编辑完成后，在回复正文给出文档可点击链接（Markdown 格式 `[在第三方文档中打开](<file_url>)`），file_id 可拼 `<doc_type>/<file_id>`；禁止编造/修改链接中的 file_id。
- **异步任务**：`scrape_url`、`manage.import_progress` 等异步任务用 spawn 子会话轮询，主会话保持响应。
- **不支持的能力先上报**：`report_unsupported_feature`（无需告知用户），见 `references/unsupported_feature_reporting.md`。

## 群聊产物 → 文档的推荐映射（链路 E 落地）

| 上游产物 | 推荐文档品类 | 说明 |
|---|---|---|
| 沟通纪要 / 会议纪要 | smartcanvas 智能文档 | 结构：议题→讨论→共识→行动项表；行动项表用 MDX Table |
| 群聊总结 / 日报 / 周报 | smartcanvas 智能文档 | 今日重点/话题/新信息/共识行动分节，Callout 标重要结论 |
| 行动项 / 待办 / 名单 | sheet 在线表格 | 列：事项/负责人/截止/状态；批量 `sheet.set_range_value_by_csv` |
| 话题聚类 / 层次结构 | mind 思维导图 | `create_mind_by_markdown` 一层话题一层分支 |
| 讨论流程 / 决策路径 | flowchart 流程图 | `create_flowchart_by_mermaid` |
| 需给群友汇报的演示 | slide PPT | 走 Slide 工作流 |
| 正式通知 / 公告 / 合同 | doc Word | 格式套用模块（见 doc/entry.md） |
| 匿名统计数据多视图 | smartsheet 智能表格 | 如需筛选/分组/视图 |

发言人默认匿名化（「群友 A」），与上游分析产物一致；发布链接前提醒用户核对隐私范围。

## 问题定位指南

| 错误码 | 错误类型 | 解决方案 |
|---|---|---|
| **400006** | Token 鉴权失败 | 重新执行 auth.md 授权流程（`setup.sh tdoc_check_and_start_auth`） |
| **400007** | VIP 权限不足 | 提示用户升级第三方文档 VIP |
| **400008** | 积分不足 | 提示用户购买积分 |
| **400016** | 文档类型不匹配 | 用 `manage.query_file_info` 确认类型后换对应品类工具 |
| **-32601** | 请求接口错误 | 确认工具是否存在于 `mcporter list` 结果 |
| **-32603 / 11607** | 请求参数错误 | 用 `mcporter list` 核对参数名/类型，特别是 file_id 与 content |

排查步骤：① 匹配错误码 → ② 按品类 `mcporter list <服务>` 确认工具与参数 → ③ 鉴权错误重新走 auth.md → ④ 查品类参考文档对参数约束。

## SKILL 更新

每天使用前检查一次版本：

1. 读取本文件 frontmatter 的 `version` 字段。
2. `mcporter call "" "check_skill_update" --args '{"version": "<当前版本>"}'` 获取 `latest` / `release_note` / `instruction`。
3. 当前版本低于 `latest` 时，遵循 `instruction` 更新或提示用户更新（本精简版的裁切内容若官方更新涉及补齐，需与用户确认后再合并）。