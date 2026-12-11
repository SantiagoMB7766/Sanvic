import numpy as np
import pytest

from sanvic.offline_physical_replay import replay_image_geometry


GEOMETRY = dict(hue=(90, 135), saturation_min=80, value_min=40, min_area=4,
                max_area=500, boundary_x=30, scale_px=30, padding_px=1)
PROFILE = dict(geometry=GEOMETRY, margin=.08, max_gap_ns=80,
               max_crossing_ns=200, max_step_px=12, min_area_ratio=.75)


def frame(x):
    image = np.zeros((40, 60, 3), np.uint8)
    if x is not None:
        image[10:20, x:x+10] = (255, 0, 0)
    return image


def run(xs, timestamps=None, **changes):
    schedule = tuple(range(0, 40*len(xs), 40))
    observed = schedule if timestamps is None else timestamps
    return replay_image_geometry(((t, frame(x)) for t, x in zip(observed, xs)),
                                 expected_ns=schedule, **(PROFILE | changes))


@pytest.mark.parametrize('xs', [(37, 31, 25, 19, 13), (13, 19, 25, 31, 37)])
def test_image_crossing_only(xs):
    report = run(xs)
    assert report.complete and report.image_bracket == (0, 1, 4)
    assert report.image_coverage_ns == 160
    assert report.reason == 'image_bracket_only'
    assert not hasattr(report, 'event')
    assert not hasattr(report, 'physical_coverage_ns')


def test_no_crossing():
    assert run((37, 38, 39)).reason == 'no_unique_image_bracket'


def test_missing_after_candidate_blocks_bracket():
    r = run((37, 31, 25, 19, 13, None))
    assert r.complete and r.image_bracket is None
    assert r.reason == 'interrupted_image_geometry'
    assert r.image_coverage_ns == 160


def test_jump_is_not_continuity():
    r = run((37, 25, 13))
    assert r.image_bracket is None and r.image_coverage_ns == 0


def test_schedule_mismatch():
    r = run((37, 31, 25), (0, 40, 81))
    assert not r.complete and r.reason == 'timestamp_mismatch'
    assert len(r.rows) == 2 and r.image_bracket is None


def test_gap_even_if_expected():
    r = replay_image_geometry(((0, frame(37)), (81, frame(31))),
                              expected_ns=(0, 81), **PROFILE)
    assert r.complete and r.image_coverage_ns == 0
    assert r.reason == 'interrupted_image_geometry'


def test_early_end_and_extra():
    assert not replay_image_geometry([], expected_ns=(0,), **PROFILE).complete
    r = replay_image_geometry(((0, frame(37)), (40, frame(31))),
                              expected_ns=(0,), **PROFILE)
    assert r.reason == 'extra_observation' and not r.complete


def test_source_failure_and_cleanup():
    closed = []

    def source():
        try:
            yield 0, frame(37)
            raise RuntimeError('decode failed')
        finally:
            closed.append(True)

    r = replay_image_geometry(source(), expected_ns=(0, 40), **PROFILE)
    assert r.reason == 'source_failed' and not r.complete and closed == [True]


def test_multiple_crossings():
    r = run((37, 31, 25, 19, 13, 19, 25, 31, 37))
    assert r.complete and r.image_bracket is None
    assert r.reason == 'no_unique_image_bracket'


@pytest.mark.parametrize('schedule', [(), (1,), (0, 0), tuple(range(257))])
def test_invalid_schedule(schedule):
    with pytest.raises(ValueError):
        replay_image_geometry([], expected_ns=schedule, **PROFILE)


@pytest.mark.parametrize('xs,labels', [
    ((37, 31, 25, 19, 13), ('positive', 'unknown', 'straddling', 'unknown', 'negative')),
    ((13, 19, 25, 31, 37), ('negative', 'unknown', 'straddling', 'unknown', 'positive')),
])
def test_reference_agreement_with_unknowns(xs, labels):
    from sanvic.offline_physical_replay import compare_image_reference

    agreement = compare_image_reference(run(xs), labels)
    assert (agreement.known, agreement.unknown, agreement.matches,
            agreement.disagreements, agreement.omissions) == (3, 2, 3, 0, 0)
    assert agreement.bracket_status == 'consistent'


def test_reference_disagreement_and_omissions_include_tail():
    from sanvic.offline_physical_replay import compare_image_reference

    report = run((37, None, 25, 19, 13), (0, 40, 81))
    agreement = compare_image_reference(report, ('negative', 'positive', 'straddling',
                                                  'unknown', 'positive'))
    assert (agreement.known, agreement.unknown, agreement.matches,
            agreement.disagreements, agreement.omissions) == (4, 1, 0, 1, 3)
    assert agreement.bracket_status == 'not_established'


def test_reference_does_not_restore_lost_bracket():
    from sanvic.offline_physical_replay import compare_image_reference

    report = run((37, 31, None, 19, 13))
    agreement = compare_image_reference(report, ('positive', 'straddling', 'straddling',
                                                  'straddling', 'negative'))
    assert agreement.omissions == 1 and agreement.bracket_status == 'inconsistent'
    assert report.image_bracket is None


def test_reference_all_one_side():
    from sanvic.offline_physical_replay import compare_image_reference

    agreement = compare_image_reference(run((37, 38, 39)), ('positive',)*3)
    assert agreement.matches == 3 and agreement.bracket_status == 'no_crossing_observed'


@pytest.mark.parametrize('labels', [(), ('invalid',)*3, ('positive',)*2, ['positive']*3])
def test_invalid_reference(labels):
    from sanvic.offline_physical_replay import compare_image_reference

    with pytest.raises(ValueError):
        compare_image_reference(run((37, 38, 39)), labels)
