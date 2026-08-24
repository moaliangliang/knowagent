"""WeCom 审批卡片发送。

通过企业微信发送交互式审批卡片。
管理员在手机上点击「批准」或「拒绝」即可完成审批。
"""

from __future__ import annotations

import json
import logging
import hmac
import hashlib
from typing import Any

from app.config import settings
from app.hitl.preview import get_display_name, is_irreversible

logger = logging.getLogger("knowagent.hitl.wecom")


def send_approval_card(
    request_id: str,
    tool_name: str,
    preview: str,
    user_name: str,
    approver_touser: str = "@all",
) -> str | None:
    """通过企业微信发送审批卡片（优先使用 template_card，回退到 textcard）。

    使用 template_card 时，管理员在聊天界面直接点击按钮即可审批，
    无需打开浏览器。按钮点击结果通过 WeCom 回调直接发送到服务器。

    Args:
        request_id: 审批请求ID
        tool_name: 工具名
        preview: 操作预览文本
        user_name: 请求人名称
        approver_touser: 审批人 userid（逗号分隔，默认 @all）

    Returns:
        WeCom 消息ID，发送失败返回 None
    """
    corpid = settings.wecom_corp_id
    corpsecret = settings.wecom_corp_secret
    agentid = settings.wecom_agent_id

    if not corpid or not corpsecret:
        logger.debug("WeCom not configured, skipping approval card")
        return None

    try:
        from app.wecom.client import WeComClient

        client = WeComClient(
            corpid=corpid,
            agentid=agentid,
            corpsecret=corpsecret,
        )

        display_name = get_display_name(tool_name)
        irreversible = is_irreversible(tool_name)

        # 构建预览文本（纯文本，用于 template_card description）
        preview_lines = [
            f"📦 操作: {display_name}",
            f"👤 请求人: {user_name}",
            f"🆔 {request_id}",
            "",
            preview,
        ]
        if irreversible:
            preview_lines.append("")
            preview_lines.append("🔴 此操作不可逆，请仔细确认。")

        card_desc = "\n".join(preview_lines)

        # 审批详情链接（备用，点击卡片可打开网页版）
        base_url = settings.platform_url
        approval_url = f"{base_url}/api/hitl/approve?request_id={request_id}"

        # ── 方式 1: 优先使用 template_card（按钮交互）──
        try:
            button_list = [
                {"text": "✅ 批准", "style": 1, "key": f"approve:{request_id}"},
                {"text": "❌ 拒绝", "style": 2, "key": f"reject:{request_id}"},
            ]

            result = client.send_template_card_message(
                touser=approver_touser,
                title=f"🔔 Agent 审批请求: {display_name}",
                description=card_desc,
                task_id=request_id,
                button_list=button_list,
                url=approval_url,
            )

            msg_id = result.get("msgid", "")
            logger.info(f"WeCom template_card sent: {request_id} (msgid={msg_id})")
            return msg_id

        except Exception as template_error:
            logger.warning(f"template_card failed, falling back to textcard: {template_error}")

        # ── 方式 2: 回退到 textcard（链接跳转）──
        try:
            desc_lines = [
                f"<b>操作:</b> {display_name}",
                f"<b>请求人:</b> {user_name}",
                f"<b>请求ID:</b> {request_id}",
                "",
                "<b>变更预览:</b>",
                preview.replace("\n", "<br>"),
            ]
            if irreversible:
                desc_lines.extend(["", '<font color="red">🔴 此操作不可逆，请仔细确认。</font>'])

            result = client.send_textcard_message(
                touser=approver_touser,
                title=f"🔔 Agent 审批请求: {display_name}",
                description="<br>".join(desc_lines),
                url=approval_url,
                btntxt="前往审批",
            )

            msg_id = result.get("msgid", "")
            logger.info(f"WeCom textcard sent: {request_id} (msgid={msg_id})")
            return msg_id

        except Exception as e:
            logger.error(f"Failed to send WeCom approval card: {e}")
            return None

    except Exception as e:
        logger.error(f"Failed to send WeCom approval card: {e}")
        return None


def send_execution_notification(
    request_id: str,
    tool_name: str,
    result: str,
    success: bool,
    resolved_by: str = "",
) -> bool:
    """发送操作执行结果通知到企业微信。"""
    corpid = settings.wecom_corp_id
    corpsecret = settings.wecom_corp_secret
    agentid = settings.wecom_agent_id

    if not corpid or not corpsecret:
        return False

    try:
        from app.wecom.client import WeComClient

        client = WeComClient(
            corpid=corpid,
            agentid=agentid,
            corpsecret=corpsecret,
        )

        display_name = get_display_name(tool_name)
        status_icon = "✅" if success else "❌"
        status_text = "执行成功" if success else "执行失败"

        description = (
            f"<b>操作:</b> {display_name}<br>"
            f"<b>请求ID:</b> {request_id}<br>"
            f"<b>审批人:</b> {resolved_by}<br>"
            f"<b>状态:</b> {status_icon} {status_text}<br>"
            f"<br>"
            f"<b>结果:</b><br>"
            f"{result[:500].replace(chr(10), '<br>')}"
        )

        client.send_textcard_message(
            touser="@all",
            title=f"{status_icon} Agent 操作{status_text}: {display_name}",
            description=description,
            url="",
            btntxt="查看详情",
        )
        return True

    except Exception as e:
        logger.error(f"Failed to send execution notification: {e}")
        return False


def verify_wecom_signature(timestamp: str, nonce: str, body: str, signature: str) -> bool:
    """验证 WeCom 回调签名。"""
    token = settings.wecom_token
    if not token:
        return False
    try:
        data = "".join(sorted([token, timestamp, nonce, body]))
        expected = hashlib.sha1(data.encode("utf-8")).hexdigest()
        return expected == signature
    except Exception:
        return False
