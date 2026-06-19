"""Real-time game state tracker with full state diffing.

Detects and emits events for ALL state changes:
- Card played, card drawn (hand diff)
- Turn start / end
- HP change (damage taken, healed)
- Gold change (earned, spent)
- Card picked from reward, card removed/transformed
- Relic gained
- Potion gained, used, discarded
- Floor advance (enemy/elite/rest/shop/event/treasure/boss)
- Screen transitions
- Combat end rewards (gold, relic, card)
"""

import asyncio
import logging
from typing import Optional, Callable, Awaitable, List, Set
from copy import deepcopy
from collections import Counter

from ..models.game_state import GameState, DeckCard
from ..models.events import (
    GameEvent,
    StateChangeEvent,
    CardPickedEvent,
    CardRewardEvent,
    RelicChoiceEvent,
    PotionChoiceEvent,
    MapOpenEvent,
    CombatStartEvent,
    CombatEndEvent,
    CardPlayedEvent,
    RestSiteEvent,
    ShopEnterEvent,
    EventChoiceEvent,
    GameOverEvent,
)

logger = logging.getLogger(__name__)


class DiffEvent(GameEvent):
    """Generic state diff event for things not covered by specific event types."""

    def __init__(self, action: str, details: dict = None, floor: int = 0):
        super().__init__(type="diff", raw={})
        self.action = action
        self.details = details or {}
        self.floor = floor


class StateTracker:
    def __init__(self):
        self.current_state = GameState()
        self.state_history: List[GameState] = []
        self._lock = asyncio.Lock()
        self._state_listeners: list[Callable[[GameState], Awaitable[None]]] = []
        self._event_listeners: list[Callable[[GameEvent], Awaitable[None]]] = []
        self._diff_listeners: list[Callable[[GameEvent], Awaitable[None]]] = []

        # Previous values for diffing
        self._prev: dict = {}  # hp, max_hp, gold, floor, screen, deck_size, deck_uuids, etc.
        self._prev_relic_names: list = []
        self._prev_potion_names: list = []
        self._prev_hand_uuids: Set[str] = set()
        self._prev_turn: int = 0

    def on_state_changed(self, handler: Callable[[GameState], Awaitable[None]]):
        self._state_listeners.append(handler)

    def on_event(self, handler: Callable[[GameEvent], Awaitable[None]]):
        self._event_listeners.append(handler)

    def on_diff_event(self, handler: Callable[[GameEvent], Awaitable[None]]):
        self._diff_listeners.append(handler)

    async def _emit(self, event: GameEvent):
        for h in self._event_listeners:
            try:
                await h(event)
            except Exception:
                logger.exception("Event listener error")
        for h in self._diff_listeners:
            try:
                await h(event)
            except Exception:
                logger.exception("Diff listener error")

    async def handle(self, event: GameEvent):
        async with self._lock:
            for h in self._event_listeners:
                try:
                    await h(event)
                except Exception:
                    logger.exception("Event listener error")

            if isinstance(event, StateChangeEvent):
                await self._apply_state_change(event)
            elif isinstance(event, CombatStartEvent):
                self.current_state.in_combat = True
                self._prev = {}
                self._prev_hand_uuids.clear()
                self._prev_relic_names = []
                self._prev_potion_names = []
            elif isinstance(event, CombatEndEvent):
                self.current_state.in_combat = False
                await self._notify_state()
            elif isinstance(event, (CardRewardEvent, RelicChoiceEvent, MapOpenEvent,
                                      ShopEnterEvent, PotionChoiceEvent,
                                      RestSiteEvent, EventChoiceEvent, GameOverEvent)):
                await self._notify_state()

    # ==================================================================
    #  Main state change handler with full diffing
    # ==================================================================

    async def _apply_state_change(self, event: StateChangeEvent):
        s = self.current_state
        floor = event.floor
        screen = event.screen_type.upper()

        # ---- Diff: HP ----
        prev_hp = self._prev.get("hp", event.hp)
        prev_max = self._prev.get("max_hp", event.max_hp)
        hp_delta = event.hp - prev_hp
        max_delta = event.max_hp - prev_max
        if hp_delta < 0:
            await self._emit(DiffEvent("damage_taken", {"amount": -hp_delta, "hp": event.hp, "max_hp": event.max_hp}, floor))
        elif hp_delta > 0 and not max_delta:
            source = "burning_blood" if event.in_combat else "rest_or_event"
            await self._emit(DiffEvent("healed", {"amount": hp_delta, "hp": event.hp, "source": source}, floor))
        if max_delta != 0:
            await self._emit(DiffEvent("max_hp_changed", {"delta": max_delta, "max_hp": event.max_hp}, floor))

        # ---- Diff: Gold ----
        prev_gold = self._prev.get("gold", event.gold)
        gold_delta = event.gold - prev_gold
        if gold_delta > 0:
            await self._emit(DiffEvent("gold_gained", {"amount": gold_delta, "total": event.gold}, floor))
        elif gold_delta < 0:
            await self._emit(DiffEvent("gold_spent", {"amount": -gold_delta, "remaining": event.gold}, floor))

        # ---- Diff: Floor advance ----
        prev_floor = self._prev.get("floor", floor)
        if floor > prev_floor:
            node_type = self._guess_node_type(screen, event.raw)
            await self._emit(DiffEvent("floor_advanced", {
                "from_floor": prev_floor, "to_floor": floor,
                "node_type": node_type, "screen": screen,
            }, floor))

        # ---- Diff: Deck changes ----  <-- CARD PICKED / CARD REMOVED
        deck_uuids = set()
        deck_cards = []
        for c in event.deck:
            uid = c.get("uuid", "")
            if uid:
                deck_uuids.add(uid)
            deck_cards.append(c)

        prev_uuids = self._prev.get("deck_uuids", deck_uuids)
        prev_size = self._prev.get("deck_size", len(event.deck))
        deck_grew = len(event.deck) > prev_size

        new_cards = [c for c in event.deck if c.get("uuid") not in prev_uuids]
        removed_card_ids = prev_uuids - deck_uuids

        if deck_grew and new_cards and self._prev.get("screen") in ("COMBAT_REWARD", "CARD_REWARD"):
            for card in new_cards:
                await self._emit(CardPickedEvent(
                    type="card_picked", card_name=card.get("name", "?"),
                    card_id=card.get("id", "?"), card_rarity=card.get("rarity", "?"),
                    floor=floor,
                ))
                logger.info(f"Card picked: {card.get('name')} ({card.get('rarity')})")
        elif deck_grew and new_cards and screen not in ("COMBAT_REWARD", "CARD_REWARD"):
            for card in new_cards:
                await self._emit(DiffEvent("card_added", {
                    "name": card.get("name", "?"), "id": card.get("id", "?"),
                    "rarity": card.get("rarity", "?"), "source": screen
                }, floor))

        if removed_card_ids and len(event.deck) < prev_size:
            await self._emit(DiffEvent("card_removed", {
                "count": len(removed_card_ids), "prev_size": prev_size,
                "new_size": len(event.deck)
            }, floor))

        # ---- Diff: Relic gained ----
        if event.relics and len(event.relics) > len(self._prev_relic_names):
            new_relics = [r for r in event.relics if r not in self._prev_relic_names]
            for r in new_relics:
                await self._emit(DiffEvent("relic_gained", {"name": r, "total": len(event.relics)}, floor))

        # ---- Diff: Potion changed ----
        if event.potions:
            prev_pots = self._prev_potion_names or ([None]*3)
            cur_pots = (list(event.potions) + [None, None, None])[:3]
            for i in range(3):
                cur = cur_pots[i]
                pr = prev_pots[i] if i < len(prev_pots) else None
                if pr and not cur:
                    await self._emit(DiffEvent("potion_used", {"name": pr, "slot": i}, floor))
                elif cur and cur != pr and pr is None:
                    await self._emit(DiffEvent("potion_gained", {"name": cur, "slot": i}, floor))
                elif cur and cur != pr and pr is not None:
                    await self._emit(DiffEvent("potion_replaced", {"old": pr, "new": cur, "slot": i}, floor))
            self._prev_potion_names = cur_pots

        # ---- Diff: Screen transition ----
        prev_screen = self._prev.get("screen", "")
        if prev_screen and screen != prev_screen:
            await self._emit(DiffEvent("screen_changed", {
                "from": prev_screen, "to": screen, "screen_name": event.screen_type
            }, floor))

        # ---- Diff: In-combat hand changes ----
        if event.in_combat and event.combat_hand_uuids:
            current_hand = set(event.combat_hand_uuids)
            played = self._prev_hand_uuids - current_hand
            drawn = current_hand - self._prev_hand_uuids
            hand_size = len(self._prev_hand_uuids)

            # Use combat_turn from game data (definitive)
            turn_now = event.combat_turn
            turn_changed = hand_size > 0 and turn_now > self._prev_turn

            logger.debug(f"Combat diff: hand={hand_size}→{len(current_hand)}, "
                         f"played={len(played)}, drawn={len(drawn)}, turn={turn_now} (prev={self._prev_turn})")

            if turn_changed:
                hand_names = [c.get("name","?") for c in event.deck if c.get("uuid") in self._prev_hand_uuids]
                await self._emit(DiffEvent("turn_end", {
                    "turn": self._prev_turn, "hand_size": hand_size
                }, floor))
                if drawn:
                    names = [c.get("name","?") for c in event.deck if c.get("uuid") in drawn]
                    await self._emit(DiffEvent("cards_drawn", {
                        "count": len(drawn), "cards": names, "turn": turn_now
                    }, floor))

            elif played:
                for card in event.deck:
                    if card.get("uuid") in played:
                        await self._emit(CardPlayedEvent(
                            type="card_played", card_name=card.get("name", "?"),
                            card_cost=int(card.get("cost", 0)), turn=turn_now,
                        ))
                        logger.info(f"Card played: {card.get('name')} (turn {turn_now})")

            if drawn and not turn_changed:
                names = [c.get("name","?") for c in event.deck if c.get("uuid") in drawn]
                await self._emit(DiffEvent("cards_drawn", {
                    "count": len(drawn), "cards": names, "turn": turn_now, "in_turn": True
                }, floor))

            self._prev_hand_uuids = current_hand
            self._prev_turn = turn_now

        elif not event.in_combat:
            if self._prev_hand_uuids:
                logger.debug(f"Combat ended, clearing hand ({len(self._prev_hand_uuids)} cards)")
            self._prev_hand_uuids.clear()
            self._prev_turn = 0

        # ---- Update persistent prev values ----
        self._prev["hp"] = event.hp
        self._prev["max_hp"] = event.max_hp
        self._prev["gold"] = event.gold
        self._prev["floor"] = floor
        self._prev["screen"] = screen
        self._prev["deck_uuids"] = deck_uuids
        self._prev["deck_size"] = len(event.deck)
        if event.relics:
            self._prev_relic_names = list(event.relics)

        # ---- Update actual GameState ----
        s.raw = event.raw
        if event.character:
            s.character = event.character
        s.hp = event.hp
        s.max_hp = event.max_hp
        s.gold = event.gold
        s.floor = floor
        s.act = event.act
        s.ascension = event.ascension
        s.act_boss = event.act_boss or s.act_boss
        s.in_combat = event.in_combat
        s.combat_energy = event.combat_energy
        s.combat_block = event.combat_block
        s.combat_turn = event.combat_turn
        # Keep hand cards for AI context
        if event.combat_hand_cards:
            s.combat_hand = [{"name": c.get("name", "?"), "id": c.get("id", "?"),
                              "cost": c.get("cost", 0)} for c in event.combat_hand_cards]
        if event.combat_enemies:
            s.combat_enemies = list(event.combat_enemies)
        if event.deck:
            s.deck = self._parse_deck(event.deck)
        if event.relics:
            s.relics = list(event.relics)
        if event.potions:
            s.potions = list(event.potions)[:3]
            while len(s.potions) < 3:
                s.potions.append(None)

        self.state_history.append(deepcopy(s))
        if len(self.state_history) > 1000:
            self.state_history = self.state_history[-500:]

        await self._notify_state()

    # ==================================================================
    #  Helpers
    # ==================================================================

    @staticmethod
    def _guess_node_type(screen: str, raw: dict) -> str:
        gs = raw.get("game_state", raw)
        room = (gs.get("room_type") or "").lower()
        if "elite" in room:
            return "elite"
        if "boss" in room:
            return "boss"
        if "treasure" in room:
            return "treasure"
        if "shop" in room:
            return "shop"
        if "event" in room:
            return "event"
        if "rest" in room:
            return "rest"
        if screen == "MAP":
            return "map_view"
        return "enemy"

    def _parse_deck(self, raw_deck: list) -> List[DeckCard]:
        cards = []
        for item in raw_deck:
            if isinstance(item, str):
                cards.append(DeckCard(id=item, name=item, cost=0, card_type="?", rarity="?"))
            elif isinstance(item, dict):
                cards.append(DeckCard(
                    id=item.get("id", item.get("name", "?")),
                    name=item.get("name", item.get("id", "?")),
                    cost=int(item.get("cost", 0)),
                    card_type=str(item.get("type", item.get("card_type", "?"))),
                    rarity=str(item.get("rarity", "?")),
                    upgraded=bool(item.get("upgraded", item.get("upgrades", False))),
                ))
        return cards

    async def _notify_state(self):
        snap = deepcopy(self.current_state)
        for h in self._state_listeners:
            try:
                await h(snap)
            except Exception:
                logger.exception("State listener error")

    def snapshot(self) -> GameState:
        return deepcopy(self.current_state)
