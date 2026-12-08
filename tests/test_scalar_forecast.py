import math
import random

import pytest

from sanvic.scalar_forecast import ScalarForecast


def test_exact_line_and_stationary():
    m = ScalarForecast()
    for i in range(6):
        m.observe(i * 0.125, 0.25 + i * 0.125 * 0.25)
    p = m.predict(0.25)
    assert p.value == pytest.approx(0.46875)
    assert p.slope == pytest.approx(0.25)
    assert p.prediction_std == pytest.approx(0.0, abs=1e-8)
    s = ScalarForecast()
    for i in range(5):
        s.observe(i * 0.125, 0.5)
    assert s.predict(1).value == 0.5


def test_batch_oracle_irregular_times():
    rng = random.Random(42)
    m = ScalarForecast()
    points = []
    t = 0.0
    for _ in range(25):
        t += rng.uniform(0.025, 0.075)
        y = 0.25 + 0.1 * t + rng.uniform(-0.02, 0.02)
        m.observe(t, y)
        points.append((t, y))
        if len(points) < 3 or t - points[0][0] < 0.1:
            continue
        n = len(points)
        mt = math.fsum(a for a, _ in points) / n
        my = math.fsum(b for _, b in points) / n
        xx = math.fsum((a - mt)**2 for a, _ in points)
        xy = math.fsum((a - mt) * (b - my) for a, b in points)
        slope = xy / xx
        target = t + 0.2
        residual = math.fsum((b - my - slope * (a - mt))**2 for a, b in points)
        std = math.sqrt(residual / (n - 2) * (1 + 1/n + (target - mt)**2/xx))
        p = m.predict(0.2, max_std=1)
        assert p.slope == pytest.approx(slope, abs=1e-12)
        assert p.value == pytest.approx(my + slope * (target - mt), abs=1e-12)
        assert p.prediction_std == pytest.approx(std, abs=1e-12)


def test_gap_span_and_sample_cap():
    m = ScalarForecast()
    for i in range(64):
        m.observe(i * 0.05, 0.5)
    assert m.predict(0).samples == 64
    m.observe(3.2, 0.5)
    assert m.predict(0).samples == 1
    m.observe(3.8, 0.5)
    assert m.predict(0).samples == 1
    s = ScalarForecast()
    for i in range(18):
        s.observe(i * 0.25, 0.5)
    assert s.predict(0).samples == 1


def test_large_time_origin():
    m = ScalarForecast()
    for i in range(6):
        m.observe(1e12 - 1 + i * 0.125, 0.25 + i * 0.03125)
    assert m.predict(0.25).value == pytest.approx(0.46875)


def test_uncertainty_and_domain_abstention():
    m = ScalarForecast()
    for i, y in enumerate([0.3, 0.7, 0.3, 0.7, 0.3]):
        m.observe(i * 0.125, y)
    assert m.predict(0.25, max_std=0.01).reason == "uncertain"
    s = ScalarForecast()
    for i in range(4):
        s.observe(i * 0.125, 0.5 + i * 0.125)
    assert s.predict(0.5).reason == "outside_domain"


@pytest.mark.parametrize("t,y", [(float('nan'), 0.5), (0, float('inf')),
    (-1, 0.5), (0, -0.1), (0, 1.1), (True, 0.5), (0, False), (10**1000, 0.5)])
def test_invalid_observation_no_mutation(t, y):
    m = ScalarForecast()
    m.observe(0, 0.5)
    with pytest.raises(ValueError):
        m.observe(t, y)
    assert m.predict(0).samples == 1


def test_nonincreasing_and_insufficient_span():
    m = ScalarForecast()
    assert m.predict(0).reason == "insufficient_history"
    for i in range(3):
        m.observe(i * 0.01, 0.5)
    with pytest.raises(ValueError):
        m.observe(0.02, 0.5)
    assert m.predict(0).reason == "insufficient_history"


@pytest.mark.parametrize("h,s", [(-0.1, 0.1), (1.1, 0.1), (0, -0.1),
    (0, float('nan')), (False, 0.1)])
def test_invalid_query(h, s):
    with pytest.raises(ValueError):
        ScalarForecast().predict(h, max_std=s)
