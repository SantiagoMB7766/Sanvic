import csv
import hashlib
import io
import json

import pytest

from sanvic.open_images_candidates import REQUIRED, select_candidates
from sanvic.open_images_metadata import FIELDS, build_review_queue


def ident(i):
    return f"{i:016x}"


def candidates():
    rows = [
        f"{ident(i)},xclick,{label},1,0.1,0.9,0.2,0.8,0,0,0,0,0"
        for i, label in ((1, "/m/a"), (1, "/m/b"), (2, "/m/a"), (3, "/m/b"))
    ]
    data = io.BytesIO(("\n".join([",".join(REQUIRED), *rows]) + "\n").encode())
    return json.dumps(select_candidates(data, ["/m/a", "/m/b"])).encode()


def metadata_row(i, **changes):
    values = dict(zip(FIELDS, [
        ident(i), "train", "https://example.invalid/image.jpg",
        "https://example.invalid/source", "https://creativecommons.org/licenses/by/2.0/",
        "https://example.invalid/author", "Example author", "Example title",
        "123", "unverified-md5", "", "0",
    ]))
    values.update(changes)
    return [values[field] for field in FIELDS]


def csv_bytes(*rows):
    data = io.StringIO(newline="")
    writer = csv.writer(data)
    writer.writerow(FIELDS)
    writer.writerows(rows)
    return data.getvalue().encode()


def run(data, *, raw=None, **kwargs):
    return build_review_queue(
        io.BytesIO(candidates() if raw is None else raw),
        io.BytesIO(data), subset="train", **kwargs,
    )


def test_deduplicates_candidates_and_preserves_multiline_and_hashes():
    data = csv_bytes(
        metadata_row(2, Title='Title, "quoted"\nsecond line'),
        metadata_row(99), metadata_row(1),
    )
    raw = candidates()
    report = run(data, raw=raw)
    assert report["rows_scanned"] == 3
    assert report["unique_candidates"] == 3
    assert report["metadata_found"] == report["manual_review_required"] == 2
    assert report["metadata_missing"] == 1
    a, b, c = report["entries"]
    assert a["label_mids"] == ["/m/a", "/m/b"]
    assert b["metadata"]["Title"] == 'Title, "quoted"\nsecond line'
    assert c["metadata"] is None and c["status"] == "metadata_missing"
    assert report["candidate_sha256"] == hashlib.sha256(raw).hexdigest()
    assert report["metadata_sha256"] == hashlib.sha256(data).hexdigest()
    assert report["rights_verified"] is report["references_complete"] is False
    assert report["group_independence_verified"] is report["representativeness_verified"] is False


@pytest.mark.parametrize("changes, reason", [
    ({"License": "https://creativecommons.org/licenses/by-nc/2.0/"}, "license_not_declared_cc_by_2_0"),
    ({"Subset": "test"}, "subset_mismatch"),
    ({"Author": "  "}, "missing_author"),
    ({"OriginalURL": "file:///local"}, "invalid_OriginalURL"),
    ({"OriginalLandingURL": "https://user:pass@example.invalid/"}, "invalid_OriginalLandingURL"),
    ({"OriginalURL": "https://example.invalid/\nimage"}, "invalid_OriginalURL"),
])
def test_unresolved_metadata_not_promoted(changes, reason):
    report = run(csv_bytes(metadata_row(1, **changes)))
    entry = report["entries"][0]
    assert entry["status"] == "needs_metadata_resolution"
    assert reason in entry["reasons"]
    assert report["manual_review_required"] == 0


def test_rejects_duplicate_selected_even_after_other_rows():
    with pytest.raises(ValueError, match="Duplicate selected"):
        run(csv_bytes(metadata_row(1), metadata_row(99), metadata_row(1)))


def test_does_not_stop_after_all_candidates_found():
    with pytest.raises(ValueError):
        run(csv_bytes(*(metadata_row(i) for i in (1, 2, 3))) + b"bad,row\n")


def test_rejects_record_budget_across_physical_lines():
    with pytest.raises(ValueError, match="record budget"):
        run(csv_bytes(metadata_row(1, Title=("a" * 1000 + "\n") * 70)))


def test_rejects_row_and_selected_byte_budgets(monkeypatch):
    with pytest.raises(ValueError, match="row budget"):
        run(csv_bytes(metadata_row(1), metadata_row(99)), max_rows=1)
    monkeypatch.setattr("sanvic.open_images_metadata.MAX_SELECTED_BYTES", 1)
    with pytest.raises(ValueError, match="Selected metadata"):
        run(csv_bytes(metadata_row(1)))


def test_rejects_claims_and_duplicate_json_keys():
    raw = json.loads(candidates())
    raw["rights_verified"] = True
    with pytest.raises(ValueError, match="unverified"):
        run(csv_bytes(), raw=json.dumps(raw).encode())
    with pytest.raises(ValueError, match="Duplicate candidate JSON"):
        run(csv_bytes(), raw=b'{"schema_version":1,"schema_version":1}')


def test_bad_csv_header_and_unclosed_quote():
    with pytest.raises(ValueError, match="header"):
        run(b"ImageID,License\n")
    with pytest.raises(csv.Error):
        run(csv_bytes() + b'"unterminated\n')


def test_empty_selection_still_validates_metadata():
    raw = json.loads(candidates())
    for item in raw["classes"]:
        item["image_ids"] = []
    report = run(csv_bytes(metadata_row(99)), raw=json.dumps(raw).encode())
    assert report["rows_scanned"] == 1 and report["entries"] == []


@pytest.mark.parametrize("field", ["OriginalURL", "OriginalLandingURL"])
@pytest.mark.parametrize("port", ["abc", "65536", "-1", "+443", "４４３"])
def test_invalid_url_port_requires_resolution(field, port):
    report = run(csv_bytes(metadata_row(1, **{field: f"https://example.invalid:{port}/image"})))
    entry = report["entries"][0]
    assert entry["status"] == "needs_metadata_resolution"
    assert f"invalid_{field}" in entry["reasons"]
    assert report["manual_review_required"] == 0


@pytest.mark.parametrize("field", ["OriginalURL", "OriginalLandingURL"])
@pytest.mark.parametrize("authority", ["example.invalid:443", "[2001:db8::1]:443"])
def test_valid_explicit_url_port_remains_unverified(field, authority):
    report = run(csv_bytes(metadata_row(1, **{field: f"https://{authority}/image"})))
    entry = report["entries"][0]
    assert entry["status"] == "manual_review_required"
    assert entry["reasons"] == []
    assert report["rights_verified"] is False
