"""Serve the flood and landslide models on live rainfall."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from slsaw.ml.flood_features import LABELS, MIN_HISTORY_DAYS, add_percentiles, base_features
from slsaw.schema import DistrictDay, Driver, HazardRisk, RiskLevel, RiskOutlook, utcnow

HAZARDS = ("flood", "landslide")
# True of the place whatever the weather, so not worth showing as a cause.
FIXED = {"Location", "Population density", "Time of year"}


def risk_level(info: dict, district: str, score: float) -> RiskLevel:
    """A level must be reached twice: against the whole island and against the district itself.

    With the island-wide cut alone, hill districts sat at 'high' landslide risk one day in six.
    """
    order: tuple[RiskLevel, ...] = ("severe", "high", "elevated")
    for name in order:
        if score >= info["levels"][name] and score >= info["district_levels"][district][name]:
            return name
    return "low"


class FloodRiskModel:
    def __init__(self, directory: Path) -> None:
        self.meta = json.loads((directory / "meta.json").read_text())
        self.version: str = self.meta["version"]
        self.features: list[str] = self.meta["features"]
        self._models = {
            hazard: [
                lgb.Booster(model_file=str(directory / f"{hazard}_{i}.txt"))
                for i in range(self.meta["hazards"][hazard]["ensemble"])
            ]
            for hazard in HAZARDS
        }

    def outlook(self, rain: pd.DataFrame, today: date) -> RiskOutlook:
        """Score today and every forecast day after it."""
        frame = base_features(rain[["district", "date", "rain_mean", "rain_max"]])
        if frame["date"].nunique() < MIN_HISTORY_DAYS:
            raise ValueError(f"need at least {MIN_HISTORY_DAYS} days of rainfall history")
        frame = frame[frame["date"] >= pd.Timestamp(today)].dropna().reset_index(drop=True)
        if frame.empty:
            raise ValueError("no rainfall forecast available from today onwards")

        results = {hazard: self._score(hazard, frame) for hazard in HAZARDS}
        observed = rain.loc[rain["source"] == "era5", "date"].max().date()
        dates = [moment.date() for moment in pd.DatetimeIndex(frame["date"])]
        days = [
            DistrictDay(
                district=district,
                date=day,
                rain_mm=round(mm, 1),
                is_forecast=day > today,
                flood=flood,
                landslide=landslide,
            )
            for district, day, mm, flood, landslide in zip(
                frame["district"].tolist(),
                dates,
                frame["rain_1d"].tolist(),
                results["flood"],
                results["landslide"],
                strict=True,
            )
        ]
        return RiskOutlook(
            generated_at=utcnow(), model_version=self.version, observed_until=observed, days=days
        )

    def _score(self, hazard: str, frame: pd.DataFrame) -> list[HazardRisk]:
        info = self.meta["hazards"][hazard]
        x = add_percentiles(frame, info["climatology"])[self.features]
        districts = frame["district"].tolist()
        raw = np.mean([m.predict(x) for m in self._models[hazard]], axis=0)
        effects = np.mean([m.predict(x, pred_contrib=True) for m in self._models[hazard]], axis=0)
        probability = np.interp(raw, info["calibration"]["x"], info["calibration"]["y"])
        return [
            HazardRisk(
                level=risk_level(info, districts[i], float(raw[i])),
                probability=round(float(probability[i]), 4),
                times_usual=round(float(probability[i]) / info["base_rate"], 1),
                drivers=self._drivers(effects[i, :-1]),
            )
            for i in range(len(frame))
        ]

    def _drivers(self, effects: np.ndarray, top: int = 3) -> list[Driver]:
        """Largest upward contributions, with features that share a label added together."""
        totals: dict[str, float] = {}
        for name, value in zip(self.features, effects, strict=True):
            totals[LABELS[name]] = totals.get(LABELS[name], 0.0) + float(value)
        for label in FIXED:
            totals.pop(label, None)
        ranked = sorted(totals.items(), key=lambda pair: -pair[1])[:top]
        return [Driver(label=label, effect=round(value, 3)) for label, value in ranked if value > 0]
