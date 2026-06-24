"""Part number matching logic between Excel BOM items and drawing files."""


def _normalize(s: str) -> str:
    """Remove common separators for fuzzy comparison."""
    return s.replace("-", "").replace("_", "").replace(" ", "").replace("/", "").replace("\\", "").lower()


def _levenshtein(a: str, b: str) -> int:
    """Compute Levenshtein edit distance between two strings."""
    if len(a) < len(b):
        a, b = b, a
    if not b:
        return len(a)
    prev_row = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr_row = [i + 1]
        for j, cb in enumerate(b):
            cost = 0 if ca == cb else 1
            curr_row.append(min(
                curr_row[j] + 1,          # deletion
                prev_row[j + 1] + 1,      # insertion
                prev_row[j] + cost,        # substitution
            ))
        prev_row = curr_row
    return prev_row[-1]


def match_drawing_number(part_number: str, filename_or_number: str) -> bool:
    """Check if a part_number matches a drawing filename or drawing_number.

    Matching priority:
    1. Exact match
    2. Filename starts with part_number
    3. Normalized (no separators) match
    4. Levenshtein distance <= 2 (catches typos and minor variations)
    """
    if not part_number or not filename_or_number:
        return False

    name = filename_or_number.rsplit(".", 1)[0]  # strip extension

    # Tier 1: Exact match
    if part_number == name:
        return True

    # Tier 2: Prefix match
    if name.startswith(part_number):
        return True

    norm_pn = _normalize(part_number)
    norm_name = _normalize(name)

    # Tier 3: Normalized match
    if norm_pn == norm_name:
        return True

    # Tier 4: Levenshtein distance (typo tolerance)
    # Only apply when both strings are short enough (< 20 chars)
    # to avoid false positives on long unrelated strings
    if len(norm_pn) <= 20 and len(norm_name) <= 20:
        dist = _levenshtein(norm_pn, norm_name)
        if dist <= 2:
            return True
        # Also check if one is a prefix of the other after normalization
        if norm_name.startswith(norm_pn) or norm_pn.startswith(norm_name):
            if abs(len(norm_pn) - len(norm_name)) <= 3:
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
        best_dist = float("inf")
        for d in drawings:
            dn = d.drawing_number or d.filename
            if match_drawing_number(pn, dn):
                # Among multiple matches, pick the closest Levenshtein distance
                dist = _levenshtein(_normalize(pn), _normalize(dn))
                if dist < best_dist:
                    best_dist = dist
                    matched = d
        results.append((entry, matched))
    return results
