"""Windchill 集成 API 端点。

提供手动触发同步、查看配置、测试连接等功能。
"""

import logging

from fastapi import APIRouter, Depends, HTTPException

from app.auth.deps import require_admin
from app.config import settings
from app.windchill.config import load_config
from app.windchill.sync import sync_from_windchill

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/windchill/sync")
async def trigger_sync(_user: dict = Depends(require_admin)):
    """触发从 Windchill 同步图纸和 BOM 数据。

    需要管理员权限。同步过程是同步的，大量数据
    可能需要较长时间，建议在后台任务中调用。
    """
    if not settings.windchill_config_path:
        # 即使没有设置环境变量，也会尝试加载默认配置
        pass

    config = load_config(settings.windchill_config_path)
    if not config.connection.url:
        raise HTTPException(
            status_code=400,
            detail="Windchill 未配置。请设置 windchill_config.xml 中的 <url>。",
        )

    # 在后台执行同步，避免阻塞请求
    import asyncio
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, sync_from_windchill, config)

    is_ok = result.errors == 0
    return {
        "status": "ok" if is_ok else "partial",
        "total": result.total_drawings,
        "created": result.created,
        "updated": result.updated,
        "skipped": result.skipped,
        "errors": result.errors,
        "bom_items": result.bom_items,
        "error_messages": result.error_messages[:10] if result.error_messages else [],
    }


@router.get("/windchill/config")
async def get_config(_user: dict = Depends(require_admin)):
    """查看当前 Windchill 配置（密码脱敏）。"""
    config = load_config(settings.windchill_config_path)
    return {
        "connection": {
            "url": config.connection.url,
            "auth_type": config.connection.auth_type,
            "username": config.connection.username,
            "password": "******" if config.connection.password else "",
            "timeout": config.connection.timeout,
            "verify_ssl": config.connection.verify_ssl,
        },
        "sync": {
            "drawing_folders": config.sync.drawing_folders,
            "bom_view": config.sync.bom_view,
            "sync_bom": config.sync.sync_bom,
            "sync_files": config.sync.sync_files,
            "download_path": config.sync.download_path,
            "default_folder": config.sync.default_folder,
        },
        "mapping": {
            "drawing_fields": [
                {"wc": m.wc, "platform": m.platform}
                for m in config.mapping.drawing_fields
            ],
            "bom_fields": [
                {"wc": m.wc, "platform": m.platform}
                for m in config.mapping.bom_fields
            ],
        },
    }


@router.get("/windchill/status")
async def check_connection(_user: dict = Depends(require_admin)):
    """测试 Windchill 服务器连接状态（通过 OData API）。"""
    from app.windchill.client import create_client_from_settings

    client = create_client_from_settings()
    try:
        parts = client.query_parts(limit=1)
        if parts is not None:
            return {"connected": True, "message": "OData 连接成功", "url": client.base_url}
        return {"connected": False, "message": "OData 返回空数据", "url": client.base_url}
    except Exception as e:
        return {
            "connected": False,
            "message": f"连接失败: {e}",
            "url": client.base_url,
        }
    finally:
        client.close()
