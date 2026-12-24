"""Enrich raw articles: language, vector, topic, outlook, places, story."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import timedelta
from typing import Protocol

import numpy as np
from pydantic import ValidationError

from slsaw.metrics import ARTICLES_PROCESSED, BATCH_SECONDS, DEAD_LETTERS
from slsaw.ml.geotagger import districts_in
from slsaw.ml.language import detect
from slsaw.ml.news_model import NewsModel
from slsaw.ml.stories import MAX_GAP, StoryBook
from slsaw.schema import Article, RawArticle, Story, utcnow
from slsaw.storage.base import Store
from slsaw.streaming.bus import DEAD, STORIES, Bus, Message

logger = logging.getLogger(__name__)


class TextEncoder(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...


class Processor:
    def __init__(self, store: Store, bus: Bus, encoder: TextEncoder, model: NewsModel) -> None:
        self._store, self._bus, self._encoder, self._model = store, bus, encoder, model
        self._book = StoryBook(store.open_stories(utcnow() - MAX_GAP - timedelta(days=1)))
        logger.info("processor ready with %d open stories", len(self._book))

    def handle(self, messages: Sequence[Message]) -> None:
        with BATCH_SECONDS.time():
            parsed, rejected = self._parse(messages)
            known = self._store.known_ids([a.id for a in parsed])
            fresh = [a for a in parsed if a.id not in known]
            articles, stories = self._enrich(fresh) if fresh else ([], [])
            # Stories first: if the second write fails the batch is retried, and re-assigning
            # an article that a story already holds is a no-op.
            if fresh:
                self._store.save_stories(stories)
                self._store.save_articles(articles)
        for article in articles:
            ARTICLES_PROCESSED.labels(article.language, article.topic).inc()
        for story in stories:
            payload = story.model_dump(mode="json", exclude={"centroid", "headlines"})
            self._bus.publish(STORIES, story.id, payload)
        # Only now, after the writes: a retried batch must not report the same reject twice.
        for reject in rejected:
            DEAD_LETTERS.inc()
            self._bus.publish(DEAD, str(reject["raw"].get("id", "unknown")), reject)
        self._bus.flush()
        if articles:
            logger.info("processed %d articles into %d stories", len(articles), len(stories))

    @staticmethod
    def _parse(messages: Sequence[Message]) -> tuple[list[RawArticle], list[Message]]:
        parsed: dict[str, RawArticle] = {}
        rejected: list[Message] = []
        for message in messages:
            try:
                article = RawArticle.model_validate(message)
            except ValidationError as error:
                rejected.append({"error": str(error), "raw": message})
                continue
            parsed.setdefault(article.id, article)
        return sorted(parsed.values(), key=lambda a: a.published_at), rejected

    def _enrich(self, raw: list[RawArticle]) -> tuple[list[Article], list[Story]]:
        vectors = self._encoder.encode([a.title for a in raw])
        languages = [detect(a.title) for a in raw]
        aligned = self._model.align(vectors, languages)
        labels = self._model.predict(vectors)
        now = utcnow()
        self._book.prune(now)
        articles: list[Article] = []
        touched: dict[str, Story] = {}
        for item, language, vector, label in zip(raw, languages, aligned, labels, strict=True):
            article = Article(
                **item.model_dump(),
                language=language,
                topic=label.topic,
                topic_confidence=label.topic_confidence,
                outlook=label.outlook,
                outlook_scores=label.outlook_scores,
                districts=[] if label.topic == "world" else districts_in(f"{item.title}. {item.summary}"),
                vector=np.round(vector, 5).tolist(),
            )
            story = self._book.assign(article, vector, now)
            article.story_id = story.id
            touched[story.id] = story
            articles.append(article)
        return articles, list(touched.values())
