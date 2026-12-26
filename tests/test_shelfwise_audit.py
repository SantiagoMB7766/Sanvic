from dataclasses import replace
from decimal import localcontext
import hashlib
import io
import json
import random
import zipfile
import zlib

import pytest

from tools import shelfwise_audit as audit
from tools import shelfwise_bzip2 as sw
from tools.shelfwise_range import RangeReader


def _doc():
    return {
        "info": {"title": 'woda "🧊" \n żółta'},
        "images": [
            {"id": 8, "width": 30, "height": 20, "license": 0, "file_name": "10.jpeg"},
            {"id": 0, "width": 21, "height": 6, "license": 0, "file_name": "7.jpeg"},
        ],
        "licenses": [{"id": 0, "name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}],
        "categories": [
            {"id": 9, "name": "Unreadable", "supercategory": "N/A"},
            {"id": 3, "name": "unknown_product", "supercategory": "N/A"},
            {"id": 0, "name": "SKU 51", "supercategory": "beverages"},
        ],
        "annotations": [
            {"id": 2_999_999, "image_id": 8, "category_id": 9, "bbox": [0, 0, 30, 20],
             "segmentation": [[0, 0, 30, 0, 30, 20]]},
            {"id": 16, "image_id": 8, "category_id": 3, "bbox": [-1, 0, 10, 10],
             "segmentation": [[1, 0, 10, 0, 9, 21], [0, 0, 1]]},
            {"id": 7, "image_id": 8, "category_id": 3, "bbox": [0, 0, 1, 0],
             "segmentation": []},
        ],
    }


def _data(doc):
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()


def _index(raw):
    archive = sw.Archive("b" * 40, 10**8, '"test"')
    offset = 0
    result = {}
    for k, data in [("7.jpeg", b"a"), ("annotations.json", raw), ("10.jpeg", b"x")]:
        result[k] = sw.Member(archive, k, offset, 1, len(data), zlib.crc32(data), 0)
        offset += result[k].transfer_bytes
    return result


def _run(raw):
    return audit.audit_skus(io.BytesIO(raw), _index(raw), hashlib.sha256(raw).hexdigest(),
                            current=lambda item: item.name == "annotations.json")


def test_approved_member_to_summary_no_second_transfer(monkeypatch, tmp_path):
    raw = _data(_doc())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_BZIP2) as z:
        z.writestr("10.jpeg", b"do not read")
        z.writestr("annotations.json", raw)
        z.writestr("7.jpeg", b"metadata only")
    data = buf.getvalue()
    requests = []

    def fetch(start, end):
        requests.append((start, end))
        return data[start:end + 1]

    def reader(revision, size, etag, **kw):
        return RangeReader(size, fetch, **kw)

    monkeypatch.setattr(sw, "shelfwise_reader", reader)
    members = sw.inventory(sw.Archive("a" * 40, len(data), '"test"'))
    item = members["annotations.json"]
    before = members.copy()
    with sw.open_member(item, current=item.__eq__, scratch=tmp_path) as (stream, sha):
        requests.clear()
        observed = audit.audit_skus(stream, members, sha, current=lambda approved: approved is item)
        assert stream.tell() == len(raw) and not stream.closed
        assert observed == audit.SkuReport(hashlib.sha256(raw).hexdigest(), 2, 1, 1, 3, 1, 3, 2, 1, 2, 2, 1)
    assert stream.closed and not requests and members == before


def test_byte_splits_including_utf8_and_escaped_strings(monkeypatch):
    raw = _data(_doc())
    expected = _run(raw)
    for i in [1, 2, 3, 8, 41, 128, 383, 512, len(raw) - 1, len(raw)]:
        monkeypatch.setattr(audit, "_BLOCK", i)
        assert _run(raw) == expected


def test_split_numeric_prefix_does_not_change_decimal_validation(monkeypatch):
    prefix = b"1000000000000000000000000"
    raw = _data(_doc()).replace(b"30,20]", prefix + b"e-24,20]", 1)
    expected = _run(raw)
    assert expected.invalid_boxes == 2
    boundary = raw.index(prefix) + len(prefix)
    for stop in range(boundary, boundary + 5):
        monkeypatch.setattr(audit, "_BLOCK", stop)
        assert _run(raw) == expected


def test_largest_row_split_bound_and_whitespace():
    doc = _doc()
    doc["info"] = {"x": "a" * (65536 - 8)}
    assert len(_data(doc["info"])) == 65536
    assert _run(b"\t" * 65525 + _data(doc) + b" \n" * 66000).images == 2
    doc["info"]["x"] += "a"
    with pytest.raises(ValueError):
        _run(_data(doc))


def test_info_nesting_boundary_and_unicode():
    d = _doc()
    value = "detail"
    for _ in range(7):
        value = [value]
    d["info"] = {"x": value}
    assert _run(_data(d)).images == 2
    with pytest.raises(ValueError):
        _run(_data(d).replace(b"detail", b"\\ud801"))
    d["info"]["x"] = [value]
    with pytest.raises(ValueError):
        _run(_data(d))


@pytest.mark.parametrize("change", [
    lambda d: d["annotations"].reverse(),
    lambda d: d.pop("info"),
    lambda d: d.update(licenses=d.pop("licenses")),
    lambda d: d["categories"].reverse(),
    lambda d: d["images"].reverse(),
])
def test_order_independent_except_foreign_key_dependencies(change):
    d = _doc()
    change(d)
    assert _run(_data(d)).images_with_alerts == 1


@pytest.mark.parametrize(("table", "key", "value"), [
    ("images", "license", 1), ("images", "license", False), ("images", "id", 0),
    ("images", "file_name", "7.jpeg"), ("images", "file_name", "../10.jpeg"),
    ("images", "file_name", "annotations.json"), ("images", "height", 65536),
    ("images", "width", 0), ("images", "width", True), ("images", "width", 1.0),
    ("images", "other", 0), ("licenses", "name", "CC BY-NC"), ("licenses", "id", False),
    ("licenses", "url", "http://example.org"), ("licenses", "other", 0),
    ("categories", "id", 3), ("categories", "supercategory", "food"),
    ("categories", "supercategory", []), ("categories", "name", "unlisted"),
    ("categories", "name", "unknown_product"), ("categories", "name", " "),
    ("categories", "name", "z" * 4097), ("categories", "name", None),
    ("annotations", "id", 3_000_000), ("annotations", "id", 16),
    ("annotations", "id", -1), ("annotations", "id", 1.0),
    ("annotations", "image_id", 9), ("annotations", "image_id", False),
    ("annotations", "category_id", True), ("annotations", "category_id", 8),
    ("annotations", "bbox", {}), ("annotations", "bbox", [0, 0, 2]),
    ("annotations", "bbox", [1, 2, None, 4]), ("annotations", "bbox", [0, 0, True, 1]),
    ("annotations", "segmentation", {}), ("annotations", "segmentation", [None]),
])
def test_schema_and_linkage_errors_fail(table, key, value):
    d = _doc()
    d[table][0][key] = value
    with pytest.raises(ValueError):
        _run(_data(d))


@pytest.mark.parametrize("mutate", [
    lambda b: b + b"{}",
    lambda b: b[:-1],
    lambda b: b[:-1] + b',"images":[]}',
    lambda b: b[:-1] + b',"parts":[]}',
    lambda b: b[:-1] + b",}",
    lambda b: b.replace(b"]}", b",]}", 1),
    lambda b: b.replace(b'"width":30', b'"width":10,"wi\\u0064th":30'),
    lambda b: b.replace(b'"title":', b'"title":null,"title":'),
    lambda b: b.replace(b'"info":{', b'"info":[{'),
    lambda b: b.replace(b'"images":[', b'"images":[null,'),
    lambda b: b.replace(b'"images":[', b'"images":[' + b"[" * 6000),
    lambda b: b.replace(b"SKU 51", b"\\ud800"),
    lambda b: b.replace(b"SKU 51", b"\xff"),
    lambda b: b.replace(b'"title":', b'"nested":' + b"[" * 4000 + b"0" + b"]" * 4000 + b',"title":'),
    lambda b: b[:-2] + b"{}]}",
])
def test_malformed_stream(mutate):
    with pytest.raises(ValueError):
        _run(mutate(_data(_doc())))


@pytest.mark.parametrize("token", [b"NaN", b"Infinity", b"-Infinity", b"1e500",
                                   b"1e-500", b"1" * 25, b"0." + b"1" * 33])
def test_unbounded_numbers(token):
    with pytest.raises(ValueError):
        _run(_data(_doc()).replace(b"30,20]", token + b",20]"))


def test_empty_table_is_explicit_and_never_a_negative():
    d = _doc()
    d["annotations"] = []
    assert _run(_data(d)).images_without_rows == 2
    for name in ("licenses", "images", "categories", "annotations"):
        with pytest.raises(ValueError):
            _run(_data({k: v for k, v in d.items() if k != name}))
    with pytest.raises(ValueError):
        _run(_data(dict(reversed(list(d.items())))))
    for name in ("licenses", "images", "categories"):
        with pytest.raises(ValueError):
            _run(_data({**d, name: []}))


def test_unmatched_archive_member_and_second_license():
    d = _doc()
    d["images"].pop()
    with pytest.raises(ValueError):
        _run(_data(d))
    d = _doc()
    d["licenses"] *= 2
    with pytest.raises(ValueError):
        _run(_data(d))


def test_decimal_geometry_is_exact_at_image_boundary():
    d = _doc()
    row = d["annotations"][0]
    row["image_id"] = 0
    row["segmentation"] = [[0, 0, 1, 2, 2, 6], [0, 0, 2, 6, 2, 5]]
    row["bbox"] = [20, 1, 1, 5]
    data = _data(d)
    with localcontext() as context:
        context.prec = 2
        assert _run(data).images_with_alerts == 1
        above = data.replace(b"20,1,1,5", b"20,1,1.00000000000000000001,5")
        assert _run(above).invalid_boxes == 3
        assert _run(above).images_with_alerts == 2
        assert _run(data.replace(b"2,6,2,5", b"2,6.1,2,5")).invalid_segmentations == 2


@pytest.mark.parametrize("stage", range(6))
def test_revocation_including_last_check(stage):
    raw = _data(_doc())
    stream = io.BytesIO(raw)
    history = []

    def current(item):
        history.append(stream.tell())
        return len(history) <= stage

    with pytest.raises(PermissionError):
        audit.audit_skus(stream, _index(raw), hashlib.sha256(raw).hexdigest(), current=current)
    assert len(history) == stage + 1
    if stage < 2:
        assert stream.tell() == 0


def test_read_budget_and_withdrawal_between_blocks():
    data = b" " * 200000 + _data(_doc())
    stream = io.BytesIO(data)
    with pytest.raises(PermissionError):
        audit.audit_skus(stream, _index(data), hashlib.sha256(data).hexdigest(),
                         current=lambda _: True if stream.tell() == 0 else 1)
    assert stream.tell() == 65536


def test_content_commitments_and_eof():
    raw = _data(_doc())
    index = _index(raw)
    sha = hashlib.sha256(raw).hexdigest()
    for payload, expected in ((raw, "0" * 64), (raw, sha.upper()), (raw[:-1], sha),
                              (raw + b" ", sha), (raw.replace(b"SKU", b"Sku"), sha)):
        with pytest.raises(ValueError):
            audit.audit_skus(io.BytesIO(payload), index, expected, current=lambda _: True)
    item = index["annotations.json"]
    index[item.name] = replace(item, crc32=item.crc32 ^ 1)
    with pytest.raises(ValueError):
        audit.audit_skus(io.BytesIO(raw), index, sha, current=lambda _: True)


def test_inventory_checked_before_stream_access():
    raw = _data(_doc())
    index = _index(raw)
    sha = hashlib.sha256(raw).hexdigest()
    jpeg = index["10.jpeg"]
    other = replace(jpeg, archive=replace(jpeg.archive, etag='"other"'))
    for entries in [None, {}, dict(reversed(list(index.items()))), {"a": jpeg, "b": jpeg},
                    {**index, jpeg.name: other}, {**index, "x.jpeg": jpeg},
                    {**index, jpeg.name: replace(jpeg, offset=jpeg.offset - 1)}]:
        stream = io.BytesIO(raw)
        with pytest.raises(ValueError):
            audit.audit_skus(stream, entries, sha, current=lambda _: True)
        assert not stream.tell()


def test_randomized_document_against_materialized_counts():
    rng = random.Random(2612)
    d = _doc()
    rows = []
    for i in range(6000):
        key = rng.choice((0, 8))
        w, h = ((21, 6) if key == 0 else (30, 20))
        x, y = rng.randrange(w), rng.randrange(h)
        rows.append({"id": i, "category_id": rng.choice((9, 3, 0)), "image_id": key,
                     "bbox": [x, y, w - x + rng.randrange(2), h - y],
                     "segmentation": rng.choice(([], [[0, 0, w, 0, w, h]], [[0, 1]]))})
    d["annotations"] = rows
    payload = _data(d)
    report = _run(payload)
    full = json.loads(payload)
    widths = {r["id"]: r["width"] for r in full["images"]}
    assert report.invalid_boxes == sum(
        r["bbox"][0] + r["bbox"][2] > widths[r["image_id"]] for r in full["annotations"]
    )
    assert report.invalid_segmentations == sum(r["segmentation"] == [[0, 1]] for r in rows)
    assert report.nonempty_segmentations == sum(bool(r["segmentation"]) for r in rows)
    assert report.unknown_product == sum(r["category_id"] == 3 for r in rows)
    assert report.unreadable == sum(r["category_id"] == 9 for r in rows)
    assert report.images_with_alerts == 2 and report.annotations == len(rows)
