"""LangChain tool for querying card knowledge base."""

from langchain_core.tools import tool
from ...knowledge import get_knowledge_base


@tool
def get_card_info(card_name: str) -> str:
    """查询一张卡牌的基础信息和评分。

    Args:
        card_name: 卡牌名称（中文或英文），如 "打击" "Strike" "腐化" "Corruption"
    """
    kb = get_knowledge_base()
    card = kb.get_card(card_name)
    if not card:
        return f"未找到卡牌: {card_name}"
    return (
        f"卡牌: {card['name']} ({card.get('id','?')})\n"
        f"费用: {card.get('cost','?')} | 类型: {card.get('card_type','?')} | 稀有度: {card.get('rarity','?')}\n"
        f"效果: {card.get('description','?')}\n"
        f"评分: {card.get('tier_score',0)}/10 | 标签: {', '.join(card.get('tags',[]))}\n"
        f"备注: {card.get('notes','?')}"
    )


@tool
def get_card_tier_score(card_name: str) -> str:
    """查询一张卡牌的强度评分（1-10），用于快速比较卡牌好坏。

    Args:
        card_name: 卡牌名称
    """
    kb = get_knowledge_base()
    score = kb.get_card_tier_score(card_name)
    if score is None:
        return f"未找到卡牌: {card_name}"
    return f"{card_name} 评分: {score}/10"


@tool
def evaluate_card_for_deck(card_name: str, deck_card_names: str, relic_names: str, boss_name: str) -> str:
    """评估一张候选卡牌在当前卡组、遗物和Boss环境下的适配度。

    Args:
        card_name: 候选卡牌名称
        deck_card_names: 当前卡组所有卡牌名称，用逗号分隔，如 "strike,defend,bash,whirlwind"
        relic_names: 已有遗物名称，用逗号分隔
        boss_name: 当前关卡Boss名称，如 "Hexaghost" "The Champ"
    """
    kb = get_knowledge_base()
    card = kb.get_card(card_name)
    if not card:
        return f"未找到卡牌: {card_name}"

    base_score = card.get("tier_score", 5.0)
    tags = set(card.get("tags", []))
    deck_cards = [c.strip().lower() for c in deck_card_names.split(",") if c.strip()]
    relics = [r.strip().lower() for r in relic_names.split(",") if r.strip()]

    analysis = [f"基础评分: {base_score}/10"]

    # Check synergy with relics
    relic_synergy = 0
    for relic in relics:
        relic_data = kb.get_relic(relic)
        if relic_data:
            synergy_cards = [s.lower() for s in relic_data.get("synergy_cards", [])]
            if card.get("id", "").lower() in synergy_cards or card_name.lower() in synergy_cards:
                analysis.append(f"协同: {relic_data.get('name', relic)} 与该卡有特殊配合")
                relic_synergy += 1.5

    # Check boss compatibility
    boss_data = kb.get_boss(boss_name) if boss_name else None
    if boss_data:
        boss_tips = boss_data.get("strategy_tips", "")
        if "aoe" in tags and ("aoe" in boss_tips.lower() or "群体" in boss_tips):
            analysis.append("Boss适配: AOE卡牌对付该Boss效果良好")
        if "block" in tags and ("格挡" in boss_tips or "防御" in boss_tips):
            analysis.append("Boss适配: 防御卡牌对付该Boss有价值")

    # Check deck composition
    attack_count = sum(1 for c in deck_cards if "strike" in c or "attack" in str(c))
    skill_count = sum(1 for c in deck_cards if "defend" in c or "skill" in str(c))
    if card.get("card_type") == "power" and len(deck_cards) > 10:
        analysis.append("卡组分析: 能力牌可以为卡组提供长期增益")
    if "block" in tags and attack_count > skill_count * 2:
        analysis.append("卡组分析: 当前卡组偏攻击，需要更多防御")

    return "\n".join(analysis)
