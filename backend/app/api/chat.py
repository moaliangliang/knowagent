import json
import uuid

from fastapi import APIRouter, Depends
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import agent_graph
from app.auth.deps import require_auth
from app.db.models import Conversation, Message
from app.db.session import get_db

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


@router.post("/chat")
async def chat(
    request: ChatRequest,
    db: Session = Depends(get_db),
    _user: dict = Depends(require_auth),
):
    conv_id = request.conversation_id or str(uuid.uuid4())

    async def event_generator():
        try:
            conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
            if not conv:
                conv = Conversation(id=conv_id, title=request.message[:50])
                db.add(conv)
                db.commit()

            msg = Message(conversation_id=conv_id, role="user", content=request.message)
            db.add(msg)
            db.commit()

            # Load conversation history (keep last 50 messages for context)
            MAX_HISTORY_MESSAGES = 50
            history = (
                db.query(Message)
                .filter(Message.conversation_id == conv_id)
                .order_by(Message.created_at.desc())
                .limit(MAX_HISTORY_MESSAGES)
                .all()
            )
            history.reverse()
            langchain_messages = []
            for msg in history:
                if msg.role == "user":
                    langchain_messages.append(HumanMessage(content=msg.content))
                elif msg.role == "assistant":
                    langchain_messages.append(AIMessage(content=msg.content))

            inputs = {"messages": langchain_messages}

            # Pass user context for permission-aware retrieval
            if _user:
                inputs["user_id"] = _user.get("sub")
                inputs["user_role"] = _user.get("role")

            yield {"event": "thinking", "data": "正在思考..."}
            result = await agent_graph.ainvoke(inputs)
            final = result["messages"][-1]

            content = final.content if hasattr(final, "content") and final.content else ""
            if not content:
                content = "抱歉，我没有找到相关的信息。请尝试换个问法，或者上传相关文档到知识库。"

            yield {"event": "token", "data": content}

            msg = Message(conversation_id=conv_id, role="assistant", content=content)
            db.add(msg)
            db.commit()

            yield {"event": "done", "data": json.dumps({"conversation_id": conv_id})}

        except Exception as e:
            yield {"event": "error", "data": json.dumps({"error": str(e)})}

    return EventSourceResponse(event_generator())
