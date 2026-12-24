"""The records that move through the pipeline."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

Language = Literal["en", "si", "ta"]
Outlook = Literal["risk", "neutral", "opportunity"]
Topic = Literal[
    "weather",
    "transport",
    "energy",
    "economy",
    "food",
    "labour",
    "health",
    "tourism",
    "safety",
    "politics",
    "education",
    "culture",
    "world",
]
Severity = Literal["info", "watch", "warning", "critical"]
RiskLevel = Literal["low", "elevated", "high", "severe"]


def _to_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_to_utc)]


def utcnow() -> datetime:
    return datetime.now(UTC)


def make_id(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:16]


class RawArticle(BaseModel):
    """What a news connector emits, before any model has seen it."""

    id: str
    outlet: str
    outlet_name: str
    url: str
    title: str = Field(min_length=1, max_length=500)
    summary: str = Field(default="", max_length=1000)
    published_at: UtcDatetime
    fetched_at: UtcDatetime = Field(default_factory=utcnow)


class Article(RawArticle):
    """An article after enrichment."""

    language: Language
    topic: str
    topic_confidence: float
    outlook: Outlook
    outlook_scores: dict[str, float]
    districts: list[str] = []
    story_id: str = ""
    vector: list[float] = Field(default_factory=list, repr=False)


class Headline(BaseModel):
    article_id: str
    outlet: str
    outlet_name: str
    language: Language
    title: str
    url: str
    published_at: UtcDatetime


class Story(BaseModel):
    """Reports of the same thing, from any outlet in any of the three languages."""

    id: str
    title: str
    language: Language
    topic: str
    outlook: Outlook
    outlook_scores: dict[str, float]
    districts: list[str] = []
    outlets: list[str] = []
    languages: list[Language] = []
    article_count: int = 1
    first_seen: UtcDatetime
    last_seen: UtcDatetime
    score: float = 0.0
    headlines: list[Headline] = []
    centroid: list[float] = Field(default_factory=list, repr=False)


class SeriesPoint(BaseModel):
    date: date
    value: float


class Signal(BaseModel):
    """A measured, non-news observation: port calls, the rupee, an earthquake, a search trend."""

    id: str
    kind: Literal["port", "currency", "hazard", "search", "news_volume"]
    title: str
    detail: str
    severity: Severity = "info"
    value: float | None = None
    expected: float | None = None
    z_score: float | None = None
    unit: str = ""
    observed_at: UtcDatetime
    source: str
    source_url: str
    series: list[SeriesPoint] = []


class Driver(BaseModel):
    label: str
    effect: float


class HazardRisk(BaseModel):
    level: RiskLevel
    probability: float
    times_usual: float
    drivers: list[Driver] = []


class DistrictDay(BaseModel):
    district: str
    date: date
    rain_mm: float
    is_forecast: bool
    flood: HazardRisk
    landslide: HazardRisk


class RiskOutlook(BaseModel):
    generated_at: UtcDatetime
    model_version: str
    observed_until: date
    days: list[DistrictDay]


class Insight(BaseModel):
    """Something worth acting on, with the evidence it rests on."""

    id: str
    kind: Literal["risk", "opportunity"]
    severity: Severity
    title: str
    why: str
    action: str
    districts: list[str] = []
    sectors: list[str] = []
    evidence: list[dict[str, str]] = []
    created_at: UtcDatetime
