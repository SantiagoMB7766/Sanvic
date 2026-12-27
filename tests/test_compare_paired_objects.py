"""Use independent projections and the existing evaluator as a parity oracle."""

from hashlib import sha256
from io import BytesIO
import json
import random

import pytest

from sanvic.compare_paired_objects import compare_paired_objects, main
from sanvic.evaluate_objects import evaluate_streams
from sanvic.negative_group_support import compare_negative_groups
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


def _focal_fixture():
    m = _inventory(_session("a", "g", 3), _session("b", "h", 3))
    refs = [_frame("a", 0, (39,)), _frame("a", 1), _frame("a", 2),
            _frame("b", 0, (39, 39)), _frame("b", 1), _frame("b", 2)]
    a = [_frame("a", 0, (39, 41), True), _frame("a", 1, (41,), True),
         _frame("a", 2, (39, 41), True), _frame("b", 1, predicted=True)]
    b = [_frame("a", 0, (41,), True), _frame("a", 1, (39,), True),
         _frame("b", 0, (39,), True), _frame("b", 2, (39,), True)]
    b[-1]["objects"][0]["score"] = .2
    return m, refs, a, b


def _focal_oracle(m, refs, a, b, result):
    def projected(rows):
        return [dict(row, objects=[o for o in row["objects"] if o["class_id"] == 39])
                for row in rows]

    # Rebuild independent JSONL projections; no call to the focal implementation.
    expected = _run(m, _dataset(refs), _dataset(projected(a), True),
                    _dataset(projected(b), True))
    for label in ("full_agenda", "common_export_keys"):
        assert result[label] == expected[label]
    negative = compare_negative_groups(
        BytesIO(m), BytesIO(_dataset(refs)), BytesIO(_dataset(a, True)),
        BytesIO(_dataset(b, True)), partition="validation", class_id=39, score_threshold=.4,
    )
    for key in ("overall", "groups", "negative_groups", "common_observed_groups"):
        assert result["target_negative_support"][key] == negative[key]


def test_focal_one_pass_retains_original_coverage_and_negative_support(monkeypatch):
    m, refs, a, b = _focal_fixture()
    calls = []
    update = ObjectEvaluator.update

    def counted(self, reference, predictions):
        calls.append(1)
        return update(self, reference, predictions)

    with monkeypatch.context() as patch:
        patch.setattr(ObjectEvaluator, "update", counted)
        raw = (m, _dataset(refs), _dataset(a, True), _dataset(b, True))
        result = _run(*raw, class_id=39)
    assert len(calls) == 2 * len(refs)
    assert result["class_id"] == 39 and result["all_class_evaluation"] is False
    assert result["scope"] == "dev_paired_single_class_export_quality"
    assert result["target_negative_support"]["reference_empty_scope"] == "selected_class_only"
    assert result["admissions"] == dict(both_present=2, baseline_only=2, candidate_only=2,
                                        neither_present=0, baseline_explicit_empty=1,
                                        candidate_explicit_empty=0)
    assert result["source_projection"]["baseline"] == dict(
        target_explicit_empty=2, ignored_other_class_objects=3, retained_target_objects=2)
    assert result["source_projection"]["candidate"] == dict(
        target_explicit_empty=1, ignored_other_class_objects=1, retained_target_objects=3)
    assert _counts(result["full_agenda"]["baseline"]) == (1, 1, 2)
    assert _counts(result["full_agenda"]["candidate"]) == (1, 1, 2)
    assert _counts(result["common_export_keys"]["baseline"]) == (1, 0, 0)
    assert _counts(result["common_export_keys"]["candidate"]) == (0, 1, 1)
    for key, payload in zip(("manifest", "reference", "baseline_prediction", "candidate_prediction"), raw):
        assert result[key + "_sha256"] == sha256(payload).hexdigest()
    _focal_oracle(m, refs, a, b, result)


def test_focal_randomized_against_existing_projection_and_negatives():
    m, refs, _, _ = _focal_fixture()
    rng = random.Random(39)
    for _ in range(48):
        arms = []
        for _ in range(2):
            rows = []
            for ref in refs:
                if rng.randrange(2):
                    row = _frame(*_key(ref), [rng.choice((39, 40, 41)) for _ in range(rng.randrange(4))], True)
                    for obj in row["objects"]:
                        obj["score"] = rng.choice((.2, .4, .9))
                    rows.append(row)
            arms.append(rows)
        a, b = arms
        result = _run(m, _dataset(refs), _dataset(a, True), _dataset(b, True), class_id=39)
        _focal_oracle(m, refs, a, b, result)


@pytest.mark.parametrize("class_id", [True, -1, 80, 39.0])
def test_focal_invalid_class_id(class_id):
    m, refs, a, b = _focal_fixture()
    with pytest.raises(ValueError, match="COCO class"):
        _run(m, _dataset(refs), _dataset(a, True), _dataset(b, True), class_id=class_id)


@pytest.mark.parametrize("kind", ["other_reference", "other_invalid_box", "other_invalid_score",
                                  "other_invalid_class", "test"])
def test_focal_never_hides_invalid_discarded_inputs(kind):
    m, refs, a, b = _focal_fixture()
    options = dict(class_id=39)
    if kind == "other_reference":
        refs[1] = _frame("a", 1, (41,))
    elif kind == "other_invalid_box":
        a[0]["objects"][1]["box"] = [.8, .2, .5, .6]
    elif kind == "other_invalid_score":
        a[0]["objects"][1]["score"] = .01
    elif kind == "other_invalid_class":
        a[0]["objects"][1]["class_id"] = 80
    else:
        options["partition"] = "test"
    with pytest.raises(ValueError):
        _run(m, _dataset(refs), _dataset(a, True), _dataset(b, True), **options)


def test_focal_empty_reference_support_and_cli(tmp_path, monkeypatch):
    m = _inventory(_session("a", "g"))
    refs = [_frame("a", 0, (39,))]
    a = [_frame("a", 0, (41,), True)]
    b = []
    raw = (m, _dataset(refs), _dataset(a, True), _dataset(b, True))
    args = ["compare_paired_objects", "--partition", "validation", "--seed", "21",
            "--resamples", "41", "--class-id", "39"]
    for name, payload in zip(("manifest", "annotations", "baseline", "candidate"), raw):
        path = tmp_path / name
        path.write_bytes(payload)
        args.extend([f"--{name}", str(path)])
    report = tmp_path / "report.json"
    args.extend(["--report", str(report)])
    monkeypatch.setattr("sys.argv", args)
    main()
    result = json.loads(report.read_bytes())
    assert result["target_negative_support"]["overall"]["negative_frames"] == 0
    assert result["target_negative_support"]["overall"]["baseline"]["coverage"] is None
    assert result["source_projection"]["baseline"]["target_explicit_empty"] == 1
    assert result["admissions"]["baseline_explicit_empty"] == 0
    assert result["common_export_keys"]["statistics"] is None
    assert result == _run(*raw, class_id=39)
    assert "class_id" not in _run(*raw)


def test_equal_group_statistics_reused_without_mutable_aliases(monkeypatch):
    from sanvic import compare_paired_objects as module

    calls = []
    original = module.compare_group_counts

    def counted(groups, **kwargs):
        calls.append(groups.copy())
        return original(groups, **kwargs)

    monkeypatch.setattr(module, "compare_group_counts", counted)
    m = _inventory(_session("a", "g"), _session("b", "h"))
    refs = [_frame("a", 0, (39,)), _frame("b", 0, (39,))]
    preds = [_frame("a", 0, (39,), True), _frame("b", 0, (39,), True)]
    result = _run(m, _dataset(refs), _dataset(preds, True), _dataset(preds, True))
    assert len(calls) == 1
    full = result["full_agenda"]["statistics"]
    common = result["common_export_keys"]["statistics"]
    assert full == common == original(calls[0], seed=21, resamples=41)
    common["bootstrap"]["metrics"]["recall"]["percentile_95"][0] = 123
    assert full["bootstrap"]["metrics"]["recall"]["percentile_95"][0] == 0
    common["leave_one_group_out"].clear()
    assert full["leave_one_group_out"]


def test_equal_group_counts_with_omitted_negatives_keep_frame_summaries(monkeypatch):
    from sanvic import compare_paired_objects as module

    calls = []
    original = module.compare_group_counts

    def counted(groups, **kwargs):
        calls.append(groups.copy())
        return original(groups, **kwargs)

    monkeypatch.setattr(module, "compare_group_counts", counted)
    m = _inventory(_session("a", "g", 2), _session("b", "h", 2))
    refs = [_frame("a", 0, (39,)), _frame("a", 1),
            _frame("b", 0, (39,)), _frame("b", 1)]
    a = [_frame("a", 0, (39,), True), _frame("a", 1, (41,), True),
         _frame("b", 0, (39,), True)]
    b = [_frame("a", 0, (39,), True), _frame("b", 0, (39,), True)]
    result = _run(m, _dataset(refs), _dataset(a, True), _dataset(b, True), class_id=39)
    assert len(calls) == 1
    assert result["full_agenda"]["statistics"] == result["common_export_keys"]["statistics"]
    assert result["full_agenda"]["baseline"]["frames_evaluated"] == 4
    assert result["common_export_keys"]["baseline"]["frames_evaluated"] == 2
    assert result["admissions"]["baseline_only"] == result["admissions"]["neither_present"] == 1
    assert result["target_negative_support"]["overall"]["negative_frames"] == 2


def test_same_micro_counts_different_group_ids_do_not_reuse_statistics(monkeypatch):
    from sanvic import compare_paired_objects as module

    calls = []
    original = module.compare_group_counts

    def counted(groups, **kwargs):
        calls.append(groups.copy())
        return original(groups, **kwargs)

    monkeypatch.setattr(module, "compare_group_counts", counted)
    m = _inventory(_session("a", "g"), _session("b", "h"))
    refs = [_frame("a", 0, (39,)), _frame("b", 0)]
    preds = [_frame("a", 0, (39,), True)]
    result = _run(m, _dataset(refs), _dataset(preds, True), _dataset(preds, True))
    assert len(calls) == 2
    full = result["full_agenda"]["statistics"]
    common = result["common_export_keys"]["statistics"]
    assert full["baseline"] == common["baseline"] and full["candidate"] == common["candidate"]
    assert full["group_count"] == 2 and common["group_count"] == 1
    assert full["bootstrap"]["attempted"] == 41 and common["bootstrap"]["attempted"] == 0
    assert full == original(calls[0], seed=21, resamples=41)
    assert common == original(calls[1], seed=21, resamples=41)


def test_positive_support_separates_omissions_from_observed_errors():
    m, refs, a, b = _focal_fixture()
    raw = (m, _dataset(refs), _dataset(a, True), _dataset(b, True))
    original = _run(*raw, class_id=39)
    result = _run(*raw, class_id=39, positive_support=True)
    support = result.pop("positive_reference_support")
    assert result == original
    overall = support["overall"]
    assert overall["reference_instances_by_admission"] == {
        "both_present": 1, "baseline_only": 0, "candidate_only": 2, "neither_present": 0,
    }
    assert overall["baseline"] == {
        "omitted_reference_instances": 2, "observed_reference_instances": 1,
        "false_negatives_omitted": 2, "false_negatives_observed": 0,
        "true_positives": 1, "reference_coverage": 1 / 3, "recall_observed": 1.0,
    }
    assert overall["candidate"] == {
        "omitted_reference_instances": 0, "observed_reference_instances": 3,
        "false_negatives_omitted": 0, "false_negatives_observed": 2,
        "true_positives": 1, "reference_coverage": 1.0, "recall_observed": 1 / 3,
    }
    assert support["positive_groups"] == 2
    assert support["common_positive_groups"] == 1
    assert support["groups"]["h"]["baseline"]["recall_observed"] is None


def test_positive_support_no_positive_and_no_observed_instances():
    m = _inventory(_session("a", "g", 2), _session("b", "h"))
    refs = [_frame("a", 0), _frame("a", 1, (39, 39)), _frame("b", 0)]
    a = [_frame("a", 0, predicted=True)]
    result = _run(m, _dataset(refs), _dataset(a, True), _dataset([], True),
                  positive_support=True)
    support = result["positive_reference_support"]
    for arm in ("baseline", "candidate"):
        assert support["overall"][arm]["false_negatives_omitted"] == 2
        assert support["overall"][arm]["recall_observed"] is None
        assert support["groups"]["h"][arm]["reference_coverage"] is None
    assert support["common_positive_groups"] == 0


def test_positive_support_randomized_against_observed_row_oracle():
    m, refs, _, _ = _focal_fixture()
    rng = random.Random(25)
    for _ in range(64):
        arms = []
        for _arm in range(2):
            rows = []
            for ref in refs:
                if rng.randrange(2):
                    rows.append(_frame(*_key(ref), (39,) * rng.randrange(4), True))
            arms.append(rows)
        result = _run(m, _dataset(refs), *(_dataset(rows, True) for rows in arms),
                      class_id=39, positive_support=True)
        for group, sessions in (("g", {"a"}), ("h", {"b"}), (None, {"a", "b"})):
            scope = [ref for ref in refs if _key(ref)[0] in sessions]
            summary = result["positive_reference_support"]
            support = summary["overall"] if group is None else summary["groups"][group]
            total = sum(len(ref["objects"]) for ref in scope)
            for name, rows in zip(("baseline", "candidate"), arms):
                keyed = {_key(row): row for row in rows}
                observed = sum(len(ref["objects"]) for ref in scope if _key(ref) in keyed)
                # All boxes in this fixture coincide exactly, so cardinality
                # is the minimum of the two independently counted multiplicities.
                tp = sum(min(len(ref["objects"]), len(keyed[_key(ref)]["objects"]))
                         for ref in scope if _key(ref) in keyed)
                actual = support[name]
                assert actual["omitted_reference_instances"] == total - observed
                assert actual["observed_reference_instances"] == observed
                assert actual["true_positives"] == tp
                assert actual["false_negatives_observed"] == observed - tp
                assert actual["recall_observed"] == (tp / observed if observed else None)


def test_positive_support_requires_boolean():
    m, refs, a, b = _focal_fixture()
    with pytest.raises(ValueError, match="boolean"):
        _run(m, _dataset(refs), _dataset(a, True), _dataset(b, True),
             positive_support=1)


def test_positive_support_cli_counts_filtered_prediction_as_observed(tmp_path, monkeypatch):
    manifest = _inventory(_session("a", "g"))
    refs = [_frame("a", 0, (39,))]
    preds = [_frame("a", 0, (39,), True)]
    preds[0]["objects"][0]["score"] = .2
    args = ["compare_paired_objects", "--partition", "validation", "--seed", "25",
            "--resamples", "4", "--class-id", "39", "--positive-support"]
    for name, raw in zip(("manifest", "annotations", "baseline", "candidate"),
                         (manifest, _dataset(refs), _dataset(preds, True), _dataset([], True))):
        path = tmp_path / name
        path.write_bytes(raw)
        args.extend([f"--{name}", str(path)])
    report = tmp_path / "report.json"
    monkeypatch.setattr("sys.argv", args + ["--report", str(report)])
    main()
    support = json.loads(report.read_bytes())["positive_reference_support"]["overall"]
    assert support["baseline"]["false_negatives_observed"] == 1
    assert support["baseline"]["false_negatives_omitted"] == 0
    assert support["baseline"]["recall_observed"] == 0
    assert support["candidate"]["false_negatives_observed"] == 0
    assert support["candidate"]["false_negatives_omitted"] == 1
    assert support["candidate"]["recall_observed"] is None


def test_instance_support_equal_totals_hide_substitution_and_ambiguity():
    manifest = _inventory(_session("a", "g", 3))
    refs = [_frame("a", i, (39, 39)) for i in range(3)]
    for i in (0, 2):
        refs[i]["objects"][1]["box"] = [.7, .7, .8, .8]
    baseline = [_frame("a", 0, (39,), True), _frame("a", 1, (39,), True)]
    candidate = [_frame("a", i, (39,), True) for i in range(3)]
    candidate[0]["objects"][0]["box"] = [.7, .7, .8, .8]
    raw = (manifest, _dataset(refs), _dataset(baseline, True), _dataset(candidate, True))
    ordinary = _run(*raw, class_id=39)
    result = _run(*raw, class_id=39, instance_support=True)
    diagnostic = result.pop("instance_support")
    assert result == ordinary
    overall = diagnostic["overall"]
    assert overall == diagnostic["groups"]["g"]
    assert overall["reference_instances"] == 6
    assert overall["common_observed_reference_instances"] == 4
    assert overall["transitions"]["forced"]["impossible"] == 1
    assert overall["transitions"]["impossible"]["forced"] == 1
    assert overall["transitions"]["ambiguous"]["ambiguous"] == 2
    assert overall["transitions"]["omitted"]["forced"] == 1
    assert overall["transitions"]["omitted"]["impossible"] == 1
    assert overall["common_observed"] == dict(
        certain_loss_instances=1, possible_loss_instances=3,
        certain_gain_instances=1, possible_gain_instances=3,
        ambiguous_reference_instances=2,
    )
    assert ordinary["common_export_keys"]["baseline"] == ordinary["common_export_keys"]["candidate"]


def test_instance_support_requires_boolean():
    m, refs, a, b = _fixture()
    with pytest.raises(ValueError):
        _run(m, _dataset(refs), _dataset(a, True), _dataset(b, True), instance_support=1)
