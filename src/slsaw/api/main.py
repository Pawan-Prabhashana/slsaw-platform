"""FastAPI application."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Thread

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from slsaw import __version__
from slsaw.api.deps import RateLimiter
from slsaw.api.hub import Hub
from slsaw.api.routes import content, operations
from slsaw.config import Settings, get_settings
from slsaw.metrics import REQUEST_SECONDS
from slsaw.runtime import Runtime
from slsaw.services.assistant import Assistant
from slsaw.streaming.bus import STORIES

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, *, lite: bool = False) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        runtime = Runtime(settings)
        await asyncio.to_thread(runtime.prepare)
        app.state.runtime = runtime
        app.state.hub = Hub(asyncio.get_running_loop())
        app.state.limiter = RateLimiter(settings.rate_limit_per_minute)
        app.state.assistant = await asyncio.to_thread(
            lambda: Assistant(settings, runtime.store, runtime.encoder, runtime.news_model)
        )
        # A group of its own per API process: every instance needs every event.
        group = f"slsaw-api-{uuid.uuid4().hex[:8]}"
        Thread(
            target=lambda: runtime.bus.consume(STORIES, group, app.state.hub.push, runtime.stop, latest=True),
            name="live-events",
            daemon=True,
        ).start()
        if lite:
            runtime.start_process()
            runtime.start_ingest()
            runtime.start_analyse()
        yield
        await asyncio.to_thread(runtime.shutdown)

    app = FastAPI(
        title="SLSAW API",
        summary="Situational awareness for Sri Lanka: news, hazards, ports and the rupee.",
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def observe(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        REQUEST_SECONDS.labels(
            request.method, getattr(route, "path", "unmatched"), response.status_code
        ).observe(time.perf_counter() - started)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    app.include_router(operations.router)
    app.include_router(content.router)
    _serve_dashboard(app, Path("web/dist"))
    return app


def _serve_dashboard(app: FastAPI, build: Path) -> None:
    """Single-container mode: serve the built dashboard from the API process."""
    if not (build / "index.html").exists():
        return
    app.mount("/assets", StaticFiles(directory=build / "assets"), name="assets")
    root = build.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> FileResponse:
        target = (root / path).resolve()
        if path and target.is_file() and target.is_relative_to(root):
            return FileResponse(target)
        return FileResponse(root / "index.html")
