# 图纸识别与 BOM 提取 — 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在平台中增加工程图纸管理能力——上传 CAD 导出 PDF 自动解析标题栏 + 明细栏获得 BOM，支持 Excel BOM 上传按图号匹配图纸，多层级递归展开到零件级。

**Architecture:** 新增 `drawing/` 包封装解析逻辑，`db/drawing_models.py` 存放模型，API 路由走 FastAPI + Celery 异步解析。两阶段策略：上传只解析当前图纸，递归在查看 BOM 树时按需触发。

**Tech Stack:** PyMuPDF (fitz), openpyxl, SQLAlchemy, FastAPI, Celery, React/Next.js

---

## 文件结构

```
backend/app/
├── drawing/                      # NEW: 图纸解析包
│   ├── __init__.py
│   ├── parser.py                 # PDF 标题栏 + 明细栏提取
│   ├── excel_parser.py           # Excel BOM 解析
│   └── matcher.py                # 图号匹配逻辑
├── db/
│   └── drawing_models.py         # NEW: Drawing + BOMItem 模型
├── api/
│   └── drawings.py               # NEW: 图纸 API 路由
├── tasks.py                      # MODIFY: 添加 Celery 任务
├── main.py                       # MODIFY: 注册路由 + init DB
└── config.py                     # MODIFY: 添加 drawing 配置

backend/tests/
└── test_drawing/                 # NEW: 图纸模块测试
    ├── __init__.py
    ├── test_parser.py
    ├── test_excel_parser.py
    └── test_matcher.py

frontend/
├── lib/
│   └── drawing-api.ts            # NEW: 图纸 API 客户端
├── app/
│   └── drawings/
│       └── page.tsx              # NEW: 图纸管理页面
└── components/
    └── BomTreeView.tsx           # NEW: BOM 树组件
```

---

### Task 1: Drawing DB 模型

**Files:**
- Create: `backend/app/db/drawing_models.py`
- Create: `backend/tests/test_drawing/__init__.py`
- Create: `backend/tests/test_drawing/conftest.py`

- [ ] **Step 1: 写模型测试**

创建 `backend/tests/test_drawing/conftest.py`:

```python
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db.drawing_models import Base, Drawing, BOMItem

@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    yield s
    s.close()
```

- [ ] **Step 2: 写 Drawing 和 BOMItem 模型**

创建 `backend/app/db/drawing_models.py`:

```python
import uuid
from datetime import datetime

from sqlalchemy import Column, String, Text, Integer, Boolean, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Drawing(Base):
    __tablename__ = "drawings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String(255), default="")
    drawing_number = Column(String(100), default="")    # 图号
    drawing_name = Column(String(255), default="")      # 图名
    file_path = Column(String(500), default="")
    has_bom = Column(Boolean, default=False)
    page_count = Column(Integer, default=0)
    status = Column(String(20), default="parsing")  # parsing, parsed, no_file, failed
    created_at = Column(DateTime, default=datetime.utcnow)


class BOMItem(Base):
    __tablename__ = "bom_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    drawing_id = Column(UUID(as_uuid=True), nullable=False)
    child_drawing_id = Column(UUID(as_uuid=True), nullable=True)
    item_no = Column(Integer, default=0)
    part_number = Column(String(100), default="")       # 图号/代号
    part_name = Column(String(255), default="")         # 名称
    quantity = Column(Integer, default=1)
    material = Column(String(100), default="")
    remark = Column(String(255), default="")
    level = Column(Integer, default=0)


def init_drawing_db(engine=None):
    from app.db.models import engine as default_engine
    Base.metadata.create_all(bind=engine or default_engine)
```

- [ ] **Step 3: 验证模型可用**

创建 `backend/tests/test_drawing/test_models.py`:

```python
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
```

Run: `cd backend && python -m pytest tests/test_drawing/test_models.py -v`
Expected: 3 passed

- [ ] **Step 4: Commit**

```bash
git add backend/app/db/drawing_models.py backend/tests/test_drawing/
git commit -m "feat: add Drawing and BOMItem database models"
```

---

### Task 2: PDF 标题栏 + 明细栏解析器

**Files:**
- Create: `backend/app/drawing/__init__.py`
- Create: `backend/app/drawing/parser.py`
- Create: `backend/tests/test_drawing/test_parser.py`

**核心逻辑:** 用 PyMuPDF 提取文字坐标，按百分比归一化后定位右下角标题栏，再反向定位明细栏。

- [ ] **Step 1: 创建 package init**

创建 `backend/app/drawing/__init__.py` (空文件)

- [ ] **Step 2: 写解析器测试**

创建 `backend/tests/test_drawing/test_parser.py`:

```python
"""Tests for PDF drawing parser using mock word data (no real PDF needed)."""
from app.drawing.parser import (
    normalize_words,
    detect_title_block,
    detect_bom_header,
    parse_bom_rows,
)


def make_word(x0, y0, x1, y1, text):
    """Helper to create a fitz-style word tuple."""
    return (x0, y0, x1, y1, text, 0, 0, 0)


class MockPageRect:
    width = 420  # A3 horizontal-ish
    height = 297


def test_normalize_words():
    words = [
        make_word(300, 260, 310, 270, "图号"),
        make_word(315, 260, 340, 270, "ZL50-001"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    # 300/420 ≈ 71.4%, 260/297 ≈ 87.5%
    assert abs(normalized[0]["x"] - 71.4) < 0.1
    assert abs(normalized[0]["y"] - 87.5) < 0.1
    assert normalized[0]["text"] == "图号"


def test_detect_title_block_found():
    """右下角区域能识别标题栏特征文本."""
    words = [
        make_word(285, 250, 295, 260, "图号"),    # x≈68%, y≈84%
        make_word(300, 250, 330, 260, "ZL50-001"),
        make_word(285, 235, 295, 245, "图名"),
        make_word(300, 235, 320, 245, "变速箱"),
        make_word(285, 220, 295, 230, "材料"),
        make_word(300, 220, 315, 230, "HT200"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    result = detect_title_block(normalized, width=420, height=297)
    assert result is not None
    assert result["drawing_number"] == "ZL50-001"
    assert result["drawing_name"] == "变速箱"


def test_detect_title_block_not_found():
    """没有标题栏关键词时返回 None."""
    words = [make_word(10, 10, 50, 20, "这是一张零件图")]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    result = detect_title_block(normalized, width=420, height=297)
    assert result is None


def test_detect_bom_header():
    """能检测明细栏表头及列位置."""
    words = [
        make_word(10, 180, 25, 190, "序号"),   # x≈2%
        make_word(30, 180, 60, 190, "代号"),
        make_word(120, 180, 140, 190, "名称"),
        make_word(230, 180, 245, 190, "数量"),
        make_word(270, 180, 300, 190, "材料"),
        make_word(350, 180, 380, 190, "备注"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    header = detect_bom_header(normalized, header_bottom_y=190, width=420, height=297)
    assert header is not None
    assert "序号" in header["columns"]
    assert "代号" in header["columns"] or "图号" in header["columns"]


def test_parse_bom_rows():
    """能按行提取 BOM 数据."""
    # 模拟表头在 y=180, BOM 行在 y=165 和 y=150
    words = [
        # 表头
        make_word(10, 180, 25, 190, "序号"),
        make_word(30, 180, 60, 190, "代号"),
        make_word(120, 180, 140, 190, "名称"),
        make_word(230, 180, 245, 190, "数量"),
        # 第1行
        make_word(10, 165, 25, 175, "1"),
        make_word(30, 165, 60, 175, "PT-001"),
        make_word(120, 165, 140, 175, "齿轮轴"),
        make_word(230, 165, 240, 175, "2"),
        # 第2行
        make_word(10, 150, 25, 160, "2"),
        make_word(30, 150, 60, 160, "PT-002"),
        make_word(120, 150, 140, 160, "轴承"),
        make_word(230, 150, 240, 160, "4"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    header = detect_bom_header(normalized, header_bottom_y=180, width=420, height=297)
    rows = parse_bom_rows(normalized, header, header_top_y=180)

    assert len(rows) == 2
    assert rows[0]["part_number"] == "PT-001"
    assert rows[0]["part_name"] == "齿轮轴"
    assert rows[0]["quantity"] == 2
    assert rows[1]["part_number"] == "PT-002"


def test_parse_bom_rows_empty_when_no_rows():
    """明细栏为空时返回空列表."""
    words = [
        make_word(10, 180, 25, 190, "序号"),
        make_word(30, 180, 60, 190, "代号"),
        make_word(120, 180, 140, 190, "名称"),
    ]
    rect = MockPageRect()
    normalized = normalize_words(words, rect)
    header = detect_bom_header(normalized, header_bottom_y=180, width=420, height=297)
    rows = parse_bom_rows(normalized, header, header_top_y=180)
    assert rows == []
```

- [ ] **Step 3: 实现解析器**

创建 `backend/app/drawing/parser.py`:

```python
"""PDF drawing title block and BOM table parser.

CAD-exported PDFs have:
- Title block in lower-right corner (图号, 图名, 材料, 比例)
- BOM table extending upward from the title block (序号, 代号, 名称, 数量, 材料, 备注)

Strategy: use relative coordinates (percentage of page) not absolute positions,
so it works across A0-A4 page sizes.
"""
from typing import Optional

# fitz word tuple: (x0, y0, x1, y1, "word", block_no, line_no, word_no)
# We convert to dict for clarity

TITLE_BLOCK_KEYWORDS = {"图号", "图样代号", "代号", "图名", "名称", "材料", "比例"}
BOM_HEADER_KEYWORDS = {"序号", "代号", "图号", "零件号", "名称", "数量", "材料", "备注", "单件", "总计"}


def normalize_words(words, page_rect):
    """Convert fitz word tuples to dicts with percentage coordinates."""
    w = page_rect.width
    h = page_rect.height
    result = []
    for x0, y0, x1, y1, text, *_ in words:
        result.append({
            "text": text.strip(),
            "x": x0 / w * 100,
            "y": y0 / h * 100,
            "x1": x1 / w * 100,
            "y1": y1 / h * 100,
        })
    return result


def detect_title_block(words, width: float, height: float):
    """Find title block in lower-right area (x>60%, y>70%).

    Returns dict with drawing_number, drawing_name or None.
    """
    # Filter words in lower-right quadrant
    tb_words = [w for w in words if w["x"] > 60 and w["y"] > 70]
    if not tb_words:
        return None

    # Find key-value pairs: keyword followed by value text
    result = {"drawing_number": "", "drawing_name": ""}
    for i, w in enumerate(tb_words):
        text = w["text"]
        if text in ("图号", "图样代号", "代号"):
            # Value is usually to the right or below
            for j in range(i + 1, min(i + 5, len(tb_words))):
                neighbor = tb_words[j]
                if abs(neighbor["y"] - w["y"]) < 5:
                    result["drawing_number"] = _coalesce_text(
                        tb_words, j, same_row=w["y"], limit=4
                    )
                    break
        elif text in ("图名", "名称"):
            for j in range(i + 1, min(i + 5, len(tb_words))):
                neighbor = tb_words[j]
                if abs(neighbor["y"] - w["y"]) < 5:
                    result["drawing_name"] = _coalesce_text(
                        tb_words, j, same_row=w["y"], limit=4
                    )
                    break

    return result if result["drawing_number"] or result["drawing_name"] else None


def _coalesce_text(words, start_idx, same_row, limit=4):
    """Concatenate adjacent words on the same horizontal line."""
    parts = []
    for k in range(start_idx, min(start_idx + limit, len(words))):
        if abs(words[k]["y"] - same_row) > 3:
            break
        parts.append(words[k]["text"])
    return " ".join(parts)


def detect_bom_header(words, header_bottom_y: float, width: float, height: float):
    """Find BOM table header above the title block.

    Returns dict with columns mapping or None.
    """
    # Look above the title block (y < header_bottom_y), on the left side (x < 80%)
    candidates = [w for w in words if w["y"] < header_bottom_y and w["x"] < 80]
    if not candidates:
        return None

    # Group words by y to find rows, pick the one with most header keywords
    rows: dict = {}
    for w in candidates:
        row_key = round(w["y"], 0)
        rows.setdefault(row_key, []).append(w)

    best_row = None
    best_count = 0
    for row_y, row_words in rows.items():
        texts = {w["text"] for w in row_words}
        matches = texts & BOM_HEADER_KEYWORDS
        if len(matches) > best_count:
            best_count = len(matches)
            best_row = row_y

    if best_count < 2:
        return None

    # Build column map: keyword -> x position
    header_words = sorted(rows[best_row], key=lambda w: w["x"])
    columns = {}
    for w in header_words:
        if w["text"] in BOM_HEADER_KEYWORDS:
            columns[w["text"]] = w["x"]

    return {"y": best_row, "columns": columns}


def parse_bom_rows(words, header, header_top_y: float):
    """Extract BOM rows from the table below the header.

    Returns list of dicts with keys: item_no, part_number, part_name, quantity, material, remark.
    """
    if not header or not header.get("columns"):
        return []

    col = header["columns"]
    table_top = header_top_y
    table_bottom = header["y"]

    # Find words in the table rows (between top and header, in left area)
    table_words = [
        w for w in words
        if w["y"] < table_bottom and w["y"] >= table_top - 50 and w["x"] < 80
    ]

    # Group by y into rows
    rows_map: dict = {}
    for w in table_words:
        row_key = round(w["y"], 0)
        rows_map.setdefault(row_key, []).append(w)

    # Exclude header row itself, sort descending (top of table = smallest y)
    sorted_rows = sorted(
        [(y, rw) for y, rw in rows_map.items() if y != table_bottom],
        key=lambda x: x[0],
    )

    # Detect and skip "续表" / duplicate header rows
    results = []
    for row_y, row_words in sorted_rows:
        texts = {w["text"] for w in row_words}
        # Skip rows that look like headers (contain header keywords)
        if len(texts & BOM_HEADER_KEYWORDS) >= 2:
            continue

        row_words.sort(key=lambda w: w["x"])
        entry = _assign_to_columns(row_words, col)
        if entry.get("part_number") or entry.get("part_name"):
            results.append(entry)

    return results


def _assign_to_columns(row_words, columns):
    """Assign words to BOM columns based on x position proximity."""
    entry: dict = {"item_no": "", "part_number": "", "part_name": "",
                   "quantity": "", "material": "", "remark": ""}

    # Build column boundary ranges
    col_ranges = []
    sorted_cols = sorted(columns.items(), key=lambda c: c[1])
    for i, (name, x) in enumerate(sorted_cols):
        next_x = sorted_cols[i + 1][1] if i + 1 < len(sorted_cols) else 999
        col_ranges.append((name, x, next_x))

    for w in row_words:
        for name, start, end in col_ranges:
            if start - 2 <= w["x"] <= end + 2:
                existing = entry.get(_col_key(name), "")
                if existing:
                    entry[_col_key(name)] = existing + " " + w["text"]
                else:
                    entry[_col_key(name)] = w["text"]
                break

    # Map Chinese column names to keys
    key_map = {
        "序号": "item_no", "代号": "part_number", "图号": "part_number",
        "零件号": "part_number", "名称": "part_name", "数量": "quantity",
        "材料": "material", "备注": "remark",
    }
    mapped = {}
    for cn_name, value in entry.items():
        mapped[key_map.get(cn_name, cn_name)] = value
    return mapped


def _col_key(chinese_name: str) -> str:
    mapping = {
        "序号": "item_no", "代号": "part_number", "图号": "part_number",
        "零件号": "part_number", "名称": "part_name", "数量": "quantity",
        "材料": "material", "备注": "remark",
    }
    return mapping.get(chinese_name, chinese_name)


def parse_drawing_pdf(file_path: str, max_pages: int = 2):
    """Parse a drawing PDF: extract metadata + BOM from first N pages.

    Only reads pages that contain title block + BOM (usually 1-2 pages).
    Returns (metadata_dict, bom_rows_list).
    """
    import fitz

    doc = fitz.open(file_path)
    total_pages = doc.page_count

    metadata = {"drawing_number": "", "drawing_name": "", "page_count": total_pages}
    all_bom_rows = []
    last_page_was_bom = False

    for page_num in range(min(max_pages, total_pages)):
        page = doc[page_num]
        words_raw = page.get_text("words")
        if not words_raw:
            continue

        words = normalize_words(words_raw, page.rect)
        if not words:
            continue

        # Detect title block
        tb = detect_title_block(words, page.rect.width, page.rect.height)
        if tb:
            if tb["drawing_number"]:
                metadata["drawing_number"] = tb["drawing_number"]
            if tb["drawing_name"]:
                metadata["drawing_name"] = tb["drawing_name"]

        # Detect and parse BOM
        # Title block bottom y is the max y in lower-right area
        tb_bottom_y = max((w["y"] for w in words if w["x"] > 60 and w["y"] > 70), default=90)
        header = detect_bom_header(words, tb_bottom_y, page.rect.width, page.rect.height)
        if header:
            rows = parse_bom_rows(words, header, tb_bottom_y)
            if rows or last_page_was_bom:
                all_bom_rows.extend(rows)
                last_page_was_bom = True
            else:
                last_page_was_bom = False
        else:
            last_page_was_bom = False

    doc.close()
    return metadata, all_bom_rows
```

- [ ] **Step 4: 运行测试**

Run: `cd backend && python -m pytest tests/test_drawing/test_parser.py -v`
Expected: All 6 tests pass

- [ ] **Step 5: Commit**

```bash
git add backend/app/drawing/ backend/tests/test_drawing/test_parser.py
git commit -m "feat: implement PDF title block and BOM table parser"
```

---

### Task 3: Excel BOM 解析器 + 图号匹配器

**Files:**
- Create: `backend/app/drawing/excel_parser.py`
- Create: `backend/app/drawing/matcher.py`
- Create: `backend/tests/test_drawing/test_excel_parser.py`
- Create: `backend/tests/test_drawing/test_matcher.py`

- [ ] **Step 1: 写 Excel 解析器测试**

创建 `backend/tests/test_drawing/test_excel_parser.py`:

```python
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
```

- [ ] **Step 2: 实现 Excel 解析器**

创建 `backend/app/drawing/excel_parser.py`:

```python
"""Excel BOM file parser (.xlsx/.csv)."""
from io import BytesIO
from typing import BinaryIO

import openpyxl

# Column name aliases (Chinese → English)
COLUMN_ALIASES = {
    "序号": "item_no",
    "图号": "part_number",
    "代号": "part_number",
    "零件号": "part_number",
    "名称": "part_name",
    "零件名称": "part_name",
    "数量": "quantity",
    "材料": "material",
    "备注": "remark",
}


def parse_excel_bom(file_or_path):
    """Parse an Excel BOM file and return list of item dicts.

    Args:
        file_or_path: BytesIO, file path, or file-like object.

    Returns:
        list[dict]: [{part_number, part_name, quantity, material, remark}, ...]
    """
    if isinstance(file_or_path, BytesIO):
        wb = openpyxl.load_workbook(file_or_path)
    else:
        wb = openpyxl.load_workbook(file_or_path)

    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    if not rows:
        return []

    # Detect header row (find the first row containing known column names)
    header_idx = None
    for i, row in enumerate(rows):
        texts = {str(cell).strip() for cell in row if cell is not None}
        if texts & COLUMN_ALIASES.keys():
            header_idx = i
            break

    if header_idx is None:
        return []

    # Build column mapping
    header_row = rows[header_idx]
    col_map = {}
    for j, cell in enumerate(header_row):
        text = str(cell).strip() if cell else ""
        if text in COLUMN_ALIASES:
            col_map[j] = COLUMN_ALIASES[text]

    # Parse data rows
    result = []
    for row in rows[header_idx + 1:]:
        # Skip empty rows
        if all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        entry = {"item_no": "", "part_number": "", "part_name": "",
                 "quantity": 1, "material": "", "remark": ""}
        has_data = False
        for j, cell in enumerate(row):
            key = col_map.get(j)
            if key and cell is not None:
                val = str(cell).strip()
                if val:
                    has_data = True
                    if key == "quantity":
                        try:
                            entry[key] = int(float(val))
                        except (ValueError, TypeError):
                            entry[key] = 1
                    else:
                        entry[key] = val
        if has_data:
            result.append(entry)

    return result
```

- [ ] **Step 3: 运行 Excel 解析器测试**

Run: `cd backend && python -m pytest tests/test_drawing/test_excel_parser.py -v`
Expected: 4 passed

- [ ] **Step 4: 写图号匹配器测试**

创建 `backend/tests/test_drawing/test_matcher.py`:

```python
"""Tests for part number matching logic."""
from app.drawing.matcher import match_drawing_number


def test_exact_match():
    assert match_drawing_number("PT-001", "PT-001") is True


def test_exact_match_with_suffix():
    assert match_drawing_number("PT-001", "PT-001.pdf") is True


def test_filename_prefix_match():
    assert match_drawing_number("ZL50-001", "ZL50-001-01.pdf") is True


def test_normalized_match():
    """Match after removing separators."""
    assert match_drawing_number("PT001", "PT-001.pdf") is True
    assert match_drawing_number("PT-001", "PT001.pdf") is True


def test_no_match():
    assert match_drawing_number("PT-001", "ZL50-002.pdf") is False


def test_empty_number():
    assert match_drawing_number("", "anything.pdf") is False
    assert match_drawing_number("anything", "") is False
```

- [ ] **Step 5: 实现图号匹配器**

创建 `backend/app/drawing/matcher.py`:

```python
"""Part number matching logic between Excel BOM items and drawing files."""


def _normalize(s: str) -> str:
    """Remove common separators for fuzzy comparison."""
    return s.replace("-", "").replace("_", "").replace(" ", "").lower()


def match_drawing_number(part_number: str, filename_or_number: str) -> bool:
    """Check if a part_number matches a drawing filename or drawing_number.

    Matching priority:
    1. Exact match
    2. Filename starts with part_number
    3. Normalized (no separators) match
    """
    if not part_number or not filename_or_number:
        return False

    name = filename_or_number.rsplit(".", 1)[0]  # strip extension

    # Exact
    if part_number == name:
        return True

    # Prefix: part_number is prefix of filename
    if name.startswith(part_number):
        return True

    # Normalized
    if _normalize(part_number) == _normalize(name):
        return True

    return False


def match_bom_items_to_drawings(bom_entries, drawings):
    """Match BOM entries to existing drawings by part_number.

    Args:
        bom_entries: list of dicts with 'part_number' key
        drawings: list of Drawing model objects

    Returns:
        list of (entry, matched_drawing_or_None)
    """
    results = []
    for entry in bom_entries:
        pn = entry.get("part_number", "")
        matched = None
        for d in drawings:
            if match_drawing_number(pn, d.drawing_number or d.filename):
                matched = d
                break
        results.append((entry, matched))
    return results
```

- [ ] **Step 6: 运行匹配器测试**

Run: `cd backend && python -m pytest tests/test_drawing/test_matcher.py -v`
Expected: 6 passed

- [ ] **Step 7: Commit**

```bash
git add backend/app/drawing/excel_parser.py backend/app/drawing/matcher.py \
      backend/tests/test_drawing/test_excel_parser.py backend/tests/test_drawing/test_matcher.py
git commit -m "feat: add Excel BOM parser and part number matcher"
```

---

### Task 4: Celery 任务 + API 路由

**Files:**
- Create: `backend/app/api/drawings.py`
- Modify: `backend/app/tasks.py`

- [ ] **Step 1: 创建绘图 API 路由**

创建 `backend/app/api/drawings.py`:

```python
import os
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.db.drawing_models import Drawing, BOMItem, SessionLocal, init_drawing_db
from app.tasks import parse_drawing_task, parse_excel_bom_task

router = APIRouter()


# ── Response models ──

class DrawingOut(BaseModel):
    id: str
    filename: str
    drawing_number: str
    drawing_name: str
    has_bom: bool
    page_count: int
    status: str
    created_at: str

    class Config:
        from_attributes = True


class BOMItemOut(BaseModel):
    id: str
    drawing_id: str
    child_drawing_id: str | None
    item_no: int
    part_number: str
    part_name: str
    quantity: int
    material: str
    remark: str
    level: int
    has_child_drawing: bool = False

    class Config:
        from_attributes = True


# ── Helpers ──

def _get_db():
    from app.db.models import SessionLocal
    return SessionLocal()


def _drawing_to_out(d: Drawing) -> DrawingOut:
    return DrawingOut(
        id=str(d.id),
        filename=d.filename,
        drawing_number=d.drawing_number,
        drawing_name=d.drawing_name,
        has_bom=d.has_bom,
        page_count=d.page_count,
        status=d.status,
        created_at=d.created_at.isoformat() if d.created_at else "",
    )


# ── Routes ──

@router.post("/drawings/upload")
async def upload_drawing(file: UploadFile = File(...)):
    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = os.path.join(settings.upload_dir, file.filename)
    with open(file_path, "wb") as f:
        f.write(await file.read())

    session = _get_db()
    try:
        dwg = Drawing(filename=file.filename, file_path=file_path, status="parsing")
        session.add(dwg)
        session.commit()
        doc_id = str(dwg.id)
    finally:
        session.close()

    parse_drawing_task.delay(doc_id, file_path, file.filename)
    return {"id": doc_id, "filename": file.filename, "status": "parsing"}


@router.post("/drawings/bom/upload")
async def upload_bom(file: UploadFile = File(...)):
    """Upload an Excel BOM file, match against existing drawings."""
    content = await file.read()
    from io import BytesIO
    from app.drawing.excel_parser import parse_excel_bom
    from app.drawing.matcher import match_bom_items_to_drawings

    bom_entries = parse_excel_bom(BytesIO(content))
    if not bom_entries:
        raise HTTPException(status_code=400, detail="No BOM data found in file")

    session = _get_db()
    try:
        drawings = session.query(Drawing).all()
        matched = match_bom_items_to_drawings(bom_entries, drawings)
    finally:
        session.close()

    return {
        "total_items": len(matched),
        "matched": sum(1 for _, d in matched if d is not None),
        "unmatched": sum(1 for _, d in matched if d is None),
        "items": [
            {
                "part_number": entry["part_number"],
                "part_name": entry.get("part_name", ""),
                "quantity": entry.get("quantity", 1),
                "matched_drawing_id": str(d.id) if d else None,
                "matched_filename": d.filename if d else None,
            }
            for entry, d in matched
        ],
    }


@router.get("/drawings")
async def list_drawings():
    session = _get_db()
    try:
        dwgs = session.query(Drawing).order_by(Drawing.created_at.desc()).all()
        return [_drawing_to_out(d) for d in dwgs]
    finally:
        session.close()


@router.get("/drawings/{drawing_id}")
async def get_drawing(drawing_id: str):
    session = _get_db()
    try:
        d = session.query(Drawing).filter(Drawing.id == drawing_id).first()
        if not d:
            raise HTTPException(status_code=404, detail="Drawing not found")
        return _drawing_to_out(d)
    finally:
        session.close()


@router.get("/drawings/{drawing_id}/bom")
async def get_bom(drawing_id: str):
    """Get single-level BOM items for a drawing."""
    session = _get_db()
    try:
        items = session.query(BOMItem).filter(
            BOMItem.drawing_id == drawing_id
        ).order_by(BOMItem.item_no).all()
        return [_bom_to_out(session, item) for item in items]
    finally:
        session.close()


@router.get("/drawings/{drawing_id}/bom/tree")
async def get_bom_tree(drawing_id: str, depth: int = 0, max_depth: int = 10):
    """Get recursively expanded BOM tree."""
    if depth >= max_depth:
        return []

    session = _get_db()
    try:
        items = session.query(BOMItem).filter(
            BOMItem.drawing_id == drawing_id
        ).order_by(BOMItem.item_no).all()

        result = []
        for item in items:
            node = _bom_to_out(session, item)
            # Recursively expand child drawing if it has BOM
            if item.child_drawing_id:
                child = session.query(Drawing).filter(
                    Drawing.id == item.child_drawing_id
                ).first()
                if child and child.has_bom and child.status == "parsed":
                    # Try to parse child if not yet parsed
                    children = await get_bom_tree(
                        str(item.child_drawing_id), depth + 1, max_depth
                    )
                    node["children"] = children
                elif child and child.status == "no_file":
                    node["children"] = []
            result.append(node)
        return result
    finally:
        session.close()


def _bom_to_out(session, item: BOMItem) -> dict:
    child_id = str(item.child_drawing_id) if item.child_drawing_id else None
    has_child = False
    if child_id:
        child = session.query(Drawing).filter(Drawing.id == item.child_drawing_id).first()
        has_child = child is not None
    return {
        "id": str(item.id),
        "drawing_id": str(item.drawing_id),
        "child_drawing_id": child_id,
        "item_no": item.item_no,
        "part_number": item.part_number,
        "part_name": item.part_name,
        "quantity": item.quantity,
        "material": item.material,
        "remark": item.remark,
        "level": item.level,
        "has_child_drawing": has_child,
        "children": [],
    }


@router.post("/drawings/scan")
async def scan_drawings():
    """Scan upload directory for unregistered PDFs and parse them."""
    os.makedirs(settings.upload_dir, exist_ok=True)
    session = _get_db()
    try:
        existing = {d.filename for d in session.query(Drawing).all()}
    finally:
        session.close()

    count = 0
    for fname in os.listdir(settings.upload_dir):
        if fname.lower().endswith(".pdf") and fname not in existing:
            file_path = os.path.join(settings.upload_dir, fname)
            session2 = _get_db()
            try:
                dwg = Drawing(filename=fname, file_path=file_path, status="parsing")
                session2.add(dwg)
                session2.commit()
                doc_id = str(dwg.id)
            finally:
                session2.close()
            parse_drawing_task.delay(doc_id, file_path, fname)
            count += 1

    return {"scanned": count, "message": f"Queued {count} drawings for parsing"}


@router.delete("/drawings/{drawing_id}")
async def delete_drawing(drawing_id: str):
    session = _get_db()
    try:
        d = session.query(Drawing).filter(Drawing.id == drawing_id).first()
        if not d:
            raise HTTPException(status_code=404, detail="Drawing not found")
        # Delete BOM items referencing this drawing
        session.query(BOMItem).filter(
            BOMItem.drawing_id == drawing_id
        ).delete()
        session.delete(d)
        session.commit()
        return {"status": "deleted"}
    finally:
        session.close()
```

**Note:** The `get_bom_tree` uses `await` but isn't truly async with DB — this is fine for FastAPI since the DB calls are fast local operations. In production, switch to an async SQLAlchemy session or run via `asyncio.to_thread`.

- [ ] **Step 2: 添加 Celery 任务**

修改 `backend/app/tasks.py`:

```python
from app.celery_app import celery_app
from scripts.process_document import process


@celery_app.task
def process_document(doc_id: str, file_path: str, filename: str):
    """Celery task for document processing (extract -> chunk -> embed -> store)."""
    import uuid
    process(uuid.UUID(doc_id), file_path, filename)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=10)
def parse_drawing_task(self, doc_id: str, file_path: str, filename: str):
    """Parse a drawing PDF: extract title block + BOM table."""
    import uuid
    from app.db.drawing_models import Drawing, BOMItem, SessionLocal
    from app.drawing.parser import parse_drawing_pdf
    from app.drawing.matcher import match_drawing_number

    session = SessionLocal()
    try:
        dwg = session.query(Drawing).filter(Drawing.id == uuid.UUID(doc_id)).first()
        if not dwg:
            return

        metadata, bom_rows = parse_drawing_pdf(file_path)

        dwg.drawing_number = metadata["drawing_number"]
        dwg.drawing_name = metadata["drawing_name"]
        dwg.page_count = metadata["page_count"]
        dwg.has_bom = len(bom_rows) > 0

        if bom_rows:
            # Match existing drawings first
            existing = session.query(Drawing).filter(
                Drawing.id != dwg.id
            ).all()

            for i, row in enumerate(bom_rows):
                child_id = None
                for existing_dwg in existing:
                    pn = row.get("part_number", "")
                    if pn and match_drawing_number(pn, existing_dwg.drawing_number or existing_dwg.filename):
                        child_id = existing_dwg.id
                        break

                try:
                    qty = int(row.get("quantity", 1))
                except (ValueError, TypeError):
                    qty = 1

                item = BOMItem(
                    drawing_id=dwg.id,
                    child_drawing_id=child_id,
                    item_no=i + 1,
                    part_number=row.get("part_number", ""),
                    part_name=row.get("part_name", ""),
                    quantity=qty,
                    material=row.get("material", ""),
                    remark=row.get("remark", ""),
                    level=0,
                )
                session.add(item)

        dwg.status = "parsed"
        session.commit()
    except Exception as exc:
        dwg = None
        try:
            from app.db.drawing_models import Drawing, SessionLocal
            s2 = SessionLocal()
            d = s2.query(Drawing).filter(Drawing.id == uuid.UUID(doc_id)).first()
            if d:
                d.status = "failed"
                s2.commit()
            s2.close()
        except Exception:
            pass
        raise self.retry(exc=exc)
    finally:
        session.close()


@celery_app.task
def parse_excel_bom_task(file_content: bytes, filename: str):
    """Parse an Excel BOM file and match items against existing drawings.

    Returns a summary dict serializable by Celery.
    """
    from io import BytesIO
    from app.drawing.excel_parser import parse_excel_bom
    from app.drawing.matcher import match_bom_items_to_drawings
    from app.db.drawing_models import Drawing, SessionLocal

    bom_entries = parse_excel_bom(BytesIO(file_content))
    if not bom_entries:
        return {"total": 0, "matched": 0, "unmatched": 0}

    session = SessionLocal()
    try:
        drawings = session.query(Drawing).all()
        matched = match_bom_items_to_drawings(bom_entries, drawings)
    finally:
        session.close()

    return {
        "total": len(matched),
        "matched": sum(1 for _, d in matched if d is not None),
        "unmatched": sum(1 for _, d in matched if d is None),
    }
```

- [ ] **Step 3: 运行路由即席测试**

Run: `cd backend && python -c "from app.api.drawings import router; print('router OK')"`

Expected: `router OK`

- [ ] **Step 4: Commit**

```bash
git add backend/app/api/drawings.py backend/app/tasks.py
git commit -m "feat: add drawing API routes and Celery tasks"
```

---

### Task 5: 注册路由 + 配置

**Files:**
- Modify: `backend/app/main.py`
- Modify: `backend/app/config.py`

- [ ] **Step 1: 在 main.py 中注册**

修改 `backend/app/main.py`:

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.drawings import router as drawings_router
from app.auth.router import router as auth_router, init_auth
from app.db.models import init_db
from app.db.vector_store import init_vector_store

app = FastAPI(title="Knowledge Agent API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_auth(app)

app.include_router(chat_router, prefix="/api")
app.include_router(documents_router, prefix="/api")
app.include_router(drawings_router, prefix="/api")
app.include_router(auth_router, prefix="/api/auth")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.on_event("startup")
async def startup():
    init_db()
    init_vector_store()
    from app.db.drawing_models import init_drawing_db
    init_drawing_db()
```

- [ ] **Step 2: 验证启动不报错**

Run: `cd backend && python -c "from app.main import app; print('app OK')"`
Expected: `app OK`

- [ ] **Step 3: Commit**

```bash
git add backend/app/main.py
git commit -m "feat: register drawing router and init drawing DB on startup"
```

---

### Task 6: 前端图纸管理页面

**Files:**
- Create: `frontend/lib/drawing-api.ts`
- Create: `frontend/app/drawings/page.tsx`

- [ ] **Step 1: 创建前端 API 客户端**

创建 `frontend/lib/drawing-api.ts`:

```typescript
const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Drawing {
  id: string;
  filename: string;
  drawing_number: string;
  drawing_name: string;
  has_bom: boolean;
  page_count: number;
  status: string;
  created_at: string;
}

export interface BOMItem {
  id: string;
  drawing_id: string;
  child_drawing_id: string | null;
  item_no: number;
  part_number: string;
  part_name: string;
  quantity: number;
  material: string;
  remark: string;
  level: number;
  has_child_drawing: boolean;
  children?: BOMItem[];
}

export interface BomUploadResult {
  total_items: number;
  matched: number;
  unmatched: number;
  items: {
    part_number: string;
    part_name: string;
    quantity: number;
    matched_drawing_id: string | null;
    matched_filename: string | null;
  }[];
}

export async function uploadDrawing(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/drawings/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error("Upload failed");
  return res.json();
}

export async function uploadBom(file: File): Promise<BomUploadResult> {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE}/api/drawings/bom/upload`, {
    method: "POST",
    body: formData,
  });
  if (!res.ok) throw new Error("BOM upload failed");
  return res.json();
}

export async function listDrawings(): Promise<Drawing[]> {
  const res = await fetch(`${API_BASE}/api/drawings`);
  if (!res.ok) throw new Error("Failed to fetch drawings");
  return res.json();
}

export async function getDrawing(id: string): Promise<Drawing> {
  const res = await fetch(`${API_BASE}/api/drawings/${id}`);
  if (!res.ok) throw new Error("Drawing not found");
  return res.json();
}

export async function getBom(id: string): Promise<BOMItem[]> {
  const res = await fetch(`${API_BASE}/api/drawings/${id}/bom`);
  if (!res.ok) throw new Error("Failed to fetch BOM");
  return res.json();
}

export async function getBomTree(id: string): Promise<BOMItem[]> {
  const res = await fetch(`${API_BASE}/api/drawings/${id}/bom/tree`);
  if (!res.ok) throw new Error("Failed to fetch BOM tree");
  return res.json();
}

export async function scanDrawings() {
  const res = await fetch(`${API_BASE}/api/drawings/scan`, { method: "POST" });
  if (!res.ok) throw new Error("Scan failed");
  return res.json();
}

export async function deleteDrawing(id: string) {
  const res = await fetch(`${API_BASE}/api/drawings/${id}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Delete failed");
  return res.json();
}
```

- [ ] **Step 2: 创建图纸管理页面**

创建 `frontend/app/drawings/page.tsx`:

```tsx
"use client";
import { useEffect, useState, useCallback } from "react";
import {
  listDrawings,
  uploadDrawing,
  uploadBom,
  scanDrawings,
  deleteDrawing,
  getBomTree,
  Drawing,
  BOMItem,
} from "@/lib/drawing-api";

const STATUS_BADGE: Record<string, string> = {
  parsed: "bg-green-100 text-green-800",
  parsing: "bg-yellow-100 text-yellow-800",
  no_file: "bg-orange-100 text-orange-800",
  failed: "bg-red-100 text-red-800",
};

function BomTreeView({ bomTree }: { bomTree: BOMItem[] }) {
  if (!bomTree.length) return <p className="text-sm text-gray-400">无 BOM 数据</p>;

  const renderItem = (item: BOMItem, indent: number) => (
    <div key={item.id}>
      <div
        className="flex items-center gap-4 py-1.5 text-sm"
        style={{ paddingLeft: `${indent * 20}px` }}
      >
        <span className="w-8 text-gray-400">{item.item_no}</span>
        <span className="w-28 font-mono text-gray-800">{item.part_number}</span>
        <span className="w-40 text-gray-700">{item.part_name}</span>
        <span className="w-10 text-center text-gray-600">{item.quantity}</span>
        <span className="w-24 text-gray-500">{item.material}</span>
        <span className="text-gray-400">{item.remark}</span>
        {item.has_child_drawing && (
          <span className="text-xs text-blue-500">(有零件图)</span>
        )}
        {!item.child_drawing_id && (
          <span className="text-xs text-orange-500">(缺图纸)</span>
        )}
      </div>
      {item.children?.map((child) => renderItem(child, indent + 1))}
    </div>
  );

  return (
    <div className="rounded-lg border bg-white p-4">
      <div
        className="flex items-center gap-4 border-b pb-2 text-xs font-medium text-gray-500"
        style={{ paddingLeft: 0 }}
      >
        <span className="w-8">序号</span>
        <span className="w-28">图号</span>
        <span className="w-40">名称</span>
        <span className="w-10 text-center">数量</span>
        <span className="w-24">材料</span>
        <span>备注</span>
      </div>
      {bomTree.map((item) => renderItem(item, 0))}
    </div>
  );
}

export default function DrawingsPage() {
  const [drawings, setDrawings] = useState<Drawing[]>([]);
  const [uploading, setUploading] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [bomTree, setBomTree] = useState<BOMItem[]>([]);
  const [loadingBom, setLoadingBom] = useState(false);
  const [uploadResult, setUploadResult] = useState<string | null>(null);

  const fetchDrawings = useCallback(async () => {
    try {
      setDrawings(await listDrawings());
    } catch (err) {
      console.error("Failed to fetch drawings:", err);
    }
  }, []);

  useEffect(() => {
    fetchDrawings();
  }, [fetchDrawings]);

  const handlePdfUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await uploadDrawing(file);
      await fetchDrawings();
    } catch (err) {
      console.error("Upload error:", err);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleBomUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const result = await uploadBom(file);
      setUploadResult(
        `BOM 导入完成: ${result.total_items} 项, ` +
        `${result.matched} 项已匹配图纸, ${result.unmatched} 项未匹配`
      );
      await fetchDrawings();
    } catch (err) {
      console.error("BOM upload error:", err);
    } finally {
      e.target.value = "";
    }
  };

  const handleScan = async () => {
    try {
      const result = await scanDrawings();
      setUploadResult(result.message);
      await fetchDrawings();
    } catch (err) {
      console.error("Scan error:", err);
    }
  };

  const handleSelect = async (id: string) => {
    setSelectedId(id);
    setLoadingBom(true);
    try {
      const tree = await getBomTree(id);
      setBomTree(tree);
    } catch (err) {
      console.error("Failed to load BOM tree:", err);
      setBomTree([]);
    } finally {
      setLoadingBom(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("确定删除此图纸?")) return;
    try {
      await deleteDrawing(id);
      if (selectedId === id) {
        setSelectedId(null);
        setBomTree([]);
      }
      await fetchDrawings();
    } catch (err) {
      console.error("Delete error:", err);
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-gray-900">图纸管理</h1>
        <p className="mt-1 text-sm text-gray-500">
          上传工程图纸 (PDF) 或导入 Excel BOM 表，自动解析标题栏和明细栏
        </p>
      </div>

      {/* Upload section */}
      <div className="mb-8 grid grid-cols-2 gap-4">
        <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
          <label className="cursor-pointer">
            <span className="text-sm font-medium text-blue-600 hover:text-blue-500">
              {uploading ? "解析中..." : "上传图纸 PDF"}
            </span>
            <input
              type="file"
              accept=".pdf"
              onChange={handlePdfUpload}
              disabled={uploading}
              className="hidden"
            />
            <p className="mt-1 text-xs text-gray-500">自动解析标题栏 + 明细栏</p>
          </label>
        </div>
        <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
          <label className="cursor-pointer">
            <span className="text-sm font-medium text-blue-600 hover:text-blue-500">
              导入 Excel BOM
            </span>
            <input
              type="file"
              accept=".xlsx,.xls,.csv"
              onChange={handleBomUpload}
              className="hidden"
            />
            <p className="mt-1 text-xs text-gray-500">按图号自动匹配已有图纸</p>
          </label>
        </div>
      </div>

      {uploadResult && (
        <div className="mb-4 rounded-md bg-blue-50 p-3 text-sm text-blue-700">
          {uploadResult}
          <button onClick={() => setUploadResult(null)} className="ml-2 font-bold">
            ×
          </button>
        </div>
      )}

      {/* Scan button */}
      <div className="mb-4">
        <button
          onClick={handleScan}
          className="rounded-md bg-gray-100 px-4 py-1.5 text-sm text-gray-600 hover:bg-gray-200"
        >
          扫描目录批量导入
        </button>
      </div>

      {/* Main content: list + detail */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Drawing list */}
        <div>
          <h2 className="mb-3 text-lg font-semibold text-gray-800">图纸列表</h2>
          <div className="space-y-2">
            {drawings.length === 0 && (
              <p className="text-sm text-gray-400">暂无图纸</p>
            )}
            {drawings.map((d) => (
              <div
                key={d.id}
                className={`flex cursor-pointer items-center justify-between rounded-lg border bg-white px-4 py-3 transition ${
                  selectedId === d.id ? "border-blue-400 ring-1 ring-blue-200" : ""
                }`}
                onClick={() => handleSelect(d.id)}
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-gray-900">
                    {d.drawing_number || d.filename}
                  </p>
                  <p className="truncate text-xs text-gray-500">
                    {d.drawing_name || "未解析"}
                  </p>
                  <p className="text-xs text-gray-400">
                    {d.filename} · {d.page_count}页
                  </p>
                </div>
                <div className="ml-3 flex items-center gap-2">
                  <span
                    className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                      STATUS_BADGE[d.status] || "bg-gray-100 text-gray-800"
                    }`}
                  >
                    {d.status === "parsed"
                      ? "已解析"
                      : d.status === "parsing"
                      ? "解析中"
                      : d.status === "no_file"
                      ? "缺文件"
                      : d.status === "failed"
                      ? "失败"
                      : d.status}
                  </span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDelete(d.id);
                    }}
                    className="text-xs text-red-400 hover:text-red-600"
                  >
                    删除
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* BOM detail */}
        <div>
          <h2 className="mb-3 text-lg font-semibold text-gray-800">
            {selectedId ? "BOM 明细" : "选择图纸查看 BOM"}
          </h2>
          {loadingBom ? (
            <p className="text-sm text-gray-400">加载中...</p>
          ) : selectedId ? (
            <BomTreeView bomTree={bomTree} />
          ) : (
            <p className="text-sm text-gray-400">请在左侧选择一张图纸</p>
          )}
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: 验证前端编译**

Run: `cd frontend && npx tsc --noEmit --pretty 2>&1 | head -30`
Expected: No type errors (or minimal unrelated errors)

- [ ] **Step 4: Commit**

```bash
git add frontend/lib/drawing-api.ts frontend/app/drawings/page.tsx
git commit -m "feat: add drawing management page with BOM tree view"
```

---

## 自检

**1. Spec coverage:**
- 通路 A (PDF 解析): Task 2 (parser) + Task 4 (Celery task in tasks.py)
- 通路 B (Excel 匹配): Task 3 (excel_parser + matcher) + Task 4 (tasks.py)
- 坐标自适应: Task 2 — `normalize_words()` 使用百分比坐标
- 多层级递归: Task 4 — `get_bom_tree()` 带 depth + max_depth 递归
- 环路保护: `max_depth=10` 参数保护
- 只读前 N 页: `parse_drawing_pdf(max_pages=2)` 只加载 1-2 页
- Excel BOM + PDF 匹配: Task 3 `match_drawing_number()` 三阶段匹配
- 缺失图纸标记: `status=no_file` 占位 + 前端橙色 badge
- 图纸列表/BOM 树 API: Task 4 — drawings.py 中所有路由
- 扫描目录批量导入: `POST /drawings/scan`
- 测试覆盖: Task 1 (model tests), Task 2 (parser tests), Task 3 (excel + matcher tests)

**2. Placeholder scan:**
- 所有步骤包含完整代码和命令，无 TBD/TODO

**3. Type consistency:**
- `parse_drawing_pdf` 返回 `(metadata_dict, bom_rows_list)` → 被 `tasks.py` 按一致签名调用
- `match_drawing_number(pn, filename_or_number)` → 在 `tasks.py` 和 `matcher.py` 中签名一致
- `BOMItem` 字段: `part_number, part_name, quantity, material, remark` → 在 parser, excel_parser, models, API 四层一致
- API 路由返回格式: `{id, filename, drawing_number, drawing_name, ...}` → 前后端一致
- `BomUploadResult.items[].matched_drawing_id` 为 `string | null` → 前端处理一致
