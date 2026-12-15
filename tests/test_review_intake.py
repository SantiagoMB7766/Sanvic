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


def compare(a, b, *, receipt=None):
    return compare_intake(*map(io.BytesIO, (inventory(), PROVENANCE, PRELIMINARY,
                                           encoded(*a), encoded(*b))), min_iou=.5,
                          receipt=io.BytesIO(receipt) if receipt is not None else None)


def confirmation(a, b, *, blind=None):
    return {"kind": "review_attribution_receipt", "schema_version": 1,
            "confirmations": [{"review": "b", "review_sha256": hashlib.sha256(encoded(*b)).hexdigest(),
                "reviewer_id": "reviewer-b", "confirmed_by": "custodian", "source_id": "statement-1",
                "human_review_confirmed": True, "blind_review_confirmed": blind}]}


def test_iou_agreement_still_requires_exact_boundary_reconciliation():
    a = review(("reviewed", "reviewed", "reviewed"))
    b = review(("reviewed", "reviewed", "reviewed"))
    b[1]["objects"] = [{"class_id": 15, "box": [.1, .2, .81, .9]}]
    r = compare(a, b)
    assert r["comparison"]["boxes"]["matched_boxes"] == 1
    assert r["comparison"]["box_disagreement_frames"] == 0
    exact = r["exact_reconciliation"]
    assert exact["declared_images"] == 3 and exact["exact_agreement_images"] == 2
    assert exact["exact_empty_agreement_images"] == 2 and exact["unresolved_images"] == 1
    assert exact["queue"][0]["reason"] == "boxes_differ"
    assert not exact["automatically_adjudicated"] and not r["final_reference_created"]


def test_exact_boxes_ignore_order_but_preserve_duplicate_multiplicity():
    a, b = review(), review()
    other = {"class_id": 15, "box": [.2, .2, .7, .9]}
    a[1]["objects"] = [BOX, other, BOX]
    b[1]["objects"] = [other, BOX, BOX]
    assert compare(a, b)["exact_reconciliation"]["exact_agreement_images"] == 1
    b[1]["objects"].pop()
    exact = compare(a, b)["exact_reconciliation"]
    assert exact["exact_agreement_images"] == 0 and exact["queue"][0]["reason"] == "boxes_differ"


def test_both_unknown_and_pending_remain_in_queue_and_denominator():
    a, b = review(("uncertain", "pending", "uncertain")), review(("uncertain", "pending", "pending"))
    exact = compare(a, b)["exact_reconciliation"]
    assert exact["declared_images"] == exact["unresolved_images"] == 3
    assert exact["exact_agreement_images"] == exact["exact_empty_agreement_images"] == 0
    assert [r["reason"] for r in exact["queue"]] == ["uncertain_review", "pending_review", "uncertain_review"]
    assert all(r["boxes_a"] is None and r["boxes_b"] is None for r in exact["queue"])


@pytest.mark.parametrize("blind", [None, False, True])
def test_custodian_confirmation_is_bound_and_does_not_rewrite_embedded_metadata(blind):
    a, b = review(), review(ai=True)
    receipt = confirmation(a, b, blind=blind)
    r = compare(a, b, receipt=encoded(receipt))
    assert r["review_b"]["experimental_or_nonhuman_declared"]
    assert r["external_human_confirmations"] == receipt["confirmations"]
    assert r["external_human_confirmations"][0]["human_review_confirmed"] is True
    assert not r["review_b"]["human_identity_verified"]
    assert not r["independent_review_verified"] and not r["final_reference_created"]


@pytest.mark.parametrize("mutation", ["wrong_digest", "duplicate_role", "extra_field", "wrong_role",
    "human_int", "human_false", "blind_int", "schema_bool", "source_path", "unknown_field",
    "empty", "trailing", "duplicate_key"])
def test_reject_unbound_malformed_or_ambiguous_attribution(mutation):
    a, b = review(), review(ai=True)
    receipt = confirmation(a, b)
    entry = receipt["confirmations"][0]
    if mutation == "wrong_digest": entry["review_sha256"] = "0" * 64
    elif mutation == "duplicate_role": receipt["confirmations"].append(dict(entry))
    elif mutation == "extra_field": entry["override_final"] = True
    elif mutation == "wrong_role": entry["review"] = []
    elif mutation == "human_int": entry["human_review_confirmed"] = 1
    elif mutation == "human_false": entry["human_review_confirmed"] = False
    elif mutation == "blind_int": entry["blind_review_confirmed"] = 0
    elif mutation == "schema_bool": receipt["schema_version"] = True
    elif mutation == "source_path": entry["source_id"] = "../../private"
    elif mutation == "unknown_field": receipt["automatic_seal"] = True
    elif mutation == "empty": receipt["confirmations"] = []
    data = encoded(receipt)
    if mutation == "trailing": data += b"\n"
    elif mutation == "duplicate_key": data = data.replace(b'"schema_version": 1', b'"schema_version":1,"schema_version":1')
    with pytest.raises(ValueError):
        compare(a, b, receipt=data)


def test_optional_receipt_never_inferred_from_matching_boxes():
    r = compare(review(), review())
    assert r["external_human_confirmations"] == []
    assert not r["independent_review_verified"]
