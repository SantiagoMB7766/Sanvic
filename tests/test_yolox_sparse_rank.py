"""Exact rank parity on validated synthetic YOLOX tensors; no model required."""

import numpy as np
import pytest

from sanvic.detection import _rank_candidates, _stable_top_k


def _previous(raw, threshold, top_k):
    eligible = np.flatnonzero(raw[:, 4] >= threshold)
    sparse = eligible.size < len(raw) // 2
    rows = raw[eligible] if sparse else raw
    classes = np.argmax(rows[:, 5:], axis=1)
    scores = rows[:, 4] * rows[np.arange(len(rows)), classes + 5]
    indices = np.flatnonzero(scores >= threshold)
    indices = _stable_top_k(scores, indices, top_k)
    return (eligible[indices] if sparse else indices, classes[indices], scores[indices])


def _oracle(raw, threshold, top_k):
    classes = np.argmax(raw[:, 5:], axis=1)
    scores = raw[:, 4] * raw[np.arange(len(raw)), classes + 5]
    rows = np.flatnonzero(scores >= threshold)
    rows = rows[np.argsort(-scores[rows], kind="stable")[:top_k]]
    return rows, classes[rows], scores[rows]


def _assert_exact(actual, expected):
    for a, b in zip(actual, expected, strict=True):
        assert a.dtype == b.dtype
        np.testing.assert_array_equal(a, b)
        assert a.tobytes() == b.tobytes()


@pytest.mark.parametrize("dtype", [np.float16, np.float32, np.float64, ">f4", ">f8"])
@pytest.mark.parametrize("count", [0, 1, 16, 128, 1000, 4199, 4200, 8400])
@pytest.mark.parametrize("layout", ["c", "f", "reversed", "strided", "readonly"])
def test_rank_matches_previous_and_full_stable_sort(dtype, count, layout):
    rng = np.random.default_rng(20261212)
    raw = (rng.integers(0, 9, size=(8400, 85)) / 8).astype(dtype)
    # Repeated classes/scores create exact ties; threshold equality is included.
    raw[:, 4] = 0.125
    chosen = rng.choice(len(raw), count, replace=False)
    raw[chosen, 4] = rng.choice([0.5, 0.75, 1.0], count)
    if layout == "f":
        raw = np.asfortranarray(raw)
    elif layout == "reversed":
        raw = raw[::-1, ::-1].copy()[:, ::-1]
    elif layout == "strided":
        parent = np.empty((8400, 170), dtype=dtype)
        parent[:, ::2] = raw
        raw = parent[:, ::2]
    elif layout == "readonly":
        raw.setflags(write=False)
    before = raw.tobytes()
    for threshold, top_k in ((0.5, 1), (0.5, 300), (0.5, 1000), (1.0, 50)):
        actual = _rank_candidates(raw, threshold, top_k)
        _assert_exact(actual, _previous(raw, threshold, top_k))
        _assert_exact(actual, _oracle(raw, threshold, top_k))
    assert raw.tobytes() == before


@pytest.mark.parametrize("dtype", [np.float16, np.float32, np.float64])
def test_score_threshold_rounding_and_class_ties(dtype):
    raw = np.zeros((8400, 85), dtype=dtype)
    raw[:4, 4] = [1, 1, 0.5, 0.5]
    raw[:4, 5:7] = [[0.4, 0.4], [0.4, 0.4], [0.8, 0.8], [0.8, 0.8]]
    for threshold in (0.4, float(np.nextafter(dtype(0.4), dtype(1))), 1e-10):
        _assert_exact(_rank_candidates(raw, threshold, 300), _oracle(raw, threshold, 300))


def test_array_subclass_uses_unchanged_path():
    class Tensor(np.ndarray):
        pass

    raw = np.zeros((8400, 85), dtype=np.float32).view(Tensor)
    for count in (0, 5, 4200):
        raw[:, 4:] = 0
        raw[:count, 4:7] = 1
        _assert_exact(_rank_candidates(raw, 0.4, 300), _previous(raw, 0.4, 300))
