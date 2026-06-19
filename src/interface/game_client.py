"""WebSocket client for connecting to Slay the Spire Communication Mod."""

import asyncio
import json
import logging
from typing import Optional, Callable, Awaitable

import websockets
from websockets.exceptions import WebSocketException

logger = logging.getLogger(__name__)


class GameClient:
    """Connects to Communication Mod WebSocket and relays events to handler callbacks."""

    DEFAULT_URI = "ws://localhost:6875"

    def __init__(self, uri: Optional[str] = None):
        self.uri = uri or self.DEFAULT_URI
        self.ws = None
        self._running = False
        self._handlers: list[Callable[[dict], Awaitable[None]]] = []
        self._raw_handlers: list[Callable[[str], Awaitable[None]]] = []
        self._reconnect_delay = 2.0
        self._max_reconnect_delay = 30.0

    def on_event(self, handler: Callable[[dict], Awaitable[None]]):
        """Register an async handler for parsed JSON events."""
        self._handlers.append(handler)

    def on_raw(self, handler: Callable[[str], Awaitable[None]]):
        """Register an async handler for raw JSON strings (for debugging)."""
        self._raw_handlers.append(handler)

    async def connect(self):
        """Connect to the game's WebSocket, with auto-reconnect."""
        self._running = True
        while self._running:
            try:
                logger.info(f"Connecting to {self.uri} ...")
                async with websockets.connect(self.uri, ping_interval=10) as ws:
                    self.ws = ws
                    self._reconnect_delay = 2.0
                    logger.info("Connected to Slay the Spire!")
                    await self._listen(ws)
            except (ConnectionRefusedError, OSError, WebSocketException) as e:
                if not self._running:
                    break
                logger.warning(
                    f"Connection failed ({e}), retrying in {self._reconnect_delay}s..."
                )
                await asyncio.sleep(self._reconnect_delay)
                self._reconnect_delay = min(
                    self._reconnect_delay * 1.5, self._max_reconnect_delay
                )
            except asyncio.CancelledError:
                break
        logger.info("GameClient stopped.")

    async def _listen(self, ws):
        """Main listen loop for a single WebSocket connection."""
        async for message in ws:
            # Feed raw handlers
            for handler in self._raw_handlers:
                try:
                    await handler(message)
                except Exception:
                    logger.exception("Raw handler error")

            # Parse JSON and feed event handlers
            try:
                event = json.loads(message)
            except json.JSONDecodeError:
                logger.debug(f"Non-JSON message: {message[:200]}")
                continue

            for handler in self._handlers:
                try:
                    await handler(event)
                except Exception:
                    logger.exception(f"Event handler error for {event.get('type', '?')}")

    async def stop(self):
        """Stop the client and close connection."""
        self._running = False
        if self.ws:
            await self.ws.close()

    async def send(self, data: dict):
        """Send a command back to the game."""
        if self.ws:
            await self.ws.send(json.dumps(data))
