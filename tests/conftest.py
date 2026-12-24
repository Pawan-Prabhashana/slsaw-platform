from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest

from slsaw.ml.encoder import DIMENSIONS
from slsaw.ml.news_model import NewsModel
from slsaw.schema import Article, RawArticle, make_id, utcnow

ROOT = Path(__file__).resolve().parents[1]


class FakeEncoder:
    """Deterministic vectors: texts that share words point the same way. No download needed."""

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), DIMENSIONS), dtype="float32")
        for row, text in enumerate(texts):
            for word in text.lower().split():
                seed = int.from_bytes(hashlib.sha256(word.encode()).digest()[:4], "big")
                out[row] += np.random.default_rng(seed).standard_normal(DIMENSIONS)
            out[row] /= np.linalg.norm(out[row]) or 1
        return out


@pytest.fixture
def encoder() -> FakeEncoder:
    return FakeEncoder()


@pytest.fixture(scope="session")
def news_model() -> NewsModel:
    """The shipped heads, without the language offsets, which only suit the real encoder."""
    model = NewsModel(ROOT / "models" / "news" / "heads.npz")
    zero = {lang: np.zeros(DIMENSIONS, dtype="float32") for lang in ("en", "si", "ta")}
    model._means, model._query_means = zero, zero
    return model


@pytest.fixture
def raw():
    def make(title: str, outlet: str = "newswire", hours_ago: float = 1, **extra) -> RawArticle:
        url = extra.pop("url", f"https://example.lk/{make_id(outlet, title)}")
        return RawArticle(
            id=make_id(outlet, url),
            outlet=outlet,
            outlet_name=outlet.title(),
            url=url,
            title=title,
            published_at=utcnow() - timedelta(hours=hours_ago),
            **extra,
        )

    return make


@pytest.fixture
def article(raw):
    def make(title: str, vector: np.ndarray | None = None, **extra) -> Article:
        fields = {
            "language": "en",
            "topic": "economy",
            "topic_confidence": 0.9,
            "outlook": "neutral",
            "outlook_scores": {"risk": 0.1, "neutral": 0.8, "opportunity": 0.1},
            "districts": [],
        }
        fields |= {k: extra.pop(k) for k in list(extra) if k in fields}
        base = raw(title, **extra)
        if vector is None:
            vector = FakeEncoder().encode([title])[0]
        return Article(**base.model_dump(), **fields, vector=vector.tolist())

    return make
