import json
import uuid

from fastapi import APIRouter
from langchain_core.messages import HumanMessage
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import agent_graph
from app.db.models import Conversation, Message, SessionLocal

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


@router.post("/chat")
async def chat(request: ChatRequest):
    conv_id = request.conversation_id or str(uuid.uuid4())

    async def event_generator():
        session = SessionLocal()
        try:
            conv = session.query(Conversation).filter(Conversation.id == conv_id).first()
            if not conv:
                conv = Conversation(id=conv_id, title=request.message[:50])
                session.add(conv)
                session.commit()

            msg = Message(conversation_id=conv_id, role="user", content=request.message)
            session.add(msg)
            session.commit()

            inputs = {"messages": [HumanMessage(content=request.message)]}

            yield {"event": "thinking", "data": "正在思考..."}
            result = await agent_graph.ainvoke(inputs)
            final = result["messages"][-1]

            content = final.content if hasattr(final, "content") and final.content else ""
            if not content:
                content = "抱歉，我没有找到相关的信息。请尝试换个问法，或者上传相关文档到知识库。"

            yield {"event": "token", "data": content}

            msg = Message(conversation_id=conv_id, role="assistant", content=content)
            session.add(msg)
            session.commit()

            yield {"event": "done", "data": json.dumps({"conversation_id": conv_id})}

        except Exception as e:
            yield {"event": "error", "data": json.dumps({"error": str(e)})}
        finally:
            session.close()

    return EventSourceResponse(event_generator())
