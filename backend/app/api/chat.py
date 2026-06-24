import json
import logging
import os
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import agent_graph
from app.auth.deps import require_auth
from app.config import settings
from app.db.models import Conversation, Message, MessageFeedback
from app.db.session import get_db

logger = logging.getLogger("knowagent.analytics")
router = APIRouter()
# 持久化上传目录
UPLOAD_DIR = getattr(settings, "upload_dir", "uploads") + "/chat_files"
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/chat/upload")
async def upload_file(file: UploadFile = File(...)):
    """上传文件到临时目录，供创建文档时使用。返回文件路径。"""
    file_id = str(uuid.uuid4())[:8]
    safe_name = file.filename.replace("..", "").replace("/", "").replace("\\", "")
    save_path = os.path.abspath(os.path.join(UPLOAD_DIR, f"{file_id}_{safe_name}"))
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)
    return {
        "filename": safe_name,
        "filepath": save_path,
        "size": len(content),
        "message": f"文件 {safe_name} 已上传，可以创建文档了",
    }


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


class FeedbackRequest(BaseModel):
    message_id: str
    feedback: str  # 'helpful' | 'not_helpful'


@router.post("/chat")
async def chat(
    request: ChatRequest,
    db: Session = Depends(get_db),
    _user: dict = Depends(require_auth),
):
    conv_id = request.conversation_id or str(uuid.uuid4())

    async def event_generator():
        start_time = time.time()
        user_id = _user.get("sub") if _user else "anonymous"
        try:
            conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
            if not conv:
                conv = Conversation(id=conv_id, title=request.message[:50])
                db.add(conv)
                db.commit()

            user_msg = Message(conversation_id=conv_id, role="user", content=request.message)
            db.add(user_msg)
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

            yield {"event": "done", "data": json.dumps({
                "conversation_id": conv_id,
                "message_id": str(msg.id),
            })}

            # ── 分析日志 ──
            elapsed = time.time() - start_time
            logger.info(json.dumps({
                "event": "chat_completed",
                "user_id": user_id,
                "query": request.message[:200],
                "conversation_id": conv_id,
                "response_length": len(content),
                "elapsed_seconds": round(elapsed, 2),
                "message_count": len(history) + 2,
            }))

        except Exception as e:
            elapsed = time.time() - start_time
            logger.info(json.dumps({
                "event": "chat_error",
                "user_id": user_id,
                "query": request.message[:200],
                "error": str(e),
                "elapsed_seconds": round(elapsed, 2),
            }))
            yield {"event": "error", "data": json.dumps({"error": str(e)})}

    return EventSourceResponse(event_generator())


@router.post("/chat/feedback")
def submit_feedback(
    request: FeedbackRequest,
    db: Session = Depends(get_db),
    _user: dict = Depends(require_auth),
):
    if request.feedback not in ("helpful", "not_helpful"):
        raise HTTPException(status_code=400, detail="feedback must be 'helpful' or 'not_helpful'")

    user_id = _user.get("sub") if _user else None
    fb = MessageFeedback(
        message_id=request.message_id,
        feedback=request.feedback,
        user_id=user_id,
    )
    db.add(fb)
    db.commit()

    logger.info(json.dumps({
        "event": "feedback",
        "user_id": user_id,
        "message_id": request.message_id,
        "feedback": request.feedback,
    }))

    return {"ok": True}
