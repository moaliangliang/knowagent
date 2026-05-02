from langgraph.graph import END, StateGraph

from app.agent.nodes import call_model, execute_tools, should_continue
from app.agent.state import AgentState

workflow = StateGraph(AgentState)

workflow.add_node("agent", call_model)
workflow.add_node("tools", execute_tools)

workflow.set_entry_point("agent")

workflow.add_conditional_edges(
    "agent",
    should_continue,
    {"continue": "tools", "end": END},
)

workflow.add_edge("tools", "agent")

agent_graph = workflow.compile()
