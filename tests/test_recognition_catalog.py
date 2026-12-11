import errno
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from sanvic import recognition_catalog as storage
from sanvic.recognition_catalog import RecognitionCatalog
from tools import recognition_lab

pytestmark = pytest.mark.skipif(storage.fcntl is None, reason="POSIX catalog storage")


@pytest.fixture
def catalog(tmp_path):
    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    return RecognitionCatalog(directory / "objects.json")


def vector(*coordinates):
    result = np.zeros(1024)
    result[:len(coordinates)] = coordinates
    return result


def test_round_trip_preserves_weight_and_prediction(catalog):
    initial = catalog.create()
    assert initial.revision == 0
    assert not initial.prototypes.counts()
    with pytest.raises(FileExistsError):
        catalog.create()
    trained = catalog.add(0, [("bottle", vector(1)), ("bottle", vector(1)),
                              ("cup", vector(0, 1))])
    reopened = RecognitionCatalog(catalog.path).load()
    assert reopened.prototypes.sums() == trained.prototypes.sums()
    assert reopened.prototypes.counts() == {"bottle": 2, "cup": 1}
    for query in (vector(1), vector(0, 1), vector(1, 1), vector(0, 0, 1)):
        assert reopened.prototypes.predict(query) == trained.prototypes.predict(query)
    with pytest.raises(ValueError, match="stale"):
        catalog.add(0, [("bottle", vector(1))])
    trained.prototypes.add("bottle", vector(0, 1))
    updated = catalog.add(1, [("bottle", vector(0, 1))])
    assert updated.prototypes.sums() == trained.prototypes.sums()
    assert updated.prototypes.sums()["bottle"][:2] == [2.0, 1.0]
    assert catalog.delete(2, "cup").prototypes.counts() == {"bottle": 3}
    with pytest.raises(ValueError, match="unknown"):
        catalog.delete(3, "cup")
    assert catalog.load().revision == 3


def test_ties_and_cancellation_survive_restart(catalog):
    catalog.create()
    catalog.add(0, [("left", vector(1)), ("right", vector(1)),
                    ("cancelled", vector(0, 1)), ("cancelled", vector(0, -1))])
    loaded = catalog.load().prototypes
    tied = loaded.predict(vector(1), min_similarity=0, min_margin=0)
    assert tied.label is None and tied.margin == 0
    assert loaded.counts()["cancelled"] == 2
    assert loaded.sums()["cancelled"] == vector(0).tolist()
    catalog.add(1, [("cancelled", vector(0, 1))])
    assert catalog.load().prototypes.predict(vector(0, 1)).label == "cancelled"


@pytest.mark.parametrize("change", [
    lambda raw: raw.replace(b'"revision":1', b'"revision":true'),
    lambda raw: raw.replace(b'"revision":1', b'"revision":1,"revision":1'),
    lambda raw: raw.replace(b'"dimension":1024', b'"dimension":1024.0'),
    lambda raw: raw.replace(b'"dimension":1024', b'"dimension":1023'),
    lambda raw: raw.replace(b'"schema_version":1', b'"schema_version":2'),
    lambda raw: raw.replace(b'"count":1', b'"count":true'),
    lambda raw: raw.replace(b'"count":1', b'"count":65'),
    lambda raw: raw.replace(b'"count":1', b'"count":' + b"9" * 10_000),
    lambda raw: raw.replace(b'"count":1', b'"count":1,"count":1'),
    lambda raw: raw.replace(b'"bottle"', b'"invalid-label"'),
    lambda raw: raw.replace(b'[1.0,0.0', b'[1.0'),
    lambda raw: raw.replace(b'[1.0,', b'[1.00001,'),
    lambda raw: raw.replace(b'[1.0,', b'[NaN,'),
    lambda raw: raw.replace(b'[1.0,', b'[1e999,'),
    lambda raw: raw.replace(b'[1.0,', b'[true,'),
    lambda raw: raw + b"\xff",
    lambda _: b"[" * 2000 + b"]" * 2000,
    lambda _: b" " * (storage.MAX_BYTES + 1),
])
def test_corrupt_primary_fails_closed(catalog, change):
    catalog.create()
    catalog.add(0, [("bottle", vector(1))])
    invalid = change(catalog.path.read_bytes())
    catalog.path.write_bytes(invalid)
    with pytest.raises(ValueError):
        catalog.load()
    with pytest.raises(ValueError):
        catalog.add(1, [("bottle", vector(1))])
    assert catalog.path.read_bytes() == invalid


def test_limits_and_failed_batch_are_atomic(catalog):
    catalog.create()
    examples = [(f"label{i}", vector(i + 1, 1)) for i in range(64)]
    catalog.add(0, examples)
    catalog.add(1, [("label0", vector(1, 1))] * 63)
    original = catalog.path.read_bytes()
    with pytest.raises(ValueError, match="example budget"):
        catalog.add(2, [("label1", vector(1)), ("label0", vector(1))])
    with pytest.raises(ValueError, match="class budget"):
        catalog.add(2, [("overflow", vector(1))])
    with pytest.raises(ValueError, match="too many examples"):
        catalog.add(2, [("label1", vector(1))] * 63 + [("label2", vector(1))] * 2)
    assert catalog.path.read_bytes() == original
    assert len(catalog.load().prototypes.counts()) == 64


def test_recovery_is_explicit_and_preserves_evidence(catalog):
    catalog.create()
    catalog.add(0, [("cup", vector(0, 1))])
    catalog.delete(1, "cup")
    assert catalog.load().prototypes.counts() == {}
    catalog.path.write_bytes(b"corrupt")
    backup = catalog.path.with_name("objects.json.previous")
    before = backup.read_bytes()
    destination = catalog.path.with_name("restored.json")
    with pytest.raises(ValueError, match="different catalog"):
        catalog.recover(catalog.path)
    assert catalog.recover(destination).revision == 1
    assert RecognitionCatalog(destination).load().prototypes.counts() == {"cup": 1}
    with pytest.raises(FileExistsError):
        catalog.recover(destination)
    assert backup.read_bytes() == before and catalog.path.read_bytes() == b"corrupt"
    backup.write_bytes(b"broken backup")
    with pytest.raises(ValueError):
        catalog.recover(catalog.path.with_name("second.json"))


@pytest.mark.parametrize("target", ["objects.json", "objects.json.previous", ".recognition.lock"])
def test_symlinks_are_rejected(catalog, target):
    if target != ".recognition.lock":
        catalog.create()
    victim = catalog.path.parent / "victim"
    victim.write_bytes(b"do not touch")
    path = catalog.path.with_name(target)
    path.unlink(missing_ok=True)
    path.symlink_to(victim)
    action = catalog.create if target == ".recognition.lock" else (
        lambda: catalog.add(0, [("bottle", vector(1))])
    )
    with pytest.raises(OSError):
        action()
    assert path.is_symlink() and victim.read_bytes() == b"do not touch"


def test_permissions(catalog):
    catalog.path.parent.chmod(0o755)
    with pytest.raises(ValueError, match="private"):
        catalog.create()
    catalog.path.parent.chmod(0o700)
    catalog.create()
    assert catalog.path.stat().st_mode & 0o777 == 0o600
    catalog.path.chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        catalog.load()


def test_linked_directory_and_hard_link_are_rejected(catalog):
    catalog.create()
    link = catalog.path.parent.with_name("linked")
    link.symlink_to(catalog.path.parent, target_is_directory=True)
    with pytest.raises(OSError):
        RecognitionCatalog(link / catalog.path.name).load()
    os.link(catalog.path, catalog.path.with_name("aliased.json"))
    with pytest.raises(ValueError, match="without hard links"):
        catalog.load()


def test_competing_process_is_rejected_inside_transaction(catalog):
    catalog.create()

    def examples():
        result = subprocess.run(
            [sys.executable, "-m", "tools.recognition_lab", "catalog",
             "--file", str(catalog.path), "delete", "--revision", "0", "bottle"],
            capture_output=True, text=True, timeout=20,
        )
        assert result.returncode == 2 and "directory is busy" in result.stderr
        yield "bottle", vector(1)

    assert catalog.add(0, examples()).revision == 1


@pytest.mark.parametrize("stage", ["backup_file", "backup_dir", "primary_file", "primary_dir"])
def test_sync_failure_reports_publication_state(catalog, monkeypatch, stage):
    catalog.create()
    real_sync = os.fsync
    stages = iter(["backup_file", "backup_dir", "primary_file", "primary_dir"])

    def fail_at_stage(fd):
        if next(stages) == stage:
            raise OSError(errno.EIO, "injected sync failure")
        real_sync(fd)

    with monkeypatch.context() as context:
        context.setattr(os, "fsync", fail_at_stage)
        with pytest.raises(OSError, match=(
            "was published" if stage.endswith("_dir") else "injected sync failure"
        )):
            catalog.add(0, [("bottle", vector(1))])
    published = stage == "primary_dir"
    assert catalog.load().revision == int(published)
    assert not list(catalog.path.parent.glob("*.tmp"))
    if published:
        with pytest.raises(ValueError, match="stale"):
            catalog.add(0, [("bottle", vector(1))])
    else:
        assert catalog.add(0, [("bottle", vector(1))]).revision == 1


def test_replace_failure_preserves_primary(catalog, monkeypatch):
    catalog.create()
    replace = os.replace

    def fail_primary(source, destination, **kwargs):
        if destination == catalog.path.name:
            raise OSError(errno.EIO, "injected replace failure")
        replace(source, destination, **kwargs)

    monkeypatch.setattr(os, "replace", fail_primary)
    with pytest.raises(OSError, match="injected replace"):
        catalog.add(0, [("bottle", vector(1))])
    assert catalog.load().revision == 0
    assert not list(catalog.path.parent.glob("*.tmp"))


def test_process_exit_before_replace_leaves_catalog_reopenable(catalog):
    catalog.create()
    script = """
import os
import sys
from pathlib import Path
import numpy as np
from sanvic.recognition_catalog import RecognitionCatalog

catalog = RecognitionCatalog(Path(sys.argv[1]))
replace = os.replace

def stop_before_primary(source, destination, **kwargs):
    if destination == catalog.path.name:
        os._exit(73)
    replace(source, destination, **kwargs)

os.replace = stop_before_primary
catalog.add(0, [("aborted", np.ones(1024))])
"""
    result = subprocess.run([sys.executable, "-c", script, str(catalog.path)], timeout=20)
    assert result.returncode == 73
    assert catalog.load().revision == 0
    assert catalog.add(0, [("committed", vector(1))]).prototypes.counts() == {"committed": 1}


def test_cli_lifecycle_and_missing_model(catalog, monkeypatch, capsys):
    base = ["catalog", "--file", str(catalog.path)]

    def cli(*arguments):
        assert recognition_lab.main(base + list(arguments)) == 0
        return json.loads(capsys.readouterr().out)

    assert cli("create") == {"revision": 0, "categories": {}}
    with pytest.raises(SystemExit) as missing:
        recognition_lab.main(base + ["add", "--revision", "0", "--weights",
                                    str(catalog.path.parent / "missing.onnx"),
                                    "--example", "bottle=example.jpg"])
    assert missing.value.code == 2
    assert cli("list")["revision"] == 0

    class Extractor:
        dimension = 1024

        def __init__(self, _weights):
            pass

        def extract(self, image):
            return image

    monkeypatch.setattr(recognition_lab, "MobileNetEmbedding", Extractor)
    monkeypatch.setattr(recognition_lab, "_read_local", lambda path, _: Path(path).name)
    monkeypatch.setattr(recognition_lab, "_decode_image", lambda _: vector(1))
    assert cli("add", "--revision", "0", "--weights", "model",
               "--example", "bottle=example.jpg")["categories"] == {"bottle": 1}
    assert cli("classify", "--weights", "model", "--image", "query.jpg",
               "--min-similarity", "0.8", "--min-margin", "0.1")["label"] == "bottle"
    assert cli("delete", "--revision", "1", "bottle")["categories"] == {}
    assert cli("recover", "--output", str(catalog.path.with_name("recover.json"))) == {
        "revision": 1, "categories": {"bottle": 1},
    }
