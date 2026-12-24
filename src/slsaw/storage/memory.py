"""In-process store for the single-container mode and for tests."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from threading import RLock
from typing import Any

import numpy as np

from slsaw.schema import Article, Story
from slsaw.storage.base import StorySort, content_words, fuse


class MemoryStore:
    def __init__(self) -> None:
        self._articles: dict[str, Article] = {}
        self._stories: dict[str, Story] = {}
        self._snapshots: dict[str, dict[str, Any]] = {}
        self._lock = RLock()

    def ping(self) -> bool:
        return True

    def setup(self) -> None:
        return None

    def known_ids(self, ids: Sequence[str]) -> set[str]:
        with self._lock:
            return {i for i in ids if i in self._articles}

    def save_articles(self, articles: Sequence[Article]) -> None:
        with self._lock:
            self._articles.update({a.id: a for a in articles})

    def save_stories(self, stories: Sequence[Story]) -> None:
        with self._lock:
            self._stories.update({s.id: s.model_copy(deep=True) for s in stories})

    def get_story(self, story_id: str) -> Story | None:
        with self._lock:
            return self._stories.get(story_id)

    def open_stories(self, since: datetime) -> list[Story]:
        with self._lock:
            return [s.model_copy(deep=True) for s in self._stories.values() if s.last_seen >= since]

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
    ) -> tuple[list[Story], int]:
        with self._lock:
            hits = [
                s
                for s in self._stories.values()
                if (since is None or s.last_seen >= since)
                and (topic is None or s.topic == topic)
                and (outlook is None or s.outlook == outlook)
                and (district is None or district in s.districts)
            ]
        hits.sort(key=(lambda s: s.score) if sort == "score" else (lambda s: s.last_seen), reverse=True)
        return hits[offset : offset + limit], len(hits)

    def search(
        self, text: str, vector: Sequence[float], *, since: datetime | None = None, limit: int = 10
    ) -> list[tuple[Article, float]]:
        with self._lock:
            pool = [a for a in self._articles.values() if since is None or a.published_at >= since]
        if not pool:
            return []
        depth = max(limit * 5, 50)
        matrix = np.array([a.vector for a in pool], dtype="float32")
        by_vector = np.argsort(-(matrix @ np.asarray(vector, dtype="float32")))[:depth]
        by_words = self._bm25(content_words(text), pool)[:depth]
        fused = fuse([[pool[i].id for i in by_vector], [pool[i].id for i in by_words]])
        lookup = {a.id: a for a in pool}
        ranked = sorted(fused.items(), key=lambda pair: -pair[1])[:limit]
        return [(lookup[key], score) for key, score in ranked]

    @staticmethod
    def _bm25(terms: set[str], pool: list[Article], k1: float = 1.2, b: float = 0.75) -> list[int]:
        docs = [Counter(content_words(f"{a.title} {a.summary}")) for a in pool]
        lengths = [sum(d.values()) for d in docs]
        average = sum(lengths) / len(lengths) or 1.0
        scores = [0.0] * len(docs)
        for term in terms:
            containing = sum(term in d for d in docs)
            if not containing:
                continue
            idf = math.log(1 + (len(docs) - containing + 0.5) / (containing + 0.5))
            for i, doc in enumerate(docs):
                tf = doc[term]
                if tf:
                    scores[i] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * lengths[i] / average))
        return [i for i in sorted(range(len(docs)), key=lambda i: -scores[i]) if scores[i] > 0]

    def article_times(self, since: datetime) -> list[tuple[datetime, str, str]]:
        with self._lock:
            return [
                (a.published_at, a.topic, a.outlet)
                for a in self._articles.values()
                if a.published_at >= since
            ]

    def save_snapshot(self, name: str, document: dict[str, Any]) -> None:
        with self._lock:
            self._snapshots[name] = document

    def get_snapshot(self, name: str) -> dict[str, Any] | None:
        with self._lock:
            return self._snapshots.get(name)

    def delete_older_than(self, cutoff: datetime) -> int:
        with self._lock:
            old_articles = [k for k, a in self._articles.items() if a.published_at < cutoff]
            old_stories = [k for k, s in self._stories.items() if s.last_seen < cutoff]
            for key in old_articles:
                del self._articles[key]
            for key in old_stories:
                del self._stories[key]
        return len(old_articles) + len(old_stories)

    def counts(self) -> dict[str, int]:
        with self._lock:
            return {"articles": len(self._articles), "stories": len(self._stories)}
