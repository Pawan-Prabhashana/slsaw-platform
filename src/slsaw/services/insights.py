"""Turn risk scores, stories and signals into conditions and suggested actions.

Everything here is a rule you can read. The models supply the evidence; these rules decide
what is worth interrupting someone for, and every insight links to what triggered it.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from slsaw.districts import by_code
from slsaw.ml.anomaly import poisson_surprise
from slsaw.ml.news_model import TOPICS
from slsaw.schema import Insight, RiskLevel, RiskOutlook, Severity, Signal, Story, make_id

LEVEL_SEVERITY: dict[str, Severity] = {
    "low": "info",
    "elevated": "watch",
    "high": "warning",
    "severe": "critical",
}
RANK: dict[str, int] = {"info": 0, "watch": 1, "warning": 2, "critical": 3}

SECTORS = {
    "weather": ["Logistics", "Agriculture", "Construction"],
    "transport": ["Logistics", "Retail", "Exports"],
    "energy": ["Manufacturing", "Logistics", "Retail"],
    "labour": ["Public services", "Logistics", "Manufacturing"],
    "economy": ["Finance", "Imports", "Exports"],
    "food": ["Agriculture", "Retail", "Hospitality"],
    "health": ["All workplaces", "Tourism"],
    "tourism": ["Tourism", "Hospitality", "Aviation"],
    "politics": ["Finance", "Regulated sectors"],
    "safety": ["Retail", "Tourism"],
}
RISK_ACTIONS = {
    "weather": "Check sites and routes in the affected districts, and warn field staff.",
    "transport": "Confirm deliveries that use this route and line up an alternative.",
    "energy": "Check fuel and backup power, and ask suppliers about their stock.",
    "labour": "Ask which services stop and for how long, then reschedule what depends on them.",
    "economy": "Review exposure to this before the next pricing or purchasing decision.",
    "food": "Check stock and lock in supply for affected items.",
    "health": "Share official health advice with staff in the affected area.",
    "tourism": "Contact guests and partners who may be affected.",
}
OPPORTUNITY_ACTIONS = {
    "transport": "See whether the new capacity shortens or cheapens a route you use.",
    "energy": "Check eligibility and tender dates.",
    "economy": "Look at whether this changes demand, credit or costs for you this quarter.",
    "food": "Check whether growers or buyers you work with can join.",
    "tourism": "Plan capacity and offers around the added demand.",
    "weather": "Resume work that was on hold in the area.",
    "health": "Check whether staff or customers can use this.",
}

# The conditions panel: which topics and signals speak for each area of operations.
CONDITIONS = {
    "Weather": ["weather"],
    "Transport": ["transport"],
    "Energy": ["energy"],
    "Labour": ["labour"],
    "Economy": ["economy", "food"],
}


def flood_insights(outlook: RiskOutlook, now: datetime) -> list[Insight]:
    """One insight per hazard, covering every district that reaches high or severe."""
    insights = []
    names = by_code()
    for hazard in ("flood", "landslide"):
        worst: dict[str, tuple[int, object]] = {}
        for day in outlook.days:
            risk = getattr(day, hazard)
            rank = RANK[LEVEL_SEVERITY[risk.level]]
            if rank >= 2 and rank > worst.get(day.district, (0, None))[0]:
                worst[day.district] = (rank, day)
        if not worst:
            continue
        ordered = sorted(worst, key=lambda c: (-worst[c][0], worst[c][1].date))  # type: ignore[attr-defined]
        first = min(d.date for _, d in worst.values())  # type: ignore[attr-defined]
        severe = [c for c in ordered if worst[c][0] == 3]
        severity: Severity = "critical" if severe else "warning"
        lead = names[ordered[0]].name
        others = len(ordered) - 1
        where = lead if not others else f"{lead} and {others} other district{'s' if others > 1 else ''}"
        top = worst[ordered[0]][1]
        risk = getattr(top, hazard)
        causes = " and ".join(d.label.lower() for d in risk.drivers[:2]) or "forecast rain"
        insights.append(
            Insight(
                id=make_id("insight", hazard, first.isoformat(), ",".join(sorted(ordered))),
                kind="risk",
                severity=severity,
                title=f"{'Severe' if severe else 'High'} {hazard} risk in {where} from {first:%d %b}",
                why=f"Highest in {lead} on {top.date:%d %b}: {top.rain_mm:.0f} mm expected. "  # type: ignore[attr-defined]
                f"Main causes: {causes}.",
                action="Move stock and vehicles off low ground and follow DMC advice."
                if hazard == "flood"
                else "Avoid cut slopes and hill roads, and follow NBRO advice.",
                districts=ordered,
                sectors=["Logistics", "Construction", "Agriculture", "Tourism"],
                evidence=[{"label": f"{hazard.title()} model", "url": "/risk"}],
                created_at=now,
            )
        )
    return insights


def signal_insights(signals: list[Signal], now: datetime) -> list[Insight]:
    actions = {
        "port": "Ask your forwarder about berthing delays before confirming ship dates.",
        "currency": "Review open import orders and any unhedged dollar payments.",
        "hazard": "Follow official warnings before travelling or sending staff to the coast.",
    }
    sectors = {
        "port": ["Exports", "Imports", "Logistics"],
        "currency": ["Imports", "Exports", "Finance"],
        "hazard": ["Coastal operations", "Tourism"],
    }
    return [
        Insight(
            id=make_id("insight", s.id, s.severity),
            kind="risk",
            severity=s.severity,
            title=s.title,
            why=s.detail,
            action=actions[s.kind],
            sectors=sectors[s.kind],
            evidence=[{"label": s.source, "url": s.source_url}],
            created_at=now,
        )
        for s in signals
        if s.kind in actions and RANK[s.severity] >= 1
    ]


def story_insights(stories: list[Story], now: datetime, limit: int = 3) -> list[Insight]:
    """The strongest risk and opportunity stories that touch operations."""
    chosen: list[Insight] = []
    for kind, actions in (("risk", RISK_ACTIONS), ("opportunity", OPPORTUNITY_ACTIONS)):
        picked = 0
        for story in sorted(stories, key=lambda s: -s.score):
            certainty = story.outlook_scores.get(kind, 0)
            if picked == limit:
                break
            if story.outlook != kind or story.topic not in actions or certainty < 0.6:
                continue
            if now - story.last_seen > timedelta(hours=48):
                continue
            wide = len(story.outlets) >= 3
            severity: Severity = "info"
            if kind == "risk":
                severity = "warning" if wide and certainty > 0.75 else "watch"
            outlets = "1 outlet" if len(story.outlets) == 1 else f"{len(story.outlets)} outlets"
            languages = f" in {len(story.languages)} languages" if len(story.languages) > 1 else ""
            chosen.append(
                Insight(
                    id=make_id("insight", story.id),
                    kind=kind,  # type: ignore[arg-type]
                    severity=severity,
                    title=story.title,
                    why=f"{TOPICS[story.topic]}. Reported by {outlets}{languages}.",
                    action=actions[story.topic],
                    districts=story.districts,
                    sectors=SECTORS.get(story.topic, []),
                    evidence=[
                        {"label": h.outlet_name, "url": h.url}
                        for h in {h.outlet: h for h in story.headlines}.values()
                    ][:5],
                    created_at=now,
                )
            )
            picked += 1
    return chosen


def build_insights(
    outlook: RiskOutlook | None, stories: list[Story], signals: list[Signal], now: datetime
) -> list[Insight]:
    found = [
        *(flood_insights(outlook, now) if outlook else []),
        *signal_insights(signals, now),
        *story_insights(stories, now),
    ]
    return sorted(found, key=lambda i: (i.kind != "risk", -RANK[i.severity]))


def conditions(
    outlook: RiskOutlook | None, stories: list[Story], signals: list[Signal], now: datetime
) -> list[dict]:
    """Status of each area of operations, with the reason for it."""
    recent = [s for s in stories if now - s.last_seen <= timedelta(hours=36)]
    result = []
    for name, topics in CONDITIONS.items():
        reasons: list[tuple[int, str]] = []
        risky = [s for s in recent if s.topic in topics and s.outlook == "risk" and _confirmed(s)]
        for story in sorted(risky, key=lambda s: (-len(s.outlets), -s.score))[:1]:
            reasons.append((2 if len(story.outlets) >= 4 else 1, story.title))
        if name == "Weather" and outlook:
            soon = [d for d in outlook.days if (d.date - now.date()).days <= 2]
            counts = Counter(max((d.flood.level, d.landslide.level), key=_level_rank) for d in soon)
            order: tuple[tuple[RiskLevel, int], ...] = (("severe", 3), ("high", 2), ("elevated", 1))
            for level, rank in order:
                if counts[level]:
                    places = {d.district for d in soon if level in (d.flood.level, d.landslide.level)}
                    noun = "district" if len(places) == 1 else "districts"
                    reasons.append((rank, f"{level.title()} flood or landslide risk in {len(places)} {noun}"))
                    break
        kinds = {"Transport": "port", "Economy": "currency", "Weather": "hazard"}
        for signal in signals:
            if signal.kind == kinds.get(name) and RANK[signal.severity] >= 1:
                reasons.append((RANK[signal.severity], signal.title))
        rank, reason = max(reasons, default=(0, "No disruption reported"))
        result.append(
            {
                "name": name,
                "severity": next(k for k, v in RANK.items() if v == rank),
                "reason": reason,
                "reports": sum(s.article_count for s in risky),
            }
        )
    return result


def _confirmed(story: Story) -> bool:
    """One outlet on its own is not enough to change the status of the country."""
    return story.outlook_scores.get("risk", 0) >= 0.55 and len(story.outlets) >= 2


def _level_rank(level: str) -> int:
    return RANK[LEVEL_SEVERITY[level]]


def topic_activity(
    times: list[tuple[datetime, str, str]], now: datetime, days: int = 14
) -> tuple[list[dict], list[Signal]]:
    """Reports per topic and day, and a signal for any topic with an unusual day.

    Feeds go back different distances, so only outlets that cover the whole window count.
    Otherwise the number of outlets, not the news, would drive the trend.
    """
    start = now - timedelta(days=days)
    first_seen: dict[str, datetime] = {}
    for moment, _, outlet in times:
        first_seen[outlet] = min(moment, first_seen.get(outlet, moment))
    steady = {o for o, first in first_seen.items() if first <= start + timedelta(days=1)}
    counts: dict[str, Counter[int]] = defaultdict(Counter)
    for moment, topic, outlet in times:
        age = int((now - moment).total_seconds() // 86400)
        if outlet in steady and 0 <= age < days:
            counts[topic][age] += 1
    activity, spikes = [], []
    for topic, label in TOPICS.items():
        series = [counts[topic][age] for age in range(days - 1, -1, -1)]
        today, past = series[-1], series[:-1]
        expected = sum(past) / len(past)
        chance = poisson_surprise(today, expected)
        activity.append(
            {
                "topic": topic,
                "label": label,
                "series": series,
                "today": today,
                "expected": round(expected, 1),
                "unusual": len(steady) >= 3 and chance < 0.01 and today >= 5,
            }
        )
        if activity[-1]["unusual"] and topic not in ("culture", "world"):
            spikes.append(
                Signal(
                    id=make_id("volume", topic),
                    kind="news_volume",
                    title=f"{label}: {today} reports in 24 hours",
                    detail=f"Usually about {expected:.0f}. Chance of this many by luck: {chance:.1%}.",
                    severity="watch",
                    value=today,
                    expected=round(expected, 1),
                    unit="reports",
                    observed_at=now,
                    source="SLSAW news stream",
                    source_url=f"/stories?topic={topic}",
                )
            )
    return activity, spikes
