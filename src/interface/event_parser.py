"""Parse raw Communication Mod WebSocket messages into standard GameEvent objects."""

import logging
from typing import Optional, Callable, Awaitable

from ..models.events import (
    GameEvent,
    StateChangeEvent,
    CardRewardEvent,
    RelicChoiceEvent,
    PotionChoiceEvent,
    MapOpenEvent,
    ShopEnterEvent,
    CombatStartEvent,
    CombatEndEvent,
    CardPlayedEvent,
    RestSiteEvent,
    EventChoiceEvent,
    GameOverEvent,
)

logger = logging.getLogger(__name__)

# Recognized top-level keys that indicate specific game screens/states
RECOGNIZED_EVENT_KEYS = {
    "game_state", "state", "combat_state",
    "battle_state", "reward", "reward_screen",
    "card_reward", "relic_reward", "potion_reward",
    "map", "map_state", "map_open",
    "shop", "shop_state",
    "event", "event_state",
    "rest", "rest_site",
    "game_over", "game_end",
    "player", "combat",
}


class EventParser:
    """Parses raw JSON from the Communication Mod into typed GameEvent objects.

    The Communication Mod protocol is not rigidly standardized.
    Key patterns handled:
    - Direct type-based: {"type": "state", "game_state": {...}}
    - Command-based: {"type": "command", "command": "state", "state": {...}}
    - Flat state updates: {"player": {...}, "combat": {...}, ...}
    - Full game state dumps sent periodically.
    """

    def __init__(self):
        self._handlers: list[Callable[[GameEvent], Awaitable[None]]] = []

    def on_parsed(self, handler: Callable[[GameEvent], Awaitable[None]]):
        self._handlers.append(handler)

    async def parse(self, raw: dict) -> Optional[GameEvent]:
        """Parse a raw JSON dict into a GameEvent. Returns None if unrecognized."""
        if not isinstance(raw, dict):
            return None

        # --- Communication Mod format ---
        # {"game_state": {...}, "available_commands": [...], "in_game": true}
        if "game_state" in raw and isinstance(raw["game_state"], dict):
            return await self._parse_comm_mod(raw)

        event_type = raw.get("type", "")

        # --- Command-based format ---
        if event_type == "command":
            command = raw.get("command", raw.get("action", ""))
            state_data = raw.get("state", raw.get("data", {}))
            if command in ("state", "update", "game_state"):
                return await self._emit(self._parse_state_change(state_data))
            if command in ("combat_start", "battle_start"):
                return await self._emit(self._parse_combat_start(state_data))
            if command in ("combat_end", "battle_end"):
                return await self._emit(self._parse_combat_end(state_data))
            if command in ("reward", "card_reward"):
                return await self._emit(self._parse_card_reward(state_data))
            if command in ("relic_choice", "relic_reward"):
                return await self._emit(self._parse_relic_choice(state_data))
            if command == "map":
                return await self._emit(self._parse_map(state_data))
            if command == "shop":
                return await self._emit(self._parse_shop(state_data))
            if command == "rest":
                return await self._emit(self._parse_rest(state_data))
            if command in ("game_over", "game_end"):
                return await self._emit(self._parse_game_over(state_data))
            if command == "card_played":
                return await self._emit(self._parse_card_played(state_data))
            # Unrecognized command — try interpreting as generic state
            if isinstance(state_data, dict) and state_data:
                return await self._emit(self._parse_state_change(state_data))
            return None

        # --- Direct type-based format ---
        if event_type in ("state", "update", "game_state", "state_change"):
            return await self._emit(self._parse_state_change(raw))

        if event_type in ("combat_start", "battle_start"):
            return await self._emit(self._parse_combat_start(raw))

        if event_type in ("combat_end", "battle_end"):
            return await self._emit(self._parse_combat_end(raw))

        if event_type in ("reward", "card_reward"):
            return await self._emit(self._parse_card_reward(raw))

        if event_type in ("relic_choice", "relic_reward"):
            return await self._emit(self._parse_relic_choice(raw))

        if event_type in ("potion_choice", "potion_reward"):
            return await self._emit(self._parse_potion_choice(raw))

        if event_type in ("map", "map_open", "map_state"):
            return await self._emit(self._parse_map(raw))

        if event_type in ("shop", "shop_state"):
            return await self._emit(self._parse_shop(raw))

        if event_type in ("event", "event_choice"):
            return await self._emit(self._parse_event_choice(raw))

        if event_type in ("rest", "rest_site", "campfire"):
            return await self._emit(self._parse_rest(raw))

        if event_type in ("game_over", "game_end", "death", "victory"):
            return await self._emit(self._parse_game_over(raw))

        if event_type == "card_played":
            return await self._emit(self._parse_card_played(raw))

        if event_type in ("potion_obtain", "potion_drop"):
            return await self._emit(self._parse_potion_choice(raw))

        # --- Generic state inference ---
        # Many mods just send a top-level state object periodically.
        if "player" in raw or "game_state" in raw or "floor" in raw:
            return await self._emit(self._parse_state_change(raw))

        # Log unrecognized for debugging
        msg_type = raw.get("type", "?")
        logger.debug(f"Unrecognized event type: {msg_type} keys={list(raw.keys())[:5]}")
        return None

    # ------------------------------------------------------------------
    #  Communication Mod format handler
    #  {"game_state": {...}, "available_commands": [...], "in_game": true}
    # ------------------------------------------------------------------

    async def _parse_comm_mod(self, raw: dict) -> Optional[GameEvent]:
        gs = raw.get("game_state", {})

        # 1. Always emit a state_change event
        state = self._parse_comm_mod_state(raw, gs)
        await self._emit(state)

        # 2. Detect screen-specific events
        screen = (gs.get("screen_type") or gs.get("screen_name") or "").upper()

        if screen in ("COMBAT_REWARD", "CARD_REWARD"):
            ss = gs.get("screen_state", {})
            rewards = ss.get("rewards", [])
            cards = []
            potions_seen = []

            # Card details are in screen_state.cards (not in rewards array)
            screen_cards = ss.get("cards", [])
            if screen_cards and isinstance(screen_cards, list):
                for c in screen_cards:
                    if isinstance(c, dict) and c.get("name"):
                        cards.append({
                            "name": c.get("name", "?"),
                            "rarity": c.get("rarity", "?") or "?",
                            "cost": c.get("cost", "?"),
                            "id": c.get("id", "?"),
                        })

            # Also check rewards for potions
            for r in rewards:
                rtype = r.get("reward_type", "")
                if rtype == "POTION" and "potion" in r:
                    potion_name = r["potion"].get("name", "?")
                    potions_seen.append(potion_name)
                    await self._emit(PotionChoiceEvent(
                        type="potion_choice",
                        raw=raw,
                        potion=potion_name,
                        current_slots=self._extract_potion_names(gs),
                        must_discard=self._has_full_potions(gs),
                        floor=self._int(gs.get("floor"), 0),
                    ))

            if cards:
                await self._emit(CardRewardEvent(
                    type="card_reward",
                    raw=raw,
                    cards=cards,
                    can_skip=ss.get("skip_available", True),
                    floor=self._int(gs.get("floor"), 0),
                ))

        elif screen in ("SHOP", "SHOP_SCREEN", "SHOP_ROOM"):
            shop_state = gs.get("screen_state", {})
            await self._emit(ShopEnterEvent(
                type="shop_enter",
                raw=raw,
                cards=shop_state.get("cards", []),
                relics=shop_state.get("relics", []),
                potions=shop_state.get("potions", []),
                purge_cost=self._int(shop_state.get("purge_cost"), 75),
                gold=self._int(gs.get("gold"), 0),
                floor=self._int(gs.get("floor"), 0),
            ))

        elif screen == "EVENT":
            event_state = gs.get("screen_state", {})
            await self._emit(EventChoiceEvent(
                type="event_choice",
                raw=raw,
                event_name=event_state.get("event_name", event_state.get("name", "?")),
                options=event_state.get("options", event_state.get("choices", [])),
                floor=self._int(gs.get("floor"), 0),
            ))

        elif screen == "REST":
            await self._emit(RestSiteEvent(
                type="rest_site",
                raw=raw,
                options=["rest", "upgrade"],
                upgradeable_cards=self._extract_upgradeable_names(gs),
                hp=self._int(gs.get("current_hp"), 0),
                max_hp=self._int(gs.get("max_hp"), 0),
                floor=self._int(gs.get("floor"), 0),
            ))

        elif screen == "BOSS_REWARD":
            rewards = gs.get("screen_state", {}).get("relics", [])
            names = [r.get("name", r.get("id", "?")) for r in rewards]
            await self._emit(RelicChoiceEvent(
                type="relic_choice",
                raw=raw,
                relics=names,
                source="boss",
                can_skip=False,
                floor=self._int(gs.get("floor"), 0),
            ))

        elif screen == "MAP":
            # Emit map open when map is first shown
            await self._emit(MapOpenEvent(
                type="map_open",
                raw=raw,
                act=self._int(gs.get("act"), 0),
                boss_name=str(gs.get("act_boss", "")),
                nodes=gs.get("map", []),
            ))

        elif screen == "GAME_OVER":
            stats = gs.get("screen_state", gs.get("game_over", {}))
            await self._emit(GameOverEvent(
                type="game_over",
                raw=raw,
                victory=bool(stats.get("victory", stats.get("win", False))),
                score=self._int(stats.get("score"), 0),
                floor=self._int(gs.get("floor"), 0),
                act=self._int(gs.get("act"), 0),
                killed_by=str(stats.get("killed_by", stats.get("cause", "")) or ""),
            ))

        # 3. Detect relic choice (choice_list or screen_state.relics)
        choice_list = gs.get("choice_list", [])
        if "relic" in choice_list:
            ss = gs.get("screen_state", {})
            relics = ss.get("relics", [])
            if relics:
                names = [r.get("name", r.get("id", "?")) for r in relics]
                await self._emit(RelicChoiceEvent(
                    type="relic_choice",
                    raw=raw,
                    relics=names,
                    source=ss.get("source", ""),
                    can_skip=ss.get("can_skip", False),
                    floor=self._int(gs.get("floor"), 0),
                ))

        return state

    def _parse_comm_mod_state(self, raw: dict, gs: dict) -> StateChangeEvent:
        """Parse Communication Mod's game_state dict into a StateChangeEvent."""
        # Normalize deck
        raw_deck = gs.get("deck", [])
        normalized_deck = []
        for c in raw_deck:
            normalized_deck.append({
                "name": c.get("name", "?"),
                "id": c.get("id", "?"),
                "uuid": c.get("uuid", ""),
                "cost": c.get("cost", 0),
                "type": (c.get("type") or "?").lower(),
                "rarity": (c.get("rarity") or "?").lower(),
                "upgraded": bool(c.get("upgrades", 0)),
            })

        # Normalize relics to name strings
        raw_relics = gs.get("relics", [])
        relic_names = [r.get("name", r.get("id", "?")) for r in raw_relics]

        # Normalize potions to name strings (empty slots are "Potion Slot")
        raw_potions = gs.get("potions", [])
        potion_names = []
        for p in raw_potions:
            pid = p.get("id", p.get("name", ""))
            if pid == "Potion Slot":
                potion_names.append(None)
            else:
                potion_names.append(p.get("name", pid))

        # Extract combat state for diff-based card play detection
        cs = gs.get("combat_state", {})
        hand_cards = cs.get("hand", [])
        hand_uuids = self._extract_uuids(hand_cards)
        discard_uuids = self._extract_uuids(cs.get("discard_pile", []))
        exhaust_uuids = self._extract_uuids(cs.get("exhaust_pile", []))
        combat_turn = self._int(cs.get("turn"), 0)
        player = cs.get("player", {})
        combat_energy = self._int(player.get("energy"), 0)
        combat_block = self._int(player.get("block"), 0)

        # Extract enemy info
        enemies = []
        for m in cs.get("monsters", []):
            if not m.get("is_gone", False):
                enemies.append({
                    "name": m.get("name", "?"),
                    "hp": self._int(m.get("current_hp"), 0),
                    "max_hp": self._int(m.get("max_hp"), 0),
                    "block": self._int(m.get("block"), 0),
                    "intent": m.get("intent", "?"),
                    "damage": self._int(m.get("move_adjusted_damage"), 0),
                })

        return StateChangeEvent(
            type="state_change",
            raw=raw,
            hp=self._int(gs.get("current_hp"), 0),
            max_hp=self._int(gs.get("max_hp"), 0),
            gold=self._int(gs.get("gold"), 0),
            floor=self._int(gs.get("floor"), 0),
            act=self._int(gs.get("act"), 1),
            ascension=self._int(gs.get("ascension_level"), 0),
            character=str(gs.get("class") or ""),
            deck=normalized_deck,
            relics=relic_names,
            potions=potion_names,
            act_boss=str(gs.get("act_boss") or ""),
            in_combat=((gs.get("screen_type") or "").upper() in ("COMBAT", "NONE")
                        and (gs.get("room_phase") or "") == "COMBAT"),
            screen_type=str(gs.get("screen_type") or gs.get("screen_name") or ""),
            combat_hand_uuids=hand_uuids,
            combat_discard_uuids=discard_uuids,
            combat_exhaust_uuids=exhaust_uuids,
            combat_turn=combat_turn,
            combat_energy=combat_energy,
            combat_block=combat_block,
            combat_hand_cards=hand_cards,
            combat_enemies=enemies,
        )

    @staticmethod
    def _extract_uuids(cards: list) -> list:
        return [c.get("uuid", "") for c in cards if c.get("uuid")]

    @staticmethod
    def _extract_card_detail(reward: dict, gs: dict) -> dict:
        """Extract card info from a reward entry, trying all possible locations."""
        # Try various nesting paths:
        # 1. reward.card
        card = reward.get("card", {})
        if isinstance(card, dict) and card.get("name"):
            return {"name": card.get("name", "?"), "rarity": card.get("rarity", "?") or "?",
                    "cost": card.get("cost", "?"), "id": card.get("id", "?")}
        # 2. reward.cards (might be a list)
        cards = reward.get("cards", [])
        if isinstance(cards, list) and cards:
            card = cards[0] if isinstance(cards[0], dict) else {}
            if card.get("name"):
                return {"name": card.get("name", "?"), "rarity": card.get("rarity", "?") or "?",
                        "cost": card.get("cost", "?"), "id": card.get("id", "?")}
        # 3. reward itself might be a dict with name
        if isinstance(reward, dict):
            name = reward.get("name", "")
            if name:
                return {"name": name, "rarity": reward.get("rarity", "?") or "?",
                        "cost": reward.get("cost", "?"), "id": reward.get("id", "?")}
        # 4. Screen state might have 'cards' or 'reward_cards'
        ss = gs.get("screen_state", {})
        ss_cards = ss.get("cards", ss.get("reward_cards", []))
        if isinstance(ss_cards, list) and ss_cards:
            card = ss_cards[0]
            if isinstance(card, dict) and card.get("name"):
                return {"name": card.get("name", "?"), "rarity": card.get("rarity", "?") or "?",
                        "cost": card.get("cost", "?"), "id": card.get("id", "?")}
        # 5. reward might just be a string
        if isinstance(reward, str) and reward:
            return {"name": reward, "rarity": "?", "cost": "?"}
        # 6. Debug: log the reward structure if we can't find card name
        import json as _json
        logger.info(f"Card reward debug — reward keys: {list(reward.keys())[:10]},"
                     f" full reward: {_json.dumps(reward, ensure_ascii=False)[:300]}")
        logger.info(f"Screen_state keys: {list(gs.get('screen_state', {}).keys())[:10]}")
        # Fallback
        return {"name": "?", "rarity": "?", "cost": "?"}

    def _extract_potion_names(self, gs: dict) -> list:
        raw = gs.get("potions", [])
        result = []
        for p in raw:
            pid = p.get("id", "")
            if pid == "Potion Slot":
                result.append(None)
            else:
                result.append(p.get("name", pid))
        return result

    def _extract_upgradeable_names(self, gs: dict) -> list:
        deck = gs.get("deck", [])
        return [c.get("name", "?") for c in deck if not c.get("upgrades", 0)]

    def _has_full_potions(self, gs: dict) -> bool:
        potions = gs.get("potions", [])
        return all(p.get("id", "") != "Potion Slot" for p in potions)

    async def _emit(self, event: Optional[GameEvent]) -> Optional[GameEvent]:
        if event is None:
            return None
        for handler in self._handlers:
            try:
                await handler(event)
            except Exception:
                logger.exception(f"Handler error for {event.type}")
        return event

    # ------------------------------------------------------------------
    #  Individual parsers: extract fields from whatever structure arrives
    # ------------------------------------------------------------------

    def _get(self, data: dict, *keys) -> object:
        for k in keys:
            v = data.get(k)
            if v is not None and v != {}:
                return v
        return None

    def _parse_state_change(self, data: dict) -> Optional[StateChangeEvent]:
        if not data:
            return None
        player = self._extract_player(data)
        return StateChangeEvent(
            type="state_change",
            raw=data,
            hp=self._int(self._get(data, "hp", "current_hp", "health"), 0),
            max_hp=self._int(self._get(data, "max_hp", "max_health"), 0),
            gold=self._int(self._get(data, "gold"), 0),
            floor=self._int(self._get(data, "floor", "current_floor"), 0),
            act=self._int(self._get(data, "act", "act_num"), 1),
            ascension=self._int(self._get(data, "ascension", "ascension_level"), 0),
            character=str(self._get(data, "character", "class", "char") or ""),
            deck=self._list(self._get(data, "deck", "master_deck", "cards"), []),
            relics=self._list(self._get(data, "relics", "relic_names"), []),
            potions=self._list(self._get(data, "potions"), []),
            act_boss=str(self._get(data, "act_boss", "boss") or ""),
            in_combat=bool(self._get(data, "in_combat", "is_combat", False)),
            screen_type=str(self._get(data, "screen", "screen_type", "screen_name") or ""),
        )

    def _extract_player(self, data: dict) -> dict:
        return data.get("player", data.get("game_state", data))

    def _parse_card_reward(self, data: dict) -> Optional[CardRewardEvent]:
        cards = self._list(self._get(data, "cards", "rewards", "options"), [])
        return CardRewardEvent(
            type="card_reward",
            raw=data,
            cards=cards,
            can_skip=bool(self._get(data, "can_skip", "skip", True)),
            floor=self._int(self._get(data, "floor"), 0),
        )

    def _parse_relic_choice(self, data: dict) -> Optional[RelicChoiceEvent]:
        relics = self._list(self._get(data, "relics", "choices", "options"), [])
        if not relics:
            single = self._get(data, "relic", "relic_name")
            if single:
                relics = [single]
        return RelicChoiceEvent(
            type="relic_choice",
            raw=data,
            relics=relics if isinstance(relics, list) else [str(relics)],
            source=str(self._get(data, "source", "relic_source") or ""),
            can_skip=bool(self._get(data, "can_skip", "skip", False)),
            floor=self._int(self._get(data, "floor"), 0),
        )

    def _parse_potion_choice(self, data: dict) -> Optional[PotionChoiceEvent]:
        return PotionChoiceEvent(
            type="potion_choice",
            raw=data,
            potion=str(self._get(data, "potion", "potion_name", "name") or ""),
            current_slots=self._list(self._get(data, "slots", "potion_slots", "current_potions"), []),
            must_discard=bool(self._get(data, "must_discard", "discard", False)),
            floor=self._int(self._get(data, "floor"), 0),
        )

    def _parse_map(self, data: dict) -> Optional[MapOpenEvent]:
        return MapOpenEvent(
            type="map_open",
            raw=data,
            act=self._int(self._get(data, "act", "act_num"), 0),
            boss_name=str(self._get(data, "boss", "boss_name") or ""),
            nodes=self._list(self._get(data, "nodes", "map_nodes", "rooms"), []),
        )

    def _parse_shop(self, data: dict) -> Optional[ShopEnterEvent]:
        return ShopEnterEvent(
            type="shop_enter",
            raw=data,
            cards=self._list(self._get(data, "cards"), []),
            relics=self._list(self._get(data, "relics"), []),
            potions=self._list(self._get(data, "potions"), []),
            purge_cost=self._int(self._get(data, "purge_cost", "remove_cost"), 75),
            gold=self._int(self._get(data, "gold", "player_gold"), 0),
            floor=self._int(self._get(data, "floor"), 0),
        )

    def _parse_event_choice(self, data: dict) -> Optional[EventChoiceEvent]:
        return EventChoiceEvent(
            type="event_choice",
            raw=data,
            event_name=str(self._get(data, "event_name", "name", "event") or ""),
            options=self._list(self._get(data, "options", "choices"), []),
            floor=self._int(self._get(data, "floor"), 0),
        )

    def _parse_combat_start(self, data: dict) -> Optional[CombatStartEvent]:
        enemies = self._list(self._get(data, "enemies", "monsters"), [])
        return CombatStartEvent(
            type="combat_start",
            raw=data,
            enemies=enemies,
            is_elite=bool(self._get(data, "is_elite", "elite", False)),
            is_boss=bool(self._get(data, "is_boss", "boss", False)),
            floor=self._int(self._get(data, "floor"), 0),
            hp=self._int(self._get(data, "hp", "current_hp"), 0),
        )

    def _parse_combat_end(self, data: dict) -> Optional[CombatEndEvent]:
        return CombatEndEvent(
            type="combat_end",
            raw=data,
            victory=not bool(self._get(data, "defeated", "died", False)),
            damage_taken=self._int(self._get(data, "damage_taken", "damage"), 0),
            floor=self._int(self._get(data, "floor"), 0),
            reward_cards=self._list(self._get(data, "reward_cards", "rewards"), []),
            reward_gold=self._int(self._get(data, "reward_gold", "gold_reward"), 0),
            reward_relic=self._get(data, "reward_relic", "relic_reward"),
        )

    def _parse_card_played(self, data: dict) -> Optional[CardPlayedEvent]:
        return CardPlayedEvent(
            type="card_played",
            raw=data,
            card_name=str(self._get(data, "card", "card_name", "name") or ""),
            card_cost=self._int(self._get(data, "cost", "card_cost"), 0),
            turn=self._int(self._get(data, "turn", "turn_num"), 0),
        )

    def _parse_rest(self, data: dict) -> Optional[RestSiteEvent]:
        return RestSiteEvent(
            type="rest_site",
            raw=data,
            options=self._list(self._get(data, "options", "choices"), ["rest", "upgrade"]),
            upgradeable_cards=self._list(self._get(data, "upgradeable_cards", "cards"), []),
            hp=self._int(self._get(data, "hp", "current_hp"), 0),
            max_hp=self._int(self._get(data, "max_hp"), 0),
            floor=self._int(self._get(data, "floor"), 0),
        )

    def _parse_game_over(self, data: dict) -> Optional[GameOverEvent]:
        return GameOverEvent(
            type="game_over",
            raw=data,
            victory=bool(self._get(data, "victory", "win", "won", False)),
            score=self._int(self._get(data, "score"), 0),
            floor=self._int(self._get(data, "floor"), 0),
            act=self._int(self._get(data, "act"), 0),
            killed_by=str(self._get(data, "killed_by", "cause") or ""),
        )

    # ------------------------------------------------------------------
    #  Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _int(val, default=0) -> int:
        if val is None:
            return default
        try:
            return int(val)
        except (ValueError, TypeError):
            return default

    @staticmethod
    def _list(val, default=None) -> list:
        if default is None:
            default = []
        if isinstance(val, list):
            return val
        if val is None:
            return default
        return [val]
