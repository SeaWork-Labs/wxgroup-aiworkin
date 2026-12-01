# 自动化发布指南 —— 官方 API 发草稿 / 发布

排版产物（合规 HTML）通过微信公众平台开放 API 自动创建草稿箱文章，可选直接发布。脚本：`scripts/wechat_publish.py`（纯标准库，零第三方依赖）。

接口依据（官方文档）：
- 新增草稿 `draft/add`：
- 发布草稿 `freepublish/submit`：

## 一、前置条件

- **已认证公众号**（`draft/add` 认证/未认证均可；`freepublish/submit` 仅认证账号可用。未认证号走半自动：预览页手动粘贴）
- **AppID / AppSecret**：mp.weixin.qq.com 后台 → 设置与开发 → 基本配置（secret 只在首次生成时完整展示，注意保存）
- **IP 白名单**：基本配置里把服务器/本机出口 IP 加进白名单（查出口 IP：`curl ifconfig.me` 或 ip.3322.net）；不在白名单会报 40164。**走 VPN 时出口 IP 会变，需提示用户确认当前出口 IP**（2026-08-19 实战）
- Python 3（脚本只用标准库）

## 二、凭证配置（config 文件）

**方式一（推荐，用户提供即自动保存）**：用户首次提供 AppID/AppSecret 时，用脚本自动保存到用户级配置 `~/.wechat_publish.json`（权限 600，仅本机可读），**下次发布自动复用，无需用户重复提供**：

```bash
<SKILL_ROOT>/scripts/wechat_publish.py save-credentials --appid "wx1234567890abcdef" --secret "公众号后台的 AppSecret"
```

**方式二（项目级）**：把模板复制到**当前工作目录**的 `config.json` 并填入真实值：

```bash
cp config.example.json config.json   # 在 skill 目录或任意工作目录执行
```

```json
{
  "appid": "wx1234567890abcdef",
  "secret": "公众号后台的 AppSecret"
}
```

**方式三（用户级手动）**：配置文件 `~/.wechat_publish.json`（同上结构，save-credentials 写入的就是它）。

**方式四**：环境变量 `WECHAT_APPID` / `WECHAT_SECRET`。

查找优先级：`--config` 指定文件 > **当前目录 `config.json`** > `~/.wechat_publish.json` > 环境变量。

安全要求：`config.json` 含密钥，**不要提交到 git/同步盘**（config.example.json 是空模板，可入库）；脚本任何输出都不打印 secret。

## 三、发布流程（脚本自动完成，对应官方接口）

1. **取 access_token**：`cgi-bin/token`。脚本缓存到 `~/.wechat_publish_token.json`（2 小时内复用，防触发每日 2000 次限额）。
2. **上传封面（必填）**：`material/add_material` 传永久图片素材，返回 `thumb_media_id`。官方要求图文草稿封面 `thumb_media_id` 必填且必须是永久素材——脚本用 `--thumb` 指定的本地图自动完成上传。
3. **创建草稿**：`draft/add`，body 含 title（≤32 字）/ author（≤16 字）/ digest（≤120 字，缺省自动取）/ content（排版产物 HTML）/ thumb_media_id。
4. **直接发布（可选 `--publish`）**：`freepublish/submit`，body 为 `{"media_id": "草稿media_id"}`，返回 `publish_id`。**注意：提交成功 ≠ 发布完成**——原创声明、平台审核等仍可能失败，发布是异步任务。脚本随后自动轮询 `freepublish/get`（最多 3 次，间隔 5 秒）查询状态：0 成功（附文章链接）/ 1 发布中 / 2 原创失败 / 3 常规失败 / 4 审核不通过。仍未完成时请到后台「发表记录」查看，或等事件推送 `PUBLISHJOBFINISH`。

## 四、用法

```bash
# 创建草稿（封面必填）
<SKILL_ROOT>/scripts/wechat_publish.py 文章_排版_摸鱼绿(moyu-green).html \
    --title "标题" --author "作者" --thumb 封面图.jpg

# 创建草稿并直接发布（自动查询发布状态）
<SKILL_ROOT>/scripts/wechat_publish.py 文章.html --title "标题" --thumb 封面.jpg --publish

# 只打印将调用的接口与请求体，不发真实请求（先验一遍）
<SKILL_ROOT>/scripts/wechat_publish.py 文章.html --dry-run

# 自动进化取证：探测平台接口可用性（凭证就绪时用）
<SKILL_ROOT>/scripts/wechat_publish.py diagnose

# 保存凭证（用户首次提供 AppID/Secret 时调用，之后自动复用、无需重复提供）
<SKILL_ROOT>/scripts/wechat_publish.py save-credentials --appid "wx..." --secret "..."
```

| 参数 | 说明 |
|---|---|
| `<article.html>` | 排版产物（必填；发布前先跑 `validate_gzh_html.py` 到 0 ERROR） |
| `--config PATH` | 凭证配置文件路径（最高优先级） |
| `--title TEXT` | 文章标题，≤32 字；缺省从 HTML 或文件名推断 |
| `--author TEXT` | 作者名，**≤16 字**（超长报 45110，建议短名如 `AIPDD`）；缺省留空；**正文文末署名不受此限制**，可写完整身份 |
| `--digest TEXT` | 摘要，≤120 字；缺省取正文去标签后前 120 字 |
| `--thumb IMG` | 封面图本地路径（**必填**），自动上传为永久素材；无图或生图接口限流时，用 PIL 本地生成 1536×1024 横版兜底 |
| `--publish` | 创建草稿后直接发布并轮询状态（订阅号每日 1 次，慎用） |
| `--dry-run` | 只打印接口与请求体，不发真实请求（无凭证/无封面也可预览） |
| `save-credentials --appid … --secret …` | 子命令：保存凭证到 `~/.wechat_publish.json`（权限 600），下次自动复用 |

退出码：`0` 成功；`1` 参数/凭证问题；`2` 微信接口调用失败。

## 五、错误排查表

| 错误码 | 含义 | 处理 |
|---|---|---|
| -1 | 系统繁忙 | 稍后重试 |
| 40001 | access_token 无效/过期 | 删除 `~/.wechat_publish_token.json` 重试 |
| 40013 | appid 错误 | 检查 config |
| 40125 | secret 错误 | 检查 config |
| 40164 | 请求 IP 不在白名单 | 后台基本配置添加出口 IP（`curl ifconfig.me` 查询）；**走 VPN 时出口 IP 会变，需提示用户确认当前出口 IP** |
| 41001 | access_token 缺失 | 同上 40001 |
| 45009 | 接口调用超限 | 换时段重试（token 已本地缓存，正常不会被限） |
| 45110 | author 字段超限（≤16 字） | 缩短 `--author`；**正文文末署名不受 author 字段限制**，可写完整身份；交付时提示用户后台可再改作者名 |
| 48001 | api 功能未授权 | 公众号未认证 / 接口未开通（freepublish 仅认证号）。**未认证号半自动路径：API 建草稿成功后，提醒用户登录 mp.weixin.qq.com → 草稿箱 → 手动点「发布」**（最顺路径，连复制粘贴都省了） |
| 53010 | 发表内容命中安全策略 | 检查正文敏感内容 |
| 53503 | 草稿未通过发布检查 | 检查草稿信息（标题/摘要/封面/正文） |
| 53504 | 需前往公众平台官网使用草稿 | 用 --publish 前先到后台手动保存一次草稿 |
| 53505 | 请手动保存成功后再发表 | 同上，后台手动保存后再发布 |
| **未收录错误码** | 疑似平台改版（错误码体系变化） | 走自动进化自愈协议，见下节「平台改版自愈」 |

## 六、平台改版自愈（自动进化）

微信 API 接口路径/字段/错误码、编辑器粘贴规则随时可能调整。脚本已内置**取证与诊断**能力，失败时按下述流程自查自修（详细协议见 [platform-change-log.md](platform-change-log.md)）：

1. **取证**：脚本对未知错误码 / 响应结构变化自动落盘快照到 `logs/wechat_publish_fail_*.json`（接口、错误码、响应摘要，不含 secret），并在输出里给出自愈指引。
2. **诊断**：`wechat_publish.py diagnose` 逐个探测只读接口（getcallbackip / material/get_materialcount / draft/count），输出脚本预期接口清单（`API_ENDPOINTS`）与实际可用性对照，帮助定位是哪个环节改版。
3. **比对**：用 WebFetch 抓官方文档核对（接口依据见本文件开头链接）：接口路径、请求参数、响应字段、错误码含义、字段长度限制（title≤32 字 / author≤16 字 / digest≤120 字）。
4. **修复**：更新 `wechat_publish.py` 顶部 `API_ENDPOINTS` 元数据与对应调用点（`expect_field` 预期字段）；新错误码补进 `KNOWN_ERRCODES` 并登记到上表；字段长度变化同步 `build_article` 截断逻辑。
5. **回归**：`diagnose` 全绿 → 重跑发布一次 → 成功则把现象+修改点追加到 `references/platform-change-log.md` 变更日志；仍失败才报人工，附快照。

已知错误码（上表已收录）不走进化流程，按对应处理列解决即可。

## 七、注意事项

1. **content 必须是公众号合规 HTML**：先跑 `validate_gzh_html.py` 到 0 ERROR 再发布——违规标签会被微信过滤，发布后样式丢失。
2. **正文外链图片会被官方过滤**：`draft/add` 文档明确"涉及图片 url 必须来源『上传图文消息内的图片获取URL』接口，外部图片 url 将被过滤"。正文含外链图时，发布前先把图片本地化/传素材库；脚本的 `--thumb` 只处理封面。发布后正文图缺失，多半就是这个原因。
3. **发布是异步任务**：`--publish` 返回 `publish_id` 只代表提交成功；脚本会轮询 `freepublish/get` 查状态，未完成时以后台「发表记录」或事件推送 `PUBLISHJOBFINISH` 为准。
4. **发布前在后台核对**：草稿创建成功后，提醒用户到「草稿箱」检查标题/摘要/封面，可继续编辑后再手动发布——这是默认路径；`--publish` 直发需用户显式要求。
5. **凭证变更**：重置 AppSecret 后，删掉本地 token 缓存文件再跑。
6. **平台改版提示**：报未知错误码或「疑似平台改版」时，按第六节自愈流程处理，不要反复重试消耗额度；同型变更先查 platform-change-log.md 复用修法。
7. **排版合规高频返工点**：正文英文直引号 `"` `"` 需转中文全角 `“”`——只替换**文本节点**内的引号（按 `>` `<` 切分，不碰 HTML 属性）；bash 传含中文引号的标题参数时**用单引号包裹**（`--title '标题'`），双引号会被 shell 吃掉引号字符。
8. **2026-08-19 实发经验**：完整踩坑记录见 `references/公众号发布踩坑记录-2026-08-19.md`（40164 VPN 出口 IP / 45110 author 超长 / 48001 未认证号半自动 / PIL 封面兜底 / 直引号转全角 / 品牌植入写法）。
