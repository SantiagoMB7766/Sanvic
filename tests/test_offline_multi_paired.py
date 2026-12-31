import random
from dataclasses import replace
from unittest import TestCase

from sanvic.detection import Detection
from sanvic.offline_multi_bottle_evaluation import (
    AssociationPlan, Proposal, ReferenceFrame, SeedReference,
)
from sanvic.offline_multi_paired import ReplayBatch, compare_motion
from sanvic.temporal import ObservationRef


def bottle(x):
    return Detection(39, "bottle", .8, (x, 10, x+5, 20))


def scenario(rows, times=(10, 20, 30)):
    frames, batches = [], []
    for i, ((xs, labels), ns) in enumerate(zip(rows, times, strict=True), 1):
        ref = ObservationRef("paired", ns, i)
        ds = tuple(map(bottle, xs))
        proposals = tuple(Proposal(j, d.box_xyxy) for j, d in enumerate(ds))
        seeds = tuple(SeedReference(v) if isinstance(v, str) else SeedReference("visible", v)
                      for v in labels)
        frames.append(ReferenceFrame(ref, proposals, seeds))
        batches.append(ReplayBatch(ref, ds, True))
    plan = AssociationPlan("group", ObservationRef("paired", 0, 0), (200, 200),
                           len(frames[0].seeds), times, tuple(frames))
    return plan, tuple(batches)


def run_pair(plan, batches, starts=(0, 48)):
    return compare_motion(plan, tuple(map(bottle, starts)), batches, max_shift_px=14,
                          duplicate_iou=.5, max_gap_ns=100, motion_error_px=1)


ROWS = (((9, 40), (0, 1)), ((10, 32), (0, 1)), ((24,), (0, "absent")))


class PairedTests(TestCase):
    def test_removed_competitor_can_create_a_later_false_link(self):
        r = run_pair(*scenario(ROWS))
        self.assertEqual((r.baseline.false_links, r.motion.false_links, r.consensus.false_links),
                         (0, 1, 0))
        self.assertEqual(r.seeds[0].correct_lost, 1)
        self.assertEqual(r.seeds[1].errors_added, 1)
        self.assertEqual(r.consensus_seeds[1].errors_added, 0)
        self.assertEqual(r.consensus_seeds[1].motion.loss_reason, "ambiguous_assignment")
        self.assertEqual(r.seeds[0].motion.loss_reason, "motion_inconsistent")
        self.assertEqual(r.seeds[0].motion.linked_ns, 10)
        self.assertEqual(r.seeds[1].motion.linked_ns, 30)
        self.assertEqual(r.consensus.positive_misses, 2)

    def test_real_gain_also_suppressed_by_consensus(self):
        r = run_pair(*scenario((*ROWS[:2], ((24,), ("absent", 0)))))
        self.assertEqual(r.seeds[1].correct_gained, 1)
        self.assertEqual(r.consensus_seeds[1].correct_gained, 0)

    def test_distractor_and_unknown_not_counted_as_recovered(self):
        rows = (((9,), (0,)), ((10,), (None,)), ((11,), ("unknown",)))
        r = run_pair(*scenario(rows), starts=(0,))
        self.assertEqual(r.seeds[0].errors_removed, 1)
        self.assertEqual(r.seeds[0].changed_unknown, 1)
        self.assertEqual(r.motion.positive_misses, 1)
        self.assertEqual(r.motion.proposal_conditioned_recall, 1)
        self.assertEqual(r.motion.end_to_end_recall, .5)
        self.assertEqual(r.motion, r.consensus)

    def test_missing_and_truncation(self):
        p, b = scenario(ROWS)
        for batches in ((b[0], None, b[2]), (b[0], None, None), (None, None, None)):
            r = run_pair(p, batches)
            self.assertEqual(r.baseline, r.motion)
            self.assertEqual(r.baseline, r.consensus)
            self.assertEqual(r.motion.missing_frames, batches.count(None))
            self.assertEqual(r.motion.positive_slots, 5)
            self.assertEqual(r.seeds[0].motion.linked_ns, 10 if batches[0] else 0)
            self.assertEqual(r.seeds[0].motion.loss_reason, "gap" if batches[2] else None)

    def test_scene_and_clock(self):
        for times, reason in (((10, 10, 30), "gap"), ((10, 31, 40), "motion_clock_uncertain")):
            r = run_pair(*scenario(ROWS, times))
            self.assertEqual(r.seeds[1].motion.loss_reason, reason)
        p, b = scenario(ROWS)
        r = run_pair(p, (replace(b[0], scene_valid=False), *b[1:]))
        self.assertEqual(r.seeds[0].motion.loss_reason, "unknown_scene")

    def test_unused_competitor_and_clock_bound_before_replay(self):
        p, b = scenario(ROWS)
        for bad in (b[:2], (*b[:2], b[1]), (*b[:2], replace(b[2], scene_valid=1)),
                    (*b[:2], replace(b[2], detections=(bottle(25),))),
                    (*b[:2], replace(b[2], detections=(*b[2].detections, bottle(100))))):
            with self.assertRaises(ValueError):
                run_pair(p, bad)
        with self.assertRaises(ValueError):
            run_pair(p, b, starts=(0,))

    def test_three_seeds_permutation_and_duplicate(self):
        rows = (((9, 40, 100), (0, 1, 2)), ((10, 32, 99), (0, 1, 2)),
                ((24, 98, 98), (0, "absent", 1)))
        reverse = tuple((xs[::-1], tuple(len(xs)-1-v if type(v) is int else v
                                         for v in labels)) for xs, labels in rows)
        a = run_pair(*scenario(rows), starts=(0, 48, 101))
        b = run_pair(*scenario(reverse), starts=(0, 48, 101))
        self.assertEqual(a, b)
        self.assertEqual(a.seeds[2].motion.loss_reason, "ambiguous_assignment")
        self.assertEqual(a.motion.positive_slots, 8)

    def test_paired_accounting_random_walks(self):
        for result in walks(100):
            for report, seeds in ((result.motion, result.seeds),
                                  (result.consensus, result.consensus_seeds)):
                self.assertEqual(report.correct_links - result.baseline.correct_links,
                                 sum(s.correct_gained - s.correct_lost for s in seeds))
                self.assertEqual(report.false_links - result.baseline.false_links,
                                 sum(s.errors_added - s.errors_removed for s in seeds))
            self.assertFalse(any(s.errors_added or s.correct_gained
                                 for s in result.consensus_seeds))


def walks(count):
    rng = random.Random(3107)
    for _ in range(count):
        xs = [0, 48, 100]
        rows = []
        for _ in range(6):
            xs = [max(0, x + rng.randint(-10, 10)) for x in xs]
            pairs = [(x, k) for k, x in enumerate(xs) if rng.random() > .09]
            if rng.random() < .25:
                pairs.append((rng.randrange(100), -1))
            rng.shuffle(pairs)
            ids = [k for x, k in pairs]
            rows.append((tuple(x for x, k in pairs),
                         tuple(ids.index(k) if k in ids else None for k in range(3))))
        yield run_pair(*scenario(rows, tuple(range(10, 61, 10))), starts=(0, 48, 100))
