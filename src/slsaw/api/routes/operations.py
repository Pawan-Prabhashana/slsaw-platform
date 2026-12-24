"""Health checks, metrics and the live event stream."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from slsaw import __version__
from slsaw.api.deps import StoreDep

router = APIRouter(tags=["operations"])


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/health/ready")
def ready(store: StoreDep) -> dict[str, str]:
    if not store.ping():
        raise HTTPException(503, "The store is not reachable.")
    return {"status": "ready"}


@router.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/api/v1/stream")
async def stream(request: Request) -> StreamingResponse:
    """Server-sent events: one `story` event each time a story opens or gains a report."""
    hub = request.app.state.hub

    async def events() -> AsyncIterator[str]:
        async with hub.subscribe() as inbox:
            yield "retry: 5000\n\n"
            while not await request.is_disconnected():
                try:
                    message = await asyncio.wait_for(inbox.get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield f"event: story\ndata: {json.dumps(message, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
