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
