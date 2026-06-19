from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime


@dataclass
class RunMetadata:
    character: str = ""
    ascension: int = 0
    seed: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class RunOutcome:
    victory: bool = False
    score: int = 0
    floor_reached: int = 0
    act_reached: int = 0
    killed_by: Optional[str] = None


@dataclass
class CardPlay:
    card_name: str
    turn: int
    cost: int = 0


@dataclass
class CombatRecord:
    floor: int
    enemies: List[str] = field(default_factory=list)
    is_elite: bool = False
    is_boss: bool = False
    hp_before: int = 0
    hp_after: int = 0
    damage_taken: int = 0
    turns_taken: int = 0
    cards_played: List[CardPlay] = field(default_factory=list)
    potions_used: List[str] = field(default_factory=list)


@dataclass
class DecisionRecord:
    decision_type: str          # card_pick, relic_pick, potion_pick, route_plan, shop, event, rest
    floor: int
    options: List[str] = field(default_factory=list)
    chosen: str = ""
    agent_recommendation: dict = field(default_factory=dict)
    chose_against_agent: bool = False


@dataclass
class RestSiteRecord:
    floor: int
    action: str                # rest or upgrade
    target: Optional[str] = None
    hp_before: int = 0
    hp_after: int = 0


@dataclass
class ShopRecord:
    floor: int
    gold_before: int = 0
    gold_spent: int = 0
    purchases: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)


@dataclass
class FloorTransition:
    floor: int
    node_type: str              # the type of node just entered/completed
    hp: int
    max_hp: int
    gold: int
    deck_size: int
