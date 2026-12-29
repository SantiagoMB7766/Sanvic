"""Generated metadata only. No physical observation or model claim."""

from dataclasses import replace
from fractions import Fraction

import pytest

from sanvic.offline_crossing_agenda import ScheduledSession
from sanvic.offline_crossing_evaluation import Reference, Span, Trial
from sanvic.offline_crossing_uncertainty import group_sensitivity
from sanvic.offline_physical_decision import (
    FootprintEnvelope, PhysicalObservation, evaluate_physical_evidence_blocks_lab,
    evaluate_physical_evidence_long_lab,
)
from sanvic.offline_physical_trial import (
    BlockPlan, PhysicalRun, assess_physical_agenda_lab, assess_physical_blocks_lab,
)
from sanvic.temporal import ObservationRef, SessionClock

S = 10**9


def case(n=4550, *, hz=5, crossing=None, lost=None, width=256, legacy=False):
    ticks = tuple(i*S//hz for i in range(n))
    blocks = tuple(ticks[i:i+width] for i in range(0, n, width))

    def rows():
        for i, t in enumerate(ticks):
            x = -20 if crossing is None or i < crossing else 0 if i == crossing else 20
            yield PhysicalObservation(ObservationRef("a", t, i),
                                      FootprintEnvelope(x-5, x-4, x+4, x+5),
                                      True, i != lost, True)

    producer = evaluate_physical_evidence_blocks_lab if legacy else evaluate_physical_evidence_long_lab
    decision = producer(
        SessionClock("generated", "a", "video_position", "reported", S//hz), rows(),
        expected_blocks=blocks, scale_mm=100, calibration_id="fixture", margin=.08,
        max_gap_ns=S//hz+1, max_crossing_ns=S, close_reason="source_closed",
    )
    ref = None
    if crossing is not None:
        t = ticks[crossing+1]
        ref = Reference(Span(t, t+1), 1)
    trial = Trial("a", "g", Span(0, n*S//hz), "positive" if ref else "negative", (), (), ref)
    return BlockPlan(trial, blocks), PhysicalRun("a", ticks, decision)


def score(plan, runs, **extra):
    schedule = {"a": ScheduledSession("g", plan.trial.window.end_ns), **extra}
    return assess_physical_agenda_lab((plan,), iter(runs), scheduled=schedule, tolerance_ns=0)


@pytest.mark.parametrize("hz", [5, 30])
def test_full_negative_keeps_unseen_tail_and_distinct_margins(hz):
    plan, run = case(910*hz, hz=hz)
    report = score(plan, [run])
    observed = (910*hz-1)*S//hz + 1
    assert report.assessment.total.negative_evaluable_ns == observed
    assert report.exposure_margins_ns(coverage=Fraction(19, 20), negative_ns=910*S) == (
        observed-910*S*19//20, observed-910*S,
    )
    assert report.outcomes["negative"] == {"no_candidate": 1}


def test_crossing_at_old_limit_and_interrupted_continuity():
    plan, run = case(crossing=4096)
    assert score(plan, [run]).assessment.total.tp == 1
    _, lost = case(crossing=4096, lost=4096)
    m = score(plan, [lost]).assessment.total
    assert (m.fn, m.tp, m.evaluable_ns) == (1, 0, 4547*(S//5)+2)
    assert score(plan, []).assessment.total.fn == 1
    with pytest.raises(ValueError):
        case(legacy=True)
    with pytest.raises(ValueError):
        assess_physical_blocks_lab([plan], [run], tolerance_ns=0)


def test_group_sensitivity_keeps_wholly_unassigned_time_and_tails():
    plan, run = case(5)
    report = score(plan, [run], a=ScheduledSession("g", 2*S), b=ScheduledSession("h", S))
    m = report.assessment
    assert m.total.scheduled_ns == 3*S
    assert m.by_group["h"].windows == 0
    assert report.agenda.total.unassigned_ns == 2*S
    sensitivity = group_sensitivity(m.by_group, replicates=10, seed=7)
    assert sensitivity.metrics["coverage_fraction"].leave_one_out == (
        ("g", 0), ("h", (4*S//5+1)/(2*S)),
    )


def test_native_clock_checked_even_without_predictions():
    plan, run = case(32768)
    assert score(plan, [run]).assessment.total.windows == 1
    with pytest.raises(ValueError):
        case(32769)
    with pytest.raises(ValueError):
        score(replace(plan, expected_blocks=plan.expected_blocks+((1,),)), [])
    with pytest.raises(ValueError):
        score(replace(plan, expected_blocks=((0, 1), (1,))), [])
    with pytest.raises(ValueError):
        score(plan, [replace(run, expected_ns=run.expected_ns[:-1])])
    with pytest.raises(ValueError):
        score(plan, [run, run])


def test_legacy_parity_under_different_block_cuts():
    plan, run = case(600, crossing=255, legacy=True)
    other, prediction = case(600, crossing=255, width=67)
    assert prediction == run
    expected = assess_physical_blocks_lab([plan], [run], tolerance_ns=0)
    actual = score(other, [prediction])
    assert actual.assessment == expected.assessment
    assert actual.outcomes == expected.outcomes
