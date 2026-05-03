"""Windchill → Platform 数据同步编排器。

从 Windchill 读取图纸和 BOM 数据，写入平台数据库。
支持增量同步（基于 wc_id 去重）。
"""

import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

from app.db.drawing_models import Drawing, BOMItem
from app.db.models import SessionLocal
from app.windchill.client import WindchillClient
from app.windchill.config import WindchillConfig, load_config

logger = logging.getLogger(__name__)

# 从 Windchill 响应中提取字段值的键名
WC_FIELD_KEY = "fields"
WC_ID_KEY = "id"
WC_TYPE_KEY = "type"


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
    """执行一次完整的 Windchill 同步。

    Args:
        config: Windchill 配置。为 None 时自动从 XML 加载。

    Returns:
        同步结果统计。
    """
    cfg = config or load_config()
    if not cfg.connection.url:
        logger.warning("Windchill URL not configured, skipping sync")
        result = WindchillSyncResult()
        result.errors = 1
        result.error_messages.append("Windchill URL not configured")
        return result

    result = WindchillSyncResult()
    client = WindchillClient(cfg)

    try:
        _sync_drawings(client, cfg, result)
    finally:
        client.close()

    return result


def _sync_drawings(
    client: WindchillClient,
    config: WindchillConfig,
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
        for folder in config.sync.drawing_folders:
            try:
                items = client.query_by_folder(
                    resource="caddocuments",
                    folder=folder,
                )
                logger.info("Windchill folder '%s' returned %d items", folder, len(items))
                all_wc_items.extend(items)
            except Exception as e:
                logger.warning("Failed to query folder '%s': %s", folder, e)
                result.error_messages.append(f"Folder '{folder}': {e}")
                result.errors += 1

        # 去重（同一个 Windchill 对象可能出现在多个文件夹查询结果中）
        seen_ids = set()
        unique_items = []
        for item in all_wc_items:
            item_id = _get_wc_id(item)
            if item_id and item_id not in seen_ids:
                seen_ids.add(item_id)
                unique_items.append(item)

        result.total_drawings = len(unique_items)

        for item in unique_items:
            try:
                _sync_one_drawing(session, client, config, item, existing_map, result)
            except Exception as e:
                wc_id = _get_wc_id(item) or "unknown"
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
    client: WindchillClient,
    config: WindchillConfig,
    wc_item: dict,
    existing_map: dict[str, Drawing],
    result: WindchillSyncResult,
):
    """同步单个 Windchill 条目到 Drawing 记录。"""
    wc_id = _get_wc_id(wc_item)
    fields = wc_item.get(WC_FIELD_KEY, {})

    # 提取图号和图名（必需字段）
    drawing_number = _map_field(fields, config.mapping.drawing_fields, "number", "drawing_number")
    if not drawing_number:
        drawing_number = fields.get("number", "")
    drawing_name = _map_field(fields, config.mapping.drawing_fields, "name", "drawing_name")
    if not drawing_name:
        drawing_name = fields.get("name", "")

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

    fields_to_update = _build_drawing_fields(fields, config, wc_id)

    if existing:
        # 更新已有记录
        for key, value in fields_to_update.items():
            setattr(existing, key, value)
        existing.updated_at = datetime.now(timezone.utc)
        result.updated += 1
        drawing = existing
    else:
        # 创建新记录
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

    # 同步 BOM（如果配置启用且有 CAD Document 对应的 Part）
    if config.sync.sync_bom:
        _sync_bom(session, client, config, drawing, wc_item, result)


def _build_drawing_fields(
    fields: dict,
    config: WindchillConfig,
    wc_id: str,
) -> dict:
    """将 Windchill 字段映射为 Drawing 模型字段。"""
    data = {
        "source": "windchill",
        "wc_id": wc_id,
        "folder_path": config.sync.default_folder,
    }

    # 应用字段映射
    for m in config.mapping.drawing_fields:
        wc_val = _get_wc_field_value(fields, m.wc)
        if wc_val:
            data[m.platform] = wc_val

    # 如果映射未覆盖，从常见字段名自动提取
    if "drawing_number" not in data or not data.get("drawing_number"):
        data["drawing_number"] = fields.get("number", "")
    if "drawing_name" not in data or not data.get("drawing_name"):
        data["drawing_name"] = fields.get("name", "")

    return data


def _sync_bom(
    session,
    client: WindchillClient,
    config: WindchillConfig,
    drawing: Drawing,
    wc_item: dict,
    result: WindchillSyncResult,
):
    """同步 BOM 数据。"""
    # 获取 CAD Document 关联的 Part ID
    associated_part_id = _find_associated_part_id(wc_item)
    if not associated_part_id:
        return

    try:
        bom_items = client.get_part_bom(associated_part_id, bom_view=config.sync.bom_view)
    except Exception as e:
        logger.debug("BOM fetch skipped for %s: %s", drawing.drawing_number, e)
        return

    if not bom_items:
        return

    # 删除旧的 BOM 条目
    session.query(BOMItem).filter(BOMItem.drawing_id == drawing.id).delete()

    # 查询已存在的子图纸 for child_drawing_id matching
    existing_drawings = list(session.query(Drawing).all())

    for i, bom_entry in enumerate(bom_items):
        fields = bom_entry.get(WC_FIELD_KEY, {})

        part_number = _map_field(fields, config.mapping.bom_fields, "partNumber", "part_number")
        if not part_number:
            part_number = fields.get("partNumber", "")

        part_name = _map_field(fields, config.mapping.bom_fields, "partName", "part_name")
        if not part_name:
            part_name = fields.get("partName", "")

        qty_str = _map_field(fields, config.mapping.bom_fields, "quantity", "quantity")
        if not qty_str:
            qty_str = fields.get("quantity", "1")
        try:
            quantity = int(float(qty_str))
        except (ValueError, TypeError):
            quantity = 1

        material = _map_field(fields, config.mapping.bom_fields, "material", "material")
        if not material:
            material = fields.get("material", "")

        remark = _map_field(fields, config.mapping.bom_fields, "remark", "remark")
        if not remark:
            remark = fields.get("remark", "")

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


def _find_associated_part_id(wc_item: dict) -> Optional[str]:
    """从 CAD Document 的 links 中找到关联的 Part ID。

    Windchill CAD Document 响应中通常有 links 数组，
    其中包含 rel="associatedPart" 的条目。
    """
    links = wc_item.get("links") or []
    for link in links:
        rel = link.get("rel") or link.get("rel") if isinstance(link, dict) else ""
        if "associatedPart" in rel:
            href = link.get("href") or link.get("href", "")
            return href.rsplit("/", 1)[-1] if href else None
    return None


def _get_wc_id(item: dict) -> str:
    """从 Windchill 响应项中提取唯一 ID。"""
    raw = item.get(WC_ID_KEY) or item.get("id", "")
    return str(raw)


def _get_wc_field_value(fields: dict, field_name: str) -> str:
    """从 Windchill 字段映射中取值。

    支持点号路径: "version.value" → fields["version"]["value"]
    """
    parts = field_name.split(".")
    val = fields
    for part in parts:
        if isinstance(val, dict):
            val = val.get(part, "")
        else:
            return ""
    return str(val) if val and val != "" else ""


def _map_field(
    fields: dict,
    mapping_list: list,
    wc_default: str,
    platform_default: str,
) -> str:
    """按映射配置取值，兜底使用默认字段名。"""
    for m in mapping_list:
        if m.wc and m.wc == wc_default:
            val = _get_wc_field_value(fields, m.wc)
            if val:
                return val
    # fallback to default field name
    val = _get_wc_field_value(fields, wc_default)
    if val:
        return val
    return ""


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
