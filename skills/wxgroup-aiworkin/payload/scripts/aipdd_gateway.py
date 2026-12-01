#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
aipdd_gateway.py — AIPDD 模型网关统一客户端（wxgroup-aiworkin 技能包基础模型层）

零外部依赖（仅 Python 3.8+ 标准库）。网关 BaseURL 固定 https://api.aipdd.work，
Key 解析优先级：环境变量 AIPDD_API_KEY > 包根 config.json（由 configure.py init 写入）。
模型目录一律实时 GET /v1/models 读取，本脚本不写死任何模型名。

端点总表（与 references/aipdd-gateway.md 一致；均经 2026-10-24 实跑验证）：
  模型目录        GET  /v1/models           返回含 aipdd.kind/endpoint/capabilities 元信息
  文本/多模态     POST /v1/chat/completions  纯文本与 image_url（data/https）均可
  图片生成        POST /v1/images/generations 同步，返回 data[0].url
  图生图/图片编辑 POST /v1/images/edits      multipart（实测 ap-image-2.0 可用；ap-qwen-image-edit 当日报 503）
  视频生成        POST /v1/videos            异步任务：/v1/videos/{taskId} → /content
  音频合成(TTS)   POST /v1/audio/speech      必填 audio=参考音频（零样本克隆）；ap-indextts-2 异步：/v1/audio/speech/{task_id}
  语音识别(ASR)   POST /v1/audio/transcriptions multipart file，同步返 {"text":"…"}
  向量模型        POST /v1/embeddings        实测维度 1024
  决策模型        POST /v1/systemone         端点存在；仅接受平台维护决策模型，当前目录内模型均未发布

子命令：
  models                      拉取实时模型目录（JSON）
  text      --model M --prompt P [--system S] [--file F] [--max-tokens N]
  image     --model M --prompt P [--size S] [--out 路径]
  edit      --model M --image 路径 --prompt P [--out 路径]
  video     --model M --prompt P [--image 路径] [--out 路径]
  speech    --model M --text T [--out 路径] [--voice V]
  asr       --model M --file 音频路径 [--language zh]
  embed     --model M --input 文本 [--file F]
  s1        --model M --input 文本 [--context C]

输出约定：响应 JSON 打印到 stdout；二进制产物（图/视频/音频）默认存
config.json gateway.output_dir（默认 outputs/gateway/），打印文件路径。
错误时打印网关返回并退出码 1，不静默降级。
"""

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime

PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(PKG_ROOT, "config.json")
DEFAULT_BASE_URL = "https://api.aipdd.work"
ENV_KEY = "AIPDD_API_KEY"

PATHS = {
    "models": "/v1/models",
    "text": "/v1/chat/completions",
    "image": "/v1/images/generations",
    "edit": "/v1/images/edits",
    "video": "/v1/videos",
    "speech": "/v1/audio/speech",
    "asr": "/v1/audio/transcriptions",
    "embed": "/v1/embeddings",
    "s1": "/v1/systemone",
}
BINARY_HINT = {"image": ".png", "edit": ".png", "video": ".mp4", "speech": ".wav"}
MIME_BY_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp", ".gif": "image/gif",
               ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
               ".ogg": "audio/ogg", ".aac": "audio/aac", ".amr": "audio/amr",
               ".mp4": "video/mp4", ".mov": "video/quicktime"}
ASYNC_MODELS = ("ap-indextts", "ap-ltx", "ap-minimax")  # 实测：任务制（POST 创建→GET 轮询→/content 取产物）


def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def resolve_key():
    env = os.environ.get(ENV_KEY, "").strip()
    if env:
        return env
    cfg = load_config()
    key = (cfg.get("api", {}) or {}).get("api_key", "").strip()
    if key and not key.startswith("在此粘贴"):
        return key
    sys.exit(
        "错误：未配置 AIPDD API Key。获取方式：注册 app.aipdd.work → 全局设置 → API Key 管理 → 生成，然后：\n"
        '  printf \'%s\\n\' "<你的Key>" | python3 scripts/configure.py init\n'
        "或设置环境变量 AIPDD_API_KEY（详见 references/aipdd-gateway.md）"
    )


def cfg_get():
    cfg = load_config()
    base = (cfg.get("api", {}) or {}).get("base_url") or DEFAULT_BASE_URL
    gw = cfg.get("gateway", {}) or {}
    return base.rstrip("/"), int(gw.get("timeout") or 120), gw.get("output_dir") or "outputs/gateway"


def request_json(url, key, payload, timeout):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST")
    return _send(req, timeout, json_mode=True)


def get_json(url, key, timeout):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    return _send(req, timeout, json_mode=True)


def get_raw(url, key, timeout):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    return _send(req, timeout, json_mode=False)


def media_to_ref(path_or_url):
    """本地图片/音频 → data URL；http(s) 原样返回（网关 image_sources 实测支持 data/https）"""
    if path_or_url.startswith(("http://", "https://", "data:")):
        return path_or_url
    if not os.path.exists(path_or_url):
        sys.exit(f"错误：文件不存在：{path_or_url}")
    ext = os.path.splitext(path_or_url)[1].lower()
    mime = MIME_BY_EXT.get(ext) or (mimetypes.guess_type(path_or_url)[0] or "application/octet-stream")
    with open(path_or_url, "rb") as f:
        return f"data:{mime};base64,{base64.b64encode(f.read()).decode()}"


def poll_task(base, key, tpl, model, timeout, interval=5, deadline=1800):
    """异步任务轮询：GET /{task_id} 直到产物就绪，返回 (状态JSON, 产物URL或None)"""
    start = time.time()
    while True:
        try:
            st = get_json(tpl, key, timeout)
        except SystemExit:
            raise
        status = json.dumps(st, ensure_ascii=False).lower()
        for term in ("succeeded", "completed", "success"):
            if term in status:
                return st, _extract_media_url(st)
        if "failed" in status or "error" in status:
            return st, None
        if time.time() - start > deadline:
            print(f"轮询超时（{deadline}s），任务仍未完成；可用 GET {tpl} 稍后手动查询", file=sys.stderr)
            return st, None
        time.sleep(interval)


def _extract_media_url(obj):
    """在任务 JSON 里递归找可下载产物 URL"""
    if isinstance(obj, dict):
        for k in ("url", "video_url", "audio_url", "download_url", "content_url"):
            v = obj.get(k)
            if isinstance(v, str) and v.startswith("http"):
                return v
        for v in obj.values():
            r = _extract_media_url(v)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _extract_media_url(v)
            if r:
                return r
    return None


def _send(req, timeout, json_mode):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:2000]
        sys.exit(f"网关返回 HTTP {e.code}：{detail}\n（排查顺序：Key 有效性 → 模型名是否在 /v1/models 目录内 → 端点参数；详见 references/aipdd-gateway.md 排查表）")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"请求失败：{e}")
    if json_mode:
        try:
            return json.loads(body.decode("utf-8"))
        except json.JSONDecodeError:
            sys.exit(f"响应不是 JSON：{body[:500]!r}")
    return body


def multipart(url, key, fields, file_field, file_path, timeout):
    """构造 multipart/form-data 请求（上传本地文件，标准库实现）"""
    boundary = "----aipddgw" + uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        if value is None:
            continue
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode("utf-8"))
    fname = os.path.basename(file_path)
    ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
    with open(file_path, "rb") as f:
        fdata = f.read()
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{file_field}\"; filename=\"{fname}\"\r\n"
        f"Content-Type: {ctype}\r\n\r\n".encode("utf-8") + fdata + f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"网关返回 HTTP {e.code}：{e.read().decode('utf-8', 'replace')[:2000]}")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"请求失败：{e}")


def save_binary(data, out_dir, name, ext):
    os.makedirs(out_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(out_dir, f"{name}_{ts}{ext}")
    with open(path, "wb") as f:
        f.write(data)
    return path


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _maybe_download(resp, args, base, key, timeout, out_dir, kind):
    """同步响应里若有 data[0].url / b64_json 且指定了 --out，下载保存（实测：图片返回 url）"""
    if not args.out or not isinstance(resp, dict):
        return
    item = None
    for holder in ("data", "images", "videos", "results", "output"):
        v = resp.get(holder)
        if isinstance(v, list) and v and isinstance(v[0], dict):
            item = v[0]
            break
    if not item:
        return
    ext = BINARY_HINT.get(kind, ".bin")
    if item.get("b64_json"):
        data = base64.b64decode(item["b64_json"])
    elif item.get("url"):
        data = _send(urllib.request.Request(item["url"]), timeout, json_mode=False)
    else:
        return
    path = args.out if os.path.splitext(args.out)[1] else save_binary(
        data, os.path.dirname(args.out) or out_dir,
        os.path.splitext(os.path.basename(args.out))[0], ext)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    print(f"已保存：{path}")


def pick_model(args, caller):
    if not args.model:
        sys.exit(f"错误：{caller} 需要 --model 参数。模型名必须实时取自 GET /v1/models 返回目录"
                 "（python3 scripts/aipdd_gateway.py models），本技能包不写死任何模型名。")
    return args.model


def main():
    p = argparse.ArgumentParser(description="AIPDD 模型网关统一客户端（零依赖）")
    p.add_argument("cmd", choices=sorted(PATHS.keys()))
    p.add_argument("--model", help="模型名（实时取自 /v1/models，不写死）")
    p.add_argument("--prompt", help="提示词（text/image/edit/video）")
    p.add_argument("--text", help="待合成文本（speech）")
    p.add_argument("--input", help="输入文本（embed/s1，多条可重复传入 --input 指向文件行）")
    p.add_argument("--context", help="决策上下文（s1，可选）")
    p.add_argument("--system", help="系统提示（text，可选）")
    p.add_argument("--file", help="输入文件：text 的长文本素材 / asr 的音频路径或URL")
    p.add_argument("--image", help="图片路径或URL（text 多模态理解 / edit / video 图生视频）")
    p.add_argument("--audio", help="参考音频路径或URL（speech 音色克隆，IndexTTS 零样本必需）")
    p.add_argument("--out", help="二进制产物输出路径（image/edit/video/speech）")
    p.add_argument("--size", help="图片尺寸（需在模型 capabilities.supportedSizes 内，如 1024x1024 / 1536x1024）")
    p.add_argument("--voice", help="音色（speech，可选）")
    p.add_argument("--response-format", dest="response_format", help="音频格式（speech，如 mp3/wav，可选）")
    p.add_argument("--language", help="转写语言 hint（asr：auto/zh/en/ja/ko/yue）")
    p.add_argument("--max-tokens", type=int, default=4096, help="text 最大生成长度")
    p.add_argument("--temperature", type=float, help="text 采样温度（可选）")
    p.add_argument("--elapsed", help="视频时长秒数（video，可选，模型限 1-20s）")
    p.add_argument("--poll", action="store_true", help="对异步任务（video/speech）轮询直到产物就绪并下载")
    p.add_argument("--poll-timeout", type=int, default=1800, help="异步轮询最长等待秒数（默认 1800）")
    p.add_argument("--json", dest="raw_json", action="store_true", help="直接打印原始网关响应")
    args = p.parse_args()

    base, timeout, out_dir = cfg_get()
    key = resolve_key()
    url = base + PATHS[args.cmd]

    if args.cmd == "models":
        emit(get_json(url, key, timeout))
        return

    if args.cmd == "text":
        model = pick_model(args, "text")
        prompt = args.prompt
        if not prompt and args.file:
            with open(args.file, "r", encoding="utf-8") as f:
                prompt = f.read()
        if not prompt:
            sys.exit("错误：text 需要 --prompt 或 --file 提供内容")
        messages = []
        if args.system:
            messages.append({"role": "system", "content": args.system})
        if args.image:
            # 多模态理解（实测 ap-qwen3.8-max 支持 image data/https 输入；其它纯文本模型会拒绝）
            messages.append({"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": media_to_ref(args.image)}}]})
        else:
            messages.append({"role": "user", "content": prompt})
        payload = {"model": model, "messages": messages, "max_tokens": args.max_tokens}
        if args.temperature is not None:
            payload["temperature"] = args.temperature
        emit(request_json(url, key, payload, timeout))
        return

    if args.cmd == "image":
        model = pick_model(args, "image")
        if not args.prompt:
            sys.exit("错误：image 需要 --prompt")
        payload = {"model": model, "prompt": args.prompt}
        if args.size:
            payload["size"] = args.size
        resp = request_json(url, key, payload, timeout)
        emit(resp)
        _maybe_download(resp, args, base, key, timeout, out_dir, "image")
        return

    if args.cmd == "video":
        model = pick_model(args, "video")
        if not args.prompt:
            sys.exit("错误：video 需要 --prompt")
        payload = {"model": model, "prompt": args.prompt}
        if args.image:
            payload["image"] = media_to_ref(args.image)
        if args.elapsed:
            payload["duration"] = args.elapsed
        resp = request_json(url, key, payload, timeout)
        emit(resp)
        # 实测：视频为异步任务制（/v1/videos/{taskId} → /v1/videos/{taskId}/content）
        tid = resp.get("id") or resp.get("task_id") or resp.get("taskId")
        if tid:
            tpl = f"{base}/v1/videos/{tid}"
            print(f"任务已创建：GET {tpl} 查询进度；产物 GET {tpl}/content", file=sys.stderr)
            if args.poll:
                st, media = poll_task(base, key, tpl, model, timeout, deadline=args.poll_timeout)
                emit(st)
                data = _send(urllib.request.Request(media), args.poll_timeout, json_mode=False) if media \
                    else get_raw(f"{tpl}/content", key, args.poll_timeout)
                path = args.out or os.path.join(out_dir, "video.mp4")
                os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
                with open(path, "wb") as f:
                    f.write(data)
                print(f"已保存：{path}")
        elif args.out:
            _maybe_download(resp, args, base, key, timeout, out_dir, "video")
        return

    if args.cmd == "edit":
        model = pick_model(args, "edit")
        if not args.image:
            sys.exit("错误：edit 需要 --image（本地图片路径；URL 形式网关未实测，建议先下载到本地）")
        if not os.path.exists(args.image):
            sys.exit(f"错误：图片不存在：{args.image}")
        fields = {"model": model}
        if args.prompt:
            fields["prompt"] = args.prompt
        if args.size:
            fields["size"] = args.size
        body = multipart(url, key, fields, "image", args.image, timeout)
        try:
            resp = json.loads(body.decode("utf-8"))
        except json.JSONDecodeError:
            resp = None
        if resp is None:
            path = args.out or save_binary(body, out_dir, "edited", BINARY_HINT["edit"])
            os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
            with open(path, "wb") as f:
                f.write(body)
            print(f"已保存：{path}")
            return
        emit(resp)
        _maybe_download(resp, args, base, key, timeout, out_dir, "edit")
        return

    if args.cmd == "speech":
        model = pick_model(args, "speech")
        text = args.text or args.prompt
        if not text:
            sys.exit("错误：speech 需要 --text 提供待合成文本")
        if not args.audio:
            sys.exit("错误：speech 需要 --audio 参考音频（路径或URL）。IndexTTS 为零样本音色克隆模型，"
                     "实测必填；产物为音色克隆语音，群聊场景仅作旁白/摘要播报，不用于伪造他人音色。")
        # 实测协议：input=待合成文本（顶层），audio=参考音频字符串（URL/data 均可，空串被拒）
        payload = {"model": model, "input": text, "audio": media_to_ref(args.audio)}
        if args.voice:
            payload["voice"] = args.voice
        if args.response_format:
            payload["format"] = args.response_format
        resp = request_json(url, key, payload, timeout)
        emit(resp)
        tid = resp.get("id") or resp.get("task_id") or resp.get("taskId")
        if tid:  # 实测 ap-indextts-2 为异步：GET /v1/audio/speech/{task_id}
            tpl = f"{base}/v1/audio/speech/{tid}"
            print(f"任务已创建：GET {tpl}", file=sys.stderr)
            if args.poll:
                st, media = poll_task(base, key, tpl, model, timeout, deadline=args.poll_timeout)
                emit(st)
                data = _send(urllib.request.Request(media), args.poll_timeout, json_mode=False) if media else None
                if not data:
                    sys.exit("任务结束但未找到音频 URL，请手动查询：" + tpl)
                path = args.out or os.path.join(out_dir, "speech.wav")
                os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
                with open(path, "wb") as f:
                    f.write(data)
                print(f"已保存：{path}")
        else:
            _maybe_download(resp, args, base, key, timeout, out_dir, "speech")
        return

    if args.cmd == "asr":
        model = pick_model(args, "asr")
        if not args.file:
            sys.exit("错误：asr 需要 --file（本地音频路径或公网 URL；URL 会先下载到临时文件再 multipart 上传）")
        local = args.file
        if args.file.startswith(("http://", "https://")):
            import tempfile
            data = _send(urllib.request.Request(args.file), timeout, json_mode=False)
            fd, local = tempfile.mkstemp(suffix=os.path.splitext(args.file.split("?")[0])[-1] or ".audio")
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        elif not os.path.exists(args.file):
            sys.exit(f"错误：音频不存在：{args.file}")
        fields = {"model": model}
        if args.language:
            fields["language"] = args.language
        if args.response_format:
            fields["response_format"] = args.response_format
        body = multipart(url, key, fields, "file", local, timeout)
        emit(json.loads(body.decode("utf-8")))
        return

    if args.cmd == "embed":
        model = pick_model(args, "embed")
        if not args.input:
            sys.exit("错误：embed 需要 --input 文本")
        emit(request_json(url, key, {"model": model, "input": args.input}, timeout))
        return

    if args.cmd == "s1":
        model = pick_model(args, "s1")
        if not args.input:
            sys.exit("错误：s1 需要 --input 文本（决策输入，如群聊结论/待办）")
        payload = {"model": model, "input": args.input}
        if args.context:
            payload["context"] = args.context
        emit(request_json(url, key, payload, timeout))
        return


if __name__ == "__main__":
    main()
