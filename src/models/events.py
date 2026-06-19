from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
import time


@dataclass
class GameEvent:
    """Base class for all game events from WebSocket."""
    type: str
    timestamp: float = field(default_factory=time.time)
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class StateChangeEvent(GameEvent):
    """Regular game state update."""
    hp: int = 0
    max_hp: int = 0
    gold: int = 0
    floor: int = 0
    act: int = 1
    ascension: int = 0
    character: str = ""
    deck: List[dict] = field(default_factory=list)
    relics: List[str] = field(default_factory=list)
    potions: List[Optional[str]] = field(default_factory=list)
    act_boss: str = ""
    in_combat: bool = False
    screen_type: str = ""
    # Combat diff fields (for detecting card plays)
    combat_hand_uuids: List[str] = field(default_factory=list)
    combat_discard_uuids: List[str] = field(default_factory=list)
    combat_exhaust_uuids: List[str] = field(default_factory=list)
    combat_turn: int = 0
    combat_energy: int = 0
    combat_block: int = 0
    combat_hand_cards: List[dict] = field(default_factory=list)  # full hand card details
    combat_enemies: List[dict] = field(default_factory=list)


@dataclass
class CardPickedEvent(GameEvent):
    """A card was picked from a reward screen (detected via state diff)."""
    card_name: str = ""
    card_id: str = ""
    card_rarity: str = ""
    floor: int = 0


@dataclass
class CardRewardEvent(GameEvent):
    """Card reward screen - pick one of N cards."""
    cards: List[dict] = field(default_factory=list)
    can_skip: bool = True
    floor: int = 0


@dataclass
class RelicChoiceEvent(GameEvent):
    """Choose a relic (chest, boss, event, elite)."""
    relics: List[str] = field(default_factory=list)
    source: str = ""          # "chest", "boss", "event", "elite"
    can_skip: bool = False
    floor: int = 0


@dataclass
class PotionChoiceEvent(GameEvent):
    """Potion obtained - may need to discard."""
    potion: str = ""
    current_slots: List[Optional[str]] = field(default_factory=list)
    must_discard: bool = False
    floor: int = 0


@dataclass
class MapOpenEvent(GameEvent):
    """Map opened for route selection."""
    act: int = 0
    boss_name: str = ""
    nodes: List[dict] = field(default_factory=list)


@dataclass
class ShopEnterEvent(GameEvent):
    """Entered a shop."""
    cards: List[dict] = field(default_factory=list)
    relics: List[dict] = field(default_factory=list)
    potions: List[dict] = field(default_factory=list)
    purge_cost: int = 0
    gold: int = 0
    floor: int = 0


@dataclass
class EventChoiceEvent(GameEvent):
    """An in-game event with choices."""
    event_name: str = ""
    options: List[dict] = field(default_factory=list)
    floor: int = 0


@dataclass
class CombatStartEvent(GameEvent):
    """Combat started."""
    enemies: List[str] = field(default_factory=list)
    is_elite: bool = False
    is_boss: bool = False
    floor: int = 0
    hp: int = 0


@dataclass
class CombatEndEvent(GameEvent):
    """Combat ended."""
    victory: bool = True
    damage_taken: int = 0
    floor: int = 0
    reward_cards: List[dict] = field(default_factory=list)
    reward_gold: int = 0
    reward_relic: Optional[str] = None


@dataclass
class CardPlayedEvent(GameEvent):
    """A card was played during combat."""
    card_name: str = ""
    card_cost: int = 0
    turn: int = 0


@dataclass
class RestSiteEvent(GameEvent):
    """At a rest site (campfire)."""
    options: List[str] = field(default_factory=list)  # ["rest", "upgrade", "recall", ...]
    upgradeable_cards: List[str] = field(default_factory=list)
    hp: int = 0
    max_hp: int = 0
    floor: int = 0


@dataclass
class GameOverEvent(GameEvent):
    """Game ended."""
    victory: bool = False
    score: int = 0
    floor: int = 0
    act: int = 0
    killed_by: Optional[str] = None
