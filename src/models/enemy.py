from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Enemy:
    id: str
    name: str
    max_hp: int
    is_elite: bool = False
    is_boss: bool = False
    attack_patterns: List[str] = field(default_factory=list)


@dataclass
class Boss:
    id: str
    name: str
    act: int
    max_hp: int
    description: str = ""
    strategy_tips: str = ""
    attack_patterns: List[str] = field(default_factory=list)
