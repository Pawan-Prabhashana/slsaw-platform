"""Rainfall over Sri Lanka from the Open-Meteo open-data bucket on AWS.

Two ECMWF products on the same 0.25 degree grid:

* ``copernicus_era5``  - reanalysis, 1940 to about six days ago
* ``ecmwf_ifs025``     - operational forecast, recent past to several days ahead

Reading the bucket directly needs no API key and has no request quota, and it means the
flood model is trained and served through the same code path.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

from slsaw.districts import District, all_districts

logger = logging.getLogger(__name__)

BUCKET = "openmeteo/data"
LATS = np.arange(5.75, 10.01, 0.25)
LONS = np.arange(79.5, 82.01, 0.25)
LOCAL_OFFSET = pd.Timedelta(hours=5, minutes=30)

ERA5: dict[str, Any] = {"model": "copernicus_era5", "step_hours": 1, "chunk_steps": 504, "first_chunk": 904}
IFS: dict[str, Any] = {"model": "ecmwf_ifs025", "step_hours": 3, "chunk_steps": 104, "first_chunk": 1519}


def _read_box(path: str) -> np.ndarray | None:
    import omfiles
    import s3fs

    fs = s3fs.S3FileSystem(anon=True, config_kwargs={"retries": {"max_attempts": 5}})
    try:
        reader = omfiles.OmFileReader.from_fsspec(fs, path)
    except FileNotFoundError:
        return None
    row = round((LATS[0] + 90) * 4)
    col = round((LONS[0] + 180) * 4)
    if len(reader.shape) == 2:  # older files flatten the grid to (location, time)
        width = 1440
        rows = [
            reader[(row + i) * width + col : (row + i) * width + col + len(LONS), :] for i in range(len(LATS))
        ]
        return np.stack(rows).astype("float32")
    return reader[row : row + len(LATS), col : col + len(LONS), :].astype("float32")


def read_steps(product: dict, start: datetime, end: datetime, workers: int = 8) -> pd.DataFrame:
    """Precipitation per model step (mm), indexed by UTC step end, one column per grid cell."""
    step = pd.Timedelta(hours=product["step_hours"])
    span = product["chunk_steps"] * step
    epoch = pd.Timestamp(0)
    first, last = pd.Timestamp(start), pd.Timestamp(end)

    jobs: list[tuple[str, pd.Timestamp]] = []
    first_chunk_start = epoch + product["first_chunk"] * span
    if product is ERA5 and first < first_chunk_start:
        for year in range(first.year, min(last.year, 2021) + 1):
            jobs.append((f"year_{year}", pd.Timestamp(year, 1, 1)))
    chunk = max(int((first - epoch) / span), product["first_chunk"])
    while epoch + chunk * span <= last:
        jobs.append((f"chunk_{chunk}", epoch + chunk * span))
        chunk += 1

    root = f"{BUCKET}/{product['model']}/precipitation"
    with ThreadPoolExecutor(workers) as pool:
        boxes = list(pool.map(lambda job: _read_box(f"{root}/{job[0]}.om"), jobs))

    index = pd.date_range(first.floor("D"), last.ceil("D"), freq=step)
    values = np.full((len(LATS) * len(LONS), len(index)), np.nan, dtype="float32")
    for (_, origin), box in zip(jobs, boxes, strict=True):
        if box is None:
            continue
        flat = box.reshape(-1, box.shape[2])
        offset = int((origin - index[0]) / step)
        lo, hi = max(offset, 0), min(offset + flat.shape[1], len(index))
        if hi <= lo:
            continue
        block = flat[:, lo - offset : hi - offset]
        target = values[:, lo:hi]
        target[~np.isnan(block)] = block[~np.isnan(block)]
    columns = pd.MultiIndex.from_product([LATS, LONS], names=["lat", "lon"])
    return pd.DataFrame(values.T, index=index, columns=columns)


def to_daily(steps: pd.DataFrame, step_hours: int) -> pd.DataFrame:
    """Sum steps into Sri Lankan calendar days. Days with missing steps become NaN."""
    local = steps.copy()
    # A step labelled T covers the interval ending at T; shift by half a step to its middle.
    local.index = local.index + LOCAL_OFFSET - pd.Timedelta(hours=step_hours / 2)
    grouped = local.groupby(local.index.normalize())
    daily = grouped.sum(min_count=1)
    return daily[grouped.size() == 24 // step_hours].where(
        grouped.count()[grouped.size() == 24 // step_hours] == 24 // step_hours
    )


def district_daily(daily: pd.DataFrame) -> pd.DataFrame:
    """Area-weighted mean and wettest-cell rainfall per district and day (long format)."""
    frames = []
    for district in all_districts():
        frames.append(_district_series(daily, district))
    return pd.concat(frames, ignore_index=True)


def _district_series(daily: pd.DataFrame, district: District) -> pd.DataFrame:
    cells = [(lat, lon) for lat, lon, _ in district.cells]
    weights = np.array([w for _, _, w in district.cells], dtype="float32")
    block = daily[cells].to_numpy()
    return pd.DataFrame(
        {
            "district": district.code,
            "date": daily.index,
            "rain_mean": block @ weights,
            "rain_max": block.max(axis=1),
        }
    )


def recent_and_forecast(today: date, history_days: int = 45, ahead_days: int = 6) -> pd.DataFrame:
    """Reanalysis for the past, the latest forecast from where the reanalysis stops."""
    start = datetime.combine(today - timedelta(days=history_days + 2), datetime.min.time())
    end = datetime.combine(today + timedelta(days=ahead_days + 1), datetime.min.time())
    past = district_daily(to_daily(read_steps(ERA5, start, end), ERA5["step_hours"]))
    forecast = district_daily(to_daily(read_steps(IFS, start, end), IFS["step_hours"]))
    past["source"], forecast["source"] = "era5", "ifs"
    past, forecast = past.dropna(), forecast.dropna()
    last_past = past["date"].max()
    merged = pd.concat([past, forecast[forecast["date"] > last_past]], ignore_index=True)
    logger.info("rainfall: reanalysis to %s, forecast to %s", last_past.date(), merged["date"].max().date())
    return merged.sort_values(["district", "date"], ignore_index=True)
