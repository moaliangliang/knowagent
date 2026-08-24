"""Agent 节点函数。

包含两个核心节点:
  - call_model: 调用 LLM 生成回复或工具调用
  - execute_tools: 执行 LLM 请求的工具（含 HITL 审批拦截）

以及辅助函数:
  - should_continue: 判断 Agent 循环是否继续
  - execute_approved_mutation: 执行已审批的变异操作（给 chat.py 调用）
"""

import json
import time

from langchain_core.messages import AIMessage, ToolMessage
from openai import OpenAI

from app.agent.state import AgentState
from app.agent.tools import TOOL_MAP, _current_user, get_tool_definitions
from app.config import settings
from app.harness.registry import TOOL_REGISTRY, tool_definitions as harness_tool_defs, build_tool_map
from app.harness.permissions import PermissionManager, PermissionMode
from app.harness.events import AuditLogger, get_bus, AuditEntry
from app.harness.threat_detection import scan_input
from app.hitl.preview import generate_preview, get_display_name, is_mutation, is_irreversible, get_mutation_type
from app.hitl.store import PendingApprovalStore, generate_request_id
from app.hitl.parser import format_approval_prompt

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

HITL (Human-in-the-Loop) IMPORTANT:
- Some operations require human approval before execution.
- If a tool returns "⏳ 需要审批确认", that means the operation has been paused and an approval request has been sent.
- Tell the user to reply "确认执行" to approve, or "拒绝" to cancel.
- DO NOT retry the tool automatically - wait for user's approval response.

Format: Use ### for headings. Tables for structured data. Bullet lists items.
When citing PTC support information, include the case/article number (e.g. CS48520, SPR 15061941) after the reference."""


ROLE_MAP = {
    "human": "user",
    "ai": "assistant",
    "system": "system",
    "tool": "tool",
}


def call_model(state: AgentState) -> dict:
    """调用 LLM 生成回复或工具调用。

    如果当前有 pending_approval，跳过 LLM 调用直接返回等待提示。
    """
    # ── HITL: 如果有待审批操作，不调用 LLM ──
    if state.get("pending_approval"):
        return {"messages": [AIMessage(
            content="⏳ 正在等待审批确认，请回复「确认执行」或「拒绝」。"
        )]}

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

    # 优先使用 Harness 注册表的 tool definitions（如果已完成迁移）
    tools_defs = harness_tool_defs() if TOOL_REGISTRY.count > 0 else get_tool_definitions()
    response = client.chat.completions.create(
        model=settings.llm_model,
        messages=messages,
        tools=tools_defs,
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
    """执行 LLM 请求的工具。

    核心逻辑:
      1. 检查工具是否需要 HITL 审批
      2. 如果需要 → 生成预览 → 保存待审批 → 返回审批提示（不执行）
      3. 不需要 → 正常执行工具
    """
    last_message = state["messages"][-1]
    tool_messages = []
    request_id = generate_request_id()

    # Inject user context for permission-aware retrieval (ContextVar, 线程安全)
    _current_user.set({
        "user_id": state.get("user_id"),
        "user_role": state.get("user_role"),
    })

    # ── Harness: 初始化权限 + 审计 ──
    pm = PermissionManager()
    pm.set_user(
        user_id=state.get("user_id", "anonymous"),
        user_role=state.get("user_role", "user"),
    )
    pm.set_mode(PermissionMode.ELEVATED)  # 使用 ELEVATED 模式：仅危险/变异操作需确认

    audit = AuditLogger(verbose=True)
    bus = get_bus()
    # ────────────────────────────────

    # 存储待审批的审批请求
    approval_store = PendingApprovalStore()

    for tc in last_message.tool_calls:
        fn_name = tc.get("name", "")
        fn_args = tc.get("args", {})
        start = time.time()

        # ── Layer 1: 权限检查 ──
        verdict = pm.check(fn_name)
        if not verdict.allowed:
            reason = verdict.reason
            if verdict.require_confirmation:
                reason = f"⛔ {fn_name} 需要审批确认"

            # ── HITL: 需要审批的变异操作 ──
            if verdict.require_confirmation or _should_hitl(fn_name):
                # 生成操作预览
                display_name = get_display_name(fn_name)
                preview = generate_preview(fn_name, fn_args)
                req_id = request_id
                irreversible = is_irreversible(fn_name)

                # 保存待审批请求
                approval_request = {
                    "request_id": req_id,
                    "tool_name": fn_name,
                    "params": fn_args,
                    "preview": preview,
                    "mutation_type": get_mutation_type(fn_name),
                    "user_id": state.get("user_id", "anonymous"),
                    "user_name": state.get("user_id", "anonymous"),
                    "conversation_id": state.get("conversation_id"),
                    "status": "pending",
                    "created_at": time.time(),
                }
                approval_store.save(approval_request)

                # 异步发送 WeCom 审批通知（非阻塞）
                try:
                    from app.hitl.wecom_approval import send_approval_card
                    send_approval_card(
                        request_id=req_id,
                        tool_name=fn_name,
                        preview=preview,
                        user_name=state.get("user_id", "anonymous"),
                    )
                except Exception:
                    pass  # WeCom 未配置或发送失败不影响主流程

                # 记录审计日志
                audit.log(AuditEntry(
                    timestamp=time.time(),
                    user_id=pm.user_id,
                    user_role=pm.user_role,
                    tool_name=fn_name,
                    params=fn_args,
                    success=False,
                    error=f"HITL pending: {req_id}",
                    request_id=req_id,
                ))

                # 生成审批提示文本
                prompt = format_approval_prompt(
                    request_id=req_id,
                    display_name=display_name,
                    preview=preview,
                    irreversible=irreversible,
                )

                tool_messages.append(ToolMessage(
                    content=prompt,
                    tool_call_id=tc["id"],
                ))

                # ── 返回 pending_approval 状态，暂停 Agent 循环 ──
                return {
                    "messages": tool_messages,
                    "pending_approval": approval_request,
                }

            # 普通权限拒绝
            audit.log(AuditEntry(
                timestamp=time.time(),
                user_id=pm.user_id,
                user_role=pm.user_role,
                tool_name=fn_name,
                params=fn_args,
                success=False,
                error=reason,
                request_id=request_id,
            ))
            tool_messages.append(ToolMessage(
                content=f"❌ 权限拒绝: {reason}",
                tool_call_id=tc["id"],
            ))
            continue
        # ──────────────────────────

        # ── Layer 2: 执行工具 ──
        fn = TOOL_MAP.get(fn_name)
        result_text = ""
        success = True
        error = ""

        if fn:
            try:
                result_text = str(fn(**fn_args))
            except Exception as e:
                result_text = f"Error executing {fn_name}: {e}"
                success = False
                error = str(e)
        else:
            result_text = f"Unknown tool: {fn_name}"
            success = False
            error = f"Unknown tool: {fn_name}"

        duration = time.time() - start
        tool_messages.append(ToolMessage(content=result_text, tool_call_id=tc["id"]))

        # ── Layer 3: 审计日志 + 事件 ──
        audit.log(AuditEntry(
            timestamp=start,
            user_id=pm.user_id,
            user_role=pm.user_role,
            tool_name=fn_name,
            params=fn_args,
            result=result_text[:500],
            success=success,
            duration=duration,
            error=error,
            request_id=request_id,
        ))
        bus.emit("tool.executed", tool_name=fn_name,
                 success=success, duration=duration)
        # ─────────────────────────────

    return {"messages": tool_messages}


def should_continue(state: AgentState) -> str:
    """判断 Agent 循环是否继续。

    如果有 pending_approval，暂停循环等待用户确认。
    """
    # ── HITL: 有未处理的审批请求 → 暂停 ──
    if state.get("pending_approval"):
        return "end"

    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "continue"
    return "end"


def _should_hitl(tool_name: str) -> bool:
    """判断工具是否需要 HITL 审批（用于在权限检查外额外拦截）。

    基于工具名判断：
      - windchill_ 工具中，非 query_ 的操作为变异操作
      - 所有 dangerous=True 的工具
    """
    # 已知只读工具 → 不需要 HITL
    read_only_prefixes = (
        "windchill_query_", "windchill_list_", "windchill_get_",
        "windchill_server_status", "windchill_view_log",
        "windchill_server_status", "windchill_worker_agent_status",
        "knowledge_", "calculator", "web_search", "desktop_agent_list",
        "desktop_agent_command_",
    )
    if tool_name.startswith(read_only_prefixes):
        return False

    # Windchill 工具且不是只读 → 需要 HITL
    if tool_name.startswith("windchill_") and not tool_name.startswith("windchill_query_"):
        return True

    # 注册表中标记为 dangerous
    tool = TOOL_REGISTRY.get(tool_name)
    if tool and tool.dangerous:
        return True

    # 明确不需要 HITL 的工具
    no_hitl_tools = {"web_search", "calculator", "desktop_agent_list"}
    if tool_name in no_hitl_tools:
        return False

    return False


# ── 已审批操作的执行入口（供 chat.py 调用） ──

def execute_approved_mutation(tool_name: str, params: dict) -> str:
    """执行已通过 HITL 审批的工具操作。

    由 chat.py 在用户确认后直接调用，绕过 LangGraph Agent。

    Args:
        tool_name: 工具名
        params: 工具参数

    Returns:
        工具执行结果文本
    """
    fn = TOOL_MAP.get(tool_name)
    if not fn:
        return f"❌ 工具不存在: {tool_name}"

    # 记录审计
    audit = AuditLogger(verbose=True)
    start = time.time()

    try:
        result_text = str(fn(**params))
        success = True
        error = ""
    except Exception as e:
        result_text = f"Error executing {tool_name}: {e}"
        success = False
        error = str(e)

    duration = time.time() - start
    audit.log(AuditEntry(
        timestamp=start,
        user_id="hitl_approved",
        user_role="user",
        tool_name=tool_name,
        params=params,
        result=result_text[:500],
        success=success,
        duration=duration,
        error=error,
    ))

    return result_text
