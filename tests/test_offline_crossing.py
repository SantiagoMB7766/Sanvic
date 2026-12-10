import random

import pytest

from sanvic.offline_crossing import OfflineCrossing
from sanvic.temporal import MAX_NS, Interval, ObservationRef


LEFT = (-0.8, -0.3)
RIGHT = (0.3, 0.8)
TOUCH = (-0.1, 0.1)
BAND = (0.01, 0.05)


def tracker(**changes):
    return OfflineCrossing("lab", **(
        {"margin": 0.1, "max_gap_ns": 10, "max_crossing_ns": 30} | changes
    ))


def feed(model, rows):
    return [
        model.update(ObservationRef("lab", time, index), bounds, continuous=valid)
        for index, (time, bounds, valid) in enumerate(rows)
    ]


def test_crossing_both_directions_once_each():
    model = tracker()
    rows = [(i, box, True) for i, box in enumerate(
        [LEFT, LEFT, TOUCH, TOUCH, RIGHT, RIGHT, TOUCH, LEFT, LEFT]
    )]
    events = [d for d in feed(model, rows) if d.kind == "event"]
    assert [(d.interval, d.direction) for d in events] == [
        (Interval(1, 4), 1), (Interval(5, 7), -1)
    ]


@pytest.mark.parametrize("boxes", [
    [LEFT, RIGHT], [LEFT, BAND, RIGHT], [TOUCH, RIGHT],
    [LEFT, TOUCH, LEFT], [LEFT, LEFT, LEFT],
    [LEFT, TOUCH, None, RIGHT], [LEFT, None, TOUCH, RIGHT],
    [LEFT, TOUCH, RIGHT, RIGHT, RIGHT],
])
def test_no_event_without_full_observed_crossing_or_duplicates(boxes):
    result = feed(tracker(), [(i, b, True) for i, b in enumerate(boxes)])
    assert sum(d.kind == "event" for d in result) == int(
        boxes == [LEFT, TOUCH, RIGHT, RIGHT, RIGHT]
    )


@pytest.mark.parametrize("rows,reason", [
    ([(0, LEFT, True), (11, TOUCH, True), (12, RIGHT, True)], "observation_gap"),
    ([(0, LEFT, True), (1, TOUCH, False), (2, RIGHT, True)],
     "unknown_geometry_or_association"),
    ([(0, LEFT, True), (0, TOUCH, True), (1, RIGHT, True)],
     "no_ordered_boundary_evidence"),
    ([(0, LEFT, True), (1, TOUCH, True), (1, RIGHT, True)],
     "no_ordered_boundary_evidence"),
    ([(0, LEFT, True), (10, TOUCH, True), (20, TOUCH, True),
      (30, TOUCH, True), (31, RIGHT, True)], "crossing_window_exceeded"),
])
def test_abstention(rows, reason):
    results = feed(tracker(), rows)
    assert all(d.kind != "event" for d in results)
    assert reason in {d.reason for d in results}


def test_exact_gap_and_window_boundaries_and_max_timestamp():
    model = tracker(max_crossing_ns=20)
    rows = [(MAX_NS - 20, LEFT, True), (MAX_NS - 10, TOUCH, True),
            (MAX_NS, RIGHT, True)]
    assert feed(model, rows)[-1].interval == Interval(MAX_NS - 20, MAX_NS)


def test_skipped_frame_cannot_bridge():
    model = tracker()
    model.update(ObservationRef("lab", 0, 0), LEFT, continuous=True)
    model.update(ObservationRef("lab", 1, 1), TOUCH, continuous=True)
    d = model.update(ObservationRef("lab", 2, 3), RIGHT, continuous=True)
    assert (d.kind, d.reason) == ("abstain", "observation_gap")


@pytest.mark.parametrize("ref", [
    ObservationRef("other", 2, 2), ObservationRef("lab", 0, 2),
    ObservationRef("lab", 2, 1), ObservationRef("lab", 2, 0),
])
def test_order_or_session_violation_fails_closed(ref):
    model = tracker()
    model.update(ObservationRef("lab", 1, 1), LEFT, continuous=True)
    with pytest.raises(ValueError):
        model.update(ref, TOUCH, continuous=True)
    with pytest.raises(RuntimeError):
        model.update(ObservationRef("lab", 3, 3), RIGHT, continuous=True)


@pytest.mark.parametrize("bounds", [
    (True, 1), (float("nan"), 1), (0, float("inf")), (0.4, -0.4),
    (-2, 0), (0, 2), [0, 1], (0,), (10**1000, 10**1000),
])
def test_bad_geometry_rejected_without_state_change(bounds):
    model = tracker()
    model.update(ObservationRef("lab", 0, 0), LEFT, continuous=True)
    with pytest.raises(ValueError):
        model.update(ObservationRef("lab", 1, 1), bounds, continuous=True)
    model.update(ObservationRef("lab", 1, 1), TOUCH, continuous=True)
    assert model.update(ObservationRef("lab", 2, 2), RIGHT, continuous=True).kind == "event"


@pytest.mark.parametrize("changes", [
    {"margin": True}, {"margin": 1}, {"margin": float("nan")},
    {"max_gap_ns": 0}, {"max_gap_ns": True}, {"max_crossing_ns": MAX_NS + 1},
])
def test_invalid_parameters(changes):
    with pytest.raises(ValueError):
        tracker(**changes)


def test_cancel_invalidates_pending_crossing():
    model = tracker()
    feed(model, [(0, LEFT, True), (1, TOUCH, True)])
    assert model.close().kind == "abstain"
    assert model.close().interval is None
    with pytest.raises(RuntimeError):
        model.update(ObservationRef("lab", 2, 2), RIGHT, continuous=True)


def test_random_emissions_have_ordered_evidence_and_no_overlap():
    rng = random.Random(72)
    for _ in range(100):
        model = tracker()
        rows = [(i, rng.choice([LEFT, RIGHT, TOUCH, BAND, None]), rng.random() > 0.15)
                for i in range(200)]
        results = feed(model, rows)
        last_end = -1
        for result in results:
            if result.kind != "event":
                assert result.interval is None and result.direction is None
                assert result.evidence_frame_indexes == ()
                continue
            start, end = result.interval.start_ns, result.interval.end_ns
            assert last_end <= start < end <= start + 30
            assert rows[start][1] == (LEFT if result.direction == 1 else RIGHT)
            assert rows[end][1] == (RIGHT if result.direction == 1 else LEFT)
            assert all(valid and box is not None for _, box, valid in rows[start:end+1])
            assert any(box == TOUCH for _, box, _ in rows[start+1:end])
            i, j, k = result.evidence_frame_indexes
            assert i == start < j < k == end and rows[j][1] == TOUCH
            last_end = end


def test_evidence_indexes_are_original_and_not_derived_from_timestamps():
    model = tracker()
    rows = [(100, LEFT), (100, LEFT), (103, TOUCH), (103, TOUCH), (109, RIGHT)]
    results = [
        model.update(ObservationRef("lab", time, 70 + i), box, continuous=True)
        for i, (time, box) in enumerate(rows)
    ]
    assert results[-1].interval == Interval(100, 109)
    assert results[-1].evidence_frame_indexes == (71, 72, 74)
    assert all(r.evidence_frame_indexes == () for r in results[:-1])
