from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from enum import Enum


class Character(str, Enum):
    IRONCLAD = "IRONCLAD"
    SILENT = "SILENT"
    DEFECT = "DEFECT"
    WATCHER = "WATCHER"


@dataclass
class DeckCard:
    """Lightweight representation of a card currently in the deck."""
    id: str
    name: str
    cost: int
    card_type: str
    rarity: str
    upgraded: bool = False
    count: int = 1


@dataclass
class GameState:
    """Snapshot of the current game state."""
    character: str = ""
    hp: int = 0
    max_hp: int = 0
    gold: int = 0
    floor: int = 0
    act: int = 1
    ascension: int = 0
    deck: List[DeckCard] = field(default_factory=list)
    relics: List[str] = field(default_factory=list)
    potions: List[Optional[str]] = field(default_factory=lambda: [None, None, None])
    act_boss: str = ""
    in_combat: bool = False
    # Combat state (for AI decision making)
    combat_energy: int = 0
    combat_block: int = 0
    combat_hand: List[Dict] = field(default_factory=list)  # [{name,id,cost},...]
    combat_enemies: List[Dict] = field(default_factory=list)  # [{name,hp,max_hp,intent,block},...]
    combat_turn: int = 0
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def deck_size(self) -> int:
        return len(self.deck)

    @property
    def deck_names(self) -> List[str]:
        return [c.name for c in self.deck]

    def summary(self) -> str:
        return (
            f"Character={self.character} Asc={self.ascension} "
            f"Act={self.act} Floor={self.floor} "
            f"HP={self.hp}/{self.max_hp} Gold={self.gold} "
            f"DeckSize={self.deck_size}"
        )
