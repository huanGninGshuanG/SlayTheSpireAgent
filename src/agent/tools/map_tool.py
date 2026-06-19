"""LangChain tool for route planning knowledge."""

from langchain_core.tools import tool
from ...knowledge import get_knowledge_base


@tool
def get_boss_info(boss_name: str) -> str:
    """查询Boss的详细信息、技能模式和应对策略。

    Args:
        boss_name: Boss名称，如 "Hexaghost" "The Champ" "Time Eater"
    """
    kb = get_knowledge_base()
    boss = kb.get_boss(boss_name)
    if not boss:
        return f"未找到Boss: {boss_name}"
    patterns = boss.get("attack_patterns", [])
    pattern_str = ""
    if isinstance(patterns, list):
        for p in patterns:
            if isinstance(p, dict):
                dmg = p.get("damage", 0)
                pattern_str += f"  {p.get('name','?')}: {dmg}伤害 - {p.get('description','?')}\n"
    return (
        f"Boss: {boss['name']} (Act {boss.get('act','?')})\n"
        f"HP: {boss.get('max_hp','?')}\n"
        f"描述: {boss.get('description','?')}\n"
        f"技能:\n{pattern_str}"
        f"策略: {boss.get('strategy_tips','?')}"
    )


@tool
def evaluate_route_options(
    path_count: int,
    act: int,
    deck_strength: str,
    hp_percent: float,
    boss_name: str,
) -> str:
    """评估当前卡组应该优先选择哪些类型的房间节点。

    Args:
        path_count: 可选路径数量
        act: 当前关卡 (1/2/3)
        deck_strength: 卡组强度评估，"weak"/"medium"/"strong"
        hp_percent: 当前血量百分比
        boss_name: 当前Boss名称
    """
    kb = get_knowledge_base()
    boss = kb.get_boss(boss_name)
    boss_tips = boss.get("strategy_tips", "") if boss else ""

    analysis = []

    # Elite recommendation
    if deck_strength == "strong" and hp_percent > 0.6:
        analysis.append("精英: 卡组强力且血量充足，建议多走精英路线获取遗物")
    elif deck_strength == "weak" or hp_percent < 0.4:
        analysis.append("精英: 卡组偏弱或血量不足，建议避开精英")
    else:
        analysis.append("精英: 可以尝试1个精英，但需确保有火堆可以回复")

    # Campfire
    if hp_percent < 0.5:
        analysis.append("火堆: 优先休息回复血量，其次考虑强化关键牌")
    else:
        analysis.append("火堆: 优先强化核心卡牌（如Bash、关键能力牌）")

    # Shop
    if hp_percent > 0.4:
        analysis.append("商店: 可以前往，移除基础打击/防御牌或购买关键遗物")
    else:
        analysis.append("商店: 如果路线上有火堆在后，可先火堆再商店")

    # Events
    analysis.append("问号: Act1问号收益较高（可能有遗物/金币），Act2/3问号风险增大")

    # Boss prep
    if boss:
        analysis.append(f"Boss准备: {boss_name} — {boss_tips[:120]}")

    return "\n".join(analysis)
