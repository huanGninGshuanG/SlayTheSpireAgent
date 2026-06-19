"""LangChain tool for querying relic knowledge base."""

from langchain_core.tools import tool
from ...knowledge import get_knowledge_base


@tool
def get_relic_info(relic_name: str) -> str:
    """查询一个遗物的详细信息和评分。

    Args:
        relic_name: 遗物名称（中文或英文），如 "死灵之书" "Dead Branch"
    """
    kb = get_knowledge_base()
    relic = kb.get_relic(relic_name)
    if not relic:
        return f"未找到遗物: {relic_name}"
    synergy = relic.get("synergy_cards", [])
    synergy_str = ", ".join(synergy[:8]) if synergy else "无"
    return (
        f"遗物: {relic['name']} ({relic.get('id','?')})\n"
        f"级别: {relic.get('tier','?')} | 评分: {relic.get('tier_score',0)}/10\n"
        f"效果: {relic.get('description','?')}\n"
        f"配合卡牌: {synergy_str}\n"
        f"备注: {relic.get('notes','?')}"
    )


@tool
def compare_relics(relic_names: str) -> str:
    """比较多个遗物的评分，按强度排序。

    Args:
        relic_names: 遗物名称列表，用逗号分隔，如 "Dead Branch,Toxic Egg,Snecko Eye"
    """
    kb = get_knowledge_base()
    names = [r.strip() for r in relic_names.split(",") if r.strip()]
    results = []
    for name in names:
        relic = kb.get_relic(name)
        if relic:
            results.append((relic["name"], relic.get("tier_score", 0), relic.get("tier", "?")))
        else:
            results.append((name, 0, "?"))
    results.sort(key=lambda x: x[1], reverse=True)
    lines = [f"{i+1}. {n} — 评分: {s}/10 (级别: {t})" for i, (n, s, t) in enumerate(results)]
    return "\n".join(lines)


@tool
def evaluate_relic_synergy(relic_name: str, deck_card_names: str, current_relics: str) -> str:
    """评估一个遗物与当前卡组和已有遗物的协同度。

    Args:
        relic_name: 候选遗物名称
        deck_card_names: 当前卡组卡牌名称，逗号分隔
        current_relics: 已有遗物名称，逗号分隔
    """
    kb = get_knowledge_base()
    relic = kb.get_relic(relic_name)
    if not relic:
        return f"未找到遗物: {relic_name}"

    deck_cards = [c.strip().lower() for c in deck_card_names.split(",") if c.strip()]
    cur_relics = [r.strip().lower() for r in current_relics.split(",") if r.strip()]

    synergy_cards = [s.lower() for s in relic.get("synergy_cards", [])]
    matched = [c for c in deck_cards if c in synergy_cards or any(c in sc for sc in synergy_cards)]

    analysis = [f"遗物: {relic['name']} | 基础评分: {relic.get('tier_score',0)}/10"]

    if matched:
        analysis.append(f"卡组协同: 与 {len(matched)} 张卡牌有配合 ({', '.join(matched)})")
    else:
        analysis.append("卡组协同: 与当前卡组无明显协同")

    analysis.append(f"级别: {relic.get('tier','?')} | {relic.get('notes','?')}")
    return "\n".join(analysis)
