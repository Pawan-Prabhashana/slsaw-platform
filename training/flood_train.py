"""Train, evaluate and export the flood and landslide models.

    python -m training.flood_train

Design choices were made on the rolling-origin folds (2004-2011) only. 2012-2014 and the
2025-26 IDMC period are reported as held-out checks.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from slsaw.districts import by_code
from slsaw.ml.flood_features import FEATURES, RAIN_FEATURES, add_percentiles, fit_climatology
from slsaw.ml.flood_risk import risk_level
from training.common import MODELS, PACKAGE_DATA, REPORTS
from training.flood_dataset import build, build_ifs, desinventar_labels, idmc_labels, with_labels

TRAIN_START = "1995-01-01"
FOLDS = [("2004", "2006"), ("2006", "2008"), ("2008", "2010"), ("2010", "2012")]
HOLDOUT = ("2012", "2015")
RECENT_START = "2025-01-10"  # first IDMC record for Sri Lanka in this feed
RECENT_TYPES = {"flood": ["Flood", "Storm"], "landslide": ["Mass Movement"]}
SEEDS = range(5)
# Share of all district-days since 1995 that falls below each alert level.
LEVEL_QUANTILES = {"elevated": 0.90, "high": 0.97, "severe": 0.995}
# The same day must also stand out within its own district.
DISTRICT_QUANTILES = {"elevated": 0.80, "high": 0.92, "severe": 0.98}

PARAMS = {
    "objective": "binary",
    "learning_rate": 0.03,
    "num_leaves": 8,
    "min_child_samples": 200,
    "subsample": 0.7,
    "subsample_freq": 1,
    "colsample_bytree": 0.6,
    "reg_lambda": 20,
    # More rain can never lower the predicted risk.
    "monotone_constraints": [int(name in RAIN_FEATURES) for name in FEATURES],
    "verbose": -1,
}
ROUNDS = 120


def fit(frame: pd.DataFrame) -> list[lgb.Booster]:
    data = lgb.Dataset(frame[FEATURES], frame["y"], free_raw_data=False)
    return [lgb.train({**PARAMS, "seed": seed}, data, ROUNDS) for seed in SEEDS]


def score(models: list[lgb.Booster], frame: pd.DataFrame) -> np.ndarray:
    return np.mean([m.predict(frame[FEATURES]) for m in models], axis=0)


def recall_at(y: np.ndarray, s: np.ndarray, budget: float) -> float:
    """Share of event days caught when alerting on the riskiest `budget` of district-days."""
    cut = np.quantile(s, 1 - budget)
    return float(y[s > cut].sum() / max(y.sum(), 1))


def summary(y: pd.Series, s: np.ndarray, baseline: pd.Series) -> dict:
    y, baseline = y.to_numpy(), baseline.to_numpy()
    out = {"days": len(y), "positives": int(y.sum()), "base_rate": round(float(y.mean()), 5)}
    for name, values in (("model", s), ("rain_3d_baseline", baseline)):
        out[name] = {
            "roc_auc": round(float(roc_auc_score(y, values)), 3),
            "average_precision": round(float(average_precision_score(y, values)), 3),
            "recall_at_5pct_alerts": round(recall_at(y, values, 0.05), 3),
            "recall_at_10pct_alerts": round(recall_at(y, values, 0.10), 3),
        }
    return out


def split(features: pd.DataFrame, labels: pd.DataFrame, start: str, stop: str):
    """Climatology and model only ever see data from before the evaluation window."""
    cut = f"{start}-01-01"
    past = features[features["date"] < cut]
    known = add_percentiles(features, fit_climatology(past))
    train = with_labels(known[(known["date"] >= TRAIN_START) & (known["date"] < cut)], labels)
    test = with_labels(known[(known["date"] >= cut) & (known["date"] < f"{stop}-01-01")], labels)
    return train, test


def train_hazard(
    hazard: str,
    features: pd.DataFrame,
    labels: pd.DataFrame,
    recent: pd.DataFrame,
    forecast_features: pd.DataFrame,
) -> dict:
    labels = labels[labels["hazard"] == hazard]
    folds, held = [], []
    for start, stop in FOLDS:
        train, test = split(features, labels, start, stop)
        s = score(fit(train), test)
        folds.append({"years": f"{start}-{int(stop) - 1}", **summary(test["y"], s, test["rain_3d"])})
        held.append(pd.DataFrame({"y": test["y"], "s": s}))
    train, test = split(features, labels, *HOLDOUT)
    s = score(fit(train), test)
    holdout = {"years": "2012-2014", **summary(test["y"], s, test["rain_3d"])}
    held.append(pd.DataFrame({"y": test["y"], "s": s}))

    # Final model: everything up to 2014.
    inventory = features[features["date"] < "2015-01-01"]
    climatology = fit_climatology(inventory)
    known = add_percentiles(features, climatology)
    train = with_labels(known[(known["date"] >= TRAIN_START) & (known["date"] < "2015-01-01")], labels)
    models = fit(train)

    recent = recent[recent["type"].isin(RECENT_TYPES[hazard])]
    after = with_labels(known[known["date"] >= RECENT_START], recent)
    checks = {"era5": summary(after["y"], score(models, after), after["rain_3d"])}
    ifs = add_percentiles(forecast_features, climatology)
    ifs = with_labels(ifs[ifs["date"] >= RECENT_START], recent)
    checks["ifs"] = summary(ifs["y"], score(models, ifs), ifs["rain_3d"])

    # Calibrate on out-of-time scores, never on the training fit.
    pooled = pd.concat(held)
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(pooled["s"], pooled["y"])
    all_scores = score(models, known)
    levels = {k: float(np.quantile(all_scores, q)) for k, q in LEVEL_QUANTILES.items()}
    scored = known[["district", "date"]].assign(score=all_scores)
    district_levels = {
        code: {k: float(np.quantile(group, q)) for k, q in DISTRICT_QUANTILES.items()}
        for code, group in scored.groupby("district")["score"]
    }

    for i, model in enumerate(models):
        model.save_model(MODELS / "flood" / f"{hazard}_{i}.txt")
    gain = np.mean([m.feature_importance("gain") for m in models], axis=0)
    return {
        "meta": {
            "climatology": climatology,
            "calibration": {
                "x": np.round(iso.X_thresholds_, 6).tolist(),
                "y": np.round(iso.y_thresholds_, 6).tolist(),
            },
            "levels": levels,
            "district_levels": district_levels,
            "base_rate": float(pooled["y"].mean()),
            "ensemble": len(models),
        },
        "report": {
            "rolling_origin": folds,
            "holdout": holdout,
            "recent_2025_26": checks,
            "brier_out_of_time": round(float(brier_score_loss(pooled["y"], iso.predict(pooled["s"]))), 5),
            "importance": dict(
                sorted(
                    zip(FEATURES, np.round(gain / gain.sum(), 3).tolist(), strict=True),
                    key=lambda kv: -kv[1],
                )
            ),
        },
        "scores": scored,
    }


def replay(results: dict[str, dict], features: pd.DataFrame, recent: pd.DataFrame) -> dict:
    """Day-by-day output for Cyclone Ditwah, which no training data covers."""
    window = pd.date_range("2025-11-20", "2025-12-03")
    displaced = recent[(recent["date"] >= "2025-11-20") & (recent["date"] <= "2025-12-10")]
    # IDMC repeats totals under several headings; the largest single figure is the safest read.
    per_district = displaced.groupby("district")["displaced"].max()
    days = []
    for day in window:
        rows = []
        for code in by_code():
            row = {"district": code}
            rain = features[(features["district"] == code) & (features["date"] == day)].iloc[0]
            row["rain_mm"] = round(float(rain["rain_1d"]), 1)
            for hazard, result in results.items():
                s = result["scores"]
                value = float(s[(s["district"] == code) & (s["date"] == day)]["score"].iloc[0])
                row[hazard] = risk_level(result["meta"], code, value)
            rows.append(row)
        days.append({"date": day.date().isoformat(), "districts": rows})
    return {
        "title": "Cyclone Ditwah, November 2025",
        "note": (
            "Model trained on 1995-2014 only, driven by ERA5 observed-rain estimates. This shows "
            "what the model makes of the rain that fell, not what a forecast said at the time."
        ),
        "displaced": {k: int(v) for k, v in per_district.items()},
        "days": days,
    }


def main() -> None:
    (MODELS / "flood").mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    features, labels, recent = build(), desinventar_labels(), idmc_labels()
    forecast_features = build_ifs()
    results = {
        hazard: train_hazard(hazard, features, labels, recent, forecast_features)
        for hazard in ("flood", "landslide")
    }
    trained = datetime.now(UTC).isoformat(timespec="seconds")
    meta = {
        "version": "flood-1.0",
        "trained_at": trained,
        "features": FEATURES,
        "hazards": {k: v["meta"] for k, v in results.items()},
    }
    (MODELS / "flood" / "meta.json").write_text(json.dumps(meta, separators=(",", ":")))
    report = {"version": "flood-1.0", "trained_at": trained, **{k: v["report"] for k, v in results.items()}}
    (REPORTS / "flood_metrics.json").write_text(json.dumps(report, indent=2))
    (PACKAGE_DATA / "replay_ditwah.json").write_text(
        json.dumps(replay(results, features, recent), separators=(",", ":"))
    )
    for hazard in results:
        block = report[hazard]
        print(hazard)
        for row in [
            *block["rolling_origin"],
            block["holdout"],
            block["recent_2025_26"]["era5"],
            block["recent_2025_26"]["ifs"],
        ]:
            print("  ", row)
        print("  ", block["importance"])


if __name__ == "__main__":
    main()
