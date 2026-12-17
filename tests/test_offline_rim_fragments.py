from collections import Counter
from itertools import combinations

import cv2
import numpy as np
import pytest

from sanvic.offline_rim_fragments import (
    _chains,
    _compatible,
    _condition,
    _group_edges,
    locate_fragmented_rims,
)


def _edges(ranges, *, axes=(72, 48), center=(110, 110), angle=15):
    edge = np.zeros((220, 220), np.uint8)
    for first, last in ranges:
        cv2.ellipse(edge, center, axes, angle, first, last, 255, 1)
    return edge


def _group(edge, offset=(0, 0), **kwargs):
    x, y = offset
    h, w = edge.shape
    return _group_edges(edge, (x, y, x+w, y+h), kwargs.get('min_axis', 6), 128, 1.5)


@pytest.mark.parametrize('ranges', [((0, 170), (185, 355)),
                                  ((0, 75), (90, 165), (180, 255), (270, 345))])
def test_fragmented_oracle(ranges):
    edge = _edges(ranges)
    result = _group(edge)
    assert result.candidates
    for candidate in result.candidates:
        ellipse = candidate.ellipse
        assert np.allclose(ellipse.center, (110, 110), atol=.8)
        assert np.allclose(sorted(ellipse.axes), (48, 72), atol=.8)
        assert ellipse.angular_bins >= 12
        assert len(candidate.fragments) >= 2
        assert candidate.conditioning >= .005
        assert len(candidate.fragment_support) == len(candidate.fragments)
        assert all(good*10 >= total*9 for good, total in candidate.fragment_support)
    assert max(len(c.fragments) for c in result.candidates) == len(ranges)


@pytest.mark.parametrize('ranges', [((0, 90),), ((0, 100), (180, 280))])
def test_insufficient_angular_support(ranges):
    result = _group(_edges(ranges))
    assert result.reason == 'insufficient_rim'
    assert not result.candidates


def test_concentric_competitors_are_retained():
    edge = np.zeros((256, 256), np.uint8)
    for radius in (55, 70):
        for first, last in ((0, 170), (185, 355)):
            cv2.ellipse(edge, (128, 128), (radius, radius), 0, first, last, 255, 1)
    result = _group(edge)
    assert result.reason == 'ambiguous_rims'
    assert len(result.candidates) == 2
    assert np.allclose(sorted(np.mean(c.ellipse.axes) for c in result.candidates), (55, 70), atol=.8)
    assert not set(result.candidates[0].fragments) & set(result.candidates[1].fragments)


def test_alternative_associations_not_silently_discarded():
    result = _group(_edges(((5, 85), (95, 175), (185, 265), (275, 355))))
    assert any(len(c.fragments) == 4 for c in result.candidates)
    assert len({c.fragments for c in result.candidates}) == len(result.candidates)
    if len(result.candidates) > 1:
        assert result.reason == 'ambiguous_rims'


def test_junction_splits_ring_from_ruler():
    edge = np.zeros((256, 256), np.uint8)
    cv2.ellipse(edge, (128, 128), (72, 48), 0, 0, 360, 255, 1)
    cv2.line(edge, (128, 0), (128, 80), 255, 1)
    result = _group(edge)
    assert result.chains == 2
    assert result.eligible == 1
    assert len(result.candidates) == 1
    assert np.allclose(result.candidates[0].ellipse.center, (128, 128), atol=.8)


def test_graph_partitions_links_without_diagonal_shortcut_or_wrap():
    edge = np.zeros((8, 8), np.uint8)
    edge[2, 1:6] = 255
    edge[3:6, 3] = 255
    edge[6, 7] = edge[7, 0] = 255
    chains = list(_chains(edge))
    observed = [tuple(sorted((a, b))) for path in chains for a, b in zip(path, path[1:])]
    expected = {(17, 18), (18, 19), (19, 20), (20, 21), (19, 27), (27, 35), (35, 43)}
    assert set(observed) == expected
    assert len(observed) == len(expected)


def test_translation_conditioning_and_axes():
    edge = _edges(((0, 170), (185, 355)))
    original = _group(edge).candidates[0]
    shifted = _group(edge, (700000, 700000)).candidates[0]
    assert np.allclose(np.array(shifted.ellipse.center)-700000, original.ellipse.center, atol=1e-6)
    assert shifted.ellipse.axes == original.ellipse.axes
    assert shifted.conditioning == pytest.approx(original.conditioning, abs=1e-10)


def test_degenerate_line_and_whole_fragment_veto():
    points = np.column_stack((np.arange(40.), np.zeros(40)))
    assert _condition(points) < .005
    theta = np.linspace(0, 2*np.pi, 40, endpoint=False)
    points = 30*np.column_stack((np.cos(theta), np.sin(theta)))
    points[:5] *= 2
    assert not _compatible(points, np.zeros(2), (30, 30), 0, 1.5)


def test_crop_rejected():
    result = _group(_edges(((0, 360),), center=(35, 110)))
    assert result.reason == 'insufficient_rim'


def test_blank_and_line():
    edge = np.zeros((220, 220), np.uint8)
    assert _group(edge).reason == 'insufficient_rim'
    cv2.line(edge, (5, 100), (210, 100), 255, 1)
    assert _group(edge).eligible == 0


@pytest.mark.parametrize('n, reason', [(3, 'candidate_limit'), (5, 'fragment_limit')])
def test_work_limits_fail_closed(n, reason):
    edge = np.zeros((256, 256), np.uint8)
    for i in range(n):
        for j in range(n):
            cv2.circle(edge, (25+45*i, 25+45*j), 12, 255, 1)
    result = _group(edge)
    assert result.reason == reason
    assert not result.candidates
    assert result.seed_fits <= 300


def test_edge_limit():
    result = _group(np.full((256, 256), 255, np.uint8))
    assert result.reason == 'edge_limit'
    assert result.seed_fits == result.chains == 0


def test_public_image_path():
    gray = np.zeros((200, 200), np.uint8)
    cv2.ellipse(gray, (100, 100), (60, 42), 18, 0, 360, 255, -1)
    result = locate_fragmented_rims(gray, (0, 0, 200, 200))
    assert result.reason == 'visual_hypothesis'
    assert np.allclose(result.candidates[0].ellipse.center, (100, 100), atol=1)
    assert not hasattr(result, 'selected')


@pytest.mark.parametrize('roi, kwargs', [((0, 0, 257, 256), {}), ((0, 0, 20, 20), {'canny': (120, 60)}),
                                        ((0, 0, 20, 20), {'residual_px': 0}), ((0, 0, 5, 20), {})])
def test_invalid_profile(roi, kwargs):
    with pytest.raises(ValueError):
        locate_fragmented_rims(np.zeros((256, 260), np.uint8), roi, **kwargs)


def test_chain_links_exhaustive_3x3():
    for mask in range(512):
        edge = np.array([(mask >> i) & 1 for i in range(9)], dtype=np.uint8).reshape(3, 3)
        vertices = set(np.flatnonzero(edge).tolist())
        expected = set()
        for a, b in combinations(sorted(vertices), 2):
            ay, ax = divmod(a, 3)
            by, bx = divmod(b, 3)
            dy, dx = abs(by-ay), abs(bx-ax)
            if max(dy, dx) != 1:
                continue
            if dy and dx and (ay*3+bx in vertices or by*3+ax in vertices):
                continue
            expected.add((a, b))
        paths = list(_chains(edge))
        actual = [tuple(sorted((a, b))) for path in paths for a, b in zip(path, path[1:])]
        assert len(actual) == len(set(actual))
        assert set(actual) == expected
        degrees = Counter(v for link in expected for v in link)
        for path in paths:
            assert all(degrees[v] == 2 for v in path[1:-1])
            if path[0] != path[-1]:
                assert degrees[path[0]] != 2 and degrees[path[-1]] != 2
        assert paths == list(_chains(edge[:, ::-1][:, ::-1]))


def test_chain_order_cycle_and_branch():
    edge = np.zeros((8, 8), np.uint8)
    edge[1, 1:4] = edge[3, 1:4] = 255
    edge[1:4, 1] = edge[1:4, 3] = 255
    edge[4:7, 2] = 255
    assert list(_chains(edge)) == [[26, 25, 17, 9, 10, 11, 19, 27, 26],
                                    [26, 34, 42, 50]]
