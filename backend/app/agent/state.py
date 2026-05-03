from typing import Annotated, Any

from langgraph.graph import add_messages
from typing_extensions import TypedDict


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    context: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    user_id: str | None
    user_role: str | None
