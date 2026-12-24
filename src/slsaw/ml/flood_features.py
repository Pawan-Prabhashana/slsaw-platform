"""Features for the district hazard model. Used unchanged for training and serving."""

from __future__ import annotations

import numpy as np
import pandas as pd

from slsaw.districts import all_districts, by_code

RAIN_FEATURES = [
    "rain_1d",
    "rain_max_1d",
    "rain_2d",
    "rain_3d",
    "rain_7d",
    "rain_14d",
    "rain_30d",
    "wetness_index",
    "rain_1d_pct",
    "rain_3d_pct",
    "rain_30d_pct",
    "neighbour_rain_2d",
    "national_rain_1d",
]
CONTEXT_FEATURES = [
    "season_sin",
    "season_cos",
    "population_density",
    "lat",
    "lon",
]
FEATURES = RAIN_FEATURES + CONTEXT_FEATURES
MIN_HISTORY_DAYS = 30

LABELS = {
    "rain_1d": "Rain that day",
    "rain_max_1d": "Rain that day, wettest cell",
    "rain_2d": "Rain over 2 days",
    "rain_3d": "Rain over 3 days",
    "rain_7d": "Rain over 7 days",
    "rain_14d": "Rain over 14 days",
    "rain_30d": "Rain over 30 days",
    "wetness_index": "Ground already wet",
    "rain_1d_pct": "Unusual daily rain for this district",
    "rain_3d_pct": "Unusual 3-day rain for this district",
    "rain_30d_pct": "Unusually wet month for this district",
    "neighbour_rain_2d": "Rain in neighbouring districts",
    "national_rain_1d": "Island-wide rain",
    "season_sin": "Time of year",
    "season_cos": "Time of year",
    "population_density": "Population density",
    "lat": "Location",
    "lon": "Location",
}


def _antecedent_index(rain: np.ndarray, decay: float = 0.9) -> np.ndarray:
    """Exponentially decayed rainfall up to, but not including, each day."""
    out = np.zeros_like(rain)
    for i in range(1, len(rain)):
        out[i] = decay * (out[i - 1] + rain[i - 1])
    return out


def fit_climatology(features: pd.DataFrame, points: int = 201) -> dict[str, dict[str, list[float]]]:
    """Per-district quantile curves used to express rainfall as 'how unusual here'."""
    grid = np.linspace(0, 1, points)
    return {
        code: {
            column: np.round(np.quantile(group[column].dropna(), grid), 3).tolist()
            for column in ("rain_1d", "rain_3d", "rain_30d")
        }
        for code, group in features.groupby("district")
    }


def base_features(rain: pd.DataFrame) -> pd.DataFrame:
    """Rolling rainfall features from long-format district rainfall."""
    parts = []
    for code, group in rain.groupby("district"):
        group = group.sort_values("date").reset_index(drop=True)
        r = group["rain_mean"].fillna(0.0)
        parts.append(
            pd.DataFrame(
                {
                    "district": code,
                    "date": group["date"],
                    "rain_1d": r,
                    "rain_max_1d": group["rain_max"].fillna(0.0),
                    **{f"rain_{n}d": r.rolling(n, min_periods=n).sum() for n in (2, 3, 7, 14, 30)},
                    "wetness_index": _antecedent_index(r.to_numpy(dtype="float64")),
                }
            )
        )
    frame = pd.concat(parts, ignore_index=True)

    wide = frame.pivot(index="date", columns="district", values="rain_2d")
    neighbour = pd.DataFrame(
        {d.code: wide[list(d.neighbours)].mean(axis=1) for d in all_districts() if d.neighbours}
    )
    frame = frame.merge(
        neighbour.rename_axis("date")
        .reset_index()
        .melt("date", var_name="district", value_name="neighbour_rain_2d"),
        on=["district", "date"],
        how="left",
    )
    frame["national_rain_1d"] = frame.groupby("date")["rain_1d"].transform("mean")

    angle = 2 * np.pi * frame["date"].dt.day_of_year / 365.25
    frame["season_sin"], frame["season_cos"] = np.sin(angle), np.cos(angle)
    info = by_code()
    frame["population_density"] = frame["district"].map(
        {c: d.population / d.area_km2 for c, d in info.items()}
    )
    frame["lat"] = frame["district"].map({c: d.lat for c, d in info.items()})
    frame["lon"] = frame["district"].map({c: d.lon for c, d in info.items()})
    return frame


def add_percentiles(frame: pd.DataFrame, climatology: dict) -> pd.DataFrame:
    frame = frame.copy()
    for column in ("rain_1d", "rain_3d", "rain_30d"):
        result = np.zeros(len(frame))
        for code, rows in frame.groupby("district").indices.items():
            curve = np.asarray(climatology[code][column])
            grid = np.linspace(0, 1, len(curve))
            # Dry days give repeated zeros in the curve; interp needs increasing x.
            x, first = np.unique(curve, return_index=True)
            result[rows] = np.interp(frame[column].to_numpy()[rows], x, grid[first])
        frame[f"{column}_pct"] = result
    return frame
