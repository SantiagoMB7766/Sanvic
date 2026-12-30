from dataclasses import asdict

import cv2
import numpy as np
import pytest

from sanvic.detection import Detection
from sanvic.temporal import ObservationRef
from test_offline_visual_roi import projection
from tools.visual_crossing_lab import compare_visual_crossing_lab, run_visual_crossing_lab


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


class FixtureDetector:
    """Contract double, not a neural model or independent reference."""

    def __init__(self, rows):
        self.rows = iter(rows)
        self.calls = 0

    def detect(self, frame):
        assert frame.shape == (180, 240, 3) and frame.dtype == np.uint8
        self.calls += 1
        return next(self.rows)


def bottle(shift=0):
    return Detection(39, 'bottle', .9, (50.+shift, 50., 110.+shift, 100.))


def hybrid(shifts, rows, *, boundary=50., eof=True):
    times = tuple(i*40_000_000 for i in range(len(shifts)))
    detector = FixtureDetector(rows)
    a = scene()
    status = []

    def source():
        try:
            for i, shift in enumerate(shifts):
                b = cv2.warpAffine(a, np.float32([[1, 0, shift], [0, 1, 0]]),
                                   (240, 180), borderValue=80)
                yield ObservationRef('lab', times[i], i), cv2.cvtColor(b, cv2.COLOR_GRAY2BGR)
            status.append('exhausted')
        finally:
            status.append('closed')

    try:
        result = run_visual_crossing_lab('lab', source(), expected_ns=times,
                                        source_closed=lambda: eof and 'exhausted' in status,
                                        seed_box=BOX, projection=projection(), boundary_mm=boundary,
                                        uncertainty_mm=0, max_span_ns=2_000_000_000,
                                        detector=detector)
    finally:
        assert status[-1] == 'closed'
    assert status == ['exhausted', 'closed']
    return result, detector.calls


def test_hybrid_preserves_supported_crossing_and_negative():
    shifts = tuple(range(0, 96, 4))
    report, calls = hybrid(shifts, [(bottle(s),) for s in shifts])
    assert report == lab(shifts)
    assert report.outcome == 'crossing' and calls == len(shifts)
    report, calls = hybrid([0]*3, [(bottle(),)]*3, boundary=500.)
    assert report == lab([0]*3, boundary=500.)
    assert report.outcome == 'no_crossing' and calls == 3


@pytest.mark.parametrize('bad', [
    (),
    (bottle(), bottle(10)),
    (Detection(39, 'bottle', .9, (5., 5., 20., 20.)),),
    (Detection(41, 'cup', .9, (50., 50., 110., 100.)),),
])
def test_hybrid_loss_does_not_bridge_even_after_recovery(bad):
    shifts = tuple(range(0, 96, 4))
    rows = [(bottle(s),) for s in shifts]
    rows[10] = bad
    report, calls = hybrid(shifts, rows)
    assert calls == len(shifts)
    assert report.outcome == 'abstain' and report.bracket is None
    assert 0 < report.observed < len(shifts)
    assert report.covered_ns < report.span_ns


def test_hybrid_missing_initial_support_never_reseeds():
    result, calls = hybrid([0, 0, 0], [(), (bottle(),), (bottle(),)], boundary=500.)
    assert calls == 1 and result.observed == 0
    assert result.outcome == 'abstain' and result.samples == 3


def test_hybrid_rejected_initial_box_never_reseeds():
    result, calls = hybrid([0, 0], [(bottle(80),), (bottle(),)])
    assert calls == 1 and result.observed == 0 and result.outcome == 'abstain'


def test_hybrid_rejects_invalid_detector_box_and_closes_source():
    with pytest.raises(ValueError, match='Invalid detector box'):
        hybrid([0, 0], [(bottle(),), (Detection(39, 'bottle', .9, (0., 0., 241., 180.)),)])


def test_hybrid_preserves_eof_guard():
    result, calls = hybrid([0, 0], [(bottle(),)]*2, boundary=500., eof=False)
    assert calls == 2 and result.outcome == 'abstain'
    assert result.reason == 'incomplete_clip' and result.bracket is None


def paired(shifts, rows, *, boundary=50., eof=True, bad_pts=False):
    times = tuple(i*40_000_000 for i in range(len(shifts)))
    detector = FixtureDetector(rows)
    a = scene()
    status = []

    def source():
        try:
            for i, shift in enumerate(shifts):
                b = cv2.warpAffine(a, np.float32([[1, 0, shift], [0, 1, 0]]),
                                   (240, 180), borderValue=80)
                status.append(i)
                ns = times[i]+1 if bad_pts and i == 1 else times[i]
                yield ObservationRef('lab', ns, i), cv2.cvtColor(b, cv2.COLOR_GRAY2BGR)
            status.append('exhausted')
        finally:
            status.append('closed')

    try:
        result = compare_visual_crossing_lab(
            'lab', source(), expected_ns=times, source_closed=lambda: eof and 'exhausted' in status,
            seed_box=BOX, projection=projection(), boundary_mm=boundary, uncertainty_mm=0,
            max_span_ns=2_000_000_000, detector=detector,
        )
    finally:
        assert status[-1] == 'closed'
    assert status == [*range(len(shifts)), 'exhausted', 'closed']
    assert result['timing']['detector']['calls'] == detector.calls
    return result


@pytest.mark.parametrize('bad', [False, True])
def test_pair_matches_separate_runs_and_consumes_source_once(bad):
    shifts = tuple(range(0, 96, 4))
    rows = [(bottle(s),) for s in shifts]
    if bad:
        rows[10] = ()
    result = paired(shifts, rows)
    assert result['baseline'] == asdict(lab(shifts))
    expected, calls = hybrid(shifts, rows)
    assert result['hybrid'] == asdict(expected)
    assert result['timing']['conversion']['calls'] == len(shifts)
    assert result['timing']['detector']['calls'] == calls
    assert sum(result['observation_pairs'].values()) == len(shifts)
    if bad:
        assert result['observation_pairs']['baseline_only'] > 0
    else:
        assert result['observation_pairs']['both_observed'] == len(shifts)
    assert result['outcome_agrees'] is not bad
    assert result['physical_event_emitted'] is False
    for stage in ('baseline_steps', 'hybrid_steps', 'conversion', 'detector'):
        assert result['timing'][stage]['p95_wall_ns'] >= 0


def test_pair_initial_detector_miss_preserves_baseline_and_stops_inference():
    result = paired([0]*3, [(), (bottle(),), (bottle(),)], boundary=500.)
    assert result['baseline']['outcome'] == 'no_crossing'
    assert result['hybrid']['outcome'] == 'abstain'
    assert result['observation_pairs']['baseline_only'] == 3
    assert result['timing']['detector']['calls'] == 1
    assert result['timing']['detector']['p95_wall_ns'] is None


def test_pair_incomplete_eof_invalidates_both_arms():
    result = paired([0]*3, [(bottle(),)]*3, boundary=500., eof=False)
    assert result['source_closed'] is False
    for mode in ('baseline', 'hybrid'):
        assert result[mode]['outcome'] == 'abstain'
        assert result[mode]['reason'] == 'incomplete_clip'
        assert result[mode]['bracket'] is None


def test_pair_invalid_pts_closes_source():
    with pytest.raises(ValueError, match='source profile'):
        paired([0]*3, [(bottle(),)]*3, bad_pts=True)


def test_pair_invalid_detector_closes_source():
    invalid = Detection(39, 'bottle', .9, (0., 0., 241., 180.))
    with pytest.raises(ValueError, match='Invalid detector box'):
        paired([0]*3, [(bottle(),), (invalid,), (bottle(),)])

def test_paired_partial_diagnostic_reuses_decode_detector_and_primary_tracks():
    rng = np.random.default_rng(61)
    seed = rng.integers(0, 256, (96, 96), np.uint8)
    cover = rng.integers(0, 256, (48, 96), np.uint8)
    weights = [0, .2, .4, .6, .8, 1., 1.]
    times = tuple(i*40_000_000 for i in range(len(weights)))

    def trial(enabled):
        detector = FixtureDetector([(Detection(39, 'bottle', .9, (30., 30., 146., 146.)),)]*len(times))
        status, tracks, regions = [], [], []

        def frames():
            try:
                for i, weight in enumerate(weights):
                    status.append(i)
                    image = np.full((180, 240), 80, np.uint8)
                    image[40:136, 40:136] = seed
                    image[88:136, 40:136] = cv2.addWeighted(seed[48:], 1-weight, cover, weight, 0)
                    yield ObservationRef('lab', times[i], i), cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
                status.append('exhausted')
            finally:
                status.append('closed')

        options = dict(partial_sink=regions.append, partial_permitted=lambda: True) if enabled else {}
        result = compare_visual_crossing_lab(
            'lab', frames(), expected_ns=times, source_closed=lambda: 'exhausted' in status,
            seed_box=(40, 40, 136, 136), projection=projection(), boundary_mm=50.,
            uncertainty_mm=0, max_span_ns=2_000_000_000, detector=detector,
            track_sink=tracks.append, **options)
        assert status == [*range(len(times)), 'exhausted', 'closed']
        assert detector.calls == result['timing']['detector']['calls'] == len(times)
        assert result['timing']['conversion']['calls'] == len(times)
        del result['timing']
        return result, tracks, regions

    ordinary, tracks, absent = trial(False)
    extended, same_tracks, regions = trial(True)
    assert ordinary == extended and tracks == same_tracks
    assert not absent
    assert any(row.ref.frame_index == 6 and row.side == 'top' for row in regions)


def test_partial_permission_before_detector_and_after_acknowledgement():
    times = (0, 40_000_000)
    live = [True]
    seen, closed = [], []
    detector = FixtureDetector([(bottle(),)]*2)

    def frames():
        try:
            for i, ns in enumerate(times):
                seen.append(i)
                yield ObservationRef('lab', ns, i), cv2.cvtColor(scene(), cv2.COLOR_GRAY2BGR)
        finally:
            closed.append(True)

    def run(gate, source, observe=None):
        return compare_visual_crossing_lab(
            'lab', source, expected_ns=times, source_closed=lambda: True,
            seed_box=BOX, projection=projection(), boundary_mm=50.,
            uncertainty_mm=0, max_span_ns=2_000_000_000, detector=detector,
            observe=observe, partial_sink=lambda _: pytest.fail('Unexpected partial'),
            partial_permitted=gate)

    with pytest.raises(PermissionError):
        run(lambda: False, frames())
    assert not seen and detector.calls == 0
    with pytest.raises(PermissionError):
        run(lambda: live[0], frames(), lambda *_: live.__setitem__(0, False))
    assert seen == [0] and closed == [True] and detector.calls == 1
