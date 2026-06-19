"""End-to-end test for Phase 2 (Tools + Prompts) and Phase 3 (Context + Graph).

Tests without making actual LLM API calls.
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.knowledge import get_knowledge_base

# ======================================================================
# Phase 2: Tools
# ======================================================================

def test_tools():
    print("=== Phase 2: Tools ===")
    kb = get_knowledge_base()

    # Card tool
    from src.agent.tools.card_tool import get_card_info, evaluate_card_for_deck, get_card_tier_score
    r = get_card_info.invoke({"card_name": "Corruption"})
    assert "评分" in r, f"Card info failed: {r}"
    print(f"  get_card_info: OK")

    r = get_card_tier_score.invoke({"card_name": "Offering"})
    assert "9.0" in r or "8" in r, f"Tier score: {r}"
    print(f"  get_card_tier_score: OK")

    r = evaluate_card_for_deck.invoke({
        "card_name": "Whirlwind", "deck_card_names": "strike,defend,bash,inflame",
        "relic_names": "Burning Blood,Vajra", "boss_name": "Hexaghost"
    })
    assert "基础评分" in r, f"Evaluate card: {r}"
    print(f"  evaluate_card_for_deck: OK")

    # Relic tool
    from src.agent.tools.relic_tool import get_relic_info, compare_relics, evaluate_relic_synergy
    r = get_relic_info.invoke({"relic_name": "Dead Branch"})
    assert "评分" in r, f"Relic info: {r}"
    print(f"  get_relic_info: OK")

    r = compare_relics.invoke({"relic_names": "Dead Branch,Snecko Eye,Vajra"})
    assert "1." in r, f"Compare relics: {r}"
    print(f"  compare_relics: OK")

    # Potion tool
    from src.agent.tools.potion_tool import get_potion_info, compare_potions
    r = get_potion_info.invoke({"potion_name": "Ghost in a Jar"})
    assert "评分" in r, f"Potion info: {r}"
    print(f"  get_potion_info: OK")

    r = compare_potions.invoke({"potion_names": "Ghost in a Jar,Fruit Juice,Fire Potion"})
    assert "1." in r, f"Compare potions: {r}"
    print(f"  compare_potions: OK")

    # Map tool
    from src.agent.tools.map_tool import get_boss_info, evaluate_route_options
    r = get_boss_info.invoke({"boss_name": "Time Eater"})
    assert "HP" in r, f"Boss info: {r}"
    print(f"  get_boss_info: OK")

    r = evaluate_route_options.invoke({
        "path_count": 3, "act": 1, "deck_strength": "medium",
        "hp_percent": 0.7, "boss_name": "Hexaghost"
    })
    assert "精英" in r, f"Route eval: {r}"
    print(f"  evaluate_route_options: OK")

    print("  All tools: PASSED\n")


# ======================================================================
# Phase 3: Context Builder + Workflow structure
# ======================================================================

def test_context():
    print("=== Phase 3: Context Builder ===")
    from src.models.game_state import GameState, DeckCard
    from src.context.builder import build_context, format_card_options

    state = GameState(
        character="IRONCLAD", hp=72, max_hp=80, gold=150,
        floor=23, act=2, ascension=10,
        relics=["Burning Blood", "Dead Branch", "Vajra"],
        potions=["Fire Potion", None, "Ghost in a Jar"],
        act_boss="The Champ",
    )
    state.deck = [
        DeckCard(id="strike", name="打击", cost=1, card_type="attack", rarity="basic"),
        DeckCard(id="whirlwind", name="旋风斩", cost=-1, card_type="attack", rarity="uncommon"),
    ]

    ctx = build_context(state)
    assert "IRONCLAD" in ctx, f"Context: {ctx}"
    assert "The Champ" in ctx, f"Context: {ctx}"
    print(f"  Context: {ctx[:200]}...")

    cards = [{"name": "Whirlwind", "cost": "X", "rarity": "uncommon", "id": "whirlwind"}]
    opts = format_card_options(cards)
    assert "Whirlwind" in opts
    print(f"  Card options: {opts[:100]}")
    print("  Context builder: PASSED\n")


def test_graph_structure():
    print("=== Phase 3: Graph Structure ===")
    from src.agent.graph.state import AgentState
    from src.agent.graph.workflow import build_workflow, create_agent_state

    # Build workflow - requires OPENAI_API_KEY; skip if not set
    import os
    if os.environ.get("OPENAI_API_KEY"):
        graph = build_workflow(model_name="gpt-4o-mini")
        assert graph is not None
        print(f"  Graph compiled: OK")
    else:
        print("  Graph compilation: SKIPPED (no OPENAI_API_KEY)")

    state = create_agent_state("card_pick", "Test context", [{"name": "Test"}])
    assert state["decision_type"] == "card_pick"
    print(f"  AgentState created: OK")
    print("  Graph structure: PASSED\n")


def test_cli_help():
    print("=== CLI Integration ===")
    import subprocess
    r = subprocess.run(
        ["python3", "main.py", "--help"],
        capture_output=True, text=True
    )
    assert "--ai" in r.stdout, f"CLI missing --ai: {r.stdout}"
    assert "--model" in r.stdout, f"CLI missing --model: {r.stdout}"
    print("  CLI --ai flag: OK")
    print("  CLI --model flag: OK\n")


if __name__ == "__main__":
    test_tools()
    test_context()
    test_graph_structure()
    test_cli_help()
    print("=" * 50)
    print("  Phase 2 + Phase 3: ALL TESTS PASSED")
    print("=" * 50)
