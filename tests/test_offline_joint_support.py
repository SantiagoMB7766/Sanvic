from fractions import Fraction

import pytest

from sanvic.offline_chain_brackets import ChainSample
from sanvic.offline_joint_support import (
    pivot_excluded,
    motion_floor,
    pose_support,
    spin_floor,
)


def support(anchor, rim, **changes):
    params = dict(length_mm=10, radius_mm=0, pivot_mm=5, label_axial_mm=(5, 5))
    return pose_support(anchor, rim, **(params | changes))


def test_stationary_midpoint_despite_base_and_label_motion():
    a = support((2, 2), (0, 0), label_axial_mm=(2, 2))
    b = support((8, 8), (10, 10), label_axial_mm=(2, 2))
    assert a.axis_dx_mm == (10, 10)
    assert b.axis_dx_mm == (-10, -10)
    assert motion_floor(a, b) == 0
    assert motion_floor(a, support((7, 7), (7, 7))) == 2


def test_silhouette_and_tilt_exclude_pose():
    assert support((3, 3), (0, 0), silhouette_mm=(0, 5)) is None
    assert support((3, 3), (0, 0), max_axis_dx_mm=5) is None
    assert support((3, 3), (0, 0), silhouette_mm=(0, 6)).pivot_x_mm == (3, 3)
    assert motion_floor(None, None) is None


def test_exact_fraction_and_free_label():
    a = support((1, 1), (0, 0), label_axial_mm=(3, 3))
    assert a.pivot_x_mm == (Fraction(5, 3),) * 2
    assert support((1, 1), (0, 0), label_axial_mm=(0, 10)).axis_dx_mm == (1, 10)


def test_contains_generated_poses():
    for dx in range(-10, 11):
        for t in (0, 0.25, 1):
            x = dx * t - 1
            r = support(
                (x, x),
                (1, 1),
                label_axial_mm=(0, 10),
                radius_mm=1,
                silhouette_mm=(min(0, dx), max(0, dx)),
            )
            assert r.axis_dx_mm[0] <= dx <= r.axis_dx_mm[1]
            assert r.pivot_x_mm[0] <= dx / 2 <= r.pivot_x_mm[1]


@pytest.mark.parametrize(
    "changes",
    [
        {"radius_mm": -1},
        {"pivot_mm": 11},
        {"label_axial_mm": (5, 2)},
        {"length_mm": True},
        {"silhouette_mm": (0, float("nan"))},
    ],
)
def test_bad_domain(changes):
    with pytest.raises(ValueError):
        support((0, 1), (0, 0), **changes)


def run(rows, error=0):
    return spin_floor(iter(rows), radius_mm=4, uncertainty_mm=error, max_gap_ns=5)


def test_intermediate_extreme_and_strict_contact():
    rows = [ChainSample(i, 5 * i, (x, x + 1)) for i, x in enumerate([0, 11, 0])]
    assert run(rows) == 2
    assert run(rows, 1) == 0
    assert run(rows[:1]) is None
    with pytest.raises(ValueError):
        run(rows, -1)


@pytest.mark.parametrize(
    "bad",
    [
        ChainSample(1, 2, None),
        ChainSample(2, 1, (20, 20)),
        ChainSample(1, 0, (20, 20)),
        ChainSample(1, 6, (20, 20)),
    ],
)
def test_loss_or_discontinuity(bad):
    assert run([ChainSample(0, 0, (0, 0)), bad]) is None


def screen(xs, rim=None, axial=(2, 8)):
    return pivot_excluded(
        (ChainSample(i, i, None if x is None else (x, x)) for i, x in enumerate(xs)),
        length_mm=10,
        radius_mm=4,
        pivot_mm=5,
        label_axial_mm=axial,
        max_gap_ns=1,
        rim_by_index=rim or {},
    )


def test_pivot_exact_tangency_and_interior_extreme():
    assert screen([0, 10, 0]) is False
    assert screen([0, 10.000000000000002, 0]) is True
    assert screen([0, 11, None]) is None
    assert screen([0]) is None


def test_rim_intersection_and_inconsistent_model():
    assert screen([0, 10]) is False
    assert screen([0, 10], {0: (-10, -10)}) is True
    assert screen([0, 10], {0: (-50, -50)}) is None
    assert screen([0, 10], {99: (-50, -50)}) is False


def test_stationary_pivot_rotations_survive():
    for x, y in [(3, 4), (4, 3), (5, 0), (0, 5)]:
        # Pivot at zero, label at axial zero and radius four.
        a = x + 4 * y / 5
        assert screen([-a, a], {0: (-x, -x), 1: (x, x)}, (0, 0)) is False


def test_stream_validates_non_extreme_rows():
    with pytest.raises(ValueError):
        run([ChainSample(0, 0, (1, 1)), ChainSample(1, 1, (0, float("nan")))])
    assert run(
        [ChainSample(0, 0, (0, 0)), ChainSample(1, 1, (8.000000000000002, 9))]
    ) == Fraction(1, 2**49)
