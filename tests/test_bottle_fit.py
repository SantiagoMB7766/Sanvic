"""Training contract, exact scalar solutions and withdrawal at every check."""

from dataclasses import replace
import math

import numpy as np
import pytest

from sanvic.object_evaluation import Box, ObjectBox
from tools.bottle_fit import Features, ProposalFit, fit_pixels
from tools.bottle_supervision import TrainingFrame, supervise


A, B = Box(0, 0, 0.5, 1), Box(0.5, 0, 1, 1)
TRAIN = TrainingFrame(11, 0, "train", "exhaustive", (ObjectBox(39, A),), (), (A, B))


def provider(view, index):
    return Features(view, index, (1.0 if index == 0 else -1.0,))


def fit(frames=(TRAIN,), **options):
    settings = dict(dimensions=1, penalty=0.01, features=provider, active=lambda: True)
    return fit_pixels(frames, options.pop("sizes", ((8, 8),) * len(frames)), **(settings | options))


@pytest.mark.parametrize("penalty", [1e-4, 0.01, 0.125, 1.0])
def test_symmetric_fit_against_scalar_bisection(penalty):
    # Both rows have signed feature +1 with opposite intercepts.
    lo, hi = 0.0, 20.0
    for _ in range(80):
        x = (lo + hi) / 2
        if penalty * x < 1 / (1 + math.exp(x)):
            lo = x
        else:
            hi = x
    result = fit(penalty=penalty)
    assert result.coefficients[0] == pytest.approx(hi, abs=1e-9 / penalty)
    assert abs(result.intercept) < 1e-12
    expected = math.log1p(math.exp(-hi)) + penalty * hi**2 / 2
    assert result.objective == pytest.approx(expected, abs=1e-12)
    assert result.gradient_inf <= 1e-9 and 1 <= result.steps <= 32
    assert fit(penalty=penalty) == result


def test_zero_signal_returns_origin_even_with_singular_design():
    result = fit(dimensions=96, features=lambda v, i: Features(v, i, (0.25,) * 96))
    assert result == ProposalFit((0.0,) * 96, 0.0, 1, 1, 0, 0, math.log(2), 0.0)


def test_never_requests_inactive_features_and_preserves_original_indices():
    disputed = Box(0.25, 0, 0.75, 1)
    partial = replace(TRAIN, coverage="partial", proposals=(B, disputed, A, B))
    veto = replace(partial, view=4, ignored=(A,))
    absent = replace(TRAIN, view=7, coverage="absent", proposals=(A, B), bottles=())
    gap = replace(TRAIN, view=8, proposals=())
    calls = []

    def selected(view, index):
        calls.append((view, index))
        value = {(11, 2): 1.0, (7, 0): -1.0, (7, 1): -1.0}[view, index]
        return Features(view, index, (value,))

    result = fit((veto, absent, gap, partial), features=selected)
    assert calls == [(7, 0), (7, 1), (11, 2)]
    assert (result.positives, result.negatives, result.omitted) == (1, 2, 7)
    assert result.coefficients == pytest.approx(fit().coefficients, abs=1e-10)


def test_multiple_views_and_families_independent_loss_and_derivative():
    frames = (
        TRAIN,
        replace(TRAIN, view=4, proposals=(A,) * 7 + (B,)),
        replace(TRAIN, view=18, family=1, proposals=(A, B, B)),
        replace(TRAIN, view=2, family=2, coverage="absent", bottles=()),
    )

    def sample(view, i):
        return Features(view, i, (view / 20, math.sin(i), float(i % 2)))

    result = fit(frames, features=sample, dimensions=3)
    assert (result.positives, result.negatives, result.omitted) == (9, 6, 0)
    weights = supervise(frames)

    def cost(theta):
        value = 0.005 * sum(x*x for x in theta)
        for frame, rows in zip(frames, weights, strict=True):
            for i, row in enumerate(rows):
                feature = sample(frame.view, i).values
                score = sum(x*y for x, y in zip(theta, (*feature, 1), strict=True))
                value += row.weight * math.log1p(math.exp(-score if row.index is not None else score))
        return value

    params = np.array((*result.coefficients, result.intercept))
    assert cost(params) == pytest.approx(result.objective, abs=1e-12)
    for dx in np.eye(4) * 1e-5:
        assert abs(cost(params + dx) - cost(params - dx)) / 2e-5 < 2e-9
    again = fit(frames[::-1], features=sample, dimensions=3)
    assert (*again.coefficients, again.intercept) == pytest.approx(params, abs=1e-9)


def test_denial_at_any_control_stops_before_request_or_return():
    events = []
    deny = None

    def active():
        events.append("check")
        return len(events) != deny

    def get(view, i):
        events.append(("read", view, i))
        return provider(view, i)

    fit(active=active, features=get)
    baseline = events.copy()
    assert baseline[:8] == ["check"] * 3 + [("read", 11, 0), "check", "check", ("read", 11, 1), "check"]
    assert len(baseline) > 10 and baseline[-1] == "check"
    for deny, event in enumerate(baseline, 1):
        if event == "check":
            events.clear()
            with pytest.raises(PermissionError):
                fit(active=active, features=get)
            assert events == baseline[:deny]


@pytest.mark.parametrize("decision", [None, 0, 1, False, "yes", np.bool_(True)])
def test_only_explicit_permission(decision):
    with pytest.raises(PermissionError):
        fit(active=lambda: decision, features=lambda *_: pytest.fail("unexpected read"))


@pytest.mark.parametrize("change", [
    {"dimensions": False}, {"dimensions": 0}, {"dimensions": 97}, {"dimensions": 1.0},
    {"penalty": math.nan}, {"penalty": math.inf}, {"penalty": -1.0}, {"penalty": True},
    {"penalty": 1}, {"penalty": 0.000099}, {"penalty": 1.1},
    {"features": 1}, {"active": None},
])
def test_invalid_fit_settings(change):
    with pytest.raises(ValueError):
        fit(**change)


@pytest.mark.parametrize("wrong", [
    None, (1.0,), Features(0, 0, (0.0,)), Features(11, 1, (0.0,)),
    Features(11.0, 0, (0.0,)), Features(11, False, (0.0,)), Features(11, 0, []),
    Features(11, 0, ()), Features(11, 0, (1.0, 1.0)), Features(11, 0, (math.nan,)),
    Features(11, 0, (math.inf,)), Features(11, 0, (1.00001,)), Features(11, 0, (-1.1,)),
    Features(11, 0, (True,)), Features(11, 0, (1,)),
])
def test_reject_substitution_and_invalid_values(wrong):
    with pytest.raises(ValueError, match="features"):
        fit(features=lambda *_: wrong)


def test_held_batch_subpixel_incomplete_support_and_limits_precede_all_reads():
    def forbidden(*_):
        pytest.fail("unexpected read")

    bad = replace(TRAIN, view=3, bottles=(ObjectBox(39, Box(1/3, 0, 1, 1)),),
                  proposals=(Box(1/3, 0, 2/3, 1),))
    with pytest.raises(ValueError, match="conflict"):
        fit((TRAIN, bad), sizes=((8, 8), (1, 3)), features=forbidden)
    for record in (
        replace(TRAIN, proposals=()), replace(TRAIN, coverage="partial"),
        replace(TRAIN, coverage="absent", bottles=()), replace(TRAIN, proposals=(A,)),
        replace(TRAIN, proposals=(Box(0.1, 0, 1, 1),)), replace(TRAIN, partition="validation"),
        replace(TRAIN, partition="test"),
    ):
        with pytest.raises(ValueError):
            fit((record,), features=forbidden)
    many = tuple(replace(TRAIN, view=i, proposals=(A, B) * 4100) for i in range(8))
    with pytest.raises(ValueError, match="budget"):
        fit(many, features=forbidden)
    with pytest.raises(ValueError, match="budget"):
        fit(many[:2], dimensions=96, features=forbidden)


def test_numerical_failures_do_not_return_partial_parameters(monkeypatch):
    with monkeypatch.context() as ctx:
        ctx.setattr(np.linalg, "solve", lambda _, g: -g)
        with pytest.raises(ArithmeticError, match="direction"):
            fit()
    with monkeypatch.context() as ctx:
        ctx.setattr(np.linalg, "solve", lambda _, g: g * 1e-15)
        with pytest.raises(ArithmeticError, match="converge"):
            fit()
    with monkeypatch.context() as ctx:
        ctx.setattr(np.linalg, "solve", lambda _, g: g * 1e18)
        with pytest.raises(ArithmeticError, match="line search"):
            fit()
