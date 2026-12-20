from hashlib import sha256
from time import time
import unittest

from tools.c04_individual import inspect_review, prepare, render


def fixture(digests):
    cohort = [dict(task=f"T{i:02}", digest=d, group=f"G{i}",
                   split="validation15" if i < 4 else "train15", width=120, height=80)
              for i, d in enumerate(digests)]
    plan = digests[:4] + sorted(digests[4:], key=lambda d: sha256(
        ("Y16-QA-r1:" + d).encode()).digest())[:7]
    grants = {d: dict(mode="individual", reviewer="demo", authorized=True,
                      exposure="uncertain", expires=int(time())+3600) for d in plan}
    return dict(mode="individual", reviewer="demo", verified=True, images=cohort,
                frozen=plan, classes=[f"class{i}" for i in range(14)], grants=grants)


class IndividualTest(unittest.TestCase):
    def setUp(self):
        self.record = fixture([sha256(str(i).encode()).hexdigest() for i in range(38)])
        self.plan = self.record["frozen"]
        self.first = self.record["grants"][self.plan[0]]
        self.review = dict(config=prepare(self.record), rows=[
            dict(digest=d, decision="Exhaustiva", boxes=[["class1", 0, 0, 10, 5]], note="")
            for d in self.plan])

    def test_isolated_export(self):
        self.assertIn("Revisión individual", render(self.record))
        self.assertNotIn("__CONFIG__", render(self.record))
        self.assertIs(self.review["config"]["independent"], False)
        self.assertEqual(list(inspect_review(self.record, self.review)), self.plan)
        self.review["config"]["independent"] = True
        with self.assertRaises(ValueError):
            inspect_review(self.record, self.review)

    def test_grant(self):
        for key, value in (("authorized", 1), ("expires", 1), ("mode", "blind"),
                           ("reviewer", "other"), ("exposure", "")):
            before = self.first[key]
            self.first[key] = value
            with self.assertRaises(PermissionError):
                render(self.record)
            self.first[key] = before
        self.first["authorized"] = False
        with self.assertRaises(PermissionError):
            inspect_review(self.record, self.review)

    def test_selection(self):
        self.plan.reverse()
        with self.assertRaises(ValueError):
            prepare(self.record)
        self.plan.reverse()
        del self.record["grants"][self.plan[-1]]
        with self.assertRaises(PermissionError):
            prepare(self.record)

    def test_missing_and_partial(self):
        self.review["rows"][0] = None
        self.review["rows"][1]["decision"] = "Parcial"
        sheets = inspect_review(self.record, self.review)
        self.assertNotIn(self.plan[0], sheets)
        self.assertTrue(sheets[self.plan[1]].unresolved)

    def test_wrong_copy_or_geometry(self):
        self.review["rows"][1] = self.review["rows"][0]
        with self.assertRaises(ValueError):
            inspect_review(self.record, self.review)
        self.review["rows"][1] = None
        self.review["rows"][0]["boxes"][0][-1] = 81
        with self.assertRaises(ValueError):
            inspect_review(self.record, self.review)

    def test_different_snapshot(self):
        self.first["exposure"] = "known"
        with self.assertRaises(ValueError):
            inspect_review(self.record, self.review)
