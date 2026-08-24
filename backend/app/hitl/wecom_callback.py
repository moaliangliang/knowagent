"""WeCom 审批回调端点。

接收企业微信审批卡片点击事件的回调。
支持：
  - GET: URL 验证（echostr）
  - POST: 模板卡片事件回调（批准/拒绝）
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.hitl.store import get_store
from app.hitl.preview import get_display_name
from app.hitl.wecom_approval import verify_wecom_signature, send_execution_notification

logger = logging.getLogger("knowagent.hitl.wecom_callback")

router = APIRouter(prefix="/api/hitl", tags=["hitl"])


def _verify_request(msg_signature: str, timestamp: str, nonce: str, payload: str) -> bool:
    """校验 WeCom 回调签名。

    未配置 wecom_token 时跳过校验（开发模式），并记录警告。
    """
    from app.config import settings

    if not settings.wecom_token:
        logger.warning(
            "WECOM_TOKEN 未配置，回调验签已跳过！生产环境必须配置，否则任何人可伪造审批事件。"
        )
        return True
    return verify_wecom_signature(timestamp, nonce, payload, msg_signature)


@router.get("/wecom-callback")
async def wecom_verify(
    request: Request,
    msg_signature: str = "",
    timestamp: str = "",
    nonce: str = "",
    echostr: str = "",
):
    """WeCom URL 验证（GET 请求）。"""
    logger.info(f"WeCom callback verify: signature={msg_signature}")
    if not _verify_request(msg_signature, timestamp, nonce, echostr):
        logger.warning(f"WeCom callback signature verification failed (GET)")
        return {"errcode": 40013, "errmsg": "invalid signature"}
    # 明文模式下回显 echostr 完成验证（加密模式需 AES 解密，超出当前范围）
    return echostr


@router.post("/wecom-callback")
async def wecom_callback(request: Request):
    """接收企业微信审批回调事件。"""
    raw = await request.body()
    raw_str = raw.decode("utf-8", errors="replace")

    try:
        body = json.loads(raw_str) if raw_str else {}
    except Exception:
        body = {}

    logger.debug(f"WeCom callback received: {raw_str[:500]}")

    # 签名校验：明文事件签名基于原始 body；加密模式基于 body 中的 encrypt 字段
    msg_signature = request.query_params.get("msg_signature", "")
    timestamp = request.query_params.get("timestamp", "")
    nonce = request.query_params.get("nonce", "")

    if isinstance(body, dict) and body.get("encrypt"):
        payload = body["encrypt"]
    else:
        payload = raw_str

    if not _verify_request(msg_signature, timestamp, nonce, payload):
        logger.warning("WeCom callback signature verification failed (POST)")
        return {"errcode": 40013, "errmsg": "invalid signature"}

    if not isinstance(body, dict):
        return {"errcode": 0, "errmsg": "ok"}

    # 解析回调事件
    event_type = body.get("Event", "")
    event_key = body.get("EventKey", "")

    if event_type == "template_card_event":
        return await _handle_template_card_event(event_key, body)

    # 未知事件，返回成功避免 WeCom 重试
    return {"errcode": 0, "errmsg": "ok"}


@router.get("/approve")
async def approve_page(request: Request, request_id: str = ""):
    """审批页面（浏览器/WeCom 内置浏览器打开）。"""
    from fastapi.responses import HTMLResponse

    if not request_id:
        return HTMLResponse("<h2>缺少审批ID</h2>")

    store = get_store()
    pending = store.get(request_id)
    if not pending:
        return HTMLResponse("<h2>审批请求不存在或已过期</h2>")

    display_name = get_display_name(pending["tool_name"])
    preview = pending.get("preview", "")

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>知行 Agent 审批</title>
    <style>
        body {{ font-family: -apple-system, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; }}
        h1 {{ font-size: 20px; }}
        .preview {{ background: #f5f5f5; padding: 15px; border-radius: 8px; white-space: pre-wrap; font-size: 14px; }}
        .buttons {{ margin-top: 20px; display: flex; gap: 10px; }}
        .btn {{ flex: 1; padding: 12px; border: none; border-radius: 8px; font-size: 16px; cursor: pointer; }}
        .btn-approve {{ background: #07c160; color: white; }}
        .btn-reject {{ background: #e4393c; color: white; }}
        .status {{ text-align: center; margin-top: 20px; padding: 15px; border-radius: 8px; }}
        .status.approved {{ background: #e8f8e8; color: #07c160; }}
        .status.rejected {{ background: #fde8e8; color: #e4393c; }}
        .request-id {{ color: #999; font-size: 12px; margin-top: 20px; }}
    </style>
</head>
<body>
    <h1>🔔 Agent 审批请求</h1>
    <p><strong>操作:</strong> {display_name}</p>
    <div class="preview">{preview}</div>
    <div class="buttons">
        <button class="btn btn-approve" onclick="submitAction('approve')">✅ 批准</button>
        <button class="btn btn-reject" onclick="submitAction('reject')">❌ 拒绝</button>
    </div>
    <div id="status" style="display:none"></div>
    <div class="request-id">ID: {request_id}</div>

    <script>
    function submitAction(action) {{
        fetch('/api/hitl/approve-action', {{
            method: 'POST',
            headers: {{'Content-Type': 'application/json'}},
            body: JSON.stringify({{
                request_id: '{request_id}',
                action: action,
                user_id: 'wecom_web',
            }})
        }}).then(r => r.json()).then(data => {{
            document.querySelector('.buttons').style.display = 'none';
            const status = document.getElementById('status');
            status.style.display = 'block';
            if (data.status === 'approved') {{
                status.className = 'status approved';
                status.textContent = '✅ 已批准，操作正在执行...';
            }} else if (data.status === 'rejected') {{
                status.className = 'status rejected';
                status.textContent = '❌ 已拒绝';
            }} else {{
                status.textContent = '操作失败: ' + (data.error || '未知错误');
            }}
        }}).catch(e => {{
            alert('网络错误');
        }});
    }}
    </script>
</body>
</html>"""
    return HTMLResponse(html)


class ApproveActionRequest(BaseModel):
    request_id: str
    action: str  # "approve" | "reject"
    user_id: str = "wecom_web"
    comment: str = ""


@router.post("/approve-action")
async def approve_action(req: ApproveActionRequest):
    """处理审批操作（来自审批页面或 API 调用）。"""
    store = get_store()
    pending = store.get(req.request_id)

    if not pending:
        return {"status": "error", "error": "审批请求不存在"}

    if pending["status"] != "pending":
        return {"status": "error", "error": f"该请求已处理（状态: {pending['status']}）"}

    display_name = get_display_name(pending["tool_name"])

    if req.action == "approve":
        # 执行操作
        from app.agent.nodes import execute_approved_mutation
        result = execute_approved_mutation(pending["tool_name"], pending["params"])

        success = not result.startswith("Error")

        store.update(req.request_id, {
            "status": "approved",
            "resolved_at": time.time(),
            "resolved_by": req.user_id,
            "resolve_comment": req.comment,
            "execution_success": success,
            "execution_result": result[:1000],
        })

        # 发送执行结果通知
        send_execution_notification(
            req.request_id, pending["tool_name"], result, success, req.user_id
        )

        return {
            "status": "approved",
            "tool_name": display_name,
            "result": result[:500],
            "success": success,
        }

    elif req.action == "reject":
        store.update(req.request_id, {
            "status": "rejected",
            "resolved_at": time.time(),
            "resolved_by": req.user_id,
            "resolve_comment": req.comment,
        })

        return {"status": "rejected", "tool_name": display_name}

    return {"status": "error", "error": f"未知操作: {req.action}"}


async def _handle_template_card_event(event_key: str, body: dict) -> dict:
    """处理模板卡片事件。

    event_key 格式: "approve:req_abc123" 或 "reject:req_abc123"
    """
    try:
        if ":" not in event_key:
            return {"errcode": 0, "errmsg": "ok"}

        action, request_id = event_key.split(":", 1)
        user_id = body.get("UserID", "wecom")

        store = get_store()
        pending = store.get(request_id)

        if not pending or pending["status"] != "pending":
            return {"errcode": 0, "errmsg": "ok"}

        if action == "approve":
            from app.agent.nodes import execute_approved_mutation
            result = execute_approved_mutation(pending["tool_name"], pending["params"])
            success = not result.startswith("Error")

            store.update(request_id, {
                "status": "approved",
                "resolved_at": time.time(),
                "resolved_by": user_id,
                "execution_success": success,
                "execution_result": result[:1000],
            })

            send_execution_notification(
                request_id, pending["tool_name"], result, success, user_id
            )

        elif action == "reject":
            store.update(request_id, {
                "status": "rejected",
                "resolved_at": time.time(),
                "resolved_by": user_id,
            })

    except Exception as e:
        logger.error(f"Error handling template card event: {e}")

    return {"errcode": 0, "errmsg": "ok"}
