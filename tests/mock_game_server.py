"""Mock Communication Mod server that sends realistic game events for testing.

Usage:
    python tests/mock_game_server.py              # default ws://localhost:6875
    python tests/mock_game_server.py --port 9999
"""

import asyncio
import json
import argparse
import signal

import websockets

# ── Simulated game data ──────────────────────────────────────────────

IRONCLAD_STARTER_DECK = [
    {"name": "Strike", "id": "Strike_R", "cost": 1, "type": "attack", "rarity": "basic", "upgraded": False},
    {"name": "Strike", "id": "Strike_R", "cost": 1, "type": "attack", "rarity": "basic", "upgraded": False},
    {"name": "Strike", "id": "Strike_R", "cost": 1, "type": "attack", "rarity": "basic", "upgraded": False},
    {"name": "Strike", "id": "Strike_R", "cost": 1, "type": "attack", "rarity": "basic", "upgraded": False},
    {"name": "Strike", "id": "Strike_R", "cost": 1, "type": "attack", "rarity": "basic", "upgraded": False},
    {"name": "Defend", "id": "Defend_R", "cost": 1, "type": "skill", "rarity": "basic", "upgraded": False},
    {"name": "Defend", "id": "Defend_R", "cost": 1, "type": "skill", "rarity": "basic", "upgraded": False},
    {"name": "Defend", "id": "Defend_R", "cost": 1, "type": "skill", "rarity": "basic", "upgraded": False},
    {"name": "Defend", "id": "Defend_R", "cost": 1, "type": "skill", "rarity": "basic", "upgraded": False},
    {"name": "Bash", "id": "Bash", "cost": 2, "type": "attack", "rarity": "basic", "upgraded": False},
]

EVENT_SEQUENCE = [
    # phase, delay(ms), event dict
    ("connect", 500, None),
    ("state", 500, {"type": "state_change", "character": "IRONCLAD", "ascension": 10,
     "hp": 80, "max_hp": 80, "gold": 99, "floor": 0, "act": 1,
     "deck": IRONCLAD_STARTER_DECK,
     "relics": ["Burning Blood"], "potions": [None, None, None],
     "act_boss": "Hexaghost", "screen": "Neow"}),
    ("state", 1500, {"type": "state_change", "character": "IRONCLAD", "ascension": 10,
     "hp": 80, "max_hp": 80, "gold": 99, "floor": 1, "act": 1,
     "deck": IRONCLAD_STARTER_DECK,
     "relics": ["Burning Blood"], "potions": [None, None, None],
     "act_boss": "Hexaghost", "screen": "map"}),
    ("combat_start", 2000, {"type": "combat_start", "floor": 1, "enemies": ["Cultist"],
     "is_elite": False, "is_boss": False, "hp": 80}),
    ("combat_end", 3000, {"type": "combat_end", "floor": 1, "victory": True,
     "damage_taken": 4, "reward_gold": 15, "reward_relic": None,
     "reward_cards": []}),
    ("card_reward", 500, {"type": "card_reward", "floor": 1, "can_skip": True,
     "cards": [
         {"name": "Anger", "cost": 0, "rarity": "common", "type": "attack"},
         {"name": "Shrug It Off", "cost": 1, "rarity": "common", "type": "skill"},
         {"name": "Cleave", "cost": 1, "rarity": "common", "type": "attack"},
     ]}),
    ("state", 1000, {"type": "state_change", "hp": 76, "max_hp": 80, "gold": 114, "floor": 2, "act": 1,
     "screen": "map"}),
    ("combat_start", 1500, {"type": "combat_start", "floor": 3, "enemies": ["Jaw Worm"],
     "is_elite": False, "is_boss": False, "hp": 76}),
    ("combat_end", 2500, {"type": "combat_end", "floor": 3, "victory": True,
     "damage_taken": 7, "reward_gold": 18, "reward_relic": None,
     "reward_cards": []}),
    ("card_reward", 500, {"type": "card_reward", "floor": 3, "can_skip": True,
     "cards": [
         {"name": "Whirlwind", "cost": "X", "rarity": "uncommon", "type": "attack"},
         {"name": "Twin Strike", "cost": 1, "rarity": "common", "type": "attack"},
         {"name": "Warcry", "cost": 1, "rarity": "common", "type": "skill"},
     ]}),
    ("state", 1000, {"type": "state_change", "hp": 69, "max_hp": 80, "gold": 132, "floor": 4, "act": 1,
     "screen": "map"}),
    ("shop", 1500, {"type": "shop_enter", "floor": 4, "gold": 132,
     "cards": [{"name": "Headbutt", "cost": 1, "rarity": "common", "price": 52}],
     "relics": [{"name": "Anchor", "price": 180}],
     "potions": [{"name": "Fire Potion", "price": 50}],
     "purge_cost": 75}),
    ("state", 1000, {"type": "state_change", "hp": 69, "max_hp": 80, "gold": 132, "floor": 5, "act": 1,
     "screen": "map"}),
    ("rest", 1500, {"type": "rest_site", "floor": 5, "hp": 69, "max_hp": 80,
     "options": ["rest", "upgrade"],
     "upgradeable_cards": ["Bash", "Whirlwind", "Shrug It Off"]}),
    ("state", 1000, {"type": "state_change", "hp": 80, "max_hp": 80, "gold": 132, "floor": 6, "act": 1,
     "screen": "map"}),
    ("event", 2000, {"type": "event_choice", "floor": 6,
     "event_name": "Big Fish",
     "options": [
         {"text": "Banana - Heal HP equal to 1/3 of Max HP"},
         {"text": "Donut - Gain 5 Max HP"},
         {"text": "Box - Obtain a Relic. Become Cursed - Regret"},
     ]}),
    ("state", 1000, {"type": "state_change", "hp": 80, "max_hp": 85, "gold": 132, "floor": 7, "act": 1,
     "screen": "map"}),
    ("combat_start", 1500, {"type": "combat_start", "floor": 8, "enemies": ["Gremlin Nob"],
     "is_elite": True, "is_boss": False, "hp": 80}),
    ("combat_end", 3000, {"type": "combat_end", "floor": 8, "victory": True,
     "damage_taken": 22, "reward_gold": 30, "reward_relic": None,
     "reward_cards": []}),
    ("relic_choice", 500, {"type": "relic_choice", "floor": 8, "source": "elite",
     "relics": ["Dead Branch", "Toxic Egg", "Mummified Hand"],
     "can_skip": False}),
    ("state", 1000, {"type": "state_change", "hp": 58, "max_hp": 85, "gold": 162, "floor": 9, "act": 1,
     "screen": "map"}),
    ("state", 1500, {"type": "state_change", "hp": 58, "max_hp": 85, "gold": 162, "floor": 14, "act": 1,
     "screen": "map", "act_boss": "Hexaghost"}),
    ("potion_choice", 1000, {"type": "potion_choice",
     "potion": "Ghost in a Jar",
     "current_slots": ["Fire Potion", "Strength Potion", "Ghost in a Jar"],
     "must_discard": True, "floor": 14}),
    ("combat_start", 2000, {"type": "combat_start", "floor": 16, "enemies": ["Hexaghost"],
     "is_elite": False, "is_boss": True, "hp": 58}),
    ("combat_end", 4000, {"type": "combat_end", "floor": 16, "victory": True,
     "damage_taken": 13, "reward_gold": 50,
     "reward_relic": ["Runic Pyramid", "Snecko Eye", "Coffee Dripper"],
     "reward_cards": []}),
    ("relic_choice", 500, {"type": "relic_choice", "floor": 16, "source": "boss",
     "relics": ["Runic Pyramid", "Snecko Eye", "Coffee Dripper"],
     "can_skip": False}),
    ("state", 1000, {"type": "state_change", "hp": 45, "max_hp": 85, "gold": 212, "floor": 17, "act": 2,
     "screen": "map", "act_boss": "The Champ"}),
    ("map_open", 1500, {"type": "map_open", "act": 2, "boss_name": "The Champ"}),
    ("state", 3000, {"type": "state_change", "hp": 45, "max_hp": 85, "gold": 212, "floor": 33, "act": 2,
     "screen": "map", "act_boss": "The Champ"}),
    ("game_over", 2000, {"type": "game_over", "victory": False, "score": 423,
     "floor": 38, "act": 3, "killed_by": "Time Eater"}),
]


class MockGameServer:
    def __init__(self, port: int = 6875):
        self.port = port
        self.clients = set()

    async def handler(self, ws):
        print(f"[MockGame] Client connected")
        self.clients.add(ws)
        try:
            for phase, delay, event_dict in EVENT_SEQUENCE:
                if event_dict is None:
                    continue
                await asyncio.sleep(delay / 1000.0)
                msg = json.dumps(event_dict, ensure_ascii=False)
                print(f"[MockGame] SEND ({phase}): {_summarize(event_dict)}")
                await ws.send(msg)

            # Sequence complete — send done signal
            print("[MockGame] Event sequence complete.")
            await asyncio.sleep(1)
            await ws.send(json.dumps({"type": "__done__"}))
        except websockets.exceptions.ConnectionClosed:
            print(f"[MockGame] Client disconnected")
        finally:
            self.clients.discard(ws)
            print(f"[MockGame] Connection closed")

    async def start(self):
        print(f"[MockGame] Starting on ws://localhost:{self.port}")
        stop_event = asyncio.Event()

        async with websockets.serve(self.handler, "localhost", self.port):
            print(f"[MockGame] Waiting for agent to connect...")
            try:
                await stop_event.wait()  # wait forever until cancelled
            except asyncio.CancelledError:
                pass
            print("[MockGame] Server shutting down.")


def _summarize(event: dict) -> str:
    t = event.get("type", "?")
    if t == "state_change":
        return f"state_change(HP={event.get('hp')}, Floor={event.get('floor')}, Gold={event.get('gold')})"
    if t == "combat_start":
        enemies = event.get("enemies", [])
        tags = []
        if event.get("is_boss"): tags.append("BOSS")
        if event.get("is_elite"): tags.append("ELITE")
        return f"combat_start({', '.join(enemies)} {' '.join(tags)})"
    if t == "combat_end":
        return f"combat_end(victory={event.get('victory')}, dmg={event.get('damage_taken')})"
    if t == "card_reward":
        names = [c.get("name", "?") for c in event.get("cards", [])]
        return f"card_reward({', '.join(names)})"
    if t == "relic_choice":
        return f"relic_choice({', '.join(event.get('relics', []))})"
    if t == "potion_choice":
        return f"potion_choice({event.get('potion')}, discard={event.get('must_discard')})"
    if t == "map_open":
        return f"map_open(Act{event.get('act')} Boss={event.get('boss_name')})"
    if t == "shop_enter":
        return f"shop_enter(Gold={event.get('gold')})"
    if t == "event_choice":
        return f"event_choice({event.get('event_name')})"
    if t == "rest_site":
        return f"rest_site(HP={event.get('hp')}/{event.get('max_hp')})"
    if t == "game_over":
        return f"game_over({event.get('victory')}, killed_by={event.get('killed_by')})"
    return t


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mock Communication Mod Server")
    parser.add_argument("--port", type=int, default=6875, help="WebSocket port")
    args = parser.parse_args()
    asyncio.run(MockGameServer(args.port).start())
