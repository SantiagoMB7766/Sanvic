from dataclasses import asdict, replace
from hashlib import sha256

import pytest

from sanvic.action_demo import SYNTHETIC, deliver, fixture
from sanvic.offline_action_evaluation import ReferenceAction
from sanvic.offline_crossing_evaluation import Reference, Span, Trial
from sanvic.temporal import Interval
from test_support_provenance import plan
from tools.mvp16 import canonical, fingerprint
from tools.support_temporal import (
    ProfileFrame, action_trial, aggregate_crossings, compare_profiles, crossing_support,
)


def test_unassigned_exposure_and_no_publishable_identifiers():
    window = Span(0, 10)
    trials = (Trial("private", "private-group", window, "positive", (), (), Reference(window, 1)),)
    args = dict(scheduled={"private": 10, "omitted": 80}, tolerance_ns=0)
    report = crossing_support(trials, **args, seed=2, replicates=2)
    assert report["unassigned_ns"] == 80 and report["metrics"].fn == 1
    assert report["delay_p95_including_misses_ns"] is None
    assert report["metrics"].negative_fp_per_hour is None
    with pytest.raises(ValueError, match="partial"):
        aggregate_crossings(trials, **args, minimum_groups=1, export_authorized=True)
    args["scheduled"].pop("omitted")
    with pytest.raises(PermissionError):
        aggregate_crossings(trials, **args, minimum_groups=2, export_authorized=True)
    with pytest.raises(PermissionError):
        aggregate_crossings(trials, **args, minimum_groups=1, export_authorized=False)
    result = aggregate_crossings(trials, **args, minimum_groups=1, export_authorized=True)
    assert "private" not in str(result) and "delay_upper_ns" not in result


def test_same_numeric_output_is_not_same_event_coverage():
    events = []
    deliver(fixture(), events.append)
    e, = events
    base, _ = plan()
    duration = int(e.duration_ns)
    interval = Interval(int(e.start_ns), int(e.end_ns))
    reviewed = (Interval(0, duration),)
    reference = (ReferenceAction(0, interval),)
    cuts = {"s": ()}
    frames = [ProfileFrame("s", i, int(ns), "b"*64, True, decision, scores, None)
              for i, (ns, decision, scores) in enumerate((
                  (e.start_ns, "lift", (.9, .1, 0)), (e.confirmation_ns, "lift", (.9, .1, 0)),
                  (e.end_ns, "background", (0, 0, 1))))]
    ledger = sha256("".join(canonical((x.session, x.index, x.pts_ns, x.pixels, True))+"\n"
                            for x in frames).encode()).hexdigest()
    a = replace(base, candidate=e.model_sha256, profile=e.profile_sha256, admissions=ledger,
                reference=fingerprint([["s", "g", duration, [asdict(reviewed[0])], [asdict(reference[0])]]]),
                protocol=fingerprint([cuts, 1, 2, 0]))
    b = replace(a, profile="e"*64)
    args = dict(clip=e.clip_id, context=e.context_id, session="s", group="g", duration_ns=duration,
                reviewed=reviewed, reference=reference)
    one = action_trial(a, tuple(events), **args, approved_seal=a.seal, observed=reviewed)
    two = action_trial(b, (), **args, approved_seal=b.seal, observed=())

    def compare(other):
        return compare_profiles((a, b), (frames, other), ((one,), (two,)), approved=(a.seal, b.seal),
                                cuts_by_session=cuts, iou_numerator=1, iou_denominator=2,
                                max_transition_gap_ns=0)

    result = compare([*frames[:2], replace(frames[-1], abstention="cut")])
    assert result["max_absolute_score_delta"] == 0 and result["abstention_changes"] == 1
    assert result["temporal"].total.candidate.counts.fn == 1
    assert result["sessions_with_event_changes"] == 1
    with pytest.raises(ValueError, match="inputs"):
        compare([replace(frames[0], pixels="c"*64), *frames[1:]])
