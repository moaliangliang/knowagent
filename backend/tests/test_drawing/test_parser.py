"""Tests for PDF drawing parser using mock word data (no real PDF needed)."""
from app.drawing.parser import (
    normalize_words,
    detect_title_block,
    detect_bom_header,
    parse_bom_rows,
)


def make_word(x0, y0, x1, y1, text):
    return (x0, y0, x1, y1, text, 0, 0, 0)


class MockPageRect:
    width = 420
    height = 297


def test_normalize_words():
    words = [
        make_word(300, 260, 310, 270, "图号"),
        make_word(315, 260, 340, 270, "ZL50-001"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    assert abs(normalized[0]["x"] - 71.4) < 0.1
    assert abs(normalized[0]["y"] - 87.5) < 0.1
    assert normalized[0]["text"] == "图号"


def test_detect_title_block_found():
    words = [
        make_word(285, 250, 295, 260, "图号"),
        make_word(300, 250, 330, 260, "ZL50-001"),
        make_word(285, 235, 295, 245, "图名"),
        make_word(300, 235, 320, 245, "变速箱"),
        make_word(285, 220, 295, 230, "材料"),
        make_word(300, 220, 315, 230, "HT200"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    result = detect_title_block(normalized)
    assert result is not None
    assert result["drawing_number"] == "ZL50-001"
    assert result["drawing_name"] == "变速箱"


def test_detect_title_block_not_found():
    words = [make_word(10, 10, 50, 20, "这是一张零件图")]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    result = detect_title_block(normalized)
    assert result is None


def test_detect_bom_header():
    words = [
        make_word(10, 180, 25, 190, "序号"),
        make_word(30, 180, 60, 190, "代号"),
        make_word(120, 180, 140, 190, "名称"),
        make_word(230, 180, 245, 190, "数量"),
        make_word(270, 180, 300, 190, "材料"),
        make_word(350, 180, 380, 190, "备注"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    header = detect_bom_header(normalized, title_block_bottom_y=62)
    assert header is not None
    assert "序号" in header["columns"]
    assert "代号" in header["columns"] or "图号" in header["columns"]


def test_parse_bom_rows():
    words = [
        make_word(10, 180, 25, 190, "序号"),
        make_word(30, 180, 60, 190, "代号"),
        make_word(120, 180, 140, 190, "名称"),
        make_word(230, 180, 245, 190, "数量"),
        make_word(10, 150, 25, 160, "1"),
        make_word(30, 150, 60, 160, "PT-001"),
        make_word(120, 150, 140, 160, "齿轮轴"),
        make_word(230, 150, 240, 160, "2"),
        make_word(10, 165, 25, 175, "2"),
        make_word(30, 165, 60, 175, "PT-002"),
        make_word(120, 165, 140, 175, "轴承"),
        make_word(230, 165, 240, 175, "4"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    header = detect_bom_header(normalized, title_block_bottom_y=62)
    rows = parse_bom_rows(normalized, header, header_top_y=62)

    assert len(rows) == 2
    assert rows[0]["part_number"] == "PT-001"
    assert rows[0]["part_name"] == "齿轮轴"
    assert rows[0]["quantity"] == "2"
    assert rows[1]["part_number"] == "PT-002"


def test_parse_bom_rows_empty_when_no_rows():
    words = [
        make_word(10, 180, 25, 190, "序号"),
        make_word(30, 180, 60, 190, "代号"),
        make_word(120, 180, 140, 190, "名称"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    header = detect_bom_header(normalized, title_block_bottom_y=62)
    rows = parse_bom_rows(normalized, header, header_top_y=62)
    assert rows == []
