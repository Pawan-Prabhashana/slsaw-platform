import numpy as np
import pytest

from slsaw.ml.anomaly import change_score, poisson_surprise, severity_from_z, weekday_adjusted


def test_port_closure_stands_out_from_a_weekly_pattern():
    rng = np.random.default_rng(0)
    week = np.array([12, 11, 12, 13, 12, 9, 8])
    calls = np.tile(week, 60) + rng.integers(-2, 3, 420)
    assert abs(weekday_adjusted(calls).z) < 3
    calls[-7:] = 2
    found = weekday_adjusted(calls)
    assert found.z < -6
    assert found.expected == pytest.approx(11, abs=0.6)


def test_short_or_flat_series():
    assert weekday_adjusted(np.ones(20)) is None
    assert weekday_adjusted(np.full(200, 5.0)).z == pytest.approx(0)
    assert change_score(np.ones(5)) is None


def test_currency_jump():
    rng = np.random.default_rng(1)
    rate = 330 + rng.normal(0, 0.5, 60).cumsum() * 0.2
    rate[-3:] *= 1.08
    assert change_score(rate).z > 5


def test_poisson_surprise():
    assert poisson_surprise(0, 5) == 1.0
    assert poisson_surprise(5, 5) > 0.3
    assert poisson_surprise(25, 5) < 0.001
    assert poisson_surprise(3, 0) < 0.2


@pytest.mark.parametrize(("z", "level"), [(0, "info"), (-3, "watch"), (4.5, "warning"), (-9, "critical")])
def test_severity(z, level):
    assert severity_from_z(z) == level
