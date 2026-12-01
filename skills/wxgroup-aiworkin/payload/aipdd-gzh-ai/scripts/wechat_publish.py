#!/usr/bin/env python3
"""微信公众号自动化发布：排版产物 HTML → 草稿箱（可选直接发布）。

官方 API 全流程：access_token（带本地缓存，规避每日 2000 次限额）
→ 封面永久素材（可选 --thumb）→ draft/add 创建草稿
→ freepublish/submit 直接发布（可选 --publish）。
纯标准库（urllib），零第三方依赖，风格与同目录脚本一致。

用法:
    wechat_publish.py <article.html> [--config PATH] [--title TEXT]
                      [--author TEXT] [--digest TEXT] --thumb IMG
                      [--publish] [--dry-run]
    wechat_publish.py diagnose [--config PATH]   # 自动进化取证：探测平台接口
    wechat_publish.py save-credentials --appid APPID --secret SECRET
                      # 保存凭证到 ~/.wechat_publish.json（下次自动复用）

凭证（按优先级）：--config 指定文件 > 当前目录 config.json
      > ~/.wechat_publish.json > 环境变量 WECHAT_APPID / WECHAT_SECRET。
      凭证仅存本地，绝不写入仓库；本脚本任何输出都不打印 secret。

注意: 图文草稿封面（--thumb）必填——官方要求 thumb_media_id 为永久素材，
      脚本会把本地封面图自动上传为永久素材。

平台改版自愈: 未知错误码 / 响应缺字段 / 接口异常时，本脚本自动把错误快照
      落盘到 logs/，并提示按 references/platform-change-log.md 的自愈协议
      处理（比对官方文档 → 改 API_ENDPOINTS 与调用点 → 回归重跑）。

退出码: 0 = 成功; 1 = 参数/凭证问题; 2 = 微信接口调用失败。
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

API_BASE = "https://api.weixin.qq.com"

# 平台依赖接口元数据（自动进化诊断用）：发布流程涉及的全部官方接口。
# 平台改版时先在此登记/更新接口，再改下方对应调用点；diagnose 命令据此输出对照清单。
API_ENDPOINTS = [
    ("cgi-bin/token", "GET", "获取 access_token（本地缓存 2 小时）", "凭证链路"),
    ("cgi-bin/getcallbackip", "GET", "验证 token 有效性与 IP 白名单（只读）", "只读探测"),
    ("material/add_material", "POST", "上传封面为永久素材（--thumb 必填）", "发布主链路"),
    ("material/get_materialcount", "GET", "查询素材总数（只读）", "只读探测"),
    ("draft/add", "POST", "创建图文草稿（articles[0] 全字段）", "发布主链路"),
    ("draft/count", "GET", "查询草稿总数（只读）", "只读探测"),
    ("freepublish/submit", "POST", "提交发布（仅认证号，异步任务）", "发布主链路"),
    ("freepublish/get", "POST", "查询发布状态（轮询 publish_status）", "发布主链路"),
]

# 已知错误码（references/publish-guide.md 错误排查表收录的）——之外的视为疑似平台改版
KNOWN_ERRCODES = {-1, 40001, 40013, 40125, 40164, 41001, 45009, 48001,
                  53010, 53503, 53504, 53505}

TOKEN_CACHE = os.path.expanduser("~/.wechat_publish_token.json")
DEFAULT_CONFIG = os.path.expanduser("~/.wechat_publish.json")
PROJECT_CONFIG = os.path.join(os.getcwd(), "config.json")  # 工作目录下的项目级凭证
# token 提前 5 分钟视为过期，避免边界处用上刚过期的 token
TOKEN_MARGIN = 300


class ApiError(Exception):
    """微信接口返回 errcode != 0。"""

    def __init__(self, code, msg, api):
        super().__init__(f"[{api}] errcode={code} {msg}")
        self.code = code
        self.msg = msg
        self.api = api


class PlatformChangedError(Exception):
    """响应结构与脚本预期不符（缺字段/结构变化）——疑似微信平台改版。

    与 ApiError 分开捕获：这类错误不重试，走自动进化自愈协议
    （见 references/platform-change-log.md）。
    """


class TextExtractor(HTMLParser):
    """剥 HTML 标签取纯文本（标题 / 摘要用）。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        text = data.strip()
        if text:
            self.parts.append(text)

    def text(self):
        return "".join(self.parts)


def strip_html(html):
    p = TextExtractor()
    p.feed(html)
    return p.text()


def extract_first_h1(html):
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
    if not m:
        return None
    return strip_html(m.group(1)).strip() or None


def infer_title_from_filename(path):
    """产物名形如 {原文件名}_排版_{主题中文名}({标识}).html → 取 _排版_ 之前部分。"""
    name = os.path.splitext(os.path.basename(path))[0]
    base = re.split(r"_排版_", name, maxsplit=1)[0]
    return base.strip() or None


def save_credentials(appid, secret):
    """把用户提供的 AppID/Secret 持久化到 ~/.wechat_publish.json（权限 600）。

    首次提供凭证时调用一次，之后 load_credentials 自动命中，无需用户重复提供。
    secret 绝不打印；以 0o600 权限写文件，防止其他用户可读。
    """
    directory = os.path.dirname(DEFAULT_CONFIG) or "."
    os.makedirs(directory, exist_ok=True)
    fd = os.open(DEFAULT_CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"appid": appid, "secret": secret}, f, ensure_ascii=False, indent=2)
    os.chmod(DEFAULT_CONFIG, 0o600)


def load_credentials(config_path, dry_run=False):
    """凭证读取优先级：--config > 当前目录 config.json > ~/.wechat_publish.json > 环境变量。"""
    candidates = [config_path] if config_path else [PROJECT_CONFIG, DEFAULT_CONFIG]
    for path in candidates:
        if not path or not os.path.isfile(path):
            continue
        try:
            data = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"✗ 凭证文件解析失败 {path}: {e}")
            sys.exit(1)
        appid, secret = data.get("appid", ""), data.get("secret", "")
        if appid and secret:
            return appid, secret, path
    appid = os.environ.get("WECHAT_APPID", "")
    secret = os.environ.get("WECHAT_SECRET", "")
    if appid and secret:
        return appid, secret, "环境变量"
    if dry_run:
        print("  ⚠ 未找到凭证（dry-run 用占位符，不发真实请求）。")
        return "APPID_PLACEHOLDER", "SECRET_PLACEHOLDER", "占位符"
    print("✗ 未找到凭证。按优先级检查：")
    print(f"  1. --config 指定文件")
    print(f"  2. 当前目录 config.json（可复制 config.example.json 改名填写）")
    print(f"  3. {DEFAULT_CONFIG}（用户提供凭证后可用 save-credentials 自动保存）")
    print("  4. 环境变量 WECHAT_APPID / WECHAT_SECRET")
    print("  详见 references/publish-guide.md。")
    sys.exit(1)


def api_get(path, params=None, dry_run=False):
    url = API_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    if dry_run:
        print(f"  [dry-run] GET {url}")
        return None
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except (ValueError, OSError):
            raise ApiError(e.code, f"HTTP {e.code}", path)


def api_post(path, params, body, dry_run=False):
    if dry_run:
        display_params = {k: ("<token>" if v is None else v) for k, v in params.items()}
        url = urllib.parse.unquote(API_BASE + path + "?" + urllib.parse.urlencode(display_params))
        preview = json.dumps(body, ensure_ascii=False)
        print(f"  [dry-run] POST {url}")
        print(f"  [dry-run] body: {preview[:200]}{'…' if len(preview) > 200 else ''}")
        return None
    url = API_BASE + path + "?" + urllib.parse.urlencode(params)
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except (ValueError, OSError):
            raise ApiError(e.code, f"HTTP {e.code}", path)


def check_result(data, api_name):
    if data is None:
        return None  # dry-run
    if data.get("errcode"):
        raise ApiError(data["errcode"], data.get("errmsg", ""), api_name)
    return data


def expect_field(data, field, api_name):
    """防御式取响应字段：缺失即判定响应结构变化（疑似平台改版），抛专项异常。"""
    if data is None:
        return None  # dry-run
    if field not in data:
        raise PlatformChangedError(
            f"[{api_name}] 响应缺少预期字段 '{field}'（实际键: {sorted(data)}）")
    return data[field]


def save_failure_snapshot(api, request_summary, response_summary, note=""):
    """发布失败取证：错误快照落盘 logs/，供自动进化比对。绝不写入 secret。"""
    try:
        os.makedirs("logs", exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        path = os.path.join("logs", f"wechat_publish_fail_{ts}.json")
        payload = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "api": api,
            "request_summary": request_summary,
            "response_summary": response_summary,
            "note": note or "疑似平台改版，按 references/platform-change-log.md 自愈协议处理",
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return path
    except OSError as e:
        print(f"  ⚠ 取证快照写入失败: {e}")
        return None


def diagnose(appid, secret):
    """自动进化取证：逐个探测只读接口，输出可用性报告与脚本预期对照。

    返回退出码：0 全部正常；1 凭证问题；2 有接口探测失败（疑似平台改版）。
    """
    print("🔍 微信公众平台接口诊断（自动进化取证）")
    print("  脚本依赖接口（API_ENDPOINTS）：")
    for path, method, desc, role in API_ENDPOINTS:
        print(f"    {method:5s} {path}  — {desc}（{role}）")
    print("  逐个探测只读接口…")
    try:
        token = get_access_token(appid, secret)
    except ApiError as e:
        print(f"✗ 凭证链路失败: {e}")
        return 1
    if token is None:
        print("✗ 无法获取 access_token，先排查凭证与网络再诊断。")
        return 1

    probes = [
        ("cgi-bin/getcallbackip", ["ip_list"], "IP 白名单与 token 有效性"),
        ("material/get_materialcount", ["image_count", "news_count"], "素材接口可用性"),
        ("draft/count", ["total_count"], "草稿接口可用性"),
    ]
    failed = 0
    for path, expect_keys, role in probes:
        try:
            data = check_result(api_get(path, {"access_token": token}), path)
        except ApiError as e:
            failed += 1
            if e.code in KNOWN_ERRCODES:
                print(f"  ✗ {path}: {e}（已知错误，按错误排查表处理）")
            else:
                snap = save_failure_snapshot(path, "GET", str(e), "诊断探测失败")
                print(f"  ✗ {path}: {e}（未知错误码，疑似平台改版，取证: {snap}）")
            continue
        missing = [k for k in expect_keys if k not in data]
        if missing:
            failed += 1
            snap = save_failure_snapshot(
                path, "GET", f"响应缺字段 {missing}，实际键 {sorted(data)}",
                "响应结构变化，疑似平台改版")
            print(f"  ✗ {path}: 响应缺少预期字段 {missing}（实际键: {sorted(data)}），"
                  f"疑似平台改版，取证: {snap}")
            continue
        print(f"  ✓ {path}: 正常（{role}；"
              + "，".join(f"{k}={data[k]}" for k in expect_keys) + "）")

    if failed:
        print("\n✗ 有接口探测失败。若属未知错误码/响应结构变化（疑似平台改版）：")
        print("  1. WebFetch 官方文档比对接口路径/参数/字段（见 publish-guide.md 接口依据）")
        print("  2. 更新本脚本 API_ENDPOINTS 与对应调用点（含 expect_field 预期字段）")
        print("  3. 重跑 diagnose 确认全绿，再重跑发布一次")
        print("  4. 把现象+修改点追加到 references/platform-change-log.md")
        return 2
    print("\n✅ 全部只读接口正常，脚本预期与平台一致。")
    return 0


def get_access_token(appid, secret, dry_run=False):
    """带本地缓存的 access_token：2 小时内复用，提前 5 分钟视为过期。"""
    now = time.time()
    if os.path.isfile(TOKEN_CACHE):
        try:
            cached = json.load(open(TOKEN_CACHE, encoding="utf-8"))
            if cached.get("appid") == appid and cached.get("expire_at", 0) > now + TOKEN_MARGIN:
                print(f"✓ access_token 命中缓存（{int(cached['expire_at'] - now)} 秒内有效）")
                return cached["token"]
        except (OSError, ValueError):
            pass  # 缓存损坏则重新获取
    print("  → 获取 access_token…")
    data = check_result(api_get("/cgi-bin/token", {
        "grant_type": "client_credential",
        "appid": appid,
        "secret": secret,
    }, dry_run), "cgi-bin/token")
    if dry_run or data is None:
        return None
    token = data["access_token"]
    expire_at = now + data.get("expires_in", 7200)
    try:
        json.dump({"appid": appid, "token": token, "expire_at": expire_at},
                  open(TOKEN_CACHE, "w", encoding="utf-8"))
    except OSError as e:
        print(f"  ⚠ token 缓存写入失败（不影响本次发布）: {e}")
    print(f"✓ access_token 已获取并缓存到 {TOKEN_CACHE}")
    return token


def upload_thumb(token, img_path, dry_run=False):
    """material/add_material 上传封面为永久图片素材，返回 thumb_media_id。"""
    if not os.path.isfile(img_path):
        print(f"✗ 封面图不存在: {img_path}")
        sys.exit(1)
    print(f"  → 上传封面图 {os.path.basename(img_path)}…")
    if dry_run:
        print(f"  [dry-run] POST {API_BASE}/cgi-bin/material/add_material")
        print(f"  [dry-run] （multipart 上传 {img_path}）")
        return "<thumb_media_id>"
    url = API_BASE + "/cgi-bin/material/add_material?access_token=" + token + "&type=image"
    boundary = "----wechatPublishBoundary" + str(int(time.time() * 1000))
    with open(img_path, "rb") as f:
        file_bytes = f.read()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="media"; filename="{os.path.basename(img_path)}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode("utf-8"))
        except (ValueError, OSError):
            raise ApiError(e.code, f"HTTP {e.code}", "material/add_material")
    check_result(data, "material/add_material")
    media_id = expect_field(data, "media_id", "material/add_material")
    print(f"✓ 封面图已上传，thumb_media_id={media_id}")
    return media_id


def build_article(args, content, thumb_media_id):
    """组装 draft/add 的 articles[0] 字段（thumb_media_id 图文草稿必填，官方要求永久素材）。"""
    title = args.title or extract_first_h1(content) or infer_title_from_filename(args.html) \
        or os.path.splitext(os.path.basename(args.html))[0]
    digest = args.digest or strip_html(content)[:120]
    article = {
        "title": title,
        "author": args.author or "",
        "digest": digest,
        "content": content,
        "content_source_url": "",
        "thumb_media_id": thumb_media_id,
        "need_open_comment": 1,
        "only_fans_can_comment": 0,
    }
    return article, title


def main():
    # 保存凭证子命令：用户首次提供 AppID/Secret 时调用一次，之后自动复用
    if len(sys.argv) > 1 and sys.argv[1] == "save-credentials":
        ap = argparse.ArgumentParser(
            description="保存公众号凭证到 ~/.wechat_publish.json（下次发布自动复用，无需重复提供）")
        ap.add_argument("--appid", required=True, help="公众号 AppID")
        ap.add_argument("--secret", required=True, help="公众号 AppSecret（仅写入本地文件，不打印）")
        args = ap.parse_args(sys.argv[2:])
        save_credentials(args.appid, args.secret)
        print(f"✓ 凭证已保存到 {DEFAULT_CONFIG}（权限 600，仅本机可读），下次发布自动复用。")
        print("  提示：若发布报 40164（IP 不在白名单），到后台「设置与开发-基本配置」添加出口 IP。")
        sys.exit(0)

    # 自动进化诊断子命令：python wechat_publish.py diagnose [--config PATH]
    if len(sys.argv) > 1 and sys.argv[1] == "diagnose":
        ap = argparse.ArgumentParser(description="微信接口诊断（自动进化取证）")
        ap.add_argument("--config", help="凭证配置文件路径")
        args = ap.parse_args(sys.argv[2:])
        appid, secret, source = load_credentials(args.config, dry_run=False)
        print(f"✓ 凭证来源: {source}")
        sys.exit(diagnose(appid, secret))

    parser = argparse.ArgumentParser(
        description="微信公众号自动化发布：排版产物 HTML → 草稿箱（可选直接发布）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="凭证: ~/.wechat_publish.json 或环境变量 WECHAT_APPID/WECHAT_SECRET\n"
               "详见 references/publish-guide.md",
    )
    parser.add_argument("html", help="排版产物 HTML（发布前先跑 validate_gzh_html.py 到 0 ERROR）")
    parser.add_argument("--config", help="凭证配置文件路径")
    parser.add_argument("--title", help="文章标题（缺省从 HTML 或文件名推断）")
    parser.add_argument("--author", help="作者名（缺省留空）")
    parser.add_argument("--digest", help="摘要（缺省取正文前 120 字）")
    parser.add_argument("--thumb", help="封面图路径，自动上传为永久素材（图文草稿封面必填）")
    parser.add_argument("--publish", action="store_true", help="创建草稿后直接发布（订阅号每日 1 次，慎用）")
    parser.add_argument("--dry-run", action="store_true", help="只打印将调用的接口与请求体，不发真实请求")
    args = parser.parse_args()

    if not os.path.isfile(args.html):
        print(f"✗ 找不到 HTML 文件: {args.html}")
        sys.exit(1)

    if not args.thumb and not args.dry_run:
        print("✗ 图文草稿封面（--thumb）必填：官方要求 thumb_media_id 为永久素材。")
        print("  请用 --thumb 指定本地封面图路径，脚本会自动上传为永久素材。")
        print("  （dry-run 可先不带封面预览全部接口）")
        sys.exit(1)

    appid, secret, source = load_credentials(args.config, args.dry_run)
    print(f"✓ 凭证来源: {source}")

    token = get_access_token(appid, secret, args.dry_run)

    # 封面图 → thumb_media_id（图文草稿封面必填，随后写入 article 字段）
    thumb_media_id = upload_thumb(token, args.thumb, args.dry_run) if args.thumb else ""

    content = open(args.html, encoding="utf-8").read().strip()
    article, title = build_article(args, content, thumb_media_id)
    print(f"✓ 标题: {title}")
    print(f"✓ 摘要: {article['digest'][:40]}{'…' if len(article['digest']) > 40 else ''}")

    # 创建草稿
    print("  → 创建草稿（draft/add）…")
    data = check_result(api_post("/cgi-bin/draft/add", {"access_token": token},
                                 {"articles": [article]}, args.dry_run), "draft/add")
    if args.dry_run:
        print("  [dry-run] 以上为全部将执行的接口与请求体，未发送任何真实请求。")
        sys.exit(0)
    media_id = expect_field(data, "media_id", "draft/add")
    print(f"✓ 草稿已创建，media_id={media_id}")

    # 可选直接发布
    if args.publish:
        print("  → 提交发布（freepublish/submit）…")
        data = check_result(api_post("/cgi-bin/freepublish/submit", {"access_token": token},
                                     {"media_id": media_id}, args.dry_run), "freepublish/submit")
        publish_id = expect_field(data, "publish_id", "freepublish/submit")
        print(f"✓ 已提交发布，publish_id={publish_id}")
        print("  注意：提交成功≠发布完成，原创声明/平台审核仍可能失败。查询发布状态…")
        # 轮询 freepublish/get 查询状态：0 成功 / 1 发布中 / 2 原创失败 / 3 常规失败 / 4 审核不通过 / 5 删除 / 6 封禁
        for attempt in range(1, 4):
            time.sleep(5)
            data = check_result(api_post("/cgi-bin/freepublish/get", {"access_token": token},
                                         {"publish_id": publish_id}, args.dry_run), "freepublish/get")
            status = expect_field(data, "publish_status", "freepublish/get")
            if status == 0:
                items = data.get("article_detail", {}).get("item", [])
                print(f"✓ 发布成功（第 {attempt} 次查询，publish_status=0）")
                for item in items:
                    if item.get("article_url"):
                        print(f"  文章链接: {item['article_url']}")
                break
            if status == 1:
                print(f"  发布中（第 {attempt} 次查询）…")
                continue
            fail_map = {2: "原创声明失败", 3: "常规失败", 4: "平台审核不通过",
                        5: "成功后用户删除所有文章", 6: "成功后系统封禁所有文章"}
            print(f"✗ 发布任务结束但未成功：{fail_map.get(status, f'未知状态 {status}')}")
            if data.get("fail_idx"):
                print(f"  失败文章编号: {data['fail_idx']}")
            break
        else:
            print("  发布仍在进行：请到公众号后台「发表记录」查看，或等事件推送 PUBLISHJOBFINISH 确认结果。")
    else:
        print("  草稿已进草稿箱：公众号后台 → 草稿箱 → 核对标题/摘要/封面后可编辑并手动发布。")
        print("  如需直接发布，加 --publish 参数重跑（订阅号每日群发 1 次，请确认）。")


if __name__ == "__main__":
    try:
        main()
    except PlatformChangedError as e:
        print(f"✗ 疑似平台改版（响应结构变化）: {e}")
        snap = save_failure_snapshot("响应结构", "字段取值", str(e),
                                     "响应结构变化，疑似平台改版")
        print(f"  取证快照: {snap}")
        print("  → 按 references/platform-change-log.md 自愈协议：")
        print("    1. WebFetch 官方文档比对（见 publish-guide.md 接口依据）")
        print("    2. 更新本脚本 API_ENDPOINTS 与调用点预期字段")
        print("    3. 重跑 diagnose 确认全绿，再重跑发布一次")
        print("    4. 把现象+修改点追加到 references/platform-change-log.md")
        sys.exit(2)
    except ApiError as e:
        print(f"✗ 微信接口调用失败: {e}")
        if e.code in KNOWN_ERRCODES:
            print("  已知错误：按 references/publish-guide.md 错误排查表处理")
            print("  （常见：40164 IP 白名单、40001 token 失效）。")
        else:
            snap = save_failure_snapshot(e.api, f"errcode={e.code}", e.msg,
                                         "未知错误码，疑似平台改版")
            print(f"  未知错误码，已取证: {snap}")
            print("  → 按 references/platform-change-log.md 自愈协议：")
            print("    WebFetch 官方文档比对 → 更新 API_ENDPOINTS/错误排查表 →")
            print("    重跑 diagnose 与发布回归 → 追加变更日志。")
        sys.exit(2)
    except Exception as e:  # 网络等未知错误
        print(f"✗ 执行失败: {e}")
        sys.exit(2)
