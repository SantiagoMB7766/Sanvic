"""Proposal preparation on generated reference fixtures. No media or network."""

from dataclasses import asdict, replace
from fractions import Fraction
from itertools import product

import pytest

from tools.bottle_batch import BatchPlan, ProposalView, ViewSupport, prepare_batch
from tools.bottle_fit import Features, fit_pixels
from tools.bottle_pixels import supervise_pixels
from test_bottle_reference import _build, _example, _pin, _sha


P, N, G = "positive", "negative", "gap"
FREE = (1, 0, 3, 5)


def _plan(scope, data, proposals):
    views = tuple(ProposalView(d.copy, boxes)
                  for d, boxes in zip(scope.decisions, proposals, strict=True))
    return BatchPlan(scope.commitment(), _sha(_build(scope, data)), _pin("recipe"), views)


def _run(scope, data, plan, **overrides):
    keys = {scope.commitment(), plan.commitment()}
    kw = dict(plan=plan, recipient="operator", resolve=lambda: scope,
              current=lambda key: key in keys, clock=lambda: 10)
    kw.update(overrides)
    return prepare_batch(*data, **kw)


def _mixed():
    scope, data = _example((P, N, P, P, N))
    a, b = scope.decisions[0].boxes
    c, _ = scope.decisions[2].boxes
    bridge = (0, 0, 21, 13)
    plan = _plan(scope, data, (
        (b, b, bridge, FREE, a), (FREE, FREE), (c,), (), (FREE,),
    ))
    return scope, data, plan


def test_order_families_omissions_and_weights_on_the_complete_batch():
    scope, data, plan = _mixed()
    result = _run(scope, data, plan)
    assert result.plan_sha256 == _pin([
        "bottle-batch-train-v1", scope.commitment(), _sha(_build(scope, data)),
        _pin("recipe"), [_pin(asdict(view)) for view in plan.views],
    ])
    assert result.sizes == tuple((13+i, 21+i) for i in range(5))
    assert [f.view for f in result.frames] == list(range(5))
    assert [f.family for f in result.frames] == [0, 0, 1, 1, 2]
    assert [f.coverage for f in result.frames] == [
        "exhaustive", "absent", "exhaustive", "exhaustive", "absent",
    ]
    assert result.support == (
        ViewSupport((1, 2), 1, 1, ()), ViewSupport((), 2, 0, ()),
        ViewSupport((1, 0), 0, 0, ()), ViewSupport((0, 0), 0, 0, ()), ViewSupport((), 1, 0, ()),
    )
    targets = supervise_pixels(result.frames, result.sizes).targets
    assert [[t.index for t in row] for row in targets] == [
        [1, 1, None, None, 0], [None, None], [0], [], [None],
    ]
    assert [[Fraction(t.weight) for t in row] for row in targets] == [
        [Fraction(1, 16), Fraction(1, 16), 0, Fraction(1, 8), Fraction(1, 8)],
        [Fraction(1, 16), Fraction(1, 16)], [Fraction(1, 4)], [], [Fraction(1, 4)],
    ]


def test_existing_fit_requests_only_contributors_without_renumbering():
    batch = _run(*_mixed())
    calls = []

    def features(i, j):
        calls.append((i, j))
        return Features(i, j, (0.0,))

    fit = fit_pixels(batch.frames, batch.sizes, dimensions=1, penalty=0.1,
                     active=lambda: True, features=features)
    assert calls == [(0, 0), (0, 1), (0, 3), (0, 4), (1, 0), (1, 1), (2, 0), (4, 0)]
    assert (fit.positives, fit.negatives, fit.omitted) == (4, 4, 1)
    assert fit.intercept == 0.0 and fit.coefficients == (0.0,)


@pytest.mark.parametrize("states", list(product((P, N, G), repeat=3)))
def test_any_gap_blocks_every_view_even_without_proposals(states):
    scope, data = _example(states)
    plan = _plan(scope, data, ((), (), ()))
    if G in states:
        with pytest.raises(ValueError, match="Incomplete"):
            _run(scope, data, plan)
    else:
        batch = _run(scope, data, plan)
        assert [s.positives for s in batch.support] == [(0, 0) if t == P else () for t in states]
        assert all(not f.proposals for f in batch.frames)
        with pytest.raises(ValueError, match="Both signs"):
            fit_pixels(batch.frames, batch.sizes, dimensions=1, penalty=0.1,
                       features=lambda i, j: pytest.fail("No features"), active=lambda: True)


def test_pixel_ties_preserved_and_one_conflict_withholds_the_batch():
    scope, data = _example((P, N))
    first, other = scope.decisions
    exact = replace(first, boxes=((0, 0, 2, 1),))
    scope = replace(scope, decisions=(exact, other))
    plan = _plan(scope, data, (((0, 0, 1, 1),) * 2, (FREE,)))
    assert _run(scope, data, plan).support[0] == ViewSupport((2,), 0, 0, (0, 1))
    # 7 / 21 to 14 / 21 covers exactly half of [7,21) on the grid.
    # Normalized supervision on thirds puts it just below the cutoff.
    third = replace(first, boxes=((7, 0, 21, 13),))
    scope = replace(scope, decisions=(third, other))
    plan = _plan(scope, data, (((7, 0, 14, 13),), (FREE,)))
    with pytest.raises(ValueError, match="Pixel supervision conflict"):
        _run(scope, data, plan)


def test_exact_normalized_edges_can_still_disagree_after_iou_rescaling():
    # The fourth generated view is 24 x 16. All eight coordinates of
    # these two boxes are exactly representable. Area intersection 27,
    # union 54; box_iou rescales its x axis by the enclosing span.
    scope, data = _example((N, N, N, P))
    last = replace(scope.decisions[3], boxes=((0, 0, 9, 4),))
    scope = replace(scope, decisions=(*scope.decisions[:3], last))
    plan = _plan(scope, data, ((), (), (FREE,), ((0, 0, 15, 3),)))
    with pytest.raises(ValueError, match="Pixel supervision conflict"):
        _run(scope, data, plan)


@pytest.mark.parametrize("field,value", [
    ("session_id", "unrelated"), ("version", "v4"), ("width", 22), ("height", 14),
    ("pixels_sha256", _pin("other")), ("geometry_sha256", _pin("other")),
    ("original_sha256", _pin("other")), ("permission_sha256", _pin("other")),
    ("exposure_sha256", _pin("other")), ("recipe_sha256", _pin("other")),
])
def test_independently_valid_but_different_copy(field, value):
    scope, data, plan = _mixed()
    a, *others = plan.views
    wrong = replace(a, copy=replace(a.copy, **{field: value}))
    with pytest.raises(ValueError, match="preparation"):
        _run(scope, data, replace(plan, views=(wrong, *others)))


def test_wrong_inventory_reference_recipe_and_order():
    scope, data, plan = _mixed()
    for i, raw in enumerate(data):
        changed = list(data)
        changed[i] = raw + b"\n"
        with pytest.raises(ValueError):
            _run(scope, changed, plan)
    with pytest.raises(ValueError, match="frozen"):
        _run(scope, data, replace(plan, reference_sha256=_pin("other")))
    with pytest.raises(ValueError):
        _run(scope, data, replace(plan, views=plan.views[:-1]))
    with pytest.raises(ValueError):
        _run(scope, data, replace(plan, views=plan.views[::-1]))
    authorized = {plan.reference_scope, plan.commitment()}
    view = plan.views[0]
    for boxes in (view.boxes[::-1], view.boxes[:-1], view.boxes + (FREE,)):
        altered = replace(plan, views=(replace(view, boxes=boxes), *plan.views[1:]))
        with pytest.raises(PermissionError):
            _run(scope, data, altered, current=authorized.__contains__)
    with pytest.raises(PermissionError):
        _run(scope, data, replace(plan, recipe_sha256=_pin("other")), current=authorized.__contains__)


def test_nontrain_and_withdrawn_relative_never_reach_supervision():
    scope, data, plan = _mixed()
    changed = replace(scope, withheld_keys=frozenset({"related"}))
    with pytest.raises(PermissionError, match="Withheld"):
        _run(changed, data, replace(plan, reference_scope=changed.commitment()))
    for other in ("validation", "test"):
        changed, wrong = _example((P, N, P, P, N), partition=other)
        with pytest.raises(ValueError):
            _run(changed, wrong, replace(plan, reference_scope=changed.commitment()))


@pytest.mark.parametrize("args", [
    {"recipient": "other"}, {"resolve": lambda: None}, {"current": lambda pin: 1},
    {"clock": lambda: True}, {"clock": lambda: 10.0}, {"clock": lambda: 9}, {"clock": lambda: 20},
])
def test_inactive_scope(args):
    with pytest.raises(PermissionError):
        _run(*_mixed(), **args)


def test_both_pins_and_time_checked_through_return():
    scope, data, plan = _mixed()
    calls = []
    _run(scope, data, plan, current=lambda k: calls.append(k) is None)
    n = len(calls) // 2
    assert n > len(scope.decisions) and calls == [scope.commitment(), plan.commitment()] * n
    for i in range(len(calls)):
        flags = iter([True] * i + [False])
        with pytest.raises(PermissionError):
            _run(scope, data, plan, current=lambda k: next(flags))
    for i in range(n):
        for fault in (20, 9 if not i else 10):
            with pytest.raises(PermissionError):
                _run(scope, data, plan, clock=iter([11] * i + [fault]).__next__)


@pytest.mark.parametrize("boxes", [
    [FREE], (list(FREE),), ((1, 2, 3),), ((1, 2, 3, 4, 5),), ((True, 1, 2, 3),),
    ((1, 0.0, 3, 5),), ((1, 0, 1, 5),), ((1, 5, 2, 5),), ((1, 0, 22, 5),),
    ((1, 2, 3, 14),), ((-1, 0, 3, 5),), ((1, -1, 3, 5),), (FREE,) * 8401,
])
def test_only_native_bounded_integer_proposals(boxes):
    copy = _example((P,))[0].decisions[0].copy
    with pytest.raises(ValueError):
        ProposalView(copy, boxes)


def test_plan_limits_before_serialization():
    scope, data = _example((N,) * 8)
    plan = _plan(scope, data, ((FREE,) * 8192,) * 8)
    view = plan.views[0]
    for views in ((), list(plan.views), (view,) * 2, (view,) * 1001, (None,),
                  (replace(view, boxes=view.boxes + (FREE,)), *plan.views[1:])):
        with pytest.raises(ValueError):
            replace(plan, views=views)
    for name in ("reference_scope", "reference_sha256", "recipe_sha256"):
        with pytest.raises(ValueError):
            replace(plan, **{name: "bad"})
