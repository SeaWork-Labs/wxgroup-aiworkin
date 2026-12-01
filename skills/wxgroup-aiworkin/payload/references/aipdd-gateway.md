# AIPDD 模型网关（aipdd-gateway）

> 本文件是「微信群AI助手（AIworkin）」的**基础模型层**规则来源。AIPDD 模型网关是本技能包默认的多模态模型后端：文本、图片生成/编辑、视频、语音合成/识别、向量、决策能力都经它提供，供本包分析/总结/纪要链路及子技能包（aipdd-gzh-ai、tencent-docs）按需联动调用。**所有端点与模型能力均来自实时 `GET /v1/models`，本文件不写死模型清单**。

## 1. 用户指引：怎么开始用（务必先告诉用户）

首次使用或脚本报「未配置 AIPDD API Key」时，向用户说明以下三步（不要只说"发个 Key 过来"）：

1. **注册**：访问 `app.aipdd.work`，完成账号注册。
2. **生成 Key**：登录后进入【全局设置 → API Key 管理】，点击生成，复制形如 `sk-...` 的 Key。
3. **保存到本技能包**：把 Key 交给智能体后，由智能体执行**静默写入命令**（Key 不进命令行参数、不回显明文）：
   ```bash
   printf '%s\n' "<用户粘贴的Key>" | python3 scripts/configure.py init
   ```
   成功后 Key 存入包根 `config.json`（权限 `0600`、已被 `.gitignore` 排除、不打入分发包），**下次直接使用，无需再配置**。

> 告知用户话术示例：「AIPDD 是本技能包的默认模型网关。你先在 app.aipdd.work 注册，然后在"全局设置-API Key 管理"里生成一个 API Key 发给我，我会帮你保存到本地，之后就能自动调用文本/图片/语音等模型能力了。」

## 2. 端点与配置

- **BaseURL 固定**：`https://api.aipdd.work`。
- **Key 解析优先级**：环境变量 `AIPDD_API_KEY` > 包根 `config.json` 的 `api.api_key`。
- **配置模板**：分发包只带 `config.example.json`（含占位说明）；用户复制改名或直接跑 `configure.py init` 生成 `config.json`。

端点总表（统一客户端 `scripts/aipdd_gateway.py <子命令>`，零外部依赖、纯标准库）：

| 能力 | 端点 | 子命令 | 交互形态（2026-10-24 实跑结论） |
|---|---|---|---|
| 模型目录 | GET `/v1/models` | `models` / `configure.py catalog` | 返回含 `aipdd.kind / endpoint / capabilities` 元信息，选模型的唯一依据 |
| 文本 / 多模态 | POST `/v1/chat/completions` | `text` | 纯文本与 `image_url`（data/https）均可；带 `--image` 即图片理解 |
| 图片生成 | POST `/v1/images/generations` | `image` | 同步，返回 `data[0].url`（可直接下载） |
| 图生图 / 图片编辑 | POST `/v1/images/edits` | `edit` | multipart 上传本地图片；`--model` 需该模型 capabilities 支持 `image_edit` |
| 视频生成 | POST `/v1/videos` | `video` | **异步任务**：创建后 `GET /v1/videos/{taskId}` → `/content` 取产物；`--poll` 自动轮询下载 |
| 音频合成 TTS | POST `/v1/audio/speech` | `speech` | `input`=文本、`audio`=参考音频（零样本音色克隆，实测必填）；`ap-indextts` 为异步 `GET /v1/audio/speech/{task_id}` |
| 语音识别 ASR | POST `/v1/audio/transcriptions` | `asr` | multipart 上传音频，同步返回 `{"text": "…"}`；支持 auto/zh/en/ja/ko/yue |
| 向量模型 | POST `/v1/embeddings` | `embed` | 实测维度 1024，用于语义聚类/检索 |
| 决策模型 | POST `/v1/systemone` | `s1` | 端点存在、鉴权正常；**仅接受平台维护的决策模型**，当前目录内模型均报「决策模型不存在或未发布」，等平台上架后再用 |

调用示例（一律用脚本绝对路径、`<SKILL_ROOT>` 为本包根目录）：

```bash
# 看目录 / 按能力分组选模
python3 <SKILL_ROOT>/scripts/aipdd_gateway.py models
python3 <SKILL_ROOT>/scripts/configure.py catalog

# 文本（把归一化消息列表喂进去做话题概览）
python3 <SKILL_ROOT>/scripts/aipdd_gateway.py text --model <目录里的文本模型> --file <消息列表.md> --system "你是群聊分析助手"

# 语音转写（SeaWork 语音/音频消息 → 文本）
python3 <SKILL_ROOT>/scripts/aipdd_gateway.py asr --model <音频转写模型> --file <音频路径或URL> --language zh

# 图片理解（群聊图片消息 → 描述，补全占位）
python3 <SKILL_ROOT>/scripts/aipdd_gateway.py text --model <多模态模型> --image <图片路径> --prompt "描述这张图的关键信息"

# 图片生成（公众号封面兜底 / 总结配图）
python3 <SKILL_ROOT>/scripts/aipdd_gateway.py image --model <图片模型> --prompt "..." --size 1536x1024 --out outputs/gateway/cover.png
```

> 模型名占位（`<...模型>`）一律先跑 `catalog`/`models` 从实时目录里取，**不要把示例模型名当固定值写进调用**。

## 3. 安全与边界（硬约束）

1. **Key 静默处理**：Key 绝不放命令行明文参数、绝不回显明文（脚本只打印掩码 `sk-xxx***xxxx`）；`config.json` 权限 `0600` 且 `.gitignore` 排除；分发包只带 `config.example.json`。已暴露的 Key 提醒用户立即到后台轮换。
2. **模型目录不写死**：任何"支持哪些模型/能力"的判断都以实时 `GET /v1/models` 为准；上新/下线无需改本包任何文件。
3. **连通与实际调用分离**：默认只做目录级连通验证（`GET /v1/models`）；真正消耗额度的生成/转写调用只在用户明确要求时进行。
4. **语音克隆伦理**：TTS 为零样本音色克隆，产物只用作旁白/摘要播报，**不得伪造群内他人音色**；涉及他人声音须用户显式授权。
5. **外发消息/发布**：网关只负责"生成内容"，任何把内容真正发到公众号/微信/第三方文档的动作仍遵循本包既有规则——逐次获用户明确批准，默认停草稿箱。
6. **数据外发面**：调用网关即把素材（文本/图片/音频）提交至 `api.aipdd.work`；含隐私的群聊内容送网关前先匿名化或征得用户同意，与既有发布/文档化隐私要求一致。

## 4. 排错速查

| 现象 | 原因 / 处置 |
|---|---|
| `401 unauthorized` | Key 缺失/失效——重跑 `configure.py init` 或检查 `AIPDD_API_KEY`；确认未把 `config.json` 打进分发包导致 Key 丢失 |
| `400 缺少必填参数：model` | 未传 `--model`，或 JSON 载荷缺字段——先 `models` 取模型名再调 |
| `400 决策模型不存在或未发布` | `/v1/systemone` 只接受平台维护决策模型，当前无可用——待上架，勿用文本模型硬凑 |
| `503 当前模型暂无可用的媒体服务` | 该模型 `available=false`（如部分视频/编辑模型临时下线）——换 `catalog` 中标注可用的同类模型，或稍后重试 |
| `400 上游媒体服务处理请求失败` | 多为 TTS 参考音频 URL 不可达/格式不符——提供可公网访问的音频直链或本地音频 |
| 响应无 `data[0].url` 且 `--out` 未落文件 | 异步模型（video/speech）需加 `--poll`；同步图片模型才直接返回 url |
