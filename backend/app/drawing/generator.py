"""PDF engineering drawing generator with title block and BOM table.

Generates A4 portrait drawings following GB/T 14689-2008 standard layout:
  - Inner frame with binding edge (left margin 25mm, others 5mm)
  - Title block (标题栏) in bottom-right corner
  - BOM table (明细表) extending upward from title block

Usage:
    from app.drawing.generator import generate_drawing_pdf
    pdf_bytes = generate_drawing_pdf(drawing_data, bom_items)
"""

import os

from fpdf import FPDF

# Chinese font paths to try (in order of preference)
_CHINESE_FONT_PATHS = [
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "/app/fonts/NotoSansSC-Regular.ttf",
]

# A4 dimensions in mm
A4_W = 210
A4_H = 297

# Inner frame margins (GB/T 14689)
LEFT_MARGIN = 25
RIGHT_MARGIN = 5
TOP_MARGIN = 5
BOTTOM_MARGIN = 5

# Derived dimensions
INNER_W = A4_W - LEFT_MARGIN - RIGHT_MARGIN  # 180mm
INNER_H = A4_H - TOP_MARGIN - BOTTOM_MARGIN  # 287mm

# Title block dimensions
TITLE_H = 56  # total height of title block
TITLE_W = INNER_W  # full width of inner frame

# BOM column widths (in mm)
BOM_COLS = [
    ("序号", 10),
    ("代号", 32),
    ("名称", 48),
    ("数量", 14),
    ("材料", 38),
    ("备注", INNER_W - 10 - 32 - 48 - 14 - 38),
]
BOM_ROW_H = 7  # row height

# Title block row layout: (label, key, colspan)
TITLE_ROWS = [
    [
        ("图号", "drawing_number", 1),
        ("", "drawing_number_val", 3),
    ],
    [
        ("图名", "drawing_name", 1),
        ("", "drawing_name_val", 3),
    ],
    [
        ("材料", "material", 1),
        ("", "material_val", 1),
        ("比例", "scale", 1),
        ("", "scale_val", 1),
    ],
    [
        ("重量", "weight", 1),
        ("", "weight_val", 1),
        ("共 张", "sheet_total", 1),
        ("第 张", "sheet_number", 1),
    ],
    [
        ("制图", "drafter_label", 1),
        ("", "drafter", 1),
        ("审核", "reviewer_label", 1),
        ("", "reviewer", 1),
    ],
    [
        ("日期", "date_label", 1),
        ("", "date", 1),
        ("日期", "review_date_label", 1),
        ("", "review_date", 1),
    ],
    [
        ("企业名称", "company_name", 4),
    ],
]

def _find_chinese_font() -> str:
    """Find the first available Chinese font file path."""
    for path in _CHINESE_FONT_PATHS:
        if os.path.exists(path):
            return path
    # Fallback: try to find any CJK font
    import subprocess
    try:
        result = subprocess.run(
            ["fc-match", "-f", "%{file}", "sans-serif:lang=zh"],
            capture_output=True, text=True, timeout=5,
        )
        path = result.stdout.strip()
        if path and os.path.exists(path):
            return path
    except Exception:
        pass
    return ""


_CHINESE_FONT_CACHE: str | None = None


def _get_chinese_font() -> str:
    global _CHINESE_FONT_CACHE
    if _CHINESE_FONT_CACHE is None:
        _CHINESE_FONT_CACHE = _find_chinese_font()
    return _CHINESE_FONT_CACHE


class DrawingPDF(FPDF):
    """PDF document for engineering drawing generation."""

    def __init__(self):
        super().__init__(unit="mm", format="A4")
        font_path = _get_chinese_font()
        if not font_path:
            raise RuntimeError(
                "No Chinese font found. Install fonts-wqy-microhei or set "
                "_CHINESE_FONT_PATHS to a valid font path."
            )
        self.add_font("zh", "", font_path, collection_font_number=0)

    def _zh(self, size: int = 3.5):
        """Set Chinese font."""
        self.set_font("zh", "", size)

    def _draw_inner_frame(self):
        """Draw the inner frame border."""
        self.set_line_width(0.5)
        self.rect(LEFT_MARGIN, TOP_MARGIN, INNER_W, INNER_H)

    def _draw_title_block(self, data: dict):
        """Draw title block in bottom-right corner of inner frame."""
        tb_x = LEFT_MARGIN
        tb_y = TOP_MARGIN + INNER_H - TITLE_H

        # Draw outer border
        self.set_line_width(0.5)
        self.rect(tb_x, tb_y, TITLE_W, TITLE_H)

        # Calculate row heights (equally divide TITLE_H)
        n_rows = len(TITLE_ROWS)
        row_h = TITLE_H / n_rows
        self.set_line_width(0.25)

        for row_idx, row_def in enumerate(TITLE_ROWS):
            y = tb_y + row_idx * row_h
            n_cols = len(row_def)
            # Calculate column widths based on colspan
            col_widths = []
            total_colspan = sum(c[2] for c in row_def)
            for _, _, colspan in row_def:
                col_widths.append(TITLE_W * colspan / total_colspan)

            x = tb_x
            for col_idx, (label, key, colspan) in enumerate(row_def):
                w = col_widths[col_idx]
                # Draw cell border
                self.rect(x, y, w, row_h)

                # Draw text
                text = ""
                if label:
                    text = label
                elif key in data and data[key]:
                    text = str(data[key])

                if text:
                    self._zh(3.5 if label else 4)
                    # Label text is right-aligned to the left of its cell
                    # Value text is left-aligned
                    if label:
                        self.set_xy(x + 1, y + (row_h - 4) / 2)
                        self.cell(w - 2, 4, text, align="L")
                    else:
                        self.set_xy(x + 1, y + (row_h - 4) / 2)
                        self.cell(w - 2, 4, text, align="L")
                x += w

    def _draw_bom_table(self, bom_items: list[dict]):
        """Draw BOM table above the title block.

        Grows upward from title block top edge.
        """
        tb_y = TOP_MARGIN + INNER_H - TITLE_H

        n_rows = len(bom_items)

        # Calculate total height needed
        header_h = 8
        total_h = header_h + n_rows * BOM_ROW_H

        # If too tall, reduce row height
        max_bom_h = tb_y - TOP_MARGIN - 5  # leave 5mm bottom margin
        actual_row_h = BOM_ROW_H
        if total_h > max_bom_h:
            actual_row_h = max(4, (max_bom_h - header_h) / n_rows)
            total_h = header_h + n_rows * actual_row_h

        bom_top = tb_y - total_h
        bx = LEFT_MARGIN
        by = bom_top

        # Draw header row
        self.set_line_width(0.5)
        self.set_fill_color(240, 240, 240)  # light gray background for header
        x = bx
        for col_name, col_w in BOM_COLS:
            self.rect(x, by, col_w, header_h)
            self.set_xy(x, by + (header_h - 4) / 2)
            self._zh(3.5)
            self.cell(col_w, 4, col_name, align="C")
            x += col_w

        # Draw data rows
        self.set_fill_color(255, 255, 255)
        for row_idx, item in enumerate(bom_items):
            y = by + header_h + row_idx * actual_row_h
            x = bx
            values = [
                str(item.get("item_no", "") or ""),
                item.get("part_number", ""),
                item.get("part_name", ""),
                str(item.get("quantity", "") or ""),
                item.get("material", ""),
                item.get("remark", ""),
            ]
            for col_idx, (col_name, col_w) in enumerate(BOM_COLS):
                self.rect(x, y, col_w, actual_row_h)
                val = values[col_idx] if col_idx < len(values) else ""
                self.set_xy(x + 0.5, y + (actual_row_h - 3.5) / 2)
                self._zh(3)
                align = "C" if col_idx in (0, 3) else "L"
                self.cell(col_w - 1, 3.5, val, align=align)
                x += col_w


def generate_drawing_pdf(
    drawing_data: dict,
    bom_items: list[dict] | None = None,
) -> bytes:
    """Generate a PDF engineering drawing with title block and BOM table.

    Args:
        drawing_data: dict with keys:
            - drawing_number (str): 图号
            - drawing_name (str): 图名
            - material (str, optional): 材料
            - scale (str, optional): 比例, default "1:1"
            - weight (str, optional): 重量
            - sheet_total (str, optional): 共几张
            - sheet_number (str, optional): 第几张
            - drafter (str, optional): 制图人
            - reviewer (str, optional): 审核人
            - date (str, optional): 日期
            - review_date (str, optional): 审核日期
            - company_name (str, optional): 企业名称
        bom_items: list of dicts with keys:
            - item_no (int/str): 序号
            - part_number (str): 代号/图号
            - part_name (str): 名称
            - quantity (int/str): 数量
            - material (str, optional): 材料
            - remark (str, optional): 备注

    Returns:
        PDF content as bytes.
    """
    pdf = DrawingPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=False)

    # Prepare title block data with defaults
    tb_data = {
        "drawing_number_val": drawing_data.get("drawing_number", ""),
        "drawing_name_val": drawing_data.get("drawing_name", ""),
        "material_val": drawing_data.get("material", ""),
        "scale_val": drawing_data.get("scale", "1:1"),
        "weight_val": drawing_data.get("weight", ""),
        "sheet_total": drawing_data.get("sheet_total", ""),
        "sheet_number": drawing_data.get("sheet_number", ""),
        "drafter": drawing_data.get("drafter", ""),
        "reviewer": drawing_data.get("reviewer", ""),
        "date": drawing_data.get("date", ""),
        "review_date": drawing_data.get("review_date", ""),
        "company_name": drawing_data.get("company_name", ""),
    }

    # Draw elements
    pdf._draw_inner_frame()
    pdf._draw_title_block(tb_data)
    if bom_items:
        pdf._draw_bom_table(bom_items)

    return bytes(pdf.output())
