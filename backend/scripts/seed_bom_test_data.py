"""Seed test data for BOM drawings.

Creates a multi-level BOM hierarchy for a robot assembly covering:
- Assembly drawings with BOM children
- Part drawings without BOM
- Sub-assemblies with their own BOM
- Drawings with no_file status (no PDF file on disk)
- BOM items that reference child drawings
- BOM items without matching child drawings (purchased parts)

Usage:
    docker compose exec -T backend python3 -m scripts.seed_bom_test_data
    # Or directly:
    cd backend && python3 -m scripts.seed_bom_test_data
"""
import logging
import uuid

from app.db.drawing_models import Drawing, BOMItem
from app.db.models import SessionLocal
from app.log import setup_logging

logger = logging.getLogger(__name__)
setup_logging()


def seed():
    session = SessionLocal()
    try:
        existing = session.query(Drawing).count()
        if existing > 0:
            logger.warning("Database already has %d drawings. Skipping seed.", existing)
            print(f"数据库中已有 {existing} 张图纸，跳过种子数据。")
            print("如需重新生成，请先清空 drawings 和 bom_items 表。")
            return

        # ── Part drawings (no BOM children) ──────────────────────────
        parts = _create_parts(session)
        p1001, p1002, p1101, p1102, p1201, p1202, p1203, p1003, p1301, p1302 = parts

        # ── Sub-assembly: A-1100 机身装配体 ───────────────────────────
        a1100 = _create_drawing(session, "A-1100", "机身装配体",
                                filename="a1100-机身装配体.pdf", has_bom=True)
        _create_bom_items(session, a1100.id, [
            (1, "P-1001", "底座", 1, "HT200", "", p1001.id),
            (2, "P-1002", "立柱", 1, "Q235A", "", p1002.id),
            (3, "P-1101", "机身外壳", 1, "不锈钢", "", p1101.id),
            (4, "P-1102", "轴承座", 2, "45钢", "", p1102.id),
        ])

        # ── Sub-assembly: A-1200 臂部装配体 ───────────────────────────
        a1200 = _create_drawing(session, "A-1200", "臂部装配体",
                                filename="a1200-臂部装配体.pdf", has_bom=True)
        _create_bom_items(session, a1200.id, [
            (1, "P-1201", "大臂", 1, "铝合金", "", p1201.id),
            (2, "P-1202", "小臂", 1, "铝合金", "", p1202.id),
            (3, "P-1203", "腕部", 1, "45钢", "", p1203.id),
        ])

        # ── Sub-assembly: A-1300 驱动系统 ─────────────────────────────
        # Has BOM items but no child drawing matches (purchased parts)
        a1300 = _create_drawing(session, "A-1300", "驱动系统",
                                filename="a1300-驱动系统.pdf", has_bom=True)
        _create_bom_items(session, a1300.id, [
            (1, "MOT-SG200", "伺服电机", 3, "", "采购件", None),
            (2, "GBR-100", "减速器", 3, "", "采购件", None),
            (3, "ENC-500", "编码器", 3, "", "采购件", None),
        ])

        # ── Top assembly: A-1000 工业机器人装配体 ─────────────────────
        a1000 = _create_drawing(session, "A-1000", "工业机器人装配体",
                                filename="a1000-工业机器人.pdf", has_bom=True)
        _create_bom_items(session, a1000.id, [
            (1, "A-1100", "机身装配体", 1, "", "", a1100.id),
            (2, "A-1200", "臂部装配体", 1, "", "", a1200.id),
            (3, "A-1300", "驱动系统", 1, "", "", a1300.id),
            (4, "P-1003", "电机安装板", 2, "Q235A", "", p1003.id),
            (5, "P-1301", "控制箱", 1, "不锈钢", "", p1301.id),
            (6, "P-1302", "控制面板", 1, "ABS", "", p1302.id),
        ])

        # ── Drawing without BOM ──────────────────────────────────────
        # P-1301 is already created without BOM

        # ── Drawing with has_bom=true but empty BOM ───────────────────
        # P-1302 is already created with has_bom=true and no BOM items
        # (simulates a drawing that was parsed but had an empty BOM table)

        session.commit()

        _print_summary(session)

    except Exception:
        session.rollback()
        logger.exception("Seed failed")
        raise
    finally:
        session.close()


def _create_parts(session):
    """Create part drawings (no BOM children). Returns list of Drawing objects."""
    parts_data = [
        ("P-1001", "底座", "p1001-底座.pdf", "parsed", False),
        ("P-1002", "立柱", "p1002-立柱.pdf", "parsed", False),
        ("P-1101", "机身外壳", "p1101-机身外壳.pdf", "no_file", False),
        ("P-1102", "轴承座", "p1102-轴承座.pdf", "parsed", False),
        ("P-1201", "大臂", "p1201-大臂.pdf", "parsed", False),
        ("P-1202", "小臂", "p1202-小臂.pdf", "parsed", False),
        ("P-1203", "腕部", "p1203-腕部.pdf", "parsed", False),
        ("P-1003", "电机安装板", "p1003-电机安装板.pdf", "parsed", False),
        ("P-1301", "控制箱", "p1301-控制箱.pdf", "parsed", False),
        ("P-1302", "控制面板", "p1302-控制面板.pdf", "parsed", True),
    ]
    parts = []
    for num, name, fname, status, has_bom in parts_data:
        d = _create_drawing(session, num, name, filename=fname, status=status, has_bom=has_bom)
        parts.append(d)
    return parts


def _create_drawing(session, drawing_number, drawing_name,
                    filename="", status="parsed", has_bom=False):
    d = Drawing(
        id=uuid.uuid4(),
        filename=filename,
        drawing_number=drawing_number,
        drawing_name=drawing_name,
        file_path=f"uploads/drawings/{filename}" if filename else "",
        has_bom=has_bom,
        page_count=1,
        folder_path="",
        status=status,
    )
    session.add(d)
    session.flush()
    return d


def _create_bom_items(session, drawing_id, items):
    """Create BOM items.

    items: list of (item_no, part_number, part_name, quantity, material, remark, child_drawing_id)
    """
    for item_no, pn, name, qty, material, remark, child_id in items:
        item = BOMItem(
            id=uuid.uuid4(),
            drawing_id=drawing_id,
            child_drawing_id=child_id,
            item_no=item_no,
            part_number=pn,
            part_name=name,
            quantity=qty,
            material=material,
            remark=remark,
            level=0,
        )
        session.add(item)
    session.flush()


def _print_summary(session):
    drawings = session.query(Drawing).order_by(Drawing.drawing_number).all()
    bom_count = session.query(BOMItem).count()

    print(f"\n{'='*60}")
    print(f"  BOM 测试数据已生成")
    print(f"  图纸数: {len(drawings)}  |  BOM条目数: {bom_count}")
    print(f"{'='*60}")
    print(f"  {'图号':<16} {'图名':<16} {'状态':<10} BOM数")
    print(f"  {'-'*54}")

    for d in drawings:
        cnt = session.query(BOMItem).filter(BOMItem.drawing_id == d.id).count()
        status = d.status
        has = "有" if d.has_bom else "无"
        print(f"  {d.drawing_number:<16} {d.drawing_name:<16} {status:<10} {cnt}")

    print(f"\n  层级结构:")
    _print_tree(session)


def _print_tree(session, parent_number=None, indent=0, visited=None):
    """Recursively print BOM tree."""
    if visited is None:
        visited = set()

    query = session.query(Drawing)
    if parent_number is None:
        # Find top-level assemblies (not referenced as child by any BOM item)
        all_child_ids = {
            r[0] for r in session.query(BOMItem.child_drawing_id)
            .filter(BOMItem.child_drawing_id.isnot(None))
            .all()
        }
        drawings = query.order_by(Drawing.drawing_number).all()
        roots = [d for d in drawings if d.id not in all_child_ids]
        for r in roots:
            _print_tree(session, r.drawing_number, 0, visited)
    elif parent_number not in visited:
        visited.add(parent_number)
        parent = query.filter(Drawing.drawing_number == parent_number).first()
        if not parent:
            return

        _print_prefix(indent, f"📐 {parent.drawing_number} {parent.drawing_name}")

        items = (
            session.query(BOMItem)
            .filter(BOMItem.drawing_id == parent.id)
            .order_by(BOMItem.item_no)
            .all()
        )
        for item in items:
            if item.child_drawing_id:
                child = session.query(Drawing).filter(
                    Drawing.id == item.child_drawing_id
                ).first()
                if child:
                    _print_tree(session, child.drawing_number, indent + 1, visited)
                else:
                    _print_prefix(indent + 1, f"🔗 {item.part_number} {item.part_name} (子图纸已删除)")
            else:
                _print_prefix(indent + 1, f"🔧 {item.part_number} {item.part_name} x{item.quantity}")


def _print_prefix(indent, text):
    prefix = "  " * indent
    connector = "└─ " if indent > 0 else ""
    print(f"  {prefix}{connector}{text}")


if __name__ == "__main__":
    seed()
