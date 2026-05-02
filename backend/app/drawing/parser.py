"""PDF drawing title block and BOM table parser.

CAD-exported PDFs have:
- Title block in lower-right corner (图号, 图名, 材料, 比例)
- BOM table extending upward from the title block (序号, 代号, 名称, 数量, 材料, 备注)

Strategy: use relative coordinates (percentage of page) not absolute positions,
so it works across A0-A4 page sizes.
"""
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


def detect_title_block(words):
    """Find title block in lower-right area (x>60%, y>70%).

    Returns dict with drawing_number, drawing_name or None.
    """
    tb_words = [w for w in words if w["x"] > 60 and w["y"] > 70]
    if not tb_words:
        return None

    result = {"drawing_number": "", "drawing_name": ""}
    for i, w in enumerate(tb_words):
        text = w["text"]
        if text in ("图号", "图样代号", "代号"):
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


def detect_bom_header(words, title_block_bottom_y: float):
    """Find BOM table header above the title block.

    Returns dict with columns mapping or None.
    """
    candidates = [w for w in words if w["y"] < title_block_bottom_y and w["x"] < 80]
    if not candidates:
        return None

    rows = {}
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
    table_bottom_y = header_top_y
    table_bottom = header["y"]

    table_words = [
        w for w in words
        # Scan up to 50% of page height above title block for BOM rows
        if w["y"] < table_bottom and w["y"] >= table_bottom_y - 50 and w["x"] < 80
    ]

    rows_map = {}
    for w in table_words:
        row_key = round(w["y"], 0)
        rows_map.setdefault(row_key, []).append(w)

    sorted_rows = sorted(
        [(y, rw) for y, rw in rows_map.items() if y != table_bottom],
        key=lambda x: x[0],
    )

    results = []
    for row_y, row_words in sorted_rows:
        texts = {w["text"] for w in row_words}
        if len(texts & BOM_HEADER_KEYWORDS) >= 2:
            continue

        row_words.sort(key=lambda w: w["x"])
        entry = _assign_to_columns(row_words, col)
        if entry.get("part_number") or entry.get("part_name"):
            results.append(entry)

    return results


def _assign_to_columns(row_words, columns):
    """Assign words to BOM columns using midpoints as boundaries."""
    sorted_cols = sorted(columns.items(), key=lambda c: c[1])
    n = len(sorted_cols)

    # Build boundaries using midpoints between adjacent column headers
    boundaries = []
    for i, (name, x) in enumerate(sorted_cols):
        left = -float("inf") if i == 0 else (sorted_cols[i - 1][1] + x) / 2
        right = float("inf") if i == n - 1 else (x + sorted_cols[i + 1][1]) / 2
        boundaries.append((name, left, right))

    entry = {"item_no": "", "part_number": "", "part_name": "",
             "quantity": "", "material": "", "remark": ""}

    for w in row_words:
        for name, left, right in boundaries:
            if left <= w["x"] < right:
                key = _col_key(name)
                existing = entry.get(key, "")
                if existing:
                    entry[key] = existing + " " + w["text"]
                else:
                    entry[key] = w["text"]
                break

    return entry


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

    with fitz.open(file_path) as doc:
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

            tb = detect_title_block(words)
            if tb:
                if tb["drawing_number"]:
                    metadata["drawing_number"] = tb["drawing_number"]
                if tb["drawing_name"]:
                    metadata["drawing_name"] = tb["drawing_name"]

            tb_bottom_y = max((w["y"] for w in words if w["x"] > 60 and w["y"] > 70), default=90)
            header = detect_bom_header(words, tb_bottom_y)
            if header:
                rows = parse_bom_rows(words, header, tb_bottom_y)
                if rows or last_page_was_bom:
                    all_bom_rows.extend(rows)
                    last_page_was_bom = True
                else:
                    last_page_was_bom = False
            else:
                last_page_was_bom = False

    return metadata, all_bom_rows
