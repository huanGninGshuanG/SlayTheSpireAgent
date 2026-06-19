"""End-to-end connectivity test with mock game server.

Starts a mock Communication Mod server and the agent side-by-side.
Tests the full pipeline: connect -> receive events -> parse -> track state -> display.

Usage:
    python tests/test_connectivity.py
    python tests/test_connectivity.py --port 6876
"""

import asyncio
import signal
import sys
import os
import argparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.interface.game_client import GameClient
from src.interface.event_parser import EventParser
from src.interface.state_tracker import StateTracker
from src.interface.cli import CLIDisplay
from tests.mock_game_server import MockGameServer


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=6875)
    args = parser.parse_args()

    uri = f"ws://localhost:{args.port}"

    # 1. Start mock game server in background
    mock_server = MockGameServer(port=args.port)
    server_task = asyncio.create_task(mock_server.start())

    # Give server time to start
    await asyncio.sleep(0.5)

    # 2. Build agent pipeline
    display = CLIDisplay(show_raw=False, quiet=False, color=True)
    event_parser = EventParser()
    state_tracker = StateTracker()
    client = GameClient(uri=uri)

    # Wire: raw JSON -> parser -> state_tracker + display
    event_parser.on_parsed(display.on_event)
    event_parser.on_parsed(state_tracker.handle)

    async def on_raw(raw: str):
        import json
        try:
            obj = json.loads(raw)
            await event_parser.parse(obj)
        except json.JSONDecodeError:
            pass

    client.on_raw(on_raw)

    # 3. Start client
    print("\n" + "=" * 60)
    print("  Slay the Spire Agent — Connectivity Test")
    print(f"  Mock game server: {uri}")
    print("  Agent connecting...")
    print("=" * 60 + "\n")

    client_task = asyncio.create_task(client.connect())

    # 4. Display final state when game_over is received
    done = asyncio.Event()

    async def on_done_check(event):
        from src.models.events import GameOverEvent
        if isinstance(event, GameOverEvent):
            done.set()

    event_parser.on_parsed(on_done_check)

    # Also check for __done__ raw signal from mock server
    async def on_raw_check(raw: str):
        import json
        try:
            obj = json.loads(raw)
            if obj.get("type") == "__done__":
                done.set()
        except json.JSONDecodeError:
            pass

    client.on_raw(on_raw_check)

    # Wait for game_over + __done__ or timeout (45s)
    try:
        await asyncio.wait_for(done.wait(), timeout=45)
        await asyncio.sleep(2)
    except asyncio.TimeoutError:
        print("\n  [TIMEOUT] No game_over event received within 45s")

    # 5. Shutdown
    await client.stop()
    client_task.cancel()
    server_task.cancel()

    try:
        await client_task
    except asyncio.CancelledError:
        pass
    try:
        await server_task
    except asyncio.CancelledError:
        pass

    print("\n" + "=" * 60)
    print("  Connectivity test complete!")
    print("  Check above for all event types displayed correctly.")
    print("=" * 60)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nTest interrupted.")
