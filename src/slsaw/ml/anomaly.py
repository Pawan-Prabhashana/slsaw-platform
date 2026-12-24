"""Small, explainable anomaly checks for short daily series."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from slsaw.schema import Severity


@dataclass(frozen=True)
class Anomaly:
    value: float
    expected: float
    z: float


def weekday_adjusted(values: np.ndarray, window: int = 7, history: int = 365) -> Anomaly | None:
    """Compare the latest `window`-day mean with the same statistic over the past year.

    Uses the median and MAD, so a past cyclone or strike in the history does not hide the
    next one. Averaging over whole weeks removes the weekday pattern.
    """
    values = np.asarray(values, dtype="float64")
    if len(values) < window * 8:
        return None
    means = np.convolve(values, np.ones(window) / window, mode="valid")
    current, past = means[-1], means[-1 - history - window : -window]
    centre = float(np.median(past))
    spread = 1.4826 * float(np.median(np.abs(past - centre)))
    spread = max(spread, 0.02 * abs(centre), 1e-9)
    return Anomaly(float(current), centre, float((current - centre) / spread))


def change_score(values: np.ndarray, horizon: int = 7) -> Anomaly | None:
    """How unusual is the latest `horizon`-step change, against past changes of that length."""
    values = np.asarray(values, dtype="float64")
    if len(values) < horizon * 4:
        return None
    changes = (values[horizon:] - values[:-horizon]) / values[:-horizon] * 100
    current, past = float(changes[-1]), changes[:-horizon]
    spread = 1.4826 * float(np.median(np.abs(past - np.median(past))))
    return Anomaly(current, float(np.median(past)), (current - float(np.median(past))) / max(spread, 0.1))


def poisson_surprise(count: int, expected: float) -> float:
    """P(X >= count) for a gamma-Poisson with the variance doubled, as news comes in bursts."""
    if count <= 0:
        return 1.0
    mean = max(expected, 0.5)
    r = mean  # negative binomial with variance = 2 * mean
    p = 0.5
    below = sum(
        math.exp(math.lgamma(k + r) - math.lgamma(k + 1) - math.lgamma(r) + (r + k) * math.log(p))
        for k in range(count)
    )
    return max(0.0, min(1.0, 1 - below))


def severity_from_z(z: float) -> Severity:
    size = abs(z)
    if size >= 6:
        return "critical"
    if size >= 4:
        return "warning"
    if size >= 2.5:
        return "watch"
    return "info"
