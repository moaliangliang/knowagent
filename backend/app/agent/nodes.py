import json

from langchain_core.messages import AIMessage, ToolMessage
from openai import OpenAI

from app.agent.state import AgentState
from app.agent.tools import TOOL_MAP, _current_user, get_tool_definitions
from app.config import settings

client = OpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

LANGUAGE_MAP = {
    "zh": "中文",
    "en": "English",
}

SYSTEM_PROMPT = """You are an enterprise knowledge/Q&A/execution assistant.
RULE 1 - LANGUAGE: Reply in the SAME LANGUAGE as user's message.
RULE 2 - TOOLS FIRST: Always use available tools before guessing. Tools include mail_read(读邮件), windchill_oracle_sql(执行SQL), windchill_query_*(查询), desktop_agent_command(Mac操作) and 50+ others.
RULE 3 - FOCUS: Answer ONLY the latest question. Never mix topics.
CRITICAL - MUSIC TOOL REQUIRED: When user asks about music/songs (搜索歌曲, 播放音乐, 听歌, 找歌, 搜歌手, etc.), you MUST call the tool desktop_agent_command with command=music_search_online. NEVER answer music questions from your own training data - always use the tool to search Apple Music instead!

Work modes:
- Q&A: Answer concisely from knowledge base with source citations
- Operation guide: Search SOP first → present steps → ask user to confirm
- Windchill execute: Search SOP → confirm steps → only execute when user says "执行"
- Oracle/SSH ops: Use the appropriate tool directly

Format: Use ### for headings. Tables for structured data. Bullet lists items.
When citing PTC support information, include the case/article number (e.g. CS48520, SPR 15061941) after the reference."""


ROLE_MAP = {
    "human": "user",
    "ai": "assistant",
    "system": "system",
    "tool": "tool",
}


def call_model(state: AgentState) -> dict:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for m in state["messages"]:
        role = ROLE_MAP.get(m.type, m.type)
        msg = {"role": role, "content": m.content or ""}
        if role == "tool" and hasattr(m, "tool_call_id"):
            msg["tool_call_id"] = m.tool_call_id
        # Pass tool calls from previous assistant messages
        if role == "assistant" and hasattr(m, "tool_calls") and m.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": json.dumps(tc["args"]),
                    },
                }
                for tc in m.tool_calls
            ]
        messages.append(msg)

    response = client.chat.completions.create(
        model=settings.llm_model,
        messages=messages,
        tools=get_tool_definitions(),
        tool_choice="auto",
    )

    result = response.choices[0].message

    # Convert OpenAI response to LangChain AIMessage
    tool_calls = []
    if result.tool_calls:
        for tc in result.tool_calls:
            tool_calls.append({
                "name": tc.function.name,
                "args": json.loads(tc.function.arguments),
                "id": tc.id,
                "type": "tool_call",
            })
    ai_message = AIMessage(content=result.content or "", tool_calls=tool_calls)

    updates = {"messages": [ai_message]}

    # Track sources from knowledge retrieval
    if result.tool_calls:
        sources = []
        for tc in result.tool_calls:
            if tc.function.name == "knowledge_retrieve":
                args = json.loads(tc.function.arguments)
                sources.append({"tool": "knowledge_retrieve", "query": args.get("query")})
        updates["sources"] = sources

    return updates


def execute_tools(state: AgentState) -> dict:
    last_message = state["messages"][-1]
    tool_messages = []

    # Inject user context for permission-aware retrieval
    _current_user["user_id"] = state.get("user_id")
    _current_user["user_role"] = state.get("user_role")

    for tc in last_message.tool_calls:
        fn_name = tc.get("name", "")
        fn_args = tc.get("args", {})
        fn = TOOL_MAP.get(fn_name)
        if fn:
            try:
                result = fn(**fn_args)
            except Exception as e:
                result = f"Error executing {fn_name}: {e}"
            tool_messages.append(ToolMessage(content=result, tool_call_id=tc["id"]))

    return {"messages": tool_messages}


def should_continue(state: AgentState) -> str:
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "continue"
    return "end"
