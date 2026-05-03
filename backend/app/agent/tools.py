import json
from typing import Any

import httpx

from app.config import settings
from app.rag.retriever import VectorRetriever, rewrite_query

retriever = VectorRetriever()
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


TOOL_MAP = {
    "knowledge_retrieve": knowledge_retrieve,
    "web_search": web_search,
    "calculator": calculator,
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
    ]
