"""Use independent projections and the existing evaluator as a parity oracle."""

from hashlib import sha256
from io import BytesIO
import json
import random

import pytest

from sanvic.compare_paired_objects import compare_paired_objects, main
from sanvic.evaluate_objects import evaluate_streams
from sanvic.object_evaluation import ObjectEvaluator


def _jsonl(rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def _session(name, group, frames=1, partition="validation"):
    return dict(kind="session", session_id=name, group_id=group, frame_count=frames,
                partition=partition, video_sha256=sha256(name.encode()).hexdigest())


def _inventory(*sessions):
    return _jsonl([dict(kind="corpus_manifest", schema_version=1), *sessions,
                   dict(kind="end", sessions=len(sessions))])


def _frame(session, index, classes=(), predicted=False):
    objects = [dict(class_id=c, box=[.1, .2, .5, .6]) for c in classes]
    if predicted:
        for obj in objects:
            obj["score"] = .9
    return dict(kind="frame", session_id=session, frame_index=index, objects=objects)


def _dataset(rows, predicted=False, floor=.1):
    header = dict(kind="manifest", role="predictions" if predicted else "reference",
                  schema_version=1)
    if predicted:
        header["score_floor"] = floor
    return _jsonl([header, *rows, dict(kind="end", records=len(rows))])


def _run(*inputs, **options):
    settings = dict(partition="validation", seed=21, resamples=41)
    settings.update(options)
    return compare_paired_objects(*(BytesIO(x) for x in inputs), **settings)


def _fixture():
    m = _inventory(_session("a", "g", 2), _session("b", "g", 2),
                   _session("c", "h"), _session("d", "i"))
    refs = [_frame("a", 0, (1,)), _frame("a", 1, (2,)), _frame("b", 0, (3,)),
            _frame("b", 1), _frame("c", 0), _frame("d", 0, (1,))]
    a = [_frame("a", 0, (1,), True), _frame("a", 1, (2,), True),
         _frame("c", 0, predicted=True)]
    b = [_frame("a", 0, predicted=True), _frame("b", 0, (3,), True),
         _frame("c", 0, (4,), True)]
    return m, refs, a, b


def _counts(report):
    return tuple(report["micro"][key] for key in
                 ("true_positives", "false_positives", "false_negatives"))


def _key(row):
    return row["session_id"], row["frame_index"]


def _oracle(refs, a, b, result):
    common = set(map(_key, a)) & set(map(_key, b))
    for label, rows, left, right in (
        ("full_agenda", refs, a, b),
        ("common_export_keys", [r for r in refs if _key(r) in common],
         [r for r in a if _key(r) in common], [r for r in b if _key(r) in common]),
    ):
        for arm, preds in (("baseline", left), ("candidate", right)):
            expected = evaluate_streams(BytesIO(_dataset(rows)), BytesIO(_dataset(preds, True)))
            observed = result[label][arm]
            assert observed == {key: expected[key] for key in observed}
            if result[label]["statistics"] is not None:
                assert result[label]["statistics"][arm] == observed["micro"]


def test_four_admission_states_support_and_single_matching(monkeypatch):
    m, refs, a, b = _fixture()
    calls = []
    update = ObjectEvaluator.update

    def counted(self, reference, predictions):
        calls.append(1)
        return update(self, reference, predictions)

    monkeypatch.setattr(ObjectEvaluator, "update", counted)
    inputs = (m, _dataset(refs), _dataset(a, True), _dataset(b, True))
    result = _run(*inputs)
    assert len(calls) == 2 * len(refs)
    assert result["admissions"] == dict(both_present=2, baseline_only=1, candidate_only=1,
                                        neither_present=2, baseline_explicit_empty=1,
                                        candidate_explicit_empty=1)
    assert _counts(result["full_agenda"]["baseline"]) == (2, 0, 2)
    assert _counts(result["full_agenda"]["candidate"]) == (1, 1, 3)
    assert _counts(result["common_export_keys"]["baseline"]) == (1, 0, 0)
    assert _counts(result["common_export_keys"]["candidate"]) == (0, 1, 1)
    assert result["groups"]["g"]["full_reference_instances"] == 3
    assert result["groups"]["g"]["common_reference_instances"] == 1
    assert result["groups"]["h"]["both_present"] == 1
    assert result["groups"]["i"]["both_present"] == 0
    assert result["full_agenda"]["statistics"]["group_count"] == 3
    assert result["common_export_keys"]["statistics"]["group_count"] == 2
    for name, raw in zip(("manifest", "reference", "baseline_prediction", "candidate_prediction"),
                         inputs):
        assert result[name + "_sha256"] == sha256(raw).hexdigest()
    _oracle(refs, a, b, result)


def test_random_admissions_against_independent_projection():
    m, refs, _, _ = _fixture()
    rng = random.Random(21)
    for _ in range(64):
        arms = []
        for _ in range(2):
            rows = []
            for r in refs:
                if rng.randrange(2):
                    classes = [rng.randrange(4) for _ in range(rng.randrange(3))]
                    rows.append(_frame(*_key(r), classes, True))
            arms.append(rows)
        a, b = arms
        result = _run(m, _dataset(refs), _dataset(a, True), _dataset(b, True))
        _oracle(refs, a, b, result)


def test_no_common_support_is_not_zero_quality():
    m, refs, _, _ = _fixture()
    result = _run(m, _dataset(refs), _dataset([], True), _dataset([], True))
    assert result["common_export_keys"]["statistics"] is None
    assert result["common_export_keys"]["baseline"]["micro"]["recall"] is None
    assert result["common_export_keys"]["baseline"]["frames_evaluated"] == 0
    assert _counts(result["full_agenda"]["baseline"]) == (0, 0, 4)
    assert result["admissions"]["neither_present"] == 6


def test_equal_keys_full_and_common_are_identical():
    m, refs, _, _ = _fixture()
    preds = [_frame(*_key(r), tuple(o["class_id"] for o in r["objects"]), True) for r in refs]
    result = _run(m, _dataset(refs), _dataset(preds, True), _dataset(preds, True))
    assert result["full_agenda"] == result["common_export_keys"]


@pytest.mark.parametrize("kind", ["test", "mixed", "duplicate", "budget", "missing", "extra_ref",
                                  "extra_pred", "bad_footer", "floor", "seed", "draws", "iou"])
def test_reject_invalid_agendas_and_parameters(kind):
    sessions = [_session("a", "g")]
    refs = [_frame("a", 0)]
    preds = []
    floor = .1
    kwargs = {}
    if kind == "test":
        kwargs["partition"] = "test"
    elif kind == "mixed":
        sessions.append(_session("b", "h", partition="train"))
    elif kind == "duplicate":
        sessions.append(dict(sessions[0], session_id="b"))
    elif kind == "budget":
        sessions[0]["frame_count"] = 100001
    elif kind == "missing":
        refs = []
    elif kind == "extra_ref":
        refs.append(_frame("a", 1))
    elif kind == "extra_pred":
        preds.append(_frame("a", 1, predicted=True))
    elif kind == "floor":
        floor = .5
    elif kind == "seed":
        kwargs["seed"] = True
    elif kind == "draws":
        sessions = [_session(f"s{i:03}", f"g{i:03}") for i in range(101)]
        kwargs["resamples"] = 10000
    elif kind == "iou":
        kwargs["min_iou"] = 0
    m, r, a = _inventory(*sessions), _dataset(refs), _dataset(preds, True, floor)
    b = _dataset([], True)
    if kind == "bad_footer":
        b += b"\n"
    with pytest.raises(ValueError):
        _run(m, r, a, b, **kwargs)


def test_cli_exclusive_publication(tmp_path, monkeypatch):
    m, refs, a, b = _fixture()
    args = ["compare_paired_objects", "--partition", "validation", "--seed", "21",
            "--resamples", "41"]
    for name, raw in zip(("manifest", "annotations", "baseline", "candidate"),
                         (m, _dataset(refs), _dataset(a, True), _dataset(b, True))):
        path = tmp_path / name
        path.write_bytes(raw)
        args.extend([f"--{name}", str(path)])
    report = tmp_path / "report.json"
    args.extend(["--report", str(report)])
    monkeypatch.setattr("sys.argv", args)
    main()
    original = report.read_bytes()
    assert json.loads(original)["admissions"]["both_present"] == 2
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and report.read_bytes() == original
    report.unlink()
    (tmp_path / "candidate").write_bytes(b"invalid")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and not report.exists()
