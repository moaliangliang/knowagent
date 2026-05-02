"""Excel BOM file parser (.xlsx)."""
import openpyxl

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
    wb = openpyxl.load_workbook(file_or_path)

    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    if not rows:
        return []

    # Detect header row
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
