"""Draw the figures used in docs/models.md.

python -m training.figures
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from slsaw.districts import all_districts
from training.common import ROOT
from training.flood_dataset import build, desinventar_labels, idmc_labels, with_labels
from training.flood_train import (
    FOLDS,
    HOLDOUT,
    RECENT_START,
    RECENT_TYPES,
    TRAIN_START,
    add_percentiles,
    fit,
    fit_climatology,
    score,
    split,
)

INK, SOFT, MODEL, BASE = "#1c2b33", "#50626c", "#a3145f", "#14708f"
OUT = ROOT / "docs" / "images"

plt.rcParams.update(
    {
        "font.size": 10,
        "axes.edgecolor": SOFT,
        "axes.labelcolor": INK,
        "text.color": INK,
        "xtick.color": SOFT,
        "ytick.color": SOFT,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 160,
    }
)


def capture_curve(y: np.ndarray, s: np.ndarray, budgets: np.ndarray) -> np.ndarray:
    ranked = y[np.argsort(-s, kind="stable")]
    caught = np.concatenate([[0], np.cumsum(ranked)]) / max(y.sum(), 1)
    return np.interp(budgets * len(y), np.arange(len(caught)), caught)


def recall_figure(features: pd.DataFrame) -> pd.DataFrame:
    """Pooled out-of-time recall against the share of days on alert. Returns recent flood scores."""
    budgets = np.linspace(0, 0.3, 121)
    labels, recent = desinventar_labels(), idmc_labels()
    figure, axes = plt.subplots(1, 3, figsize=(10.5, 3.6), sharey=True)
    known = add_percentiles(features, fit_climatology(features[features["date"] < "2015-01-01"]))
    kept = pd.DataFrame()
    panels = []
    for hazard in ("flood", "landslide"):
        wanted = labels[labels["hazard"] == hazard]
        parts = []
        for start, stop in (*FOLDS, HOLDOUT):
            train, test = split(features, wanted, start, stop)
            s = score(fit(train), test)
            # Rank inside each period, so periods with more reporting do not dominate.
            parts.append(
                pd.DataFrame(
                    {
                        "y": test["y"].to_numpy(),
                        "s": pd.Series(s).rank(pct=True),
                        "b": test["rain_3d"].rank(pct=True).to_numpy(),
                    }
                )
            )
        panels.append((f"{hazard.title()}s, 2004-2014", pd.concat(parts)))
        if hazard == "flood":
            past = known[(known["date"] >= TRAIN_START) & (known["date"] < "2015-01-01")]
            events = recent[recent["type"].isin(RECENT_TYPES[hazard])]
            after = with_labels(known[known["date"] >= RECENT_START], events)
            s = score(fit(with_labels(past, wanted)), after)
            kept = after.assign(score=s)
    panels.insert(
        1, ("Floods, 2025-2026", pd.DataFrame({"y": kept["y"], "s": kept["score"], "b": kept["rain_3d"]}))
    )
    for axis, (title, data) in zip(axes, panels, strict=True):
        y = data["y"].to_numpy()
        axis.plot(budgets, capture_curve(y, data["s"].to_numpy(), budgets), color=MODEL, lw=2, label="Model")
        axis.plot(
            budgets,
            capture_curve(y, data["b"].to_numpy(), budgets),
            color=BASE,
            lw=2,
            label="3-day rain only",
        )
        axis.plot(budgets, budgets, color=SOFT, lw=1, ls=(0, (6, 4)), label="Chance")
        axis.set_title(f"{title} ({int(y.sum())} event days)", loc="left", fontsize=10)
        axis.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
        axis.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
        axis.set_xlim(0, 0.3)
        axis.set_ylim(0, 1)
        axis.grid(axis="y", color="#e1e8eb", lw=0.8)
        axis.set_axisbelow(True)
    axes[0].set_ylabel("Event days caught")
    axes[1].set_xlabel("Share of district-days on alert")
    axes[0].legend(frameon=False, loc="upper left")
    figure.tight_layout()
    figure.savefig(OUT / "recall.png")
    return kept


def ditwah_figure(recent: pd.DataFrame) -> None:
    window = recent[(recent["date"] >= "2025-11-10") & (recent["date"] <= "2025-12-10")]
    national = window.groupby("date")
    figure, (top, bottom) = plt.subplots(2, 1, figsize=(8, 4.4), sharex=True, height_ratios=[1, 1.2])
    rain = national["rain_1d"].mean()
    top.bar(rain.index, rain, color=BASE, width=0.8)
    top.set_ylabel("Rain, mm")
    top.set_title("Cyclone Ditwah: island-average rain, and model score by district", loc="left", fontsize=10)
    wide = window.pivot(index="date", columns="district", values="score")[[d.code for d in all_districts()]]
    bottom.plot(wide.index, wide, color=MODEL, alpha=0.25, lw=1)
    bottom.plot(wide.index, wide.median(axis=1), color=MODEL, lw=2.4, label="Median district")
    bottom.set_ylabel("Flood model score")
    bottom.legend(frameon=False, loc="upper left")
    bottom.set_xticks(pd.date_range("2025-11-10", "2025-12-10", freq="5D"))
    bottom.xaxis.set_major_formatter(lambda v, _: pd.Timestamp(v, unit="D").strftime("%d %b").lstrip("0"))
    figure.tight_layout()
    figure.savefig(OUT / "ditwah.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ditwah_figure(recall_figure(build()))


if __name__ == "__main__":
    main()
