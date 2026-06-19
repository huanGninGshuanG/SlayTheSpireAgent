import json
import os
from typing import Dict, Any, Optional

_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


def _load_json(filename: str) -> dict:
    path = os.path.join(_DATA_DIR, filename)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class KnowledgeLoader:
    """Loads and queries static game knowledge databases."""

    def __init__(self):
        self._cards_db: Optional[dict] = None
        self._relics_db: Optional[dict] = None
        self._potions_db: Optional[dict] = None
        self._bosses_db: Optional[dict] = None
        self._tier_lists: Optional[dict] = None

    def load_all(self):
        self._cards_db = _load_json("cards_db.json")
        self._relics_db = _load_json("relics_db.json")
        self._potions_db = _load_json("potions_db.json")
        self._bosses_db = _load_json("bosses_db.json")
        self._tier_lists = _load_json("tier_lists.json")

    # --- Card ---
    def get_card(self, card_name: str) -> Optional[dict]:
        for group in self._cards_db.values():
            for card in group:
                if card["name"].lower() == card_name.lower():
                    return card
        return None

    def get_card_tier_score(self, card_name: str) -> Optional[float]:
        card = self.get_card(card_name)
        return card["tier_score"] if card else None

    def get_cards_by_class(self, cls: str) -> list:
        group = self._cards_db.get(cls, [])
        return group

    # --- Relic ---
    def _get_relics_list(self) -> list:
        """Get relics as flat list regardless of storage structure."""
        if isinstance(self._relics_db, list):
            return self._relics_db
        # Handle dict with keys like "relics", tier groups, etc.
        for key in ("relics", "starter", "common", "uncommon", "rare", "boss", "shop", "event"):
            val = self._relics_db.get(key)
            if isinstance(val, list):
                return val
        # Fallback: flatten all list values
        result = []
        for v in self._relics_db.values():
            if isinstance(v, list):
                result.extend(v)
        return result

    def get_relic(self, relic_name: str) -> Optional[dict]:
        for relic in self._get_relics_list():
            if relic["name"].lower() == relic_name.lower():
                return relic
        return None

    def get_relic_tier_score(self, relic_name: str) -> Optional[float]:
        relic = self.get_relic(relic_name)
        return relic["tier_score"] if relic else None

    # --- Potion ---
    def _get_potions_list(self) -> list:
        if isinstance(self._potions_db, list):
            return self._potions_db
        if "potions" in self._potions_db:
            return self._potions_db["potions"]
        result = []
        for v in self._potions_db.values():
            if isinstance(v, list):
                result.extend(v)
        return result

    def get_potion(self, potion_name: str) -> Optional[dict]:
        for potion in self._get_potions_list():
            if potion["name"].lower() == potion_name.lower():
                return potion
        return None

    def get_potion_tier_score(self, potion_name: str) -> Optional[float]:
        potion = self.get_potion(potion_name)
        return potion["tier_score"] if potion else None

    # --- Boss ---
    def _get_bosses_list(self) -> list:
        if isinstance(self._bosses_db, list):
            return self._bosses_db
        if "bosses" in self._bosses_db:
            return self._bosses_db["bosses"]
        return list(self._bosses_db.values()) if self._bosses_db else []

    def get_boss(self, boss_name: str) -> Optional[dict]:
        for boss in self._get_bosses_list():
            if boss["name"].lower() == boss_name.lower():
                return boss
        return None

    # --- Tier Lists ---
    def get_card_tier(self, character: str, card_name: str) -> Optional[str]:
        tiers = self._tier_lists.get("card_tiers", {}).get(character, {})
        for tier, cards in tiers.items():
            if card_name in cards:
                return tier
        return None

    def get_relic_tier(self, relic_group: str, relic_name: str) -> Optional[str]:
        groups = self._tier_lists.get("relic_tiers", {})
        for group_name, tiers in groups.items():
            if group_name == relic_group:
                for tier, relics in tiers.items():
                    if relic_name in relics:
                        return tier
        return None

    @property
    def cards_db(self) -> dict:
        if self._cards_db is None:
            self.load_all()
        return self._cards_db

    @property
    def relics_db(self) -> dict:
        if self._relics_db is None:
            self.load_all()
        return self._relics_db

    @property
    def potions_db(self) -> dict:
        if self._potions_db is None:
            self.load_all()
        return self._potions_db

    @property
    def bosses_db(self) -> list:
        if self._bosses_db is None:
            self.load_all()
        return self._bosses_db

    @property
    def tier_lists(self) -> dict:
        if self._tier_lists is None:
            self.load_all()
        return self._tier_lists


_kb_instance: Optional[KnowledgeLoader] = None


def get_knowledge_base() -> KnowledgeLoader:
    global _kb_instance
    if _kb_instance is None:
        _kb_instance = KnowledgeLoader()
        _kb_instance.load_all()
    return _kb_instance
