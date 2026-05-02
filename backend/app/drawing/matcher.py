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

    if part_number == name:
        return True

    if name.startswith(part_number):
        return True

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
