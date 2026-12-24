"""Request-scoped helpers."""

from __future__ import annotations

import time
from collections import OrderedDict
from threading import Lock
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from slsaw.config import Settings
from slsaw.services.assistant import Assistant
from slsaw.storage.base import Store


def store_of(request: Request) -> Store:
    return request.app.state.runtime.store


def settings_of(request: Request) -> Settings:
    return request.app.state.runtime.settings


def assistant_of(request: Request) -> Assistant:
    return request.app.state.assistant


StoreDep = Annotated[Store, Depends(store_of)]
SettingsDep = Annotated[Settings, Depends(settings_of)]
AssistantDep = Annotated[Assistant, Depends(assistant_of)]


class RateLimiter:
    """Token bucket per client address, for the endpoints that run a model."""

    def __init__(self, per_minute: int, max_clients: int = 10_000) -> None:
        self._rate, self._size = per_minute / 60, float(max(per_minute // 4, 5))
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()
        self._max_clients, self._lock = max_clients, Lock()

    def allow(self, client: str) -> bool:
        now = time.monotonic()
        with self._lock:
            tokens, last = self._buckets.pop(client, (self._size, now))
            tokens = min(self._size, tokens + (now - last) * self._rate)
            allowed = tokens >= 1
            self._buckets[client] = (tokens - 1 if allowed else tokens, now)
            while len(self._buckets) > self._max_clients:
                self._buckets.popitem(last=False)
        return allowed


def limited(request: Request) -> None:
    address = request.client.host if request.client else "unknown"
    if not request.app.state.limiter.allow(address):
        raise HTTPException(429, "Too many requests. Wait a few seconds and try again.")
