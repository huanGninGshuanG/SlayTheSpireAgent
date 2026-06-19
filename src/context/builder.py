"""Context builder: formats game state + options into LLM-readable text."""

from typing import List, Optional, Dict, Any
from ..models.game_state import GameState


def build_context(state: GameState) -> str:
    """Build a concise text summary of the current game state for LLM consumption."""
    hp_pct = state.hp / max(state.max_hp, 1) * 100

    deck_summary = []
    for c in state.deck:
        name = c.name
        tag = f"+{name}" if c.upgraded else name
        deck_summary.append(f"{tag}({c.cost}费)")

    parts = [
        f"角色: {state.character} | 进阶: {state.ascension}",
        f"HP: {state.hp}/{state.max_hp} ({hp_pct:.0f}%) | 金币: {state.gold}",
        f"关卡: Act {state.act} Floor {state.floor} | Boss: {state.act_boss}",
        f"卡组({len(state.deck)}张): {', '.join(deck_summary[:30])}",
        f"遗物({len(state.relics)}个): {', '.join(state.relics[:15])}",
    ]

    pots = [p or "空" for p in (state.potions or [None, None, None])[:3]]
    parts.append(f"药水: [{pots[0]}] [{pots[1]}] [{pots[2]}]")

    return "\n".join(parts)


def format_card_options(cards: List[Dict[str, Any]]) -> str:
    """Format a list of card options for display."""
    lines = []
    for i, card in enumerate(cards):
        name = card.get("name", "?")
        cost = card.get("cost", "?")
        rarity = card.get("rarity", "?")
        cid = card.get("id", "")
        lines.append(f"[{i+1}] {name} ({cost}费, {rarity})")
        if cid:
            lines[-1] += f" ID={cid}"
    return "\n".join(lines)


def build_combat_context(state: GameState) -> str:
    """Build context specifically for in-combat decisions."""
    base = build_context(state)

    # Enemy info
    enemy_lines = ["## 敌人信息"]
    for e in state.combat_enemies:
        intent_str = f"意图={e.get('intent','?')}({e.get('damage',0)}伤害)" if e.get('damage') else f"意图={e.get('intent','?')}"
        enemy_lines.append(
            f"  {e.get('name','?')}: HP={e.get('hp',0)}/{e.get('max_hp',0)} "
            f"护甲={e.get('block',0)} {intent_str}"
        )
    enemy_lines.append("")

    # Hand info
    hand_lines = ["## 当前手牌"]
    for i, c in enumerate(state.combat_hand):
        hand_lines.append(f"  [{i+1}] {c.get('name','?')} — {c.get('cost',0)}费")
    hand_lines.append("")

    # Player combat stats
    stats = [
        f"## 战斗状态",
        f"  能量: {state.combat_energy} | 护甲: {state.combat_block} | 回合: {state.combat_turn}",
        f"",
    ]

    return base + "\n\n" + "\n".join(stats + enemy_lines + hand_lines)


def format_relic_options(relics: List[str]) -> str:
    """Format a list of relic options."""
    return "\n".join(f"[{i+1}] {r}" for i, r in enumerate(relics))


def format_potion_options(new_potion: str, current: List[Optional[str]]) -> str:
    """Format potion options with current slots."""
    lines = [f"新药水: {new_potion}", "当前药水栏:"]
    for i, p in enumerate(current[:3]):
        lines.append(f"  [{i+1}] {p or '(空)'}")
    return "\n".join(lines)
