"""Permission System — Deny-First 权限控制。

适配 FastAPI + 多用户企业后端：
- 每请求通过 Depends() 注入用户上下文
- Deny-First: 拒绝始终覆盖允许
- 基于角色的工具访问控制（Role-Based Access Control）

用法:
    from app.harness.permissions import get_permission_manager, PermissionMode

    # 在 chat.py 请求处理中:
    pm = get_permission_manager()
    pm.set_user(user_id=user_id, user_role=user_role)
    pm.set_mode(PermissionMode.NORMAL)

    # 在 execute_tools 中:
    result = pm.check("windchill_delete_part")
    if not result.allowed:
        return f"❌ {result.reason}"
"""

from __future__ import annotations

import enum
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .registry import ToolDef, PermissionLevel, TOOL_REGISTRY


class PermissionMode(str, enum.Enum):
    """权限模式 — 从严格到宽松。"""
    PLAN = "plan"                   # 所有操作需审批
    NORMAL = "normal"               # 标准交互（只读自动放行）
    ELEVATED = "elevated"           # 仅危险操作需确认
    TRUSTED = "trusted"             # 信任模式（默认放行）


@dataclass
class PermissionVerdict:
    """权限评估结果。"""
    allowed: bool
    reason: str = ""
    require_confirmation: bool = False


@dataclass
class PermissionRule:
    """一条权限规则。Deny 优先于 Allow。"""
    effect: str                    # "allow" | "deny"
    tool_pattern: str = "*"        # 工具名（支持 * 通配符）
    role: str = "*"                # 角色
    reason: str = ""


# ── 拒绝优先策略 ─────────────────────────────────────────


class DenyFirstPolicy:
    """拒绝优先策略评估器。"""

    def __init__(self):
        self._rules: list[PermissionRule] = []

    def add_rule(self, rule: PermissionRule) -> None:
        self._rules.append(rule)

    def evaluate(self, tool_name: str, role: str,
                 mode: PermissionMode) -> PermissionVerdict:
        # Step 1: Deny-first
        for rule in self._rules:
            if rule.effect != "deny":
                continue
            if not _match_pattern(rule.tool_pattern, tool_name):
                continue
            if rule.role != "*" and rule.role != role:
                continue
            return PermissionVerdict(allowed=False, reason=rule.reason)

        # Step 2: 按模式 + 权限级别评估
        tool = TOOL_REGISTRY.get(tool_name)
        if not tool:
            return PermissionVerdict(allowed=False, reason=f"工具 {tool_name} 未注册")

        # 按模式自动放行
        auto_allow_max = {
            PermissionMode.PLAN: -1,
            PermissionMode.NORMAL: PermissionLevel.READONLY.value,
            PermissionMode.ELEVATED: PermissionLevel.SENSITIVE.value,
            PermissionMode.TRUSTED: PermissionLevel.ADMIN.value,
        }
        max_level = auto_allow_max.get(mode, PermissionLevel.READONLY.value)

        if tool.permission.value <= max_level:
            return PermissionVerdict(allowed=True)

        if mode == PermissionMode.ELEVATED and not tool.dangerous:
            return PermissionVerdict(allowed=True)

        return PermissionVerdict(
            allowed=False,
            reason=f"需要审批: {tool_name} (权限: {tool.permission.name})",
            require_confirmation=True,
        )


# ── PermissionManager ────────────────────────────────────


class PermissionManager:
    """权限管理器 — 每请求一个实例。

    通过 FastAPI Depends() 注入，每个请求独立。
    """

    def __init__(self):
        self.policy = DenyFirstPolicy()
        self.mode: PermissionMode = PermissionMode.NORMAL
        self.user_id: str = ""
        self.user_role: str = ""
        self.request_id: str = ""

        # 内置规则：默认禁止危险操作
        self.policy.add_rule(PermissionRule(
            effect="deny", tool_pattern="windchill_system_*",
            reason="系统级 Windchill 操作需明确授权",
        ))
        self.policy.add_rule(PermissionRule(
            effect="deny", tool_pattern="windchill_oracle_backup",
            reason="Oracle 备份需明确授权",
        ))

    def set_user(self, user_id: str = "", user_role: str = "user") -> None:
        self.user_id = user_id
        self.user_role = user_role

    def set_mode(self, mode: PermissionMode | str) -> None:
        if isinstance(mode, str):
            mode = PermissionMode(mode)
        self.mode = mode

    def check(self, tool_name: str) -> PermissionVerdict:
        # 工具存在性
        tool = TOOL_REGISTRY.get(tool_name)
        if tool is None:
            return PermissionVerdict(allowed=False, reason=f"工具 {tool_name} 未注册")

        # 策略评估
        verdict = self.policy.evaluate(tool_name, self.user_role, self.mode)

        # 危险操作二次确认
        if verdict.allowed and tool.dangerous:
            if self.mode.value < PermissionMode.TRUSTED.value:
                return PermissionVerdict(
                    allowed=False,
                    reason=f"危险操作需要确认: {tool_name}",
                    require_confirmation=True,
                )

        return verdict

    def load_rules(self, path: str | Path) -> None:
        path = Path(path)
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text())
            self.policy._rules = []
            for r in data.get("rules", []):
                self.policy._rules.append(PermissionRule(**r))
            self.mode = PermissionMode(data.get("mode", "normal"))
        except Exception:
            pass


# ── FastAPI Depends 集成 ─────────────────────────────────


def get_permission_manager(request_id: str = "") -> PermissionManager:
    """创建每请求的 PermissionManager。通过 FastAPI Depends() 使用。
    async def chat(..., pm: PermissionManager = Depends(get_permission_manager)):
        pm.set_user(user_id="...", user_role="admin")
    """
    return PermissionManager()


def require_permission(tool_name: str) -> PermissionVerdict:
    """检查当前请求对工具的权限（用于 execute_tools）。"""
    pm = get_permission_manager()
    return pm.check(tool_name)


# ── 辅助 ─────────────────────────────────────────────────


def _match_pattern(pattern: str, name: str) -> bool:
    if pattern == "*":
        return True
    if "?" not in pattern and "*" not in pattern:
        return pattern == name
    import fnmatch
    return fnmatch.fnmatch(name, pattern)
