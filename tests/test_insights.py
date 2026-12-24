from datetime import timedelta

import numpy as np
import pytest

from slsaw.ml.stories import StoryBook
from slsaw.schema import DistrictDay, HazardRisk, RiskOutlook, Signal, utcnow
from slsaw.services.insights import build_insights, conditions, topic_activity

NOW = utcnow()


def risk(level="low"):
    return HazardRisk(
        level=level, probability=0.1, times_usual=5, drivers=[{"label": "Rain over 3 days", "effect": 1}]
    )


def outlook(**flood):
    today = NOW.date()
    return RiskOutlook(
        generated_at=NOW,
        model_version="t",
        observed_until=today,
        days=[
            DistrictDay(
                district=code,
                date=today,
                rain_mm=80,
                is_forecast=False,
                flood=risk(flood.get(code, "low")),
                landslide=risk(),
            )
            for code in ("LK11", "LK91", "LK13")
        ],
    )


@pytest.fixture
def story(article):
    def make(title="Rail strike begins", outlets=2, certainty=0.8, topic="transport", outlook="risk"):
        scores = {"risk": 0.1, "neutral": 0.1, "opportunity": 0.1} | {outlook: certainty}
        item = article(title, topic=topic, outlook=outlook, outlook_scores=scores)
        made = StoryBook().assign(item, np.array(item.vector))
        made.outlets = [f"o{i}" for i in range(outlets)]
        return made

    return make


def test_quiet_day_has_no_insights():
    assert build_insights(outlook(), [], [], NOW) == []
    assert {c["severity"] for c in conditions(outlook(), [], [], NOW)} == {"info"}


def test_flood_insight_names_the_worst_district_first():
    (found,) = build_insights(outlook(LK91="severe", LK13="high"), [], [], NOW)
    assert found.severity == "critical"
    assert found.districts == ["LK91", "LK13"]
    assert "Ratnapura and 1 other district" in found.title
    assert "80 mm" in found.why


def test_one_outlet_does_not_change_conditions(story):
    def transport(s):
        return next(c for c in conditions(None, [s], [], NOW) if c["name"] == "Transport")

    assert transport(story(outlets=1))["severity"] == "info"
    assert transport(story(outlets=2))["severity"] == "watch"
    assert transport(story(outlets=4))["severity"] == "warning"


def test_opportunities_come_after_risks(story):
    found = build_insights(
        None, [story("Exports hit record", topic="economy", outlook="opportunity"), story()], [], NOW
    )
    assert [i.kind for i in found] == ["risk", "opportunity"]


def test_sport_never_becomes_an_insight(story):
    assert build_insights(None, [story("Team loses final", topic="culture")], [], NOW) == []


def test_ordinary_signals_stay_out():
    signal = Signal(
        id="p",
        kind="port",
        title="Colombo port",
        detail="",
        severity="info",
        observed_at=NOW,
        source="s",
        source_url="u",
    )
    assert build_insights(None, [], [signal], NOW) == []
    signal.severity = "warning"
    assert len(build_insights(None, [], [signal], NOW)) == 1


def test_activity_ignores_outlets_with_short_history():
    steady = [
        (NOW - timedelta(days=d, hours=1), "energy", outlet) for d in range(14) for outlet in ("a", "b", "c")
    ]
    newcomer = [(NOW - timedelta(minutes=i), "energy", "new") for i in range(50)]
    activity, spikes = topic_activity(steady + newcomer, NOW)
    energy = next(a for a in activity if a["topic"] == "energy")
    assert energy["today"] == 3
    assert spikes == []


def test_real_spike_is_reported():
    steady = [
        (NOW - timedelta(days=d, hours=1), "energy", outlet) for d in range(14) for outlet in ("a", "b", "c")
    ]
    burst = [(NOW - timedelta(minutes=i), "energy", "a") for i in range(30)]
    _, spikes = topic_activity(steady + burst, NOW)
    assert [s.title for s in spikes] == ["Power, fuel and water: 33 reports in 24 hours"]
