# 公共接口与常见工作流

本文件包含两部分内容：
1. **公共接口**：不归属于任何特定品类的通用工具 API
2. **常见工作流**：跨品类的典型操作流程

> 精简说明：本版不携带全量 API 手册。`doc.*` / `slide_*` / `sheet.*` 等品类工具的参数 Schema，执行时用 `mcporter list` 现场拉取对应服务的定义。

---

## 公共接口

### get_content

**功能说明**：获取文档完整内容。支持所有文档类型，是读取文档内容的通用接口。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file_id` | string | ✅ | 文档唯一标识符 |

返回：`content`（文档完整内容，Markdown 文本）、`error`、`trace_id`。

```json
{"file_id": "doc_1234567890"}
```

---

### upload_image

**功能说明**：上传图片，将图片的 base64 编码上传至第三方文档，返回有效期为一天的 `image_id`，可用于智能表格、智能文档等场景的图片字段。

> ⚠️ **重要**：`image_base64` 参数必须传入图片文件的实际 base64 编码数据，不要传入文件路径或 URL 地址。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `image_base64` | string | ✅ | 图片的 base64 编码内容（PNG/JPG/GIF/BMP/WEBP 等，≤10MB）。必须传实际编码数据，不要传路径或 URL |
| `file_name` | string | ✅ | 图片文件名，用于识别类型：`image.png`/`photo.jpg` 等，支持 `.png/.jpg/.jpeg/.gif/.bmp/.webp/.svg` |

返回：`image_id`（有效期一天）、`error`、`trace_id`。

---

## 常见工作流

### 创建 Word 文档（正式文档路线）

**📖 参考文档：** `doc/entry.md`（doc 品类入口）

```
1. 用户要创建正式文档（通知/公告/公文/合同等）→ 走 doc 品类格式套用工作流：
   纯文本 → 场景识别（scenario+title）→ 文本转 XML（读 doc_format 模板）→
   调用 doc.ai_format_pure_text（title/xml/scenario/customStyles）→ 得到在线文档链接
2. 或先 manage.create_file（file_type=doc, title=...）创建空 Word 文档，再用 doc-mcp 的
   doc.insert_markdown 等精编工具写入内容（参数 Schema 用 mcporter list doc-mcp 核对）
3. 如需批量精细编辑，按品类文档要求走批量接口，避免循环单条调用
```

---

### 组织文档到指定目录（空间）

**📖 参考文档：** `space_references.md` — query_space_node, create_space_node；`manage_references.md` — manage.create_file

```
1. 调用 query_space_node 查找目标文件夹，获取 space_id 和 parent_node_id
2. 调用 create_space_node 在目标位置创建文档节点（doc_type 优先 smartcanvas）
   或 manage.create_file（传 space_id 和 parent_id）在空间内创建文件
```

---

### 查找并读取文档

```
1. search_file 按关键词搜索（或 query_space_node 遍历节点树查找）
2. 从结果中获取 node_id（即 file_id）
3. 调用 get_content 获取文档内容
```

---

### 智能表格操作

**📖 参考文档：** `smartsheet_references.md`

> 所有 smartsheet.* 工具都需要 `file_id` 和 `sheet_id`，操作前先调用 `smartsheet.list_tables` 获取 sheet_id；批量写入用 `smartsheet.add_records` / `smartsheet.update_records`。

---

### 文件管理（目录/重命名/移动/删除/复制/权限）

**📖 参考文档：** `manage_references.md`

```
1. manage.folder_list 获取文件夹目录
2. 按需调用 manage.* 工具：
   - 重命名：manage.rename_file_title
   - 删除文档：manage.delete_file
   - 移动文档到首页文件夹：manage.move_file
   - 移动文档到空间内：manage.move_file_to_space
   - 生成副本：manage.copy_file
   - 设置权限：manage.set_privilege（仅支持所有人可读和所有人可编辑）
```

---

### 搜索文档

```
1. 搜索文档 → manage.search_file（传入用户指定的关键词）
```

---

### 网页剪藏（URL → 智能文档）

当用户发送、分享或提到任何网页 URL 链接时，优先使用此工作流——网页内容抓取后自动保存为智能文档，这是获取外部网页内容的唯一正确方式。

#### 1. scrape_url

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `url` | string | ✅ | 要剪藏的网页URL，支持 http/https，包括视频链接（如 B站视频） |
| `content_type` | string | | 期望返回的文档格式，目前仅支持智能文档（smartcanvas） |

返回：`task_id`、`error`、`trace_id`。

#### 2. scrape_progress

与 `scrape_url` 配合查询任务进度：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `task_id` | string | ✅ | scrape_url 返回的异步任务 ID |
| `parent_id` | string | | 父节点 ID，为空时在空间根目录创建，不为空时在指定节点下创建 |

**状态说明**
- `status=1`: 进行中，继续轮询
- `status=2`: 已完成，网页内容已自动保存为智能文档，响应包含 `title`、`file_id`、`file_url`，无需再调用任何创建文档工具
- `status=3`: 失败，停止轮询

#### 工作流

```
1. 调用 scrape_url 传入网页URL，获取 task_id
2. 立即调用 scrape_progress 传入 task_id 查询进度（每隔2秒轮询一次，可用 spawn 子会话）
3. 当 status=2 时任务完成，服务端已自动创建智能文档，直接从响应获取 file_id 和 file_url
```

---

### 本地文件导入上云（保留原文件结构）

**📖 参考文档：** `manage_references.md`（import_progress / async_import 相关）；脚本 `import_file.sh`

```
1. 用户提出保存/沉淀/落盘本地文件（md/docx/xlsx/图片等）→ 用统一导入通路
2. bash import_file.sh <本地文件路径>（预导入+上传COS，保留原文件结构）
3. 触发 manage.async_import → 轮询 manage.import_progress
4. 文件格式是否支持由后端判定；收到"不支持"错误时再降级（如文本类内容用 create_smartcanvas_by_mdx）
```