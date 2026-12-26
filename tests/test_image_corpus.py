import hashlib
import io
import json
import os
import struct
import sys
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from sanvic.corpus_audit import audit_corpus
from sanvic.corpus_media import verify_media
from sanvic.cvat_collection import convert_collection, main as import_main
from sanvic.object_dataset import FrameReader
from sanvic import prepare_image_corpus as preparation
from sanvic.prepare_image_corpus import _payload, prepare_images, main


def jsonl(*rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


@pytest.fixture
def corpus(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    sessions, entries = [], []
    for i, color in enumerate([20, 180]):
        image = np.full((20, 30, 3), color, dtype=np.uint8)
        ok, data = cv2.imencode(".png", image)
        assert ok
        path = source / f"image-{i}.png"
        path.write_bytes(data.tobytes())
        sid = f"image-{i}"
        sessions.append({"kind": "session", "session_id": sid, "group_id": "same-origin",
                         "partition": "train", "frame_count": 1,
                         "video_sha256": hashlib.sha256(data).hexdigest()})
        entries.append({"kind": "media", "session_id": sid, "relative_path": path.name})
    return source, tmp_path / "prepared", sessions, entries


def inventory(sessions):
    return jsonl({"kind": "corpus_manifest", "schema_version": 1}, *sessions,
                 {"kind": "end", "sessions": len(sessions)})


def run(corpus, **options):
    source, output, sessions, entries = corpus
    index = jsonl({"kind": "media_index", "schema_version": 1}, *entries,
                  {"kind": "end", "sessions": len(entries)})
    return prepare_images(io.BytesIO(inventory(sessions)), io.BytesIO(index),
                          source, output, **options)


def test_preparation_preserves_sources_groups_and_missing_annotations(corpus):
    source, output, sessions, _ = corpus
    originals = [p.read_bytes() for p in sorted(source.iterdir())]
    report = run(corpus, max_side=16)
    assert report["images"] == 2
    assert report["temporal_sequence"] is False
    assert report["rights_verified"] is False
    assert originals == [p.read_bytes() for p in sorted(source.iterdir())]
    for path in sorted((output / "images").iterdir()):
        assert cv2.imread(str(path)).shape == (11, 16, 3)
    with ((output / "manifest.jsonl").open("rb") as manifest,
          (output / "media-index.jsonl").open("rb") as index):
        assert verify_media(manifest, index, output)["sessions_verified"] == 2
    with ((output / "manifest.jsonl").open("rb") as manifest,
          (output / "unreviewed-reference.jsonl").open("rb") as reference):
        train = audit_corpus(manifest, reference)["partitions"]["train"]
    assert train["groups"] == 1
    assert train["missing_annotation_frames"] == 2
    assert train["negative_sessions"] == 0
    assert report["png_bytes"] == sum(p.stat().st_size for p in (output / "images").iterdir())


@pytest.mark.parametrize("options", [
    {"max_images": 1}, {"max_file_bytes": 1}, {"max_total_bytes": 100},
    {"max_output_bytes": 1}, {"max_pixels": 1}, {"max_side": 0},
    {"max_images": True}, {"max_images": 1001}, {"max_side": 8193},
])
def test_budgets_leave_no_partial_dataset(corpus, options):
    with pytest.raises(ValueError):
        run(corpus, **options)
    assert not corpus[1].exists()


def test_maximum_valid_read_budget_does_not_overflow(corpus):
    report = run(corpus, max_file_bytes=2**63 - 1, max_total_bytes=2**63 - 1)
    assert report["images"] == 2
    assert report["source_bytes"] == sum(p.stat().st_size for p in corpus[0].iterdir())


@pytest.mark.parametrize("value", [1, 0, None, "false", np.bool_(True)])
def test_native_mode_requires_a_boolean(corpus, value):
    with pytest.raises(ValueError, match="native PNG mode"):
        run(corpus, native_png=value)
    assert not corpus[1].exists()


def test_native_preserves_odd_color_grid_and_original_provenance(corpus, monkeypatch):
    source, output, sessions, entries = corpus
    expected = []
    for i, shape in enumerate(((129, 27, 3), (37, 97, 3))):
        image = np.random.default_rng(i).integers(0, 256, shape, dtype=np.uint8)
        path = source / entries[i]["relative_path"]
        ok, data = cv2.imencode(".png" if i == 0 else ".jpg", image)
        assert ok
        path.write_bytes(data.tobytes())
        sessions[i]["video_sha256"] = hashlib.sha256(data).hexdigest()
        expected.append(cv2.imdecode(data, cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION))

    monkeypatch.setattr(cv2, "resize", lambda *_a, **_kw: pytest.fail("unexpected resize"))
    report = run(corpus, max_side=129, native_png=True)
    assert report["native_bgr_verified"] is True and report["png_compression"] == 3
    assert not report["annotations_reviewed"] and not report["rights_verified"]
    assert json.loads((output / "preparation.json").read_bytes()) == report
    rows = (output / "provenance.jsonl").read_bytes().splitlines()[1:-1]
    for i, (frame, raw) in enumerate(zip(expected, rows, strict=True)):
        row = json.loads(raw)
        payload = (output / f"images/frame_{i:012d}.png").read_bytes()
        assert row["source_size"] == row["png_size"] == [frame.shape[1], frame.shape[0]]
        assert row["source_sha256"] == sessions[i]["video_sha256"]
        assert row["png_sha256"] == hashlib.sha256(payload).hexdigest()
        assert np.array_equal(cv2.imdecode(np.frombuffer(payload, np.uint8), -1), frame)


def test_default_preserves_legacy_bytes_and_report(corpus):
    source, output, _, entries = corpus
    report = run(corpus)
    assert "native_bgr_verified" not in report and "png_compression" not in report
    for i, entry in enumerate(entries):
        expected = (source / entry["relative_path"]).read_bytes()
        assert (output / f"images/frame_{i:012d}.png").read_bytes() == expected


def test_native_rejects_last_image_instead_of_resizing(corpus, monkeypatch):
    source, output, sessions, entries = corpus
    ok, raw = cv2.imencode(".png", np.zeros((1281, 1, 3), np.uint8))
    assert ok
    (source / entries[-1]["relative_path"]).write_bytes(raw.tobytes())
    sessions[-1]["video_sha256"] = hashlib.sha256(raw).hexdigest()
    monkeypatch.setattr(cv2, "resize", lambda *_a, **_kw: pytest.fail("unexpected resize"))
    with pytest.raises(ValueError, match="side limit"):
        run(corpus, native_png=True)
    assert not output.exists()


@pytest.mark.parametrize("fault", ["wrong-codec", "truncated", "size", "one-pixel", "grayscale"])
def test_native_fails_closed_on_round_trip_change(corpus, monkeypatch, fault):
    original = cv2.imencode

    def corrupt(extension, image, options):
        assert options == [cv2.IMWRITE_PNG_COMPRESSION, 3]
        if image[0, 0, 0] == 180:
            if fault == "wrong-codec":
                return original(".bmp", image)
            if fault == "truncated":
                return True, original(extension, image, options)[1][:20]
            if fault == "size":
                image = image[:-1]
            elif fault == "grayscale":
                image = image[:, :, 0]
            else:
                image = image.copy()
                image[-1, -1, 1] ^= 1
        return original(extension, image, options)

    monkeypatch.setattr(cv2, "imencode", corrupt)
    with pytest.raises((ValueError, cv2.error)):
        run(corpus, native_png=True)
    assert not corpus[1].exists()


@pytest.mark.parametrize("budget", ["PNG_FILE_BYTES", "PNG_TOTAL_BYTES", "PNG_PIXELS", "user"])
@pytest.mark.parametrize("short", [True, False])
def test_native_budget_edges_including_encoded_output(corpus, monkeypatch, budget, short):
    source, output, _, entries = corpus
    lengths = [
        cv2.imencode(".png", cv2.imread(str(source / e["relative_path"])),
                     [cv2.IMWRITE_PNG_COMPRESSION, 3])[1].nbytes for e in entries
    ]
    options = dict(native_png=True, max_output_bytes=2**40, max_pixels=2**40)
    if budget == "user":
        options["max_output_bytes"] = sum(lengths) - short
    else:
        limit = {"PNG_FILE_BYTES": max(lengths), "PNG_TOTAL_BYTES": sum(lengths),
                 "PNG_PIXELS": 600}[budget]
        monkeypatch.setattr(preparation, budget, limit - short)
    if short:
        with pytest.raises(ValueError, match="budget"):
            run(corpus, **options)
        assert not output.exists()
    else:
        assert run(corpus, **options)["png_bytes"] == sum(lengths)


def test_preparation_and_prediction_keep_the_same_limits():
    from sanvic import predict_image_corpus as predictor

    assert preparation.PNG_PIXELS == predictor._MAX_PIXELS == 20_000_000
    assert preparation.PNG_FILE_BYTES == predictor._MAX_FILE_BYTES == 16 * 1024**2
    assert preparation.PNG_TOTAL_BYTES == predictor._MAX_TOTAL_BYTES == 256 * 1024**2


def test_native_cli_reports_verification(corpus, monkeypatch, capsys):
    source, output, sessions, entries = corpus
    manifest, index = source / "manifest", source / "index"
    manifest.write_bytes(inventory(sessions))
    index.write_bytes(jsonl({"kind": "media_index", "schema_version": 1}, *entries,
                             {"kind": "end", "sessions": len(entries)}))
    monkeypatch.setattr(sys, "argv", ["prepare_image_corpus", "--manifest", str(manifest),
        "--media-index", str(index), "--source-root", str(source), "--output", str(output),
        "--native-png", "--max-side", "30"])
    monkeypatch.setattr(cv2, "setNumThreads", lambda _: None)
    main()
    report = json.loads(capsys.readouterr().out)
    assert report["native_bgr_verified"] is True and report["max_side"] == 30


@pytest.mark.parametrize("delta", [-1, 1])
def test_payload_rejects_growth_or_truncation_after_stat(tmp_path, monkeypatch, delta):
    data = b"1234"
    (tmp_path / "image").write_bytes(data)
    original = os.fstat

    def observed_size(fd):
        st = original(fd)
        return SimpleNamespace(st_mode=st.st_mode, st_size=st.st_size + delta)

    # Simulate the size observed at open being different from bytes read.
    # Even a correct hash of the current content must not hide that mismatch.
    with monkeypatch.context() as patch:
        patch.setattr(os, "fstat", observed_size)
        with pytest.raises(ValueError, match="size changed"):
            _payload(tmp_path.resolve(), "image", hashlib.sha256(data).hexdigest(), 16)


def test_hash_mismatch_fails_before_native_decoder(corpus, monkeypatch):
    (corpus[0] / "image-0.png").write_bytes(b"corrupt image")
    monkeypatch.setattr(cv2, "imdecode", lambda *a: pytest.fail("must verify before decoding"))
    with pytest.raises(ValueError, match="mismatch"):
        run(corpus)
    assert not corpus[1].exists()


def test_corrupt_verified_image_is_not_an_empty_negative(corpus):
    payload = b"not an image"
    (corpus[0] / "image-0.png").write_bytes(payload)
    corpus[2][0]["video_sha256"] = hashlib.sha256(payload).hexdigest()
    with pytest.raises(ValueError):
        run(corpus)
    assert not corpus[1].exists()


@pytest.mark.parametrize("change", ["duplicate", "leakage", "multiple_frames", "outside"])
def test_invalid_inventory_or_index_is_rejected(corpus, change):
    if change == "duplicate":
        corpus[2][1]["video_sha256"] = corpus[2][0]["video_sha256"]
    elif change == "leakage":
        corpus[2][1]["partition"] = "test"
    elif change == "multiple_frames":
        corpus[2][0]["frame_count"] = 2
    else:
        corpus[3][0]["relative_path"] = "../image.png"
    with pytest.raises(ValueError):
        run(corpus)
    assert not corpus[1].exists()


def test_distinct_source_bytes_cannot_hide_identical_prepared_images(corpus):
    data = (corpus[0] / "image-0.png").read_bytes() + b"extra metadata"
    (corpus[0] / "image-1.png").write_bytes(data)
    corpus[2][1]["video_sha256"] = hashlib.sha256(data).hexdigest()
    with pytest.raises(ValueError, match="duplicate PNG"):
        run(corpus)
    assert not corpus[1].exists()


def test_existing_destination_is_unchanged(corpus):
    corpus[1].mkdir()
    marker = corpus[1] / "keep"
    marker.write_text("keep")
    with pytest.raises(FileExistsError):
        run(corpus)
    assert marker.read_text() == "keep"


def test_exif_orientation_is_ignored_and_metadata_not_carried(corpus):
    image = np.zeros((20, 30, 3), dtype=np.uint8)
    image[:, :10] = (10, 100, 240)
    ok, jpeg = cv2.imencode(".jpg", image)
    assert ok
    exif = (b"Exif\0\0II" + struct.pack("<HIH", 42, 8, 1)
            + struct.pack("<HHIHHI", 274, 3, 1, 6, 0, 0))
    payload = jpeg[:2].tobytes() + b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + jpeg[2:].tobytes()
    (corpus[0] / "image-0.png").write_bytes(payload)
    corpus[2][0]["video_sha256"] = hashlib.sha256(payload).hexdigest()
    run(corpus)
    prepared = corpus[1] / "images/frame_000000000000.png"
    expected = cv2.imdecode(np.frombuffer(payload, np.uint8),
                            cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    np.testing.assert_array_equal(cv2.imread(str(prepared)), expected)
    assert expected.shape == (20, 30, 3)
    assert b"Exif" not in prepared.read_bytes()


def cvat(indices):
    images = "".join(
        f'<image id="{100-i}" name="frame_{i:012d}.png" width="30" height="20">'
        '<box label="apple" xtl="2" ytl="3" xbr="20" ybr="18" occluded="0"/>'
        '</image>' for i in indices
    )
    return ('<annotations><version>1.1</version><meta><task>'
            f'<size>{len(indices)}</size><mode>annotation</mode><flipped>False</flipped>'
            '</task></meta>' + images + '</annotations>').encode()


@pytest.mark.parametrize("indices", [(0, 1), (1,)])
def test_cvat_collection_maps_names_not_ids_and_preserves_omissions(corpus, indices):
    run(corpus)
    result = io.StringIO()
    with (corpus[1] / "manifest.jsonl").open("rb") as manifest:
        report = convert_collection(io.BytesIO(cvat(indices)), result, manifest,
                                    class_map={"apple": 47}, reviewed=True)
    rows = list(FrameReader(io.BytesIO(result.getvalue().encode()), "reference"))
    assert [r.session_id for r in rows] == [f"image-{i}" for i in indices]
    assert all(r.frame_index == 0 and r.reference[0].class_id == 47 for r in rows)
    assert report["missing_annotation_frames"] == 2 - len(indices)
    with (corpus[1] / "manifest.jsonl").open("rb") as manifest:
        train = audit_corpus(manifest, io.BytesIO(result.getvalue().encode()))["partitions"]["train"]
    assert train["missing_annotation_frames"] == 2 - len(indices)
    assert train["negative_sessions"] == 0


@pytest.mark.parametrize("reviewed,indices", [(False, (0, 1)), (True, (2,))])
def test_collection_refuses_unreviewed_or_unmapped_images(corpus, reviewed, indices):
    with pytest.raises(ValueError):
        convert_collection(io.BytesIO(cvat(indices)), io.StringIO(),
                           io.BytesIO(inventory(corpus[2])), class_map={"apple": 47},
                           reviewed=reviewed)


def test_collection_cli_uses_exclusive_publication(corpus, monkeypatch, capsys):
    manifest, xml, output = (corpus[0] / name for name in ("manifest", "task.xml", "reviewed.jsonl"))
    manifest.write_bytes(inventory(corpus[2]))
    xml.write_bytes(cvat((0, 1)))
    monkeypatch.setattr(sys, "argv", ["cvat_collection", "--manifest", str(manifest),
        "--xml", str(xml), "--output", str(output), "--label", "apple=47", "--reviewed"])
    import_main()
    original = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        import_main()
    assert exc.value.code == 1
    assert output.read_bytes() == original
    output.unlink()
    xml.write_bytes(cvat((0, 2)))
    with pytest.raises(SystemExit) as exc:
        import_main()
    assert exc.value.code == 1
    assert not output.exists()
    assert str(xml) not in capsys.readouterr().err


def test_preparation_cli_does_not_expose_private_paths(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["prepare_image_corpus", "--manifest", "/private/missing",
        "--media-index", "/private/index", "--source-root", "/private/source",
        "--output", "/private/output"])
    threads = cv2.getNumThreads()
    try:
        with pytest.raises(SystemExit) as exc:
            main()
    finally:
        cv2.setNumThreads(threads)
    assert exc.value.code == 1
    assert "/private" not in capsys.readouterr().err


@pytest.mark.parametrize("reported", [None, 3])
def test_preparation_cli_thread_budget_and_api_leave_caller_setting(corpus, monkeypatch, reported):
    source, output, sessions, entries = corpus
    manifest, index = source / "manifest.jsonl", source / "index.jsonl"
    manifest.write_bytes(inventory(sessions))
    index.write_bytes(jsonl({"kind": "media_index", "schema_version": 1}, *entries,
                            {"kind": "end", "sessions": len(entries)}))
    argv = ["prepare_image_corpus", "--manifest", str(manifest),
            "--media-index", str(index), "--source-root", str(source), "--output", str(output)]
    threads = cv2.getNumThreads()
    setter = cv2.setNumThreads
    requests = []

    def request_threads(value):
        requests.append(value)
        setter(value)

    try:
        if reported is not None:
            # Some OpenCV backends report a value different from the request.
            # Reproduce that contract on every platform, including Linux.
            monkeypatch.setattr(cv2, "getNumThreads", lambda: reported)
        observed = cv2.getNumThreads()
        monkeypatch.setattr(cv2, "setNumThreads", request_threads)
        run(corpus)
        assert cv2.getNumThreads() == observed
        assert requests == []
        # A separate new destination for the command-line invocation.
        argv[-1] += "-cli"
        monkeypatch.setattr(sys, "argv", argv)
        main()
        assert requests == [1]
        report = json.loads((output.parent / (output.name + "-cli") / "preparation.json").read_text())
        assert report["opencv_threads_reported"] == cv2.getNumThreads()
    finally:
        setter(threads)


@pytest.mark.parametrize("threads", [0, -1, 65])
def test_cli_rejects_invalid_threads_before_opening_source(monkeypatch, threads):
    monkeypatch.setattr(sys, "argv", ["prepare_image_corpus", "--manifest", "/missing",
        "--media-index", "/missing", "--source-root", "/missing", "--output", "/missing",
        "--opencv-threads", str(threads)])
    monkeypatch.setattr(cv2, "setNumThreads", lambda n: pytest.fail("must validate first"))
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1



def prepared_cvat(indices):
    return cvat(indices).replace(b'width="30" height="20"', b'width="16" height="11"').replace(
        b'xbr="20" ybr="18"', b'xbr="10" ybr="9"')


@pytest.mark.parametrize("indices", [(0, 1), (1,)])
def test_collection_checks_prepared_dimensions_preserving_omissions(corpus, indices):
    run(corpus, max_side=16)
    root = corpus[1]
    manifest = (root / "manifest.jsonl").read_bytes()
    provenance = (root / "provenance.jsonl").read_bytes()
    xml = prepared_cvat(indices)
    plain, verified = io.StringIO(), io.StringIO()
    convert_collection(io.BytesIO(xml), plain, io.BytesIO(manifest),
                       class_map={"apple": 47}, reviewed=True)
    report = convert_collection(io.BytesIO(xml), verified, io.BytesIO(manifest),
                                class_map={"apple": 47}, reviewed=True,
                                provenance=io.BytesIO(provenance))
    rows = list(FrameReader(io.BytesIO(verified.getvalue().encode()), "reference"))
    assert rows == list(FrameReader(io.BytesIO(plain.getvalue().encode()), "reference"))
    assert [r.session_id for r in rows] == [f"image-{i}" for i in indices]
    assert report["missing_annotation_frames"] == 2 - len(indices)
    assert report["prepared_dimensions_checked"] is True
    assert report["media_alignment_verified"] is False
    assert report["image_provenance_sha256"] == hashlib.sha256(provenance).hexdigest()
    metadata = json.loads(verified.getvalue().splitlines()[0])["metadata"]
    assert metadata["image_provenance_sha256"] == report["image_provenance_sha256"]


def test_collection_rejects_valid_xml_with_wrong_prepared_resolution(corpus):
    run(corpus, max_side=16)
    root = corpus[1]
    manifest = (root / "manifest.jsonl").read_bytes()
    provenance = (root / "provenance.jsonl").read_bytes()
    # Coordinates are inside both 16x11 and 30x20; normalization used to
    # accept the wrong denominator with the same canonical filename.
    wrong = prepared_cvat((1,)).replace(b'width="16" height="11"', b'width="30" height="20"')
    plain = io.StringIO()
    convert_collection(io.BytesIO(wrong), plain, io.BytesIO(manifest),
                       class_map={"apple": 47}, reviewed=True)
    assert len(list(FrameReader(io.BytesIO(plain.getvalue().encode()), "reference"))) == 1
    checked = io.StringIO()
    with pytest.raises(ValueError, match="dimensions disagree"):
        convert_collection(io.BytesIO(wrong), checked, io.BytesIO(manifest),
                           class_map={"apple": 47}, reviewed=True,
                           provenance=io.BytesIO(provenance))
    assert checked.getvalue() == ""


@pytest.mark.parametrize("mutation", [
    "header", "source_hash", "png_hash", "order", "bool_size", "oversize",
    "negative_size", "wrong_footer", "bool_footer", "missing", "extra", "trailing",
])
def test_collection_rejects_invalid_provenance_before_publication(corpus, mutation):
    run(corpus, max_side=16)
    root = corpus[1]
    rows = [json.loads(line) for line in (root / "provenance.jsonl").read_bytes().splitlines()]
    if mutation == "header":
        rows[0]["schema_version"] = True
    elif mutation == "source_hash":
        rows[1]["source_sha256"] = "invalid"
    elif mutation == "png_hash":
        rows[1]["png_sha256"] = "0" * 64
    elif mutation == "order":
        rows[1], rows[2] = rows[2], rows[1]
    elif mutation == "bool_size":
        rows[1]["png_size"][0] = True
    elif mutation == "oversize":
        rows[1]["png_size"] = [31, 20]
    elif mutation == "negative_size":
        rows[2]["png_size"][1] = -1
    elif mutation == "wrong_footer":
        rows[-1]["sessions"] = 1
    elif mutation == "bool_footer":
        rows[-1]["sessions"] = True
    elif mutation == "missing":
        rows.pop(2)
    elif mutation == "extra":
        rows.insert(2, rows[1])
    raw = jsonl(*rows) + (b"\n" if mutation == "trailing" else b"")
    out = io.StringIO()
    with pytest.raises(ValueError):
        convert_collection(io.BytesIO(prepared_cvat((0,))), out,
                           io.BytesIO((root / "manifest.jsonl").read_bytes()),
                           class_map={"apple": 47}, reviewed=True, provenance=io.BytesIO(raw))
    assert out.getvalue() == ""


def test_collection_cli_rejects_mismatched_sizes_without_output(corpus, monkeypatch, capsys):
    run(corpus, max_side=16)
    root = corpus[1]
    xml, output = root / "task.xml", root / "checked.jsonl"
    xml.write_bytes(cvat((0,)))
    monkeypatch.setattr(sys, "argv", ["cvat_collection", "--xml", str(xml),
        "--manifest", str(root / "manifest.jsonl"), "--provenance", str(root / "provenance.jsonl"),
        "--output", str(output), "--label", "apple=47", "--reviewed"])
    with pytest.raises(SystemExit) as exc:
        import_main()
    assert exc.value.code == 1 and not output.exists()
    assert str(xml) not in capsys.readouterr().err
    xml.write_bytes(prepared_cvat((0,)))
    import_main()
    assert output.exists()
