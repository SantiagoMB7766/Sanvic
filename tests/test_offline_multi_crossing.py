from dataclasses import replace

import pytest

from sanvic.detection import Detection
from sanvic.offline_multi_crossing import GeometrySupport, OfflineMultiCrossing
from sanvic.temporal import ObservationRef


def bottle(x):
    return Detection(39, "bottle", .8, (x, 10, x+10, 20))


def ref(i, ns=None, session="lab"):
    return ObservationRef(session, i*10 if ns is None else ns, i)


def tracker(**changes):
    params = dict(grid_size=(200, 100), max_shift_px=12, duplicate_iou=.5,
                  max_gap_ns=30, margin=.1, max_crossing_ns=50)
    return OfflineMultiCrossing(ref(0), (bottle(10), bottle(100)), **(params | changes))


NEG, ZERO, POS = (-.8, -.3), (-.2, .2), (.3, .8)


def support(r, batch, seed, index, bounds, continuous=True):
    return GeometrySupport(r, seed, index, batch[index].box_xyxy, bounds, continuous)


def update(machine, i, batch, bounds, *, valid=True, ns=None):
    r = ref(i, ns)
    geometry = tuple(None if bound is None else support(r, batch, seed, seed, bound)
                     for seed, bound in enumerate(bounds))
    return machine.update(r, batch, scene_valid=valid, supports=geometry)


def test_two_independent_crossings_share_one_batch_and_preserve_clock():
    machine = tracker()
    batch = (bottle(10), bottle(100))
    first = update(machine, 1, batch, (NEG, POS))
    middle = update(machine, 2, batch, (ZERO, ZERO))
    last = update(machine, 3, batch, (POS, NEG))
    assert all(x.decision.kind == "observation" for x in first.crossings+middle.crossings)
    assert [x.seed for x in last.crossings] == [0, 1]
    assert [x.decision.kind for x in last.crossings] == ["event", "event"]
    assert [x.decision.direction for x in last.crossings] == [1, -1]
    for x in last.crossings:
        assert x.decision.evidence_frame_indexes == (1, 2, 3)
        assert x.decision.interval.start_ns == 10 and x.decision.interval.end_ns == 30
        assert x.support_status == "externally_supported"
    assert last.association.ref == ref(3)
    machine.close()


def test_loss_is_terminal_and_does_not_interrupt_other_seed():
    machine = tracker()
    both = (bottle(10), bottle(100))
    update(machine, 1, both, (NEG, NEG))
    one = (bottle(100),)
    middle = machine.update(ref(2), one, scene_valid=True,
                            supports=(None, support(ref(2), one, 1, 0, ZERO)))
    last = update(machine, 3, both, (POS, POS))
    assert middle.crossings[0].support_status == "no_candidate"
    assert last.crossings[0].support_status == "lost"
    assert last.crossings[0].decision.kind == "abstain"
    assert last.crossings[1].decision.kind == "event"
    assert last.crossings[1].decision.evidence_frame_indexes == (1, 2, 3)


@pytest.mark.parametrize("reason", ["missing", "disagree", "discontinuous"])
def test_geometry_gap_clears_only_affected_anchor(reason):
    machine = tracker()
    batch = (bottle(10), bottle(100), bottle(170))
    update(machine, 1, batch, (NEG, NEG))
    r = ref(2)
    a = (None if reason == "missing" else
         support(r, batch, 0, 2 if reason == "disagree" else 0, ZERO,
                 continuous=reason != "discontinuous"))
    middle = machine.update(r, batch, scene_valid=True,
                            supports=(a, support(r, batch, 1, 1, ZERO)))
    last = update(machine, 3, batch, (POS, POS))
    assert middle.crossings[0].support_status == {
        "missing": "geometry_missing", "disagree": "geometry_disagrees",
        "discontinuous": "geometry_discontinuous",
    }[reason]
    assert middle.crossings[0].decision.kind == "abstain"
    assert last.crossings[0].decision.kind != "event"
    assert last.crossings[1].decision.kind == "event"
    update(machine, 4, batch, (ZERO, POS))
    recovered = update(machine, 5, batch, (NEG, POS))
    assert recovered.crossings[0].decision.evidence_frame_indexes == (3, 4, 5)


def test_competing_proposals_do_not_create_crossing():
    machine = tracker()
    batch = (bottle(10), bottle(100))
    update(machine, 1, batch, (NEG, NEG))
    middle = update(machine, 2, (*batch, bottle(12)), (ZERO, ZERO))
    last = update(machine, 3, batch, (POS, POS))
    assert middle.crossings[0].support_status == "ambiguous_assignment"
    assert last.crossings[0].support_status == "lost"
    assert last.crossings[1].decision.kind == "event"


@pytest.mark.parametrize("index,ns,valid", [(2, 10, True), (2, 80, True),
                                           (3, 30, True), (2, 20, False)])
def test_clock_or_scene_break_cannot_be_bridged(index, ns, valid):
    machine = tracker()
    batch = (bottle(10), bottle(100))
    update(machine, 1, batch, (NEG, NEG))
    broken = update(machine, index, batch, (ZERO, ZERO), ns=ns, valid=valid)
    later = update(machine, index+1, batch, (POS, POS), ns=ns+10)
    assert all(x.decision.kind == "abstain" for x in broken.crossings+later.crossings)
    assert all(x.support_status == "lost" for x in later.crossings)


def test_direct_jump_and_close_never_complete_event():
    machine = tracker()
    batch = (bottle(10), bottle(100))
    update(machine, 1, batch, (NEG, NEG))
    last = update(machine, 2, batch, (POS, POS))
    assert all(x.decision.reason == "no_ordered_boundary_evidence" for x in last.crossings)
    update(machine, 3, batch, (ZERO, ZERO))
    assert machine.close() is None
    machine.close()
    with pytest.raises(RuntimeError):
        update(machine, 4, batch, (NEG, NEG))


def test_crossing_window_is_bounded():
    machine = tracker(max_crossing_ns=15)
    batch = (bottle(10), bottle(100))
    update(machine, 1, batch, (NEG, NEG))
    update(machine, 2, batch, (ZERO, ZERO))
    last = update(machine, 3, batch, (POS, POS))
    assert all(x.decision.reason == "crossing_window_exceeded" for x in last.crossings)


@pytest.mark.parametrize("change", [
    {"ref": ref(2)}, {"seed": True}, {"seed": 1}, {"detection_index": True},
    {"detection_index": -1}, {"detection_index": 2}, {"proposal_box": (1, 2, 3, 4)},
    {"proposal_box": (True, 10, 20, 20)}, {"bounds": (0, float("nan"))},
    {"bounds": (1, -1)}, {"bounds": (False, 1)}, {"continuous": 1},
])
def test_bad_support_closes_composition(change):
    machine = tracker()
    batch = (bottle(10), bottle(100))
    r = ref(1)
    bad = replace(support(r, batch, 0, 0, NEG), **change)
    with pytest.raises(ValueError):
        machine.update(r, batch, scene_valid=True, supports=(bad, None))
    with pytest.raises(RuntimeError):
        update(machine, 2, batch, (NEG, NEG))


def test_duplicate_external_proposal_is_rejected():
    machine = tracker()
    batch = (bottle(10), bottle(100))
    r = ref(1)
    with pytest.raises(ValueError):
        machine.update(r, batch, scene_valid=True,
                       supports=(support(r, batch, 0, 0, NEG), support(r, batch, 1, 0, NEG)))


def test_no_external_geometry_never_emits_even_with_links():
    machine = tracker()
    for i, x in enumerate((10, 20, 30), 1):
        row = update(machine, i, (bottle(x), bottle(100)), (None, None))
        assert all(link.detection_index is not None for link in row.association.links)
        assert all(x.decision.kind == "abstain" for x in row.crossings)


def test_reordered_batch_uses_exact_proposal_index():
    machine = tracker()
    batch = (bottle(10), bottle(100))
    update(machine, 1, batch, (NEG, NEG))
    reversed_batch = tuple(reversed(batch))
    r = ref(2)
    mid = machine.update(r, reversed_batch, scene_valid=True, supports=(
        support(r, reversed_batch, 0, 1, ZERO), support(r, reversed_batch, 1, 0, ZERO)))
    assert [x.detection_index for x in mid.association.links] == [1, 0]
    last = update(machine, 3, batch, (POS, POS))
    assert all(x.decision.kind == "event" for x in last.crossings)
