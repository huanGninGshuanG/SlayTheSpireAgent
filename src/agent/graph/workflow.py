"""LangGraph decision workflow assembly.

Builds and compiles the agent graph:
    classify → fetch_kb → build_ctx → analyze → rank → END
"""

from langgraph.graph import StateGraph, END

from .state import AgentState
from .nodes import (
    classify_node,
    fetch_knowledge_node,
    build_context_node,
    analyze_node,
    rank_node,
    init_llm,
)
from .routing import route_after_fetch, should_skip_analysis


def build_workflow(model_name: str = "deepseek-chat", api_key: str = None,
                   base_url: str = None) -> StateGraph:
    """Build and compile the decision workflow graph.

    Args:
        model_name: Model name (default deepseek-chat)
        api_key: API key (reads from env if not set)
        base_url: API base URL (deepseek = https://api.deepseek.com/v1)
    """
    init_llm(model_name=model_name, api_key=api_key, base_url=base_url)

    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("classify", classify_node)
    workflow.add_node("fetch_kb", fetch_knowledge_node)
    workflow.add_node("build_ctx", build_context_node)
    workflow.add_node("analyze", analyze_node)
    workflow.add_node("rank", rank_node)

    # Set entry
    workflow.set_entry_point("classify")

    # Edges: linear pipeline
    workflow.add_edge("classify", "fetch_kb")
    workflow.add_edge("fetch_kb", "build_ctx")
    workflow.add_edge("build_ctx", "analyze")
    workflow.add_edge("analyze", "rank")
    workflow.add_edge("rank", END)

    return workflow.compile()


def create_agent_state(
    decision_type: str,
    context: str,
    options: list,
) -> AgentState:
    """Create an initial AgentState from game data."""
    return AgentState(
        decision_type=decision_type,
        context=context,
        options=options,
        knowledge_results=[],
        analysis="",
        recommendation="",
        ranked_options=[],
    )
