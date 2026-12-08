"""Exact ranking and decoder equivalence across sparsity and dtype."""

from unittest.mock import patch

import numpy as np
import pytest

from sanvic.detection import DetectionSettings, _rank_candidates, decode_output


def _baseline(raw, threshold, top_k):
    classes = np.argmax(raw[:, 5:], axis=1)
    scores = raw[:, 4] * raw[np.arange(len(raw)), classes + 5]
    candidates = np.flatnonzero(scores >= threshold)
    order = np.argsort(-scores[candidates], kind="stable")[:top_k]
    candidates = candidates[order]
    return candidates, classes[candidates], scores[candidates]


@pytest.mark.parametrize("dtype", [np.float16, np.float32, np.float64])
@pytest.mark.parametrize("count", [0, 1, 50, 4199, 4200, 8400])
@pytest.mark.parametrize("threshold", [0.25, 0.4, 1.0, 1e-10])
def test_exact_ranking(dtype, count, threshold):
    rng = np.random.default_rng(90)
    raw = rng.random((8400, 85)).astype(dtype)
    raw[:, 4] = 0
    indices = rng.choice(len(raw), size=count, replace=False)
    raw[indices, 4] = 1
    if count:
        raw[indices[0], 4] = threshold
        raw[indices[:min(count, 8)], 5:] = 1
    for view in (raw, raw[::-1]):
        expected = _baseline(view, threshold, 300)
        actual = _rank_candidates(view, threshold, 300)
        for a, b in zip(expected, actual):
            np.testing.assert_array_equal(a, b)


@pytest.mark.parametrize("count", [0, 50, 4199, 4200, 8400])
def test_decoder_equivalence_and_input_preservation(count):
    rng = np.random.default_rng(91)
    output = rng.random((1, 8400, 85), dtype=np.float32)
    output[0, :, 4] = 0.1
    output[0, rng.choice(8400, count, replace=False), 4] = 0.9
    before = output.copy()
    settings = DetectionSettings()
    with patch("sanvic.detection._rank_candidates", _baseline):
        expected = decode_output(output, (640, 640), (1, 1), settings)
    assert decode_output(output, (640, 640), (1, 1), settings) == expected
    np.testing.assert_array_equal(output, before)


@pytest.mark.parametrize("column,value", [(0, np.nan), (5, -0.01), (84, 1.01)])
def test_filtered_rows_are_still_validated(column, value):
    output = np.zeros((1, 8400, 85), dtype=np.float32)
    output[0, 8399, column] = value
    with pytest.raises(ValueError):
        decode_output(output, (640, 640), (1, 1), DetectionSettings())
