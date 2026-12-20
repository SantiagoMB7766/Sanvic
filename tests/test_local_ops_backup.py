from dataclasses import asdict, replace
import os
import sqlite3
import time

import pytest

pytest.importorskip("fastapi")

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX supervisor: uid, permissions and locks")

from sanvic.alerts import ReviewRequest, decode_event
from sanvic.backend.config import Settings
from sanvic.backend.storage import Repository
from sanvic.local_ops import backup
from sanvic.local_ops.config import Config, access_path, lock, private_directory, write_json
from sanvic.synthetic_alerts import synthetic_events


def _instance(tmp_path):
    state = private_directory(tmp_path / "instance")
    access = state / "access-0123456789abcdef"
    access.mkdir(mode=0o700)
    write_json(access / "credentials.json", [])
    write_json(state / "access.json", access.name)
    config = Config(max_events=100, backup_keep=3, backup_max_mib=8, backup_max_age_days=30)
    write_json(state / "config.json", asdict(config))
    return state, config


def _settings(state, config, db=None, retention_seconds=None):
    return Settings(
        db or state / config.database, access_path(state) / "credentials.json", config.max_events,
        config.max_db_mib, retention_seconds or config.retention_seconds, config.sweep_seconds,
    )


def _seed(state, config, count=3):
    repository = Repository(_settings(state, config))
    repository.initialize()
    stored = [repository.submit(decode_event(payload))[0]
              for payload in synthetic_events(count, session_id="synthetic-backup", scenario_id="backup")]
    repository.review(ReviewRequest(stored[0].alert_id, 0, "confirmed_observation",
                                    "test-reviewer", "visible_example"))
    repository.review(ReviewRequest(stored[1].alert_id, 0, "dismissed",
                                    "test-reviewer", "test_discard"))
    return stored


def _counts(path):
    with sqlite3.connect(path) as db:
        return (db.execute("SELECT count(*) FROM events").fetchone()[0],
                db.execute("SELECT count(*) FROM reviews").fetchone()[0])


def test_backup_restore_preserves_events_reviews_and_audit(tmp_path):
    state, config = _instance(tmp_path)
    stored = _seed(state, config)
    created = backup.create(state, config, label="before-loss")
    assert created["events"] == 3 and created["reviews"] == 2
    assert created["schema_version"] == 1
    assert created["sha256"] == backup.verify(state, created["name"])["sha256"]
    assert (state / "backups").stat().st_mode & 0o777 == 0o700
    database = state / "backups" / created["name"]
    assert database.stat().st_mode & 0o777 == 0o600
    assert (state / "backups" / (created["name"] + ".json")).stat().st_mode & 0o777 == 0o600
    listed = backup.list_backups(state, config)
    assert len(listed) == 1 and listed[0]["name"] == created["name"] and listed[0]["valid"]

    (state / config.database).unlink()
    target = tmp_path / "independent" / "restored.sqlite3"
    target.parent.mkdir()
    result = backup.restore(state, config, created["name"], target=target)
    assert result["restored_events"] == 3 and result["restored_reviews"] == 2
    assert result["purged_events"] == 0 and result["purged_reviews"] == 0
    assert target.stat().st_mode & 0o777 == 0o600
    assert _counts(target) == (3, 2)
    repository = Repository(_settings(state, config, db=target))
    assert len(repository.list_alerts(0, 10, pending_only=False)) == 3
    audit = repository.audit(0, 10)
    assert len(audit) == 2
    assert {item.state for item in audit} == {"confirmed_observation", "dismissed"}
    assert stored[0].alert_id in {item.alert_id for item in audit}


def test_corrupt_backup_is_detected_and_failed_restore_keeps_destination(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    database = state / "backups" / created["name"]
    payload = bytearray(database.read_bytes())
    payload[len(payload) // 2] ^= 0xFF
    database.write_bytes(payload)
    with pytest.raises(backup.BackupError) as error:
        backup.verify(state, created["name"])
    assert error.value.code == "backup_hash_mismatch"

    destination = tmp_path / "existing.sqlite3"
    destination.write_bytes(b"untouched synthetic destination")
    with pytest.raises(backup.BackupError):
        backup.restore(state, config, created["name"], target=destination, replace=True)
    assert destination.read_bytes() == b"untouched synthetic destination"
    missing = tmp_path / "missing.sqlite3"
    with pytest.raises(backup.BackupError):
        backup.restore(state, config, created["name"], target=missing)
    assert not missing.exists()


def test_restore_requires_explicit_replacement_and_stopped_services(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    destination = tmp_path / "existing.sqlite3"
    destination.write_bytes(b"existing")
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, created["name"], target=destination)
    assert error.value.code == "restore_target_exists"
    assert destination.read_bytes() == b"existing"

    current = state / config.database
    before = current.read_bytes()
    with lock(state / "services.lock") as lease:
        assert lease is not None
        with pytest.raises(Exception, match="activa"):
            backup.restore(state, config, created["name"], replace=True)
    assert current.read_bytes() == before


def test_retention_count_and_age_remove_only_old_backups(tmp_path):
    state, config = _instance(tmp_path)
    config = replace(config, backup_keep=2, backup_max_age_days=1)
    _seed(state, config)
    base = int(time.time())
    first = backup.create(state, config, clock=lambda: base)
    second = backup.create(state, config, clock=lambda: base + 1)
    third = backup.create(state, config, clock=lambda: base + 2)
    names = {item["name"] for item in backup.list_backups(state, config)}
    assert names == {second["name"], third["name"]}
    assert first["name"] not in names

    old = backup.create(state, config, clock=lambda: base - 2 * 86_400)
    newer = backup.create(state, config, clock=lambda: base + 3)
    names = {item["name"] for item in backup.list_backups(state, config)}
    assert old["name"] not in names and newer["name"] in names


def test_quota_and_event_limit_are_enforced(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    with sqlite3.connect(state / config.database) as db:
        db.execute("CREATE TABLE filler (payload BLOB)")
        db.execute("INSERT INTO filler VALUES (zeroblob(?))", (2 * 1024 * 1024,))
    with pytest.raises(backup.BackupError) as error:
        backup.create(state, replace(config, backup_max_mib=1))
    assert error.value.code == "source_exceeds_backup_quota"

    created = backup.create(state, config)
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, replace(config, max_events=1), created["name"],
                       target=tmp_path / "limited.sqlite3")
    assert error.value.code == "backup_exceeds_event_limit"
    assert not (tmp_path / "limited.sqlite3").exists()


def test_restore_purges_records_beyond_retention(tmp_path):
    state, config = _instance(tmp_path)
    config = replace(config, retention_seconds=60)
    _seed(state, config)
    with sqlite3.connect(state / config.database) as db:
        db.execute("UPDATE events SET admitted_at_ns = ?", (time.time_ns() - 120 * 10**9,))
    created = backup.create(state, config)
    target = tmp_path / "purged.sqlite3"
    result = backup.restore(state, config, created["name"], target=target)
    assert result["purged_events"] == 3
    assert result["purged_reviews"] == 2
    assert _counts(target) == (0, 0)


def test_invalid_names_paths_and_missing_metadata(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    for name in ("../outside.sqlite3", "backup-00000000T000000Z-nothex.sqlite3", "unknown"):
        with pytest.raises(backup.BackupError) as error:
            backup.verify(state, name)
        assert error.value.code == "invalid_backup_name"
    (state / "backups" / (created["name"] + ".json")).unlink()
    listed = backup.list_backups(state, config)
    assert listed[0]["valid"] is False
    stale = state / "backups" / ".interrupted.tmp"
    stale.write_bytes(b"partial")
    old = time.time() - 3600
    os.utime(stale, (old, old))
    backup.create(state, config)
    assert not stale.exists()


def test_restore_rejects_symlink_target(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    target = tmp_path / "real.sqlite3"
    target.write_bytes(b"data")
    link = tmp_path / "link.sqlite3"
    link.symlink_to(target)
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, created["name"], target=link, replace=True)
    assert error.value.code == "restore_target_symlink"
    assert target.read_bytes() == b"data"


def test_restore_rejects_targets_inside_backup_store(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, created["name"],
                       target=state / "backups" / "another.sqlite3")
    assert error.value.code == "restore_target_is_backup"
    assert not (state / "backups" / "another.sqlite3").exists()


def test_restore_cleans_stale_restore_temporaries(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    directory = tmp_path / "restore-dir"
    directory.mkdir()
    stale = directory / ".restored.sqlite3-old12345.restore.tmp"
    stale.write_bytes(b"partial")
    old = time.time() - 3600
    os.utime(stale, (old, old))
    fresh = directory / ".restored.sqlite3-new12345.restore.tmp"
    fresh.write_bytes(b"partial")
    unrelated = directory / ".restored.sqlite3-other-old12345.restore.tmp"
    unrelated.write_bytes(b"unrelated")
    os.utime(unrelated, (old, old))
    backup.restore(state, config, created["name"], target=directory / "restored.sqlite3")
    assert not stale.exists() and fresh.exists() and unrelated.exists()


def test_cli_exposes_backup_list_verify_and_restore(tmp_path, capsys):
    import json

    from sanvic.local_ops.__main__ import main

    state, config = _instance(tmp_path)
    _seed(state, config)
    assert main(["--state-dir", str(state), "backup", "--label", "cli"]) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["label"] == "cli" and created["events"] == 3
    assert main(["--state-dir", str(state), "backups"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed[0]["name"] == created["name"]
    assert main(["--state-dir", str(state), "backup-verify", created["name"]]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True
    target = tmp_path / "cli-restored.sqlite3"
    assert main(["--state-dir", str(state), "restore", created["name"], "--to", str(target)]) == 0
    assert json.loads(capsys.readouterr().out)["restored_events"] == 3
    assert _counts(target) == (3, 2)


def test_restore_rejects_nested_backup_destination(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    nested = state / "backups" / "nested"
    nested.mkdir()
    target = nested / "restored.sqlite3"
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, created["name"], target=target)
    assert error.value.code == "restore_target_is_backup"
    assert not target.exists()


def test_invalid_backup_still_counts_towards_quota(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    directory = state / "backups"
    (directory / (created["name"] + ".json")).unlink()
    (directory / created["name"]).write_bytes(b"x" * (1024 * 1024))
    with pytest.raises(backup.BackupError) as error:
        backup.create(state, replace(config, backup_max_mib=1))
    assert error.value.code == "backup_quota_exceeded"
    assert (directory / created["name"]).exists()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_restore_preserves_database_and_auxiliary_files(tmp_path, suffix):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    database = state / config.database
    before = database.read_bytes()
    sidecar = database.with_name(database.name + suffix)
    sidecar.symlink_to(state / "missing")
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, created["name"], replace=True)
    assert error.value.code == "sqlite_sidecar_present"
    assert database.read_bytes() == before and sidecar.is_symlink()


def test_restore_with_no_replace_does_not_overwrite_new_destination(tmp_path, monkeypatch):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    destination = tmp_path / "restored.sqlite3"
    link = os.link

    def race(source, target):
        destination.write_bytes(b"created concurrently")
        link(source, target)

    monkeypatch.setattr(backup.os, "link", race)
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, created["name"], target=destination)
    assert error.value.code == "restore_target_exists"
    assert destination.read_bytes() == b"created concurrently"


def test_restore_only_replaces_managed_database_and_holds_lease(tmp_path, monkeypatch):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    target = tmp_path / "external.sqlite3"
    target.write_bytes(b"external")
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, created["name"], target=target, replace=True)
    assert error.value.code == "restore_external_replace"
    assert target.read_bytes() == b"external"
    with pytest.raises(backup.BackupError) as error:
        backup.restore(state, config, created["name"], target=access_path(state) / "new.sqlite3")
    assert error.value.code == "restore_target_reserved"

    verify = backup.verify

    def verify_while_stopped(*args):
        with lock(state / "services.lock") as lease:
            assert lease is None
        return verify(*args)

    monkeypatch.setattr(backup, "verify", verify_while_stopped)
    credentials = access_path(state) / "credentials.json"
    before = credentials.read_bytes()
    assert backup.restore(state, config, created["name"], replace=True)["restored_events"] == 3
    assert credentials.read_bytes() == before


def test_verify_rejects_sidecars_and_invalid_metadata_types(tmp_path):
    state, config = _instance(tmp_path)
    _seed(state, config)
    created = backup.create(state, config)
    directory = state / "backups"
    name = created["name"]
    sidecar = directory / (name + "-wal")
    sidecar.write_bytes(b"unexpected auxiliary file")
    with pytest.raises(backup.BackupError) as error:
        backup.verify(state, name)
    assert error.value.code == "sqlite_sidecar_present"
    sidecar.unlink()
    write_json(directory / (name + ".json"), dict(created, events=True))
    with pytest.raises(backup.BackupError) as error:
        backup.verify(state, name)
    assert error.value.code == "backup_invalid_metadata"


def test_backup_checks_actual_snapshot_size_with_active_wal(tmp_path):
    from contextlib import closing

    state, config = _instance(tmp_path)
    _seed(state, config)
    source = state / config.database
    with closing(sqlite3.connect(source)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute("CREATE TABLE filler (payload BLOB)")
        db.execute("INSERT INTO filler VALUES (zeroblob(?))", (2 * 1024 * 1024,))
        db.commit()
        assert source.stat().st_size < 1024 * 1024
        with pytest.raises(backup.BackupError) as error:
            backup.create(state, replace(config, backup_max_mib=1))
        assert error.value.code == "backup_quota_exceeded"
        assert not list((state / "backups").iterdir())
        created = backup.create(state, config)
        assert created["size_bytes"] > 2 * 1024 * 1024
        assert backup.verify(state, created["name"])["valid"]
