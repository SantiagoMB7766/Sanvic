from dataclasses import replace

import cv2
import numpy as np
import pytest

from sanvic.detection import Detection
from sanvic.offline_multi_crossing import GeometrySupport
from sanvic.offline_multi_visual import OfflineMultiVisual
from sanvic.temporal import ObservationRef


ANCHORS = ((40, 40, 136, 136), (169, 55, 215, 105))
SEEDS = (Detection(39, "bottle", .8, (30, 30, 145, 145)),
         Detection(39, "bottle", .8, (156, 40, 230, 120)))
NEG, MID, POS = (-.8, -.3), (-.2, .2), (.3, .8)


def ref(i):
    return ObservationRef("visual", i*10, i)


def image(weight=0):
    rng = np.random.default_rng(61)
    seed = rng.integers(0, 256, (96, 96), np.uint8)
    cover = rng.integers(0, 256, (48, 96), np.uint8)
    gray = np.full((180, 240), 80, np.uint8)
    gray[40:136, 40:136] = seed
    gray[88:136, 40:136] = cv2.addWeighted(seed[48:], 1-weight, cover, weight, 0)
    gray[55:105, 169:215] = rng.integers(0, 256, (50, 46), np.uint8)
    return gray


def machine(anchors=ANCHORS):
    return OfflineMultiVisual(ref(0), SEEDS, anchors, image(), max_shift_px=12,
                              duplicate_iou=.5, max_gap_ns=30, margin=.1, max_crossing_ns=50)


def step(m, i, gray, bounds, batch=SEEDS, valid=True):
    supports = tuple(GeometrySupport(ref(i), k, batch.index(d), d.box_xyxy, bounds, True)
                     if d in batch and bounds is not None else None
                     for k, d in enumerate(SEEDS))
    return m.update(ref(i), gray, batch, scene_valid=valid, supports=supports)


def test_same_frame_visual_and_geometry_required_even_with_reordered_proposals():
    m = machine()
    try:
        for i, bounds in enumerate((NEG, MID, POS), 1):
            result = step(m, i, image(), bounds, SEEDS[::-1])
            assert all(e.status == "full_flow" and e.last_full == ref(i) for e in result.evidence)
        for row in result.temporal.crossings:
            assert row.decision.kind == "event"
            assert row.decision.evidence_frame_indexes == (1, 2, 3)
    finally:
        m.close()


def test_partial_region_cannot_complete_event_other_anchor_continues():
    m = machine()
    try:
        for i, weight in enumerate((.2, .4, .6, .8, 1., 1.), 1):
            result = step(m, i, image(weight), (None, None, None, NEG, MID, POS)[i-1])
        a, b = result.evidence
        assert a.status == "partial_only"
        assert a.partial.side == "top" and a.partial.ref == ref(6)
        assert a.track.center is None and a.last_full.frame_index < 6
        assert b.status == "full_flow"
        first, second = result.temporal.crossings
        assert first.decision.kind != "event" and first.support_status == "geometry_missing"
        assert second.decision.kind == "event"
    finally:
        m.close()


def test_no_bridge_after_missing_pixels_or_geometry():
    for missing_pixels in (True, False):
        m = machine()
        try:
            step(m, 1, image(), NEG)
            mid = step(m, 2, None if missing_pixels else image(), MID if missing_pixels else None)
            assert all(x.support_status == "geometry_missing" for x in mid.temporal.crossings)
            last = step(m, 3, image(), POS)
            assert all(x.decision.kind != "event" for x in last.temporal.crossings)
            if missing_pixels:
                assert all(x.status == "reacquired" for x in last.evidence)
        finally:
            m.close()


def test_terminal_loss_is_individual_and_tied_clock_stops_all():
    m = machine()
    try:
        step(m, 1, image(), NEG, SEEDS[1:])
        r = step(m, 2, image(), MID)
        assert r.evidence[0].track is None and r.evidence[0].status == "lost"
        assert r.evidence[1].status == "full_flow"
        tied = m.update(replace(ref(3), timestamp_ns=20), image(), SEEDS,
                        scene_valid=True, supports=(None, None))
        assert tied.evidence[1].status == "gap" and tied.evidence[1].track is None
    finally:
        m.close()


def test_invalid_support_not_hidden_by_missing_pixels_and_close():
    m = machine()
    bad = GeometrySupport(ref(1), 0, 1, SEEDS[0].box_xyxy, NEG, True)
    with pytest.raises(ValueError):
        m.update(ref(1), None, SEEDS, scene_valid=True, supports=(bad, None))
    with pytest.raises(RuntimeError):
        step(m, 1, image(), NEG)
    with pytest.raises(ValueError):
        machine(ANCHORS[::-1])
