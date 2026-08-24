"""Chat API 端点。

主要修改:
  - 用户输入先经过 HITL 审批解析器
  - 如果是审批回复 → 直接执行已审批操作
  - 否则正常走 LangGraph Agent
"""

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
from app.agent.nodes import execute_approved_mutation
from app.auth.deps import require_auth
from app.config import settings
from app.db.models import Conversation, Message, MessageFeedback
from app.db.session import get_db
from app.harness.threat_detection import scan_input
from app.harness.events import AuditLogger, AuditEntry
from app.hitl.parser import parse_approval_response
from app.hitl.store import get_store
from app.hitl.preview import get_display_name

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
            # ── Harness: 提示注入检测 ──
            threat = scan_input(request.message)
            if threat.blocked:
                logger.warning(f"Threat blocked [{user_id}]: {threat.reason} | {request.message[:100]}")
                yield {"event": "error", "data": json.dumps({
                    "error": f"🛡️ 输入被安全策略拦截: {threat.reason}",
                })}
                return
            # ──────────────────────────

            # ══════════════════════════════════════════════
            # HITL: 检查用户消息是否为审批回复
            # ══════════════════════════════════════════════
            approval_action = parse_approval_response(request.message)
            if approval_action:
                store = get_store()
                request_id = approval_action.get("request_id")

                # 查找待审批请求
                if request_id:
                    pending = store.get(request_id)
                else:
                    # 没有指定 request_id → 取该用户最新的 pending
                    pending_list = store.list_pending(user_id=user_id)
                    pending = pending_list[0] if pending_list else None

                if not pending:
                    yield {"event": "token", "data": "当前没有待审批的操作。"}
                    return

                if pending["status"] != "pending":
                    yield {"event": "token", "data": f"该审批请求已处理（状态: {pending['status']}）。"}
                    return

                display_name = get_display_name(pending["tool_name"])

                if approval_action["action"] == "approve":
                    # ✅ 批准 → 执行操作
                    yield {"event": "token", "data": f"✅ 已批准「{display_name}」，正在执行..."}

                    store.update(request_id or pending["request_id"], {
                        "status": "approved",
                        "resolved_at": time.time(),
                        "resolved_by": user_id,
                    })

                    # 执行工具
                    result = execute_approved_mutation(
                        pending["tool_name"],
                        pending["params"],
                    )

                    # 记录执行结果
                    store.update(request_id or pending["request_id"], {
                        "execution_success": not result.startswith("Error"),
                        "execution_result": result[:1000],
                    })

                    yield {"event": "token", "data": f"\n\n{result}"}

                elif approval_action["action"] == "reject":
                    # ❌ 拒绝
                    store.update(request_id or pending["request_id"], {
                        "status": "rejected",
                        "resolved_at": time.time(),
                        "resolved_by": user_id,
                    })
                    yield {"event": "token", "data": f"❌ 已拒绝「{display_name}」"}

                # 完成 SSE 流
                yield {"event": "done", "data": json.dumps({
                    "conversation_id": conv_id,
                    "message_id": str(uuid.uuid4()),
                })}
                return
            # ══════════════════════════════════════════════

            # ── 对话管理 ──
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

            inputs = {
                "messages": langchain_messages,
                "conversation_id": conv_id,
            }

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
