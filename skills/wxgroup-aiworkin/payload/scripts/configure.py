#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
configure.py — AIPDD 模型网关配置工具（wxgroup-aiworkin 技能包）

子命令：
  init    从标准输入静默读取 API Key，写入包根 config.json（0600 权限，不回显明文）
          用法：printf '%s\\n' "<Key>" | python3 scripts/configure.py init
                python3 scripts/configure.py init --from-file <临时文件>（读完即删）
  status  查看当前 Key 来源与掩码（永不打印明文）
  check   端到端自检：Key 就绪 + 网关 /v1/models 连通 + 模型目录概览
  catalog 拉取实时模型目录，按能力（kind）分组输出端点/输入模态/关键参数，供选模用

安全约定（与 references/aipdd-gateway.md 一致）：
  Key 不进命令行参数、不回显明文、config.json 权限 0600 且已被 .gitignore 排除；
  分发包只带 config.example.json 模板。
"""

import argparse
import json
import os
import stat
import sys
import urllib.request

PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(PKG_ROOT, "config.json")
DEFAULT_BASE_URL = "https://api.aipdd.work"
ENV_KEY = "AIPDD_API_KEY"


def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.chmod(CONFIG_PATH, stat.S_IRUSR | stat.S_IWUSR)  # 0600


def mask(key):
    if not key:
        return "(未配置)"
    if len(key) <= 10:
        return key[:2] + "***"
    return key[:6] + "***" + key[-4:] + f" (len={len(key)})"


def extract_key(text):
    """从任意输入文本中提取形似 Key 的 token（容错混入的引导语/换行）"""
    data = (text or "").strip()
    tokens = [t for t in data.replace(",", " ").replace(";", " ").split() if t]
    for t in reversed(tokens):
        if t.startswith("sk-") or (len(t) >= 20 and " " not in t):
            return t
    raise SystemExit("错误：输入中未识别到 API Key（应形如 sk-...）")


def cmd_init(args):
    if args.from_file:
        with open(args.from_file, "r", encoding="utf-8") as f:
            text = f.read()
        os.remove(args.from_file)  # 临时文件读完即删，不留残余
    else:
        if sys.stdin.isatty():
            raise SystemExit("错误：请用管道静默传入 Key（Key 不放命令行参数）：\n"
                             "  printf '%s\\n' \"<你的Key>\" | python3 scripts/configure.py init")
        text = sys.stdin.read()
        if not text.strip():
            raise SystemExit("错误：标准输入为空，Key 应通过管道传入（禁止放命令行参数）")
    key = extract_key(text)
    cfg = load_config()
    api = cfg.setdefault("api", {})
    api.setdefault("base_url", DEFAULT_BASE_URL)
    api["api_key"] = key
    cfg.setdefault("gateway", {"timeout": 120, "output_dir": "outputs/gateway"})
    save_config(cfg)
    print(f"已保存到 {CONFIG_PATH}（权限 0600，已加入 .gitignore，不会进版本库/分发包）")
    print(f"当前 Key：{mask(key)} —— 下次使用网关能力将自动复用，无需再配置")


def resolve_key():
    """Key 解析优先级：环境变量 AIPDD_API_KEY > 包根 config.json"""
    env = os.environ.get(ENV_KEY, "").strip()
    if env:
        return env, "环境变量 AIPDD_API_KEY"
    cfg = load_config()
    key = (cfg.get("api", {}) or {}).get("api_key", "").strip()
    if key and not key.startswith("在此粘贴"):
        return key, f"包根 config.json（{mask(key)}）"
    return "", ""


def cmd_status(_args):
    key, src = resolve_key()
    cfg = load_config()
    base = (cfg.get("api", {}) or {}).get("base_url") or DEFAULT_BASE_URL
    if key:
        print(f"Key 已配置：{mask(key)}")
        print(f"来源：{src}")
    else:
        print("Key 未配置。获取方式：注册 app.aipdd.work → 全局设置 → API Key 管理 → 生成，然后：")
        print("  printf '%s\\n' \"<你的Key>\" | python3 scripts/configure.py init")
    print(f"BaseURL：{base}")
    if os.path.exists(CONFIG_PATH):
        mode = stat.S_IMODE(os.stat(CONFIG_PATH).st_mode)
        print(f"config.json 权限：{oct(mode)}（应为 0o600）" + ("，符合" if mode == 0o600 else "，建议重跑 init 修正"))


def _fetch_models():
    key, src = resolve_key()
    if not key:
        raise SystemExit("Key 未配置，先运行 init（见 references/aipdd-gateway.md 首次配置指引）")
    cfg = load_config()
    base = (cfg.get("api", {}) or {}).get("base_url") or DEFAULT_BASE_URL
    req = urllib.request.Request(f"{base}/v1/models",
                                 headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8")), key, src, base
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"连通失败：{e}")


def cmd_check(_args):
    data, key, src, base = _fetch_models()
    print(f"Key 来源：{src}")
    print(f"连通正常，GET {base}/v1/models → 模型目录共 {len(data.get('data') or [])} 个（实时读取，不写死）：")
    for m in sorted(data.get("data") or [], key=lambda x: (x.get("aipdd", {}).get("kind", "?"), x.get("id", ""))):
        a = m.get("aipdd", {}) or {}
        ep = a.get("endpoint")
        ep = "、".join(ep) if isinstance(ep, list) else ep
        print(f"  [{a.get('kind', '?')}] {m.get('id')} -> {ep}")
    print("\n提示：详细能力参数用 python3 scripts/configure.py catalog；端点语义见 references/aipdd-gateway.md。")


KIND_CN = {"llm": "文本/多模态", "image": "图片", "video": "视频", "audio": "音频", "embedding": "向量"}


def cmd_catalog(_args):
    data, *_ = _fetch_models()
    groups = {}
    for m in data.get("data") or []:
        a = m.get("aipdd", {}) or {}
        groups.setdefault(a.get("kind", "?"), []).append((m.get("id"), a))
    for kind in sorted(groups):
        print(f"\n== {KIND_CN.get(kind, kind)}（{kind}）==")
        for mid, a in sorted(groups[kind]):
            ep = a.get("endpoint")
            ep = "、".join(ep) if isinstance(ep, list) else ep
            mods = a.get("modalities") or {}
            caps = a.get("capabilities") or {}
            mm = caps.get("media_metadata") or {}
            bits = [f"输入={'+'.join(mods.get('input') or [])} 输出={'+'.join(mods.get('output') or [])}", f"端点={ep}"]
            if mm.get("supportedSizes"):
                bits.append(f"尺寸={','.join(mm['supportedSizes'][:8])}{'…' if len(mm['supportedSizes']) > 8 else ''}")
            if mm.get("supportedLanguages"):
                bits.append(f"语言={','.join(mm['supportedLanguages'])}")
            if mm.get("supportedResponseFormats"):
                bits.append(f"格式={','.join(mm['supportedResponseFormats'])}")
            if a.get("embedding_dimensions"):
                bits.append(f"维度={a['embedding_dimensions']}")
            if caps.get("input_modalities") and kind == "llm":
                bits.append(f"多模态输入={'+'.join(caps['input_modalities'])}")
            if mm.get("maxDurationSeconds"):
                bits.append(f"最长={mm['maxDurationSeconds']}s")
            if mm.get("async") or (isinstance(ep, str) and "{" in ep) or (isinstance(ep, list) and any("{" in str(x) for x in ep)):
                bits.append("异步任务制")
            if a.get("available") is False:
                bits.append("⚠当前不可用")
            print(f"  {mid}")
            print(f"    " + " | ".join(bits))
    print("\n说明：以上全部实时拉取自 GET /v1/models；目录变化（上新/下线）无需改本技能包任何文件。")


def main():
    p = argparse.ArgumentParser(description="AIPDD 模型网关配置工具")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("init", help="从标准输入静默写入 API Key")
    pi.add_argument("--from-file", help="从临时文件读取 Key（读完即删）")
    sub.add_parser("status", help="查看 Key 来源与掩码")
    sub.add_parser("check", help="端到端自检（Key + /v1/models 连通）")
    sub.add_parser("catalog", help="实时模型目录按能力分组（选模用）")
    args = p.parse_args()
    {"init": cmd_init, "status": cmd_status, "check": cmd_check, "catalog": cmd_catalog}[args.cmd](args)


if __name__ == "__main__":
    main()
