"""What the rest of the platform needs from a store."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Literal, Protocol

from slsaw.config import Settings
from slsaw.schema import Article, Story

StorySort = Literal["score", "recent"]


class Store(Protocol):
    def ping(self) -> bool: ...

    def setup(self) -> None: ...

    def known_ids(self, ids: Sequence[str]) -> set[str]: ...

    def save_articles(self, articles: Sequence[Article]) -> None: ...

    def save_stories(self, stories: Sequence[Story]) -> None: ...

    def get_story(self, story_id: str) -> Story | None: ...

    def open_stories(self, since: datetime) -> list[Story]: ...

    def stories(
        self,
        *,
        since: datetime | None = None,
        topic: str | None = None,
        outlook: str | None = None,
        district: str | None = None,
        sort: StorySort = "score",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Story], int]: ...

    def search(
        self, text: str, vector: Sequence[float], *, since: datetime | None = None, limit: int = 10
    ) -> list[tuple[Article, float]]: ...

    def article_times(self, since: datetime) -> list[tuple[datetime, str, str]]:
        """(published_at, topic, outlet) for every article since a moment."""
        ...

    def save_snapshot(self, name: str, document: dict[str, Any]) -> None: ...

    def get_snapshot(self, name: str) -> dict[str, Any] | None: ...

    def delete_older_than(self, cutoff: datetime) -> int: ...

    def counts(self) -> dict[str, int]: ...


_WORD = re.compile(r"[\w\u0D80-\u0DFF\u0B80-\u0BFF\u200d]+")
_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "by",
        "can",
        "did",
        "do",
        "does",
        "doing",
        "for",
        "from",
        "going",
        "had",
        "happening",
        "has",
        "have",
        "how",
        "i",
        "in",
        "is",
        "it",
        "its",
        "latest",
        "lanka",
        "me",
        "my",
        "news",
        "now",
        "of",
        "on",
        "or",
        "our",
        "out",
        "over",
        "sri",
        "should",
        "than",
        "that",
        "the",
        "their",
        "there",
        "these",
        "they",
        "this",
        "to",
        "today",
        "up",
        "us",
        "was",
        "we",
        "week",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    ]
)


def content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _STOP}


def fuse(rankings: Sequence[Sequence[str]], k: int = 60) -> dict[str, float]:
    """Reciprocal rank fusion: combine keyword and vector results without tuning weights."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for position, key in enumerate(ranking):
            scores[key] = scores.get(key, 0.0) + 1 / (k + position + 1)
    return scores


def open_store(settings: Settings) -> Store:
    if settings.store == "elastic":
        from slsaw.storage.elastic import ElasticStore

        return ElasticStore(settings)
    from slsaw.storage.memory import MemoryStore

    return MemoryStore()
