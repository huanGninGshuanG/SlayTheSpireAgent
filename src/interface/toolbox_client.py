"""HTTP polling client for SlayTheSpireToolbox.

SlayTheSpireToolbox exposes game state via HTTP REST API (default port 6974).
This client polls the /state endpoint at regular intervals and emits events
in the same format the rest of the pipeline expects.
"""

import asyncio
import json
import logging
import time
from typing import Optional, Callable, Awaitable

import aiohttp

logger = logging.getLogger(__name__)


class ToolboxClient:
    """Polls SlayTheSpireToolbox HTTP API for game state."""

    DEFAULT_HOST = "localhost"
    DEFAULT_PORT = 6974
    POLL_INTERVAL = 0.5  # seconds

    def __init__(self, host: Optional[str] = None, port: Optional[int] = None):
        self.host = host or self.DEFAULT_HOST
        self.port = port or self.DEFAULT_PORT
        self._base_url = f"http://{self.host}:{self.port}"
        self._session: Optional[aiohttp.ClientSession] = None
        self._running = False
        self._handlers: list[Callable[[dict], Awaitable[None]]] = []
        self._raw_handlers: list[Callable[[str], Awaitable[None]]] = []
        self._last_state_hash: Optional[int] = None

    def on_event(self, handler: Callable[[dict], Awaitable[None]]):
        self._handlers.append(handler)

    def on_raw(self, handler: Callable[[str], Awaitable[None]]):
        self._raw_handlers.append(handler)

    async def connect(self):
        """Start polling loop."""
        self._running = True
        self._session = aiohttp.ClientSession()
        logger.info(f"ToolboxClient polling {self._base_url}/state every {self.POLL_INTERVAL}s")

        while self._running:
            try:
                await self._poll()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.debug("Poll failed, retrying...")
            await asyncio.sleep(self.POLL_INTERVAL)

        if self._session:
            await self._session.close()
        logger.info("ToolboxClient stopped.")

    async def _poll(self):
        """Fetch current state and emit if changed."""
        try:
            async with self._session.get(
                f"{self._base_url}/state", timeout=aiohttp.ClientTimeout(total=3)
            ) as resp:
                if resp.status != 200:
                    return
                raw_text = await resp.text()

                # Emit raw
                for handler in self._raw_handlers:
                    try:
                        await handler(raw_text)
                    except Exception:
                        logger.exception("Raw handler error")

                # Check if state changed
                state_hash = hash(raw_text)
                if state_hash == self._last_state_hash:
                    return
                self._last_state_hash = state_hash

                # Parse and emit
                event = json.loads(raw_text)
                await self._emit(event)

        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            logger.debug(f"Poll connection error: {e}")
        except json.JSONDecodeError:
            logger.debug("Non-JSON response from Toolbox")

    async def _emit(self, event: dict):
        # Toolbox returns flat state; wrap it as a state_change event
        if "type" not in event:
            event = {"type": "state_change", **event}
        for handler in self._handlers:
            try:
                await handler(event)
            except Exception:
                logger.exception("Event handler error")

    async def stop(self):
        self._running = False

    async def send(self, data: dict):
        """Not supported for Toolbox."""
        pass
