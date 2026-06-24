"""Windchill → Platform 数据同步编排器。

从 Windchill 读取图纸和 BOM 数据，写入平台数据库。
使用 WRS OData API 查询数据。
支持增量同步（基于 wc_id 去重）。
"""

import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from app.db.drawing_models import Drawing, BOMItem
from app.db.models import SessionLocal
from app.windchill.client import WindchillODataClient, create_client_from_settings
from app.windchill.config import WindchillConfig, load_config

logger = logging.getLogger(__name__)


class WindchillSyncResult:
    """一次同步操作的结果统计。"""

    def __init__(self):
        self.total_drawings = 0
        self.created = 0
        self.updated = 0
        self.skipped = 0
        self.errors = 0
        self.bom_items = 0
        self.error_messages: list[str] = []

    def __repr__(self):
        return (
            f"WindchillSyncResult("
            f"total={self.total_drawings}, "
            f"created={self.created}, "
            f"updated={self.updated}, "
            f"skipped={self.skipped}, "
            f"errors={self.errors}, "
            f"bom_items={self.bom_items})"
        )


def sync_from_windchill(
    config: Optional[WindchillConfig] = None,
) -> WindchillSyncResult:
    """执行一次完整的 Windchill 同步（使用 OData API）。

    Args:
        config: Windchill 配置。为 None 时自动从 settings 加载。

    Returns:
        同步结果统计。
    """
    result = WindchillSyncResult()
    client = create_client_from_settings()

    try:
        _sync_drawings(client, config, result)
    except Exception as e:
        logger.exception("Sync failed")
        result.errors += 1
        result.error_messages.append(str(e))
    finally:
        client.close()

    return result


def _sync_drawings(
    client: WindchillODataClient,
    config: Optional[WindchillConfig],
    result: WindchillSyncResult,
):
    """从 Windchill 同步图纸到平台数据库。"""
    session = SessionLocal()
    try:
        # 查询已有的 wc_id → Drawing 映射，用于去重
        existing_map: dict[str, Drawing] = {}
        for d in session.query(Drawing).filter(Drawing.wc_id != "").all():
            existing_map[d.wc_id] = d

        all_wc_items: list[dict] = []

        # 逐个文件夹查询
        folders = config.sync.drawing_folders if config and config.sync else ["/Default"]
        for folder in folders:
            try:
                items = client.query_cad_documents(folder=folder)
                logger.info("Windchill folder '%s' returned %d items", folder, len(items))
                all_wc_items.extend(items)
            except Exception as e:
                logger.warning("Failed to query folder '%s': %s", folder, e)
                result.error_messages.append(f"Folder '{folder}': {e}")
                result.errors += 1

        # 去重
        seen_ids = set()
        unique_items = []
        for item in all_wc_items:
            item_id = str(item.get("ID", ""))
            if item_id and item_id not in seen_ids:
                seen_ids.add(item_id)
                unique_items.append(item)

        result.total_drawings = len(unique_items)

        for item in unique_items:
            try:
                _sync_one_drawing(session, client, config, item, existing_map, result)
            except Exception as e:
                wc_id = item.get("ID", "unknown")
                logger.exception("Failed to sync Windchill item %s", wc_id)
                result.errors += 1
                result.error_messages.append(f"Item {wc_id}: {e}")

        session.commit()
        logger.info("Sync completed: %s", result)

    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _sync_one_drawing(
    session,
    client: WindchillODataClient,
    config: Optional[WindchillConfig],
    wc_item: dict,
    existing_map: dict[str, Drawing],
    result: WindchillSyncResult,
):
    """同步单个 Windchill CAD Document 到 Drawing 记录。"""
    wc_id = wc_item.get("ID", "")

    # OData 响应中字段在顶层
    drawing_number = wc_item.get("Number", "") or wc_item.get("Name", "")
    drawing_name = wc_item.get("Name", "") or wc_item.get("Title", "")

    if not drawing_number and not drawing_name:
        logger.debug("Skipping Windchill item without number/name: %s", wc_id)
        result.skipped += 1
        return

    # 去重：按 wc_id 或 drawing_number 查找
    existing = existing_map.get(wc_id) if wc_id else None
    if not existing and drawing_number:
        existing = session.query(Drawing).filter(
            Drawing.drawing_number == drawing_number
        ).first()

    fields_to_update = _build_drawing_fields(wc_item, wc_id)

    if existing:
        for key, value in fields_to_update.items():
            setattr(existing, key, value)
        existing.updated_at = datetime.now(timezone.utc)
        result.updated += 1
        drawing = existing
    else:
        drawing = Drawing(
            id=uuid.uuid4(),
            **fields_to_update,
            status="synced",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        session.add(drawing)
        result.created += 1

    session.flush()

    # 同步 BOM
    if config and config.sync and config.sync.sync_bom:
        _sync_bom(session, client, config, drawing, wc_item, result)


def _build_drawing_fields(wc_item: dict, wc_id: str) -> dict:
    """将 Windchill OData 字段映射为 Drawing 模型字段。"""
    data: dict = {
        "source": "windchill",
        "wc_id": wc_id,
        "drawing_number": wc_item.get("Number", "") or wc_item.get("Name", ""),
        "drawing_name": wc_item.get("Name", "") or wc_item.get("Title", ""),
        "description": wc_item.get("Description", "") or wc_item.get("Title", ""),
        "version_info": wc_item.get("Version", ""),
        "folder_path": wc_item.get("FolderLocation", "windchill"),
    }
    return data


def _sync_bom(
    session,
    client: WindchillODataClient,
    config: WindchillConfig,
    drawing: Drawing,
    wc_item: dict,
    result: WindchillSyncResult,
):
    """同步 BOM 数据。"""
    # 通过物料编号查询 BOM
    part_number = wc_item.get("Number", "")
    if not part_number:
        return

    try:
        bom_items = client.get_part_bom(part_number, bom_view=config.sync.bom_view)
    except Exception as e:
        logger.debug("BOM fetch skipped for %s: %s", drawing.drawing_number, e)
        return

    if not bom_items:
        return

    # 删除旧的 BOM 条目
    session.query(BOMItem).filter(BOMItem.drawing_id == drawing.id).delete()

    # 查询已存在的子图纸
    existing_drawings = list(session.query(Drawing).all())

    for i, bom_entry in enumerate(bom_items):
        # OData BOM 条目字段
        part_number = bom_entry.get("PartNumber", "") or bom_entry.get("Number", "")
        part_name = bom_entry.get("PartName", "") or bom_entry.get("Name", "")

        qty_str = str(bom_entry.get("Quantity", "1") or "1")
        try:
            quantity = int(float(qty_str))
        except (ValueError, TypeError):
            quantity = 1

        material = bom_entry.get("Material", "") or ""
        remark = bom_entry.get("Remark", "") or ""

        # 尝试匹配子图纸
        child_id = _match_child_drawing(part_number, existing_drawings + [drawing])

        item = BOMItem(
            id=uuid.uuid4(),
            drawing_id=drawing.id,
            child_drawing_id=child_id,
            item_no=i + 1,
            part_number=part_number,
            part_name=part_name,
            quantity=quantity,
            material=material,
            remark=remark,
            level=0,
        )
        session.add(item)
        result.bom_items += 1

    drawing.has_bom = True


def _match_child_drawing(
    part_number: str,
    drawings: list[Drawing],
) -> Optional[uuid.UUID]:
    """通过图号匹配合适的子图纸。"""
    from app.drawing.matcher import match_drawing_number

    for d in drawings:
        if match_drawing_number(part_number, d.drawing_number or d.filename):
            return d.id
    return None
