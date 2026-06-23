"""Desktop Agent Bridge — WebSocket 管理桌面 Agent 连接和命令分发"""

import asyncio
import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

# 延迟导入 Windchill 工具（避免循环依赖）
_windchill_tools = None

def _get_windchill_tools():
    global _windchill_tools
    if _windchill_tools is None:
        from app.agent.tools import TOOL_MAP
        _windchill_tools = {k: v for k, v in TOOL_MAP.items() if k.startswith("windchill")}
    return _windchill_tools

logger = logging.getLogger("knowagent.agent_bridge")

router = APIRouter()


class AgentManager:
    """管理所有连接的桌面 Agent"""

    def __init__(self):
        self.agents: dict[str, dict[str, Any]] = {}
        self._pending: dict[str, asyncio.Future] = {}

    def register(self, agent_id: str, ws: WebSocket, info: dict) -> None:
        self.agents[agent_id] = {
            "ws": ws,
            "info": info,
            "status": "connected",
            "connected_at": None,
        }
        logger.info("Agent registered: %s (%s)", agent_id, info.get("system", "?"))

    def unregister(self, agent_id: str) -> None:
        self.agents.pop(agent_id, None)
        logger.info("Agent unregistered: %s", agent_id)

    def list_agents(self) -> list[dict[str, Any]]:
        return [
            {"agent_id": aid, **a["info"], "status": a["status"]}
            for aid, a in self.agents.items()
        ]

    async def send_command(self, agent_id: str, command: str, params: dict | None = None, timeout: int = 30) -> dict:
        """向指定 Agent 发送命令并等待结果"""
        agent = self.agents.get(agent_id)
        if not agent:
            return {"error": f"Agent {agent_id} 不在线"}
        ws = agent["ws"]
        cmd_id = str(uuid.uuid4())
        future = asyncio.get_event_loop().create_future()
        self._pending[cmd_id] = future

        try:
            await ws.send_json({
                "type": "command",
                "id": cmd_id,
                "cmd": command,
                "params": params or {},
            })
            result = await asyncio.wait_for(future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            return {"error": f"命令 {command} 执行超时"}
        finally:
            self._pending.pop(cmd_id, None)

    async def resolve_result(self, cmd_id: str, data: dict) -> None:
        future = self._pending.get(cmd_id)
        if future and not future.done():
            future.set_result(data)


agent_manager = AgentManager()


@router.websocket("/ws/agent")
async def agent_websocket(websocket: WebSocket):
    await websocket.accept()
    agent_id = None
    try:
        # 等待注册信息
        reg = await websocket.receive_json()
        if reg.get("type") != "register":
            await websocket.close(1008, "必须先注册")
            return

        agent_id = str(uuid.uuid4())[:8]
        agent_manager.register(agent_id, websocket, reg.get("info", {}))
        await websocket.send_json({"type": "registered", "agent_id": agent_id})

        # 持续接收消息
        while True:
            raw = await websocket.receive_json()
            msg_type = raw.get("type")

            if msg_type == "result":
                await agent_manager.resolve_result(raw.get("id", ""), raw.get("data", {}))
            elif msg_type == "event":
                logger.info("Agent %s event: %s", agent_id, raw.get("event"))
            elif msg_type == "pong":
                pass  # 心跳响应
            else:
                logger.debug("Agent %s unknown msg: %s", agent_id, raw)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error("Agent %s error: %s", agent_id, e)
    finally:
        if agent_id:
            agent_manager.unregister(agent_id)


@router.get("/api/agents")
async def list_agents():
    """列出所有已连接的桌面 Agent"""
    return {"agents": agent_manager.list_agents()}


@router.post("/api/agents/{agent_id}/command")
async def send_agent_command(agent_id: str, body: dict):
    """向指定 Agent 发送命令"""
    command = body.get("command", "")
    params = body.get("params", {})
    result = await agent_manager.send_command(agent_id, command, params)
    return result


class WindchillRequest(BaseModel):
    action: str
    params: dict = {}


@router.post("/api/agent/windchill")
async def windchill_bridge(req: WindchillRequest):
    """Mac Agent 桥接：通过后端执行 Windchill 工具"""
    tools = _get_windchill_tools()
    handler = tools.get(req.action)
    if not handler:
        actions = sorted(tools.keys())
        raise HTTPException(status_code=404,
            detail=f"未知 Windchill 操作: {req.action}，可用: {', '.join(actions[:10])}...")

    try:
        # Windchill 工具是同步函数，在线程池中执行
        import asyncio
        result = await asyncio.to_thread(handler, **req.params)
        return {"success": True, "action": req.action, "data": result}
    except Exception as e:
        return {"success": False, "action": req.action, "error": str(e)}
