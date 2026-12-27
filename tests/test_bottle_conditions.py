"""Cross-check frozen condition diagnostics without models or real footage."""

from io import BytesIO
import json
from random import Random

import pytest

from sanvic.compare_paired_objects import compare_paired_objects
from sanvic.condition_support import ConditionSupport
from sanvic.object_evaluation import Counts, ObjectEvaluator
from test_bottle_evaluation import _evaluate_args
from test_bottle_handoff import generate
from test_compare_paired_objects import _dataset, _frame, _inventory, _run, _session
from tools import bottle_evaluation


@pytest.mark.parametrize("partition", ["train", "validation"])
def test_overlaps_projection_and_default_parity(tmp_path, monkeypatch, partition):
    generate(tmp_path, partition)
    args = _evaluate_args(tmp_path, partition) + ["--instance-support", "--denominator-support"]
    path = tmp_path / "evaluation"
    bottle_evaluation.main(args)
    original = json.loads(path.read_text())
    path.unlink()
    calls = []
    update = ObjectEvaluator.update_with_support

    def counted(self, reference, predictions):
        calls.append(len(reference))
        return update(self, reference, predictions)

    monkeypatch.setattr(ObjectEvaluator, "update_with_support", counted)
    bottle_evaluation.main(args + ["--condition-support"])
    result = json.loads(path.read_text())
    report = result["quality"].pop("condition_support")
    assert result == original
    assert calls == [1, 1, 0, 0, 1, 1]
    assert "generated" not in json.dumps(report) and "small" not in json.dumps(report)
    empty, first, second = report["strata"]
    assert [row.pop("ordinal") for row in (empty, first, second)] == [0, 1, 2]
    assert first == second
    assert first["groups"] == first["frames"] == 2
    assert first["positive_groups"] == first["negative_groups"] == 1
    assert first["negative_frames"]["both_clear"] == 1
    assert first["baseline"]["false_negatives"] == 1
    assert first["leave_one_group_out"]["recall"] == dict(min=0, max=0, undefined=1)
    assert empty["candidate_minus_baseline"]["alarm_rate"] is None
    assert empty["candidate"]["false_negatives"] == 1
    assert empty["leave_one_group_out"]["recall"] == dict(min=None, max=None, undefined=1)


@pytest.mark.parametrize("change", ["swap", "append", "malformed", "truncate"])
def test_substituted_conditions_never_publish(tmp_path, monkeypatch, change):
    generate(tmp_path)
    verify = bottle_evaluation.verify

    def swap(*args, **kwargs):
        result = verify(*args, **kwargs)
        path = tmp_path / "baseline.receipts"
        data = path.read_bytes()
        path.write_bytes(dict(swap=data.replace(b"small", b"large"), append=data + b"\n",
                              malformed=data.replace(b'"small"', b'null'), truncate=data[:-1])[change])
        return result

    monkeypatch.setattr(bottle_evaluation, "verify", swap)
    with pytest.raises(SystemExit) as exc:
        bottle_evaluation.main(_evaluate_args(tmp_path) + ["--condition-support"])
    assert exc.value.code == 1
    assert not (tmp_path / "evaluation").exists()


@pytest.mark.parametrize("bad", [(), ((True,), (), ()), ((33,), (), ()), ((1, 1), (), ())])
def test_bad_ordinals(tmp_path, bad):
    generate(tmp_path)
    streams = [BytesIO((tmp_path / name).read_bytes()) for name in
               ("prepared/manifest.jsonl", "references", "baseline", "candidate")]
    with pytest.raises(ValueError, match="still conditions"):
        compare_paired_objects(*streams, partition="validation", seed=9, resamples=1,
                               class_id=39, condition_rows=bad)


def _recount(rows, arm):
    # Rebuild from individual records after each deletion, never subtract aggregates.
    tp = sum(row[arm][0] for row in rows)
    fp = sum(row[arm][1] for row in rows)
    positives = sum(row[1] for row in rows)
    alarms = [row[arm][1] > 0 for row in rows if not row[1]]
    return dict(precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / positives if positives else None,
                f1=2 * tp / (positives + tp + fp) if positives + tp + fp else None,
                alarm_rate=sum(alarms) / len(alarms) if alarms else None)


def test_group_deletion_matches_independent_recount():
    rng = Random(280)
    for _ in range(120):
        rows = []
        for i in range(rng.randint(1, 30)):
            n = rng.choice([0, 0, 1, 2, 5])
            rows.append((str(rng.randrange(6)), n, (rng.randint(0, n), rng.randrange(4)),
                         (rng.randint(0, n), rng.randrange(4))))
        support = ConditionSupport(((1,),) * len(rows))
        for i, (group, n, a, b) in enumerate(rows):
            support.add(i, group, Counts(*a, n - a[0]), Counts(*b, n - b[0]))
        result, = support.report()["strata"]
        groups = {r[0] for r in rows}
        assert result["groups"] == len(groups)
        for key, actual in result["leave_one_group_out"].items():
            values = []
            for group in [None, *groups]:
                subset = [r for r in rows if r[0] != group]
                a, b = (_recount(subset, arm)[key] for arm in (2, 3))
                delta = b - a if None not in (a, b) else None
                if group is None:
                    assert delta == result["candidate_minus_baseline"][key]
                elif delta is not None:
                    values.append(delta)
            assert actual == dict(min=min(values, default=None), max=max(values, default=None),
                                  undefined=len(groups) - len(values))


def test_alarm_rate_is_per_negative_still_and_partial_export_rejected():
    manifest = _inventory(*(_session(k, k) for k in "abcd"))
    refs = _dataset([_frame(k, 0) for k in "abcd"])
    left = _dataset([_frame(k, 0, [39, 39] if k in "ac" else [], True) for k in "abcd"], True)
    right = [_frame(k, 0, [39] if k in "bcd" else [], True) for k in "abcd"]
    options = dict(class_id=39, condition_rows=((2,), (1, 2), (2,), (1, 2)))
    report = _run(manifest, refs, left, _dataset(right, True), **options)
    one, two = report["condition_support"]["strata"]
    assert one["candidate_minus_baseline"]["alarm_rate"] == 1
    assert two["baseline"]["false_positives"] == 4
    assert two["negative_frames"] == dict(total=4, both_clear=0, baseline_only_alarm=1,
                                          candidate_only_alarm=2, both_alarm=1)
    assert two["candidate_minus_baseline"]["alarm_rate"] == .25
    with pytest.raises(ValueError, match="complete paired"):
        _run(manifest, refs, left, _dataset(right[:-1], True), **options)
