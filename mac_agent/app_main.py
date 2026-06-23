#!/usr/bin/env python3
"""KnowAgent Mac Desktop Agent - Dock + Menu Bar"""

import asyncio, json, os, platform, queue, sys, threading, rumps
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_core import AgentClient

CONFIG_FILE = os.path.expanduser("~/.knowagent_agent.json")

def load_config():
    try:
        with open(CONFIG_FILE) as f: return json.load(f)
    except: return {"server": "http://localhost:8000", "user": platform.node()}

def save_config(c):
    with open(CONFIG_FILE, "w") as f: json.dump(c, f, indent=2)

class KnowAgentApp(rumps.App):
    def __init__(self):
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "KnowAgent.icns")
        super().__init__("KnowAgent 知行", icon=icon_path if os.path.exists(icon_path) else None)
        self.config = load_config()
        self.q = queue.Queue()
        self.agent = AgentClient(self.config.get("server","http://localhost:8000"), self.config.get("user",platform.node()), lambda t, c: self.q.put((t,c)))
        self.status_item = rumps.MenuItem("● 启动中...")
        self.menu = [self.status_item, None, rumps.MenuItem("设置服务器...", self._edit), rumps.MenuItem("重启连接", self._reconnect), None, rumps.MenuItem("退出", self._quit)]
        rumps.Timer(self._tick, 1).start()
        threading.Thread(target=self._run, daemon=True).start()

    def _tick(self, _):
        try:
            while True:
                t, c = self.q.get_nowait()
                self.status_item.title = f"{'✅' if c else '❌'} {t}"
        except queue.Empty: pass

    def _run(self):
        asyncio.run(self.agent.run())

    def _edit(self, _):
        r = rumps.Window("服务器地址:", "KnowAgent", default_text=self.config.get("server","")).run()
        if r.clicked and r.text.strip():
            self.config["server"] = r.text.strip()
            save_config(self.config)
            self._reconnect(None)

    def _reconnect(self, _):
        self.agent.stop()
        self.agent = AgentClient(self.config.get("server","http://localhost:8000"), self.config.get("user",platform.node()), lambda t, c: self.q.put((t,c)))
        threading.Thread(target=self._run, daemon=True).start()

    def _quit(self, _):
        self.agent.stop(); rumps.quit_application()

if __name__ == "__main__":
    app = KnowAgentApp()
    print("KnowAgent 知行 已启动，请在菜单栏查看图标")
    app.run()
