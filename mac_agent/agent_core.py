#!/usr/bin/env python3
"""KnowAgent Mac Desktop Agent - 核心模块

所有 cmd_* 函数统一返回 str（纯文本），格式：
  ✅ 成功信息
  ❌ 错误信息
  📋 数据/列表信息
"""

import asyncio
import json
import os
import platform
import subprocess
import sys
import time
import urllib.request
import urllib.parse

try:
    import psutil
except ImportError:
    psutil = None
try:
    import websockets
except ImportError:
    websockets = None


# ── 工具函数 ─────────────────────────────────────────────

def _run_osa(script: str, timeout: int = 30) -> str:
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    return r.stdout.strip()


def _fmt_time(seconds: int) -> str:
    """秒数 → 可读时间"""
    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    mins = (seconds % 3600) // 60
    parts = []
    if days: parts.append(f"{days}天")
    if hours: parts.append(f"{hours}小时")
    if mins: parts.append(f"{mins}分钟")
    secs = seconds % 60
    if secs or not parts: parts.append(f"{secs}秒")
    return "".join(parts)


# ── 自动编译 Swift 工具 ──────────────────────────────────
_AGENT_DIR = os.path.dirname(os.path.abspath(__file__))

def _ensure_swift_bin(name: str) -> bool:
    """确保 Swift 二进制已编译"""
    binary = os.path.join(_AGENT_DIR, name)
    source = binary + ".swift"
    if os.path.exists(binary):
        return True
    if not os.path.exists(source):
        return False
    try:
        args = ["swiftc", "-O", "-o", binary, source, "-framework", "Cocoa"]
        if name == "ax_inspector":
            args += ["-framework", "ApplicationServices"]
        if name == "screen_ocr":
            args += ["-framework", "Vision"]
        subprocess.run(args, capture_output=True, timeout=60)
        return os.path.exists(binary)
    except Exception:
        return False

# 启动时编译 Swift 工具
_ensure_swift_bin("ax_inspector")
_ensure_swift_bin("screen_ocr")


# ── 命令处理器（全部返回 str）───────────────────────────

def cmd_system_status(params: dict) -> str:
    """系统状态：CPU、内存、磁盘、网络"""
    if not psutil:
        return "❌ psutil 未安装，无法获取系统状态"
    cpu = psutil.cpu_percent(interval=1)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    net = psutil.net_io_counters()
    # 用 diskutil 获取 APFS 容器级磁盘使用量（比 psutil/df 更准确）
    disk_str = f"💾 磁盘: {disk.free/1024**3:.1f}/{disk.total/1024**3:.1f} GB 空闲 ({disk.percent}% 已用)"
    try:
        di = subprocess.run(["diskutil", "info", "/"], capture_output=True, text=True, timeout=10)
        out = di.stdout
        import re as _re
        c_total = _re.search(r"Container Total Space:\s+(\S+)\s+(\S+)", out)
        c_free = _re.search(r"Container Free Space:\s+(\S+)\s+(\S+)", out)
        if c_total and c_free:
            def _parse_size(m):
                v = float(m.group(1))
                u = m.group(2)
                if u == "KB": return v * 1024**1
                elif u == "MB": return v * 1024**2
                elif u == "GB": return v * 1024**3
                elif u == "TB": return v * 1024**4
                return v
            total_b = _parse_size(c_total)
            free_b = _parse_size(c_free)
            used_b = total_b - free_b
            used_pct = used_b / total_b * 100
            snap_b = total_b - disk.used * (total_b / disk.total) - free_b
            disk_str = f"💾 磁盘: {free_b/1024**3:.1f}/{total_b/1024**3:.1f} GB 空闲 ({used_pct:.1f}% 已用)"
            if snap_b > 1024**3:
                disk_str += f"\n      📸 APFS 快照: {snap_b/1024**3:.1f} GB（可清理腾出空间）"
    except Exception:
        pass

    return (
        f"📋 系统状态 —— {platform.node()} (macOS {platform.mac_ver()[0]})\n"
        f"  🖥 CPU: {cpu}%\n"
        f"  🧠 内存: {mem.used/1024**3:.1f}/{mem.total/1024**3:.1f} GB ({mem.percent}%)\n"
        f"  {disk_str}\n"
        f"  🌐 网络: ↑{net.bytes_sent/1024/1024:.1f}MB ↓{net.bytes_recv/1024/1024:.1f}MB\n"
        f"  ⏱ 运行: {_fmt_time(int(time.time() - psutil.boot_time()))}\n"
        f"  🔄 进程: {len(psutil.pids())}"
    )


def cmd_mail_read(params: dict) -> str:
    """读取 Mac Mail.app 收件箱（支持 account=账户名，如 iCloud/163）"""
    limit = params.get("limit", 10)
    account = params.get("account", "")
    inbox_ref = "inbox"
    if account:
        # 查找账户的收件箱（不同账户可能叫 inbox/INBOX/Inbox）
        find_script = f'''tell application "Mail"
            try
                set msgs to messages of inbox of account "{account}"
                return "inbox"
            on error
                try
                    set msgs to messages of mailbox "INBOX" of account "{account}"
                    return "INBOX"
                on error
                    try
                        set msgs to messages of mailbox "Inbox" of account "{account}"
                        return "Inbox"
                    on error
                        return ""
                    end try
                end try
            end try
        end tell'''
        found = _run_osa(find_script)
        if found:
            inbox_ref = f'mailbox "{found}" of account "{account}"'
        else:
            return f"❌ 未找到账户「{account}」的收件箱"
    script = f"""
    tell application "Mail"
        set output to ""
        set msgs to messages of {inbox_ref}
        set msgCount to count of msgs
        if msgCount > {limit} then set msgs to items 1 through {limit} of msgs
        repeat with m in msgs
            try
                set output to output & "---" & return
                set output to output & "发件人: " & sender of m & return
                set output to output & "主题: " & subject of m & return
                set output to output & "时间: " & date received of m & return
            end try
        end repeat
        return output
    end tell"""
    result = _run_osa(script)
    account_desc = f"[{account}] " if account else ""
    return f"📋 {account_desc}收件箱（最近{limit}封）:\n{result}" if result else f"📭 {account_desc}收件箱为空"


def cmd_mail_master(params: dict) -> str:
    """读取邮箱大师 MailMaster 的邮件（直接读 SQLite 数据库）
    参数: limit=数量, mailbox=邮箱ID(1收件箱), account=账户,
          date=日期筛选(如2026-06-01), since=起始日期, until=截止日期"""
    limit = min(int(params.get("limit", 10)), 50)
    mailbox = params.get("mailbox", "1")  # 1=收件箱
    account = params.get("account", "")
    date_filter = params.get("date", "")
    since_filter = params.get("since", "")
    until_filter = params.get("until", "")

    # 查找 MailMaster 数据库
    import glob as _glob
    data_dir = os.path.expanduser(
        "~/Library/Containers/com.netease.macmail/Data/Library/Application Support/data")
    if not os.path.exists(data_dir):
        return "❌ 未找到邮箱大师数据目录，请确认已安装并使用邮箱大师"

    # 查找邮件数据库
    mail_dbs = _glob.glob(os.path.join(data_dir, "*", "mail.db"))
    if not mail_dbs:
        # 也直接查 data 目录下的
        mail_dbs = _glob.glob(os.path.join(data_dir, "**", "mail.db"), recursive=True)

    if not mail_dbs:
        return "❌ 未找到邮箱大师邮件数据库"

    # 如果指定了账户，匹配对应目录
    if account:
        target_dbs = [d for d in mail_dbs if account.lower() in d.lower()]
        if target_dbs:
            mail_dbs = target_dbs
        else:
            return f"❌ 未找到账户「{account}」的数据库，可用账户: {', '.join(os.path.basename(os.path.dirname(d)) for d in mail_dbs)}"

    try:
        import sqlite3 as _sqlite3
        from datetime import datetime as _dt
        import json as _json

        all_results = []
        # 先尝试 content.db 获取正文
        content_db_path = os.path.join(os.path.dirname(mail_dbs[0]), "content.db")
        content_conn = None
        if os.path.exists(content_db_path):
            try:
                content_conn = _sqlite3.connect(content_db_path)
            except Exception:
                pass

        conn = _sqlite3.connect(mail_dbs[0])

        # 构建日期过滤
        date_conditions = []
        date_params = [mailbox]

        def _parse_date(d: str) -> int:
            """日期字符串 → 毫秒时间戳"""
            for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%m-%d", "%Y%m%d"]:
                try:
                    return int(_dt.strptime(d, fmt).timestamp() * 1000)
                except ValueError:
                    pass
            return 0

        if date_filter:
            ts = _parse_date(date_filter)
            if ts:
                date_conditions.append("ReceivedDate >= ? AND ReceivedDate < ?")
                date_params.extend([ts, ts + 86400000])
        if since_filter:
            ts = _parse_date(since_filter)
            if ts:
                date_conditions.append("ReceivedDate >= ?")
                date_params.append(ts)
        if until_filter:
            ts = _parse_date(until_filter)
            if ts:
                date_conditions.append("ReceivedDate < ?")
                date_params.append(ts + 86400000)

        date_sql = " AND " + " AND ".join(date_conditions) if date_conditions else ""
        date_params.append(limit)

        rows = conn.execute(f"""
            SELECT LocalId, Sender, Subject, Summary, ReceivedDate, Unread
            FROM MailMeta
            WHERE Mailbox = ? AND Deleted = 0{date_sql}
            ORDER BY ReceivedDate DESC LIMIT ?
        """, date_params).fetchall()
        conn.close()

        mailbox_names = {"1": "收件箱", "2": "草稿箱", "3": "已发送", "4": "已删除", "5": "垃圾邮件"}

        for lid, sender_json, subject, summary, rdate, unread in rows:
            try:
                sender_info = _json.loads(sender_json) if sender_json and sender_json.startswith("{") else {"name": str(sender_json)}
                sender_name = sender_info.get("name", sender_info.get("mail", "?"))
                sender_mail = sender_info.get("mail", "")
            except Exception:
                sender_name = str(sender_json or "?")
                sender_mail = ""

            ts = _dt.fromtimestamp(rdate / 1000).strftime("%m-%d %H:%M") if rdate else "?"
            mark = "📩" if unread else "  "
            all_results.append((mark, sender_name, sender_mail, subject[:60] if subject else "(无主题)", ts, summary[:80] if summary else ""))

        # 尝试获取一封邮件的正文
        detail_id = params.get("detail", "")
        body_text = ""
        if detail_id and content_conn:
            try:
                body_row = content_conn.execute(
                    "SELECT Body FROM Content WHERE LocalId = ? LIMIT 1", (int(detail_id),))
                body_data = body_row.fetchone()
                if body_data:
                    body_text = body_data[0][:2000] if body_data[0] else ""
                content_conn.close()
            except Exception:
                pass

        if not all_results:
            mb_name = mailbox_names.get(mailbox, mailbox)
            return f"📭 邮箱大师 [{mb_name}] 暂无邮件"

        lines = [f"📋 邮箱大师 收件箱（最近{len(all_results)}封）:"]
        for mark, name, mail, subj, ts, summary in all_results:
            addr = f" <{mail}>" if mail else ""
            lines.append(f"  {mark} {name}{addr}")
            lines.append(f"      {subj}")
            if summary and not detail_id:
                lines.append(f"      {summary[:60]}")
            lines.append(f"      {ts}")

        if body_text:
            lines.append(f"\n📄 邮件正文 (ID={detail_id}):\n{body_text[:1500]}")

        if content_conn:
            try: content_conn.close()
            except: pass

        return "\n".join(lines)

    except ImportError:
        return "❌ 需要 sqlite3 支持（Python 内置）"
    except Exception as e:
        return f"❌ 读取邮箱大师失败: {e}"


def cmd_mail_send(params: dict) -> str:
    """通过 Mac Mail.app 发送邮件"""
    to, subject, body = params.get("to", ""), params.get("subject", ""), params.get("body", "")
    if not to or not subject:
        return "❌ 需要 to 和 subject 参数"
    body = body.replace('"', '\\"')
    script = f'''
    tell application "Mail"
        set m to make new outgoing message with properties {{subject:"{subject}", content:"{body}"}}
        tell m to make new to recipient at end of to recipients with properties {{address:"{to}"}}
        send m
    end tell'''
    try:
        _run_osa(script)
        return f"✅ 邮件已发送至 {to}，主题: {subject}"
    except Exception as e:
        return f"❌ 发送失败: {e}"


def cmd_notification(params: dict) -> str:
    """Mac 通知弹窗"""
    text = params.get("text", "KnowAgent 通知")
    title = params.get("title", "KnowAgent")
    subtitle = params.get("subtitle", "")
    script = f'display notification "{text}" with title "{title}"'
    if subtitle:
        script += f' subtitle "{subtitle}"'
    script += ' sound name "default"'
    _run_osa(script)
    return f"✅ 通知已发送: {title} - {text}"


def cmd_file_list(params: dict) -> str:
    """列出目录文件"""
    path = params.get("path", os.path.expanduser("~"))
    try:
        items = os.listdir(path)
        lines = [f"📋 目录: {path}（共{len(items)}项）"]
        for name in items[:30]:
            full = os.path.join(path, name)
            is_dir = os.path.isdir(full)
            size = os.path.getsize(full) if os.path.isfile(full) else 0
            icon = "📁" if is_dir else "📄"
            size_str = f"{size/1024:.1f}KB" if size > 1024 else f"{size}B" if size else "-"
            lines.append(f"  {icon} {name}  ({size_str})")
        if len(items) > 30:
            lines.append(f"  ... 还有 {len(items)-30} 项")
        return "\n".join(lines)
    except Exception as e:
        return f"❌ 读取目录失败: {e}"


def cmd_screenshot(params: dict) -> str:
    """截屏并返回文件路径"""
    save_path = params.get("save_path", f"/tmp/knowagent_ss_{int(time.time())}.png")
    r = subprocess.run(["screencapture", "-x", save_path], capture_output=True, timeout=10)
    if r.returncode == 0 and os.path.exists(save_path):
        return f"✅ 截屏已保存: {save_path} ({os.path.getsize(save_path)/1024:.1f}KB)"
    return "❌ 截屏失败"


def cmd_screenshot_analyze(params: dict) -> str:
    """截屏并用 macOS 原生 Vision OCR 识别文字。region='x,y,w,h'(可选)可指定区域"""
    ocr_bin = os.path.join(os.path.dirname(__file__), "screen_ocr")
    save_path = f"/tmp/knowagent_ocr_{int(time.time())}.png"

    # 截屏（支持区域）
    region = params.get("region", "")
    if region:
        parts = region.replace(",", " ").split()
        if len(parts) == 4:
            subprocess.run(["screencapture", "-x", "-R", " ".join(parts), save_path],
                capture_output=True, timeout=10)
        else:
            subprocess.run(["screencapture", "-x", save_path], capture_output=True, timeout=10)
    else:
        subprocess.run(["screencapture", "-x", save_path], capture_output=True, timeout=10)

    if not os.path.exists(save_path):
        return "❌ 截屏失败"

    # Vision OCR（Swift 原生，比 tesseract 准确得多）
    if os.path.exists(ocr_bin):
        try:
            r = subprocess.run([ocr_bin, save_path], capture_output=True, text=True, timeout=30)
            result = r.stdout.strip()
            # 清理临时文件
            try: os.remove(save_path)
            except: pass
            return result
        except subprocess.TimeoutExpired:
            pass
        except Exception:
            pass

    # 回退：用 tesseract
    try:
        with open(save_path, "rb") as f:
            img_data = f.read()
        ocr_result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "chi_sim+eng", "--psm", "3"],
            input=img_data, capture_output=True, timeout=30)
        text = ocr_result.stdout.decode("utf-8", errors="ignore").strip()
    except Exception:
        text = ""

    try: os.remove(save_path)
    except: pass

    if text:
        lines = text.split("\n")
        return f"📸 截屏分析 (tesseract)\n🔤 {len(lines)} 行文字:\n{text[:3000]}"
    return f"📸 截屏已保存，但未识别到文字"


def cmd_clipboard_read(params: dict) -> str:
    """读取剪贴板"""
    r = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5)
    text = r.stdout
    if not text:
        return "📋 剪贴板为空"
    if len(text) > 1000:
        return f"📋 剪贴板内容（前1000字）:\n{text[:1000]}...\n（共{len(text)}字符）"
    return f"📋 剪贴板内容:\n{text}"


def cmd_clipboard_write(params: dict) -> str:
    """写入剪贴板"""
    text = params.get("text", "")
    if not text:
        return "❌ 需要 text 参数"
    subprocess.run(["pbcopy"], input=text, text=True, timeout=5)
    return f"✅ 已写入剪贴板（{len(text)}字符）"


def cmd_calendar(params: dict) -> str:
    """读取日历事件（今天）"""
    script = '''
    tell application "Calendar"
        set output to ""
        set today to current date; set time of today to 0
        set tomorrow to today + 86400
        repeat with c in every calendar
            repeat with e in (every event of c whose start date ≥ today and start date < tomorrow)
                set output to output & "---" & return
                set output to output & "标题: " & summary of e & return
                set output to output & "开始: " & start date of e & return
                set output to output & "结束: " & end date of e & return
            end repeat
        end repeat
        return output
    end tell'''
    result = _run_osa(script)
    return f"📋 今日日程:\n{result}" if result else "📭 今日无日程"


def cmd_music_play(params: dict) -> str:
    """播放/暂停音乐（有参数时搜索 Apple Music 在线曲库）"""
    song = params.get("song", "")
    artist = params.get("artist", "")
    if song or artist:
        keyword = f"{artist} {song}".strip()
        return cmd_music_search_online({"keyword": keyword})
    _run_osa('tell application "Music" to playpause')
    # 检查状态
    r = subprocess.run(["osascript", "-e",
        'tell application "Music" to if player state is playing then return "✅ 正在播放: " & name of current track & " - " & artist of current track else return "⏸ 已暂停"'],
        capture_output=True, text=True, timeout=5)
    return r.stdout.strip() or "⏸ 已切换播放/暂停"


def cmd_music_next(params: dict) -> str:
    """下一首"""
    _run_osa('tell application "Music" to next track')
    r = subprocess.run(["osascript", "-e",
        'tell application "Music" to return "✅ 已切歌，当前: " & name of current track & " - " & artist of current track'],
        capture_output=True, text=True, timeout=5)
    return r.stdout.strip() or "✅ 已切换到下一首"


def cmd_music_volume(params: dict) -> str:
    """设置音量 0-100"""
    level = min(100, max(0, int(params.get("level", 50))))
    _run_osa(f"set volume output volume {level}")
    return f"✅ 音量已设置为: {level}%"


def cmd_music_search(params: dict) -> str:
    """搜索本地音乐库"""
    keyword = params.get("keyword", "")
    if not keyword:
        return "❌ 需要 keyword 参数"
    script = f'''
    tell application "Music"
        set results to (every track whose name contains "{keyword}")
        set output to ""
        repeat with t in results
            set output to output & name of t & " - " & artist of t & return
        end repeat
        return output
    end tell'''
    result = _run_osa(script)
    return f"📋 本地音乐库搜索「{keyword}」:\n{result}" if result else f"❌ 本地音乐库中未找到「{keyword}」"


def cmd_music_search_online(params: dict) -> str:
    """搜索 Apple Music 在线曲库并播放预览（30秒）"""
    keyword = params.get("keyword", "")
    if not keyword:
        return "❌ 需要 keyword 参数"

    # 清理旧预览文件
    try:
        for f in os.listdir("/tmp"):
            if f.startswith("mac_agent_preview_") and f.endswith(".m4a"):
                fp = os.path.join("/tmp", f)
                if time.time() - os.path.getmtime(fp) > 60:
                    os.remove(fp)
    except Exception:
        pass

    try:
        url = f"https://itunes.apple.com/search?term={urllib.parse.quote(keyword)}&country=cn&media=music&limit=10"
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read())
        results = data.get("results", [])
        if not results:
            return f"❌ Apple Music 中未找到「{keyword}」"

        first = results[0]
        songs = [f"  {r['trackName']} — {r['artistName']}" for r in results[:5]]

        # 下载预览到本地并用 afplay 播放（afplay 不支持直接 HTTPS）
        preview_url = first.get("previewUrl", "")
        if preview_url:
            local_path = f"/tmp/mac_agent_preview_{int(time.time())}.m4a"
            try:
                subprocess.run(["curl", "-sL", preview_url, "-o", local_path],
                    capture_output=True, timeout=15)
                if os.path.exists(local_path) and os.path.getsize(local_path) > 1000:
                    subprocess.Popen(["afplay", local_path],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        start_new_session=True)
            except Exception:
                pass

        # 打开到 Music App（后台不阻塞）
        subprocess.Popen(["osascript", "-e",
            f'open location "{first["trackViewUrl"]}"'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)

        # 尝试点击播放按钮（后台不阻塞）
        import time as _time
        _time.sleep(2)
        subprocess.run(["osascript", "-e",
            'tell application "System Events" to tell process "Music" to set frontmost to true'],
            capture_output=True, timeout=3)
        btn = subprocess.run(["osascript", "-e", '''
            tell application "System Events"
                tell process "Music"
                    set elems to entire contents of window 1
                    repeat with e in elems
                        try
                            if description of e is "播放" then
                                set p to position of e; set s to size of e
                                return ((item 1 of p) + (item 1 of s) / 2) as text & "," & ((item 2 of p) + (item 2 of s) / 2) as text
                            end if
                        end try
                    end repeat; return ""
                end tell
            end tell
        '''], capture_output=True, text=True, timeout=5)
        coords = btn.stdout.strip()
        if coords and "," in coords:
            try:
                parts = coords.split(",")
                subprocess.Popen(["cliclick", f"c:{int(float(parts[0]))},{int(float(parts[1]))}"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
            except Exception:
                pass

        return (
            f"🎵 Apple Music 找到 {data['resultCount']} 首「{keyword}」\n"
            f"▶️ 正在播放: {first['trackName']} — {first['artistName']}（预览30秒）\n"
            f"📱 已在 Music App 中打开完整版\n"
            f"热门结果:\n" + "\n".join(songs)
        )
    except Exception as e:
        return f"❌ 搜索失败: {e}"


def cmd_open_app(params: dict) -> str:
    """打开应用"""
    name = params.get("name", "")
    if not name:
        return "❌ 需要 name 参数（如: Music, Safari, Chrome）"
    r = subprocess.run(["osascript", "-e", f'tell application "{name}" to activate'],
        capture_output=True, text=True, timeout=15)
    if r.returncode == 0:
        return f"✅ 已打开: {name}"
    error = r.stderr.strip() or "应用可能不存在"
    return f"❌ 打开 {name} 失败: {error}"


def cmd_open_url(params: dict) -> str:
    """打开 URL"""
    url = params.get("url", "")
    if not url:
        return "❌ 需要 url 参数"
    subprocess.run(["open", url], capture_output=True, timeout=10)
    return f"✅ 已打开: {url}"


def cmd_battery_status(params: dict) -> str:
    """电池状态"""
    r = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=10)
    return f"🔋 电池状态:\n{r.stdout.strip()}" if r.stdout.strip() else "❌ 无法获取电池信息"


def cmd_wifi_status(params: dict) -> str:
    """WiFi 状态"""
    r = subprocess.run(["/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport", "-I"],
        capture_output=True, text=True, timeout=10)
    return f"📶 WiFi:\n{r.stdout.strip()}" if r.stdout.strip() else "📶 WiFi: 未连接或不可用"


def cmd_keyboard_type(params: dict) -> str:
    """在当前焦点处输入文字。短文本用 cliclick 打字，长文本(>50字)用剪贴板+粘贴"""
    text = params.get("text", "")
    if not text:
        return "❌ 需要 text 参数"

    # 长文本用剪贴板粘贴（更快、支持特殊字符）
    if len(text) > 50 or any(c in text for c in "\"'\\\n\t"):
        subprocess.run(["pbcopy"], input=text, text=True, timeout=5)
        _run_osa('tell application "System Events" to keystroke "v" using command down', timeout=5)
        return f"⌨️ 已粘贴: {text[:50]}{'...' if len(text) > 50 else ''}（{len(text)}字符）"

    # 短文本用 cliclick 打字（支持特殊字符）
    import shutil
    if shutil.which("cliclick"):
        safe_text = text.replace("'", "'\\''")
        subprocess.run(["cliclick", f"t:{safe_text}"], capture_output=True, timeout=10)
    else:
        # 回退 AppleScript
        safe = text.replace('"', '\\"')
        _run_osa(f'tell application "System Events" to keystroke "{safe}"', timeout=10)

    return f"⌨️ 已输入: {text[:50]}{'...' if len(text) > 50 else ''}"


# 键码表（扩展版）
_KEY_CODES = {
    "enter": 36, "return": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51,
    "esc": 53, "escape": 53,
    "left": 123, "right": 124, "down": 125, "up": 126,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
    "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
    "home": 115, "end": 119, "pgup": 116, "pgdn": 121,
    "pageup": 116, "pagedown": 121, "capslock": 57,
    "a": 0, "b": 11, "c": 8, "d": 2, "e": 14, "f": 3, "g": 5, "h": 4,
    "i": 34, "j": 38, "k": 40, "l": 37, "m": 46, "n": 45, "o": 31,
    "p": 35, "q": 12, "r": 15, "s": 1, "t": 17, "u": 32, "v": 9,
    "w": 13, "x": 7, "y": 16, "z": 6,
    "0": 29, "1": 18, "2": 19, "3": 20, "4": 21, "5": 23,
    "6": 22, "7": 26, "8": 28, "9": 25,
    "-": 27, "=": 24, "[": 33, "]": 30, ";": 41, "'": 39,
    ",": 43, ".": 47, "/": 44, "`": 50, "\\": 42,
}


def cmd_keyboard_press(params: dict) -> str:
    """模拟键盘按键或快捷键。
    key=键名(如enter/tab/space/a/b/ctrl_c/f5等，复合键用下划线连接如ctrl_c=Ctrl+C)，
    modifiers=修饰键列表(可选，如cmd/shift/option/ctrl)"""
    key = params.get("key", "").lower().strip()
    modifiers = params.get("modifiers", [])
    if isinstance(modifiers, str):
        modifiers = [m.strip().lower() for m in modifiers.split(",")]

    if not key:
        return "❌ 需要 key 参数"

    # 解析复合键: ctrl_c → key=c, modifiers=[ctrl]
    if "_" in key and not modifiers:
        parts = key.split("_")
        if len(parts) == 2 and parts[0] in ("cmd","shift","option","alt","ctrl","control"):
            modifiers = [parts[0]]
            key = parts[1]

    # 构建 AppleScript 修饰键
    mods = _build_modifiers(modifiers)

    # 单字符字母数字
    if len(key) == 1 and key.isalnum():
        _run_osa(f'tell application "System Events" to keystroke "{key}"{{{mods}}}', timeout=10)
        desc = "+".join(modifiers) + "+" if modifiers else ""
        return f"⌨️ 已按下: {desc}{key}"

    # 键码查表
    code = _KEY_CODES.get(key)
    if code is not None:
        _run_osa(f'tell application "System Events" to key code {code}{{{mods}}}', timeout=10)
        desc = "+".join(modifiers) + "+" if modifiers else ""
        return f"⌨️ 已按下: {desc}{key}"

    return f"❌ 不支持的键: {key}（支持: enter/tab/space/a-z/0-9/f1-f12/ctrl_c等）"


def _build_modifiers(modifiers: list[str]) -> str:
    """构建 AppleScript 修饰键字符串"""
    if not modifiers:
        return ""
    parts = []
    for m in modifiers:
        if m in ("cmd", "command"): parts.append("command down")
        elif m in ("shift",): parts.append("shift down")
        elif m in ("option", "alt"): parts.append("option down")
        elif m in ("ctrl", "control"): parts.append("control down")
    if not parts:
        return ""
    return " using {" + ", ".join(parts) + "}"


def cmd_ui_tree(params: dict) -> str:
    """获取 UI 元素树（Swift 原生 AX API）。app=应用名(可选，默认前台)，depth=深度(默认6)"""
    app_name = params.get("app", "")
    depth = min(int(params.get("depth", 6)), 10)
    inspector = os.path.join(os.path.dirname(__file__), "ax_inspector")

    args = [inspector, "--depth", str(depth)]
    if app_name:
        args += ["--app", app_name]
    else:
        args += ["--frontmost"]

    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=20)
        return r.stdout.strip() or "❌ 无输出"
    except FileNotFoundError:
        return "❌ 未找到 ax_inspector 二进制，请先编译: cd mac_agent && swiftc -O -o ax_inspector ax_inspector.swift -framework ApplicationServices -framework Cocoa"
    except Exception as e:
        return f"❌ 执行失败: {e}"


def cmd_ui_find(params: dict) -> str:
    """在 UI 树中搜索元素（Swift 原生 AX API）。desc=描述关键词，role=角色(可选)，app=应用名(可选)"""
    desc = params.get("desc", "")
    role = params.get("role", "")
    app_name = params.get("app", "")
    if not desc and not role:
        return "❌ 需要 desc 或 role 参数"

    inspector = os.path.join(os.path.dirname(__file__), "ax_inspector")
    args = [inspector, "--find", desc or ""]
    if role:
        args += ["--role", role]
    if app_name:
        args += ["--app", app_name]
    else:
        args += ["--frontmost"]

    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=20)
        return r.stdout.strip() or f"❌ 未找到匹配元素"
    except FileNotFoundError:
        return "❌ 未找到 ax_inspector"
    except Exception as e:
        return f"❌ 搜索失败: {e}"


def cmd_ui_click(params: dict) -> str:
    """点击 UI 元素（Swift 原生 AX API）。desc=元素描述(必须)，app=应用名(可选)"""
    desc = params.get("desc", "")
    if not desc:
        return "❌ 需要 desc 参数"

    app_name = params.get("app", "")
    inspector = os.path.join(os.path.dirname(__file__), "ax_inspector")
    args = [inspector, "--click", desc]
    if app_name:
        args += ["--app", app_name]
    else:
        args += ["--frontmost"]

    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=15)
        result = r.stdout.strip()

        if not result:
            return f"❌ 未找到「{desc}」"

        if result.startswith("✅"):
            return result

        if result.startswith("pos:"):
            coords = result[4:]
            parts = coords.split(",")
            try:
                cx = int(float(parts[0].strip()))
                cy = int(float(parts[1].strip()))
                subprocess.run(["cliclick", f"c:{cx},{cy}"], timeout=5)
                return f"✅ 已点击「{desc}」({cx},{cy})"
            except (ValueError, IndexError):
                return f"❌ 坐标解析失败: {coords}"

        return result
    except FileNotFoundError:
        return "❌ 未找到 ax_inspector"
    except Exception as e:
        return f"❌ 点击失败: {e}"


def cmd_speak(params: dict) -> str:
    """语音朗读"""
    text = params.get("text", "Hello")
    subprocess.run(["say", text], capture_output=True, timeout=30)
    return f"🔊 已朗读: {text[:50]}{'...' if len(text) > 50 else ''}"


def cmd_lock_screen(params: dict) -> str:
    """锁定屏幕"""
    _run_osa('tell application "System Events" to sleep')
    return "🔒 屏幕已锁定"


def cmd_reminder_add(params: dict) -> str:
    """添加提醒事项"""
    text = params.get("text", "")
    if not text:
        return "❌ 需要 text 参数"
    _run_osa(f'tell application "Reminders" to make new reminder with properties {{name:"{text}"}}')
    return f"✅ 提醒已添加: {text}"


def cmd_notes_list(params: dict) -> str:
    """列出备忘录"""
    result = _run_osa('tell application "Notes" to set output to ""\nrepeat with n in every note\nset output to output & name of n & return\nend repeat\nreturn output')
    return f"📋 备忘录列表:\n{result}" if result else "📭 暂无备忘录"


def cmd_contacts_search(params: dict) -> str:
    """搜索联系人"""
    kw = params.get("keyword", "")
    if not kw:
        return "❌ 需要 keyword 参数"
    script = f'''tell application "Contacts"
        set output to ""
        set people to every person whose name contains "{kw}"
        repeat with p in people
            set output to output & name of p & return
        end repeat
        return output
    end tell'''
    result = _run_osa(script)
    return f"📋 联系人搜索「{kw}」:\n{result}" if result else f"❌ 未找到联系人: {kw}"


# ── 命令注册表 ───────────────────────────────────────────

def cmd_workflow_execute(params: dict) -> str:
    """执行多步工作流。steps=[{"cmd":"命令名","params":{…},"wait":1.0,"desc":"说明"},…]"""
    steps = params.get("steps", [])
    if not steps or not isinstance(steps, list):
        return "❌ 需要 steps 参数，格式: [{\"cmd\":\"命令名\",\"params\":{…}}]"

    results = []
    total = len(steps)
    for i, step in enumerate(steps, 1):
        cmd = step.get("cmd", "")
        step_params = step.get("params", {})
        desc = step.get("desc", cmd)
        wait = float(step.get("wait", 0.5))

        handler = COMMANDS.get(cmd)
        if not handler:
            results.append(f"  [{i}/{total}] ❌ 未知命令: {cmd}（跳过）")
            continue

        try:
            result = handler(step_params)
            results.append(f"  [{i}/{total}] ✅ {desc}")
            if isinstance(result, str) and len(result) > 200:
                results.append(f"     {result[:200]}...")
            elif isinstance(result, str):
                results.append(f"     {result}")
        except Exception as e:
            results.append(f"  [{i}/{total}] ❌ {desc} 失败: {e}")

        if wait > 0:
            import time as _t
            _t.sleep(wait)

    success = sum(1 for r in results if "✅" in r)
    return (
        f"📋 工作流完成（{success}/{total} 步成功）:\n" + "\n".join(results)
    )


# Windchill 操作名简写映射
_WINDCHILL_ALIASES = {
    "status": "windchill_server_status",
    "server": "windchill_server_status",
    "server_status": "windchill_server_status",
    "parts": "windchill_get_parts_list",
    "part": "windchill_query_by_number",
    "query_part": "windchill_query_by_number",
    "query_parts": "windchill_query_by_number",
    "bom": "windchill_query_bom",
    "query_bom": "windchill_query_bom",
    "documents": "windchill_query_documents",
    "docs": "windchill_query_documents",
    "users": "windchill_query_users",
    "user": "windchill_query_users",
    "groups": "windchill_query_groups",
    "workitems": "windchill_query_workitems",
    "tasks": "windchill_query_workitems",
    "cr": "windchill_query_change_requests",
    "change_requests": "windchill_query_change_requests",
    "co": "windchill_query_change_orders",
    "change_orders": "windchill_query_change_orders",
    "create_part": "windchill_create_part",
    "create_doc": "windchill_create_document",
    "create_cr": "windchill_create_cr",
    "create_co": "windchill_create_co",
    "approve": "windchill_approve_task",
    "reject": "windchill_reject_task",
    "logs": "windchill_query_logs",
    "view_log": "windchill_view_log",
    "viewlog": "windchill_view_log",
    "oracle": "windchill_server_oracle",
    "sql": "windchill_oracle_sql",
}


def cmd_windchill(params: dict) -> str:
    """桥接后端 Windchill 功能。
    操作名自动简写: status/parts/part/bom/users/tasks/cr/co/create/approve/reject...
    示例: windchill status | windchill part number=ABC | windchill bom number=ABC"""
    action = params.get("action", "") or params.get("keyword", "")
    if not action:
        return "❌ 需要 action 参数（如: status, parts, bom, users, tasks, sql 等）"

    # 简写 → 全名
    action_lower = action.lower().strip()
    if action_lower in _WINDCHILL_ALIASES:
        action = _WINDCHILL_ALIASES[action_lower]
    elif not action.startswith("windchill_"):
        action = f"windchill_{action}"

    params["action"] = action

    try:
        import httpx as _httpx
        backend_url = os.environ.get("KNOWAGENT_BACKEND", "http://localhost:8000")
        # 过滤掉内部参数；view_log 默认显示更多行
        if action == "windchill_view_log" and "max_lines" not in params:
            params["max_lines"] = "500"
        clean_params = {k: v for k, v in params.items() if k not in ("action", "keyword")}
        resp = _httpx.post(
            f"{backend_url}/api/agent/windchill",
            json={"action": action, "params": clean_params},
            timeout=60,
        )
        result = resp.json()
        if result.get("success"):
            data = result.get("data", "")
            return f"✅ Windchill {action} 成功:\n{data[:3000]}"
        else:
            return f"❌ Windchill {action} 失败: {result.get('error', '未知错误')}"
    except ImportError:
        return "❌ 需要 httpx 库: pip install httpx"
    except Exception as e:
        return f"❌ 桥接调用失败: {e}（请确认后端已启动: {backend_url}）"


COMMANDS = {
    "system_status": cmd_system_status,
    "mail_read": cmd_mail_read,
    "mail_master": cmd_mail_master,
    "mail_send": cmd_mail_send,
    "notification": cmd_notification,
    "file_list": cmd_file_list,
    "screenshot": cmd_screenshot,
    "screenshot_analyze": cmd_screenshot_analyze,
    "clipboard_read": cmd_clipboard_read,
    "clipboard_write": cmd_clipboard_write,
    "calendar": cmd_calendar,
    "music_play": cmd_music_play,
    "music_next": cmd_music_next,
    "music_volume": cmd_music_volume,
    "music_search": cmd_music_search,
    "music_search_online": cmd_music_search_online,
    "open_app": cmd_open_app,
    "open_url": cmd_open_url,
    "battery_status": cmd_battery_status,
    "wifi_status": cmd_wifi_status,
    "speak": cmd_speak,
    "keyboard_type": cmd_keyboard_type,
    "keyboard_press": cmd_keyboard_press,
    "ui_tree": cmd_ui_tree,
    "ui_find": cmd_ui_find,
    "ui_click": cmd_ui_click,
    "lock_screen": cmd_lock_screen,
    "reminder_add": cmd_reminder_add,
    "notes_list": cmd_notes_list,
    "contacts_search": cmd_contacts_search,
    "workflow_execute": cmd_workflow_execute,
    "windchill": cmd_windchill,
}


# ── WebSocket 客户端 ─────────────────────────────────────

class AgentClient:
    def __init__(self, server_url: str, user_id: str, on_status=None):
        self.server_url = server_url
        self.user_id = user_id
        self.on_status = on_status
        self.agent_id = None
        self._running = True

    def stop(self):
        self._running = False

    async def run(self):
        ws_url = self.server_url.replace("http://", "ws://").replace("https://", "wss://")
        ws_url = f"{ws_url}/ws/agent"

        while self._running:
            try:
                async with websockets.connect(ws_url) as ws:
                    self._set_status("已连接", True)
                    await ws.send(json.dumps({
                        "type": "register",
                        "info": {"system": f"macOS {platform.mac_ver()[0]}", "hostname": platform.node(),
                                 "user": self.user_id, "version": "1.0.0"},
                    }))
                    reg = json.loads(await ws.recv())
                    self.agent_id = reg.get("agent_id", "?")
                    self._set_status(f"Agent: {self.agent_id}", True)

                    async def heartbeat():
                        while self._running:
                            await asyncio.sleep(30)
                            try:
                                await ws.send(json.dumps({"type": "ping"}))
                            except Exception:
                                break
                    asyncio.create_task(heartbeat())

                    async for raw in ws:
                        data = json.loads(raw)
                        if data.get("type") != "command":
                            continue
                        cmd = data.get("cmd", "")
                        params = data.get("params", {})
                        cmd_id = data.get("id", "")
                        handler = COMMANDS.get(cmd)
                        if handler:
                            try:
                                result = handler(params)
                            except Exception as e:
                                result = f"❌ 命令执行异常: {e}"
                        else:
                            result = f"❌ 不支持的命令: {cmd}，支持: {', '.join(COMMANDS.keys())}"
                        await ws.send(json.dumps({
                            "type": "result", "id": cmd_id, "data": result
                        }, ensure_ascii=False))

            except websockets.ConnectionClosed:
                self._set_status("连接断开，重连中...", False)
            except ConnectionRefusedError:
                self._set_status("服务器未就绪", False)
                await asyncio.sleep(30)
            except Exception as e:
                self._set_status(f"错误: {str(e)[:30]}", False)
            await asyncio.sleep(10)

    def _set_status(self, text: str, connected: bool):
        if self.on_status:
            self.on_status(text, connected)
