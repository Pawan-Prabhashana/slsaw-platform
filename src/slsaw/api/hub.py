"""Fan one bus subscription out to every connected browser."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any


class Hub:
    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._inboxes: set[asyncio.Queue[dict[str, Any]]] = set()

    def push(self, messages: list[dict[str, Any]]) -> None:
        """Called from the bus consumer thread."""
        self._loop.call_soon_threadsafe(self._fan_out, messages)

    def _fan_out(self, messages: list[dict[str, Any]]) -> None:
        for inbox in self._inboxes:
            for message in messages:
                if inbox.full():
                    inbox.get_nowait()  # a slow browser loses old events, never blocks others
                inbox.put_nowait(message)

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]:
        inbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._inboxes.add(inbox)
        try:
            yield inbox
        finally:
            self._inboxes.discard(inbox)
