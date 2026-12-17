import cv2
import numpy as np
import pytest

from sanvic.temporal import ObservationRef
from test_offline_visual_roi import projection
from tools.visual_crossing_lab import run_visual_crossing_lab


BOX = (55, 55, 105, 95)


def scene():
    a = np.full((180, 240), 80, np.uint8)
    a[55:95, 55:105] = np.random.default_rng(42).integers(0, 256, (40, 50), np.uint8)
    return a


def lab(shifts, *, lost=None, eof=True, boundary=50.):
    times = tuple(i*40_000_000 for i in range(len(shifts)))
    status = []
    a = scene()

    def source():
        try:
            for i, shift in enumerate(shifts):
                b = cv2.warpAffine(a, np.float32([[1, 0, shift], [0, 1, 0]]), (240, 180), borderValue=80)
                yield ObservationRef('lab', times[i], i), None if i == lost else b
            status.append('exhausted')
        finally:
            status.append('closed')

    result = run_visual_crossing_lab('lab', source(), expected_ns=times,
                                     source_closed=lambda: eof and 'exhausted' in status,
                                     seed_box=BOX, projection=projection(), boundary_mm=boundary,
                                     uncertainty_mm=0, max_span_ns=2_000_000_000)
    assert status == ['exhausted', 'closed']
    return result


def test_stream_crossing_no_crossing_and_loss():
    assert lab(range(0, 96, 4)).outcome == 'crossing'
    assert lab([0]*3, boundary=500.).outcome == 'no_crossing'
    assert lab(range(0, 96, 4), lost=10).outcome == 'abstain'


def test_decoder_closure_is_checked_after_frames():
    result = lab([0]*3, eof=False, boundary=500.)
    assert result.outcome == 'abstain' and result.reason == 'incomplete_clip'
    assert result.observed == 3 and result.bracket is None


def test_mismatched_pts_close_source_without_report():
    status = []

    def frames():
        try:
            yield ObservationRef('lab', 0, 0), scene()
            yield ObservationRef('lab', 41, 1), scene()
        finally:
            status.append('closed')

    with pytest.raises(ValueError, match='source profile'):
        run_visual_crossing_lab('lab', frames(), expected_ns=(0, 40), source_closed=lambda: True,
                                seed_box=BOX, projection=projection(), boundary_mm=500.,
                                uncertainty_mm=0, max_span_ns=2_000_000_000)
    assert status == ['closed']
