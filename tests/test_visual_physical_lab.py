"""Generated pixels and contact measurements, with references supplied only at scoring."""

from collections import Counter

import cv2
import numpy as np
import pytest

from sanvic.detection import Detection
from sanvic.offline_crossing_evaluation import Reference, Span, Trial
from sanvic.offline_physical_trial import BlockPlan, assess_physical_blocks_lab
from sanvic.offline_plane_projection import PlaneProjection
from sanvic.temporal import ObservationRef, SessionClock
from tools.physical_tracking_lab import ContactWitness, run_hybrid_contact_lab


STEP = 40_000_000
TIMES = tuple(i*STEP for i in range(13))
BLOCKS = (TIMES[:7], TIMES[7:])


class MarkerDetector:
    """Locate bright generated markers using pixels alone. Not a neural model."""

    def __init__(self):
        self.calls = 0

    def detect(self, frame):
        self.calls += 1
        mask = cv2.inRange(frame, (100, 100, 100), (255, 255, 255))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        return tuple(Detection(39, 'bottle', .9, (x-4, y-4, x+w+4, y+h+4))
                     for x, y, w, h in map(cv2.boundingRect, contours))


def exercise(name, *, direction=1, fault=None, at=6, calibrated=True, detector=None,
             permitted=lambda: True, closed=None, blocks=BLOCKS, lead=0):
    detector = MarkerDetector() if detector is None else detector
    status = [] if closed is None else closed
    times = tuple(i*STEP for i in range(lead+13))
    positions = [90+direction*(i-6)*5 if direction else 60 for i in range(13)]
    positions = [positions[0]]*lead + positions
    tile = np.random.default_rng(42).integers(101, 256, (30, 40, 1), dtype=np.uint8)

    def frames():
        try:
            for i, x in enumerate(positions):
                bgr = np.full((120, 180, 3), 40, dtype=np.uint8)
                bgr[40:70, x-20:x+20] = tile
                if i == at:
                    if fault == 'empty':
                        bgr[:] = 40
                    elif fault == 'two':
                        bgr[80:95, 10:25] = 255
                    elif fault == 'absent':
                        bgr = None
                    elif fault == 'short':
                        return
                    elif fault == 'decode':
                        raise OSError('generated read failure')
                yield ObservationRef(name, times[i], i), bgr
            status.append('eof')
        finally:
            status.append('closed')

    def evidence(track):
        i = track.ref.frame_index
        if fault == 'unknown' and i == at:
            return None
        x = positions[i]
        points = ((x-4, 70, x-4, 70), (x+4, 70, x+4, 70))
        return ContactWitness(track.ref, points, True, True, True)

    x = positions[0]
    return run_hybrid_contact_lab(
        SessionClock('fixture', name, 'video_position', 'reported', STEP), frames(),
        expected_blocks=blocks, grid_size=(180, 120), seed_box=(x-20, 40, x+20, 70),
        detector=detector, provider=evidence,
        projection=PlaneProjection((1, 0, -90, 0, 0, 1), (0, 0, 180, 120), 0),
        diameter_upper_mm=8, calibration_verified=calibrated, calibration_id='fixture',
        scale_mm=90, margin=.01, max_crossing_ns=STEP*4,
        source_closed=lambda: fault != 'open' and 'eof' in status, permitted=permitted,
    )


def test_pixels_to_grouped_evaluation_across_contact_seam():
    results = [exercise('a'), exercise('b', direction=-1), exercise('c', direction=0),
               exercise('d', fault='unknown'), exercise('e', calibrated=False)]
    assert results[3].missing_witnesses == 1
    assert results[4].witness_requests == 0
    assert results[4].run.decision.reason == 'calibration_missing'
    assert all(sum(r.visual_reasons.values()) == 13 for r in results)

    plans = []
    for name, label, direction in [('a', 'positive', 1), ('b', 'positive', -1),
                                   ('c', 'negative', None), ('d', 'ambiguous', None),
                                   ('e', 'positive', 1)]:
        reference = Reference(Span(7*STEP, 7*STEP+1), direction) if direction else None
        trial = Trial(name, name, Span(0, 13*STEP), label, (), (), reference)
        plans.append(BlockPlan(trial, BLOCKS))
    report = assess_physical_blocks_lab(plans, (r.run for r in results), tolerance_ns=0)
    metrics = report.assessment.total
    assert (metrics.tp, metrics.fn, metrics.fp_known, metrics.mandatory_violations) == (2, 1, 0, 0)
    assert report.outcomes['ambiguous'] == {'evidence_incomplete': 1}
    assert report.outcomes['negative'] == {'no_candidate': 1}
    delay = report.assessment.delay_by_group(percentile=95).point
    assert delay.conditional_ns == 0 and delay.including_missed_ns is None


@pytest.mark.parametrize('fault,reason', [
    ('empty', 'no_bottle'), ('two', 'multiple_bottles'), ('absent', 'missing_frame'),
])
def test_loss_is_attributed_and_recovery_cannot_bridge_it(fault, reason):
    result = exercise('a', fault=fault)
    assert result.visual_reasons[reason] == 1
    assert result.run.decision.candidate is None
    assert result.run.decision.abstentions >= 2
    assert result.witness_requests <= 11


def test_initial_failure_does_not_seed_from_later_detection():
    detector = MarkerDetector()
    result = exercise('a', fault='empty', at=0, detector=detector)
    assert detector.calls == 1
    assert result.visual_reasons == Counter(no_bottle=1, unseeded=12)
    assert result.witness_requests == 0


@pytest.mark.parametrize('fault', ['short', 'open', 'decode'])
def test_bad_closure_never_returns_a_provisional_candidate(fault):
    closed = []
    with pytest.raises(ValueError):
        exercise('a', fault=fault, at=11, closed=closed)
    assert closed.count('closed') == 1


def test_withdrawal_after_candidate_stops_before_next_frame():
    detector = MarkerDetector()
    closed = []
    with pytest.raises(PermissionError):
        exercise('a', detector=detector, permitted=lambda: detector.calls < 10, closed=closed)
    assert detector.calls == 10 and closed == ['closed']


def test_detector_disagreement_is_not_an_empty_detection():
    class Displaced(MarkerDetector):
        def detect(self, frame):
            detections = super().detect(frame)
            if self.calls == 7:
                return (Detection(39, 'bottle', .9, (5, 5, 25, 30)),)
            return detections

    result = exercise('a', detector=Displaced())
    assert result.visual_reasons.get('detector_disagreement') == 1
    assert 'no_bottle' not in result.visual_reasons
    assert result.run.decision.candidate is None


def test_preflight_bad_seam_and_withdrawn_grant_never_run_detector():
    detector = MarkerDetector()
    with pytest.raises(ValueError):
        exercise('a', detector=detector, blocks=(TIMES[:7], TIMES[6:]))
    with pytest.raises(PermissionError):
        exercise('a', detector=detector, permitted=lambda: 1)
    assert detector.calls == 0


def test_repartitioning_does_not_change_physical_result():
    expected = exercise('a')
    for split in (1, 6, 8, 12):
        assert exercise('a', blocks=(TIMES[:split], TIMES[split:])) == expected


def test_long_video_one_decode_per_tick_and_one_event_across_256():
    # Keep a static approach before moving the marker across the block cut.
    schedule = tuple(i*STEP for i in range(262))
    blocks = schedule[:256], schedule[256:]
    detector = MarkerDetector()
    report = exercise("long", detector=detector, blocks=blocks, lead=249)
    assert report.run.expected_ns == schedule
    assert detector.calls == report.witness_requests == 262
    assert report.run.decision.candidate.evidence_frame_indexes == (254, 255, 256)
    plan = Trial("long", "g", Span(0, 262*STEP), "positive", (), (),
                 Reference(Span(256*STEP, 256*STEP+1), 1))
    result = assess_physical_blocks_lab([BlockPlan(plan, blocks)], [report.run], tolerance_ns=0)
    assert result.assessment.total.tp == result.assessment.total.windows == 1
