import json
from typing import Any

from app.rag.retriever import VectorRetriever, rewrite_query

retriever = VectorRetriever()


def knowledge_retrieve(query: str) -> str:
    """Search the enterprise knowledge base for relevant documents. Use this when the question asks about internal documentation, policies, or company knowledge."""
    results: list[dict[str, Any]] = retriever.retrieve(query)
    if not results:
        return "No relevant knowledge found."

    formatted = []
    for r in results:
        formatted.append(f"[来源: {r['metadata'].get('source', 'unknown')}]\n{r['content']}")
    return "\n\n---\n\n".join(formatted)


def web_search(query: str) -> str:
    """Search the web for current information. Use this when the question needs up-to-date external knowledge not covered in internal docs."""
    # Placeholder: integrate a search API (SerpAPI, Tavily, etc.) in production
    return f"Web search is not yet configured. Query was: {query}"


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
                        "query": {"type": "string", "description": "The search query"}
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
