import uuid
from app.db.drawing_models import Drawing, BOMItem


def test_create_drawing(session):
    d = Drawing(id=uuid.uuid4(), filename="test.pdf", drawing_number="ZL50-001")
    session.add(d)
    session.commit()

    saved = session.query(Drawing).filter_by(drawing_number="ZL50-001").first()
    assert saved is not None
    assert saved.filename == "test.pdf"
    assert saved.status == "parsing"


def test_create_bom_item(session):
    drawing_id = uuid.uuid4()
    d = Drawing(id=drawing_id, filename="asm.pdf", drawing_number="ASM-001")
    session.add(d)

    item = BOMItem(
        drawing_id=drawing_id,
        item_no=1,
        part_number="PT-001",
        part_name="齿轮轴",
        quantity=2,
    )
    session.add(item)
    session.commit()

    saved = session.query(BOMItem).filter_by(drawing_id=drawing_id).all()
    assert len(saved) == 1
    assert saved[0].part_number == "PT-001"
    assert saved[0].quantity == 2


def test_bom_item_child_link(session):
    parent_id = uuid.uuid4()
    child_id = uuid.uuid4()
    session.add(Drawing(id=parent_id, drawing_number="ASM-001"))
    session.add(Drawing(id=child_id, drawing_number="PT-001"))

    item = BOMItem(drawing_id=parent_id, child_drawing_id=child_id,
                   item_no=1, part_number="PT-001", part_name="轴")
    session.add(item)
    session.commit()

    saved = session.query(BOMItem).first()
    assert str(saved.child_drawing_id) == str(child_id)
