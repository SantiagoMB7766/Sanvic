from dataclasses import replace
from unittest import TestCase

import numpy as np

from sanvic.detection import Detection
from sanvic.offline_guarded_crossing import GuardedCrossing, SegmentedCrossing
from sanvic.offline_multi_crossing import GeometrySupport
from sanvic.offline_multi_visual import OfflineMultiVisual
from sanvic.temporal import ObservationRef


ORIGINS = ((12, 12), (210, 12), (12, 150), (210, 150))
BOX = (55, 55, 105, 95)
SEEDS = (Detection(39, "bottle", .8, (45, 45, 115, 105)),)
OPTIONS = dict(max_shift_px=12, duplicate_iou=.5, max_gap_ns=30,
               margin=.1, max_crossing_ns=50)
BOUNDS = ((-.8, -.3), (-.2, .2), (.3, .8))


def ref(i):
    return ObservationRef("background", i*10, i)


def image(shift=0):
    a = np.full((180, 240), 80, np.uint8)
    a[55:95, 55:105] = np.random.default_rng(42).integers(0, 256, (40, 50), np.uint8)
    rng = np.random.default_rng(31)
    for x, y in ORIGINS:
        a[y:y+16, x+shift:x+shift+16] = rng.integers(0, 256, (16, 16), np.uint8)
    return a


def machine(seeds=SEEDS):
    return GuardedCrossing(ref(0), seeds, (BOX,), image(), origins=ORIGINS,
                           background_limit_px=1, **OPTIONS)


def evidence(i):
    return GeometrySupport(ref(i), 0, 0, SEEDS[0].box_xyxy, BOUNDS[i-1], True)


class GuardedTests(TestCase):
    def test_parity_and_accumulating_shift(self):
        for shifts in ((0, 0, 0), (1, 2, 0)):
            base = OfflineMultiVisual(ref(0), SEEDS, (BOX,), image(), **OPTIONS)
            guarded = machine()
            try:
                checks = []
                for i, shift in enumerate(shifts, 1):
                    args = (ref(i), image(shift), SEEDS)
                    opts = dict(scene_valid=True, supports=(evidence(i),))
                    reference = base.update(*args, **opts)
                    result = guarded.update(*args, **opts)
                    checks.append(result.background.reason)
                    if shifts[1] == 0:
                        self.assertEqual(result.visual, reference)
                self.assertEqual(reference.temporal.crossings[0].decision.kind, "event")
                self.assertEqual(result.visual.temporal.crossings[0].decision.kind == "event",
                                 shifts[1] == 0)
                if shifts[1]:
                    self.assertEqual(checks, ["within_limit", "background_shift", "previous_cut"])
                    self.assertEqual(result.visual.evidence[0].status, "lost")
            finally:
                base.close()
                guarded.close()

    def test_foreground_overlap_missing_pixels_and_external_veto(self):
        other = Detection(39, "bottle", .7, (8, 8, 20, 20))
        with self.assertRaises(ValueError):
            machine((other,))
        for gray, batch, valid, reason in (
                (image(), SEEDS+(other,), True, "foreground_overlap"),
                (None, SEEDS, True, "missing_frame"),
                (image(), SEEDS, False, "invalid_scene")):
            guarded = machine()
            try:
                r = guarded.update(ref(1), gray, batch, scene_valid=valid, supports=(evidence(1),))
                self.assertEqual(r.background.reason, reason)
                self.assertEqual(r.visual.evidence[0].status, "unknown_scene")
            finally:
                guarded.close()

    def test_binding_validation_even_on_veto(self):
        guarded = machine()
        with self.assertRaises(ValueError):
            guarded.update(ref(1), image(4), SEEDS, scene_valid=True,
                           supports=(replace(evidence(1), seed=1),))
        with self.assertRaises(RuntimeError):
            guarded.update(ref(1), image(), SEEDS, scene_valid=True, supports=(None,))


def segmented():
    return SegmentedCrossing(ref(0), SEEDS, (BOX,), image(), origins=ORIGINS,
                             background_limit_px=1, **OPTIONS)


def waiting(session, clock, shift=0, batch=SEEDS, anchors=None):
    return session.update(clock, image(shift), batch, scene_valid=True,
                          origin=None, supports=(), restart_anchors=anchors)


class SegmentTests(TestCase):
    def test_paired_replay(self):
        # Same geometry and pixels in both arms. One genuine opportunity
        # on each side and a tempting but invalid transition across the cut.
        totals = [[], []]
        for gap in ("shift", "missing", "veto", "tie", "long", "skip"):
            for direction in (1, -1):
                old, new = machine(), segmented()
                self.addCleanup(old.close)
                self.addCleanup(new.close)
                origin = ref(0)
                rows = []
                for i in range(1, 13):
                    ns = i*10 + ((2**55+3) if gap == "long" and i >= 6 else 0)
                    clock = ObservationRef("background", 50 if gap == "tie" and i == 6 else ns,
                                           i + int(gap == "skip" and i >= 6))
                    rows.append(clock)
                    gray = image(2 if i == 6 and gap == "shift" else 0)
                    if i == 6 and gap == "missing":
                        gray = None
                    valid = not (gap == "veto" and i == 6)
                    pos = (0, 1, 2, 0, 1, 1, 1, 1, 2, 0, 1, 2)[i-1]
                    support = replace(evidence(1), ref=clock,
                                      bounds=BOUNDS[pos if direction == 1 else 2-pos])
                    baseline = old.update(clock, gray, SEEDS, scene_valid=valid, supports=(support,))
                    out = new.update(clock, gray, SEEDS, scene_valid=valid, origin=origin,
                                     supports=() if origin is None else (support,),
                                     restart_anchors=(BOX,) if i == 8 else None)
                    self.assertEqual(out.ref, clock)
                    if i < 6:
                        self.assertEqual(out.visual, baseline.visual)
                    if i in (6, 7, 8):
                        self.assertEqual(out.status, {6:"cut", 7:"waiting", 8:"started"}[i])
                    origin = None if i == 6 else out.origin
                    if i >= 9:
                        self.assertEqual(out.visual.temporal.association.ref, clock)
                        self.assertEqual(out.visual.evidence[0].track.ref, clock)
                        self.assertEqual(out.visual.evidence[0].last_full, clock)
                    for arm, visual in enumerate((baseline.visual, out.visual)):
                        if visual is None:
                            continue
                        decision = visual.temporal.crossings[0].decision
                        if decision.kind == "event":
                            totals[arm].append(i)
                            self.assertEqual(decision.evidence_frame_indexes,
                                             tuple(r.frame_index for r in rows[-3:]))
                            self.assertEqual(decision.interval.start_ns, rows[-3].timestamp_ns)
                            self.assertEqual(decision.interval.end_ns, clock.timestamp_ns)
        self.assertEqual(totals, [[3]*12, [3, 12]*12])

    def after_cut(self):
        s = segmented()
        self.addCleanup(s.close)
        s.update(ref(1), image(2), SEEDS, scene_valid=True, origin=ref(0), supports=(None,))
        waiting(s, ref(2))
        return s

    def test_original_background_and_explicit_restart(self):
        s = self.after_cut()
        for i, shift, status in ((3, 2, "waiting"), (4, 2, "waiting"), (5, 0, "waiting"),
                                 (6, 0, "ready"), (7, 0, "ready")):
            self.assertEqual(waiting(s, ref(i), shift).status, status)
        self.assertEqual(waiting(s, ref(8), anchors=(BOX,)).origin, ref(8))
        self.assertEqual(s.update(ref(9), image(2), SEEDS, scene_valid=True,
                                  origin=ref(8), supports=(None,)).status, "cut")
        with self.assertRaises(ValueError):
            waiting(s, ref(10), anchors=(BOX,))
        with self.assertRaises(RuntimeError):
            waiting(s, ref(11))

    def test_no_stale_support_or_competitor_omission(self):
        for origin, bound in ((ref(0), ref(4)), (ref(3), ref(1))):
            s = self.after_cut()
            waiting(s, ref(3), anchors=(BOX,))
            with self.assertRaises(ValueError):
                s.update(ref(4), image(), SEEDS, origin=origin, scene_valid=True,
                         supports=(replace(evidence(1), ref=bound),))
        for anchors in ((BOX,), (BOX, BOX)):
            with self.assertRaises(ValueError):
                waiting(self.after_cut(), ref(3), batch=SEEDS*2, anchors=anchors)

    def test_pending_rejects_bad_inputs(self):
        for bad in (ref(2), ObservationRef("other", 30, 3), ObservationRef("background", 19, 3)):
            with self.assertRaises(ValueError):
                waiting(self.after_cut(), bad)
        with self.assertRaises(ValueError):
            self.after_cut().update(ref(3), None, SEEDS, origin=None, supports=(None,),
                                    scene_valid=False)

    def test_two_new_seeds_with_opposite_directions_and_second_cut(self):
        session = self.after_cut()
        batch = SEEDS + (replace(SEEDS[0], box_xyxy=(125, 45, 195, 105)),)
        gray = image()
        gray[55:95, 135:185] = np.random.default_rng(103).integers(0, 256, (40, 50), np.uint8)
        session.update(ref(3), gray, batch, scene_valid=True, origin=None, supports=(),
                       restart_anchors=(BOX, (135, 55, 185, 95)))
        for i in range(4, 7):
            row = session.update(
                ref(i), gray, batch[::-1], scene_valid=True, origin=ref(3),
                supports=tuple(GeometrySupport(ref(i), j, 1-j, batch[j].box_xyxy,
                                               BOUNDS[6-i if j else i-4], True)
                               for j in range(2)))
        results = row.visual.temporal.crossings
        self.assertEqual([c.decision.kind for c in results], ["event", "event"])
        self.assertEqual(results[0].decision.direction, -results[1].decision.direction)
        cut = session.update(ref(7), None, (), origin=ref(3), supports=(None, None),
                             scene_valid=False)
        self.assertEqual(cut.status, "cut")
        self.assertTrue(all(c.decision.kind != "event" for c in cut.visual.temporal.crossings))

    def test_cut_position_keeps_missed_opportunities(self):
        # Exhaustive positions, including all edge effects. Oracle depends
        # only on whether the entire known triplet lies in an active span.
        counts = [0, 0]
        for cut in range(1, 13):
            old, new = machine(), segmented()
            self.addCleanup(old.close)
            self.addCleanup(new.close)
            origin = ref(0)
            for i in range(1, 13):
                gray = image(2 if i == cut else 0)
                support = replace(evidence(1+(i-1)%3), ref=ref(i))
                a = old.update(ref(i), gray, SEEDS, scene_valid=True, supports=(support,))
                b = new.update(ref(i), gray, SEEDS, scene_valid=True, origin=origin,
                               supports=(support,) if origin else (),
                               restart_anchors=(BOX,) if i == cut+2 else None)
                origin = None if i == cut else b.origin
                for arm, visual in enumerate((a.visual, b.visual)):
                    emitted = visual is not None and visual.temporal.crossings[0].decision.kind == "event"
                    self.assertEqual(emitted, i%3 == 0 and (i < cut or (arm == 1 and i-2 > cut+2)))
                    counts[arm] += emitted
        self.assertEqual(counts, [18, 30])
