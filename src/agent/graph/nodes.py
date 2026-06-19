"""LangGraph node implementations for the decision workflow."""

import json
from typing import Optional

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from .state import AgentState
from ..tools.card_tool import get_card_info, evaluate_card_for_deck, get_card_tier_score
from ..tools.relic_tool import get_relic_info, compare_relics, evaluate_relic_synergy
from ..tools.potion_tool import get_potion_info, compare_potions
from ..tools.map_tool import get_boss_info, evaluate_route_options
from ..prompts.system import SYSTEM_PROMPT
from ..prompts.card_pick import CARD_PICK_PROMPT
from ..prompts.relic_pick import RELIC_PICK_PROMPT
from ..prompts.potion_pick import POTION_PICK_PROMPT
from ..prompts.route_plan import ROUTE_PLAN_PROMPT
from ...context.builder import (
    format_card_options,
    format_relic_options,
    format_potion_options,
)

# Will be injected
_llm: Optional[ChatOpenAI] = None
_tools: list = []


def init_llm(model_name: str = "deepseek-chat", api_key: str = None, base_url: str = None):
    global _llm, _tools
    import httpx
    kwargs = {
        "model": model_name,
        "temperature": 0.3,
        "http_async_client": httpx.AsyncClient(timeout=httpx.Timeout(120, connect=10)),
        "max_retries": 1,
    }
    if api_key:
        kwargs["api_key"] = api_key
    if base_url:
        kwargs["base_url"] = base_url
    _llm = ChatOpenAI(**kwargs)
    _tools = [
        get_card_info, evaluate_card_for_deck, get_card_tier_score,
        get_relic_info, compare_relics, evaluate_relic_synergy,
        get_potion_info, compare_potions,
        get_boss_info, evaluate_route_options,
    ]


def _make_llm():
    if _llm is None:
        init_llm()
    return _llm


# ======================================================================
#  Nodes
# ======================================================================

def classify_node(state: AgentState) -> AgentState:
    """Classify the decision type based on input."""
    return state


def fetch_knowledge_node(state: AgentState) -> AgentState:
    """Query knowledge base for relevant info about each option."""
    results = []
    dtype = state["decision_type"]
    options = state.get("options", [])
    context = state.get("context", "")

    if dtype == "card_pick":
        for opt in options:
            name = opt.get("name", opt.get("card_name", "?"))
            info = get_card_info.invoke({"card_name": name})
            results.append(f"--- {name} ---\n{info}")

    elif dtype == "relic_pick":
        for opt in options:
            if isinstance(opt, str):
                info = get_relic_info.invoke({"relic_name": opt})
                results.append(f"--- {opt} ---\n{info}")
            elif isinstance(opt, dict):
                name = opt.get("name", opt.get("relic_name", "?"))
                info = get_relic_info.invoke({"relic_name": name})
                results.append(f"--- {name} ---\n{info}")

    elif dtype == "potion_pick":
        for opt in options:
            name = opt.get("name", opt.get("potion_name", "?"))
            info = get_potion_info.invoke({"potion_name": name})
            results.append(f"--- {name} ---\n{info}")

    elif dtype == "route_plan":
        boss_name = _extract_boss_from_context(context)
        if boss_name:
            info = get_boss_info.invoke({"boss_name": boss_name})
            results.append(f"--- Boss: {boss_name} ---\n{info}")

    state["knowledge_results"] = results
    return state


def build_context_node(state: AgentState) -> AgentState:
    """Format context + options + knowledge into a string for LLM."""
    return state


def analyze_node(state: AgentState) -> AgentState:
    """LLM analysis: use tools to evaluate each option."""
    llm = _make_llm()
    dtype = state["decision_type"]
    context = state.get("context", "")
    options = state.get("options", [])
    knowledge = "\n\n".join(state.get("knowledge_results", []))

    # Select prompt template
    if dtype == "card_pick":
        prompt_template = CARD_PICK_PROMPT
        options_text = format_card_options(options)
    elif dtype == "relic_pick":
        prompt_template = RELIC_PICK_PROMPT
        options_text = format_relic_options(
            [o if isinstance(o, str) else o.get("name","?") for o in options]
        )
    elif dtype == "potion_pick":
        prompt_template = POTION_PICK_PROMPT
        options_text = format_potion_options(
            options[0].get("name","?") if options else "?",
            options[0].get("slots", []) if options else []
        )
    elif dtype == "route_plan":
        prompt_template = ROUTE_PLAN_PROMPT
        options_text = f"可选路径数: {len(options)}"
    else:
        state["analysis"] = "未知决策类型"
        return state

    # Build prompt
    prompt_text = prompt_template.format(
        context=context,
        options=options_text,
        count=len(options),
        **{k: v for opt in options for k, v in (opt.items() if isinstance(opt, dict) else [("name", opt)])}
    )

    # Call LLM with tools
    llm_with_tools = llm.bind_tools(_tools)
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=f"{prompt_text}\n\n## 知识库查询结果\n{knowledge}"),
    ]

    try:
        response = llm_with_tools.invoke(messages)
        state["analysis"] = response.content if hasattr(response, "content") else str(response)
    except Exception as e:
        state["analysis"] = f"LLM调用失败: {e}"

    return state


def rank_node(state: AgentState) -> AgentState:
    """LLM ranking: sort options and produce final recommendation."""
    llm = _make_llm()
    dtype = state["decision_type"]
    analysis = state.get("analysis", "")
    options = state.get("options", [])

    rank_prompt = f"""基于以下分析，给出最终推荐排名。
分析内容:\n{analysis}

可选项目:\n"""
    for i, opt in enumerate(options):
        name = opt.get("name", str(opt)) if isinstance(opt, dict) else opt
        rank_prompt += f"[{i+1}] {name}\n"
    rank_prompt += "\n请输出:\n**推荐**: 第X项\n**排名**: 1. XXX  2. XXX  ...\n**理由**: 一句话总结"

    try:
        response = llm.invoke([
            SystemMessage(content="请简洁输出推荐排名。"),
            HumanMessage(content=rank_prompt),
        ])
        state["recommendation"] = response.content
    except Exception as e:
        state["recommendation"] = f"排名生成失败: {e}"

    return state


def _extract_boss_from_context(context: str) -> Optional[str]:
    """Extract boss name from context string."""
    import re
    m = re.search(r"Boss:\s*(\S+(?:\s+\S+)?)", context)
    return m.group(1) if m else None
