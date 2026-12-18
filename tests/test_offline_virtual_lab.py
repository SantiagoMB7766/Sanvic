from fractions import Fraction as Q

import numpy as np
import pytest

from sanvic.offline_virtual_lab import base_side, fixtures, observations, render, truth_at


SCENES = {scene.name: scene for scene in fixtures()}
TIMES = (Q(0), Q(1, 2), Q(1))


def test_exact_scale_pair_has_different_truth_and_identical_pixels():
    a, b = SCENES["translation"], SCENES["scaled_no_gate"]
    assert a.group == b.group
    assert [base_side(truth_at(a, t)) for t in TIMES] == ["left", "straddling_or_touching", "right"]
    for t in (Q(i, 100) for i in range(101)):
        assert base_side(truth_at(b, t)) == "outside_depth"
        assert np.array_equal(render(a, t), render(b, t))
        assert truth_at(a, t).dimensions != truth_at(b, t).dimensions


def test_temporal_alias_even_with_same_dimensions():
    a, b = SCENES["still"], SCENES["hidden_excursion"]
    for t in (Q(0), Q(1)):
        assert truth_at(a, t).vertices == truth_at(b, t).vertices
        assert np.array_equal(render(a, t), render(b, t))
    assert base_side(truth_at(b, Q(1, 2))) == "right"
    assert base_side(truth_at(a, Q(1, 2))) == "left"
    assert truth_at(b, Q(1, 2)).velocity[0] == 0
    assert truth_at(b, Q(1, 2)).acceleration[0] == -8


def test_tilt_rotates_rigidly_without_base_crossing():
    scene = SCENES["tilt"]
    first, last = (truth_at(scene, t) for t in (Q(0), Q(1)))
    assert first.position == last.position
    assert all(base_side(truth_at(scene, t)) == "left" for t in TIMES)
    assert max(p[0] for p in last.vertices) > 1
    assert sum(v * v for v in last.tilt) == 1
    for i, p in enumerate(first.vertices):
        for j, q in enumerate(first.vertices):
            assert sum((u - v) ** 2 for u, v in zip(p, q)) == sum(
                (u - v) ** 2 for u, v in zip(last.vertices[i], last.vertices[j]))


def test_other_conditions_and_stream():
    assert base_side(truth_at(SCENES["partial"], Q(1))) == "straddling_or_touching"
    assert base_side(truth_at(SCENES["yaw"], Q(1))) == "left"
    assert sum(v * v for v in truth_at(SCENES["yaw"], Q(1)).yaw) == 1
    assert base_side(truth_at(SCENES["camera_motion"], Q(1))) == "left"
    assert not np.array_equal(render(SCENES["camera_motion"], Q(0)), render(SCENES["camera_motion"], Q(1)))
    frames = list(observations(SCENES["occluded_translation"], TIMES))
    assert [pts for pts, _ in frames] == [0, 500_000_000, 1_000_000_000]
    assert all(frame.shape == (128, 160, 3) and frame.dtype == np.uint8 for _, frame in frames)
    assert not (frames[1][1][:, :, 1] == 220).any()
    assert (frames[0][1][:, :, 1] == 220).any()


@pytest.mark.parametrize("times", [(Q(0), Q(0)), (Q(1), Q(0)), (Q(1, 3),), (Q(-1),), (Q(2),), (None,), ("x",)])
def test_reject_invalid_times(times):
    with pytest.raises(ValueError):
        list(observations(SCENES["still"], times))


def _silhouette_box(scene, t):
    image = render(scene, t)
    ys, xs = np.nonzero(np.all(image == (0, 220, 0), axis=2))
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def test_upright_bounds_distinguish_scale_only_with_independent_dimensions():
    from sanvic.offline_virtual_lab import upright_box_support, upright_support_side

    a, b = SCENES["translation"], SCENES["scaled_no_gate"]
    for t, side in ((Q(0), "left"), (Q(1, 2), "ambiguous"), (Q(1), "right")):
        box = _silhouette_box(a, t)
        assert box == _silhouette_box(b, t)
        first = upright_box_support(box, truth_at(a, t).dimensions)
        second = upright_box_support(box, truth_at(b, t).dimensions)
        assert first is not None and second is not None
        assert upright_support_side(first) == side
        assert upright_support_side(second) == "outside_depth"
        assert all(v / 2 == w for p, q in zip((first.center_x, first.center_depth),
                                              (second.center_x, second.center_depth))
                   for v, w in zip(p, q))


def test_upright_bounds_cover_generated_world_states():
    from sanvic.offline_virtual_lab import Scene, upright_box_support, upright_support_side

    for x in (Q(i, 10) for i in range(3, 19)):
        for z in (Q(i, 2) for i in range(10, 25)):
            for scale in (Q(1, 2), Q(1), Q(2)):
                scene = Scene("grid", "grid", x=x, depth=z, scale=scale)
                truth = truth_at(scene, Q(0))
                support = upright_box_support(_silhouette_box(scene, Q(0)), truth.dimensions)
                assert support is not None
                for value, interval in ((truth.position[0], support.center_x),
                                        (truth.position[2], support.center_depth)):
                    assert interval[0] <= value <= interval[1]
                for bx, _, bz in truth.base:
                    assert support.base_x[0] <= bx <= support.base_x[1]
                    assert support.base_depth[0] <= bz <= support.base_depth[1]
                side = upright_support_side(support)
                if side != "ambiguous":
                    assert side == base_side(truth)


def test_upright_bounds_reject_unsupported_inconsistent_and_tangent():
    from sanvic.offline_virtual_lab import UprightSupport, upright_box_support, upright_support_side

    dimensions = (Q(1, 5), Q(2), Q(1, 5))
    for box in ((80, 50, 95, 90), (90, 0, 95, 90), (90, 50, 159, 90),
                (90, 50, 95, 91), (90, 90, 95, 90), (90, 50, 150, 90)):
        assert upright_box_support(box, dimensions) is None
    with pytest.raises(ValueError):
        upright_box_support((90, 50, 95, 90), (Q(0), Q(2), Q(1, 5)))
    with pytest.raises(ValueError):
        upright_box_support((90, 50, 95, True), dimensions)
    for base in ((Q(0), Q(1)), (Q(1), Q(2))):
        support = UprightSupport((Q(1), Q(1)), (Q(8), Q(8)), base, (Q(7), Q(9)))
        assert upright_support_side(support) == "ambiguous"

    with pytest.raises(ValueError):
        UprightSupport((Q(1), Q(0)), (Q(8), Q(8)), (Q(0), Q(2)), (Q(7), Q(9)))
    with pytest.raises(ValueError):
        UprightSupport((Q(1), Q(1)), (Q(8), Q(8)), (Q(0), Q(2)), (Q(-1), Q(9)))
    with pytest.raises(ValueError):
        UprightSupport((Q(1), Q(2)), (Q(8), Q(8)), (Q(0), Q(1)), (Q(7), Q(9)))


def test_interval_support_scale_uncertainty_and_exact_limit():
    from sanvic.offline_virtual_lab import (
        upright_box_interval_support, upright_box_support, upright_support_side,
    )

    scene = SCENES["translation"]
    dims = truth_at(scene, Q(0)).dimensions
    for t, expected in ((Q(0), "left"), (Q(1), "right")):
        box = _silhouette_box(scene, t)
        point = upright_box_support(box, dims)
        assert point == upright_box_interval_support(box, tuple((v, v) for v in dims))
        narrow = upright_box_interval_support(box, tuple((v * Q(99, 100), v * Q(101, 100))
                                                        for v in dims))
        wide = upright_box_interval_support(box, tuple((v / 2, v) for v in dims))
        assert point is not None and narrow is not None and wide is not None
        assert upright_support_side(narrow) == expected
        assert upright_support_side(wide) == "ambiguous"
        # The wide case must retain both worlds producing the same pixels.
        for candidate in (scene, SCENES["scaled_no_gate"]):
            for x, _, z in truth_at(candidate, t).base:
                assert wide.base_x[0] <= x <= wide.base_x[1]
                assert wide.base_depth[0] <= z <= wide.base_depth[1]


def test_interval_support_generated_oracle_and_monotonicity():
    from random import Random

    from sanvic.offline_virtual_lab import upright_box_interval_support

    rng = Random(392)
    checked = 0
    for _ in range(1200):
        # Independently vary all three dimensions; project the eight corners
        # without calling the fixture renderer or the interval solver.
        w, h, d = (Q(rng.randint(10, 40), 100), Q(rng.randint(100, 250), 100),
                   Q(rng.randint(10, 60), 100))
        x, z = Q(rng.randint(50, 180), 100), Q(rng.randint(600, 1000), 100)
        us = [80 + 160 * (x + dx) / (z + dz) for dx in (-w / 2, w / 2)
              for dz in (-d / 2, d / 2)]
        vs = [90 - 160 * y / (z + dz) for y in (Q(0), h) for dz in (-d / 2, d / 2)]
        box = tuple(round(v) + rng.randint(-1, 1) for v in (min(us), min(vs), max(us), max(vs)))
        narrow = tuple((v * Q(9, 10), v * Q(11, 10)) for v in (w, h, d))
        wide = tuple((v * Q(4, 5), v * Q(6, 5)) for v in (w, h, d))
        if not (80 < box[0] - 2 <= box[2] + 2 < 159 and box[0] <= box[2]
                and 0 < box[1] - 2 and box[1] + 2 < 90 and box[1] < box[3] < 127):
            continue
        first = upright_box_interval_support(box, narrow, pixel_error=Q(3, 2))
        second = upright_box_interval_support(box, wide, pixel_error=Q(2))
        assert first is not None and second is not None
        for key, lo, hi in (("center_x", x, x), ("center_depth", z, z),
                            ("base_x", x - w / 2, x + w / 2),
                            ("base_depth", z - d / 2, z + d / 2)):
            a, b = getattr(first, key), getattr(second, key)
            assert b[0] <= a[0] <= lo <= hi <= a[1] <= b[1]
        checked += 1
    assert checked >= 1000


def test_interval_support_validation_and_unsupported_error():
    from sanvic.offline_virtual_lab import upright_box_interval_support

    dims = ((Q(1, 5), Q(1, 4)), (Q(2), Q(3)), (Q(1, 5), Q(1, 3)))
    box = (91, 50, 95, 90)
    for error in (Q(-1), 0.5, True):
        with pytest.raises(ValueError):
            upright_box_interval_support(box, dims, pixel_error=error)
    for bad in (((Q(0), Q(1)), *dims[1:]), ((Q(2), Q(1)), *dims[1:]),
                ((1, Q(2)), *dims[1:])):
        with pytest.raises(ValueError):
            upright_box_interval_support(box, bad)
    assert upright_box_interval_support(box, dims, pixel_error=Q(12)) is None
    assert upright_box_interval_support((91, 50, 95, 92), dims) is None
    assert upright_box_interval_support((91, 50, 150, 90), dims) is None

def test_coupled_support_exact_depth_contrast_and_point_limit():
    from sanvic.offline_virtual_lab import (
        upright_box_coupled_support, upright_box_interval_support, upright_box_support,
        upright_support_side,
    )

    dims = ((Q(1, 10), Q(3, 10)), (Q(19, 10), Q(21, 10)), (Q(1, 10), Q(3, 10)))
    box = (102, 40, 104, 90)
    relaxed = upright_box_interval_support(box, dims)
    exact = upright_box_coupled_support(box, dims)
    assert relaxed is not None and exact is not None
    assert relaxed.base_depth[1] == Q(2339, 330)
    assert exact.base_depth[1] == Q(9920, 1419)
    assert upright_support_side(relaxed) == "ambiguous"
    assert upright_support_side(exact) == "outside_depth"
    for t in TIMES:
        scene = SCENES["translation"]
        point = truth_at(scene, t).dimensions
        box = _silhouette_box(scene, t)
        assert upright_box_coupled_support(box, tuple((v, v) for v in point)) == (
            upright_box_support(box, point)
        )
    assert upright_box_coupled_support((91, 50, 150, 90), dims) is None
    assert upright_box_coupled_support((80, 50, 95, 90), dims) is None
    with pytest.raises(ValueError):
        upright_box_coupled_support(box, dims, pixel_error=Q(-1))


def test_coupled_support_generated_oracle_and_containment():
    from random import Random

    from sanvic.offline_virtual_lab import upright_box_coupled_support, upright_box_interval_support

    rng = Random(396)
    tightened = 0
    for _ in range(1200):
        w, h, d = (Q(rng.randint(10, 40), 100), Q(rng.randint(100, 250), 100),
                   Q(rng.randint(10, 60), 100))
        x, z = Q(rng.randint(50, 180), 100), Q(rng.randint(600, 1000), 100)
        us = [80 + 160 * (x + dx) / (z + dz) for dx in (-w / 2, w / 2)
              for dz in (-d / 2, d / 2)]
        vs = [90 - 160 * y / (z + dz) for y in (Q(0), h) for dz in (-d / 2, d / 2)]
        box = tuple(round(v) + rng.randint(-1, 1) for v in (min(us), min(vs), max(us), max(vs)))
        dims = tuple((v * Q(9, 10), v * Q(11, 10)) for v in (w, h, d))
        wide_dims = tuple((v * Q(4, 5), v * Q(6, 5)) for v in (w, h, d))
        relaxed = upright_box_interval_support(box, dims, pixel_error=Q(3, 2))
        exact = upright_box_coupled_support(box, dims, pixel_error=Q(3, 2))
        wide = upright_box_coupled_support(box, wide_dims, pixel_error=Q(2))
        assert relaxed is not None and exact is not None and wide is not None
        for key, lo, hi in (("center_x", x, x), ("center_depth", z, z),
                            ("base_x", x - w / 2, x + w / 2),
                            ("base_depth", z - d / 2, z + d / 2)):
            a, b, c = (getattr(s, key) for s in (relaxed, exact, wide))
            assert a[0] <= b[0] <= lo <= hi <= b[1] <= a[1]
            assert c[0] <= b[0] <= b[1] <= c[1]
        tightened += relaxed != exact
    assert tightened == 602
