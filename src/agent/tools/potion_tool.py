"""LangChain tool for querying potion knowledge base."""

from langchain_core.tools import tool
from ...knowledge import get_knowledge_base


@tool
def get_potion_info(potion_name: str) -> str:
    """查询一瓶药水的详细信息和评分。

    Args:
        potion_name: 药水名称，如 "Fruit Juice" "Ghost in a Jar"
    """
    kb = get_knowledge_base()
    potion = kb.get_potion(potion_name)
    if not potion:
        return f"未找到药水: {potion_name}"
    return (
        f"药水: {potion['name']}\n"
        f"稀有度: {potion.get('rarity','?')} | 评分: {potion.get('tier_score',0)}/10\n"
        f"效果: {potion.get('description','?')}\n"
        f"备注: {potion.get('notes','?')}"
    )


@tool
def compare_potions(potion_names: str) -> str:
    """比较多瓶药水的评分，按强度排序。

    Args:
        potion_names: 药水名称列表，逗号分隔
    """
    kb = get_knowledge_base()
    names = [p.strip() for p in potion_names.split(",") if p.strip()]
    results = []
    for name in names:
        potion = kb.get_potion(name)
        if potion:
            results.append((potion["name"], potion.get("tier_score", 0), potion.get("rarity", "?")))
        else:
            results.append((name, 0, "?"))
    results.sort(key=lambda x: x[1], reverse=True)
    lines = [f"{i+1}. {n} — 评分: {s}/10 ({t})" for i, (n, s, t) in enumerate(results)]
    return "\n".join(lines)


@tool
def evaluate_potion_decision(new_potion: str, current_potions: str, hp_percent: float, boss_name: str) -> str:
    """评估是否应该拾取一瓶新药水，以及如果需要丢弃应该丢弃哪一瓶。

    Args:
        new_potion: 新获得的药水名称
        current_potions: 当前已持有的药水名称，逗号分隔（空位用 "empty" 表示）
        hp_percent: 当前血量百分比，如 0.75 表示 75%
        boss_name: 当前Boss名称
    """
    kb = get_knowledge_base()
    new = kb.get_potion(new_potion)
    if not new:
        return f"未找到药水: {new_potion}"

    cur_names = [p.strip() for p in current_potions.split(",") if p.strip() and p.strip().lower() != "empty"]
    cur_potions = []
    for name in cur_names:
        p = kb.get_potion(name)
        if p:
            cur_potions.append(p)

    analysis = [f"新药水: {new_potion} (评分: {new.get('tier_score',0)}/10)"]

    if len(cur_potions) < 3:
        analysis.append("药水栏有空位，可以直接拾取。")
        return "\n".join(analysis)

    # Need to discard one
    analysis.append("药水栏已满，需要丢弃一瓶：")

    # Rank from lowest to highest
    all_potions = cur_potions + [new]
    all_potions.sort(key=lambda x: x.get("tier_score", 0))

    for i, p in enumerate(all_potions):
        marker = " ← 推荐丢弃" if i == 0 and p != new else (" ← 新药水" if p == new else "")
        analysis.append(f"  {p['name']} (评分: {p.get('tier_score',0)}/10){marker}")

    if hp_percent < 0.5 and any("heal" in p.get("description","").lower() or "reg" in p.get("id","").lower() for p in cur_potions):
        analysis.append("提示: 血量偏低，保留有回复效果的药水。")

    return "\n".join(analysis)
