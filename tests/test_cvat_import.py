import hashlib
import io
import json
import sys

import pytest

from sanvic.corpus_audit import audit_corpus
from sanvic.cvat_import import MAX_XML_BYTES, convert_images, main
from sanvic.object_dataset import FrameReader


def task(images, size=2):
    return (
        '<annotations><version>1.1</version><meta><task>'
        f'<size>{size}</size><mode>annotation</mode><flipped>False</flipped>'
        '<owner><email>private@example.invalid</email></owner>'
        '</task></meta>' + images + '</annotations>'
    ).encode()


BOX = '<box label="person" xtl="10" ytl="20" xbr="90" ybr="80" occluded="1"/>'
IMAGES = (
    '<image id="0" name="frame_000000000001.png" width="100" height="100">'
    + BOX + '</image>'
    '<image id="1" name="frame_000000000003.png" width="100" height="100"/>'
)


def convert(raw, **kwargs):
    output = io.StringIO()
    options = dict(session_id="test01", frame_count=5,
                   class_map={"person": 0}, reviewed=True)
    options.update(kwargs)
    report = convert_images(io.BytesIO(raw), output, **options)
    return output.getvalue().encode(), report


def test_import_preserves_gaps_and_explicit_empty_review():
    data, report = convert(task(IMAGES))
    rows = list(FrameReader(io.BytesIO(data), "reference"))
    assert [row.frame_index for row in rows] == [1, 3]
    assert len(rows[0].reference) == 1
    assert rows[0].reference[0].box.x1 == 0.1
    assert rows[0].reference[0].class_id == 0
    assert rows[1].reference == ()
    assert report["missing_annotation_frames"] == 3
    assert not report["rights_verified"]
    assert not report["media_alignment_verified"]
    assert not report["independent_review_verified"]
    assert b"private@example.invalid" not in data
    assert b"frame_000" not in data


def test_audit_does_not_count_partial_session_as_negative():
    data, _ = convert(task(IMAGES.replace(BOX, "")))
    manifest = [
        {"kind": "corpus_manifest", "schema_version": 1},
        {"kind": "session", "session_id": "test01", "group_id": "g1",
         "partition": "test", "frame_count": 5, "video_sha256": "a" * 64},
        {"kind": "end", "sessions": 1},
    ]
    raw = "\n".join(json.dumps(row) for row in manifest).encode()
    report = audit_corpus(io.BytesIO(raw), io.BytesIO(data))["partitions"]["test"]
    assert report["missing_annotation_frames"] == 3
    assert report["negative_sessions"] == 0
    assert report["partially_annotated_sessions"] == 1


@pytest.mark.parametrize("old,new", [
    ("1.1", "1.2"),
    ("annotation", "interpolation"),
    ("False", "True"),
    ("<size>2", "<size>3"),
    ('id="1"', 'id="0"'),
    ("000000000003", "000000000001"),
    ("000000000003", "000000000005"),
    ("frame_000000000001.png", "../frame_000000000001.png"),
    ('width="100"', 'width="0"'),
    ('label="person"', 'label="unknown"'),
    ('xbr="90"', 'xbr="nan"'),
    ('xbr="90"', 'xbr="101"'),
    ('xbr="90"', 'xbr="10"'),
    ('xtl="10"', 'xtl="-1"'),
    ('xtl="10"', 'xtl="-5e-324"'),
    ('ytl="20"', 'ytl="-5e-324"'),
    ('occluded="1"', 'occluded="2"'),
    ('occluded="1"', 'occluded="1" rotation="15"'),
    ('occluded="1"', 'occluded="1" track_id="3"'),
    ('<box ', '<polygon '),
    ('occluded="1"/>', 'occluded="1"><attribute name="x">y</attribute></box>'),
])
def test_reject_unsupported_or_corrupt_input(old, new):
    raw = task(IMAGES).decode().replace(old, new).encode()
    with pytest.raises(ValueError):
        convert(raw)


@pytest.mark.parametrize("raw", [
    b"<!DOCTYPE annotations [<!ENTITY x 'test'>]><annotations/>",
    b"<annotations>\0</annotations>",
    b"<annotations>",
    b"\xff",
    b" " * (MAX_XML_BYTES + 1),
])
def test_reject_invalid_xml(raw):
    with pytest.raises(ValueError):
        convert(raw)


@pytest.mark.parametrize("options", [
    {"reviewed": False}, {"frame_count": True}, {"frame_count": 0},
    {"class_map": {"person": True}}, {"class_map": {"person": 80}},
    {"class_map": {}}, {"session_id": "../bad"},
])
def test_invalid_options(options):
    with pytest.raises(ValueError):
        convert(task(IMAGES), **options)


def test_cli_exclusive_publication_and_cleanup(tmp_path, monkeypatch):
    xml, out = tmp_path / "input.xml", tmp_path / "ref.jsonl"
    xml.write_bytes(task(IMAGES))
    monkeypatch.setattr(sys, "argv", [
        "cvat_import", "--xml", str(xml), "--output", str(out),
        "--session-id", "test01", "--frame-count", "5",
        "--label", "person=0", "--reviewed",
    ])
    main()
    original = out.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert out.read_bytes() == original
    out.unlink()
    xml.write_bytes(task(IMAGES.replace('id="1"', 'id="0"')))
    with pytest.raises(SystemExit):
        main()
    assert not out.exists()
    assert not list(tmp_path.glob(".sanvic-*.tmp"))


@pytest.mark.parametrize("old,new", [
    ("<mode>annotation</mode>", "<mode>annotation</mode><mode>interpolation</mode>"),
    ("<flipped>False</flipped>", "<flipped>False</flipped><flipped>True</flipped>"),
    ("<size>2</size>", "<size>2</size><size>3</size>"),
    ("<size>2</size>", "<size>2<extra/></size>"),
    ("<version>1.1</version>", "<version>1.1<extra/></version>"),
    ("<mode>annotation</mode>", '<mode bogus="1">annotation</mode>'),
    ("<annotations>", "<annotations>unreviewed"),
    ('id="0"', 'id="0" unknown="1"'),
    (BOX, BOX.replace("/>", ">unreviewed</box>")),
    (BOX, BOX + "unreviewed"),
])
def test_reject_ambiguous_metadata_and_unreviewed_content(old, new):
    with pytest.raises(ValueError):
        convert(task(IMAGES).decode().replace(old, new).encode())


class ShortRead(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(17, size) if size >= 0 else 17)


def test_short_reads_validate_entire_stream():
    raw = task(IMAGES)
    expected_data, expected_report = convert(raw)
    output = io.StringIO()
    options = dict(session_id="test01", frame_count=5,
                   class_map={"person": 0}, reviewed=True)
    assert convert_images(ShortRead(raw), output, **options) == expected_report
    assert output.getvalue().encode() == expected_data
    with pytest.raises(ValueError):
        convert_images(ShortRead(raw + b"<extra/>"), io.StringIO(), **options)


def test_short_reads_enforce_total_budget(monkeypatch):
    raw = task(IMAGES)
    monkeypatch.setattr("sanvic.cvat_import.MAX_XML_BYTES", len(raw) - 1)
    with pytest.raises(ValueError):
        convert_images(ShortRead(raw), io.StringIO(), session_id="test01",
                       frame_count=5, class_map={"person": 0}, reviewed=True)



@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"])
def test_buffer_preserves_exact_source_hash_and_short_reads(bom):
    raw = bom + task(IMAGES)
    data, report = convert(raw)
    assert report["source_sha256"] == hashlib.sha256(raw).hexdigest()
    output = io.StringIO()
    assert convert_images(ShortRead(raw), output, session_id="test01",
                          frame_count=5, class_map={"person": 0}, reviewed=True) == report
    assert output.getvalue().encode() == data


@pytest.mark.parametrize("suffix", [b"", b" "])
def test_exact_xml_byte_budget_not_changed(monkeypatch, suffix):
    raw = task(IMAGES)
    monkeypatch.setattr("sanvic.cvat_import.MAX_XML_BYTES", len(raw))
    if suffix:
        with pytest.raises(ValueError):
            convert(raw + suffix)
    else:
        _, report = convert(raw)
        assert report["source_sha256"] == hashlib.sha256(raw).hexdigest()


def test_expected_dimensions_applies_to_explicit_empty_review():
    sizes = ((100, 100),) * 5
    normal, normal_report = convert(task(IMAGES))
    checked, checked_report = convert(task(IMAGES), expected_sizes=sizes)
    assert checked == normal and checked_report == normal_report
    wrong = sizes[:3] + ((101, 100),) + sizes[4:]
    with pytest.raises(ValueError, match="dimensions disagree"):
        convert(task(IMAGES), expected_sizes=wrong)


@pytest.mark.parametrize("padding,bom", [
    (" " * 65536, b""),
    ("á漢" * 32768, b""),
    ("á漢" * 32768, b"\xef\xbb\xbf"),
])
def test_parse_releases_input_without_changing_reviewed_rows(padding, bom):
    original = task(IMAGES)
    # Put padding inside metadata that is intentionally not exported.
    raw = bom + original.replace(b"</owner>", padding.encode("utf-8") + b"</owner>")
    data, report = convert(raw)
    expected_data, expected_report = convert(original)
    assert list(FrameReader(io.BytesIO(data), "reference")) == list(
        FrameReader(io.BytesIO(expected_data), "reference")
    )
    assert report == expected_report | {"source_sha256": hashlib.sha256(raw).hexdigest()}
    assert json.loads(data.splitlines()[0])["metadata"]["source_sha256"] == report["source_sha256"]


@pytest.mark.parametrize("raw", [b"<annotations>", b"\xef\xbb\xbf\xff"])
def test_parse_errors_precede_publication(raw):
    output = io.StringIO()
    with pytest.raises(ValueError, match="Invalid CVAT XML"):
        convert_images(io.BytesIO(raw), output, session_id="test01", frame_count=5,
                       class_map={"person": 0}, reviewed=True)
    assert output.getvalue() == ""
