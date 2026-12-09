import hashlib
from io import BytesIO
import json

import pytest

from sanvic.compare_grouped_objects import compare_grouped_objects, main


def _jsonl(*rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def _session(name, group, partition):
    return dict(kind="session", session_id=name, group_id=group, partition=partition,
                frame_count=1, video_sha256=hashlib.sha256(name.encode()).hexdigest())


def _frame(name, cls=None, predicted=False):
    objects = [] if cls is None else [dict(class_id=cls, box=[.1, .2, .5, .6])]
    if predicted and objects:
        objects[0]["score"] = .9
    return dict(kind="frame", session_id=name, frame_index=0, objects=objects)


def _dataset(*rows, predicted=False):
    header = dict(kind="manifest", role="predictions" if predicted else "reference",
                  schema_version=1)
    if predicted:
        header["score_floor"] = .1
    return _jsonl(header, *rows, dict(kind="end", records=len(rows)))


def _inputs():
    manifest = _jsonl(dict(kind="corpus_manifest", schema_version=1),
                      _session("a", "train", "train"), _session("b", "g", "test"),
                      _session("c", "g", "test"), _session("d", "h", "test"),
                      dict(kind="end", sessions=4))
    refs = _dataset(_frame("b", 1), _frame("c"), _frame("d", 2))
    baseline = _dataset(_frame("b", 1, True), _frame("c", predicted=True), predicted=True)
    candidate = _dataset(_frame("c", predicted=True), _frame("d", 2, True), predicted=True)
    return manifest, refs, baseline, candidate


def _run(*inputs):
    streams = [BytesIO(x) if isinstance(x, bytes) else x for x in inputs]
    return compare_grouped_objects(*streams, partition="test", seed=31, resamples=41)


def test_recomputes_counts_and_distinguishes_equal_cardinality_from_equal_keys():
    manifest, refs, baseline, candidate = _inputs()
    result = _run(manifest, refs, baseline, candidate)
    adm = result["admissions"]
    assert (adm["both_present"], adm["baseline_only"], adm["candidate_only"],
            adm["neither_present"]) == (1, 1, 1, 0)
    assert adm["baseline_explicit_empty"] == adm["candidate_explicit_empty"] == 1
    assert adm["identical_exported_frame_keys"] is False
    assert result["group_coverage"] == {
        "g": {"frames": 2, "baseline_missing": 0, "candidate_missing": 1},
        "h": {"frames": 1, "baseline_missing": 1, "candidate_missing": 0},
    }
    stats = result["statistics"]
    assert stats["group_count"] == 2
    assert stats["delta"] == {"precision": 0, "recall": 0, "f1": 0}
    assert stats["leave_one_group_out"]["g"]["recall"] == 1
    assert stats["leave_one_group_out"]["h"]["recall"] == -1
    assert stats["group_independence_verified"] is False
    assert result["manifest_sha256"] == hashlib.sha256(manifest).hexdigest()
    assert adm["reference_sha256"] == hashlib.sha256(refs).hexdigest()
    assert result == _run(manifest, refs, baseline, candidate)


@pytest.mark.parametrize("refs", [
    _dataset(_frame("b", 1), _frame("d", 2)),
    _dataset(_frame("a"), _frame("b", 1), _frame("c"), _frame("d", 2)),
])
def test_requires_exact_complete_partition(refs):
    manifest, _, baseline, candidate = _inputs()
    with pytest.raises(ValueError, match="exactly one"):
        _run(manifest, refs, baseline, candidate)


def test_rejects_prediction_changed_after_admission_pass():
    manifest, refs, baseline, candidate = _inputs()

    class Changed(BytesIO):
        rewinds = 0

        def seek(self, offset, whence=0):
            if (offset, whence) == (0, 0):
                self.rewinds += 1
                if self.rewinds == 2:
                    super().seek(0)
                    super().truncate()
                    super().write(candidate)
            return super().seek(offset, whence)

    with pytest.raises(ValueError, match="changed between passes"):
        _run(manifest, refs, Changed(baseline), candidate)


def test_cli_never_replaces_existing_output(tmp_path, monkeypatch):
    args = ["compare_grouped_objects", "--partition", "test", "--seed", "31",
            "--resamples", "41"]
    for name, data in zip(("manifest", "annotations", "baseline", "candidate"), _inputs()):
        path = tmp_path / name
        path.write_bytes(data)
        args.extend([f"--{name}", str(path)])
    report = tmp_path / "report.json"
    args.extend(["--report", str(report)])
    monkeypatch.setattr("sys.argv", args)
    main()
    original = report.read_bytes()
    assert json.loads(original)["statistics"]["group_count"] == 2
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and report.read_bytes() == original
    report.unlink()
    (tmp_path / "candidate").write_bytes(b"invalid")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and not report.exists()
