#!/usr/bin/env python3
"""
Mac Agent REPL — 本地交互终端，无需后端
直接输入命令或自然语言，控制你的 Mac

用法:
  python3 repl.py                 交互模式
  python3 repl.py <命令>          单条命令模式
  python3 repl.py music 周杰伦     快速搜索

示例:
  > system_status                  查看系统状态
  > music 周杰伦                   搜索并播放周杰伦
  > screenshot                     截屏
  > ocr                            截屏+文字识别
  > ui Music                       看 Music App 的 UI 树
  > workflow                       运行多步工作流
  > help                           帮助
  > exit                           退出
"""

import cmd
import json
import os
import readline
import re
import shlex
import shutil
import subprocess
import sys
import time

# ── DeepSeek 集成 ─────────────────────────────────────────

DEEPSEEK_API_KEY = ""
DEEPSEEK_MODEL = "deepseek-v4-flash"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"

# 尝试从 .env 读取
_env_keys = ["DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL"]
_env_vars = {
    "DEEPSEEK_API_KEY": None,
    "DEEPSEEK_MODEL": None,
    "DEEPSEEK_BASE_URL": None,
}
_env_files = [
    os.path.expanduser("~/.env"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"),
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend", ".env"),
]
for _ef in _env_files:
    _env_path = os.path.abspath(_ef)
    if os.path.exists(_env_path):
        try:
            with open(_env_path) as _f:
                for _line in _f:
                    _line = _line.strip()
                    for _key in _env_keys:
                        if _line.startswith(f"{_key}=") and _env_vars[_key] is None:
                            _env_vars[_key] = _line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    if all(v is not None for v in _env_vars.values()):
        break

# 环境变量优先
import os as _os_env
for _key in _env_keys:
    _val = _os_env.environ.get(_key)
    if _val:
        _env_vars[_key] = _val

if _env_vars["DEEPSEEK_API_KEY"]:
    DEEPSEEK_API_KEY = _env_vars["DEEPSEEK_API_KEY"]
if _env_vars["DEEPSEEK_MODEL"]:
    DEEPSEEK_MODEL = _env_vars["DEEPSEEK_MODEL"]
if _env_vars["DEEPSEEK_BASE_URL"]:
    DEEPSEEK_BASE_URL = _env_vars["DEEPSEEK_BASE_URL"]

# 确保能找到 agent_core
_AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _AGENT_DIR not in sys.path:
    sys.path.insert(0, _AGENT_DIR)

from agent_core import COMMANDS, cmd_system_status, cmd_music_search_online

# ── 颜色 ──────────────────────────────────────────────────

class Color:
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    BOLD = '\033[1m'
    DIM = '\033[2m'
    RESET = '\033[0m'
    CLEAR = '\033[2J\033[H'

    @staticmethod
    def ok(text): return f"{Color.GREEN}{text}{Color.RESET}"
    @staticmethod
    def info(text): return f"{Color.CYAN}{text}{Color.RESET}"
    @staticmethod
    def warn(text): return f"{Color.YELLOW}{text}{Color.RESET}"
    @staticmethod
    def err(text): return f"{Color.RED}{text}{Color.RESET}"
    @staticmethod
    def bold(text): return f"{Color.BOLD}{text}{Color.RESET}"
    @staticmethod
    def dim(text): return f"{Color.DIM}{text}{Color.RESET}"


# ── 自然语言解析器 ──────────────────────────────────────

# 关键词 → 命令映射
NL_RULES = [
    # 音乐
    (["播放", "听", "唱", "放", "music"], lambda kw: ("music_search_online", {"keyword": kw or "随机"})),
    # 搜索
    (["搜索", "搜", "find", "查找", "search"], lambda kw: ("music_search_online", {"keyword": kw}) if kw else ("help", {})),
    # 邮件-通用
    (["邮箱大师", "MailMaster", "mailmaster"], lambda kw: ("mail_master", {"limit": kw}) if kw and kw.isdigit() else ("mail_master", {"limit": "10"})),
    (["读邮件", "收件箱", "邮件", "mail", "收到"], lambda kw: (
        "mail_master", {"date": _parse_mail_date(kw), "limit": "30"}
    ) if _parse_mail_date(kw) else ("mail_master", {"limit": "10"})),
    # 系统
    (["系统", "状态", "status", "info", "system"], lambda _: ("system_status", {})),
    (["cpu", "内存", "磁盘", "性能"], lambda _: ("system_status", {})),
    (["电池", "电量", "battery"], lambda _: ("battery_status", {})),
    (["wifi", "网络", "无线"], lambda _: ("wifi_status", {})),
    # 截图
    (["截图", "屏幕", "screenshot", "ss", "截屏"], lambda kw: ("screenshot_analyze", {"region": kw}) if kw and kw.replace(",", "").isdigit() else ("screenshot", {})),
    (["ocr", "识别", "文字"], lambda _: ("screenshot_analyze", {})),
    # UI
    (["ui", "界面", "元素", "tree", "树"], lambda kw: ("ui_tree", {"app": kw}) if kw and not any(x in kw for x in ["点击","点一下","按"]) else ("ui_click", {"desc": kw}) if kw else ("help", {})),
    # 键盘
    (["输入", "打字", "key", "type"], lambda kw: ("keyboard_type", {"text": kw})),
    (["按", "press", "快捷键"], lambda kw: ("keyboard_press", {"key": kw})),
    # 通知
    (["通知", "提醒", "notify"], lambda kw: ("notification", {"text": kw}) if kw else ("notification", {"text": "Hello from Mac Agent!"})),
    # 文件
    (["文件", "目录", "ls", "dir"], lambda kw: ("file_list", {"path": kw or "~"})),
    # 日历/日程
    (["日历", "日程", "今天"], lambda _: ("calendar", {})),
    # 剪贴板
    (["剪贴板", "clipboard", "复制"], lambda _: ("clipboard_read", {})),
    # 锁屏
    (["锁屏", "锁定"], lambda _: ("lock_screen", {})),
    # 朗读
    (["朗读", "说", "speak", "say"], lambda kw: ("speak", {"text": kw or "你好"})),
    # 打开
    (["打开", "启动", "open"], lambda kw: ("open_app", {"name": kw}) if kw else ("help", {})),
    # Windchill
    (["windchill", "零件", "图纸", "BOM", "变更", "审批", "PLM"], lambda kw: ("windchill", {"action": kw}) if kw and not "=" in kw else ("help", {})),
    (["查零件", "查图纸", "查BOM", "查询"], lambda kw: ("windchill", {"action": "query_parts", "number": kw}) if kw else ("windchill", {"action": "list_parts"})),
    (["view_logs", "view_log", "看日志"], lambda kw: ("windchill", {"action": "view_log", "filename": kw}) if kw else ("windchill", {"action": "logs"})),
    # 工作流
    (["工作流", "workflow", "auto"], lambda _: None),  # handled separately
]


def _parse_mail_date(text: str) -> str:
    """解析邮件日期查询，如 '6月1号收到邮件' → 2026-06-01"""
    import re
    m = re.search(r'(\d+)\s*月\s*(\d+)\s*[号日]', text)
    if m:
        return f"2026-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    m = re.search(r'(\d+)\s*月', text)
    if m:
        return f"2026-{int(m.group(1)):02d}"
    return ""

# 工作流预设
WORKFLOW_PRESETS = {
    "系统报告": [
        {"cmd": "system_status", "desc": "检查系统"},
        {"cmd": "battery_status", "desc": "检查电池"},
        {"cmd": "wifi_status", "desc": "检查网络"},
        {"cmd": "calendar", "desc": "今日日程"},
    ],
    "音乐时光": [
        {"cmd": "music_search_online", "params": {"keyword": "经典"}, "desc": "播放经典"},
        {"cmd": "notification", "params": {"text": "音乐已开始播放"}, "desc": "通知"},
    ],
    "摸鱼预警": [
        {"cmd": "screenshot", "desc": "截屏"},
        {"cmd": "notification", "params": {"text": "注意! 老板来了!"}, "desc": "警告"},
    ],
}


def parse_natural(text: str):
    """将自然语言转为 (命令, 参数字典)"""
    text = text.strip()
    if not text:
        return None

    # 直接命令: system_status, music_play 等
    if text in COMMANDS:
        return (text, {})

    # 直接命令+参数: music_search_online keyword=周杰伦
    for cmd_name in COMMANDS:
        if text.startswith(cmd_name + " "):
            rest = text[len(cmd_name) + 1:].strip()
            params = {}
            # 解析 key=value 格式
            for part in shlex.split(rest):
                if "=" in part:
                    k, v = part.split("=", 1)
                    params[k] = v
                else:
                    # 单个参数: 默认 keyword
                    params["keyword"] = part
            return (cmd_name, params)

    # 工作流
    if "工作流" in text or "workflow" in text.lower():
        return ("_workflow", {})

    # 自然语言匹配
    for keywords, handler in NL_RULES:
        for kw in keywords:
            if kw in text.lower():
                # 提取关键词后的内容作为参数
                rest = text
                for k in keywords:
                    if k in rest.lower():
                        idx = rest.lower().find(k)
                        rest = (rest[:idx] + rest[idx + len(k):]).strip()
                if callable(handler):
                    result = handler(rest)
                    if result:
                        return result
                break

    return None


# ── 交互式 REPL ──────────────────────────────────────────

HISTORY_FILE = os.path.expanduser("~/.mac_agent_history")


class MacAgentREPL(cmd.Cmd):
    intro = (
        f"\n{Color.bold('🤖 Mac Agent REPL')}\n"
        f"{Color.dim('输入 help 查看帮助, exit 退出, 或直接说你想做什么')}\n"
        f"{Color.dim('例如: 播放周杰伦的歌 | 系统状态 | 截图 | 帮我看看屏幕')}\n"
    )
    prompt = f"{Color.info('› ')}"

    def __init__(self, interactive=True):
        super().__init__()
        self._last_output = ""
        self._interactive = interactive
        self._conv_history = []
        if interactive:
            try:
                readline.read_history_file(HISTORY_FILE)
            except (FileNotFoundError, PermissionError, OSError):
                pass
            try:
                readline.set_history_length(500)
            except Exception:
                pass

    def __del__(self):
        try:
            readline.write_history_file(HISTORY_FILE)
        except Exception:
            pass

    def default(self, line):
        if not line.strip():
            return
        self._process(line)

    def _process(self, text):
        start = time.time()

        # 1. 先尝试本地命令匹配（快速）
        result = parse_natural(text)
        if result:
            cmd_name, params = result
            # 特殊命令
            if cmd_name == "_workflow":
                self._show_workflows()
                return
            if cmd_name == "help":
                self.do_help("")
                return

            handler = COMMANDS.get(cmd_name)
            if handler:
                try:
                    output = handler(params)
                    elapsed = time.time() - start
                    self._last_output = output
                    if isinstance(output, str):
                        print(output)
                    else:
                        print(json.dumps(output, ensure_ascii=False, indent=2))
                    print(f"\n{Color.dim(f'⏱ {elapsed:.1f}s  {cmd_name}')}")
                except Exception as e:
                    print(f"{Color.err(f'❌ 执行失败: {e}')}")
                return

        # 2. 没匹配到命令 → 用 DeepSeek 对话（如果有 API Key）
        if DEEPSEEK_API_KEY:
            self._chat_with_deepseek(text, start)
        else:
            # 没有 API Key 时的回复
            self._local_chat(text)

    def _local_chat(self, text):
        """无 API Key 时的本地对话"""
        t = text.lower()
        if any(k in t for k in ["你是谁", "你叫什么", "what are you"]):
            print(f"{Color.bold('🤖 Mac Agent')} — 你的 Mac 桌面 AI 助手")
            print(f"{Color.dim('可以控制音乐、截图、OCR识别、UI自动化、查看系统状态等')}")
        elif any(k in t for k in ["能力", "能做什么", "功能", "capabilities"]):
            print(f"{Color.bold('📋 我具备 30 个命令:')}")
            cols = 3
            names = sorted(COMMANDS.keys())
            for i in range(0, len(names), cols):
                row = names[i:i+cols]
                print(f"  {Color.info('  '.join(f'{n:25s}' for n in row))}")
            print(f"\n{Color.dim('也可以直接说: 播放周杰伦的歌 / 系统状态 / 截图 / 帮助')}")
        elif any(k in t for k in ["大模型", "模型", "ai", "llm"]):
            print(f"{Color.bold('🧠 AI 引擎:')}")
            print(f"  对话: {'DeepSeek (已配置)' if DEEPSEEK_API_KEY else '本地规则匹配'}")
            print(f"  命令执行: 本地离线 (30个内置命令)")
            print(f"  OCR: macOS 原生 Vision 框架")
            print(f"  UI 自动化: Swift AX API")
        elif any(k in t for k in ["后端", "架构", "backend", "怎么工作"]):
            print(f"{Color.bold('🏗 架构:')}")
            print(f"  独立模式: REPL → agent_core.py → 30个命令 → 系统调用")
            print(f"  联网模式: 聊天窗口 → 后端(DeepSeek) → WebSocket → Mac Agent")
            print(f"  当前为独立模式，完全离线运行")
        else:
            print(f"{Color.warn('🤔 没理解你的意思')}")
            print(f"{Color.dim('试试直接说命令: 播放周杰伦的歌 / 系统状态 / 截图 / 帮助')}")
            print(f"{Color.dim('或者配置 DeepSeek API Key 获得 AI 对话能力')}")

    def _chat_with_deepseek(self, text, start):
        """用 DeepSeek 对话"""
        if not DEEPSEEK_API_KEY:
            self._local_chat(text)
            return

        try:
            import urllib.request as _req
            import urllib.error as _err

            # 构建消息
            self._conv_history.append({"role": "user", "content": text})

            system_prompt = f"""你是 Mac Agent，一个 Mac 桌面 AI 助手。
你有 30 个本地命令可以执行，命令列表: {', '.join(sorted(COMMANDS.keys()))}。

当用户想执行操作时，用以下格式返回:
!命令名 参数名=参数值

例如:
- 用户说"播放周杰伦的歌" → !music_search_online keyword=周杰伦
- 用户说"截屏" → !screenshot
- 用户说"系统状态" → !system_status
- 用户说"通知我hello" → !notification text=hello

如果是普通对话（问候、你是谁、闲聊等），直接友好回复即可。
回复要简洁，用中文。"""

            messages = [{"role": "system", "content": system_prompt}]
            # 保留最近 10 轮对话
            messages.extend(self._conv_history[-20:])

            payload = json.dumps({
                "model": DEEPSEEK_MODEL,
                "messages": messages,
                "max_tokens": 500,
                "temperature": 0.7,
            }).encode()

            req = _req.Request(
                f"{DEEPSEEK_BASE_URL}/chat/completions",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                },
                method="POST",
            )

            resp = _req.urlopen(req, timeout=15)
            result = json.loads(resp.read())
            reply = result["choices"][0]["message"]["content"].strip()

            # 记录对话历史
            self._conv_history.append({"role": "assistant", "content": reply})

            # 检查是否有命令要执行
            cmd_match = re.search(r'^!(\w+)\s*(.*)', reply, re.MULTILINE)
            if cmd_match:
                cmd_name = cmd_match.group(1)
                params_str = cmd_match.group(2).strip()
                params = {}
                for p in shlex.split(params_str):
                    if "=" in p:
                        k, v = p.split("=", 1)
                        params[k] = v

                # 先输出 AI 回复（去掉命令部分）
                reply_clean = re.sub(r'!(\w+\s*.*?)(\n|$)', '', reply).strip()
                if reply_clean:
                    print(f"{Color.dim(reply_clean)}")

                # 执行命令
                handler = COMMANDS.get(cmd_name)
                if handler:
                    try:
                        output = handler(params)
                        elapsed = time.time() - start
                        self._last_output = output
                        if isinstance(output, str):
                            print(output)
                        else:
                            print(json.dumps(output, ensure_ascii=False, indent=2))
                        print(f"\n{Color.dim(f'⏱ {elapsed:.1f}s  {cmd_name}')}")
                    except Exception as e:
                        print(f"{Color.err(f'❌ {e}')}")
                else:
                    print(f"{Color.err(f'❌ 未知命令: {cmd_name}')}")
            else:
                # 纯对话回复
                elapsed = time.time() - start
                print(reply)
                print(f"\n{Color.dim(f'⏱ {elapsed:.1f}s')}")

        except urllib.error.HTTPError as e:
            self._conv_history.pop()  # 移除失败的用户消息
            print(f"{Color.err(f'❌ API 错误: {e.code} {e.reason}')}")
            if e.code == 401:
                print(f"{Color.dim('请检查 DEEPSEEK_API_KEY 是否正确')}")
            self._local_chat(text)
        except urllib.error.URLError as e:
            self._conv_history.pop()
            print(f"{Color.err(f'❌ 网络错误: {e.reason}')}")
            print(f"{Color.dim('使用本地模式回复...')}")
            self._local_chat(text)
        except Exception as e:
            self._conv_history.pop()
            print(f"{Color.err(f'❌ 对话失败: {e}')}")
            self._local_chat(text)

    # ── 命令补全 ──────────────────────────────────────────

    def completenames(self, text, *ignored):
        """Tab 补全命令名"""
        return [f"{name} " for name in COMMANDS if name.startswith(text)]

    def completedefault(self, text, line, begidx, endidx):
        """参数补全"""
        return []

    # ── 内置命令 ──────────────────────────────────────────

    def do_help(self, arg):
        """显示帮助"""
        print(f"\n{Color.bold('📖 Mac Agent 使用帮助')}")
        print(f"{Color.dim('=' * 50)}")
        print(f"\n{Color.bold('自然语言示例:')}")
        examples = [
            ("播放周杰伦的歌", "搜索 Apple Music 并播放"),
            ("帮我看看系统状态", "查 CPU/内存/磁盘/网络"),
            ("截个屏", "截屏"),
            ("看看屏幕上有什么字", "截屏+OCR 识别文字"),
            ("打开 Music 的界面结构", "查看 Music App 的 UI 树"),
            ("输入 hello world", "模拟键盘打字"),
            ("提醒我十分钟后开会", "发送通知"),
            ("查看今天的日程", "读取日历"),
            ("锁屏", "锁定屏幕"),
            ("工作流", "运行预设的多步工作流"),
        ]
        for cmd, desc in examples:
            print(f"  {Color.info(cmd + ' ' * (20 - len(cmd)))} {Color.dim(desc)}")

        print(f"\n{Color.bold('直接命令:')}")
        cols = 3
        names = sorted(COMMANDS.keys())
        for i in range(0, len(names), cols):
            row = names[i:i+cols]
            print(f"  {Color.info('  '.join(f'{n:25s}' for n in row))}")

        print(f"\n{Color.bold('命令+参数:')}")
        print(f"  {Color.dim('music_search_online keyword=周杰伦')}")
        print(f"  {Color.dim('file_list path=/Applications')}")
        print(f"  {Color.dim('ui_tree app=Music')}")
        print(f"  {Color.dim('keyboard_type text=你好世界')}")
        print(f"  {Color.dim('screenshot_analyze region=100,200,800,600')}")

        print(f"\n{Color.bold('Windchill 命令（桥接后端）:')}")
        print(f"  {Color.dim('windchill status')}             服务器状态")
        print(f"  {Color.dim('windchill parts')}              查零件列表")
        print(f"  {Color.dim('windchill part number=xxx')}    查单个零件")
        print(f"  {Color.dim('windchill bom number=xxx')}     查 BOM")
        print(f"  {Color.dim('windchill users')}              用户列表")
        print(f"  {Color.dim('windchill tasks')}              待办任务")
        print(f"  {Color.dim('windchill approve task_id=123')} 审批任务")
        print(f"  {Color.dim('windchill logs')}               查看日志列表")
        print(f"  {Color.dim('windchill view_log filename=xxx')} 查看日志内容")
        print(f"  {Color.dim('windchill sql sql=...')}        Oracle 查询")
        print(f"  {Color.dim('可用简写: status/parts/bom/users/tasks/cr/co/approve/reject/sql')}")

    def do_exit(self, arg):
        """退出"""
        print(f"\n{Color.dim('👋 再见!')}")
        sys.exit(0)

    def do_quit(self, arg):
        """退出"""
        self.do_exit(arg)

    def do_clear(self, arg):
        """清屏"""
        print(Color.CLEAR, end='')

    def do_workflow(self, arg):
        """运行预设工作流"""
        self._show_workflows()

    def do_history(self, arg):
        """查看命令历史"""
        n = readline.get_current_history_length()
        start = max(0, n - int(arg or 20))
        for i in range(start, n):
            print(f"  {i}: {readline.get_history_item(i)}")

    # ── 工作流 ────────────────────────────────────────────

    def _show_workflows(self):
        print(f"\n{Color.bold('📋 预设工作流:')}")
        wf_names = list(WORKFLOW_PRESETS.keys())
        for i, name in enumerate(wf_names, 1):
            steps = WORKFLOW_PRESETS[name]
            desc = " → ".join(s["desc"] for s in steps)
            print(f"  {i}. {Color.info(name)}: {Color.dim(desc)}")

        try:
            choice = input(f"\n{Color.info('选择工作流 (1-')}{len(wf_names)}{Color.info(') 或回车取消: ')}")
            if choice.isdigit() and 1 <= int(choice) <= len(wf_names):
                name = wf_names[int(choice) - 1]
                self._run_workflow(WORKFLOW_PRESETS[name])
        except (EOFError, KeyboardInterrupt):
            print()

    def _run_workflow(self, steps):
        print(f"\n{Color.bold('▶️ 执行工作流')}")
        total = len(steps)
        results = []
        for i, step in enumerate(steps, 1):
            cmd_name = step["cmd"]
            params = step.get("params", {})
            desc = step.get("desc", cmd_name)
            handler = COMMANDS.get(cmd_name)

            print(f"  [{i}/{total}] {Color.info(desc)}... ", end="", flush=True)
            if handler:
                try:
                    output = handler(params)
                    results.append(output)
                    print(f"{Color.ok('✅')}")
                    if isinstance(output, str) and len(output) > 100:
                        for l in output.split('\n')[:3]:
                            print(f"    {Color.dim(l[:80])}")
                except Exception as e:
                    print(f"{Color.err(f'❌ {e}')}")
                    results.append(f"❌ {e}")
            else:
                print(f"{Color.err('❌ 未知命令')}")
            time.sleep(0.3)

        success = sum(1 for r in results if not isinstance(r, str) or not r.startswith("❌"))
        print(f"\n{Color.bold(f'📊 工作流完成: {success}/{total} 步成功')}")


# ── 单条命令模式 ──────────────────────────────────────────

def single_command(text):
    """执行单条命令或对话"""
    # 先试命令匹配
    result = parse_natural(text)
    if result:
        cmd_name, params = result
        if cmd_name == "help":
            _show_help_simple()
            return
        handler = COMMANDS.get(cmd_name)
        if handler:
            try:
                output = handler(params)
                if isinstance(output, str):
                    print(output)
                else:
                    print(json.dumps(output, ensure_ascii=False, indent=2))
            except Exception as e:
                print(f"❌ {e}")
            return

    # 没匹配到命令 → 对话（DeepSeek 或本地）
    if DEEPSEEK_API_KEY:
        _chat_single(text)
    else:
        _chat_local_single(text)


def _show_help_simple():
    print(f"\n{Color.bold('📖 Mac Agent 命令列表:')}")
    cols = 3
    names = sorted(COMMANDS.keys())
    for i in range(0, len(names), cols):
        row = names[i:i+cols]
        print(f"  {'  '.join(f'{n:25s}' for n in row)}")
    print(f"\n{Color.dim('自然语言示例: 播放周杰伦的歌 | 系统状态 | 截图 | 通知 下午开会')}")
    print(f"{Color.dim('Windchill: windchill status | windchill parts | windchill bom number=xxx')}")


def _chat_local_single(text):
    """单命令模式下的本地对话回复"""
    t = text.lower()
    if any(k in t for k in ["你是谁", "你叫什么", "what are you"]):
        print(f"🤖 Mac Agent — Mac 桌面 AI 助手，可控制音乐、截图、OCR、UI 自动化等")
    elif any(k in t for k in ["能力", "能做什么", "功能"]):
        print(f"📋 {len(COMMANDS)} 个命令: {', '.join(sorted(COMMANDS.keys()))}")
    elif any(k in t for k in ["大模型", "模型", "ai"]):
        print(f"🧠 对话: {'DeepSeek (已配置)' if DEEPSEEK_API_KEY else '本地规则'} | 命令: 本地离线 | OCR: Vision | UI: Swift AX")
    elif any(k in t for k in ["后端", "架构"]):
        print(f"🏗 独立模式: REPL→命令引擎→系统调用 | 联网模式: 聊天窗口→后端→WebSocket→Agent")
    else:
        print(f"🤔 试试直接说命令，如: 播放周杰伦的歌 / 系统状态 / 截图")
        print(f"{Color.dim('或: python3 repl.py help 查看全部命令')}")


def _chat_single(text):
    """单命令模式用 DeepSeek 对话"""
    import urllib.request as _req, urllib.error as _err
    try:
        payload = json.dumps({
            "model": DEEPSEEK_MODEL,
            "messages": [
                {"role": "system", "content": f"你是 Mac Agent。用户可能说命令或闲聊。如果是命令执行意图，用 !命令名 参数=值 格式回复。可用命令: {', '.join(sorted(COMMANDS.keys()))}。如果是闲聊直接回复。"},
                {"role": "user", "content": text},
            ],
            "max_tokens": 300,
        }).encode()
        req = _req.Request(f"{DEEPSEEK_BASE_URL}/chat/completions", data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {DEEPSEEK_API_KEY}"},
            method="POST")
        resp = _req.urlopen(req, timeout=15)
        result = json.loads(resp.read())
        reply = result["choices"][0]["message"]["content"].strip()

        cmd_match = re.search(r'^!(\w+)\s*(.*)', reply, re.MULTILINE)
        if cmd_match:
            cmd_name = cmd_match.group(1)
            params_str = cmd_match.group(2).strip()
            params = {}
            for p in shlex.split(params_str):
                if "=" in p:
                    k, v = p.split("=", 1)
                    params[k] = v
            handler = COMMANDS.get(cmd_name)
            if handler:
                output = handler(params)
                print(output if isinstance(output, str) else json.dumps(output, ensure_ascii=False, indent=2))
            else:
                print(f"❌ 未知命令: {cmd_name}")
        else:
            print(reply)
    except _err.HTTPError as e:
        _chat_local_single(text)
    except Exception as e:
        _chat_local_single(text)


# ── 入口 ──────────────────────────────────────────────────

def main():
    # 单条命令模式（不显示 banner）
    if len(sys.argv) > 1:
        single_command(" ".join(sys.argv[1:]))
        return

    # 交互模式
    print(f"{Color.CLEAR}", end="")
    print(f"{Color.CYAN}{'╔' + '═' * 50 + '╗'}{Color.RESET}")
    print(f"{Color.CYAN}║{Color.RESET}  {Color.bold('Mac Agent')} {Color.dim('v1.0')}                      {Color.CYAN}║{Color.RESET}")
    print(f"{Color.CYAN}║{Color.RESET}  {Color.dim('30 个命令 · 离线运行 · 自然语言')}     {Color.CYAN}║{Color.RESET}")
    print(f"{Color.CYAN}{'╚' + '═' * 50 + '╝'}{Color.RESET}")
    print()

    ax_bin = os.path.join(_AGENT_DIR, "ax_inspector")
    ocr_bin = os.path.join(_AGENT_DIR, "screen_ocr")
    if os.path.exists(ax_bin) and os.path.exists(ocr_bin):
        print(f"  {Color.ok('✓')} Swift 工具就绪")
    else:
        print(f"  {Color.warn('⚠')} Swift 工具编译中 (首次运行)...")
    print()

    try:
        MacAgentREPL().cmdloop()
    except KeyboardInterrupt:
        print(f"\n{Color.dim('👋 再见!')}")


if __name__ == "__main__":
    main()
