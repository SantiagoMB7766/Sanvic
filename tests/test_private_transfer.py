from hashlib import file_digest, sha256
import json

import pytest

from tools.private_transfer import BUFFER, MAX_CHUNK, join_file, split_file


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


@pytest.fixture
def package(tmp_path):
    source = tmp_path / "original.mov"
    source.write_bytes(bytes(range(251))*3)
    expected = digest(source)  # Independent source read, never the received manifest.
    root = tmp_path / "package"
    split_file(source, root, 128, expected)
    return source, root, expected


def test_roundtrip_and_private_manifest(package, tmp_path):
    source, root, expected = package
    output = join_file(root, tmp_path / "received.mov", expected)
    assert output.read_bytes() == source.read_bytes()
    m = json.loads((root / "manifest.json").read_bytes())
    assert m["sha256"] == expected and m["bytes"] == 753
    assert "original.mov" not in (root / "manifest.json").read_text()
    assert digest(source) == expected


@pytest.mark.parametrize("damage", ["missing", "extra", "corrupt", "short", "long"])
def test_damaged_parts_not_published(package, tmp_path, damage):
    _, root, expected = package
    part = root / "part000001.bin"
    if damage == "missing":
        part.unlink()
    elif damage == "extra":
        (root / "part999999.bin").write_bytes(b"extra")
    elif damage == "corrupt":
        part.write_bytes(bytes(128))
    elif damage == "short":
        part.write_bytes(part.read_bytes()[:-1])
    else:
        part.write_bytes(part.read_bytes()+b"x")
    output = tmp_path / "received.mov"
    with pytest.raises(ValueError):
        join_file(root, output, expected)
    assert not output.exists()
    assert not list(tmp_path.glob(".incomplete-transfer-*"))


@pytest.mark.parametrize("damage", ["total", "cap", "path", "order", "fullhash", "key", "boolean"])
def test_invalid_manifest_not_published(package, tmp_path, damage):
    _, root, expected = package
    path = root / "manifest.json"
    m = json.loads(path.read_bytes())
    if damage == "total":
        m["bytes"] += 1
    elif damage == "cap":
        m["chunk_bytes"] = MAX_CHUNK+1
    elif damage == "path":
        m["parts"][0]["name"] = "../original.mov"
    elif damage == "order":
        m["parts"].reverse()
    elif damage == "fullhash":
        m["sha256"] = "a"*64
    elif damage == "boolean":
        m["schema"] = True
    else:
        m["private_path"] = "unsupported"
    path.write_text(json.dumps(m))
    with pytest.raises(ValueError):
        join_file(root, tmp_path / "received.mov", expected)
    assert not (tmp_path / "received.mov").exists()


def test_independent_digest_required(package, tmp_path):
    _, root, _ = package
    with pytest.raises(ValueError):
        join_file(root, tmp_path / "received.mov", "a"*64)


def test_no_overwrite_even_if_destination_appears_at_publication(package, tmp_path, monkeypatch):
    _, root, expected = package
    import tools.private_transfer as tool
    real_link = tool.os.link
    output = tmp_path / "received.mov"
    def race(stage, dest):
        dest.write_bytes(b"existing")
        real_link(stage, dest)
    monkeypatch.setattr(tool.os, "link", race)
    with pytest.raises(FileExistsError):
        join_file(root, output, expected)
    assert output.read_bytes() == b"existing"
    assert not list(tmp_path.glob(".incomplete-transfer-*"))


def test_interrupted_operations_clean_staging(package, tmp_path, monkeypatch):
    source, root, expected = package
    def interrupt(*args):
        raise KeyboardInterrupt
    monkeypatch.setattr("tools.private_transfer.os.fsync", interrupt)
    for action, output in ((lambda p: split_file(source, p, 128, expected), tmp_path / "split2"),
                           (lambda p: join_file(root, p, expected), tmp_path / "joined.mov")):
        with pytest.raises(KeyboardInterrupt):
            action(output)
        assert not output.exists()
        assert not list(tmp_path.glob(".incomplete-transfer-*"))


def test_symlink_part_and_destination_rejected(package, tmp_path):
    source, root, expected = package
    path = root / "part000001.bin"
    path.unlink()
    try:
        path.symlink_to(source)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks not available on this host")
    with pytest.raises(ValueError):
        join_file(root, tmp_path / "joined.mov", expected)
    occupied = tmp_path / "broken"
    occupied.symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError):
        split_file(source, occupied, expected_sha256=expected)


@pytest.mark.parametrize("chunk", [0, -1, True, MAX_CHUNK+1])
def test_invalid_split_budget(package, tmp_path, chunk):
    source, _, expected = package
    with pytest.raises(ValueError):
        split_file(source, tmp_path / "split2", chunk, expected)


def test_empty_source_and_repository_output_rejected(tmp_path):
    source = tmp_path / "empty.mov"
    source.touch()
    with pytest.raises(ValueError):
        split_file(source, tmp_path / "parts", expected_sha256=digest(source))
    source.write_bytes(b"source")
    repo = tmp_path / "repository"
    repo.mkdir()
    (repo / ".git").touch()  # Worktree-style gitfile also counts.
    with pytest.raises(ValueError):
        split_file(source, repo / "parts", expected_sha256=digest(source))


def test_generated_source_exceeding_connector_256_mib_limit(tmp_path):
    # Generated bytes only; stream source creation and all hashing. Never load
    # a video or the 256 MiB source in memory. Default 128 MiB parts stay bounded.
    source = tmp_path / "generated.bin"
    block = bytes(range(256))*(BUFFER//256)
    expected = sha256()
    with source.open("xb") as stream:
        for _ in range(256):
            stream.write(block)
            expected.update(block)
        stream.write(b"17 generated bytes")
        expected.update(b"17 generated bytes")
    root = tmp_path / "package"
    manifest = json.loads(split_file(source, root, expected_sha256=expected.hexdigest()).read_bytes())
    assert manifest["bytes"] > 256*1024**2
    assert len(manifest["parts"]) == 3
    assert all(p["bytes"] <= 128*1024**2 for p in manifest["parts"])
    output = join_file(root, tmp_path / "reconstructed.bin", expected.hexdigest())
    assert digest(output) == digest(source) == expected.hexdigest()
