from dataclasses import replace

import pytest

from sanvic.detection import Detection
from sanvic.offline_crossing import CrossingDecision
from sanvic.offline_crossing_evaluation import Reference, Span, Trial
from sanvic.offline_multi_crossing import GeometrySupport, OfflineMultiCrossing
from sanvic.offline_multi_crossing_evaluation import MultiCrossingPlan, evaluate_multi_crossing
from sanvic.temporal import Interval, ObservationRef


def ref(i, ns=None):
    return ObservationRef("lab", i*10 if ns is None else ns, i)


def plan():
    return MultiCrossingPlan(ref(0), (10, 20, 30, 40), 15, (
        Trial("lab", "family", Span(0, 50), "positive", (Span(0, 50),), (),
              Reference(Span(27, 31), 1)),
        Trial("lab", "family", Span(0, 50), "negative", (Span(0, 50),), ()),
        Trial("lab", "family", Span(0, 50), "ambiguous", (), ()),
    ))


def rows():
    batch = tuple(Detection(39, "bottle", .8, (x, 10, x+10, 20)) for x in (10, 60, 110))
    machine = OfflineMultiCrossing(ref(0), batch, grid_size=(200, 100),
                                   max_shift_px=12, duplicate_iou=.5, max_gap_ns=15,
                                   margin=.1, max_crossing_ns=50)
    result = []
    try:
        for i, bounds in enumerate(((-.8, -.3), (-.2, .2), (.3, .8), (.3, .8)), 1):
            supports = tuple(GeometrySupport(ref(i), j, j, d.box_xyxy, bounds, True)
                             for j, d in enumerate(batch))
            result.append(machine.update(ref(i), batch, scene_valid=True, supports=supports))
    finally:
        machine.close()
    return tuple(result)


def assess(p=None, predictions=None):
    return evaluate_multi_crossing(plan() if p is None else p,
                                   rows() if predictions is None else predictions, tolerance_ns=0)


def test_same_crossing_is_positive_false_and_mandatory_abstention_by_reference():
    result = assess()
    a, b, c = result.seeds
    assert a.metrics.tp == 1 and a.metrics.delay_upper_ns == (3,)
    assert b.metrics.fp_known == b.metrics.negative_fp == 1
    assert c.metrics.ambiguous_emissions == c.metrics.mandatory_violations == 1
    assert result.total.tp == result.total.fp_known == 1
    assert result.total.precision_known == .5 and result.total.recall == 1
    assert result.total.evaluable_ns == 62 and result.total.scheduled_ns == 150
    assert result.camera_scheduled_ns == 50 and result.output_coverage == 1
    assert all(s.supported_slots == 4 and s.support_ns == 31 for s in result.seeds)
    assert c.reference_evaluable_ns == 0 and c.metrics.evaluable_ns == 0


def test_missing_middle_does_not_hide_emissions_or_bridge_bracket():
    first, _, third, fourth = rows()
    result = assess(predictions=(first, third, fourth))
    a, b, c = result.seeds
    assert result.missing_frames == 1 and result.output_coverage == .75
    assert a.metrics.fn == a.metrics.fp_known == a.metrics.mandatory_violations == 1
    assert b.metrics.negative_fp == 1 and c.metrics.ambiguous_emissions == 1
    assert result.total.mandatory_violations == 3 and result.total.tp == 0
    assert all(s.broken_brackets == s.missing_slots == 1 and s.support_ns == 11 for s in result.seeds)
    assert result.total.delay_quantile_ns(50, include_missed=True) is None


def test_empty_prediction_keeps_all_object_windows_and_omissions():
    result = assess(predictions=())
    assert result.total.fn == 1 and result.total.windows == 3
    assert result.total.scheduled_ns == 150 and result.total.evaluable_ns == 0
    assert result.total.precision_known is None and result.output_coverage == 0
    assert all(s.missing_slots == 4 and s.abstentions == s.supported_slots == 0 for s in result.seeds)


def test_reference_gap_is_independent_of_candidate_support():
    p = plan()
    w = replace(p.windows[0], coverage=(Span(0, 19), Span(21, 50)))
    result = assess(replace(p, windows=(w, *p.windows[1:])))
    a = result.seeds[0]
    assert a.metrics.tp == 0 and a.metrics.fn == a.metrics.fp_known == 1
    assert a.metrics.mandatory_violations == 1 and a.broken_brackets == 0
    assert a.reference_evaluable_ns == 48 and a.support_ns == 31 and a.metrics.evaluable_ns == 29


def test_unsupported_emission_is_counted_even_if_the_candidate_claims_event():
    first, second, third, fourth = rows()
    bad = replace(third.crossings[0], support_status="geometry_missing")
    third = replace(third, crossings=(bad, *third.crossings[1:]))
    result = assess(predictions=(first, second, third, fourth))
    a = result.seeds[0]
    assert a.unsupported_nonabstentions == a.broken_brackets == 1
    assert a.metrics.fn == a.metrics.fp_known == a.metrics.mandatory_violations == 1
    assert result.seeds[1].broken_brackets == 0


def test_tied_clock_preserved_without_allowing_a_bridge():
    first, second, third, fourth = rows()
    second = replace(second, association=replace(second.association, ref=ref(2, 10)))
    third = replace(third, association=replace(third.association, ref=ref(3, 20)),
                    crossings=tuple(replace(x, decision=CrossingDecision("observation", "same_side"))
                                    for x in third.crossings))
    fourth = replace(fourth, association=replace(fourth.association, ref=ref(4, 30)),
                     crossings=tuple(replace(x, decision=CrossingDecision(
                         "event", "observed_crossing_candidate", Interval(10, 30), 1, (1, 3, 4)))
                                     for x in fourth.crossings))
    result = assess(replace(plan(), expected_ns=(10, 10, 20, 30)),
                    (first, second, third, fourth))
    assert all(s.broken_brackets == 1 for s in result.seeds)
    assert result.total.tp == 0 and result.total.mandatory_violations == 3


@pytest.mark.parametrize("change", [
    {"expected_ns": (10, 30, 20)}, {"expected_ns": (10, 20, 50)},
    {"max_gap_ns": True}, {"windows": ()},
])
def test_bad_plan_fails_before_reading_predictions(change):
    def source():
        pytest.fail("Source consumed before plan validation")
        yield
    with pytest.raises(ValueError):
        assess(replace(plan(), **change), source())


@pytest.mark.parametrize("change", [
    {"interval": Interval(11, 30)}, {"evidence_frame_indexes": (1, 2, 4)},
    {"evidence_frame_indexes": (True, 2, 3)}, {"direction": True},
    {"reason": "wrong"}, {"kind": "observation"},
])
def test_corrupt_evidence_is_rejected_not_silently_removed(change):
    first, second, third, fourth = rows()
    wrong = replace(third.crossings[0], decision=replace(third.crossings[0].decision, **change))
    third = replace(third, crossings=(wrong, *third.crossings[1:]))
    closed = []

    def source():
        try:
            yield from (first, second, third, fourth)
        finally:
            closed.append(True)

    with pytest.raises(ValueError):
        assess(predictions=source())
    assert closed == [True]


def test_duplicate_or_foreign_prediction_rejected():
    first, second, third, fourth = rows()
    foreign = replace(first, association=replace(first.association, ref=ObservationRef("other", 10, 1)))
    for predictions in ((first, first), (second, first), (foreign,),
                        (first, second, third, fourth, fourth)):
        with pytest.raises(ValueError):
            assess(predictions=predictions)


def test_duplicate_association_and_missing_seed_rejected():
    first = rows()[0]
    duplicate = replace(first.association.links[1], detection_index=0)
    bad = replace(first, association=replace(first.association,
                  links=(first.association.links[0], duplicate, first.association.links[2])))
    for prediction in (bad, replace(first, crossings=first.crossings[:2])):
        with pytest.raises(ValueError):
            assess(predictions=(prediction,))
