"""Tests for Excel BOM parser using in-memory xlsx generation."""
from io import BytesIO
import openpyxl
from app.drawing.excel_parser import parse_excel_bom


def _make_xlsx(rows):
    """Create an in-memory xlsx with header + data rows."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "BOM"
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def test_parse_excel_bom_basic():
    buf = _make_xlsx([
        ["序号", "图号", "名称", "数量", "材料", "备注"],
        [1, "PT-001", "齿轮轴", 2, "40Cr", ""],
        [2, "PT-002", "轴承", 4, "轴承钢", "外购"],
    ])
    result = parse_excel_bom(buf)
    assert len(result) == 2
    assert result[0]["part_number"] == "PT-001"
    assert result[0]["quantity"] == 2
    assert result[1]["part_number"] == "PT-002"
    assert result[1]["remark"] == "外购"


def test_parse_excel_bom_different_headers():
    buf = _make_xlsx([
        ["序号", "代号", "零件名称", "数量", "材料"],
        [1, "CL-001", "箱体", 1, "HT200"],
    ])
    result = parse_excel_bom(buf)
    assert len(result) == 1
    assert result[0]["part_number"] == "CL-001"
    assert result[0]["part_name"] == "箱体"


def test_parse_excel_bom_empty():
    buf = _make_xlsx([["序号", "图号", "名称", "数量"]])
    result = parse_excel_bom(buf)
    assert result == []


def test_parse_excel_bom_auto_detect_header():
    """Auto-detect header row even if not first row."""
    buf = _make_xlsx([
        ["BOM表", "", "", ""],
        ["序号", "图号", "名称", "数量"],
        [1, "PT-001", "轴", 1],
    ])
    result = parse_excel_bom(buf)
    assert len(result) == 1
    assert result[0]["part_number"] == "PT-001"
