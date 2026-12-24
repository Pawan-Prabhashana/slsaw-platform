"""Stories, search, risk, signals and the overview."""

from __future__ import annotations

import json
from datetime import timedelta
from functools import lru_cache
from importlib.resources import files
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints

from slsaw.api.deps import AssistantDep, SettingsDep, StoreDep, limited
from slsaw.districts import all_districts, by_code
from slsaw.schema import (
    Headline,
    Insight,
    Language,
    Outlook,
    RiskOutlook,
    Signal,
    Story,
    Topic,
    UtcDatetime,
    utcnow,
)
from slsaw.services.assistant import Answer, is_relevant

router = APIRouter(prefix="/api/v1")

NotReady: dict[int | str, dict[str, Any]] = {
    503: {"description": "The first run of this job has not finished yet"}
}


class StoryOut(BaseModel):
    id: str
    title: str
    language: Language
    topic: str
    outlook: Outlook
    outlook_scores: dict[str, float]
    districts: list[str]
    outlets: list[str]
    languages: list[Language]
    article_count: int
    first_seen: UtcDatetime
    last_seen: UtcDatetime
    score: float
    headlines: list[Headline]

    @classmethod
    def of(cls, story: Story) -> StoryOut:
        return cls.model_validate(story.model_dump(exclude={"centroid"}))


class StoryPage(BaseModel):
    total: int
    items: list[StoryOut]


class SearchHit(BaseModel):
    title: str
    summary: str
    url: str
    outlet_name: str
    language: Language
    topic: str
    districts: list[str]
    story_id: str
    published_at: UtcDatetime
    relevance: float


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class DistrictOut(BaseModel):
    code: str
    name: str
    name_si: str
    name_ta: str
    province: str
    population: int


class SignalsOut(BaseModel):
    updated_at: UtcDatetime
    items: list[Signal]
    sources: dict[str, dict[str, Any]]


class Overview(BaseModel):
    updated_at: UtcDatetime
    conditions: list[dict[str, Any]]
    activity: list[dict[str, Any]]
    insights: list[Insight]


def _district(code: str | None) -> str | None:
    if code is not None and code not in by_code():
        raise HTTPException(422, f"Unknown district code {code!r}. See /api/v1/districts.")
    return code


def _snapshot(store: StoreDep, name: str) -> dict[str, Any]:
    document = store.get_snapshot(name)
    if document is None:
        raise HTTPException(503, f"The {name} data is still being prepared. Try again in a minute.")
    return document


@router.get("/overview", responses=NotReady, tags=["overview"])
def overview(store: StoreDep) -> Overview:
    """Conditions, topic activity and suggested actions."""
    return Overview.model_validate(_snapshot(store, "overview"))


@router.get("/stories", tags=["news"])
def stories(
    store: StoreDep,
    topic: Topic | None = None,
    outlook: Outlook | None = None,
    district: str | None = None,
    hours: Annotated[int, Query(ge=1, le=24 * 60)] = 72,
    sort: Literal["score", "recent"] = "score",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> StoryPage:
    items, total = store.stories(
        since=utcnow() - timedelta(hours=hours),
        topic=topic,
        outlook=outlook,
        district=_district(district),
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return StoryPage(total=total, items=[StoryOut.of(s) for s in items])


@router.get("/stories/{story_id}", tags=["news"])
def story(story_id: str, store: StoreDep) -> StoryOut:
    found = store.get_story(story_id)
    if found is None:
        raise HTTPException(404, "No story with this id. It may have expired.")
    return StoryOut.of(found)


@router.get("/search", dependencies=[Depends(limited)], tags=["news"])
def search(
    q: Annotated[str, Query(min_length=2, max_length=200)],
    store: StoreDep,
    assistant: AssistantDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[SearchHit]:
    """Keyword and meaning search together. A query in one language finds reports in all three."""
    vector = assistant.embed(q)
    return [
        SearchHit(**a.model_dump(include=set(SearchHit.model_fields)), relevance=round(score, 4))
        for a, score in store.search(q, vector.tolist(), limit=limit)
        if is_relevant(q, vector, a)
    ]


@router.post("/ask", dependencies=[Depends(limited)], tags=["news"])
def ask(body: Question, assistant: AssistantDep) -> Answer:
    """Answer a question from collected reports, with citations."""
    return assistant.ask(body.question)


@router.get("/risk", responses=NotReady, tags=["risk"])
def risk(store: StoreDep) -> RiskOutlook:
    """Flood and landslide risk per district from today to the end of the rainfall forecast."""
    return RiskOutlook.model_validate(_snapshot(store, "risk"))


@lru_cache
def _replay() -> dict[str, Any]:
    return json.loads(files("slsaw.data").joinpath("replay_ditwah.json").read_text("utf-8"))


@router.get("/risk/replay/ditwah", tags=["risk"])
def replay() -> dict[str, Any]:
    """The model run day by day over Cyclone Ditwah, next to recorded displacement."""
    return _replay()


@router.get("/signals", responses=NotReady, tags=["signals"])
def signals(store: StoreDep) -> SignalsOut:
    return SignalsOut.model_validate(_snapshot(store, "signals"))


@router.get("/districts", tags=["reference"])
def districts() -> list[DistrictOut]:
    return [DistrictOut.model_validate(d, from_attributes=True) for d in all_districts()]


@router.get("/models", tags=["reference"])
def models(settings: SettingsDep) -> dict[str, Any]:
    """Evaluation results for the models being served."""
    directory = settings.models_dir / "reports"
    return {
        path.stem.removesuffix("_metrics"): json.loads(path.read_text())
        for path in sorted(directory.glob("*_metrics.json"))
    }


class Status(BaseModel):
    counts: dict[str, int]
    feeds: dict[str, dict[str, Any]] = Field(default_factory=dict)
    assistant: Literal["extractive", "generated"]


@router.get("/status", tags=["operations"])
def status(store: StoreDep, settings: SettingsDep) -> Status:
    feeds = (store.get_snapshot("feeds") or {}).get("outlets", {})
    return Status(
        counts=store.counts(),
        feeds=feeds,
        assistant="generated" if settings.llm_base_url else "extractive",
    )
