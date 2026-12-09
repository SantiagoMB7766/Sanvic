import hashlib
from io import BytesIO
import json

import pytest

from sanvic.compare_class_projection import compare_class_projection, main


def _jsonl(*rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def _manifest():
    return _jsonl(
        dict(kind="corpus_manifest", schema_version=1),
        *(dict(kind="session", session_id=name, group_id=group, partition="train",
               frame_count=1, video_sha256=hashlib.sha256(name.encode()).hexdigest())
          for name, group in (("a", "g1"), ("b", "g1"), ("c", "g2"))),
        dict(kind="end", sessions=3),
    )


def _object(cls, predicted=False, score=.9):
    item = dict(class_id=cls, box=[.1, .2, .5, .6])
    if predicted:
        item["score"] = score
    return item


def _frame(name, *objects):
    return dict(kind="frame", session_id=name, frame_index=0, objects=list(objects))


def _dataset(*rows, predicted=False, floor=.1):
    header = dict(kind="manifest", schema_version=1,
                  role="predictions" if predicted else "reference")
    if predicted:
        header["score_floor"] = floor
    return _jsonl(header, *rows, dict(kind="end", records=len(rows)))


def _inputs():
    refs = _dataset(_frame("a", _object(39)), _frame("b"), _frame("c"))
    left = _dataset(_frame("a", _object(39, True), _object(41, True)),
                    _frame("b", _object(41, True)), predicted=True)
    right = _dataset(_frame("a", _object(41, True)),
                     _frame("b", _object(39, True), _object(0, True)),
                     _frame("c", _object(41, True)), predicted=True)
    return _manifest(), refs, left, right


def _run(*inputs, class_id=39, **kwargs):
    streams = [BytesIO(x) if isinstance(x, bytes) else x for x in inputs]
    return compare_class_projection(*streams, class_id=class_id, partition="train",
                                    seed=31, resamples=41, **kwargs)


def test_other_classes_not_scored_and_missing_frames_not_created():
    manifest, refs, left, right = _inputs()
    result = _run(manifest, refs, left, right)
    assert result["all_class_evaluation"] is False
    assert result["class_id"] == 39
    assert result["source_reference"]["sha256"] == hashlib.sha256(refs).hexdigest()
    a, b = (result["source_predictions"][key] for key in ("baseline", "candidate"))
    assert a["source_sha256"] == hashlib.sha256(left).hexdigest()
    assert b["source_sha256"] == hashlib.sha256(right).hexdigest()
    assert (a["raw_explicit_empty"], a["class_explicit_empty"]) == (0, 1)
    assert (b["raw_explicit_empty"], b["class_explicit_empty"]) == (0, 2)
    assert (a["ignored_other_class_objects"], b["ignored_other_class_objects"]) == (2, 3)
    comparison = result["projected_comparison"]
    adm = comparison["admissions"]
    assert (adm["both_present"], adm["baseline_only"], adm["candidate_only"],
            adm["neither_present"]) == (2, 0, 1, 0)
    assert adm["baseline_score_floor"] == adm["candidate_score_floor"] == .1
    assert comparison["group_coverage"]["g2"]["baseline_missing"] == 1
    for key, expected in (("baseline", (1, 0, 0)), ("candidate", (0, 1, 1))):
        counts = comparison["statistics"][key]
        assert tuple(counts[k] for k in ("true_positives", "false_positives",
                                        "false_negatives")) == expected
    assert result == _run(manifest, refs, left, right)


@pytest.mark.parametrize("class_id", [True, -1, 80, 39.0])
def test_rejects_noncanonical_class_id(class_id):
    with pytest.raises(ValueError, match="COCO class"):
        _run(*_inputs(), class_id=class_id)


def test_reference_must_explicitly_be_class_scoped():
    manifest, _, left, right = _inputs()
    refs = _dataset(_frame("a", _object(39), _object(41)), _frame("b"), _frame("c"))
    with pytest.raises(ValueError, match="only the selected class"):
        _run(manifest, refs, left, right)


@pytest.mark.parametrize("bad", [
    _dataset(_frame("a", _object(41, True, .05)), predicted=True),
    _dataset(_frame("a", dict(class_id=41, box=[.5, .2, .1, .6], score=.9)),
             predicted=True),
    _dataset(_frame("a", _object(41, True)), predicted=True).rsplit(b"\n", 2)[0] + b"\n",
])
def test_other_class_objects_and_footer_still_validate(bad):
    manifest, refs, _, right = _inputs()
    with pytest.raises(ValueError):
        _run(manifest, refs, bad, right)


def test_score_floor_and_foreign_row_not_hidden():
    manifest, refs, _, right = _inputs()
    high = _dataset(_frame("a", _object(41, True)), predicted=True, floor=.8)
    with pytest.raises(ValueError, match="below the export score floor"):
        _run(manifest, refs, high, right)
    foreign = _dataset(_frame("z", _object(41, True)), predicted=True)
    with pytest.raises(ValueError, match="no corresponding annotation"):
        _run(manifest, refs, foreign, right)


def test_reference_change_during_comparison_rejected():
    manifest, refs, left, right = _inputs()
    changed = _dataset(_frame("a"), _frame("b", _object(39)), _frame("c"))

    class Changed(BytesIO):
        rewinds = 0

        def seek(self, offset, whence=0):
            if (offset, whence) == (0, 0):
                self.rewinds += 1
                if self.rewinds == 2:
                    super().seek(0)
                    super().truncate()
                    super().write(changed)
            return super().seek(offset, whence)

    with pytest.raises(ValueError, match="Reference changed"):
        _run(manifest, Changed(refs), left, right)


def test_fixed_projection_budget_and_cli_exclusive(tmp_path, monkeypatch):
    from sanvic import compare_class_projection as module

    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_PROJECTION_BYTES", 100)
        with pytest.raises(ValueError, match="byte budget"):
            _run(*_inputs())
    with monkeypatch.context() as patch:
        patch.setattr(module, "MAX_FRAMES", 2)
        with pytest.raises(ValueError, match="frame budget"):
            _run(*_inputs())
    args = ["compare_class_projection", "--class-id", "39", "--partition", "train",
            "--seed", "31", "--resamples", "41"]
    for name, data in zip(("manifest", "annotations", "baseline", "candidate"), _inputs()):
        path = tmp_path / name
        path.write_bytes(data)
        args.extend([f"--{name}", str(path)])
    report = tmp_path / "report.json"
    args.extend(["--report", str(report)])
    monkeypatch.setattr("sys.argv", args)
    main()
    original = report.read_bytes()
    assert json.loads(original)["class_id"] == 39
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and report.read_bytes() == original
    report.unlink()
    (tmp_path / "candidate").write_bytes(b"invalid")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and not report.exists()
