import json
from datetime import date, timedelta
from importlib.resources import files
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from slsaw.districts import all_districts, by_code
from slsaw.ingestion.rainfall import LATS, LONS, district_daily, to_daily
from slsaw.ml.flood_features import base_features
from slsaw.ml.flood_risk import FloodRiskModel, risk_level

MODELS = Path(__file__).resolve().parents[1] / "models" / "flood"
TODAY = date(2026, 6, 15)


def rainfall(before: float, after: float) -> pd.DataFrame:
    """45 days of `before` mm, then a week of `after` mm, everywhere."""
    days = pd.date_range(TODAY - timedelta(days=45), TODAY + timedelta(days=6))
    rows = [
        {
            "district": d.code,
            "date": day,
            "rain_mean": after if day.date() >= TODAY else before,
            "rain_max": (after if day.date() >= TODAY else before) * 1.3,
            "source": "ifs" if day.date() >= TODAY else "era5",
        }
        for d in all_districts()
        for day in days
    ]
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def model() -> FloodRiskModel:
    return FloodRiskModel(MODELS)


def test_reference_data_is_complete():
    assert len(all_districts()) == 25
    for district in all_districts():
        assert sum(w for *_, w in district.cells) == pytest.approx(1, abs=0.01)
        assert set(district.neighbours) <= set(by_code())
        assert all(lat in LATS and lon in LONS for lat, lon, _ in district.cells)


def test_covers_every_district_for_the_week(model):
    outlook = model.outlook(rainfall(4, 4), TODAY)
    assert len(outlook.days) == 25 * 7
    assert {d.district for d in outlook.days} == set(by_code())
    assert not next(d for d in outlook.days if d.date == TODAY).is_forecast


def test_more_rain_never_lowers_flood_risk(model):
    """Guaranteed by monotone constraints; this guards the feature code around them."""
    previous = None
    for rain in (0, 5, 20, 60, 150):
        days = model.outlook(rainfall(3, rain), TODAY).days
        current = np.array([d.flood.probability for d in days])
        if previous is not None:
            assert (current >= previous - 1e-9).all()
        previous = current


def test_extreme_rain_raises_the_alarm_and_drought_does_not(model):
    wet = model.outlook(rainfall(15, 180), TODAY).days
    dry = model.outlook(rainfall(0, 0), TODAY).days
    assert all(d.flood.level in ("high", "severe") for d in wet if d.date > TODAY)
    assert all(d.flood.level == "low" for d in dry)


def test_drivers_name_causes_not_places(model):
    labels = {
        driver.label
        for d in model.outlook(rainfall(10, 100), TODAY).days
        for driver in (*d.flood.drivers, *d.landslide.drivers)
    }
    assert labels
    assert not labels & {"Location", "Population density", "Time of year"}


def test_short_history_is_refused(model):
    short = rainfall(4, 4)
    short = short[short["date"] >= pd.Timestamp(TODAY - timedelta(days=10))]
    with pytest.raises(ValueError, match="30 days"):
        model.outlook(short, TODAY)


def test_level_needs_both_cuts():
    info = {
        "levels": {"elevated": 0.1, "high": 0.2, "severe": 0.3},
        "district_levels": {"LK21": {"elevated": 0.2, "high": 0.4, "severe": 0.6}},
    }
    assert risk_level(info, "LK21", 0.35) == "elevated"  # severe for the island, ordinary for Kandy
    assert risk_level(info, "LK21", 0.7) == "severe"
    assert risk_level(info, "LK21", 0.05) == "low"


def test_rolling_sums_and_wetness():
    features = base_features(rainfall(2, 10)).dropna()
    first = features[(features["district"] == "LK11") & (features["date"] == pd.Timestamp(TODAY))].iloc[0]
    assert first["rain_1d"] == 10
    assert first["rain_3d"] == 14
    assert first["rain_30d"] == 68
    # The index looks back only, so a wet day today must not appear in it yet.
    assert first["wetness_index"] == pytest.approx(2 * 0.9 / 0.1, rel=0.02)


def test_days_follow_sri_lankan_time_and_gaps_stay_empty():
    index = pd.date_range("2026-01-01", "2026-01-03 23:00", freq="h")
    columns = pd.MultiIndex.from_product([LATS, LONS])
    steps = pd.DataFrame(0.0, index=index, columns=columns)
    # The hour ending 19:00 UTC on 1 January is 00:00 to 00:30 on 2 January in Colombo.
    steps.loc["2026-01-01 19:00"] = 5.0
    daily = to_daily(steps, 1)
    assert daily.loc["2026-01-02"].iloc[0] == 5
    steps.loc["2026-01-02 10:00"] = np.nan
    assert to_daily(steps, 1).loc["2026-01-02"].isna().all()
    assert set(district_daily(daily)["district"]) == set(by_code())


def test_ditwah_replay_flags_the_cyclone():
    replay = json.loads(files("slsaw.data").joinpath("replay_ditwah.json").read_text())
    frame = {d["date"]: d["districts"] for d in replay["days"]}
    alerted = [d for d in frame["2025-11-27"] if d["flood"] in ("high", "severe")]
    assert len(alerted) == 25
    assert sum(d["flood"] in ("high", "severe") for d in frame["2025-12-02"]) == 0
