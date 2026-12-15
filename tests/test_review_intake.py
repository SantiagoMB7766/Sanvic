import hashlib
import io
import json
import sys

import pytest

from sanvic.review_intake import compare_intake, inspect_review, main


def encoded(*rows):
    return ("\n".join(json.dumps(r) for r in rows) + "\n").encode()


def inventory(*, group_leak=False, count=1):
    return encoded({"kind": "corpus_manifest", "schema_version": 1}, *[
        {"kind": "session", "session_id": "s" + str(i), "group_id": "g" + str(0 if group_leak else i),
         "partition": "validation" if group_leak and i else "train",
         "frame_count": count, "video_sha256": str(i) * 64} for i in range(3)],
        {"kind": "end", "sessions": 3})


PROVENANCE, PRELIMINARY = b"original provenance\n", b"original provisional proposal\n"
BINDING = dict(provenance_sha256=hashlib.sha256(PROVENANCE).hexdigest(),
               preliminary_sha256=hashlib.sha256(PRELIMINARY).hexdigest())
BOX = {"class_id": 15, "box": [.1, .2, .8, .9]}


def review(decisions=("reviewed", "uncertain", "pending"), *, ai=False):
    meta = dict(partition="train", prepared_manifest_sha256=hashlib.sha256(inventory()).hexdigest(),
                prepared_provenance_sha256=BINDING["provenance_sha256"],
                preliminary_sha256=BINDING["preliminary_sha256"],
                decisions=[{"session_id": "s" + str(i), "decision": d} for i, d in enumerate(decisions)],
                complete_review=all(d == "reviewed" for d in decisions))
    if ai:
        meta.update(reviewer_type="AI", human_attestation=False, usable_as_reference=False)
    return [{"kind": "manifest", "schema_version": 1, "role": "reference", "metadata": meta}, *[
        {"kind": "frame", "session_id": "s" + str(i), "frame_index": 0,
         "objects": [BOX] if i == 0 else []}
        for i, d in enumerate(decisions) if d == "reviewed"],
        {"kind": "end", "records": decisions.count("reviewed")}]


def inspect(rows):
    return inspect_review(io.BytesIO(inventory()), io.BytesIO(encoded(*rows)), **BINDING)


def test_unknown_and_pending_are_retained_without_negative_rows():
    result = inspect(review())
    assert result["decisions"] == dict(reviewed=1, uncertain=1, pending=1)
    assert result["explicit_empty_rows"] == 0 and result["boxes"] == 1
    train = result["corpus_audit"]["partitions"]["train"]
    assert train["declared_frames"] == 3 and train["missing_annotation_frames"] == 2
    assert train["negative_sessions"] == 0
    assert not result["human_identity_verified"] and not result["usable_as_final_reference"]


def test_diagnostic_pair_distinguishes_ai_and_does_not_make_final_references():
    a = encoded(*review(("reviewed", "reviewed", "reviewed")))
    b = encoded(*review(ai=True))
    result = compare_intake(*map(io.BytesIO, (inventory(), PROVENANCE, PRELIMINARY, a, b)), min_iou=.5)
    assert result["comparison"]["reviewed_both"] == 1
    assert result["comparison"]["reviewed_a_only"] == 2
    assert [r["frame_index"] for r in result["discrepancies"]] == [0, 0]
    assert result["review_b"]["experimental_or_nonhuman_declared"]
    assert not result["review_a"]["experimental_or_nonhuman_declared"]
    assert not result["final_reference_created"] and not result["independent_review_verified"]
    assert not result["media_alignment_verified"] and not result["rights_verified"]


@pytest.mark.parametrize("mutation", ["binding", "provenance", "proposal", "partition", "duplicate", "order",
    "missing_decision", "unknown_decision", "complete", "complete_int", "extra_decision_field",
    "row_for_uncertain", "missing_reviewed_row", "wrong_index", "footer", "duplicate_json_key"])
def test_reject_inconsistent_receipts_instead_of_counting_unknown_as_empty(mutation):
    rows = review()
    meta = rows[0]["metadata"]
    if mutation == "binding": meta["prepared_manifest_sha256"] = "0" * 64
    elif mutation == "provenance": meta["prepared_provenance_sha256"] = "0" * 64
    elif mutation == "proposal": meta["preliminary_sha256"] = "0" * 64
    elif mutation == "partition": meta["partition"] = "test"
    elif mutation == "duplicate": meta["decisions"][1]["session_id"] = "s0"
    elif mutation == "order": meta["decisions"].reverse()
    elif mutation == "missing_decision": meta["decisions"].pop()
    elif mutation == "unknown_decision": meta["decisions"][1]["decision"] = "absent"
    elif mutation == "complete": meta["complete_review"] = True
    elif mutation == "complete_int": meta["complete_review"] = 0
    elif mutation == "extra_decision_field": meta["decisions"][1]["objects"] = []
    elif mutation == "row_for_uncertain":
        rows.insert(-1, dict(kind="frame", session_id="s1", frame_index=0, objects=[]))
        rows[-1]["records"] = 2
    elif mutation == "missing_reviewed_row": rows.pop(1); rows[-1]["records"] = 0
    elif mutation == "wrong_index": rows[1]["frame_index"] = 1
    elif mutation == "footer": rows.pop()
    if mutation == "duplicate_json_key":
        data = encoded(*rows).replace(b'"role": "reference"', b'"role":"reference","role":"reference"')
        with pytest.raises(ValueError):
            inspect_review(io.BytesIO(inventory()), io.BytesIO(data), **BINDING)
    else:
        with pytest.raises(ValueError): inspect(rows)


@pytest.mark.parametrize("suffix", [b"\n", b'{}\n', b'not-json'])
def test_trailing_bytes_are_not_accepted(suffix):
    with pytest.raises(ValueError):
        inspect_review(io.BytesIO(inventory()), io.BytesIO(encoded(*review()) + suffix), **BINDING)


def test_all_unknown_is_valid_partial_intake_and_never_a_negative():
    r = inspect(review(("uncertain", "pending", "uncertain")))
    assert r["reference_rows"] == 0 and r["explicit_empty_rows"] == 0
    assert r["corpus_audit"]["partitions"]["train"]["missing_annotation_frames"] == 3


@pytest.mark.parametrize("kind", ["multiframe", "group_leak", "duplicate_media"])
def test_reject_non_image_profile_and_corpus_partition_regressions(kind):
    m = inventory(count=2) if kind == "multiframe" else inventory(group_leak=kind == "group_leak")
    rows = review(("reviewed", "reviewed", "reviewed"))
    if kind == "duplicate_media":
        m = m.replace(("1" * 64).encode(), ("0" * 64).encode())
    rows[0]["metadata"]["prepared_manifest_sha256"] = hashlib.sha256(m).hexdigest()
    with pytest.raises(ValueError):
        inspect_review(io.BytesIO(m), io.BytesIO(encoded(*rows)), **BINDING)


def test_cli_validates_before_publication_and_preserves_existing_report(tmp_path, monkeypatch):
    paths = [tmp_path / name for name in ("manifest", "provenance", "preliminary", "a", "b", "report")]
    for path, content in zip(paths, (inventory(), PROVENANCE, PRELIMINARY,
                                     encoded(*review()), encoded(*review(ai=True)))):
        path.write_bytes(content)
    argv = ["review_intake"]
    for name, path in zip(("manifest", "provenance", "preliminary", "review-a", "review-b", "report"), paths):
        argv.extend(("--" + name, str(path)))
    monkeypatch.setattr(sys, "argv", argv + ["--min-iou", ".5"])
    paths[4].write_bytes(encoded(*review(ai=True)) + b"\n")
    with pytest.raises(SystemExit): main()
    assert not paths[-1].exists() and not list(tmp_path.glob(".sanvic-*.tmp"))
    paths[4].write_bytes(encoded(*review(ai=True)))
    main()
    saved = paths[-1].read_bytes()
    assert json.loads(saved)["final_reference_created"] is False
    with pytest.raises(SystemExit): main()
    assert paths[-1].read_bytes() == saved
