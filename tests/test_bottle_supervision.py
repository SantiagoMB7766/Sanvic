"""Proposal eligibility, per-family weighting and limits on synthetic TRAIN views."""

from collections import Counter
from dataclasses import replace
from itertools import product
import math
import random

import pytest

from sanvic.object_evaluation import Box, ObjectBox
from tools.bottle_supervision import Target, TrainingFrame, supervise


A = Box(0, 0, 0.25, 0.5)
B = Box(0.5, 0, 0.75, 0.5)
C = Box(0.5, 0.5, 1, 1)
BASE = TrainingFrame(0, 0, "train", "exhaustive", (ObjectBox(39, A),), (), (A, B, C))


def test_absence_partial_and_disputed_are_different():
    absent = replace(BASE, coverage="absent", bottles=(), view=1)
    partial = replace(BASE, coverage="partial", view=2)
    excluded = replace(partial, view=3, ignored=(A, C))
    empty = replace(BASE, view=4, proposals=())
    full, neg, part, skip, missing = supervise((BASE, absent, partial, excluded, empty))
    assert full == (Target("positive", 0, 0.25),) + (Target("negative", None, 0.125),) * 2
    assert neg == (Target("negative", None, 1 / 12),) * 3
    assert part == (full[0],) + (Target("unreviewed", None, 0),) * 2
    assert skip == (Target("excluded", None, 0), part[1], Target("excluded", None, 0))
    assert missing == ()
    assert supervise((empty,)) == ((),)


def test_ambiguous_even_if_one_good_match_and_ignore_has_precedence():
    other = Box(0.24, 0, 0.60, 0.5)
    frame = replace(BASE, bottles=BASE.bottles + (ObjectBox(39, other),))
    assert supervise((frame,))[0][0] == Target("ambiguous", None, 0)
    assert supervise((replace(frame, bottles=frame.bottles[::-1]),))[0][0].weight == 0
    disputed = replace(frame, coverage="partial", ignored=(Box(0, 0, 0.01, 0.01),))
    assert supervise((disputed,))[0][0] == Target("excluded", None, 0)


def test_cut_and_intersections_at_float_limits():
    tiny = math.nextafter(0, 1)
    half = Box(0, 0, 0.125, 0.5)
    smaller = Box(0, 0, math.nextafter(0.125, 0), 0.5)
    thin = Box(0, 0, tiny, tiny)
    touching = Box(A.x2, A.y1, 1, 1)
    frame = replace(BASE, proposals=(half, smaller, thin, touching))
    assert supervise((frame,))[0] == (
        Target("positive", 0, 0.5), Target("ambiguous", None, 0),
        Target("ambiguous", None, 0), Target("negative", None, 0.5),
    )
    skipped = replace(frame, coverage="partial", ignored=(thin,))
    assert supervise((skipped,))[0][0].kind == "excluded"


def test_equal_group_mass_per_sign_view_and_represented_instance():
    extra = replace(BASE, view=1, proposals=(A, A))
    crowded = replace(BASE, view=2, family=1, proposals=(A, A, B, C, C, C),
                      bottles=BASE.bottles + (ObjectBox(39, B),))
    gap = replace(BASE, view=3, family=2, proposals=())
    inputs = (BASE, extra, crowded, gap)
    out = supervise(inputs)
    assert [[q.weight for q in row] for row in out] == [
        [1/8, 1/8, 1/8], [1/16, 1/16], [1/16, 1/16, 1/8, 1/12, 1/12, 1/12], [],
    ]
    assert [q.index for q in out[2]] == [0, 0, 1, None, None, None]
    assert supervise(inputs[::-1]) == out[::-1]
    mirrored = tuple(replace(f, proposals=f.proposals[::-1]) for f in inputs)
    assert supervise(mirrored) == tuple(row[::-1] for row in out)
    # No extra weight for a missing sign or an unrepresented instance.
    other = replace(crowded, proposals=(A, A))
    assert supervise((other,))[0] == (Target("positive", 0, 0.25),) * 2
    assert supervise((replace(BASE, proposals=(C,)),))[0] == (Target("negative", None, 0.5),)


def test_area_oracle_and_conservation_on_mixed_batches():
    # Exact cell sets on an 8x8 board; the classifier sees only normalized boxes.
    rng = random.Random(266)
    cells = {}
    for _ in range(160):
        x, u = sorted(rng.sample(range(9), 2))
        y, v = sorted(rng.sample(range(9), 2))
        cells[Box(x/8, y/8, u/8, v/8)] = set(product(range(x, u), range(y, v)))
    keys = list(cells)
    frames = []
    expected = []
    for i in range(120):
        state = rng.choice(("partial", "exhaustive", "absent"))
        refs = rng.sample(keys, rng.randrange(1, 6)) if state != "absent" else []
        ignores = rng.sample(keys, rng.randrange(3)) if state == "partial" else []
        samples = rng.choices(keys, k=50)
        frames.append(TrainingFrame(
            i, i % 7, "train", state, tuple(ObjectBox(39, r) for r in refs),
            tuple(ignores), tuple(samples),
        ))
        audit = []
        for p in samples:
            match = [k for k, r in enumerate(refs) if cells[r] & cells[p]]
            if any(cells[r] & cells[p] for r in ignores):
                audit.append(("excluded", None))
            elif not match:
                audit.append(("unreviewed" if state == "partial" else "negative", None))
            else:
                k = match[0]
                a, b = cells[refs[k]], cells[p]
                ok = len(match) == 1 and 2 * len(a & b) >= len(a | b)
                audit.append(("positive", k) if ok else ("ambiguous", None))
        expected.append(audit)
    actual = supervise(tuple(frames))
    assert [[(r.kind, r.index) for r in rows] for rows in actual] == expected
    mass = Counter()
    for frame, rows in zip(frames, actual, strict=True):
        for row in rows:
            if row.kind in ("positive", "negative"):
                assert row.weight > 0
                mass[row.kind, frame.family] += row.weight
            else:
                assert row.weight == 0
    for kind in ("positive", "negative"):
        weights = [v for (k, _), v in mass.items() if k == kind]
        assert weights and weights == pytest.approx([0.5 / len(weights)] * len(weights))


@pytest.mark.parametrize("changes", [
    {"view": True}, {"family": False}, {"view": -1}, {"family": 2**63},
    {"partition": "validation"}, {"partition": "test"}, {"partition": None},
    {"coverage": "unknown"}, {"coverage": "rejected"}, {"coverage": True},
    {"coverage": "absent"}, {"coverage": "partial", "bottles": ()},
    {"bottles": ()}, {"ignored": (C,)},
    {"coverage": "absent", "bottles": (), "ignored": (C,)},
    {"bottles": BASE.bottles * 2}, {"bottles": (ObjectBox(40, A),)},
    {"bottles": (A,)}, {"bottles": [ObjectBox(39, A)]}, {"proposals": [A]},
    {"proposals": (None,)}, {"proposals": (C,) * 8401},
    {"ignored": (A,) * 500, "coverage": "partial"},
    {"ignored": (None,), "coverage": "partial"}, {"ignored": []},
])
def test_reject_inconsistent_review_or_input(changes):
    with pytest.raises(ValueError):
        supervise((replace(BASE, **changes),))


@pytest.mark.parametrize("batch", [(), [BASE], (None,), (BASE, replace(BASE, family=99)), (BASE,) * 4097])
def test_invalid_batch(batch):
    with pytest.raises(ValueError):
        supervise(batch)


def test_proposal_and_pair_budgets_are_checked_before_matching():
    view = replace(BASE, proposals=(B,) * 8400)
    assert len(supervise((view,))[0]) == 8400
    with pytest.raises(ValueError, match="budget"):
        supervise(tuple(replace(view, view=i) for i in range(32)))
    with pytest.raises(ValueError, match="budget"):
        supervise(tuple(replace(view, view=i, coverage="partial", ignored=(A,) * 499)
                        for i in range(5)))
