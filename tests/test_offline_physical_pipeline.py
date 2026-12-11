from dataclasses import replace

import cv2
import numpy as np
import pytest

from sanvic.offline_physical_pipeline import PlaneEvidence, evaluate_physical_pipeline
from sanvic.offline_plane_projection import PlaneProjection, nominal_strip_coefficients
from sanvic.temporal import Interval, SessionClock


CLOCK = SessionClock('lab', 'pipeline', 'video_position', 'reported', 40)
SHAPE = (60, 100, 3)
GEOMETRY = dict(hue=(100, 130), saturation_min=80, value_min=40,
                min_area=30, max_area=300, boundary_x=50, scale_px=100, padding_px=1)
# Affine member of the same transverse strip model as the nominal 160 mm fit.
COEFFICIENTS = nominal_strip_coefficients(
    ((10, 5), (90, 5), (90, 55), (10, 55)), 160, (0, 0, 100, 60),
)
PROJECTION = PlaneProjection(COEFFICIENTS, (0, 0, 100, 60), .25)


def evidence(lo, hi, **changes):
    return PlaneEvidence((lo, 20, lo+.1, 21), (hi, 20, hi+.1, 21),
                         **(dict(support_verified=True, footprint_verified=True,
                                 continuous=True) | changes))


def run(xs=(70, 50, 30), *, rows=None, source=None, times=None, **changes):
    times = times or tuple(40*i for i in range(len(xs)))
    if source is None:
        def source():
            for t, x in zip(times, xs):
                frame = np.zeros(SHAPE, np.uint8)
                frame[20:30, x-5:x+5] = (255, 0, 0)
                yield t, frame
        source = source()
    if rows is None:
        rows = [evidence(x-5, x+5) for x in xs]

    def provider(ref, frame):
        assert not frame.flags.writeable
        return rows[ref.frame_index]

    profile = dict(expected_ns=times, frame_shape=SHAPE, geometry=GEOMETRY,
                   projection=PROJECTION, calibration_verified=True,
                   calibration_id='calibration', scale_mm=100, provider=provider,
                   margin=.08, max_gap_ns=80, max_crossing_ns=200,
                   max_step_px=32, min_area_ratio=.75, close_reason='source_closed')
    return evaluate_physical_pipeline(CLOCK, source, **(profile | changes))


@pytest.mark.parametrize('xs,direction', [((70, 50, 30), -1), ((30, 50, 70), 1)])
def test_nominal_model_plus_external_error_and_verified_provider(xs, direction):
    r = run(xs)
    assert r.image.complete and r.physical.complete
    assert r.physical.candidate.direction == direction
    assert r.physical.candidate.evidence_frame_indexes == (0, 1, 2)
    assert r.physical.verified_coverage == (Interval(0, 80),)
    assert r.max_frame_bytes == 18000
    assert not hasattr(r, 'event') and not hasattr(r, 'fixture')


def test_same_side_is_complete_without_candidate():
    r = run((70, 72, 74))
    assert r.physical.complete and r.physical.reason == 'no_candidate'


@pytest.mark.parametrize('field', ['support_verified', 'continuous', 'footprint_verified'])
@pytest.mark.parametrize('index', [0, 1, 3])
def test_uncertainty_before_or_after_candidate_blocks_whole_session(field, index):
    rows = [evidence(x-5, x+5) for x in (70, 50, 30, 30)]
    rows[index] = replace(rows[index], **{field: False})
    r = run((70, 50, 30, 30), rows=rows)
    assert r.physical.candidate is None and r.physical.abstentions > 0


def test_nominal_fit_alone_cannot_enable_physical_candidate():
    r = run(calibration_verified=False)
    assert r.physical.reason == 'calibration_missing'
    assert r.physical.abstentions == 3 and not r.physical.verified_coverage
    assert r.physical.candidate is None


def test_missing_provider_and_uncertain_contact_are_abstentions():
    assert run(rows=[None]*3).physical.candidate is None
    rows = [evidence(65, 75), evidence(50, 55), evidence(25, 35)]
    assert run(rows=rows).physical.candidate is None
    assert run(projection=PlaneProjection(COEFFICIENTS, (0, 0, 100, 60), 20)).physical.candidate is None


def test_diagnostic_color_never_certifies_physical_geometry():
    r = run(rows=[None]*3)
    assert all(row.bounds is not None for row in r.image.rows)
    assert r.physical.candidate is None


def test_diagnostic_absence_does_not_override_an_independent_physical_provider():
    r = run(source=iter((40*i, np.zeros(SHAPE, np.uint8)) for i in range(3)))
    assert all(row.bounds is None for row in r.image.rows)
    assert r.physical.candidate is not None


@pytest.mark.parametrize('failure', ['raise', 'extra', 'shape', 'timestamp', 'short'])
def test_source_failure_or_tail_never_releases_an_earlier_candidate(failure):
    closed = []

    def source():
        try:
            for i in range(2 if failure == 'short' else 3):
                yield i*40, np.zeros(SHAPE, np.uint8)
            if failure == 'raise':
                raise RuntimeError('decode failed')
            if failure in ('extra', 'shape', 'timestamp'):
                yield (999 if failure == 'timestamp' else 120), np.zeros(
                    (30, 100, 3) if failure == 'shape' else SHAPE, np.uint8)
        finally:
            closed.append(True)

    if failure in ('shape', 'timestamp'):
        r = run((70, 50, 30, 30), source=source())
    else:
        r = run(source=source())
    assert closed == [True] and not r.physical.complete
    assert r.physical.candidate is None


def test_provider_failure_cleanup_and_no_source_mutation():
    frame = np.zeros(SHAPE, np.uint8)
    original = frame.copy()
    closed = []

    def source():
        try:
            for i in range(3):
                yield i*40, frame
        finally:
            closed.append(True)

    def bad_provider(ref, borrowed):
        borrowed[0, 0] = 255

    r = run(source=source(), provider=bad_provider)
    assert r.physical.candidate is None and closed == [True]
    assert np.array_equal(frame, original) and frame.flags.writeable


def test_cleanup_failure_withholds_result():
    def source():
        try:
            for i in range(3):
                yield i*40, np.zeros(SHAPE, np.uint8)
        finally:
            raise OSError('close failed')

    r = run(source=source())
    assert not r.physical.complete and r.physical.candidate is None


def test_cancel_gap_domain_and_multiple_candidates():
    assert run(close_reason='cancelled').physical.candidate is None
    assert run(times=(0, 81, 121)).physical.candidate is None
    rows = [evidence(65, 75), evidence(45, 55), evidence(100, 110)]
    assert run(rows=rows).physical.candidate is None
    r = run((70, 50, 30, 50, 70))
    assert r.physical.reason == 'multiple_candidates' and r.physical.candidate is None


def test_limit_and_profile_validation_do_not_consume_frames():
    calls = []

    def source():
        calls.append(True)
        yield 0, np.zeros(SHAPE, np.uint8)

    for changes in (dict(expected_ns=tuple(range(257))), dict(calibration_verified=1),
                    dict(projection=None), dict(frame_shape=(1000, 1000, 3))):
        with pytest.raises(ValueError):
            run(source=source(), **changes)
    assert not calls


def test_maximum_sequence_is_metadata_only_and_source_closes_once():
    r = run((70,)*256, max_crossing_ns=20000)
    assert r.physical.complete and r.physical.observations == 256
    assert len(r.image.rows) == 256 and r.max_frame_bytes == 18000
    assert not any(isinstance(v, np.ndarray) for row in r.image.rows
                   for v in (row.bounds, row.area_px, row.reason))


def test_global_opencv_settings_unchanged():
    threads = cv2.getNumThreads()
    run()
    assert cv2.getNumThreads() == threads
