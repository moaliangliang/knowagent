"""Harness — Enterprise Agent 确定性基础设施层。

移植自 knowagent-personal 项目的 Harness 架构，适配 FastAPI + LangGraph 后端环境。

核心模块:
  registry.py       — ToolDef + @register_tool 装饰器（解决 DRY 问题）
  permissions.py    — Deny-First 权限系统 + FastAPI Depends() 集成
  events.py         — EventBus 审计日志 + 生命周期事件
  threat_detection.py — 提示注入扫描
"""

from .registry import (
    ToolDef,
    register_tool,
    unregister_tool,
    get_tool,
    list_tools,
    tool_definitions,
    TOOL_REGISTRY,
)
from .permissions import (
    PermissionManager,
    PermissionMode,
    PermissionLevel,
    DenyFirstPolicy,
    get_permission_manager,
    require_permission,
)
from .events import (
    EventBus,
    get_bus,
    AuditLogger,
)
from .threat_detection import (
    ThreatScanner,
    scan_input,
    ScanResult,
)

__all__ = [
    "ToolDef", "register_tool", "unregister_tool", "get_tool",
    "list_tools", "tool_definitions", "TOOL_REGISTRY",
    "PermissionManager", "PermissionMode", "PermissionLevel",
    "DenyFirstPolicy", "get_permission_manager", "require_permission",
    "EventBus", "get_bus", "AuditLogger",
    "ThreatScanner", "scan_input", "ScanResult",
]
