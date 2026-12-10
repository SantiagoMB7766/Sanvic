import cv2
import numpy as np
import pytest

from sanvic.offline_seed import _rank_candidates, select_seed


def select(image, roi=(32, 32, 96, 96), **kw):
    args = dict(patch_size=24, radius=12, min_texture=.025) | kw
    return select_seed(image, roi, **args)


def frame():
    return np.full((128, 128, 3), 100, np.uint8)


def test_selects_two_dimensional_texture_not_flat_center():
    image = frame()
    rng = np.random.default_rng(42)
    image[34:58, 34:58] = rng.integers(10, 245, (24, 24, 1), dtype=np.uint8)
    original = image.copy()
    seed = select(image)
    assert seed is not None and seed.texture >= .025 and seed.gradient_score > 0
    assert seed.box[0] < 58 and seed.box[1] < 58
    assert seed == select(image)
    np.testing.assert_array_equal(image, original)


def test_flat_roi_does_not_use_outside_texture():
    image = frame()
    image[:32] = 0
    image[:, 96:] = 255
    assert select(image) is None


def test_single_direction_abstains():
    image = frame()
    image[32:96, 32:96] = np.tile(np.arange(64, dtype=np.uint8)*3, (64, 1))[:, :, None]
    assert select(image) is None


def test_texture_threshold_and_exact_tracker_std():
    image = frame()
    rng = np.random.default_rng(5)
    image[32:96, 32:96] = rng.integers(98, 103, (64, 64, 1), dtype=np.uint8)
    assert select(image) is None
    image[32:96, 32:96] = rng.integers(30, 200, (64, 64, 3), dtype=np.uint8)
    seed = select(image)
    assert seed is not None
    x, y, x2, y2 = seed.box
    gray = cv2.cvtColor(image[y:y2, x:x2], cv2.COLOR_BGR2GRAY).astype(np.float32)/255
    assert seed.texture == float(gray.std())


def test_search_margin_and_small_roi():
    image = np.random.default_rng(9).integers(0, 256, (128, 128, 3), dtype=np.uint8)
    assert select(image, (0, 0, 24, 24)) is None
    assert select(image, (32, 32, 50, 50)) is None
    seed = select(image, (0, 0, 64, 64))
    assert seed is not None and min(seed.box[0]+12, seed.box[1]+12) >= 33


@pytest.mark.parametrize('roi', [(0, 0, 129, 10), (0, 0, 0, 1), (-1, 0, 50, 50), (True, 1, 50, 50), [0, 0, 50, 50]])
def test_invalid_roi(roi):
    with pytest.raises(ValueError):
        select(frame(), roi)


@pytest.mark.parametrize('kw', [{'patch_size': 7}, {'patch_size': True}, {'radius': 33}, {'radius': False}, {'min_texture': 0.001}, {'min_texture': float('nan')}])
def test_invalid_settings(kw):
    with pytest.raises(ValueError):
        select(frame(), **kw)


def test_invalid_frame_and_oversized_roi():
    with pytest.raises(ValueError):
        select(frame().astype(float))
    with pytest.raises(ValueError):
        select(np.zeros((200, 200, 3), np.uint8), (0, 0, 129, 129))


def test_tensor_matches_direct_search():
    rng = np.random.default_rng(108)
    image = rng.integers(0, 256, (128, 128, 3), dtype=np.uint8)
    roi = (40, 40, 55, 55)
    gray = cv2.cvtColor(image[40:55, 40:55], cv2.COLOR_BGR2GRAY).astype(np.float32)/255
    scores = []
    for y in range(8):
        for x in range(8):
            patch = gray[y:y+8, x:x+8].astype(np.float64)
            gx = np.diff(patch, axis=1)[:-1, :]
            gy = np.diff(patch, axis=0)[:, :-1]
            tensor = np.array([[np.mean(gx*gx), np.mean(gx*gy)],
                               [np.mean(gx*gy), np.mean(gy*gy)]])
            scores.append((np.linalg.eigvalsh(tensor)[0], x, y))
    best, x, y = max(scores)
    seed = select(image, roi, patch_size=8)
    assert seed is not None
    assert seed.box == (40+x, 40+y, 48+x, 48+y)
    assert seed.gradient_score == pytest.approx(best, abs=1e-12)


def test_maximum_roi_and_template():
    image = np.random.default_rng(11).integers(0, 256, (260, 260, 3), dtype=np.uint8)
    seed = select(image, (64, 64, 192, 192), patch_size=64, radius=32)
    assert seed is not None
    x, y, x2, y2 = seed.box
    assert 64 <= x < x2 <= 192 and 64 <= y < y2 <= 192
    assert x2-x == y2-y == 64


@pytest.mark.parametrize("count", [0, 1, 2, 128, 4096])
def test_lazy_rank_matches_reference_with_ties(count):
    rng = np.random.default_rng(99)
    score, var, distance = (rng.integers(0, 4, size=count) for _ in range(3))
    indices = np.flatnonzero(rng.random(count) > .2)
    expected = indices[np.lexsort((indices, distance[indices], -var[indices], -score[indices]))]
    assert list(_rank_candidates(indices, score, var, distance)) == list(expected)


def test_lazy_rank_does_not_sort_until_fallback(monkeypatch):
    score = np.array([3., 3., 3., 2.])
    var = np.array([2., 2., 1., 9.])
    distance = np.array([4, 4, 0, 0])
    def fail(*args):
        raise AssertionError("Unexpected eager sort")
    monkeypatch.setattr(np, "lexsort", fail)
    ranks = _rank_candidates(np.arange(4), score, var, distance)
    assert next(ranks) == 0
    with pytest.raises(AssertionError, match="Unexpected eager sort"):
        next(ranks)
