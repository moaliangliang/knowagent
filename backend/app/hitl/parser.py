"""审批回复解析器。

解析用户在对话中的自然语言回复，判断是否为审批操作。
支持：
  - 批准：确认执行、批准、同意、确认、执行、ok、好的
  - 拒绝：拒绝、取消、驳回、不同意、不要、停止
  - 指定审批：在回复中包含 request_id（如 req_abc123）
"""

from __future__ import annotations

import re
from typing import Literal

# ── 关键词匹配 ──

APPROVE_KEYWORDS = [
    "确认执行", "批准执行",
    "同意执行",
    "approve",
]

REJECT_KEYWORDS = [
    "拒绝执行", "取消执行",
    "驳回", "取消操作",
    "reject",
]


def parse_approval_response(message: str) -> dict | None:
    """解析用户消息是否为审批回复。

    Args:
        message: 用户输入的消息文本

    Returns:
        {"action": "approve"|"reject", "request_id": str|None}
        如果不是审批回复则返回 None
    """
    if not message or not message.strip():
        return None

    msg = message.strip()

    # 审批回复通常简短（少于20字），长消息不走审批流程
    if len(msg) > 20:
        return None

    # 提取 request_id（格式: req_xxxxxxxxxxxx）
    req_match = re.search(r'req_[a-z0-9]{12}', msg)
    request_id = req_match.group(0) if req_match else None

    # 检查是否为批准回复
    for kw in APPROVE_KEYWORDS:
        if kw in msg:
            return {"action": "approve", "request_id": request_id}

    # 检查是否为拒绝回复
    for kw in REJECT_KEYWORDS:
        if kw in msg:
            return {"action": "reject", "request_id": request_id}

    return None


def format_approval_prompt(request_id: str, display_name: str, preview: str,
                           irreversible: bool = False) -> str:
    """生成对话中的审批提示文本。

    Args:
        request_id: 审批请求ID
        display_name: 操作显示名（如"创建物料"）
        preview: 操作预览文本
        irreversible: 是否不可逆操作

    Returns:
        格式化的审批提示
    """
    lines = [
        "⏳ **需要审批确认**\n",
        preview,
        "",
    ]

    if irreversible:
        lines.append("🔴 **此操作不可逆**，请仔细确认。\n")

    lines.extend([
        f"审批ID: `{request_id}`",
        "",
        "请回复以下指令之一：",
        "- **确认执行** — 批准并执行此操作",
        "- **拒绝** — 取消此操作",
        "",
        "⏰ 15 分钟后自动超时驳回",
    ])

    return "\n".join(lines)


def format_approval_result(action: Literal["approved", "rejected", "expired"],
                           tool_display_name: str) -> str:
    """生成审批结果的反馈文本。"""
    messages = {
        "approved": f"✅ 已批准「{tool_display_name}」，正在执行...",
        "rejected": f"❌ 已拒绝「{tool_display_name}」",
        "expired": f"⏰ 审批超时，「{tool_display_name}」已自动驳回",
    }
    return messages.get(action, f"操作「{tool_display_name}」状态: {action}")
