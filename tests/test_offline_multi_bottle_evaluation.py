from dataclasses import replace

import pytest

from sanvic.detection import Detection
from sanvic.offline_multi_bottle import BottleFrame, BottleLink, OfflineMultiBottle
from sanvic.offline_multi_bottle_evaluation import (
    AssociationPlan, AssociationTrial, Outcomes, Proposal, ReferenceFrame,
    SeedReference, evaluate_association_trials, evaluate_associations,
)
from sanvic.temporal import ObservationRef


def plan(session="lab", group="a"):
    proposals = (Proposal(1, (10, 10, 20, 20)), Proposal(3, (40, 10, 50, 20)),
                 Proposal(5, (70, 10, 80, 20)))
    rows = (
        (SeedReference("visible", 1), SeedReference("visible", 3), SeedReference("absent")),
        (SeedReference("visible"), SeedReference("unknown"), SeedReference("absent")),
        (SeedReference("visible", 1), SeedReference("visible", 3), SeedReference("unknown")),
    )
    frames = tuple(ReferenceFrame(ObservationRef(session, 10*i, i), proposals, seeds)
                   for i, seeds in enumerate(rows, 1))
    return AssociationPlan(group, ObservationRef(session, 0, 0), (100, 100), 3,
                           (10, 20, 30), frames)


def predict(frame, indices):
    proposals = {p.index: p.box for p in frame.proposals}
    return BottleFrame(frame.ref, tuple(
        BottleLink(i, index, proposals[index] if index is not None else None,
                   "visual_candidate" if index is not None else "lost")
        for i, index in enumerate(indices)),
        tuple(i for i in proposals if i not in indices), ())


def test_wrong_links_missing_and_unknown_have_separate_denominators():
    p = plan()
    report = evaluate_associations(p, (
        predict(p.reference[0], (1, 5, None)),
        predict(p.reference[1], (3, 5, None)),
    ))
    assert report.visible_proposal == Outcomes(1, 1, 0, 0, 2)
    assert report.visible_no_proposal == Outcomes(0, 1, 0, 0, 0)
    assert report.absent == Outcomes(0, 0, 0, 2, 0)
    assert report.unknown == Outcomes(0, 0, 1, 0, 1)
    assert report.positive_slots == 5 and report.positive_misses == 4
    assert report.false_links == 2 and report.correct_links == 1
    assert report.link_precision == 1/3 and report.end_to_end_recall == 1/5
    assert report.proposal_conditioned_recall == 1/4
    assert report.output_coverage == 2/3


def test_missing_middle_and_explicit_abstention_are_different():
    p = plan()
    report = evaluate_associations(p, (
        predict(p.reference[0], (None, None, 5)),
        predict(p.reference[2], (1, 3, None)),
    ))
    assert report.visible_proposal == Outcomes(2, 0, 0, 2, 0)
    assert report.visible_no_proposal.missing == 1
    assert report.absent == Outcomes(0, 1, 0, 0, 1)
    assert report.unknown == Outcomes(0, 0, 0, 1, 1)
    assert report.false_links == 1 and report.missing_frames == 1


def test_empty_output_keeps_all_nine_slots():
    report = evaluate_associations(plan(), iter(()))
    assert report.missing_frames == 3 and report.positive_misses == 5
    assert report.link_precision is None and report.end_to_end_recall == 0
    assert report.output_coverage == 0 and report.absent.missing == 2
    assert sum(getattr(report, n).total for n in
               ("visible_proposal", "visible_no_proposal", "absent", "unknown")) == 9


def test_no_positives_or_links_has_undefined_recall_and_precision():
    p = plan()
    p = replace(p, reference=tuple(replace(f, seeds=(SeedReference("absent"),)*3)
                                   for f in p.reference))
    report = evaluate_associations(p, tuple(predict(f, (None, None, None)) for f in p.reference))
    assert report.link_precision is report.end_to_end_recall is report.proposal_conditioned_recall is None
    assert report.absent.abstained == 9 and report.output_coverage == 1


@pytest.mark.parametrize("change", [
    {"expected_ns": (10, 30, 20)}, {"expected_ns": (10, 20)},
    {"seed_count": True}, {"grid_size": (0, 100)}, {"group": ""},
])
def test_bad_plan_fails_before_reading_prediction(change):
    def predictions():
        pytest.fail("Prediction source read before reference admission")
        yield
    with pytest.raises(ValueError):
        evaluate_associations(replace(plan(), **change), predictions())


@pytest.mark.parametrize("mutate", [
    lambda f: replace(f, proposals=(f.proposals[0], f.proposals[0])),
    lambda f: replace(f, proposals=(Proposal(True, (0, 0, 10, 10)),)),
    lambda f: replace(f, proposals=(Proposal(1, (0, 0, 10**400, 10)),)),
    lambda f: replace(f, seeds=(SeedReference("visible", 1), SeedReference("visible", 1), SeedReference("absent"))),
    lambda f: replace(f, seeds=(SeedReference("visible", 2), *f.seeds[1:])),
    lambda f: replace(f, seeds=(SeedReference("unknown", 1), *f.seeds[1:])),
    lambda f: replace(f, seeds=(SeedReference("visible", True), *f.seeds[1:])),
    lambda f: replace(f, ref=ObservationRef("lab", 11, 1)),
])
def test_reference_malformed_rejected(mutate):
    p = plan()
    with pytest.raises(ValueError):
        evaluate_associations(replace(p, reference=(mutate(p.reference[0]), *p.reference[1:])), ())


@pytest.mark.parametrize("mutate", [
    lambda f: replace(f, links=(f.links[0], replace(f.links[1], detection_index=1, box=f.links[0].box), f.links[2])),
    lambda f: replace(f, links=(replace(f.links[0], box=(0, 0, 10, 10)), *f.links[1:])),
    lambda f: replace(f, links=(replace(f.links[0], seed=True), *f.links[1:])),
    lambda f: replace(f, links=(replace(f.links[0], detection_index=True), *f.links[1:])),
    lambda f: replace(f, links=(replace(f.links[0], reason="lost"), *f.links[1:])),
    lambda f: replace(f, links=(replace(f.links[2], seed=0), *f.links[1:])),
    lambda f: replace(f, links=tuple(reversed(f.links))),
    lambda f: replace(f, unused=(5, 5)),
    lambda f: replace(f, duplicates=(1,)),
    lambda f: replace(f, ref=ObservationRef("lab", 11, 1)),
    lambda f: replace(f, ref=ObservationRef("other", 10, 1)),
])
def test_invalid_predictions_fail_closed(mutate):
    p = plan()
    good = predict(p.reference[0], (1, 3, None))
    closed = []

    def source():
        try:
            yield mutate(good)
        finally:
            closed.append(True)

    with pytest.raises(ValueError):
        evaluate_associations(p, source())
    assert closed == [True]


def test_duplicate_out_of_order_or_trailing_predictions_rejected():
    p = plan()
    first, second, third = (predict(f, (None, None, None)) for f in p.reference)
    for predictions in ((first, first), (second, first),
                        (first, second, third, third),
                        (replace(third, ref=ObservationRef("lab", 40, 4)),)):
        with pytest.raises(ValueError):
            evaluate_associations(p, predictions)


def test_native_clock_tie_preserved_as_abstention():
    p = plan()
    frames = (p.reference[0], replace(p.reference[1], ref=ObservationRef("lab", 10, 2)),
              p.reference[2])
    p = replace(p, expected_ns=(10, 10, 30), reference=frames)
    report = evaluate_associations(p, tuple(predict(f, (None, None, None)) for f in frames))
    assert report.visible_proposal.abstained == 4 and report.missing_frames == 0


def test_group_counts_pool_without_averaging_ratios():
    a, b, c = plan("a", "train-a"), plan("b", "train-a"), plan("c", "group-b")
    results = (AssociationTrial(a, (predict(a.reference[0], (1, 3, None)),)),
               AssociationTrial(b, ()), AssociationTrial(c, ()))
    total, groups = evaluate_association_trials(results)
    assert total.positive_slots == 15 and total.correct_links == 2
    assert total.end_to_end_recall == 2/15 and total.output_coverage == 1/9
    assert groups["train-a"].positive_slots == 10 and groups["train-a"].end_to_end_recall == 2/10
    assert groups["group-b"].positive_misses == 5
    with pytest.raises(ValueError, match="Repeated session"):
        evaluate_association_trials((results[0], results[0]))


def test_real_tracker_batch_and_missing_detection_keep_all_slots():
    initial = ObservationRef("lab", 0, 0)
    a, b = Detection(39, "bottle", .8, (10, 10, 20, 20)), Detection(39, "bottle", .8, (70, 10, 80, 20))
    tracker = OfflineMultiBottle(initial, (a, b), grid_size=(100, 100),
                                 max_shift_px=12, duplicate_iou=.5, max_gap_ns=100)
    frames, predictions = [], []
    try:
        for i, batch in enumerate(((a, b), (a,), (a, b)), 1):
            ref = ObservationRef("lab", 10*i, i)
            frames.append(ReferenceFrame(ref, tuple(Proposal(j, d.box_xyxy) for j, d in enumerate(batch)),
                          (SeedReference("visible", 0), SeedReference("visible", 1 if len(batch) == 2 else None))))
            predictions.append(tracker.update(ref, batch, scene_valid=True))
        result = evaluate_associations(AssociationPlan("a", initial, (100, 100), 2,
                                       (10, 20, 30), tuple(frames)), iter(predictions))
        assert result.correct_links == 4 and result.positive_slots == 6
        assert result.visible_proposal.abstained == 1
        assert result.visible_no_proposal.abstained == 1 and result.false_links == 0
        assert result.end_to_end_recall == 4/6 and result.proposal_conditioned_recall == 4/5
    finally:
        tracker.close()

@pytest.mark.parametrize("reason", ["motion_inconsistent", "motion_clock_uncertain"])
def test_motion_veto_is_an_omission_not_an_absent_object(reason):
    p = plan()
    frame = predict(p.reference[0], (None, 3, None))
    frame = replace(frame, links=(replace(frame.links[0], reason=reason), *frame.links[1:]))
    result = evaluate_associations(p, (frame,))
    assert result.visible_proposal == Outcomes(1, 0, 0, 1, 2)
    assert result.positive_misses == 4 and result.false_links == 0
    assert result.output_coverage == 1/3
