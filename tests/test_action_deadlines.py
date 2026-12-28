from itertools import product
from unittest import TestCase

from sanvic.offline_action_deadlines import DeadlineCounts, action_deadlines
from sanvic.offline_action_evaluation import (
    ActionTrial, Counts, PredictedAction, ReferenceAction, evaluate_action_trial,
)
from sanvic.temporal import Interval, MAX_NS


class TestActionDeadlines(TestCase):
    def test_existing_matches_and_class_support(self):
        report = evaluate_action_trial(ActionTrial(
            "s", "g", 100, (Interval(0, 80),), (Interval(0, 100),),
            (ReferenceAction(0, Interval(10, 20)), ReferenceAction(0, Interval(30, 40)),
             ReferenceAction(1, Interval(50, 60))),
            (PredictedAction(0, Interval(9, 20), 9), PredictedAction(0, Interval(30, 40), 35),
             PredictedAction(2, Interval(60, 70), 65), PredictedAction(2, Interval(85, 95), 90)),
        ))
        rows = action_deadlines(report.counts, (0, 4, 5))
        self.assertEqual(rows, (DeadlineCounts(0, 1, 1, 1, 1, 1),
                                DeadlineCounts(4, 1, 1, 1, 1, 1),
                                DeadlineCounts(5, 2, 0, 1, 1, 1)))
        self.assertEqual(rows[-1].recall, 2/3)
        self.assertEqual(action_deadlines(report.by_class[0], (5,))[0].recall, 1)
        self.assertEqual(action_deadlines(report.by_class[1], (5,))[0].recall, 0)
        self.assertIsNone(action_deadlines(report.by_class[2], (5,))[0].recall)

    def test_direct_count(self):
        for delays in product((-MAX_NS, -1, 0, 1, 2, MAX_NS), repeat=3):
            counts = Counts(tp=3, fn=2, delays_ns=delays)
            for row in action_deadlines(counts, (0, 1, 3, MAX_NS)):
                hits = sum(d <= row.deadline_ns for d in delays)
                self.assertEqual(row.recall, hits/5)
                self.assertEqual(row.late, 3 - hits)

    def test_invalid_inputs(self):
        for limits in ((), [1], (True,), (-1,), (1.0,), (MAX_NS+1,), (1, 1), (2, 1)):
            with self.assertRaises(ValueError):
                action_deadlines(Counts(), limits)
        for counts in (None, Counts(tp=1), Counts(fn=-1), Counts(fp=True),
                       Counts(tp=1, delays_ns=(False,)), Counts(tp=1, delays_ns=(-MAX_NS-1,))):
            with self.assertRaises(ValueError):
                action_deadlines(counts, (0,))
