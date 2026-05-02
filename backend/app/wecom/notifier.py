import logging

from app.config import settings
from app.wecom.client import WeComClient, WeComAPIError

logger = logging.getLogger(__name__)

KEYWORDS = {"制度", "规章"}


def should_notify(filename: str) -> bool:
    """Check if filename contains regulation keywords."""
    return any(kw in filename for kw in KEYWORDS)


def notify_new_document(filename: str, platform_url: str):
    """Send WeCom notification when a regulation document is processed.

    Must not raise — caller should not have to handle errors from this.
    """
    if not settings.wecom_notify_enabled:
        return
    if not should_notify(filename):
        return

    try:
        client = WeComClient(
            corpid=settings.wecom_corp_id,
            agent_id=settings.wecom_agent_id,
            corpsecret=settings.wecom_corp_secret,
        )
        client.send_textcard_message(
            touser="@all",
            title="📄 新制度文档已发布",
            description=f"{filename}\n\n已录入知识库，点击查看",
            url=f"{platform_url}/admin",
            btntxt="查看文档",
        )
        logger.info("WeCom notification sent for: %s", filename)
    except WeComAPIError as e:
        logger.warning("Failed to send WeCom notification: %s", e)
    except Exception as e:
        logger.warning("Unexpected error sending WeCom notification: %s", e)
