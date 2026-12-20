import hashlib
import io
import json
import os
import sys
import tracemalloc

import pytest

from sanvic.corpus_media import HASH_CHUNK_BYTES, main, verify_media


def jsonl(rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def inputs(tmp_path, contents=(b"first fixture", b"second fixture")):
    sessions, entries = [], []
    for i, content in enumerate(contents):
        name = f"s{i:04}"
        path = tmp_path / f"{name}.bin"
        path.write_bytes(content)
        sessions.append({
            "kind": "session", "session_id": name, "group_id": name,
            "partition": "validation" if i % 2 == 0 else "test",
            "frame_count": 2, "video_sha256": hashlib.sha256(content).hexdigest(),
        })
        entries.append({"kind": "media", "session_id": name, "relative_path": path.name})
    return sessions, entries


def streams(sessions, entries):
    return (
        jsonl([{"kind": "corpus_manifest", "schema_version": 1}, *sessions,
               {"kind": "end", "sessions": len(sessions)}]),
        jsonl([{"kind": "media_index", "schema_version": 1}, *entries,
               {"kind": "end", "sessions": len(entries)}]),
    )


def run(tmp_path, sessions, entries, **kwargs):
    return verify_media(*(io.BytesIO(b) for b in streams(sessions, entries)), tmp_path, **kwargs)


def test_verifies_bytes_and_binds_reports_without_paths_or_identity_data(tmp_path):
    sessions, entries = inputs(tmp_path)
    result = run(tmp_path, sessions, entries)
    inventory, index = streams(sessions, entries)
    assert result["media_bytes_verified"] is True
    assert result["decode_alignment_verified"] is False
    assert result["rights_verified"] is result["group_independence_verified"] is False
    assert result["manifest_sha256"] == hashlib.sha256(inventory).hexdigest()
    assert result["media_index_sha256"] == hashlib.sha256(index).hexdigest()
    assert result["sessions_verified"] == 2
    assert result["verified_bytes"] == len(b"first fixturesecond fixture")
    assert result["partitions"]["validation"] == {"sessions": 1, "verified_bytes": 13}
    assert result == run(tmp_path, sessions, entries)
    text = json.dumps(result)
    assert str(tmp_path) not in text
    assert all(e["relative_path"] not in text and e["session_id"] not in text for e in entries)


def test_hash_is_computed_from_actual_bytes_not_copied_from_manifest(tmp_path):
    sessions, entries = inputs(tmp_path)
    (tmp_path / entries[0]["relative_path"]).write_bytes(b"tampered data")
    with pytest.raises(ValueError, match="SHA-256 disagrees"):
        run(tmp_path, sessions, entries)


@pytest.mark.parametrize("value", [
    "", "/absolute", "../outside", "a/../outside", "./clip", "a//b", "a/",
    r"C:\private\clip", r"..\clip", "https://example.test/a", "a\x00b", "a\nb",
    "a\x7fb", "a" * 1025, "\ud800", True, [], None,
])
def test_index_rejects_noncanonical_paths_and_urls(tmp_path, value):
    sessions, entries = inputs(tmp_path)
    entries[0]["relative_path"] = value
    with pytest.raises((ValueError, UnicodeError)):
        run(tmp_path, sessions, entries)


@pytest.mark.parametrize("case", ["missing", "extra", "duplicate", "unordered", "unknown"])
def test_index_and_manifest_must_match_exactly(tmp_path, case):
    sessions, entries = inputs(tmp_path)
    if case == "missing":
        entries.pop()
    elif case == "extra":
        entries.append(entries[-1] | {"session_id": "z"})
    elif case == "duplicate":
        entries.insert(1, dict(entries[0]))
    elif case == "unordered":
        entries.reverse()
    else:
        entries[0]["session_id"] = "other"
    with pytest.raises(ValueError):
        run(tmp_path, sessions, entries)


@pytest.mark.parametrize("which", [0, 1])
@pytest.mark.parametrize("suffix", [b"private-trailing-data\n", b"\n"])
def test_late_bad_footer_or_trailing_data_cannot_return_success(tmp_path, which, suffix):
    data = list(streams(*inputs(tmp_path)))
    data[which] += suffix
    with pytest.raises(ValueError):
        verify_media(*(io.BytesIO(b) for b in data), tmp_path)


@pytest.mark.parametrize("which", [0, 1])
def test_missing_footer_invalidates_verified_file_prefix(tmp_path, which):
    data = list(streams(*inputs(tmp_path)))
    data[which] = b"\n".join(data[which].split(b"\n")[:-2]) + b"\n"
    with pytest.raises(ValueError, match="incomplete"):
        verify_media(*(io.BytesIO(b) for b in data), tmp_path)


def test_duplicate_fingerprint_not_counted_as_another_sample(tmp_path):
    sessions, entries = inputs(tmp_path, (b"same", b"same"))
    with pytest.raises(ValueError, match="Duplicate"):
        run(tmp_path, sessions, entries)


def test_budgets_are_enforced_and_exact_boundary_is_accepted(tmp_path):
    sessions, entries = inputs(tmp_path, (b"a" * 10, b"b" * 10))
    assert run(tmp_path, sessions, entries, max_file_bytes=10, max_total_bytes=20)["verified_bytes"] == 20
    for limits in ({"max_file_bytes": 9}, {"max_total_bytes": 19}, {"max_total_bytes": 10}):
        with pytest.raises(ValueError, match="budget"):
            run(tmp_path, sessions, entries, **limits)


@pytest.mark.parametrize("key", ["max_file_bytes", "max_total_bytes"])
@pytest.mark.parametrize("value", [0, -1, True, 1.5, 2**63])
def test_invalid_budgets_fail_before_files_are_opened(tmp_path, key, value):
    with pytest.raises(ValueError, match="budgets"):
        run(tmp_path, *inputs(tmp_path), **{key: value})


def test_missing_empty_and_nonregular_media_are_rejected(tmp_path):
    sessions, entries = inputs(tmp_path)
    path = tmp_path / entries[0]["relative_path"]
    path.unlink()
    with pytest.raises(OSError):
        run(tmp_path, sessions, entries)
    path.write_bytes(b"")
    with pytest.raises(ValueError, match="nonempty regular"):
        run(tmp_path, sessions, entries)
    path.unlink()
    path.mkdir()
    with pytest.raises(ValueError, match="nonempty regular"):
        run(tmp_path, sessions, entries)
    if hasattr(os, "mkfifo"):
        path.rmdir()
        os.mkfifo(path)
        with pytest.raises(ValueError, match="nonempty regular"):
            run(tmp_path, sessions, entries)


def test_symlink_cannot_escape_root_and_contained_link_verifies_target(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    sessions, entries = inputs(root)
    original = root / entries[0]["relative_path"]
    target = tmp_path / "outside.bin"
    original.rename(target)
    try:
        original.symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ValueError, match="outside"):
        run(root, sessions, entries)
    original.unlink()
    target.rename(root / "inside.bin")
    original.symlink_to(root / "inside.bin")
    assert run(root, sessions, entries)["sessions_verified"] == 2


def test_growth_during_read_is_rejected_with_fixed_read_capacity(tmp_path, monkeypatch):
    sessions, entries = inputs(tmp_path, (b"x" * (HASH_CHUNK_BYTES + 2),))
    path = tmp_path / entries[0]["relative_path"]
    fdopen = os.fdopen
    capacities = []

    class GrowingFile:
        def __init__(self, raw):
            self.raw = raw
            self.changed = False

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.raw.close()

        def fileno(self):
            return self.raw.fileno()

        def readinto(self, view):
            capacities.append(len(view))
            count = self.raw.readinto(view)
            if not self.changed:
                self.changed = True
                with path.open("ab") as target:
                    target.write(b"grew")
            return count

    monkeypatch.setattr("sanvic.corpus_media.os.fdopen", lambda *a, **k: GrowingFile(fdopen(*a, **k)))
    with pytest.raises(ValueError, match="changed|budget"):
        run(tmp_path, sessions, entries, max_file_bytes=path.stat().st_size)
    assert max(capacities) <= HASH_CHUNK_BYTES


def test_file_count_capacity_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr("sanvic.corpus_media.MAX_SESSIONS", 1)
    with pytest.raises(ValueError, match="capacity"):
        run(tmp_path, *inputs(tmp_path))


def test_hash_memory_does_not_scale_with_file_length(tmp_path):
    # Prepare a 16 MiB artificial byte stream before tracing. This is not a
    # video, native RSS measurement, quality sample or throughput benchmark.
    path = tmp_path / "fixture.bin"
    block = b"fixture" * 8192
    digest = hashlib.sha256()
    with path.open("wb") as handle:
        for _ in range(300):
            handle.write(block)
            digest.update(block)
    sessions = [{"kind": "session", "session_id": "s", "group_id": "g",
                 "partition": "test", "frame_count": 1, "video_sha256": digest.hexdigest()}]
    entries = [{"kind": "media", "session_id": "s", "relative_path": path.name}]
    tracemalloc.start()
    try:
        result = run(tmp_path, sessions, entries)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert result["verified_bytes"] == path.stat().st_size
    assert peak < 2 * HASH_CHUNK_BYTES


def invoke(tmp_path, monkeypatch, *, corrupt=False):
    sessions, entries = inputs(tmp_path)
    manifest, index = streams(sessions, entries)
    (tmp_path / "manifest.jsonl").write_bytes(manifest)
    (tmp_path / "index.jsonl").write_bytes(index + (b"private-raw-data" if corrupt else b""))
    output = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", [
        "media", "--manifest", str(tmp_path / "manifest.jsonl"),
        "--media-index", str(tmp_path / "index.jsonl"), "--media-root", str(tmp_path),
        "--report", str(output),
    ])
    return output


def test_cli_success_and_no_overwrite(tmp_path, monkeypatch, capsys):
    output = invoke(tmp_path, monkeypatch)
    main()
    saved = output.read_text()
    assert capsys.readouterr().out == saved
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 1
    assert capsys.readouterr().out == ""
    assert output.read_text() == saved


def test_cli_late_failure_cleans_temporary_and_hides_input(tmp_path, monkeypatch, capsys):
    output = invoke(tmp_path, monkeypatch, corrupt=True)
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 1
    assert not output.exists()
    assert not list(tmp_path.glob(".sanvic-*.tmp"))
    captured = capsys.readouterr()
    assert captured.out == ""
    assert str(tmp_path) not in captured.err and "private-raw-data" not in captured.err


def test_failed_hash_closes_the_open_descriptor(tmp_path, monkeypatch):
    sessions, entries = inputs(tmp_path)
    descriptors = []

    def fail(handle, limit, buffer):
        descriptors.append(handle.fileno())
        raise ValueError("controlled hashing failure")

    monkeypatch.setattr("sanvic.corpus_media._hash_stream", fail)
    with pytest.raises(ValueError, match="controlled"):
        run(tmp_path, sessions, entries)
    assert len(descriptors) == 1
    with pytest.raises(OSError):
        os.fstat(descriptors[0])


@pytest.mark.skipif(os.name == "nt", reason="Windows CRT denies replacement while open")
def test_file_replaced_after_read_cannot_reuse_old_successful_digest(tmp_path, monkeypatch):
    from sanvic.corpus_media import _hash_stream

    sessions, entries = inputs(tmp_path)
    original = tmp_path / entries[0]["relative_path"]

    def replace(handle, limit, buffer):
        result = _hash_stream(handle, limit, buffer)
        replacement = tmp_path / "replacement.bin"
        replacement.write_bytes(b"first fixture")
        replacement.replace(original)
        return result

    monkeypatch.setattr("sanvic.corpus_media._hash_stream", replace)
    with pytest.raises(ValueError, match="changed"):
        run(tmp_path, sessions, entries)


def test_file_replaced_after_close_cannot_reuse_old_successful_digest(tmp_path, monkeypatch):
    sessions, entries = inputs(tmp_path)
    original = tmp_path / entries[0]["relative_path"]
    fdopen = os.fdopen

    class ReplaceOnClose:
        def __init__(self, stream):
            self.stream = stream

        def __enter__(self):
            return self.stream

        def __exit__(self, *exc):
            self.stream.close()
            replacement = tmp_path / "replacement.bin"
            replacement.write_bytes(b"first fixture")
            replacement.replace(original)

    monkeypatch.setattr("sanvic.corpus_media.os.fdopen",
                        lambda *a, **kw: ReplaceOnClose(fdopen(*a, **kw)))
    with pytest.raises(ValueError, match="changed"):
        run(tmp_path, sessions, entries)
