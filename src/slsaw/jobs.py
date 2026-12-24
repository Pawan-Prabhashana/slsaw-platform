"""Scheduled work: reading feeds, refreshing signals, scoring risk, building insights."""

from __future__ import annotations

import logging
import time
from collections import OrderedDict
from collections.abc import Callable
from datetime import timedelta
from threading import Event, Thread

import httpx

from slsaw.config import Settings
from slsaw.ingestion import news, rainfall, signals
from slsaw.ingestion.http import client
from slsaw.metrics import (
    ARTICLES_FETCHED,
    FEED_ERRORS,
    JOB_FAILURES,
    JOB_LAST_SUCCESS,
    JOB_SECONDS,
)
from slsaw.ml.flood_risk import FloodRiskModel
from slsaw.ml.stories import score_story
from slsaw.schema import RawArticle, RiskOutlook, Signal, utcnow
from slsaw.services.insights import build_insights, conditions, topic_activity
from slsaw.storage.base import Store
from slsaw.streaming.bus import RAW, Bus

logger = logging.getLogger(__name__)


def run_every(
    name: str, seconds: float, job: Callable[[], None], stop: Event, *, warmup: float = 0
) -> Thread:
    """Run a job now and then on a fixed interval. A failure is logged and retried sooner.

    During the first `warmup` seconds it runs every 20 seconds, for jobs that summarise data
    which is still arriving.
    """
    born = time.monotonic()

    def loop() -> None:
        while not stop.is_set():
            started = time.monotonic()
            wait = 20 if started - born < warmup else seconds
            try:
                with JOB_SECONDS.labels(name).time():
                    job()
                JOB_LAST_SUCCESS.labels(name).set_to_current_time()
            except Exception:
                JOB_FAILURES.labels(name).inc()
                logger.exception("job %s failed", name)
                wait = min(seconds, 60)
            stop.wait(max(wait - (time.monotonic() - started), 1))

    thread = Thread(target=loop, name=name, daemon=True)
    thread.start()
    return thread


class NewsJob:
    def __init__(self, settings: Settings, store: Store, bus: Bus) -> None:
        self._settings, self._store, self._bus = settings, store, bus
        self._sent: OrderedDict[str, None] = OrderedDict()
        self._status: dict[str, dict] = {}

    def _send(self, articles: list[RawArticle]) -> int:
        fresh = [a for a in articles if a.id not in self._sent]
        for article in fresh:
            self._sent[article.id] = None
            self._bus.publish(RAW, article.id, article.model_dump(mode="json"))
        while len(self._sent) > 20_000:
            self._sent.popitem(last=False)
        return len(fresh)

    def __call__(self) -> None:
        with client(self._settings) as http:
            for outlet, result in news.fetch_latest(http):
                record = self._status.setdefault(outlet.key, {"name": outlet.name, "last_success": None})
                record["checked_at"] = utcnow().isoformat()
                if isinstance(result, Exception):
                    FEED_ERRORS.labels(outlet.key).inc()
                    record.update(ok=False, error=_short(result))
                    logger.warning("feed %s: %s", outlet.key, record["error"])
                    continue
                sent = self._send(result)
                ARTICLES_FETCHED.labels(outlet.key).inc(sent)
                record.update(ok=True, error=None, last_success=record["checked_at"], items=len(result))
        self._bus.flush()
        self._store.save_snapshot("feeds", {"outlets": self._status})

    def backfill(self) -> None:
        """Load older items once, so trends have something to compare against."""
        if self._settings.backfill_pages < 2 or self._store.get_snapshot("backfill"):
            return
        with client(self._settings) as http:
            total = sum(self._send(page) for page in news.fetch_history(http, self._settings.backfill_pages))
        self._bus.flush()
        self._store.save_snapshot("backfill", {"articles": total, "finished_at": utcnow().isoformat()})
        logger.info("backfill queued %d older articles", total)


class SignalsJob:
    def __init__(self, settings: Settings, store: Store) -> None:
        self._settings, self._store = settings, store

    def __call__(self) -> None:
        previous = (self._store.get_snapshot("signals") or {}).get("items", [])
        items: list[dict] = []
        status: dict[str, dict] = {}
        with client(self._settings) as http:
            for name, connector in signals.CONNECTORS.items():
                try:
                    found = [s.model_dump(mode="json") for s in connector(http)]
                    status[name] = {"ok": True, "error": None}
                except Exception as error:
                    logger.warning("signal source %s: %s", name, _short(error))
                    status[name] = {"ok": False, "error": _short(error)}
                    found = [s for s in previous if s.get("connector") == name]  # keep the last good read
                items += [{**s, "connector": name} for s in found]
        self._store.save_snapshot(
            "signals", {"items": items, "sources": status, "updated_at": utcnow().isoformat()}
        )


class RiskJob:
    def __init__(self, settings: Settings, store: Store) -> None:
        self._store = store
        self._model = FloodRiskModel(settings.models_dir / "flood")

    def __call__(self) -> None:
        # The calendar day in Sri Lanka, not in UTC.
        today = (utcnow() + timedelta(hours=5, minutes=30)).date()
        outlook = self._model.outlook(rainfall.recent_and_forecast(today), today)
        self._store.save_snapshot("risk", outlook.model_dump(mode="json"))
        logger.info("risk outlook saved for %d district-days", len(outlook.days))


class InsightsJob:
    def __init__(self, store: Store) -> None:
        self._store = store

    def __call__(self) -> None:
        now = utcnow()
        stories = self._store.open_stories(now - timedelta(hours=72))
        for story in stories:  # scores fade with time, so refresh them
            story.score = score_story(story, now)
        if stories:
            self._store.save_stories(stories)
        raw_risk = self._store.get_snapshot("risk")
        outlook = RiskOutlook.model_validate(raw_risk) if raw_risk else None
        raw_signals = (self._store.get_snapshot("signals") or {}).get("items", [])
        measured = [Signal.model_validate(s) for s in raw_signals]
        activity, spikes = topic_activity(self._store.article_times(now - timedelta(days=15)), now)
        everything = [*measured, *spikes]
        self._store.save_snapshot(
            "overview",
            {
                "updated_at": now.isoformat(),
                "conditions": conditions(outlook, stories, everything, now),
                "activity": activity,
                "insights": [
                    i.model_dump(mode="json") for i in build_insights(outlook, stories, everything, now)
                ],
            },
        )


class RetentionJob:
    def __init__(self, settings: Settings, store: Store) -> None:
        self._days, self._store = settings.retention_days, store

    def __call__(self) -> None:
        removed = self._store.delete_older_than(utcnow() - timedelta(days=self._days))
        logger.info("retention removed %d documents", removed)


def _short(error: Exception) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    return f"{type(error).__name__}: {error}"[:160]
