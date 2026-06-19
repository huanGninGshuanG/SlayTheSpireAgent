from __future__ import annotations

from enum import Enum
from dataclasses import dataclass
from typing import Optional


class RelicTier(str, Enum):
    STARTER = "starter"
    COMMON = "common"
    UNCOMMON = "uncommon"
    RARE = "rare"
    BOSS = "boss"
    SHOP = "shop"
    EVENT = "event"


@dataclass
class Relic:
    id: str
    name: str
    tier: RelicTier
    description: str
    flavor_text: str = ""
    character: Optional[str] = None
    tier_score: float = 5.0
