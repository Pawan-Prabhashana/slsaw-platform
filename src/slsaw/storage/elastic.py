"""Elasticsearch store: keyword search, vector search and filters in one place."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from elasticsearch import Elasticsearch, NotFoundError
from elasticsearch.helpers import bulk, scan

from slsaw.config import Settings
from slsaw.ml.encoder import DIMENSIONS
from slsaw.schema import Article, Story
from slsaw.storage.base import StorySort, fuse

logger = logging.getLogger(__name__)

ARTICLES, STORIES, SNAPSHOTS = "slsaw-articles", "slsaw-stories", "slsaw-snapshots"

# Stems English and drops its stopwords; Sinhala and Tamil words pass through unchanged.
_TEXT = {"type": "text", "analyzer": "english"}
_KEYWORD = {"type": "keyword"}
_DATE = {"type": "date"}

MAPPINGS: dict[str, dict[str, Any]] = {
    ARTICLES: {
        "dynamic": False,
        "properties": {
            "id": _KEYWORD,
            "outlet": _KEYWORD,
            "language": _KEYWORD,
            "topic": _KEYWORD,
            "outlook": _KEYWORD,
            "districts": _KEYWORD,
            "story_id": _KEYWORD,
            "title": _TEXT,
            "summary": _TEXT,
            "published_at": _DATE,
            "vector": {
                "type": "dense_vector",
                "dims": DIMENSIONS,
                "index": True,
                "similarity": "cosine",
                "index_options": {"type": "int8_hnsw"},
            },
        },
    },
    STORIES: {
        "dynamic": False,
        "properties": {
            "id": _KEYWORD,
            "title": _TEXT,
            "topic": _KEYWORD,
            "outlook": _KEYWORD,
            "districts": _KEYWORD,
            "first_seen": _DATE,
            "last_seen": _DATE,
            "score": {"type": "float"},
            "article_count": {"type": "integer"},
        },
    },
    # Snapshots are read back whole, so the body is stored as an unindexed string.
    SNAPSHOTS: {
        "dynamic": False,
        "properties": {
            "saved_at": _DATE,
            "body": {"type": "keyword", "index": False, "doc_values": False},
        },
    },
}


class ElasticStore:
    def __init__(self, settings: Settings) -> None:
        key = settings.elastic_api_key
        self._es = Elasticsearch(
            settings.elastic_url,
            api_key=key.get_secret_value() if key else None,
            request_timeout=20,
            retry_on_timeout=True,
            max_retries=3,
        )

    def ping(self) -> bool:
        return bool(self._es.ping())

    def setup(self) -> None:
        for index, mapping in MAPPINGS.items():
            if not self._es.indices.exists(index=index):
                self._es.options(ignore_status=400).indices.create(
                    index=index,
                    mappings=mapping,
                    settings={"number_of_shards": 1, "number_of_replicas": 0},
                )
                logger.info("created index %s", index)

    def known_ids(self, ids: Sequence[str]) -> set[str]:
        if not ids:
            return set()
        docs = self._es.mget(index=ARTICLES, ids=list(ids), source=False)["docs"]
        return {d["_id"] for d in docs if d.get("found")}

    def _write(self, index: str, documents: Sequence[Article] | Sequence[Story]) -> None:
        bulk(
            self._es,
            ({"_index": index, "_id": doc.id, "_source": doc.model_dump(mode="json")} for doc in documents),
            refresh=True,
        )

    def save_articles(self, articles: Sequence[Article]) -> None:
        self._write(ARTICLES, articles)

    def save_stories(self, stories: Sequence[Story]) -> None:
        self._write(STORIES, stories)

    def get_story(self, story_id: str) -> Story | None:
        try:
            return Story.model_validate(self._es.get(index=STORIES, id=story_id)["_source"])
        except NotFoundError:
            return None

    def open_stories(self, since: datetime) -> list[Story]:
        query = {"query": {"range": {"last_seen": {"gte": since.isoformat()}}}}
        return [Story.model_validate(h["_source"]) for h in scan(self._es, index=STORIES, query=query)]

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
        terms = {"topic": topic, "outlook": outlook, "districts": district}
        filters: list[dict[str, Any]] = [{"term": {k: v}} for k, v in terms.items() if v is not None]
        if since is not None:
            filters.append({"range": {"last_seen": {"gte": since.isoformat()}}})
        result = self._es.search(
            index=STORIES,
            query={"bool": {"filter": filters}},
            sort=[{"score" if sort == "score" else "last_seen": "desc"}, {"id": "asc"}],
            size=limit,
            from_=offset,
            track_total_hits=True,
        )["hits"]
        return [Story.model_validate(h["_source"]) for h in result["hits"]], result["total"]["value"]

    def search(
        self, text: str, vector: Sequence[float], *, since: datetime | None = None, limit: int = 10
    ) -> list[tuple[Article, float]]:
        depth = max(limit * 5, 50)
        window = [{"range": {"published_at": {"gte": since.isoformat()}}}] if since else []
        words = self._es.search(
            index=ARTICLES,
            query={
                "bool": {
                    "must": {"multi_match": {"query": text, "fields": ["title^2", "summary"]}},
                    "filter": window,
                }
            },
            size=depth,
        )["hits"]["hits"]
        near = self._es.search(
            index=ARTICLES,
            knn={
                "field": "vector",
                "query_vector": list(vector),
                "k": depth,
                "num_candidates": depth * 4,
                "filter": window,
            },
            size=depth,
        )["hits"]["hits"]
        documents = {h["_id"]: h["_source"] for h in [*words, *near]}
        fused = fuse([[h["_id"] for h in near], [h["_id"] for h in words]])
        ranked = sorted(fused.items(), key=lambda pair: -pair[1])[:limit]
        return [(Article.model_validate(documents[key]), score) for key, score in ranked]

    def article_times(self, since: datetime) -> list[tuple[datetime, str, str]]:
        query = {
            "query": {"range": {"published_at": {"gte": since.isoformat()}}},
            "_source": ["published_at", "topic", "outlet"],
        }
        return [
            (
                datetime.fromisoformat(h["_source"]["published_at"]),
                h["_source"]["topic"],
                h["_source"]["outlet"],
            )
            for h in scan(self._es, index=ARTICLES, query=query, size=2000)
        ]

    def save_snapshot(self, name: str, document: dict[str, Any]) -> None:
        self._es.index(
            index=SNAPSHOTS,
            id=name,
            document={"saved_at": datetime.now().astimezone().isoformat(), "body": json.dumps(document)},
            refresh=True,
        )

    def get_snapshot(self, name: str) -> dict[str, Any] | None:
        try:
            return json.loads(self._es.get(index=SNAPSHOTS, id=name)["_source"]["body"])
        except NotFoundError:
            return None

    def delete_older_than(self, cutoff: datetime) -> int:
        removed = 0
        for index, field in ((ARTICLES, "published_at"), (STORIES, "last_seen")):
            result = self._es.delete_by_query(
                index=index, query={"range": {field: {"lt": cutoff.isoformat()}}}, conflicts="proceed"
            )
            removed += int(result["deleted"])
        return removed

    def counts(self) -> dict[str, int]:
        return {
            "articles": self._es.count(index=ARTICLES)["count"],
            "stories": self._es.count(index=STORIES)["count"],
        }
