"""Tests for part number matching logic."""
from app.drawing.matcher import match_drawing_number


def test_exact_match():
    assert match_drawing_number("PT-001", "PT-001") is True


def test_exact_match_with_suffix():
    assert match_drawing_number("PT-001", "PT-001.pdf") is True


def test_filename_prefix_match():
    assert match_drawing_number("ZL50-001", "ZL50-001-01.pdf") is True


def test_normalized_match():
    assert match_drawing_number("PT001", "PT-001.pdf") is True
    assert match_drawing_number("PT-001", "PT001.pdf") is True


def test_no_match():
    assert match_drawing_number("PT-001", "ZL50-002.pdf") is False


def test_empty_number():
    assert match_drawing_number("", "anything.pdf") is False
    assert match_drawing_number("anything", "") is False


def test_match_bom_items_to_drawings_matches():
    """BOM entries should match available drawings."""
    from app.drawing.matcher import match_bom_items_to_drawings

    class MockDrawing:
        def __init__(self, drawing_number, filename):
            self.drawing_number = drawing_number
            self.filename = filename

    drawings = [
        MockDrawing("PT-001", "pt001.pdf"),
        MockDrawing("PT-002", "pt002.pdf"),
    ]
    bom = [
        {"part_number": "PT-001", "part_name": "轴"},
        {"part_number": "PT-002", "part_name": "齿轮"},
        {"part_number": "PT-999", "part_name": "未知"},
    ]

    results = match_bom_items_to_drawings(bom, drawings)
    assert len(results) == 3
    # First two should match
    assert results[0][1] is not None
    assert results[0][1].drawing_number == "PT-001"
    assert results[1][1] is not None
    assert results[1][1].drawing_number == "PT-002"
    # Last should not match
    assert results[2][1] is None


def test_match_bom_items_to_drawings_empty():
    """Empty BOM or drawing list should not crash."""
    from app.drawing.matcher import match_bom_items_to_drawings

    assert match_bom_items_to_drawings([], []) == []
    result = match_bom_items_to_drawings([{"part_number": "X"}], [])
    assert len(result) == 1
    assert result[0][1] is None
