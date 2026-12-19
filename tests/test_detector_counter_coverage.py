from itertools import product
from unittest import TestCase

from tools.detector_counter_coverage import coverage


class CounterCoverageTests(TestCase):
    def test_all_missing_patterns_against_integer_union(self):
        for mask in product((0, None), repeat=6):
            samples = [dict(collect_start_ns=i*5, collect_end_ns=i*5+2,
                            values=dict(a=v, b=1)) for i, v in enumerate((None,) + mask)]
            blocks = [dict(block=0, start_ns=0, end_ns=12, interval_sample_indices=[1, 2]),
                      dict(block=1, start_ns=15, end_ns=35, interval_sample_indices=[4, 5, 6])]
            stats = coverage(dict(samples=samples, blocks=blocks, counter_add_status=dict(a=0, b=0)))
            self.assertEqual(stats["duration_ns"], 32)
            for key, row in stats["counters"].items():
                union = set()
                for i in (1, 2, 4, 5, 6):
                    if samples[i]["values"][key] is not None:
                        union.update(range(5*i-5, 5*i+2))
                self.assertEqual(row["covered_ns"], len(union))
                self.assertEqual(row["fraction"], len(union)/32)
                self.assertEqual(row["missing"] + row["valid"], 5)

    def test_empty(self):
        with self.assertRaises(ValueError):
            coverage(dict(samples=[], blocks=[]))
