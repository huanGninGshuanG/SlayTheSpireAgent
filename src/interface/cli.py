"""CLI entry point for real-time game interaction capture (Phase 1).

Usage:
    python -m src.interface.cli                  # default ws://localhost:6875
    python -m src.interface.cli --uri ws://1.2.3.4:6875
    python -m src.interface.cli --debug          # show raw JSON
    python -m src.interface.cli --quiet          # only show decision events
    python -m src.interface.cli --no-color       # plain text output
"""

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
from datetime import datetime

from .game_client import GameClient
from .toolbox_client import ToolboxClient
from .tcp_client import TcpClient
from .event_parser import EventParser
from .state_tracker import StateTracker
from .decision_trigger import DecisionTrigger
from ..models.events import (
    GameEvent, StateChangeEvent, CardPickedEvent, CardRewardEvent,
    RelicChoiceEvent, PotionChoiceEvent, MapOpenEvent, ShopEnterEvent,
    EventChoiceEvent, CombatStartEvent, CombatEndEvent, CardPlayedEvent,
    RestSiteEvent, GameOverEvent,
)
from .state_tracker import DiffEvent


# ANSI colors
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
CYAN = "\033[96m"
MAGENTA = "\033[95m"
BOLD = "\033[1m"
RESET = "\033[0m"


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _color(tag: str, text: str) -> str:
    return f"{tag}{text}{RESET}"


class CLIDisplay:
    """Prints parsed events and game state to the terminal."""

    def __init__(self, show_raw: bool = False, quiet: bool = False, color: bool = True):
        self.show_raw = show_raw
        self.quiet = quiet
        self.color = color
        self._event_count = 0
        self._last_state_time = datetime.now()

    def _c(self, tag: str, text: str) -> str:
        if not self.color:
            return text
        return _color(tag, text)

    async def on_raw(self, raw_msg: str):
        if not self.show_raw:
            return
        try:
            obj = json.loads(raw_msg)
            pretty = json.dumps(obj, indent=2, ensure_ascii=False)
            print(f"\n{self._c(CYAN, f'[{_ts()}] RAW:')}")
            print(pretty)
        except json.JSONDecodeError:
            print(f"\n{self._c(CYAN, f'[{_ts()}] RAW TEXT:')} {raw_msg[:500]}")

    async def on_event(self, event: GameEvent):
        self._event_count += 1
        etype = type(event).__name__

        # Handle different event types
        if isinstance(event, StateChangeEvent):
            if not self.quiet:
                now = datetime.now()
                if (now - self._last_state_time).total_seconds() >= 2.0:
                    self._last_state_time = now
                    print(
                        f"\r{self._c(GREEN, f'[{_ts()}]')} "
                        f"Floor {event.floor} | HP {event.hp}/{event.max_hp} | "
                        f"Gold {event.gold} | Deck {len(event.deck)} cards | "
                        f"Relics {len(event.relics)} | {event.screen_type or 'exploring'}",
                        end="",
                        flush=True,
                    )

        elif isinstance(event, CombatStartEvent):
            is_boss = " [BOSS]" if event.is_boss else (" [ELITE]" if event.is_elite else "")
            print(f"\n{self._c(YELLOW, f'[{_ts()}] COMBAT START{is_boss}')} "
                  f"vs {', '.join(event.enemies) if event.enemies else '?'} "
                  f"Floor {event.floor}  HP={event.hp}")

        elif isinstance(event, CombatEndEvent):
            txt = "VICTORY" if event.victory else "DEFEAT"
            color = GREEN if event.victory else RED
            print(f"\n{self._c(color, f'[{_ts()}] COMBAT END: {txt}')} "
                  f"Damage={event.damage_taken} Floor={event.floor} "
                  f"Gold+{event.reward_gold} "
                  f"Cards:{len(event.reward_cards)} "
                  f"Relic:{event.reward_relic or 'none'}")

        elif isinstance(event, CardRewardEvent):
            print(f"\n{self._c(MAGENTA, f'[{_ts()}] CARD REWARD')} (Floor {event.floor}):")
            for i, card in enumerate(event.cards):
                name = card["name"] if isinstance(card, dict) else card
                rarity = card.get("rarity", "?") if isinstance(card, dict) else "?"
                cost = card.get("cost", "?") if isinstance(card, dict) else "?"
                print(f"  [{i+1}] {name} (Cost={cost}, Rarity={rarity})")
            if event.can_skip:
                print(f"  [S] Skip")
            print(f"  [CHOOSE] Enter selection (1-{len(event.cards)} or s): ", end="")

        elif isinstance(event, RelicChoiceEvent):
            print(f"\n{self._c(MAGENTA, f'[{_ts()}] RELIC CHOICE')} (Floor {event.floor}, {event.source}):")
            for i, relic in enumerate(event.relics):
                print(f"  [{i+1}] {relic}")
            if event.can_skip:
                print(f"  [S] Skip")

        elif isinstance(event, PotionChoiceEvent):
            print(f"\n{self._c(MAGENTA, f'[{_ts()}] POTION')}: got {event.potion}")
            print(f"  Current slots: {event.current_slots}")
            if event.must_discard:
                print(f"  [WARN] Must discard a potion!")

        elif isinstance(event, MapOpenEvent):
            print(f"\n{self._c(YELLOW, f'[{_ts()}] MAP OPEN')} "
                  f"Act {event.act} Boss: {event.boss_name} "
                  f"Nodes: {len(event.nodes)}")

        elif isinstance(event, ShopEnterEvent):
            print(f"\n{self._c(YELLOW, f'[{_ts()}] SHOP ENTER')} (Floor {event.floor}) "
                  f"Gold={event.gold} Cards={len(event.cards)} "
                  f"Relics={len(event.relics)} Potions={len(event.potions)}")

        elif isinstance(event, EventChoiceEvent):
            print(f"\n{self._c(YELLOW, f'[{_ts()}] EVENT')}: {event.event_name} (Floor {event.floor})")
            for i, opt in enumerate(event.options):
                if isinstance(opt, dict):
                    print(f"  [{i+1}] {opt.get('text', opt.get('label', str(opt)))}")
                else:
                    print(f"  [{i+1}] {opt}")

        elif isinstance(event, RestSiteEvent):
            print(f"\n{self._c(YELLOW, f'[{_ts()}] REST SITE')} (Floor {event.floor}) "
                  f"HP={event.hp}/{event.max_hp}  Options: {event.options}")

        elif isinstance(event, CardPlayedEvent):
            print(f"\n{self._c(CYAN, f'[{_ts()}] CARD PLAYED')}: {event.card_name} "
                  f"(Cost={event.card_cost}, Turn={event.turn})")

        elif isinstance(event, CardPickedEvent):
            print(f"\n{self._c(MAGENTA + BOLD, f'[{_ts()}] CARD PICKED')}: {event.card_name} "
                  f"(ID={event.card_id}, Rarity={event.card_rarity})")

        elif isinstance(event, DiffEvent):
            await self._show_diff(event)

        elif isinstance(event, GameOverEvent):
            txt = "VICTORY!" if event.victory else "DEFEATED"
            color = GREEN if event.victory else RED
            print(f"\n\n{self._c(color + BOLD, f'=== GAME OVER: {txt} ===')}")
            print(f"  Score: {event.score}  Floor: {event.floor}  Act: {event.act}")
            if event.killed_by:
                print(f"  Killed by: {event.killed_by}")
            print(f"  Total events captured: {self._event_count}")
            print(f"\n{self._c(CYAN, 'Press Ctrl+C to exit or wait for next game...')}")

        elif not self.quiet:
            print(f"\n{self._c(CYAN, f'[{_ts()}] {etype}')}: {_event_summary(event)}")


    async def _show_diff(self, event):
        a = event.action
        d = event.details
        f = event.floor

        if a == "damage_taken":
            print(f"\n{self._c(RED, f'[{_ts()}] DAMAGE')}: -{d['amount']} HP "
                  f"(HP={d['hp']}/{d['max_hp']})")
        elif a == "healed":
            print(f"\n{self._c(GREEN, f'[{_ts()}] HEAL')}: +{d['amount']} HP "
                  f"(HP={d['hp']}, source={d.get('source','?')})")
        elif a == "max_hp_changed":
            delta = d['delta']
            sign = f"+{delta}" if delta > 0 else str(delta)
            print(f"\n{self._c(YELLOW, f'[{_ts()}] MAX HP')}: {sign} → {d['max_hp']}")
        elif a == "gold_gained":
            print(f"\n{self._c(YELLOW, f'[{_ts()}] GOLD')}: +{d['amount']} (total={d['total']})")
        elif a == "gold_spent":
            print(f"\n{self._c(YELLOW, f'[{_ts()}] GOLD SPENT')}: -{d['amount']} (remaining={d['remaining']})")
        elif a == "floor_advanced":
            print(f"\n{self._c(CYAN, f'[{_ts()}] FLOOR')}: {d['from_floor']}→{d['to_floor']} "
                  f"[{d['node_type']}]")
        elif a == "card_added":
            print(f"\n{self._c(MAGENTA, f'[{_ts()}] CARD ADDED')}: {d['name']} "
                  f"(Rarity={d['rarity']}, source={d['source']}) Floor={f}")
        elif a == "card_removed":
            print(f"\n{self._c(RED, f'[{_ts()}] CARD REMOVED')}: {d['count']} card(s) "
                  f"(deck: {d['prev_size']}→{d['new_size']})")
        elif a == "relic_gained":
            print(f"\n{self._c(MAGENTA, f'[{_ts()}] RELIC GAINED')}: {d['name']} "
                  f"(total={d['total']})")
        elif a == "potion_used":
            print(f"\n{self._c(CYAN, f'[{_ts()}] POTION USED')}: {d['name']} (slot={d['slot']})")
        elif a == "potion_gained":
            print(f"\n{self._c(CYAN, f'[{_ts()}] POTION GAINED')}: {d['name']} (slot={d['slot']})")
        elif a == "potion_replaced":
            print(f"\n{self._c(CYAN, f'[{_ts()}] POTION SWAP')}: {d['old']} → {d['new']}")
        elif a == "screen_changed":
            print(f"\n{self._c(CYAN, f'[{_ts()}] SCREEN')}: {d['from']} → {d['to']}")
        elif a == "turn_end":
            print(f"\n{self._c(YELLOW, f'[{_ts()}] TURN END')}: Turn {d['turn']} "
                  f"(hand: {d['hand_size']} cards → discarded)")
        elif a == "cards_drawn":
            print(f"\n{self._c(CYAN, f'[{_ts()}] CARDS DRAWN')}: {d['count']} cards: {', '.join(d['cards'][:5])} "
                  f"(Turn {d['turn']})")
        else:
            print(f"\n{self._c(CYAN, f'[{_ts()}] {a}')}: {d}")

def _event_summary(event: GameEvent) -> str:
    """Compact summary of event fields for debugging."""
    skip = {"type", "timestamp", "raw"}
    parts = []
    for k, v in vars(event).items():
        if k in skip or k.startswith("_"):
            continue
        if isinstance(v, list):
            parts.append(f"{k}={len(v)}items")
        elif isinstance(v, dict):
            parts.append(f"{k}={len(v)}keys")
        elif v:
            parts.append(f"{k}={v}")
    return ", ".join(parts[:6])


def _detect_windows_host() -> str:
    """Detect Windows host IP from WSL2 by reading /etc/resolv.conf."""
    try:
        with open("/etc/resolv.conf") as f:
            for line in f:
                if line.startswith("nameserver"):
                    ip = line.split()[1]
                    return ip
    except FileNotFoundError:
        pass
    return ""


async def main():
    parser = argparse.ArgumentParser(
        description="Slay the Spire Agent - Real-time game capture"
    )
    parser.add_argument("--mode", default="tcp", choices=["ws", "http", "tcp"],
                        help="Connection mode: tcp (CommunicationMod bridge), ws (old), http (Toolbox)")
    parser.add_argument("--uri", default="ws://localhost:6875", help="WebSocket URI")
    parser.add_argument("--host", default="localhost", help="HTTP host (for Toolbox)")
    parser.add_argument("--port", type=int, default=6974, help="HTTP port (for Toolbox, default 6974)")
    parser.add_argument("--windows", action="store_true",
                        help="Auto-detect Windows host IP (for WSL2)")
    parser.add_argument("--debug", action="store_true", help="Show raw JSON messages")
    parser.add_argument("--quiet", action="store_true", help="Only show decision-level events")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI colors")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--ai", action="store_true", help="Enable AI decision recommendations")
    parser.add_argument("--model", default="deepseek-chat", help="Model name")
    parser.add_argument("--api-key", default="", help="API key (or set OPENAI_API_KEY / DEEPSEEK_API_KEY env)")
    parser.add_argument("--base-url", default="https://api.deepseek.com/v1", help="API base URL")
    args = parser.parse_args()

    # Auto-detect Windows host IP for WSL2
    if args.windows:
        win_ip = _detect_windows_host()
        if win_ip:
            args.host = win_ip
            print(f"Detected Windows host: {win_ip}")
        else:
            print("Could not detect Windows host IP, falling back to localhost")

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    display = CLIDisplay(show_raw=args.debug, quiet=args.quiet, color=not args.no_color)

    # Build pipeline: Client -> EventParser -> StateTracker -> Display
    event_parser = EventParser()
    state_tracker = StateTracker()

    if args.mode == "http":
        client = ToolboxClient(host=args.host, port=args.port)
    elif args.mode == "tcp":
        client = TcpClient(host=args.host, port=6875)
    else:
        client = GameClient(uri=args.uri)

    # Wire: raw JSON -> display (debug)
    client.on_raw(display.on_raw)

    # Wire: raw JSON -> parser -> state_tracker + display
    event_parser.on_parsed(display.on_event)
    event_parser.on_parsed(state_tracker.handle)

    # Wire: RunRecorder (Phase 5) — record all events for retrospective
    from ..recorder.run_recorder import RunRecorder
    recorder = RunRecorder()

    # Register parsed events
    async def on_parsed_for_recorder(event):
        if hasattr(recorder, f'on_{event.type}'):
            pass
        from ..models.events import (
            StateChangeEvent as SCE, CombatStartEvent as CSE, CombatEndEvent as CEE,
            CardPlayedEvent as CPE, CardPickedEvent as CPiE, CardRewardEvent as CRE,
            RelicChoiceEvent as RCE, PotionChoiceEvent as PCE, ShopEnterEvent as SEE,
            RestSiteEvent as RSE, EventChoiceEvent as ECE, GameOverEvent as GOE,
        )
        if isinstance(event, SCE):
            await recorder.on_state_change(event)
        elif isinstance(event, CSE):
            await recorder.on_combat_start(event)
        elif isinstance(event, CEE):
            await recorder.on_combat_end(event)
        elif isinstance(event, CRE):
            await recorder.on_card_reward(event)
        elif isinstance(event, RCE):
            await recorder.on_relic_choice(event)
        elif isinstance(event, PCE):
            await recorder.on_potion_decision(event)
        elif isinstance(event, SEE):
            await recorder.on_shop(event)
        elif isinstance(event, RSE):
            await recorder.on_rest(event)
        elif isinstance(event, ECE):
            await recorder.on_event_choice(event)
        elif isinstance(event, GOE):
            await recorder.on_game_over(event)
            # Phase 6: trigger retrospective
            asyncio.ensure_future(_run_retrospect(recorder, args))

    async def _run_retrospect(rec: RunRecorder, a):
        data = rec.to_dict()
        path = rec.export()
        print(f"\n{_color(GREEN, '[RECORDER]')} Run data saved to {path}")
        if hasattr(a, 'ai') and a.ai:
            from ..retrospect.analyzer import RetrospectAnalyzer
            analyzer = RetrospectAnalyzer(
                model_name=a.model if hasattr(a, 'model') else "deepseek-chat",
                base_url=a.base_url if hasattr(a, 'base_url') else None,
            )
            try:
                report = await analyzer.analyze(data)
                rpath = analyzer.export_report(report)
                print(f"{_color(GREEN, '[RETROSPECT]')} Report saved to {rpath}")
            except Exception as e:
                print(f"{_color(RED, '[RETROSPECT]')} Analysis failed: {e}")
                analyzer = RetrospectAnalyzer()
                report = analyzer._data_only_report(data)
                rpath = analyzer.export_report(report)
                print(f"{_color(GREEN, '[RETROSPECT]')} Data-only report saved to {rpath}")

    event_parser.on_parsed(on_parsed_for_recorder)

    # Register diff events for recorder (card plays, card picks)
    from ..models.events import CardPlayedEvent as CPE2
    async def on_diff_for_recorder(event):
        if isinstance(event, CPE2):
            await recorder.on_card_played(event)

    state_tracker.on_diff_event(on_diff_for_recorder)

    # Wire: diff-detected events -> display
    state_tracker.on_diff_event(display.on_event)

    # Wire: AI decision trigger (only if --ai flag)
    if args.ai:
        api_key = args.api_key or os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
        if not api_key:
            print(f"\n{_color(RED, '[ERROR]')} --ai requires an API key.\n"
                  f"  Set DEEPSEEK_API_KEY env variable or use --api-key\n")
            sys.exit(1)
        trigger = DecisionTrigger(
            model_name=args.model,
            api_key=api_key,
            base_url=args.base_url,
        )
        trigger.set_state_tracker(state_tracker)
        trigger.set_display(lambda msg: print(msg))
        event_parser.on_parsed(trigger.on_event)
        state_tracker.on_diff_event(trigger.on_diff)  # combat play trigger
        print(f"AI mode enabled (model: {args.model}, base_url: {args.base_url})")

    # Wire: state changes -> display (minimal status line)
    async def on_state_changed(state):
        pass

    state_tracker.on_state_changed(on_state_changed)

    # Wire: client receives JSON -> parser
    async def on_raw_json(raw: str):
        try:
            obj = json.loads(raw)
            await event_parser.parse(obj)
        except json.JSONDecodeError:
            pass

    client.on_raw(on_raw_json)

    print(f"{_color(BOLD, 'Slay the Spire Agent v0.1')}")
    if args.mode == "http":
        print(f"Connecting via HTTP to {args.host}:{args.port} ...")
    elif args.mode == "tcp":
        print(f"Connecting via TCP to bridge at {args.host}:6875 ...")
    else:
        print(f"Connecting via WebSocket to {args.uri} ...")
    print(f"Make sure Communication Mod + bridge are running.")
    print(f"Waiting for game events...\n")

    # Handle graceful shutdown
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _shutdown():
        print(f"\n{_color(YELLOW, 'Shutting down...')}")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _shutdown)
        except NotImplementedError:
            pass  # Windows

    # Start client listener in background
    client_task = asyncio.create_task(client.connect())

    # Wait for shutdown signal
    await stop_event.wait()

    await client.stop()
    client_task.cancel()
    try:
        await client_task
    except asyncio.CancelledError:
        pass

    print(f"{_color(GREEN, 'Goodbye!')}")


if __name__ == "__main__":
    asyncio.run(main())
