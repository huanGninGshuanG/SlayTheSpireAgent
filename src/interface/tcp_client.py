"""Raw TCP client for connecting to the Communication Mod bridge server.

The bridge sends line-delimited JSON over raw TCP (not WebSocket).
"""

import asyncio
import json
import logging
from typing import Optional, Callable, Awaitable

logger = logging.getLogger(__name__)


class TcpClient:
    """Connects to the spire_bridge.py TCP server for line-delimited JSON."""

    DEFAULT_HOST = "localhost"
    DEFAULT_PORT = 6875

    def __init__(self, host: str = None, port: int = None):
        self.host = host or self.DEFAULT_HOST
        self.port = port or self.DEFAULT_PORT
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._running = False
        self._handlers: list[Callable[[dict], Awaitable[None]]] = []
        self._raw_handlers: list[Callable[[str], Awaitable[None]]] = []
        self._reconnect_delay = 2.0
        self._max_reconnect_delay = 30.0

    def on_event(self, handler: Callable[[dict], Awaitable[None]]):
        self._handlers.append(handler)

    def on_raw(self, handler: Callable[[str], Awaitable[None]]):
        self._raw_handlers.append(handler)

    async def connect(self):
        """Connect to the TCP bridge, with auto-reconnect."""
        self._running = True
        while self._running:
            try:
                logger.info(f"Connecting TCP to {self.host}:{self.port} ...")
                self._reader, self._writer = await asyncio.open_connection(
                    self.host, self.port
                )
                self._reconnect_delay = 2.0
                logger.info("Connected to bridge!")
                await self._listen()
            except (ConnectionRefusedError, OSError) as e:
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
        logger.info("TcpClient stopped.")

    async def _listen(self):
        """Main listen loop for a single TCP connection."""
        while self._running:
            try:
                line = await asyncio.wait_for(self._reader.readline(), timeout=30)
            except asyncio.TimeoutError:
                continue
            if not line:
                logger.warning("Bridge connection closed by server")
                break

            raw = line.decode().strip()
            if not raw:
                continue

            # Emit raw
            for handler in self._raw_handlers:
                try:
                    await handler(raw)
                except Exception:
                    logger.exception("Raw handler error")

            # Parse JSON and emit event
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                logger.debug(f"Non-JSON TCP message: {raw[:200]}")
                continue

            for handler in self._handlers:
                try:
                    await handler(event)
                except Exception:
                    logger.exception(f"Event handler error for {event.get('type','?')}")

    async def stop(self):
        self._running = False
        if self._writer:
            self._writer.close()
            await self._writer.wait_closed()

    async def send(self, data: dict):
        if self._writer:
            line = json.dumps(data) + "\n"
            self._writer.write(line.encode())
            await self._writer.drain()
