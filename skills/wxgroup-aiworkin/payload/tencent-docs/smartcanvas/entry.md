# 智能文档（SmartCanvas）工具参考

第三方文档智能文档品类：创建排版丰富的在线文档。**内容格式使用 MDX，向下兼容全部 Markdown 语法**——标题、列表、表格、代码块、引用、图片、链接等标准 Markdown 可直接使用，同时支持分栏、高亮块、待办等高级排版组件。

> 精简说明：本版不携带在线模板库，创建时按「通用生成 + 场景结构」自由设计，必要时复用上游产物（纪要/总结/报告）的既有结构。

---

## 概念说明

| 概念 | 说明 |
|------|------|
| `file_id` | 文档的唯一标识符 |
| `page_id` | 页面 ID，Page 是文档的基本容器单元，可通过 `smartcanvas.read` 读取页面内容 |
| `Block ID` | 块 ID，`smartcanvas.read` / `smartcanvas.find` 返回的 MDX 中 `id` 属性值，用于 `smartcanvas.edit` 定位锚点 |

**文档结构**：

```
file_id（文档）
└── Page（页面）
    ├── Heading（标题，level 1-6）
    ├── Paragraph / Text（段落/文本）
    ├── BulletedList / NumberedList（列表）
    ├── Todo（待办事项）
    ├── Table（表格）
    ├── Callout（高亮块）
    ├── ColumnList（分栏布局）
    ├── Image（图片）
    └── ...（更多组件详见 mdx_references.md）
```

> ⚠️ **重要约束**：所有内容块（Block）必须挂载在 `Page` 下；`Page` 可以不指定父节点（挂载到根节点）。完整组件列表与规范详见 `mdx_references.md`。

---

## 创建智能文档 — create_smartcanvas_by_mdx

**【创建文档的首选工具】** 创建排版丰富的在线智能文档。

**【格式说明】** 统一使用 mdx 格式（`content_format="mdx"`，默认值，无需显式传入）。

- **MDX 向下兼容全部 Markdown 语法**：标题、列表、表格、代码块、引用、图片、链接等标准 md 语法可直接写入 `mdx` 字段，无需转换
- **MDX 同时支持高级组件**：分栏布局 `ColumnList`、高亮块 `Callout`、待办列表 `Todo`、表格 `Table`、带样式文本 `Mark` 等，适用于复杂排版
- 生成包含 MDX 高级组件的内容时，须严格遵循 `mdx_references.md` 规范并逐条自校验；纯 Markdown 语法无此约束

**【图片约束】** 所有图片禁止直接使用 http/https 外链，必须先调用 `upload_image` 上传获取 `image_id`，再填入对应位置：
- **MDX 组件**：封面图 `cover: image_id值`，正文图片 `<Image src='image_id值' alt='描述' />`
- **标准 Markdown 图片**：`![描述](image_id值)`
- 图片过大导致上传失败时，先本地压缩再重新上传，严禁回退使用 URL。

### 工作流

```
步骤 1：【阅读 MDX 规范】读 mdx_references.md 了解组件规范（组件列表、属性、取值白名单、格式约束）

步骤 2：【生成 MDX 内容】按规范生成包含 Frontmatter 和 MDX 组件的内容：
  - 有上游材料（纪要/总结/报告）时：以其结构为骨架，增强为文档版式
  - 无参考时：根据文档类型自由设计结构（参考「群聊产物→文档映射」的品类结构建议）

步骤 3：【图片处理 - 必须执行】
  - 封面图（frontmatter cover）：默认必须设置——网络搜索合适图片并下载 → 调用 upload_image 上传 → image_id 填入 cover 字段；仅当搜索/下载/上传失败时才去掉 cover
  - 正文图片（<Image> 元素）：必须先调用 upload_image 上传获取 image_id 填入 src 属性

步骤 4：【自校验】对照 mdx_references 逐条自校验（重点：cover 和 <Image src> 均为 image_id 而非 URL）

步骤 5：【调用工具创建文档】调用 create_smartcanvas_by_mdx（title + MDX 内容），从返回结果获取 file_id 和 url，回复正文给出可点击链接
```

### 参数说明

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `title` | string | ✅ | 文档标题。参数名必须为 `title`，不要使用 `doc_title`、`name`、`file_name` 等其他名称 |
| `mdx` | string | ✅ | 文档正文内容。MDX 向下兼容全部 Markdown 语法；使用 MDX 高级组件（`Callout` / `ColumnList` / `Todo` / `Table` 等）时须严格遵循 mdx_references 规范并逐条自校验。图片约束见上 |
| `content_format` | string | | 内容格式。默认 `"mdx"`，建议始终使用默认值——MDX 已向下兼容全部 Markdown 语法，无需切换 |

### 调用示例

```json
{
  "title": "项目需求文档",
  "mdx": "---\ntitle: 项目需求文档\nicon: 📋\n---\n\n# 项目需求\n\n<Callout icon=\"📌\" blockColor=\"light_blue\" borderColor=\"blue\">\n    本项目旨在开发一套智能文档管理系统。\n</Callout>\n\n## 功能需求\n\n<BulletedList>\n    文档创建功能\n</BulletedList>\n<BulletedList>\n    文档编辑功能\n</BulletedList>\n<BulletedList>\n    协作功能\n</BulletedList>"
}
```

### 返回值说明

```json
{
  "file_id": "doc_1234567890",
  "url": "https://docs.qq.com/doc/DV2h5cWJ0R1lQb0lH",
  "error": "",
  "trace_id": "trace_1234567890"
}
```

---

## 统一编辑工具（推荐）

> 💡 推荐使用统一编辑工具：`smartcanvas.get_top_level_pages` + `smartcanvas.read` + `smartcanvas.find` + `smartcanvas.edit` 组合，支持 MDX 格式内容、更简洁的 API 设计。

### smartcanvas.get_top_level_pages

**功能**：查询文档的顶层页面列表，返回所有顶级页面的基本信息，用于快速浏览文档结构。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file_id` | string | ✅ | 智能文档的唯一标识符 |

返回：`pages`（数组，含 `page_id` / `title`）、`error`、`trace_id`。

### smartcanvas.read

**功能**：读取智能文档指定页面的完整 MDX 格式内容。一次调用即返回页面全部内容。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file_id` | string | ✅ | 智能文档的唯一标识符 |
| `page_id` | string | | 要读取的页面 ID，为空时自动获取文档的第一个页面 |
| `next_token` | string | | 分页游标，首次请求为空，后续请求传入上次返回的 next_token 以获取下一页内容 |
| `size` | integer | | 每页返回的子节点数量，最大 20，为 0 或不传时默认为 20 |

### smartcanvas.find

**功能**：根据文本搜索智能文档中的 Block，返回匹配 Block 的 ID 和 MDX 格式内容。搜索结果中的 Block ID 可作为锚点，用于 `smartcanvas.edit` 精准编辑。

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file_id` | string | ✅ | 智能文档的唯一标识符 |
| `query` | string | ✅ | 搜索文本，系统将在文档所有页面中搜索包含该文本的 Block |

返回：`blocks`（数组，含 `id` / `content`）、`error`、`trace_id`。

### smartcanvas.edit

**功能**：编辑智能文档，支持 4 种操作：在指定位置前/后插入、删除、修改。

| Action | 说明 | id 参数 | content 参数 |
|--------|------|---------|----------|
| `INSERT_BEFORE` | 在指定 Block 前插入内容 | 锚点 Block ID（必填） | MDX 格式内容（必填） |
| `INSERT_AFTER` | 在指定 Block 后插入内容 | 锚点 Block ID（为空则追加到文档末尾） | MDX 格式内容（必填） |
| `DELETE` | 删除指定 Block | 要删除的 Block ID（必填，⚠️ 必须先通过 find/read 获取） | 不需要 |
| `UPDATE` | 修改指定 Block 的内容 | 要修改的 Block ID（必填，⚠️ 必须先通过 find/read 获取） | 新的 MDX 格式内容（必填） |

> ⚠️ **强制约束**：`UPDATE` 和 `DELETE` 操作的 `id` 参数**必须**来源于 `smartcanvas.find` 或 `smartcanvas.read` 的返回结果，**禁止**在未获取文档数据的情况下直接传入 id 执行 UPDATE 或 DELETE。
>
> ⚠️ **readonly 约束**：`smartcanvas.find` / `smartcanvas.read` 返回的 MDX 中，带 `readonly` 属性的块级组件（如 `<Table>`）为只读状态。**禁止**使用只读组件或其内部子元素的 `id` 作为编辑锚点；如需在只读组件附近操作，选择其上方或下方的非只读 Block 作为锚点。

**调用示例（在指定 Block 后插入内容）**：

```json
{
  "file_id": "your_file_id",
  "action": "INSERT_AFTER",
  "id": "block_abc123",
  "content": "## 新章节\n\n这是插入的新内容。"
}
```

**调用示例（追加到文档末尾）**：

```json
{
  "file_id": "your_file_id",
  "action": "INSERT_AFTER",
  "content": "追加到文档末尾的内容"
}
```

---

## 边界场景处理规范

#### 1. `ColumnList` 分栏删除边界场景

- **删除后只剩 1 个 Column**：不允许 `ColumnList` 中只有一个 `Column`，必须将整个 `ColumnList`（含剩余 Column 内所有内容）用 `UPDATE` 替换为普通块内容（Column 内子块平铺输出，去掉 `ColumnList` / `Column` 容器）。
- **删除后剩余 2 个或更多 Column**：用 `UPDATE` 更新整个 `ColumnList`，重新均分或合理分配各 `Column` 的 `width`（两列各 `50%`，三列各 `33%`）。
- **不得只 DELETE 单个 Column**，必须对 `ColumnList` 整体执行 `UPDATE`。

#### 2. `Callout` / `BlockQuote` 内容清空边界场景

- 删除容器内全部内容时，容器本身也应一并删除，不允许保留空容器。
- 对容器 `id` 执行 `DELETE`，而非仅删除其内部子块。

#### 3. 列表（`BulletedList` / `NumberedList` / `Todo`）删除含子项的列表项

- 删除某列表项时，若其下有子列表项，子项不能悬空独立存在。
- 对该列表项 `id` 执行 `DELETE`，系统会连同所有子项一并删除；若需保留子项内容，先用 `UPDATE` 将子项提升到父级或平铺为独立块，再执行 `DELETE`。

#### 4. `TableRow` / `TableCell` 使用边界

- `TableRow` 只能作为 `Table` 的直接子元素；`TableCell` 只能作为 `TableRow` 的直接子元素。
- **禁止**用 `TableRow` / `TableCell` 的 `id` 作为 INSERT_BEFORE / INSERT_AFTER 锚点插入非表格内容。
- **禁止**单独对 `TableRow` / `TableCell` 执行 DELETE / UPDATE；修改表格结构或单元格内容，应对整个 `Table` 执行 `UPDATE` 传入完整表格 MDX。
- `Table` 通常带 `readonly` 属性，此时其内部 id 均不可用，任何操作绕开只读表格，选其上方或下方的非只读 Block 作锚点。

```json
// 修改表格内容（如删除某行、修改某单元格）→ 对整个 Table 执行 UPDATE
{
  "file_id": "your_file_id",
  "action": "UPDATE",
  "id": "table_id",
  "content": "<Table>\n    <TableRow>\n        <TableCell>\n            列1内容\n        </TableCell>\n        <TableCell>\n            列2内容\n        </TableCell>\n    </TableRow>\n</Table>"
}
```

---

## 图片编辑说明

与创建场景图片约束一致：必须先 `upload_image` 上传获取 `image_id`，再设置到 `src` 属性，严禁使用外部 URL。

```json
// 步骤 1：先调用 upload_image 获取 image_id
// 步骤 2：将 image_id 设置到 content 的 Image src 属性中
{
  "file_id": "your_file_id",
  "action": "INSERT_AFTER",
  "id": "block_abc123",
  "content": "<Image src=\"upload_image返回的image_id\" alt=\"示例图片\" />"
}
```

---

## 典型工作流示例

> ⚠️ **定位策略**：有关键词 → 优先 `find`，找不到降级 `read`；无关键词 → 直接 `read`。**UPDATE / DELETE 前必须先通过 `find` 或 `read` 获取真实 Block ID，禁止跳过。**

### 工作流一：用户指定了编辑位置（有查询意图）

```
步骤 1：smartcanvas.find(file_id, query="用户指定的关键词") 搜索目标 Block
步骤 2A：找到匹配 → 将 Block 列表展示给用户确认锚点 → smartcanvas.edit 执行操作
步骤 2B：未找到（降级）→ smartcanvas.read(file_id) 读全文 → 在 content 中定位目标内容 →
        分析并猜测合适锚点位置 → smartcanvas.edit 执行操作
```

### 工作流二：用户未指定编辑位置（无查询意图）

```
步骤 1：smartcanvas.read(file_id) 读取文档全部内容（⚠️ UPDATE/DELETE 操作此步骤为必须）
步骤 2：根据文档内容和用户意图决定操作：
  → 插入到最前：smartcanvas.edit(action=INSERT_BEFORE, id=首个Block ID, content=MDX内容)
  → 插入到最后：smartcanvas.edit(action=INSERT_AFTER, id为空, content=MDX内容)
  → 插入特定位置：smartcanvas.edit(action=INSERT_BEFORE/INSERT_AFTER, id=锚点ID, content=MDX内容)
  → 修改特定内容：smartcanvas.edit(action=UPDATE, id=目标Block ID, content=新MDX内容)【id 必须来自 find/read】
  → 删除特定内容：smartcanvas.edit(action=DELETE, id=目标Block ID)【id 必须来自 find/read】
```

### 工作流三：直接追加内容到文档末尾

```
步骤 1：smartcanvas.edit(file_id, action=INSERT_AFTER, id为空, content=MDX内容)
```

### 工作流四：创建分栏布局

```
步骤 1：确定插入位置（用户指定关键词 → find；未指定 → read 后选锚点）
步骤 2：构造 ColumnList MDX：
   两列等宽：<ColumnList><Column width="50%">左列</Column><Column width="50%">右列</Column></ColumnList>
   三列等宽：各 33%、34%（width 之和必须 100%，至少 2 个 Column）
步骤 3：smartcanvas.edit(action=INSERT_AFTER, id=锚点ID 或空, content=ColumnList MDX)
```

### 工作流五：向已有分栏/修改分栏

```
步骤 1：smartcanvas.find / read 获取目标 ColumnList 的 id 与完整 MDX
步骤 2：在原有 MDX 基础上修改（保持 ColumnList/Column 结构不变，width 之和 100%，至少 2 列）
  注意：不能单独对 Column 内子块 INSERT_BEFORE/INSERT_AFTER，必须对整个 ColumnList 执行 UPDATE
步骤 3：smartcanvas.edit(action=UPDATE, id=ColumnList Block ID, content=完整新 MDX)
（删除后只剩 1 列时：将 ColumnList 整体 UPDATE 为平铺的普通块）
```

---

> 📌 **提示**：`file_id` 可通过 `manage.search_file` 搜索获取，或从创建文档的返回结果中获取。所有内容块必须挂载在 `Page` 下，完整组件列表详见 `mdx_references.md`。