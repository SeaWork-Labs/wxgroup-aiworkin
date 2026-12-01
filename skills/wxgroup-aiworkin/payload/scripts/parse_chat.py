#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
parse_chat.py — 微信群聊天记录归一化解析脚本（AIworkin 技能包）

把常见格式（微信/企业微信 txt 导出、CSV、JSON、Markdown 文本）的群聊记录
解析为统一 schema 的消息列表，产出：
  {文件名}_messages.json   完整数据（分析全过程的唯一数据来源）
  {文件名}_消息列表.md     Markdown 时间线（人读视图，>500 条截断）

用法：
  python3 parse_chat.py <输入文件> [--out-dir <输出目录>]

约定（与 references/chat-record-normalize.md 一致）：
  统一 schema: {time, speaker, type, content, unparsed, reply_to?}
  type: text / image / file / link / voice_text / system

退出码：
  0 成功（未解析占比 <=5%）
  2 成功但未解析行占比 >5%（需要向用户确认格式）
  1 解析失败（文件不可读 / 格式不支持）
"""

import argparse
import csv
import json
import os
import re
import sys
import warnings
from datetime import datetime

# ---------------------------------------------------------------------------
# 时间戳模式（按优先级尝试）
# ---------------------------------------------------------------------------
TS_PATTERNS = [
    re.compile(r"^\[?(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)\]?\s+(.*)$"),
    re.compile(r"^\[?(\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)\]?\s+(.*)$"),
    re.compile(r"^\[?(\d{1,2}:\d{2}(?::\d{2})?)\]?\s+(.*)$"),
]
TS_FORMATS = [
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M",
    "%m-%d %H:%M:%S", "%m-%d %H:%M", "%m/%d %H:%M:%S", "%m/%d %H:%M",
    "%H:%M:%S", "%H:%M",
]

# 系统消息特征（微信导出常见）
SYSTEM_MARKERS = [
    "加入了群聊", "邀请你加入了群聊", "邀请你加入群聊", "你已成为新群主",
    "撤回了一条消息", "移出了群聊", "修改群名为", "群公告", "设置了", "开启了",
    "关闭了", "进群方式", "你与", "已成为好友", "拍了拍",
]


def parse_time(token):
    """解析时间token，成功返回 (标准时间字符串, 剩余内容)，失败返回 None。
    优先整体解析（JSON 纯时间戳值），再按「时间戳+内容」正则（聊天记录行）。"""
    raw = token.strip().rstrip("]")
    if not raw:
        return None
    for fmt in TS_FORMATS:
        try:
            with warnings.catch_warnings():
                # 无年份格式（%m-%d 等）在 Python 3.12+ 会发 DeprecationWarning，属预期行为，静默处理
                warnings.simplefilter("ignore", DeprecationWarning)
                dt = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        if "%Y" not in fmt:
            dt = dt.replace(year=datetime.now().year)
        return dt.strftime("%Y-%m-%d %H:%M:%S"), ""
    for pat in TS_PATTERNS:
        m = pat.match(raw)
        if m:
            tstr, rest = m.group(1), m.group(2)
            for fmt in TS_FORMATS:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", DeprecationWarning)
                        dt = datetime.strptime(tstr, fmt)
                except ValueError:
                    continue
                if "%Y" not in fmt:
                    dt = dt.replace(year=datetime.now().year)
                return dt.strftime("%Y-%m-%d %H:%M:%S"), rest
    return None


def guess_type(content, prev_link_pending):
    """按内容猜消息类型。返回 (type, 是否[链接]待合并)。"""
    c = content.strip()
    if c.startswith("[图片]") or c.startswith("[表情]") or c.startswith("[动画表情]") or c.startswith("[视频]"):
        return "image", False
    if c.startswith("[文件]") or c.startswith("[语音]"):
        return "file", False
    if c.startswith("[链接]") or prev_link_pending or c.startswith("链接：") or c.startswith("链接:"):
        return "link", c.startswith("[链接]")
    if c.startswith("[") or "拍了拍" in c:
        return "system", False
    return "text", False


def is_system(content):
    return any(k in content for k in SYSTEM_MARKERS) and ":" not in content.split("\n")[0][:12]


def finalize_type(m):
    """内容确定后终判消息类型（系统消息/图片/文件等特征都在内容里）。"""
    if m["type"] == "system":
        return
    if is_system(m["content"]):
        m["type"] = "system"
        m["speaker"] = ""
    else:
        mt, _ = guess_type(m["content"], False)
        m["type"] = mt


def extract_reply_to(content):
    """提取 @提及 的昵称（@ 后第一个词），解析不了返回空串。"""
    m = re.match(r"^@([\u4e00-\u9fff\w.-]+)", content.strip())
    return m.group(1) if m else ""


# ---------------------------------------------------------------------------
# 解析器
# ---------------------------------------------------------------------------
def parse_lines(lines):
    """通用逐行解析（TXT / Markdown / 粘贴文本共用）。"""
    messages = []
    cur = None  # 当前待完成消息
    unparsed = []
    pending_link = False

    def flush():
        nonlocal cur
        if cur is not None:
            messages.append(cur)
            cur = None

    for raw in lines:
        line = raw.rstrip("\n").strip()
        if not line:
            continue
        # Markdown 干扰行
        if line.startswith("#") or line == "---" or line == "***":
            continue
        parsed = parse_time(line)
        if parsed:
            tstr, rest = parsed
            flush()
            # 吸出行带冒号 → 完整消息；不带 → 发言人，等待续行
            sep = None
            if ": " in rest or "：" in rest:
                for s in (": ", "："):
                    if s in rest:
                        sep = s
                        break
            if sep:
                speaker = rest.split(sep, 1)[0].strip()
                content = rest.split(sep, 1)[1].strip()
            else:
                speaker = rest.strip()
                content = ""
            # 类型先按当前内容初判，吸出行（无内容）等续行确定后再终判
            mtype, pl = guess_type(content, pending_link)
            pending_link = pl
            cur = {
                "time": tstr,
                "speaker": speaker,
                "type": mtype,
                "content": content,
                "unparsed": False,
            }
            if content:
                finalize_type(cur)
                cur["reply_to"] = extract_reply_to(cur["content"])
            continue
        # 无时间戳行
        if cur is not None:
            if cur["content"] == "" and cur["speaker"] and cur["type"] == "text":
                # 吸出行后第一条正文
                cur["content"] = line
            else:
                # 多行消息 / 链接 URL 续行
                cur["content"] = (cur["content"] + "\n" + line).strip()
            finalize_type(cur)
            cur["reply_to"] = extract_reply_to(cur["content"])
        else:
            unparsed.append(line)
    flush()
    return messages, unparsed


def parse_txt(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    if text.startswith("\ufeff"):
        text = text[1:]
    return parse_lines(text.splitlines())


def parse_csv(path):
    messages, unparsed = [], []
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        dialect = "excel"
        sep = "\t" if ("\t" in sample and "," not in sample) else ","
        reader = csv.reader(f, delimiter=sep)
        rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        return messages, unparsed
    header = rows[0]
    cols = {h.strip().lower(): i for i, h in enumerate(header)}
    idx_time = next((cols[k] for k in ("time", "timestamp", "date", "ts", "createdat", "时间") if k in cols), 0)
    idx_speaker = next((cols[k] for k in ("speaker", "name", "from", "nickname", "user", "昵称", "发言人") if k in cols), 1)
    body = rows[1:] if any(k in cols for k in ("time", "date", "content", "text", "时间", "内容", "昵称", "发言人")) else rows
    for r in body:
        content = " ".join(c for i, c in enumerate(r) if i not in (idx_time, idx_speaker) and c.strip()).strip()
        tstr = parse_time(r[idx_time]) if idx_time < len(r) else None
        speaker = r[idx_speaker].strip() if idx_speaker < len(r) else ""
        m = {
            "time": tstr[0] if tstr else "",
            "speaker": speaker,
            "type": "text",
            "content": content,
            "unparsed": False,
        }
        m["type"], _ = guess_type(content, False)
        if is_system(content) and m["type"] == "text":
            m["type"] = "system"
        messages.append(m)
    return messages, unparsed


def parse_json(path):
    messages, unparsed = [], []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        data = json.load(f)
    if isinstance(data, dict):
        for k in ("messages", "records", "list", "chats", "data"):
            if isinstance(data.get(k), list):
                data = data[k]
                break
        else:
            raise ValueError("JSON 对象中未找到消息列表键（messages/records/list/data）")
    if not isinstance(data, list):
        raise ValueError("JSON 顶层不是数组")
    for item in data:
        if not isinstance(item, dict):
            unparsed.append(str(item)[:100])
            continue
        # 字段模糊映射（大小写不敏感）
        low = {str(k).lower(): v for k, v in item.items()}
        tval = next((low[k] for k in ("time", "timestamp", "date", "ts", "createdat", "time_str", "时间") if k in low), "")
        sval = next((low[k] for k in ("speaker", "name", "from", "nickname", "user", "sender", "昵称", "发言人") if k in low), "")
        cval = next((low[k] for k in ("content", "text", "msg", "message", "body", "raw", "内容", "消息") if k in low), "")
        mtype = next((low[k] for k in ("msgtype", "type", "消息类型") if k in low), "text")
        content = str(cval) if cval is not None else ""
        # epoch 时间戳转换
        tstr = ""
        if isinstance(tval, (int, float)) and tval > 1e10:
            tstr = datetime.fromtimestamp(tval / 1000).strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(tval, (int, float)):
            tstr = datetime.fromtimestamp(tval).strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(tval, str):
            p = parse_time(tval)
            tstr = p[0] if p else ""
        messages.append({
            "time": tstr,
            "speaker": str(sval).strip() if sval else "",
            "type": str(mtype).lower() if isinstance(mtype, str) else "text",
            "content": content,
            "unparsed": False,
        })
        if messages[-1]["type"] not in ("system",) and messages[-1]["content"]:
            messages[-1]["reply_to"] = extract_reply_to(messages[-1]["content"])
    return messages, unparsed


# ---------------------------------------------------------------------------
# 输出
# ---------------------------------------------------------------------------
def write_outputs(base, messages, unparsed, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    # 按时间排序（无时间戳的保持原序排最后）
    messages.sort(key=lambda m: (m["time"] == "", m["time"]))
    json_path = os.path.join(out_dir, f"{base}_messages.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)

    view_total = len(messages)
    truncated = view_total > 500
    shown = messages[:300] if truncated else messages
    lines = [f"# 消息列表：{base}", "", f"- 共 {view_total} 条消息"
             + (f"（Markdown 视图截断为前 300 条，完整数据见 {base}_messages.json）" if truncated else "，完整数据见 {base}_messages.json"),
             f"- 未解析行：{len(unparsed)} 条", "", "```"]
    for m in shown:
        tag = f"[{m['type']}]" if m["type"] != "text" else ""
        lines.append(f"{m['time']} {m['speaker']}{tag}: "
                     + (m["content"].replace("\n", " ")[:80] + ("…" if len(m["content"]) > 80 else "")))
    if truncated:
        lines.append("…")
    lines.append("```")
    md_path = os.path.join(out_dir, f"{base}_消息列表.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    # 统计摘要
    speakers = {}
    for m in messages:
        if m["type"] != "system" and m["speaker"]:
            speakers[m["speaker"]] = speakers.get(m["speaker"], 0) + 1
    top = sorted(speakers.items(), key=lambda kv: -kv[1])[:5]
    times = [m["time"] for m in messages if m["time"]]
    ratio = len(unparsed) / max(len(messages) + len(unparsed), 1) * 100
    stats = {
        "total": view_total,
        "time_range": [min(times), max(times)] if times else [],
        "speakers": len(speakers),
        "top_speakers": top,
        "unparsed": len(unparsed),
        "unparsed_ratio_pct": round(ratio, 1),
    }
    print(f"✔ 解析完成：{view_total} 条消息，{len(speakers)} 位发言人，未解析 {len(unparsed)} 行（{ratio:.1f}%）")
    if top:
        print("  TOP 发言人：" + "、".join(f"{n}({c})" for n, c in top))
    if times:
        print(f"  时间范围：{min(times)} — {max(times)}")
    print(f"  输出：{json_path}")
    print(f"       {md_path}")
    return ratio


def main():
    ap = argparse.ArgumentParser(description="微信群聊天记录归一化解析")
    ap.add_argument("input", help="输入文件路径（.txt/.csv/.json/.md）")
    ap.add_argument("--out-dir", default=None, help="输出目录（默认输入文件所在目录）")
    args = ap.parse_args()

    path = args.input
    if not os.path.isfile(path):
        print(f"✘ 文件不存在：{path}", file=sys.stderr)
        return 1
    ext = os.path.splitext(path)[1].lower()
    base = os.path.splitext(os.path.basename(path))[0]
    out_dir = args.out_dir or os.path.dirname(os.path.abspath(path))

    try:
        if ext in (".csv", ".tsv"):
            messages, unparsed = parse_csv(path)
        elif ext == ".json":
            messages, unparsed = parse_json(path)
        else:  # .txt / .md / 其它一律按行解析
            messages, unparsed = parse_txt(path)
    except Exception as e:  # noqa: BLE001
        print(f"✘ 解析失败：{e}", file=sys.stderr)
        return 1

    if not messages:
        print("✘ 未能从输入中解析出任何消息", file=sys.stderr)
        return 1

    ratio = write_outputs(base, messages, unparsed, out_dir)
    if ratio > 5:
        print(f"\n⚠ 未解析行占比 {ratio:.1f}% > 5%，请与用户确认输入格式后重试或手工整理", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())