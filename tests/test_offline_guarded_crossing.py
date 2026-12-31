from dataclasses import replace
from unittest import TestCase

import numpy as np

from sanvic.detection import Detection
from sanvic.offline_guarded_crossing import GuardedCrossing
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
