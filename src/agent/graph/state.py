"""AgentState definition for LangGraph workflow."""

from typing import TypedDict, List, Optional, Dict, Any, Literal


class AgentState(TypedDict):
    # === Input ===
    decision_type: str              # "card_pick", "relic_pick", "potion_pick", "route_plan"
    context: str                    # Formatted game state text
    options: List[Dict[str, Any]]   # Available choices

    # === Intermediate ===
    knowledge_results: List[str]    # Results from knowledge base queries
    analysis: str                   # LLM analysis output

    # === Output ===
    recommendation: str             # Final recommendation text
    ranked_options: List[Dict]      # Sorted recommendations
