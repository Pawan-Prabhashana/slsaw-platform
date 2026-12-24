"""Group incoming articles into stories as they arrive."""

from __future__ import annotations

import math
from collections import Counter
from datetime import datetime, timedelta

import numpy as np

from slsaw.ml.news_model import OUTLOOKS
from slsaw.schema import Article, Headline, Story, make_id, utcnow

# Tuned in training/news_train.py; see models/reports/news_metrics.json.
SAME_LANGUAGE = 0.54
CROSS_LANGUAGE = 0.46
MAX_GAP = timedelta(hours=60)
MAX_HEADLINES = 25

# How directly a topic touches day-to-day operations.
TOPIC_WEIGHT = {
    "weather": 1.0,
    "transport": 1.0,
    "energy": 1.0,
    "labour": 1.0,
    "economy": 0.9,
    "food": 0.85,
    "health": 0.8,
    "tourism": 0.8,
    "politics": 0.6,
    "safety": 0.5,
    "education": 0.4,
    "world": 0.25,
    "culture": 0.15,
}


def score_story(story: Story, now: datetime) -> float:
    """0-100. Half what it is about, a third how widely reported, the rest how recent."""
    weight = TOPIC_WEIGHT.get(story.topic, 0.5)
    directional = max(story.outlook_scores.get("risk", 0), story.outlook_scores.get("opportunity", 0))
    substance = weight * (0.4 + 0.6 * directional)
    reach = min(1.0, math.log1p(len(story.outlets) - 1 + 0.25 * (story.article_count - 1)) / math.log(5))
    age_hours = max((now - story.last_seen).total_seconds() / 3600, 0)
    recency = math.exp(-age_hours / 24)
    return round(100 * (0.5 * substance + 0.3 * reach + 0.2 * recency) * (0.35 + 0.65 * recency), 1)


class StoryBook:
    """Open stories, held in memory and mirrored to the store by the caller."""

    def __init__(self, stories: list[Story] | None = None) -> None:
        self._stories: dict[str, Story] = {s.id: s for s in stories or []}

    def __len__(self) -> int:
        return len(self._stories)

    def get(self, story_id: str) -> Story | None:
        return self._stories.get(story_id)

    def prune(self, now: datetime) -> None:
        stale = [k for k, s in self._stories.items() if now - s.last_seen > MAX_GAP]
        for key in stale:
            del self._stories[key]

    def assign(self, article: Article, aligned: np.ndarray, now: datetime | None = None) -> Story:
        """Attach the article to the closest open story, or open a new one."""
        now = now or utcnow()
        best, best_margin = None, 0.0
        candidates = [
            s
            for s in self._stories.values()
            if s.first_seen - MAX_GAP <= article.published_at <= s.last_seen + MAX_GAP
        ]
        if candidates:
            similarity = np.array([s.centroid for s in candidates], dtype="float32") @ aligned
            for story, value in zip(candidates, similarity, strict=True):
                if any(h.article_id == article.id for h in story.headlines):
                    return story
                threshold = SAME_LANGUAGE if article.language in story.languages else CROSS_LANGUAGE
                # Two shootings in two districts read alike but are different stories.
                if (
                    article.districts
                    and story.districts
                    and not set(article.districts) & set(story.districts)
                ):
                    threshold += 0.12
                margin = float(value) - threshold
                if margin >= best_margin:
                    best, best_margin = story, margin
        story = self._extend(best, article, aligned) if best else self._open(article, aligned)
        story.score = score_story(story, now)
        self._stories[story.id] = story
        return story

    @staticmethod
    def _headline(article: Article) -> Headline:
        return Headline(
            article_id=article.id,
            outlet=article.outlet,
            outlet_name=article.outlet_name,
            language=article.language,
            title=article.title,
            url=article.url,
            published_at=article.published_at,
        )

    def _open(self, article: Article, aligned: np.ndarray) -> Story:
        return Story(
            id=make_id("story", article.id),
            title=article.title,
            language=article.language,
            topic=article.topic,
            outlook=article.outlook,
            outlook_scores=article.outlook_scores,
            districts=article.districts,
            outlets=[article.outlet],
            languages=[article.language],
            first_seen=article.published_at,
            last_seen=article.published_at,
            headlines=[self._headline(article)],
            centroid=aligned.tolist(),
        )

    def _extend(self, story: Story, article: Article, aligned: np.ndarray) -> Story:
        n = story.article_count
        centroid = np.asarray(story.centroid, dtype="float32") * n + aligned
        story.centroid = (centroid / np.linalg.norm(centroid)).tolist()
        story.outlook_scores = {
            key: round((story.outlook_scores[key] * n + article.outlook_scores[key]) / (n + 1), 3)
            for key in story.outlook_scores
        }
        story.outlook = max(OUTLOOKS, key=story.outlook_scores.__getitem__)
        story.article_count = n + 1
        story.headlines = sorted(
            [*story.headlines, self._headline(article)], key=lambda h: h.published_at, reverse=True
        )[:MAX_HEADLINES]
        story.districts = list(dict.fromkeys([*story.districts, *article.districts]))
        story.outlets = list(dict.fromkeys([*story.outlets, article.outlet]))
        story.languages = list(dict.fromkeys([*story.languages, article.language]))
        story.first_seen = min(story.first_seen, article.published_at)
        story.last_seen = max(story.last_seen, article.published_at)
        story.topic = self._topic(story, article)
        english = [h for h in story.headlines if h.language == "en"]
        lead = english[0] if english else story.headlines[0]
        story.title, story.language = lead.title, lead.language
        return story

    @staticmethod
    def _topic(story: Story, article: Article) -> str:
        """Keep the running topic unless the new report is confident about another one."""
        votes = Counter({story.topic: story.article_count - 1})
        votes[article.topic] += 2 if article.topic_confidence > 0.6 else 1
        return votes.most_common(1)[0][0]
