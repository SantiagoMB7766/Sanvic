import hashlib
import io
import json
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from sanvic.audit_image_bundle import audit_bundle, main


def digest(data):
    return hashlib.sha256(data).hexdigest()


def jsonl(*rows):
    return ("\n".join(map(json.dumps, rows)) + "\n").encode()


def members():
    source, prepared = b"source fixture", b"prepared fixture"
    footer = {"kind": "end", "sessions": 1}
    session = {"kind": "session", "session_id": "s", "group_id": "g",
               "partition": "train", "frame_count": 1}
    manifest = {"kind": "corpus_manifest", "schema_version": 1}
    media_index = {"kind": "media_index", "schema_version": 1}
    src_manifest = jsonl(manifest, {**session, "video_sha256": digest(source)}, footer)
    src_index = jsonl(media_index, {"kind": "media", "session_id": "s",
                                    "relative_path": "input.png"}, footer)
    header = {"kind": "manifest", "schema_version": 1, "role": "reference"}
    empty = jsonl(header, {"kind": "end", "records": 0})
    refs = jsonl(header, {"kind": "frame", "session_id": "s", "frame_index": 0,
                          "objects": []}, {"kind": "end", "records": 1})
    return {
        "source/input.png": source,
        "source-manifest.jsonl": src_manifest,
        "source-media-index.jsonl": src_index,
        "prepared/images/frame_000000000000.png": prepared,
        "prepared/manifest.jsonl": jsonl(manifest, {**session, "video_sha256": digest(prepared)}, footer),
        "prepared/media-index.jsonl": jsonl(media_index, {"kind": "media", "session_id": "s",
                                                         "relative_path": "images/frame_000000000000.png"}, footer),
        "prepared/provenance.jsonl": jsonl({"kind": "image_preparation", "schema_version": 1,
                                            "source_manifest_sha256": digest(src_manifest),
                                            "source_index_sha256": digest(src_index)},
                                           {"kind": "image", "session_id": "s", "source_sha256": digest(source),
                                            "png_sha256": digest(prepared), "source_size": [2, 2], "png_size": [2, 2]},
                                           footer),
        "preliminary-reference.jsonl": refs,
        "prepared/unreviewed-reference.jsonl": empty,
    }


def archive(files):
    stream = io.BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as z:
        for name, value in files:
            z.writestr(name, value)
    return stream.getvalue()


def run(files):
    raw = archive(files.items())
    return audit_bundle(io.BytesIO(raw), digest(raw))


def test_audit_bundle_distinguishes_preliminary_and_missing():
    result = run(members())
    assert result["images"] == 1
    assert result["source_bytes_verified"] == len(b"source fixture")
    assert result["prepared_bytes_verified"] == len(b"prepared fixture")
    assert result["provenance_linkage_verified"] is True
    assert result["preliminary_audit"]["partitions"]["train"]["negative_sessions"] == 1
    assert result["unreviewed_audit"]["partitions"]["train"]["missing_annotation_frames"] == 1
    assert result["human_review_verified"] is result["decode_alignment_verified"] is False


@pytest.mark.parametrize("path", ["source/input.png", "prepared/images/frame_000000000000.png"])
def test_rejects_modified_media(path):
    files = members()
    files[path] += b"changed"
    with pytest.raises(ValueError, match="image bytes"):
        run(files)


@pytest.mark.parametrize("line,key,value", [
    (0, "source_index_sha256", "0" * 64),
    (1, "source_sha256", "0" * 64),
    (1, "png_size", [3, 3]),
    (0, "schema_version", True),
    (2, "sessions", True),
])
def test_rejects_broken_provenance(line, key, value):
    files = members()
    name = "prepared/provenance.jsonl"
    rows = [json.loads(row) for row in files[name].splitlines()]
    rows[line][key] = value
    files[name] = jsonl(*rows)
    with pytest.raises(ValueError):
        run(files)


def test_rejects_relabelled_unreviewed():
    files = members()
    files["prepared/unreviewed-reference.jsonl"] = files["preliminary-reference.jsonl"]
    with pytest.raises(ValueError, match="remain empty"):
        run(files)


def test_rejects_duplicate_members_and_wrong_digest():
    files = members()
    with pytest.warns(UserWarning):
        raw = archive([*files.items(), ("source/input.png", b"duplicate")])
    with pytest.raises(ValueError, match="inventory"):
        audit_bundle(io.BytesIO(raw), digest(raw))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        audit_bundle(io.BytesIO(raw), "0" * 64)


def test_cli_preserves_existing_report(tmp_path, monkeypatch):
    raw = archive(members().items())
    bundle, report = tmp_path / "bundle.zip", tmp_path / "report.json"
    bundle.write_bytes(raw)
    monkeypatch.setattr("sys.argv", ["audit_image_bundle", "--archive", str(bundle),
                                      "--expected-sha256", digest(raw), "--report", str(report)])
    main()
    original = report.read_bytes()
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1 and report.read_bytes() == original
