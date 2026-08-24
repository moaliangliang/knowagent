"""Tool Registry — DRY 工具定义系统。

解决 knowagent 后端的核心痛点：
- 旧: TOOL_MAP 字典 + get_tool_definitions() 硬编码 JSON → 两处维护
- 新: @register_tool 装饰器 → 一处定义，自动生成 Schema

适配后端特点:
- 工具签名: fn(**kwargs) → 自动从参数名提取 schema
  对比 personal: fn(params: dict) 手动提取
- OpenAI API 格式: 直接输出 DeepSeek 兼容的 tool schema
- LangChain 兼容: ToolDef.handler 可直接用于 TOOL_MAP
"""

from __future__ import annotations

import enum
import inspect
import json
from dataclasses import dataclass, field
from typing import Any, Callable, get_type_hints


class PermissionLevel(int, enum.Enum):
    """权限级别 — 数值越大权限要求越高。"""
    PUBLIC = 10         # 公开（知识检索、计算器）
    READONLY = 20       # 只读查询（查零件、查BOM）
    GENERAL = 30        # 常规操作（发邮件、通知）
    SENSITIVE = 40      # 敏感操作（审批任务、修改数据）
    PRIVILEGED = 50     # 特权操作（Oracle SQL、Worker控制）
    DANGEROUS = 60      # 危险操作（系统迁移、克隆、删除）
    ADMIN = 99          # 管理员


# ── ToolDef — 统一工具定义 ───────────────────────────────


@dataclass
class ToolDef:
    """统一工具定义。

    适配后端特点:
    - handler 签名: fn(**kwargs) 而非 personal 的 fn(params: dict)
    - schema 自动从函数签名生成
    """
    name: str
    handler: Callable
    description: str = ""
    permission: PermissionLevel = PermissionLevel.GENERAL
    category: str = "general"
    timeout: int = 60
    dangerous: bool = False
    # 用于 OpenAI tool definition
    parameters: dict = field(default_factory=lambda: {"type": "object", "properties": {}, "required": []})

    def __post_init__(self):
        if not self.description and self.handler.__doc__:
            self.description = self.handler.__doc__.strip().split("\n")[0]

    def to_openai_tool(self) -> dict:
        """生成 DeepSeek/OpenAI 兼容 tool definition。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def to_tool_map_entry(self) -> Callable:
        """生成兼容旧版 TOOL_MAP 的 handler。"""
        return self.handler


# ── Schema 自动生成 ──────────────────────────────────────


def _build_parameters(func: Callable) -> dict:
    """从函数签名自动生成 parameters schema。

    支持:
    - 基本类型: str → string, int → integer, float → number, bool → boolean
    - 默认值 → 非 required
    - 无默认值 → required
    - docstring 中 :param name: description → 参数描述
    """
    sig = inspect.signature(func)
    hints = get_type_hints(func) if hasattr(func, "__annotations__") else {}
    doc = inspect.getdoc(func) or ""

    # 从 docstring 提取参数描述
    param_descs = {}
    for line in doc.split("\n"):
        line = line.strip()
        if line.startswith(":param "):
            rest = line[7:]
            if ":" in rest:
                pname, pdesc = rest.split(":", 1)
                param_descs[pname.strip()] = pdesc.strip()
        elif line.startswith("Args:") or line.startswith("参数:"):
            continue

    _TYPE_MAP = {
        str: "string",
        int: "integer",
        float: "number",
        bool: "boolean",
        list: "array",
        dict: "object",
        type(None): "null",
    }

    properties = {}
    required = []

    for pname, param in sig.parameters.items():
        if pname in ("self", "cls", "args", "kwargs"):
            continue

        py_type = hints.get(pname, str)
        json_type = _TYPE_MAP.get(py_type, "string")

        prop = {"type": json_type}
        if pname in param_descs:
            prop["description"] = param_descs[pname]

        # 有默认值 → 非必需
        if param.default is inspect.Parameter.empty:
            required.append(pname)

        properties[pname] = prop

    return {
        "type": "object",
        "properties": properties,
        "required": required,
    }


# ── _infer_permission ────────────────────────────────────


def _infer_permission(name: str, func: Callable) -> PermissionLevel:
    """根据函数名推断权限级别。"""
    name_lower = name.lower()
    # 只读查询
    if any(kw in name_lower for kw in ("query", "get_", "search", "list", "retrieve", "status")):
        return PermissionLevel.READONLY
    # 只读知识检索
    if any(kw in name_lower for kw in ("knowledge_", "calculator", "web_search")):
        return PermissionLevel.PUBLIC
    # 创建/修改
    if any(kw in name_lower for kw in ("create_", "update_", "save_", "send_", "mail_send")):
        return PermissionLevel.SENSITIVE
    # 审批
    if any(kw in name_lower for kw in ("approve", "reject")):
        return PermissionLevel.SENSITIVE
    # 危险
    if any(kw in name_lower for kw in ("delete_", "remove_", "rehost", "clone", "backup", "restart", "shutdown", "stop_", "start_", "worker_control")):
        return PermissionLevel.DANGEROUS
    # Oracle SQL / 特权
    if any(kw in name_lower for kw in ("oracle_sql", "oracle_backup", "system_rehost", "system_clone")):
        return PermissionLevel.PRIVILEGED
    # 桌面代理
    if any(kw in name_lower for kw in ("desktop_agent",)):
        return PermissionLevel.SENSITIVE
    return PermissionLevel.GENERAL


# ── 注册表 ────────────────────────────────────────────────


class _ToolRegistry:
    """全局工具注册表。"""

    def __init__(self):
        self._tools: dict[str, ToolDef] = {}

    def register(self, tool: ToolDef) -> None:
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        self._tools.pop(name, None)

    def get(self, name: str) -> ToolDef | None:
        return self._tools.get(name)

    @property
    def count(self) -> int:
        return len(self._tools)

    @property
    def all(self) -> dict[str, ToolDef]:
        return dict(self._tools)


TOOL_REGISTRY = _ToolRegistry()


# ── 装饰器 ────────────────────────────────────────────────


def register_tool(
    name: str | None = None,
    *,
    permission: PermissionLevel | None = None,
    category: str = "general",
    timeout: int = 60,
    dangerous: bool = False,
):
    """装饰器：注册一个函数为工具，自动生成 schema。

    用法:
        @register_tool("windchill_query_parts", permission=PermissionLevel.READONLY)
        def windchill_query_parts(number: str, limit: int = 20) -> str:
            \"\"\"查询零件。:param number: 零件编号 :param limit: 返回数量\"\"\"
            ...

    参数说明:
        name: 工具名（默认函数名）
        permission: 权限级别（自动推断）
        category: 分类
        timeout: 执行超时（秒）
        dangerous: 是否危险操作
    """
    def decorator(func: Callable) -> Callable:
        tool_name = name or func.__name__
        perms = permission or _infer_permission(tool_name, func)
        params = _build_parameters(func)

        tool = ToolDef(
            name=tool_name,
            handler=func,
            description=func.__doc__ or "",
            permission=perms,
            category=category,
            timeout=timeout,
            dangerous=dangerous,
            parameters=params,
        )
        TOOL_REGISTRY.register(tool)
        return func
    return decorator


def unregister_tool(name: str) -> None:
    """卸载一个工具。"""
    TOOL_REGISTRY.unregister(name)


def get_tool(name: str) -> ToolDef | None:
    return TOOL_REGISTRY.get(name)


def list_tools(category: str | None = None) -> list[dict]:
    """列出工具（用于管理界面）。"""
    return [
        {"name": t.name, "category": t.category,
         "permission": t.permission.name, "description": t.description,
         "dangerous": t.dangerous}
        for t in TOOL_REGISTRY._tools.values()
        if not category or t.category == category
    ]


def tool_definitions() -> list[dict]:
    """生成 DeepSeek/OpenAI 兼容 tool definitions（替代旧 get_tool_definitions()）。"""
    return [t.to_openai_tool() for t in TOOL_REGISTRY._tools.values()]


def build_tool_map() -> dict[str, Callable]:
    """生成兼容旧版 TOOL_MAP 的字典。"""
    return {name: t.handler for name, t in TOOL_REGISTRY._tools.items()}


# ── 旧版迁移辅助 ─────────────────────────────────────────


def migrate_from_legacy(tool_map: dict[str, Callable],
                        descriptions: dict[str, str] | None = None) -> int:
    """从旧版 TOOL_MAP 批量迁移到注册表。返回迁移数量。"""
    count = 0
    for name, handler in tool_map.items():
        if TOOL_REGISTRY.get(name):
            continue
        perms = _infer_permission(name, handler)
        params = _build_parameters(handler)
        desc = (descriptions or {}).get(name, handler.__doc__ or "")
        tool = ToolDef(
            name=name,
            handler=handler,
            description=desc.strip().split("\n")[0] if desc else name,
            permission=perms,
            parameters=params,
        )
        TOOL_REGISTRY.register(tool)
        count += 1
    return count
