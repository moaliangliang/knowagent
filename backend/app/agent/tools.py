import json
from typing import Any

import httpx

from app.config import settings
from app.rag.retriever import HybridRetriever, rewrite_query

retriever = HybridRetriever()
_current_user: dict = {}  # thread-local user context, set before each agent invocation


def knowledge_retrieve(query: str) -> str:
    """Search the enterprise knowledge base for relevant documents. Use this when the question asks about internal documentation, policies, or company knowledge."""
    results: list[dict[str, Any]] = retriever.retrieve(
        query,
        user_id=_current_user.get("user_id"),
        user_role=_current_user.get("user_role"),
    )
    if not results:
        return "No relevant knowledge found."

    formatted = []
    for r in results:
        formatted.append(f"[来源: {r['metadata'].get('source', 'unknown')}]\n{r['content']}")
    return "\n\n---\n\n".join(formatted)


def web_search(query: str, max_results: int = 5) -> str:
    """Search the web for current information. Use this when the question needs up-to-date external knowledge not covered in internal docs."""
    api_key = settings.search_api_key
    if not api_key:
        return "Web search 功能未配置。请在 .env 中设置 SEARCH_API_KEY (Azure Bing Search API key)。"

    try:
        response = httpx.get(
            "https://api.bing.microsoft.com/v7.0/search",
            params={"q": query, "count": max_results, "mkt": "zh-CN"},
            headers={"Ocp-Apim-Subscription-Key": api_key},
            timeout=15.0,
        )
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as e:
        return f"Web search API error: HTTP {e.response.status_code}"
    except httpx.RequestError as e:
        return f"Web search request failed: {e}"

    results = (data.get("webPages") or {}).get("value", [])
    if not results:
        return "No web search results found."

    formatted = []
    for r in results[:max_results]:
        title = r.get("name", "Untitled")
        snippet = r.get("snippet", "")
        url = r.get("url", "")
        formatted.append(f"[{title}]({url})\n{snippet}")
    return "\n\n---\n\n".join(formatted)


def calculator(expression: str) -> str:
    """Evaluate a mathematical expression. Input should be a valid Python math expression."""
    try:
        result = eval(expression, {"__builtins__": {}}, {"abs": abs, "round": round, "min": min, "max": max, "sum": sum})
        return str(result)
    except Exception as e:
        return f"Error: {e}"


def query_drawing_bom(drawing_number: str) -> str:
    """Search for a drawing by its drawing number and return its BOM data."""
    from app.db.drawing_models import Drawing, BOMItem
    from app.db.models import SessionLocal

    session = SessionLocal()
    try:
        drawing = (
            session.query(Drawing)
            .filter(Drawing.drawing_number == drawing_number)
            .order_by(Drawing.created_at.desc())
            .first()
        )
        if not drawing:
            return f"未找到图号为「{drawing_number}」的图纸。"

        items = (
            session.query(BOMItem)
            .filter(BOMItem.drawing_id == drawing.id)
            .order_by(BOMItem.item_no)
            .all()
        )

        if not items:
            return (
                f"图纸 {drawing.drawing_number}「{drawing.drawing_name}」"
                f"（物料编码: {drawing.material_code or '无'}，"
                f"文件夹: {drawing.folder_path}）\n"
                f"该图纸没有 BOM 明细。"
            )

        lines = [
            f"图纸 {drawing.drawing_number}「{drawing.drawing_name}」BOM 明细表：",
            f"物料编码: {drawing.material_code or '无'} | 文件夹: {drawing.folder_path}",
            "",
            "| 序号 | 代号 | 名称 | 数量 | 材料 | 备注 |",
            "|------|------|------|------|------|------|",
        ]
        for item in items:
            child_status = (
                " (有零件图)" if item.child_drawing_id else " (缺图纸)"
            )
            lines.append(
                f"| {item.item_no} | {item.part_number} | {item.part_name} "
                f"| {item.quantity} | {item.material or '—'} "
                f"| {item.remark}{child_status if item.remark else child_status.strip()} |"
            )

        lines.append("")
        lines.append(f"共 {len(items)} 项明细")
        return "\n".join(lines)
    finally:
        session.close()


TOOL_MAP = {
    "knowledge_retrieve": knowledge_retrieve,
    "web_search": web_search,
    "calculator": calculator,
    "query_drawing_bom": query_drawing_bom,
}


def get_tool_definitions() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": "knowledge_retrieve",
                "description": "Search the enterprise knowledge base for relevant documents. Use when asked about internal docs or company knowledge.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "The search query"}
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "Search the web for current information. Use for external/up-to-date topics not covered internally.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "The search query"},
                        "max_results": {"type": "integer", "description": "Number of results (default 5)", "default": 5}
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "calculator",
                "description": "Evaluate a mathematical expression.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "expression": {"type": "string", "description": "A valid math expression"}
                    },
                    "required": ["expression"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_drawing_bom",
                "description": "按图号查询工程图纸的 BOM 明细表。当用户询问图纸的明细栏、BOM、物料清单时使用此工具。",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "drawing_number": {"type": "string", "description": "图号，例如 MZ-1000-00 或 FJ-2000-00"}
                    },
                    "required": ["drawing_number"],
                },
            },
        },
    ]
