---
name: douyin-fetch
description: 抖音文案采集·爆款拆解（主技能包「微信公众号AI运营助手」的采集子技能）。采集抖音视频/语音 → 提取口播文案 → 文案分析（爆款拆解），产出文案与分析报告后自动衔接主包写作（咪蒙/卡兹克等风格）→ 排版 → 发布公众号。支持两类输入：1) 抖音视频链接/ID → 下载视频、提取口播文案（API字幕优先，FunASR API 转写兜底）；2) 语音文件/音频URL/平台文件ID → FunASR 语音转写。触发词：采集抖音视频、下载抖音视频、提取抖音文案、抖音口播提取、抖音爆款拆解、抖音文案分析、抖音视频转文字、抖音字幕提取、扒抖音文案、语音转文字、音频转写、筛选抖音爆款、抖音视频数据分析。转写引擎唯一：仅 FunASR 平台 API（https://api.aipdd.work），必须配置 API Key；获取视频信息默认 Playwright 自动拦截详情 API（SSR 解析已被抖音反爬拦截，禁止尝试）。
license: MIT
---

# 抖音文案采集 · 爆款拆解（子技能包）

> **子技能包说明**：本包是主技能包「微信公众号AI运营助手（AIPDD）」的采集子技能包，入口文件 `douyin-fetch_SKILL.md`。
> 负责全链路第一步「采集 + 分析」：抖音视频/语音 → 口播文案 → 爆款拆解报告。
> 采集脚本 `douyin_fetch.py` 与依赖清单在**主包共用目录**（`<SKILL_ROOT>/scripts/`、`<SKILL_ROOT>/requirements.txt`、`<SKILL_ROOT>/config.json`），写作/排版/发布等后续链路全部复用主包共用能力，本包不重复造轮子。

## 功能定位与工作流

```
用户输入：抖音链接/视频ID（或语音素材）
  ↓
① 采集：<SKILL_ROOT>/scripts/douyin_fetch.py detail <video_id> --keyword <关键词>
  → 得到口播文案 txt（如无字幕自动走 FunASR 兜底）
  ↓
② 分析：按下方「文案分析框架」拆解，输出结构化分析报告
  ↓
③ 衔接写作：按主包「风格选择」路由（咪蒙 / khazix-writer 7 套 / 仿写）把文案扩写成公众号长文
  ↓
④ 排版（共用）：主包排版工作流 → 合规 HTML → validate 到 0 ERROR → 预览页
  ↓
⑤ 发布（共用）：主包发布工作流 → 草稿箱 / 直接发布
```

用户说「一键 / 直接搞定 / 自动」时①→⑤全自动执行，中途不提问（发布默认进草稿箱，`--publish` 直发需用户显式要求）；否则分步执行，用户可停留在任意一步（只要文案 / 只要分析报告 / 只要排版产物）。

## 前置条件

- Python 3.10+；依赖（httpx、playwright、pillow）：
  ```
  python3 -m venv .venv
  .venv/bin/pip install -r <SKILL_ROOT>/requirements.txt
  ```
  之后用 `.venv/bin/python <SKILL_ROOT>/scripts/douyin_fetch.py <命令>` 运行（下文 `python` 请替换为 `.venv/bin/python`）。
- **FunASR API Key（sk-xxxx）**：环境变量 `AIPDD_API_KEY` 或 `<SKILL_ROOT>/config.json` 的 `api.api_key`（环境变量优先）。获取方式：注册 www.aipdd.work → 【全局设置-API Key 管理】生成。**API Key 是转写的唯一前提**，没有本地模型或其他替代方案。
- 抖音场景：FFmpeg（`brew install ffmpeg`）；Playwright（获取视频信息默认方案；系统已装 Chrome 时自动用 channel=chrome，否则 `.venv/bin/playwright install chromium`）。
- 公众号发布场景（衔接主包发布时）：AppID/AppSecret + IP 白名单，见主包 `references/publish-guide.md`。

## ① 文案采集（抖音/语音）

### 强制约束（最高优先级，必须无条件遵守）

> 1. 转写引擎唯一：所有转写必须通过 `douyin_fetch.py` 调用 FunASR 平台 API（`https://api.aipdd.work`）完成；
> 2. **禁止**使用本地 Whisper、其他本地模型、其他在线转写服务等任何替代方案；
> 3. 提示「缺少 FunASR API Key」时唯一动作：请用户提供/配置 API Key（config.json `api.api_key` 或环境变量 `AIPDD_API_KEY`），配置完成后重跑原命令；
> 4. **向用户索要 API Key 时，请求话术必须附带获取指引**：请注册 www.aipdd.work，并进入【全局设置-API Key 管理】中进行生成 APIkey；不得只让用户"发个 Key 过来"而不告诉获取方式；
> 5. 不要因缺 Key 改变流程、降级方案或自作主张找替代工具。

### 🚫 已废弃路线（实测判死，禁止探索）

- SSR 页面解析（`RENDER_DATA`）——被抖音反爬拦截
- 分享页 HTML 抓取（v.douyin.com/...）——SPA 动态渲染无数据
- 移动端页面（m.douyin.com 等）——需登录态
- 直接调用 web API（aweme/v1/...）——无签名被拦
- `--script` 强制 SSR 参数——已移除

获取视频信息只允许：**`detail` 命令（Playwright 自动拦截）** → 失败用 Chrome MCP → 再失败提示用户手动处理。

### 流程 A：抖音链接转写（用户提供抖音链接/视频ID）

1. 从用户输入中提取 video_id：纯数字直接使用；完整链接取 `/video/` 后部分；`v.douyin.com` 短链接直接传给脚本，会自动解析重定向
2. **记录搜索关键字**（如有），用于目录分组和文件命名
3. **获取视频详情（默认方案）**——脚本用 Playwright 自动打开视频页并拦截 `aweme/v1/web/aweme/detail/` 详情 API，**一条命令完成全部后续流程**（拦截 → 解析 → 下载 → 提取文案 → 保存）：
   ```
   python <SKILL_ROOT>/scripts/douyin_fetch.py detail <video_id> --keyword <搜索关键字>
   ```
   - 若 Playwright 不可用或拦截失败：用「Chrome MCP 拦截（备选方案）」获取响应体存为 `detail.json`，执行 `python <SKILL_ROOT>/scripts/douyin_fetch.py process detail.json --keyword <搜索关键字>`
   - **若报「缺少 FunASR API Key」**：向用户索要 API Key 时必须**附带获取指引**（见上方强制约束第 4 条），配置后重跑；**禁止**改用本地 Whisper 或其他转写工具，转写引擎唯一（FunASR 平台 API）
4. 视频无内置字幕时脚本**自动走 FunASR 兜底**：优先使用视频详情中的**原声音频直链**（`music.play_url`，douyinstatic.com 的 mp3，无防盗链，实测有效）；仅当视频使用他人 BGM（music.title 非"原声"）时才需用户提供音频来源：
   ```
   python <SKILL_ROOT>/scripts/douyin_fetch.py process detail.json --keyword <搜索关键字> --audio-url https://xxx.com/audio.wav
   ```
5. 汇报：视频文件路径、文案内容（标注来源：API字幕 / FunASR API）、互动数据
6. **衔接**：文案到手后，默认询问是否进入「② 文案分析 + ③ 写作」；用户说「一键/继续/直接发公众号」→ 直接走完整链路

### 流程 B：语音转写（用户提供音频 URL / 平台文件 ID）

1. 确认音频地址（公网 URL 或平台文件 ID；FunASR 不接受本地文件路径）
2. 用户有字幕需求时加 `--subtitle`（生成 SRT/VTT 字幕文件）：
   ```
   python <SKILL_ROOT>/scripts/douyin_fetch.py transcribe --audio <音频URL或fileId> --name 会议录音
   python <SKILL_ROOT>/scripts/douyin_fetch.py transcribe --audio <音频URL或fileId> --subtitle --language zh --name 课程音频
   ```
3. 汇报：转写文本、时长、分段数、说话人数；字幕模式附带字幕文件路径
4. **衔接**：同上，文案可继续分析写作发布

### 流程 C：筛选+下载（用户说"帮我筛选抖音视频"、"找爆款"等）

1. 检查 `<SKILL_ROOT>/config.json` 中 `filter.candidates` 是否有候选视频
2. 如果没有，提示用户提供候选视频列表（格式：`视频ID, 标题, 作者, 点赞, 评论, 收藏, 分享`）
3. 用户想临时调整筛选阈值时用命令行参数覆盖：
   ```
   python <SKILL_ROOT>/scripts/douyin_fetch.py filter --min-digg 10000 --min-comment 0 --min-share 0
   ```
4. 执行脚本并汇报结果；筛选出的爆款视频可逐个走①→⑤

### Chrome MCP 拦截（备选方案）

仅当 `detail` 命令（Playwright）不可用或拦截失败时使用：

1. 用 `navigate_page` 打开 `https://www.douyin.com/video/{video_id}`
2. 用 `list_network_requests` 查找包含 `aweme/v1/web/aweme/detail/` 的请求（若直接拦截不到，可尝试页面内安装 fetch/XHR 拦截器后点击推荐视频触发 SPA 跳转再返回，捕获最新响应）
3. 用 `get_network_request` 获取该请求的响应体（JSON），**保存为本地文件**（如 `detail.json`；响应可能 80-100KB，不要全文贴到对话中）
4. 用 `process` 命令完成后续全流程（解析 → 下载 → 提取文案 → 保存）：
   ```
   python <SKILL_ROOT>/scripts/douyin_fetch.py process detail.json --keyword <搜索关键字>
   ```
5. 或者直接从 JSON 中手动提取所需字段（不下载视频、仅看信息时）

## ② 文案分析（爆款拆解）

对采集到的口播文案按以下框架分析，输出结构化分析报告（这是写作的输入，一键模式下自动执行，不单独交付；用户只要报告时单独交付）：

1. **选题定位**：内容主题是什么、目标人群是谁、情绪基调（励志/干货/共鸣/猎奇…）
2. **结构拆解**：开场钩子（前 3 句如何抓住人）、叙事节奏（冲突→转折→递进/并列）、结尾升华（CTA/金句收束）
3. **表达手法**：口语化金句、具体案例/数字、反问设问、对比冲突、排比节奏（标注原文例句）
4. **互动设计**：引导评论/点赞/转发的设计点、可引发讨论的争议点
5. **可复用资产**：可提炼的核心观点、金句、素材（案例/数据/比喻）——写作时要保留的"原文骨肉"
6. **扩写方向建议**：公众号长文章节规划（引言→N 个分论点→收尾）、可深挖的角度、需补充的信息（背景/数据/案例来源）

**分析输出格式**（Markdown，命名 `{视频标题}_文案分析.md`，与文案同目录）：

```
# 文案分析：{标题}
- 视频信息：作者 / 互动数据 / 文案来源
## 1. 选题定位
## 2. 结构拆解
## 3. 表达手法
## 4. 互动设计
## 5. 可复用资产
## 6. 扩写方向建议（章节规划）
```

## ③ 衔接写作（主包风格选择）

用户说「扩写 / 写文章 / 写稿子 / 帮我写一篇」，或一键模式下分析完成后，**按主包 aipdd-gzh-ai_SKILL.md「风格选择」路由到对应写作子技能**：

1. **素材即采集的文案 + 分析报告**：扩写是「原文骨肉 + 增量扩展」——核心观点、金句、案例素材来自原文案，但要按写作风格重写句子、重组结构、补充背景/论证/细节，**禁止直接复制原文段落**（连续 8 字与原文相同即违规，规则见 `<SKILL_ROOT>/references/imitation-guide.md`）。
2. **选风格**：用户点名风格直接用；拿不准问一句调性。情感/职场/家庭/社会议题类高情绪观点文 → `skills/mimeng-writer/`（咪蒙风格）；其余题材 → `skills/khazix-writer/`（7 套风格：卡兹克风/情绪共鸣/犀利吐槽/深度特稿/干货清单/温暖治愈/理性分析，索引见其 `references/style-index.md`）。
3. **写作**：按所选风格库执行：定简报 → 按该风格结构模板写 → 写时直接执行句式/节奏规则 → 按该风格自检要点逐项核对并输出结论。写作时直接执行 `<SKILL_ROOT>/references/deai-check.md` 的自动改写规则（删套话、长短句交替、禁排比三连、具体化、打破完美三段式、结尾具体收束）。
4. **交付与衔接**：交付 Markdown 草稿 + 风格说明；结构确认后**默认衔接主包排版工作流**，用户只要稿子就停在 Markdown。

## ④⑤ 排版与发布（主包共用）

- **排版**：主包 aipdd-gzh-ai_SKILL.md「排版工作流」——选主题（`<SKILL_ROOT>/references/theme-index.md`）→ 读组件库 → 装配合规 HTML → `validate_gzh_html.py` 校验到 0 ERROR → `wrap_preview.py` 生成预览页。
- **发布**：主包 aipdd-gzh-ai_SKILL.md「发布工作流」——凭证检查（config.json / `~/.wechat_publish.json` / 环境变量）→ 封面图（无图用 PIL 生成 1536×1024）→ `wechat_publish.py` 建草稿或直发；报错对照 `<SKILL_ROOT>/references/publish-guide.md` 错误排查表与 `<SKILL_ROOT>/references/公众号发布踩坑记录-2026-08-19.md`。

## 配置说明（主包 config.json）

所有配置项在主包根目录 `config.json`，支持空值使用智能默认值：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `output_dir` | 输出根目录 | `~/抖音下载/` |
| `ffmpeg_path` | FFmpeg 路径 | 系统 PATH 中的 ffmpeg |
| `appid` / `secret` | 公众号凭证（也可用 `~/.wechat_publish.json` 或环境变量） | 空 |
| `api.base_url` | FunASR 平台 Base URL | `https://api.aipdd.work` |
| `api.api_key` | FunASR API Key（环境变量 `AIPDD_API_KEY` 优先；注册 www.aipdd.work → 全局设置-API Key 管理 生成） | 空 |
| `funasr.*` | 转写任务参数（task_type / language / output_formats / 字幕格式 / 说话人分离等） | 见 config.example.json |
| `filter.*` | 爆款筛选规则（最低点赞/评论/分享、候选列表） | 见 config.example.json |
| `browser.wait_timeout` | 页面等待时间 | 10秒 |
| `download.timeout` | 下载超时 | 90秒 |
| `subtitle.method` | 抖音文案策略：`api_first` | `api_first` |

## 安全说明

- **数据外发**：仅向 FunASR 平台（`api.aipdd.work`）提交音频 URL/fileId 与任务参数；向微信官方 API（`api.weixin.qq.com`）提交文章内容与凭证标识（secret 不出本地）；抖音侧仅 GET 下载请求。不发送用户提示词原文。
- **转写计费**：FunASR 转写按音频实际秒数计费（AWcoin），提交音频即创建计费任务，任务失败/取消退回冻结费用。
- **凭证安全**：AppSecret 只存本地（config.json / `~/.wechat_publish.json` / 环境变量），脚本任何输出不打印 secret；API Key 不要提交到公开仓库。
- **无远程代码**：纯文本 Python 脚本，无二进制、无动态执行、无自更新机制。

## 输出产物

```
~/抖音下载/AI新闻/
├── 2026-04-19 一周AI大事盘点.mp4              ← 视频文件
├── 2026-04-19 一周AI大事盘点.txt               ← 口播文案
├── 2026-04-19 一周AI大事盘点.srt               ← 字幕（FunASR 字幕任务生成）
├── 2026-04-19 一周AI大事盘点_文案分析.md       ← ② 文案分析报告
└── 2026-04-19 一周AI大事盘点_公众号长文.md     ← ③ 扩写稿
```

文案文件格式：
```
视频ID: 7611489793444171048
标题: 打破信息茧房之后才知道之前都在傻干活
作者: Ai破壁人小彭
互动: 👍68,575 💬218 ⭐35,416 🔗6,410
文案来源: API字幕          ← 或 FunASR API (aipdd_funasr_transcribe)
==================================================
【口播文案】

（文案内容）
```

## 常见问题

| 问题 | 解决方案 |
|------|----------|
| 运行报 "No module named 'httpx'" | 按前置条件创建虚拟环境安装 `<SKILL_ROOT>/requirements.txt`，用 `.venv/bin/python` 运行 |
| 「缺少 FunASR API Key」 | 向用户索要 Key 时必须附带获取指引（标准文案见「强制约束」），配置（环境变量 `AIPDD_API_KEY` 或 config.json `api.api_key`）后重跑原命令；**禁止**改用本地 Whisper 等替代方案 |
| "接口鉴权失败（401）" | 检查 API Key 是否正确、账户是否有余额 |
| "无法获取抖音视频信息" | 默认：`detail` 命令（Playwright 自动拦截）；失败用 Chrome MCP 拦截 `aweme/v1/web/aweme/detail/` 响应体存文件 → `process` 命令；再失败提示用户手动处理 |
| "API字幕内容为空" | 自动进入 FunASR 兜底：优先原声音频直链（`music.play_url`）转写；无原声时才需提供 `--audio-url` |
| "FFmpeg 提取音频失败" | 检查 ffmpeg 是否已安装：`ffmpeg -version` |
| 任务长时间 QUEUED/RUNNING | 属正常排队，按 `pollAfterMs` 自动轮询；可调大 `funasr.poll_timeout` |
| 创建任务报"输入文件 URL 不可达" | 视频直链（douyinvod）有防盗链；改用详情 JSON 中 `music.play_url` 原声音频直链（脚本已自动处理） |
| 创建任务报"格式不在允许的类型列表中" | 提交了视频/未知类型 URL；FunASR 只接受 `audio/*` |
| 报"缺少 playwright" | 安装 `<SKILL_ROOT>/requirements.txt`；系统已装 Chrome 时无需下载 chromium，否则 `.venv/bin/playwright install chromium` |
| Playwright 拦截失败 | 可能需要登录/验证：可改用 Chrome MCP 拦截详情 API，或先手动打开页面登录后再试 |

## 目录结构

```
skills/douyin-fetch/
└── douyin-fetch_SKILL.md       ← 本文件（子技能入口，不叫 SKILL.md 以避免与主包冲突）
```
采集脚本 `douyin_fetch.py`、依赖 `requirements.txt`、配置 `config.json` 均复用主包共用目录（`<SKILL_ROOT>/scripts/` 等），不在此重复存放。
