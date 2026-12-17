import numpy as np
import pytest

from sanvic.offline_bottle_tracking import VisualTrack
from sanvic.offline_plane_projection import PlaneProjection
from sanvic.temporal import ObservationRef, SessionClock
from tools.physical_tracking_lab import ContactWitness, compose_contact_tracks_lab, run_tracking_lab


def clock():
    return SessionClock('lab', 'generated', 'video_position', 'reported', 40_000_000)


def image():
    a = np.full((120, 180), 80, np.uint8)
    a[40:70, 50:90] = np.random.default_rng(16).integers(0, 256, (30, 40), np.uint8)
    return a


def test_equivalent_partitions_preserve_global_rows_and_abstention():
    times = tuple(i*40_000_000 for i in range(277))
    def run(blocks):
        frames = ((ObservationRef('generated', t, i), None if i == 270 else image())
                  for i, t in enumerate(times))
        return run_tracking_lab(clock(), frames, seed_box=(50, 40, 90, 70), expected_blocks=blocks)
    a, b = run((times[:256], times[256:])), run((times[:254], times[254:]))
    assert a.physical == b.physical
    assert a.tracks == b.tracks
    assert a.physical.complete and a.physical.observations == 277
    assert a.physical.abstentions == 277 and a.physical.candidate is None
    assert not a.physical.verified_coverage
    assert [a.tracks[i].segment for i in (254, 255, 256, 269, 270, 271)] == [1, 1, 1, 1, None, 2]
    assert a.update_wall_ns['p99'] is not None


@pytest.mark.parametrize('mode', ['short', 'error', 'cancelled', 'tail'])
def test_source_failure_cancel_and_tail_never_emit_and_close(mode):
    closed = []
    def source():
        try:
            yield ObservationRef('generated', 0, 0), image()
            if mode == 'error':
                raise OSError('generated source error')
            if mode != 'short':
                yield ObservationRef('generated', 40_000_000, 1), image()
            if mode == 'tail':
                yield ObservationRef('generated', 80_000_000, 2), image()
        finally:
            closed.append(True)
    r = run_tracking_lab(clock(), source(), seed_box=(50, 40, 90, 70),
                         expected_blocks=((0, 40_000_000),),
                         close_reason='cancelled' if mode == 'cancelled' else 'source_closed')
    assert r.physical.candidate is None and not r.physical.complete
    assert closed == [True]


def test_invalid_schedule_never_opens_source_and_closes_tracker():
    opened = []
    def source():
        opened.append(True)
        yield ObservationRef('generated', 0, 0), image()
    with pytest.raises(ValueError):
        run_tracking_lab(clock(), source(), seed_box=(50, 40, 90, 70), expected_blocks=((1,),))
    assert not opened


def contact_trial(centers, *, loss=None, mismatch=False, verified=True, split=2,
                  support=True, connected=True, continuity=True,
                  outer=False, outer_verified=True, diameter=20, touch=True):
    times = tuple(i*40_000_000 for i in range(len(centers)))
    closed = []
    calls = []

    def tracks():
        try:
            for i, t in enumerate(times):
                ref = ObservationRef('generated', t, i)
                valid = i != loss
                segment = None if not valid else 2 if loss is not None and i > loss else 1
                yield VisualTrack(ref, (centers[i], 20) if valid else None,
                                  ((10, 10), (20, 10), (20, 20), (10, 20)) if valid else None,
                                  segment, 'generated')
        finally:
            closed.append(True)

    def provider(track):
        calls.append(track.ref.frame_index)
        center = centers[track.ref.frame_index]
        points = tuple((x, 20, x, 20) for x in (center-10, center+10))
        ref = ObservationRef('other', 0, 0) if mismatch else track.ref
        if outer:
            regions = points if center == 50 and touch else ()
            return ContactWitness(ref, regions, support, connected, continuity,
                                  (center-10, 10, center+10, 30), outer_verified)
        return ContactWitness(ref, points, support, connected, continuity)

    blocks = (times[:split], times[split:]) if split < len(times) else (times,)
    d = compose_contact_tracks_lab(
        clock(), tracks(), expected_blocks=blocks, provider=provider,
        projection=PlaneProjection((1, 0, -50, 0, 0, 1), (0, 0, 100, 100), 0),
        diameter_upper_mm=diameter, calibration_verified=verified,
        calibration_id='generated-calibration',
        scale_mm=50, margin=.08, max_gap_ns=80_000_000, max_crossing_ns=2_000_000_000,
        close_reason='source_closed',
    )
    assert closed == [True]
    return d, calls


def test_contact_composition_crossing_and_non_crossing():
    for centers in ((20, 50, 80), (80, 50, 20)):
        d, calls = contact_trial(centers)
        assert d.complete and d.candidate is not None and d.abstentions == 0
        assert calls == [0, 1, 2]
    d, _ = contact_trial((20, 25, 30))
    assert d.complete and d.candidate is None and d.abstentions == 0


def test_contact_composition_loss_unverified_and_unbound():
    d, calls = contact_trial((20, 50, 80, 80), loss=1)
    assert d.complete and d.candidate is None and d.abstentions >= 2
    assert calls == [0, 3]
    d, calls = contact_trial((20, 50, 80), verified=False)
    assert d.complete and d.reason == 'calibration_missing' and d.abstentions == 3
    assert calls == []
    d, _ = contact_trial((20, 50, 80), mismatch=True)
    assert not d.complete and d.candidate is None and d.reason == 'source_failed'


@pytest.mark.parametrize('flags', [{'support': False}, {'connected': False}, {'continuity': False}])
def test_contact_composition_requires_independent_claims(flags):
    d, _ = contact_trial((20, 50, 80), **flags)
    assert d.complete and d.candidate is None and d.abstentions == 3


def test_contact_composition_preserves_block_seam():
    centers = (20,)*255 + (50, 80) + (80,)*20
    a, _ = contact_trial(centers, split=256)
    b, _ = contact_trial(centers, split=254)
    assert a == b and a.complete and a.candidate is not None
    assert a.observations == 277 and a.abstentions == 0


@pytest.mark.parametrize('bad_ref', [
    ObservationRef('other', 0, 0), ObservationRef('generated', 1, 0),
    ObservationRef('generated', 0, 1),
])
def test_contact_provider_not_called_for_mismatched_agenda(bad_ref):
    track = VisualTrack(bad_ref, (20, 20), ((10, 10),)*4, 1, 'generated')

    def provider(_track):
        pytest.fail('provider called for invalid binding')

    d = compose_contact_tracks_lab(
        clock(), iter((track,)), expected_blocks=((0,),), provider=provider,
        projection=PlaneProjection((1, 0, -50, 0, 0, 1), (0, 0, 100, 100), 0),
        diameter_upper_mm=20, calibration_verified=True, calibration_id='generated-calibration',
        scale_mm=50, margin=.08, max_gap_ns=80_000_000, max_crossing_ns=2_000_000_000,
        close_reason='source_closed',
    )
    assert d.reason == 'observation_mismatch' and not d.complete and d.candidate is None


def test_contact_composition_return_to_origin():
    d, _ = contact_trial((20, 50, 20))
    assert d.complete and d.candidate is None and d.abstentions == 0


@pytest.mark.parametrize('centers', [(20, 50, 80), (80, 50, 20)])
def test_outer_contact_composes_without_diameter(centers):
    d, calls = contact_trial(centers, outer=True, diameter=None)
    assert d.complete and d.candidate is not None and d.abstentions == 0
    assert calls == [0, 1, 2]


@pytest.mark.parametrize('flags', [
    {'touch': False}, {'outer_verified': False}, {'support': False},
    {'connected': False}, {'continuity': False}, {'loss': 1},
])
def test_outer_contact_does_not_promote_uncertainty(flags):
    d, _ = contact_trial((20, 50, 80), outer=True, diameter=None, **flags)
    assert d.complete and d.candidate is None and d.abstentions > 0


def test_outer_contact_keeps_non_crossing_and_seam():
    d, _ = contact_trial((20, 25, 30), outer=True, diameter=None)
    assert d.complete and d.candidate is None and d.abstentions == 0
    centers = (20,)*255 + (50, 80) + (80,)*20
    a, _ = contact_trial(centers, outer=True, diameter=None, split=256)
    b, _ = contact_trial(centers, outer=True, diameter=None, split=254)
    assert a == b and a.candidate is not None
