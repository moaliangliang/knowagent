import re
from typing import Any


def _heading_level(h: str) -> int:
    return len(h.split(" ")[0])


def chunk_by_markdown_headers(text: str, source: str = "") -> list[dict[str, Any]]:
    """Split markdown text by heading levels, preserving hierarchy."""
    lines = text.split("\n")
    chunks = []
    current_section = []
    current_headers: list[str] = []

    def flush():
        if not current_section:
            return
        content = "\n".join(current_section).strip()
        if content:
            chunks.append({
                "content": content,
                "metadata": {
                    "headers": list(current_headers),
                    "source": source,
                },
            })

    for line in lines:
        heading_match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading_match:
            flush()
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            # Track hierarchy: keep only headers at same or higher level
            current_headers = [h for h in current_headers if _heading_level(h) < level]
            current_headers.append(f"{'#' * level} {title}")
            current_section = [line]
        else:
            current_section.append(line)

    flush()
    return chunks


def chunk_by_recursive_split(text: str, chunk_size: int = 1000, overlap: int = 200, source: str = "") -> list[dict[str, Any]]:
    """Recursive character split with overlap (fallback for non-markdown)."""
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            # Try to break at newline
            newline_pos = text.rfind("\n", start, end)
            if newline_pos > start + chunk_size // 2:
                end = newline_pos
        chunk_text = text[start:end].strip()
        if chunk_text:
            chunks.append({
                "content": chunk_text,
                "metadata": {"source": source},
            })
        # If we've reached the end, stop (prevents infinite loop)
        if end == len(text):
            break
        start = end - overlap
    return chunks


def chunk_document(text: str, source: str = "", format: str = "markdown") -> list[dict[str, Any]]:
    if format == "markdown":
        chunks = chunk_by_markdown_headers(text, source)
        # Fallback if no headers found (or empty)
        if len(chunks) == 0:
            return chunk_by_recursive_split(text, source=source)
        if len(chunks) == 1 and len(chunks[0]["content"]) > 1500:
            return chunk_by_recursive_split(text, source=source)
        return chunks
    return chunk_by_recursive_split(text, source=source)
