"""Conditional routing for LangGraph decision workflow."""

from .state import AgentState


def route_after_fetch(state: AgentState) -> str:
    """After fetching knowledge, continue to context building."""
    return "build_ctx"


def should_skip_analysis(state: AgentState) -> str:
    """Check if we can skip LLM analysis (e.g., fallback mode)."""
    return "analyze"
