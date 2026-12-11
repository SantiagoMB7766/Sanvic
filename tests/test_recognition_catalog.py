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


def vector(*coordinates, dimension=1024):
    result = np.zeros(dimension)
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


@pytest.mark.parametrize(("extractor", "dimension"), [("mobilenet", 1024), ("dinov2-small", 384)])
def test_ties_and_cancellation_survive_restart(catalog, extractor, dimension):
    catalog = RecognitionCatalog(catalog.path, extractor=extractor)
    horizontal, vertical, opposite = (vector(*values, dimension=dimension)
                                      for values in ((1,), (0, 1), (0, -1)))
    catalog.create()
    catalog.add(0, [("left", horizontal), ("right", horizontal),
                    ("cancelled", vertical), ("cancelled", opposite)])
    loaded = catalog.load().prototypes
    tied = loaded.predict(horizontal, min_similarity=0, min_margin=0)
    assert tied.label is None and tied.margin == 0
    assert loaded.counts()["cancelled"] == 2
    assert loaded.sums()["cancelled"] == vector(0, dimension=dimension).tolist()
    catalog.add(1, [("cancelled", vertical)])
    assert catalog.load().prototypes.predict(vertical).label == "cancelled"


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


@pytest.mark.parametrize(("extractor", "dimension"), [("mobilenet", 1024), ("dinov2-small", 384)])
def test_competing_process_is_rejected_inside_transaction(catalog, extractor, dimension):
    catalog = RecognitionCatalog(catalog.path, extractor=extractor)
    catalog.create()

    def examples():
        result = subprocess.run(
            [sys.executable, "-m", "tools.recognition_lab", "catalog",
             "--file", str(catalog.path), "--extractor", extractor,
             "delete", "--revision", "0", "bottle"],
            capture_output=True, text=True, timeout=20,
        )
        assert result.returncode == 2 and "directory is busy" in result.stderr
        yield "bottle", vector(1, dimension=dimension)

    assert catalog.add(0, examples()).revision == 1


@pytest.mark.parametrize("stage", ["backup_file", "backup_dir", "primary_file", "primary_dir"])
@pytest.mark.parametrize(("extractor", "dimension"), [("mobilenet", 1024), ("dinov2-small", 384)])
def test_sync_failure_reports_publication_state(catalog, monkeypatch, stage, extractor, dimension):
    catalog = RecognitionCatalog(catalog.path, extractor=extractor)
    catalog.create()
    batch = [("bottle", vector(1, dimension=dimension))]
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
            catalog.add(0, batch)
    published = stage == "primary_dir"
    assert catalog.load().revision == int(published)
    assert not list(catalog.path.parent.glob("*.tmp"))
    if published:
        with pytest.raises(ValueError, match="stale"):
            catalog.add(0, batch)
    else:
        assert catalog.add(0, batch).revision == 1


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


@pytest.mark.parametrize(("writer", "reader", "dimension"), [
    ("mobilenet", "dinov2-small", 1024), ("dinov2-small", "mobilenet", 384),
])
def test_no_cross_extractor_open_update_or_recovery(catalog, writer, reader, dimension):
    catalog = RecognitionCatalog(catalog.path, extractor=writer)
    catalog.create()
    catalog.add(0, [("bottle", vector(1, dimension=dimension))])
    incompatible = RecognitionCatalog(catalog.path, extractor=reader)
    recovery = catalog.path.with_name("recovered.json")
    for operation in (incompatible.load, lambda: incompatible.delete(1, "bottle"),
                      lambda: incompatible.recover(recovery)):
        with pytest.raises(ValueError, match="schema version"):
            operation()
    assert not recovery.exists()
    assert catalog.load().prototypes.counts() == {"bottle": 1}


@pytest.mark.parametrize("field", [
    "id", "model_revision", "sha256", "dimension", "preprocessing_version", "output", "normalization",
])
def test_dino_rejects_each_mismatched_identity_field(catalog, field):
    dino = RecognitionCatalog(catalog.path, extractor="dinov2-small")
    dino.create()
    data = json.loads(dino.path.read_bytes())
    assert data["schema_version"] == 2
    data["extractor"][field] = "altered"
    dino.path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="incompatible catalog extractor"):
        dino.load()


def test_dino_full_capacity_saved_and_recovered(catalog):
    dino = RecognitionCatalog(catalog.path, extractor="dinov2-small")
    dino.create()
    rng = np.random.default_rng(42)
    examples = [(f"object_{i}", rng.normal(size=384)) for i in range(64)]
    with pytest.raises(ValueError, match="one update"):
        dino.add(0, [*examples, examples[0]])
    trained = dino.add(0, examples)
    for revision in range(1, 64):
        trained = dino.add(revision, examples)
    assert dino.path.stat().st_size < storage.MAX_BYTES
    reopened = RecognitionCatalog(dino.path, extractor="dinov2-small").load()
    assert reopened.prototypes.sums() == trained.prototypes.sums()
    assert reopened.prototypes.counts() == dict.fromkeys((label for label, _ in examples), 64)
    for label, query in examples:
        assert reopened.prototypes.predict(query) == trained.prototypes.predict(query)
        assert reopened.prototypes.predict(query).label == label
    with pytest.raises(ValueError, match="class budget"):
        dino.add(64, [("overflow", examples[0][1])])
    with pytest.raises(ValueError, match="example budget"):
        dino.add(64, examples[:1])
    deleted = dino.delete(64, examples[0][0])
    assert examples[0][0] not in deleted.prototypes.counts()
    corrupt = b"{broken"
    dino.path.write_bytes(corrupt)
    recovered = dino.recover(dino.path.with_name("recovered.json"))
    assert recovered.revision == 64 and recovered.prototypes.sums() == reopened.prototypes.sums()
    assert dino.path.read_bytes() == corrupt


def test_dino_cli_import_is_chunked_and_classifies_after_reopen(catalog, monkeypatch, capsys):
    from tools import dinov2_lab

    class Extractor:
        dimension = 384

        def __init__(self, _weights, *, letterbox):
            assert letterbox is True

        def extract(self, image):
            return image

    base = ["catalog", "--file", str(catalog.path), "--extractor", "dinov2-small"]
    weights = ["--weights", "model"]
    manifest = catalog.path.with_name("development.csv")
    manifest.write_text("id,split,group,label,path\n" + "".join(
        f"i{i},example,g{i},{'cup' if i < 2 else 'bottle'},i{i}.jpg\n" for i in range(65)
    ) + "query,query,new,cup,query.jpg\n")
    read_local = recognition_lab._read_local
    monkeypatch.setattr(dinov2_lab, "DinoV2Embedding", Extractor)

    def read_manifest_or_crop(path, limit):
        return read_local(path, limit) if path == manifest else path.name.encode()

    def decode(payload):
        if payload in (b"i0.jpg", b"i1.jpg", b"query.jpg"):
            return vector(0, 1, dimension=384)
        return vector(1, dimension=384)

    monkeypatch.setattr(recognition_lab, "_read_local", read_manifest_or_crop)
    monkeypatch.setattr(recognition_lab, "_decode_image", decode)

    def cli(*arguments):
        assert recognition_lab.main(base + list(arguments)) == 0
        return json.loads(capsys.readouterr().out)

    cli("create")
    command = ["import", *weights, "--batch", str(manifest)]
    with monkeypatch.context() as context:
        context.setattr(recognition_lab, "_read_local", lambda path, limit:
                        b"i0.jpg" if path.name == "i1.jpg" else read_manifest_or_crop(path, limit))
        with pytest.raises(SystemExit) as failure:
            recognition_lab.main(base + [*command, "--revision", "0"])
        assert failure.value.code == 2
        assert "duplicate image bytes" in capsys.readouterr().err
        with pytest.raises(SystemExit) as failure:
            recognition_lab.main(base + [
                "add", *weights, "--revision", "0",
                "--example", "cup=i0.jpg", "--example", "bottle=i1.jpg",
            ])
        assert failure.value.code == 2
        assert "duplicate image bytes" in capsys.readouterr().err
    assert cli("list") == {"revision": 0, "categories": {}}
    assert cli(*command, "--revision", "0")["categories"] == {"bottle": 62, "cup": 2}
    assert cli(*command, "--offset", "64", "--revision", "1")["categories"] == {"bottle": 63, "cup": 2}
    classify = ["classify", *weights, "--image", "query.jpg",
                "--min-similarity", "0.5", "--min-margin", "0.1"]
    prediction = cli(*classify)
    assert prediction["model"] == dinov2_lab.MODEL_ID and prediction["label"] == "cup"
    assert cli(*classify) == prediction
