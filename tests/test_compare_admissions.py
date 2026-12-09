import hashlib
import io
import json
import random

import pytest

from sanvic.compare_admissions import compare_admissions, main


def dataset(role, keys, *, nonempty=(), floor=0.4):
    manifest = {"kind": "manifest", "schema_version": 1, "role": role}
    if role == "predictions":
        manifest["score_floor"] = floor
    rows = [manifest]
    for session, index in keys:
        objects = []
        if (session, index) in nonempty:
            item = {"class_id": 0, "box": [0.1, 0.1, 0.5, 0.5]}
            if role == "predictions":
                item["score"] = 0.9
            objects.append(item)
        rows.append({"kind": "frame", "session_id": session, "frame_index": index,
                     "objects": objects})
    rows.append({"kind": "end", "records": len(keys)})
    return ("\n".join(map(json.dumps, rows)) + "\n").encode()


def run(keys, a, b):
    return compare_admissions(
        io.BytesIO(dataset("reference", keys)),
        io.BytesIO(dataset("predictions", a)),
        io.BytesIO(dataset("predictions", b)),
    )


def test_equal_marginal_counts_do_not_imply_same_frames():
    keys = [("s", i) for i in range(4)]
    result = run(keys, keys[:2], keys[1:3])
    assert result["baseline_present"] == result["candidate_present"] == 2
    assert [result[k] for k in (
        "both_present", "baseline_only", "candidate_only", "neither_present",
    )] == [1, 1, 1, 1]
    assert result["identical_exported_frame_keys"] is False
    assert result["all_reference_frames_present_in_both"] is False


def test_same_keys_with_omissions_and_explicit_empty():
    keys = [("s", 0), ("s", 1), ("t", 0)]
    a = dataset("predictions", keys[1:], nonempty=[keys[1]])
    b = dataset("predictions", keys[1:], floor=0.2)
    ref = dataset("reference", keys)
    result = compare_admissions(*(io.BytesIO(x) for x in (ref, a, b)))
    assert result["identical_exported_frame_keys"] is True
    assert result["all_reference_frames_present_in_both"] is False
    assert result["baseline_explicit_empty"] == 1
    assert result["candidate_explicit_empty"] == 2
    assert result["baseline_score_floor"] == 0.4
    assert result["candidate_score_floor"] == 0.2
    assert result["reference_sha256"] == hashlib.sha256(ref).hexdigest()
    assert result["baseline_prediction_sha256"] == hashlib.sha256(a).hexdigest()
    assert result["candidate_prediction_sha256"] == hashlib.sha256(b).hexdigest()
    assert result["pixel_identity_verified"] is result["native_inference_verified"] is False


def test_complete_and_empty_references_distinct():
    keys = [("s", 0)]
    assert run(keys, keys, keys)["all_reference_frames_present_in_both"] is True
    result = run([], [], [])
    assert result["nonempty_reference"] is False
    assert result["all_reference_frames_present_in_both"] is None
    assert result["identical_exported_frame_keys"] is True


def test_against_set_oracle():
    rng = random.Random(193)
    keys = [(s, i) for s in ("a", "b", "c") for i in range(12)]
    population = set(keys)
    for _ in range(250):
        a = {k for k in keys if rng.randrange(2)}
        b = {k for k in keys if rng.randrange(2)}
        result = run(keys, sorted(a), sorted(b))
        assert result["both_present"] == len(a & b)
        assert result["baseline_only"] == len(a - b)
        assert result["candidate_only"] == len(b - a)
        assert result["neither_present"] == len(population - (a | b))
        assert result["identical_exported_frame_keys"] == (a == b)
        assert result["all_reference_frames_present_in_both"] == (a == b == population)


@pytest.mark.parametrize("extra", [[("a", 0)], [("s", 1)], [("z", 0)]])
@pytest.mark.parametrize("side", [0, 1])
def test_prediction_without_reference_rejected(extra, side):
    keys = [("s", 0), ("s", 2)]
    predictions = [keys, keys]
    predictions[side] = sorted(keys + extra)
    with pytest.raises(ValueError, match="no corresponding annotation"):
        run(keys, *predictions)


@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("corrupt", ["trailing", "missing_end", "wrong_count"])
def test_all_streams_must_finish(index, corrupt):
    keys = [("s", 0)]
    streams = [dataset(role, keys) for role in ("reference", "predictions", "predictions")]
    raw = streams[index]
    if corrupt == "trailing":
        streams[index] += b"extra\n"
    elif corrupt == "missing_end":
        streams[index] = b"\n".join(raw.splitlines()[:-1]) + b"\n"
    else:
        streams[index] = raw.replace(b'"records": 1', b'"records": 2')
    with pytest.raises(ValueError):
        compare_admissions(*(io.BytesIO(x) for x in streams))


def test_cli_exclusive_publication(tmp_path, monkeypatch):
    keys = [("s", 0)]
    ref, a, b, out = [tmp_path / name for name in ("r", "a", "b", "report")]
    ref.write_bytes(dataset("reference", keys))
    a.write_bytes(dataset("predictions", keys))
    b.write_bytes(dataset("predictions", []))
    monkeypatch.setattr("sys.argv", [
        "compare_admissions", "--annotations", str(ref), "--baseline", str(a),
        "--candidate", str(b), "--report", str(out),
    ])
    main()
    original = out.read_bytes()
    assert json.loads(original)["baseline_only"] == 1
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and out.read_bytes() == original
    out.unlink()
    b.write_bytes(b"invalid")
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and not out.exists()
