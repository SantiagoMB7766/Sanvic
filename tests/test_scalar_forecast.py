import math
import random
from decimal import Decimal, localcontext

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


def decimal_fit(points, horizon):
    """Independent batch oracle using the exact supplied float values."""
    with localcontext() as ctx:
        ctx.prec = 90
        data = [(Decimal(t), Decimal(y)) for t, y in points]
        n = len(data)
        mt = sum(t for t, _ in data) / n
        my = sum(y for _, y in data) / n
        xx = sum((t - mt)**2 for t, _ in data)
        slope = sum((t - mt) * (y - my) for t, y in data) / xx
        offset = data[-1][0] + Decimal(horizon) - mt
        value = my + slope * offset
        residual = sum((y - my - slope * (t - mt))**2 for t, y in data)
        std = (residual / (n - 2) * (1 + Decimal(1)/n + offset**2/xx)).sqrt()
        return float(value), float(slope), float(std)


@pytest.mark.parametrize("noise", [1e-14, 1e-12, 1e-10, 1e-9, 1e-8, 1e-7, 0.02])
def test_nearly_linear_residual_and_abstention(noise):
    points = [(i / 16, 0.25 + 0.125 * (i / 16) + (-1)**i * noise)
              for i in range(32)]
    expected, slope, std = decimal_fit(points, 0.2)
    model = ScalarForecast()
    for t, y in points:
        model.observe(t, y)
    result = model.predict(0.2, max_std=1)
    assert result.value == pytest.approx(expected, abs=1e-15)
    assert result.slope == pytest.approx(slope, abs=1e-15)
    assert result.prediction_std == pytest.approx(std, rel=0, abs=2e-16)
    assert result.prediction_std > 0
    # A decision must not turn nonzero small noise into perfect certainty.
    assert model.predict(0.2, max_std=std / 2).reason == "uncertain"
    assert model.predict(0.2, max_std=std * 2).reason == "linear_estimate"


@pytest.mark.parametrize("scale", [1.0, 1e-100, 1e-200, 1e-300])
def test_residual_norm_does_not_underflow_when_variance_would(scale):
    points = [(i / 16, scale * (0.25 + 0.05 * (i / 16) + (-1)**i * 0.02))
              for i in range(32)]
    expected, slope, std = decimal_fit(points, 0.2)
    model = ScalarForecast()
    for t, y in points:
        model.observe(t, y)
    result = model.predict(0.2, max_std=1)
    assert result.value == pytest.approx(expected, rel=1e-13, abs=0)
    assert result.slope == pytest.approx(slope, rel=1e-13, abs=0)
    assert result.prediction_std == pytest.approx(std, rel=1e-13, abs=0)
    assert model.predict(0.2, max_std=std / 2).reason == "uncertain"


@pytest.mark.parametrize("origin", [0.0, 1e12 - 4])
def test_irregular_stream_matches_high_precision_after_each_observation(origin):
    rng = random.Random(20261208)
    for direction in [-1, 0, 1]:
        points = []
        model = ScalarForecast()
        t = origin
        for _ in range(40):
            t += rng.uniform(0.025, 0.075)
            y = 0.5 + direction * 0.05 * (t - origin) + rng.uniform(-0.02, 0.02)
            model.observe(t, y)
            points.append((t, y))
            if len(points) < 3 or t - points[0][0] < 0.1:
                continue
            for horizon in [0.0, 0.2, 1.0]:
                value, slope, std = decimal_fit(points, horizon)
                result = model.predict(horizon, max_std=1)
                assert result.reason == "linear_estimate"
                assert result.value == pytest.approx(value, rel=0, abs=2e-15)
                assert result.slope == pytest.approx(slope, rel=0, abs=2e-15)
                assert result.prediction_std == pytest.approx(std, rel=0, abs=2e-15)


@pytest.mark.parametrize("tiny_time", [math.ulp(0.0), 1e-300, 1e-160])
def test_tiny_initial_time_spacing_keeps_residual_when_span_expands(tiny_time):
    points = [(0.0, 0.2), (tiny_time, 0.8), (0.125, 0.4), (0.25, 0.5)]
    model = ScalarForecast()
    for t, y in points:
        model.observe(t, y)
    value, slope, std = decimal_fit(points, 0.2)
    result = model.predict(0.2, max_std=1)
    assert result.value == pytest.approx(value, abs=1e-15)
    assert result.slope == pytest.approx(slope, abs=1e-15)
    assert result.prediction_std == pytest.approx(std, abs=1e-15)


@pytest.mark.parametrize("boundary,step", [(64, 0.05), (17, 0.25), (10, 0.6)])
def test_reset_drops_residual_from_previous_segment(boundary, step):
    model = ScalarForecast()
    # A previous noisy segment must not pollute any type of segment reset.
    for i in range(boundary):
        model.observe(i * step, 0.2 if i % 2 else 0.8)
    start = boundary * step
    points = [(start + i * 0.125, 0.5) for i in range(5)]
    fresh = ScalarForecast()
    for t, y in points:
        model.observe(t, y)
        fresh.observe(t, y)
    assert model.predict(0.25) == fresh.predict(0.25)


def test_failed_updates_and_queries_preserve_fitted_model():
    model = ScalarForecast()
    for i in range(5):
        model.observe(i * 0.125, 0.3 + i * 0.01)
    before = model.predict(0.25)
    for t, y in [(0.5, 0.5), (0.6, math.nan), (math.inf, 0.5), (0.6, True)]:
        with pytest.raises(ValueError):
            model.observe(t, y)
        assert model.predict(0.25) == before
    for horizon, limit in [(math.nan, 0.1), (0.25, math.nan), (-1, 0.1)]:
        with pytest.raises(ValueError):
            model.predict(horizon, max_std=limit)
        assert model.predict(0.25) == before


def test_subnormal_prediction_deviation_rounds_after_leverage():
    # The old residual / sqrt(n-2) rounds to zero before multiplication.
    # An independent batch fit gives a representable nonzero deviation.
    unit = math.ulp(0.0)
    points = [(i / 16, k * unit) for i, k in enumerate((4, 6, 6, 8, 8, 9))]
    model = ScalarForecast()
    for t, y in points:
        model.observe(t, y)
    _, _, expected = decimal_fit(points, .1)
    assert expected == unit
    result = model.predict(.1, max_std=1)
    assert result.prediction_std == expected
    assert model.predict(.1, max_std=0).reason == "uncertain"
