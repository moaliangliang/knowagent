#!/usr/bin/env python3
"""Mac Desktop Agent — 连接 KnowAgent Server 并执行本地命令（全部命令返回 str）"""

import asyncio
import json
import os
import platform
import subprocess
import sys
import time

import psutil

from agent_core import (
    cmd_music_play, cmd_music_next, cmd_music_volume, cmd_music_search, cmd_music_search_online,
    cmd_open_app, cmd_open_url, cmd_battery_status, cmd_wifi_status, cmd_speak,
    cmd_keyboard_type, cmd_keyboard_press,
    cmd_ui_tree, cmd_ui_find, cmd_ui_click, cmd_screenshot_analyze,
    cmd_workflow_execute, cmd_mail_master, cmd_windchill,
    cmd_lock_screen, cmd_reminder_add, cmd_notes_list, cmd_contacts_search,
)

try:
    import websockets
except ImportError:
    print("请先安装依赖: pip install -r requirements.txt")
    sys.exit(1)


# ── 工具函数 ─────────────────────────────────────────────

def _run_osa(script: str) -> str:
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=30)
    return r.stdout.strip()


# ── 命令处理器（全部返回 str）───────────────────────────

def cmd_system_status(params: dict) -> str:
    cpu = psutil.cpu_percent(interval=1)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    net = psutil.net_io_counters()
    uptime = int(time.time() - psutil.boot_time())
    days = uptime // 86400
    hours = (uptime % 86400) // 3600
    return (
        f"📋 系统状态 —— {platform.node()} (macOS {platform.mac_ver()[0]})\n"
        f"  🖥 CPU: {cpu}%\n"
        f"  🧠 内存: {mem.used/1024**3:.1f}/{mem.total/1024**3:.1f} GB ({mem.percent}%)\n"
        f"  💾 磁盘: {disk.free/1024**3:.1f}/{disk.total/1024**3:.1f} GB 空闲\n"
        f"  🌐 网络: ↑{net.bytes_sent/1024/1024:.1f}MB ↓{net.bytes_recv/1024/1024:.1f}MB\n"
        f"  ⏱ 运行: {days}天{hours}小时\n"
        f"  🔄 进程: {len(psutil.pids())}"
    )


def cmd_mail_read(params: dict) -> str:
    limit = params.get("limit", 10)
    script = f"""
    tell application "Mail"
        set output to ""; set msgs to messages of inbox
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
    return f"📋 收件箱（最近{limit}封）:\n{result}" if result else "📭 收件箱为空"


def cmd_mail_send(params: dict) -> str:
    to = params.get("to", "")
    subject = params.get("subject", "")
    body = params.get("body", "")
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
    except subprocess.TimeoutExpired:
        return "❌ 发送超时"
    except Exception as e:
        return f"❌ 发送失败: {e}"


def cmd_notification(params: dict) -> str:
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
    save_path = params.get("save_path", f"/tmp/knowagent_screenshot_{int(time.time())}.png")
    r = subprocess.run(["screencapture", "-x", save_path], capture_output=True, timeout=10)
    if r.returncode == 0 and os.path.exists(save_path):
        return f"✅ 截屏已保存: {save_path} ({os.path.getsize(save_path)/1024:.1f}KB)"
    return "❌ 截屏失败"


def cmd_clipboard_read(params: dict) -> str:
    r = subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5)
    text = r.stdout.strip()
    if not text:
        return "📋 剪贴板为空"
    if len(text) > 1000:
        return f"📋 剪贴板内容（前1000字）:\n{text[:1000]}...\n（共{len(text)}字符）"
    return f"📋 剪贴板内容:\n{text}"


def cmd_clipboard_write(params: dict) -> str:
    text = params.get("text", "")
    if not text:
        return "❌ 需要 text 参数"
    subprocess.run(["pbcopy"], input=text, text=True, timeout=5)
    return f"✅ 已写入剪贴板（{len(text)}字符）"


def cmd_calendar(params: dict) -> str:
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


# ── 命令注册表 ───────────────────────────────────────────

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

async def heartbeat(ws):
    while True:
        await asyncio.sleep(30)
        try:
            await ws.send(json.dumps({"type": "ping"}))
        except Exception:
            break


async def run_agent(server_url: str, user_id: str):
    ws_url = server_url.replace("http://", "ws://").replace("https://", "wss://")
    ws_url = f"{ws_url}/ws/agent"

    while True:
        try:
            async with websockets.connect(ws_url) as ws:
                print(f"✅ 已连接: {ws_url}")
                await ws.send(json.dumps({
                    "type": "register",
                    "info": {
                        "system": f"macOS {platform.mac_ver()[0]}",
                        "hostname": platform.node(),
                        "user": user_id,
                        "version": "1.0.0",
                    },
                }))
                reg = await ws.recv()
                reg_data = json.loads(reg)
                agent_id = reg_data.get("agent_id", "?")
                print(f"   Agent ID: {agent_id}")

                asyncio.create_task(heartbeat(ws))

                async for raw in ws:
                    data = json.loads(raw)
                    if data.get("type") == "command":
                        cmd = data.get("cmd", "")
                        params = data.get("params", {})
                        cmd_id = data.get("id", "")
                        print(f"📩 收到命令: {cmd} {json.dumps(params)[:80]}")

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
                        print(f"📤 命令完成: {cmd}")

        except websockets.ConnectionClosed:
            print("⚠️ 连接断开，10 秒后重连...")
        except ConnectionRefusedError:
            print("⚠️ 服务器未就绪，30 秒后重试...")
            await asyncio.sleep(30)
        except Exception as e:
            print(f"⚠️ 错误: {e}，10 秒后重连...")

        await asyncio.sleep(10)


# ── 入口 ─────────────────────────────────────────────────

if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
    print = lambda *a, **kw: __builtins__.print(*a, **kw, flush=True)
    import argparse

    parser = argparse.ArgumentParser(description="KnowAgent Mac Desktop Agent")
    parser.add_argument("--server", default="http://localhost:8000", help="KnowAgent 服务器地址")
    parser.add_argument("--user", default=platform.node(), help="用户名标识")
    args = parser.parse_args()

    print(f"🚀 KnowAgent Mac Desktop Agent")
    print(f"   服务器: {args.server}")
    print(f"   用户:   {args.user}")
    print(f"   系统:   macOS {platform.mac_ver()[0]}")
    print(f"   命令:   {', '.join(COMMANDS.keys())}")
    print()

    asyncio.run(run_agent(args.server, args.user))
