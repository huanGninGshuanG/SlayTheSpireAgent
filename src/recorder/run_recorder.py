"""Run recorder: captures all events across a full game run for retrospective."""

import json
import os
import time
from datetime import datetime
from typing import Optional

from ..models.events import (
    GameEvent, StateChangeEvent, CardRewardEvent, RelicChoiceEvent,
    PotionChoiceEvent, MapOpenEvent, ShopEnterEvent,
    CombatStartEvent, CombatEndEvent, CardPlayedEvent,
    CardPickedEvent, RestSiteEvent, EventChoiceEvent, GameOverEvent,
)


class RunRecorder:
    """Records all game events for post-game retrospective analysis."""

    def __init__(self):
        self.run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        self._started = False
        self._ended = False

        # Run metadata
        self.metadata = {
            "character": "", "ascension": 0, "seed": "",
            "start_time": datetime.now().isoformat(),
        }

        # Timeline
        self.timeline = []            # [{time, type, floor, details}, ...]
        self.combats = []             # [{floor, enemies, is_elite, hp_before, hp_after, damage_taken, turns, cards_played, potions_used}, ...]
        self.decisions = []           # [{type, floor, options, chosen, agent_recommendation, chose_against_agent}, ...]
        self.floors = []              # [{floor, node_type, hp, max_hp, gold, deck_size}, ...]
        self.outcome = None           # {victory, score, floor_reached, killed_by}

        # Current combat tracking
        self._current_combat = None
        self._prev_hp = 0
        self._prev_max_hp = 0

    # ==================================================================
    #  Event handlers
    # ==================================================================

    async def on_state_change(self, event: StateChangeEvent):
        if not self._started and event.character:
            self._started = True
            self.metadata["character"] = event.character
            self.metadata["ascension"] = event.ascension
            self.metadata["seed"] = str(event.raw.get("game_state", {}).get("seed", ""))

        if not self._started:
            return

        # Floor transition
        floor = event.floor
        if not self.floors or floor > self.floors[-1].get("floor", 0):
            # Guess node type
            raw_gs = event.raw.get("game_state", {})
            room = (raw_gs.get("room_type") or "").lower()
            if "elite" in room:
                ntype = "elite"
            elif "boss" in room:
                ntype = "boss"
            elif "shop" in room:
                ntype = "shop"
            elif "event" in room:
                ntype = "event"
            elif "treasure" in room:
                ntype = "treasure"
            elif "rest" in room:
                ntype = "rest"
            else:
                ntype = "enemy"

            self.floors.append({
                "floor": floor, "node_type": ntype,
                "hp": event.hp, "max_hp": event.max_hp,
                "gold": event.gold,
                "deck_size": len(event.deck),
            })

            self.timeline.append({
                "time": time.time(), "type": "floor_enter",
                "floor": floor, "node_type": ntype,
            })

        self._prev_hp = event.hp
        self._prev_max_hp = event.max_hp

    async def on_combat_start(self, event: CombatStartEvent):
        self._current_combat = {
            "floor": event.floor,
            "enemies": event.enemies,
            "is_elite": event.is_elite,
            "is_boss": event.is_boss,
            "hp_before": event.hp,
            "hp_after": 0,
            "damage_taken": 0,
            "turns_taken": 0,
            "cards_played": [],
            "potions_used": [],
        }
        self.timeline.append({
            "time": time.time(), "type": "combat_start",
            "floor": event.floor, "enemies": event.enemies,
        })

    async def on_combat_end(self, event: CombatEndEvent):
        if self._current_combat:
            self._current_combat["hp_after"] = self._prev_hp
            self._current_combat["damage_taken"] = (
                self._current_combat["hp_before"] - self._prev_hp
            )
            self.combats.append(self._current_combat)
            self._current_combat = None
        self.timeline.append({
            "time": time.time(), "type": "combat_end",
            "floor": event.floor, "victory": event.victory,
        })

    async def on_card_played(self, event: CardPlayedEvent):
        if self._current_combat:
            self._current_combat["cards_played"].append({
                "name": event.card_name, "cost": event.card_cost,
                "turn": event.turn,
            })
            # Track max turn as turns_taken
            if event.turn > self._current_combat["turns_taken"]:
                self._current_combat["turns_taken"] = event.turn

    async def on_card_picked(self, event: CardPickedEvent):
        self.decisions.append({
            "type": "card_pick",
            "floor": event.floor,
            "chosen": event.card_name,
            "rarity": event.card_rarity,
            "id": event.card_id,
        })

    async def on_card_reward(self, event: CardRewardEvent):
        if event.cards:
            self.decisions.append({
                "type": "card_reward_display",
                "floor": event.floor,
                "options": [c.get("name", "?") for c in event.cards],
                "can_skip": event.can_skip,
            })

    async def on_relic_choice(self, event: RelicChoiceEvent):
        self.decisions.append({
            "type": "relic_choice",
            "floor": event.floor,
            "options": event.relics,
            "source": event.source,
        })

    async def on_potion_decision(self, event: PotionChoiceEvent):
        self.decisions.append({
            "type": "potion_choice",
            "floor": event.floor,
            "potion": event.potion,
            "must_discard": event.must_discard,
            "current_slots": event.current_slots,
        })

    async def on_shop(self, event: ShopEnterEvent):
        self.decisions.append({
            "type": "shop",
            "floor": event.floor,
            "gold": event.gold,
            "cards_available": len(event.cards),
            "relics_available": len(event.relics),
            "potions_available": len(event.potions),
        })

    async def on_rest(self, event: RestSiteEvent):
        self.decisions.append({
            "type": "rest_site",
            "floor": event.floor,
            "hp": event.hp,
            "max_hp": event.max_hp,
        })

    async def on_event_choice(self, event: EventChoiceEvent):
        self.decisions.append({
            "type": "event",
            "floor": event.floor,
            "event_name": event.event_name,
            "option_count": len(event.options),
        })

    async def on_potion_used(self, data: dict):
        if self._current_combat:
            self._current_combat["potions_used"].append(data.get("name", "?"))

    async def on_game_over(self, event: GameOverEvent):
        self._ended = True
        self.outcome = {
            "victory": event.victory,
            "score": event.score,
            "floor_reached": event.floor,
            "killed_by": event.killed_by,
        }
        self.metadata["end_time"] = datetime.now().isoformat()
        self.timeline.append({
            "time": time.time(), "type": "game_over",
            "victory": event.victory, "score": event.score,
        })

    # ==================================================================
    #  Export
    # ==================================================================

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "metadata": self.metadata,
            "outcome": self.outcome,
            "summary": self._build_summary(),
            "floors": self.floors,
            "combats": self.combats,
            "decisions": self.decisions,
            "timeline_count": len(self.timeline),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2, default=str)

    def export(self, output_dir: str = "reports"):
        os.makedirs(output_dir, exist_ok=True)
        char = (self.metadata.get("character") or "unknown").lower()
        path = os.path.join(output_dir, f"run_{self.run_id}_{char}_a{self.metadata['ascension']}.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_json())
        return path

    def _build_summary(self) -> dict:
        total_dmg = sum(c.get("damage_taken", 0) for c in self.combats)
        total_cards = sum(len(c.get("cards_played", [])) for c in self.combats)
        total_potions = sum(len(c.get("potions_used", [])) for c in self.combats)
        elites = sum(1 for c in self.combats if c.get("is_elite"))
        bosses = sum(1 for c in self.combats if c.get("is_boss"))

        return {
            "total_combats": len(self.combats),
            "elites_killed": elites,
            "bosses_killed": bosses,
            "total_damage_taken": total_dmg,
            "total_cards_played": total_cards,
            "total_potions_used": total_potions,
            "floors_visited": len(self.floors),
            "decisions_made": len(self.decisions),
        }
