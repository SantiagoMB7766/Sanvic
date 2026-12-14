from dataclasses import replace

import pytest

from sanvic.offline_action_dino_evaluation import DinoReplay
from sanvic.offline_action_evaluation import (
    ActionTrial, PredictedAction, ReferenceAction, evaluate_action_trial,
)
from sanvic.offline_action_segment_evaluation import assemble_dino_original_trial
from sanvic.offline_action_segments import OriginalTimeline, SegmentMap
from sanvic.temporal import Interval


def inputs(offset=0):
    pts = tuple(offset + 10*i for i in range(6))
    original = OriginalTimeline("a"*64, "source", "group", "test", pts,
                                offset+60, (Interval(offset, offset+60),))
    maps = tuple(SegmentMap(f"c{i}", original.sha256, str(i+1)*64, "source", "group",
                            "test", first, pts[first:first+3], (0, 10, 20))
                 for i, first in enumerate((0, 3)))
    replays = tuple(DinoReplay(s.clip, "group", offset+30*(i+1),
                              (Interval(offset+10+30*i, offset+20+30*i),), (), i+1)
                    for i, s in enumerate(maps))
    return original, maps, replays


def test_seam_crossing_reference_and_tail_keep_original_denominator_and_fn():
    original, maps, replays = inputs()
    reference = (ReferenceAction(0, Interval(18, 32)),)
    joined = assemble_dino_original_trial(original, maps, replays, reference)
    direct = ActionTrial("source", "group", 60, original.reviewed,
                         (Interval(10, 20), Interval(40, 50)), reference, ())
    assert joined.trial == direct
    assert joined.trial.reference is reference
    assert joined.exposure.reviewed_ns == 60
    assert joined.exposure.within_segment_ns == 40
    assert joined.exposure.boundary_ns == 10
    assert joined.exposure.unrepresented_ns == 10
    assert joined.abstentions == 3
    report = evaluate_action_trial(joined.trial)
    assert report == evaluate_action_trial(direct)
    assert report.reviewed_ns == 60 and report.observed_ns == 20
    assert report.counts.fn == 1 and report.counts.tp == 0


def test_partial_or_empty_selection_cannot_hide_reference_in_missing_frames():
    original, maps, replays = inputs()
    reference = (ReferenceAction(1, Interval(35, 45)),)
    for selected, rows in ((maps[:1], replays[:1]), ((), ())):
        joined = assemble_dino_original_trial(original, selected, rows, reference)
        assert joined.trial.duration_ns == 60
        assert joined.trial.reviewed == original.reviewed
        assert evaluate_action_trial(joined.trial).counts.fn == 1
    empty = assemble_dino_original_trial(original, (), (), reference)
    assert empty.exposure.unrepresented_ns == 60 and empty.trial.observed == ()


def test_predictions_remain_separate_and_inputs_can_arrive_in_other_order():
    original, maps, replays = inputs()
    a = PredictedAction(0, Interval(10, 20), 15)
    b = PredictedAction(1, Interval(40, 50), 45)
    rows = (replace(replays[0], predicted=(a,)), replace(replays[1], predicted=(b,)))
    reference = (ReferenceAction(0, a.span), ReferenceAction(1, b.span))
    joined = assemble_dino_original_trial(original, maps[::-1], rows, reference)
    assert joined.trial.predicted == (a, b)
    assert evaluate_action_trial(joined.trial).counts.tp == 2
    assert joined.trial.observed == (Interval(10, 20), Interval(40, 50))


def test_original_pts_above_float_precision_are_unchanged():
    base = 2**53 + 1
    original, maps, replays = inputs(base)
    reference = (ReferenceAction(0, Interval(base+18, base+32)),)
    joined = assemble_dino_original_trial(original, maps, replays, reference)
    assert joined.trial.reference[0].span.start_ns == base+18
    assert joined.exposure.boundaries == (Interval(base+20, base+30),)


@pytest.mark.parametrize("mutation", [
    "missing", "extra", "duplicate", "group", "duration", "outside_observed",
    "outside_prediction", "abstentions", "label",
])
def test_replay_corruptions_fail_closed(mutation):
    original, maps, replays = inputs()
    if mutation == "missing":
        replays = replays[:1]
    elif mutation == "extra":
        replays += (replace(replays[0], clip="extra"),)
    elif mutation == "duplicate":
        replays = (replays[0], replays[0])
    else:
        changes = {
            "group": {"group": "other"},
            "duration": {"duration_ns": 31},
            "outside_observed": {"observed": (Interval(0, 25),)},
            "outside_prediction": {"predicted": (PredictedAction(0, Interval(0, 25), 5),)},
            "abstentions": {"abstentions": True},
            "label": {"predicted": (PredictedAction(2, Interval(10, 20), 15),)},
        }
        replays = (replace(replays[0], **changes[mutation]), replays[1])
    with pytest.raises(ValueError):
        assemble_dino_original_trial(original, maps, replays, ())


@pytest.mark.parametrize("mutation", ["split", "overlap", "retime", "ownership"])
def test_original_map_corruptions_are_rejected(mutation):
    original, maps, replays = inputs()
    if mutation == "split":
        original = replace(original, split="train")
    elif mutation == "overlap":
        maps = (maps[0], replace(maps[1], first_index=2, original_pts_ns=(20, 30, 40)))
    elif mutation == "retime":
        maps = (maps[0], replace(maps[1], original_pts_ns=(31, 41, 51)))
    else:
        maps = (maps[0], replace(maps[1], group="other"))
    with pytest.raises(ValueError):
        assemble_dino_original_trial(original, maps, replays, ())


def test_reference_must_have_independent_reviewed_support():
    original, maps, replays = inputs()
    original = replace(original, reviewed=(Interval(0, 20),))
    with pytest.raises(ValueError, match="Reference outside reviewed"):
        assemble_dino_original_trial(original, maps, replays,
                                     (ReferenceAction(0, Interval(18, 32)),))
