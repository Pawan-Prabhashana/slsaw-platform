"""District-day dataset: ERA5 rainfall joined to officially reported floods and landslides.

Labels for training come from the DesInventar inventory kept by Sri Lanka's Disaster
Management Centre (1974-2014). Labels for the independent 2025-26 check come from IDMC
displacement records. The two sources never mix.
"""

from __future__ import annotations

import re

import pandas as pd

from slsaw.districts import all_districts
from slsaw.ingestion.rainfall import ERA5, IFS, district_daily, read_steps, to_daily
from slsaw.ml.flood_features import base_features
from training.common import PROCESSED, RAW, download

HDX = "https://data.humdata.org/dataset"
DESINVENTAR = (
    f"{HDX}/08c9ca36-8b95-4361-abf1-ce21bfc49184/resource/"
    "4cb4bd14-e5ba-4443-af23-948bfb05f479/download/di_report-srilanka.xls"
)
IDMC = (
    f"{HDX}/818e2637-9117-4055-b012-7bb6dd395c91/resource/"
    "87674a48-137e-47c4-8360-414e1014afdb/download/lka_idmc_idu_events.csv"
)
FLOOD_EVENTS = {"FLOOD", "URBAN FLOOD", "CYCLONE & FLOOD"}
LANDSLIDE_EVENTS = {"LANDSLIDE", "EARTH SLIP", "CUTTING FAILURE", "ROCK FALL"}
IMPACT_COLUMNS = [
    "Deaths",
    "Missing",
    "Houses Destroyed",
    "Houses Damaged",
    "Victims",
    "Affected",
    "Evacuated",
    "Relocated",
]


def rainfall_frame(product: dict, start: str, end: str, name: str) -> pd.DataFrame:
    path = PROCESSED / f"rain_{name}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    steps = read_steps(product, pd.Timestamp(start), pd.Timestamp(end), workers=12)
    frame = district_daily(to_daily(steps, product["step_hours"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)
    return frame


def desinventar_labels(significant_only: bool = True) -> pd.DataFrame:
    """One row per district, day and hazard. The .xls on HDX is really tab-separated text.

    The inventory logs everything down to a single wet garden, and how much gets logged varies
    a lot by year. ``significant_only`` keeps days with a death, at least five houses damaged
    or at least fifty people affected in the district, which is what a business would act on.
    """
    raw = pd.read_csv(
        download(DESINVENTAR, RAW / "desinventar_lka.tsv"),
        sep="\t",
        encoding="latin-1",
        low_memory=False,
        index_col=False,
    )
    raw["date"] = pd.to_datetime(raw["Date (YMD)"], format="%d/%m/%Y", errors="coerce")
    codes = {d.desinventar: d.code for d in all_districts()}
    raw["district"] = raw["Code District"].map(codes)
    raw["hazard"] = None
    raw.loc[raw["Event"].isin(FLOOD_EVENTS), "hazard"] = "flood"
    raw.loc[raw["Event"].isin(LANDSLIDE_EVENTS), "hazard"] = "landslide"
    kept = raw.dropna(subset=["date", "district", "hazard"]).copy()
    kept[IMPACT_COLUMNS] = kept[IMPACT_COLUMNS].apply(pd.to_numeric, errors="coerce").fillna(0)
    days = kept.groupby(["district", "date", "hazard"])[IMPACT_COLUMNS].sum().reset_index()
    if significant_only:
        casualties = days["Deaths"] + days["Missing"]
        houses = days["Houses Destroyed"] + days["Houses Damaged"]
        people = days[["Victims", "Affected", "Evacuated", "Relocated"]].max(axis=1)
        days = days[(casualties > 0) | (houses >= 5) | (people >= 50)]
    return days[["district", "date", "hazard"]].reset_index(drop=True)


def idmc_labels() -> pd.DataFrame:
    raw = pd.read_csv(download(IDMC, RAW / "idmc_idu_lka.csv"))
    raw = raw[raw["type"].isin(["Flood", "Storm", "Mass Movement"])]
    names = {d.name.lower(): d.code for d in all_districts()}
    pattern = re.compile("|".join(sorted(names, key=len, reverse=True)))
    rows = []
    for record in raw.itertuples():
        text = f"{record.locations_name} {record.event_name}".lower()
        for match in set(pattern.findall(text)):
            rows.append(
                {
                    "district": names[match],
                    "date": pd.Timestamp(record.displacement_start_date),
                    "type": record.type,
                    "displaced": int(record.figure),
                }
            )
    return pd.DataFrame(rows).drop_duplicates()


def with_labels(features: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Mark a district-day positive if an event is reported that day or the next.

    Reports are often logged the morning after the rain, hence the one-day tolerance.
    """
    keys = pd.concat([labels, labels.assign(date=labels["date"] - pd.Timedelta(days=1))])
    keys = keys[["district", "date"]].drop_duplicates().assign(y=1)
    merged = features.merge(keys, on=["district", "date"], how="left")
    merged["y"] = merged["y"].fillna(0).astype(int)
    return merged


def build() -> pd.DataFrame:
    path = PROCESSED / "flood_features_era5.parquet"
    if path.exists():
        return pd.read_parquet(path)
    rain = rainfall_frame(ERA5, "1995-01-01", "2026-12-18", "era5").dropna()
    frame = base_features(rain).dropna().reset_index(drop=True)
    frame.to_parquet(path, index=False)
    return frame


def build_ifs() -> pd.DataFrame:
    """Same features from the operational forecast model, to measure train/serve skew."""
    rain = rainfall_frame(IFS, "2024-02-10", "2026-12-22", "ifs").dropna()
    return base_features(rain).dropna().reset_index(drop=True)


if __name__ == "__main__":
    data = build()
    labels = desinventar_labels()
    print(data.shape, data["date"].min().date(), data["date"].max().date())
    print(labels.groupby([labels["date"].dt.year, "hazard"]).size().unstack().tail(16))
    print(idmc_labels().groupby("type").size())
