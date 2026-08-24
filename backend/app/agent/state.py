"""Agent 状态定义。"""

from typing import Annotated, Any

from langgraph.graph import add_messages
from typing_extensions import TypedDict


class AgentState(TypedDict):
    """Agent 运行时状态。

    扩展字段:
        pending_approval: 当前待审批的操作（如果 Agent 正在等待审批则不继续执行）
    """
    messages: Annotated[list, add_messages]
    context: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    user_id: str | None
    user_role: str | None
    conversation_id: str | None  # 当前对话ID（用于 HITL 溯源）
    # ── HITL: 待审批操作 ──
    pending_approval: dict | None  # 非空时 Agent 进入等待审批状态
