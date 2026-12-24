"""Topic and outlook heads on top of the sentence embeddings, plus language alignment."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import numpy as np

from slsaw.schema import Outlook

TOPICS = {
    "weather": "Weather and environment",
    "transport": "Transport and logistics",
    "energy": "Power, fuel and water",
    "economy": "Economy and business",
    "food": "Food and farming",
    "labour": "Labour and protest",
    "health": "Health",
    "tourism": "Tourism",
    "safety": "Crime and safety",
    "politics": "Politics and government",
    "education": "Education",
    "culture": "Sport and culture",
    "world": "World news",
}
OUTLOOKS: tuple[Outlook, ...] = ("risk", "neutral", "opportunity")


@dataclass(frozen=True)
class NewsLabel:
    topic: str
    topic_confidence: float
    outlook: Outlook
    outlook_scores: dict[str, float]


def _softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


class NewsModel:
    def __init__(self, path: Path) -> None:
        data = np.load(path, allow_pickle=False)
        self.version = str(data["version"])
        self._means = {lang: data[f"mean_{lang}"] for lang in ("en", "si", "ta")}
        self._query_means = {lang: data[f"mean_query_{lang}"] for lang in ("en", "si", "ta")}
        self._centre = data["centre"]
        self._heads = {
            head: (data[f"{head}_coef"], data[f"{head}_intercept"], [str(c) for c in data[f"{head}_classes"]])
            for head in ("topic", "outlook")
        }

    def align(self, vectors: np.ndarray, languages: Sequence[str]) -> np.ndarray:
        """Remove each language's average vector.

        E5 places every Sinhala sentence near every other Sinhala sentence. Subtracting the
        per-language mean leaves the meaning, so the same story lines up across languages.
        """
        shift = np.stack([self._means[lang] for lang in languages])
        out = vectors - shift
        return out / np.linalg.norm(out, axis=1, keepdims=True)

    def align_query(self, vector: np.ndarray, language: str) -> np.ndarray:
        """Same idea for a question. Questions have their own average, away from headlines."""
        out = vector - self._query_means[language]
        return out / np.linalg.norm(out)

    def predict(self, vectors: np.ndarray) -> list[NewsLabel]:
        """Label raw encoder vectors."""
        x = vectors - self._centre
        scores = {
            head: _softmax(x @ coef.T + intercept) for head, (coef, intercept, _) in self._heads.items()
        }
        topics, outlooks = self._heads["topic"][2], self._heads["outlook"][2]
        labels = []
        for topic_row, outlook_row in zip(scores["topic"], scores["outlook"], strict=True):
            t, o = int(topic_row.argmax()), int(outlook_row.argmax())
            labels.append(
                NewsLabel(
                    topic=topics[t],
                    topic_confidence=round(float(topic_row[t]), 3),
                    outlook=cast(Outlook, outlooks[o]),
                    outlook_scores={
                        name: round(float(v), 3) for name, v in zip(outlooks, outlook_row, strict=True)
                    },
                )
            )
        return labels
