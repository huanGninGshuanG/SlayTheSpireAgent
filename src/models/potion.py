from __future__ import annotations

from enum import Enum
from dataclasses import dataclass
from typing import Optional


class PotionRarity(str, Enum):
    COMMON = "common"
    UNCOMMON = "uncommon"
    RARE = "rare"


@dataclass
class Potion:
    id: str
    name: str
    rarity: PotionRarity
    description: str
    tier_score: float = 5.0
    character: Optional[str] = None
