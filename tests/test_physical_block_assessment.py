"""Generated sessions exercise the real block producer and the grouped evaluator."""

from dataclasses import replace

import pytest

from sanvic.offline_crossing_evaluation import Reference, Span, Trial
from sanvic.offline_physical_decision import (
    FootprintEnvelope, PhysicalObservation, evaluate_physical_evidence_blocks_lab,
)
from sanvic.offline_physical_trial import (
    BlockPlan, PhysicalRun, assess_physical, assess_physical_blocks_lab,
)
from sanvic.temporal import ObservationRef, SessionClock


def session(name="a", *, length=258, crossing=255, label="positive",
            lost=None, calibrated=True, close="source_closed", width=256):
    times = tuple(40*i for i in range(length))
    blocks = tuple(times[i:i+width] for i in range(0, length, width))

    def observations():
        for i, t in enumerate(times):
            x = -20 if i < crossing else 0 if i == crossing else 20
            footprint = None if i == lost else FootprintEnvelope(x-5, x-4, x+4, x+5)
            yield PhysicalObservation(ObservationRef(name, t, i), footprint, True, True, True)

    decision = evaluate_physical_evidence_blocks_lab(
        SessionClock("generated", name, "video_position", "reported", 40), observations(),
        expected_blocks=blocks, scale_mm=100 if calibrated else None,
        calibration_id="fixture" if calibrated else None, margin=.08,
        max_gap_ns=80, max_crossing_ns=200, close_reason=close,
    )
    ref = None
    if label == "positive":
        t = times[crossing+1]
        ref = Reference(Span(t-1, t+1), 1)
    trial = Trial(name, "group"+name, Span(0, 40*length), label, (), (), ref)
    return BlockPlan(trial, blocks), PhysicalRun(name, times, decision)


@pytest.mark.parametrize("crossing", [255, 256, 4094])
def test_maximum_session_counts_one_crossing_even_at_seam(crossing):
    plan, run = session(length=4096, crossing=crossing)
    report = assess_physical_blocks_lab([plan], [run], tolerance_ns=0)
    m = report.assessment.total
    assert (m.windows, m.tp, m.fn, m.duplicates) == (1, 1, 0, 0)
    assert m.evaluable_ns == 40*4095+1
    assert report.assessment.delay_by_group(percentile=95).point.including_missed_ns == 1
    assert report.outcomes["positive"] == {"candidate": 1}
    with pytest.raises(ValueError):
        assess_physical([plan.trial], [run], tolerance_ns=0)


def test_missing_interrupted_occluded_and_ambiguous_are_distinct():
    cases = [
        session("a"), session("b", lost=256), session("c", close="cancelled"),
        session("d", label="ambiguous", calibrated=False), session("e", label="ambiguous"),
        session("f", label="negative", crossing=999),
    ]
    report = assess_physical_blocks_lab(
        (p for p, _ in cases), (r for _, r in cases[1:]), tolerance_ns=0,
    )
    assert report.outcomes == {
        "positive": {"missing": 1, "evidence_incomplete": 1, "incomplete": 1},
        "negative": {"no_candidate": 1},
        "ambiguous": {"calibration_missing": 1, "candidate": 1},
    }
    m = report.assessment.total
    assert m.fn == 3 and m.tp == 0
    assert m.ambiguous_emissions == m.mandatory_violations == 1
    assert m.negative_fp == 0 and m.negative_evaluable_ns == 40*257+1


def test_repartitioning_cannot_change_short_session_score():
    plan, run = session(length=17, crossing=8)
    expected = assess_physical([plan.trial], [run], tolerance_ns=0)
    for width in range(2, 18):
        other, prediction = session(length=17, crossing=8, width=width)
        assert prediction == run
        actual = assess_physical_blocks_lab([other], [prediction], tolerance_ns=0)
        assert actual.assessment == expected


@pytest.mark.parametrize("blocks", [
    (), ((),), ((0, 40), (40,)), ((0, 40), (20,)), ((False,),),
    (tuple(range(257)),), tuple((i,) for i in range(17)), ((0, 40*258),),
])
def test_even_missing_output_requires_valid_schedule(blocks):
    plan, _ = session()
    with pytest.raises(ValueError):
        assess_physical_blocks_lab([replace(plan, expected_blocks=blocks)], [], tolerance_ns=0)


def test_mismatched_times_or_inconsistent_abstention_rejected():
    plan, run = session(lost=255)
    for changed in (
        replace(run, expected_ns=(0, 41, *run.expected_ns[2:])),
        replace(run, expected_ns=(False, *run.expected_ns[1:])),
        replace(run, decision=replace(run.decision, reason="no_candidate")),
    ):
        with pytest.raises(ValueError):
            assess_physical_blocks_lab([plan], [changed], tolerance_ns=0)


def test_false_calibration_claim_rejected_and_separate_spans_preserved():
    plan, run = session(lost=128)
    assessment = assess_physical_blocks_lab([plan], [run], tolerance_ns=0).assessment
    assert assessment.total.evaluable_ns == 40*127+1 + 40*128+1
    bad = replace(run, decision=replace(run.decision, reason="calibration_missing"))
    with pytest.raises(ValueError, match="without calibration"):
        assess_physical_blocks_lab([plan], [bad], tolerance_ns=0)


def test_scheduled_but_unobserved_endpoint_is_not_coverage():
    plan, run = session(close="interrupted")
    partial = replace(run.decision, observations=len(run.expected_ns)-1)
    with pytest.raises(ValueError, match="unobserved endpoint"):
        assess_physical_blocks_lab([plan], [replace(run, decision=partial)], tolerance_ns=0)
