from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

pytest.importorskip("fastapi")

from sanvic.alerts import decode_event
from sanvic.backend.config import Settings
from sanvic.backend.storage import Repository
from sanvic.local_ops import backup
from sanvic.local_ops.config import Config, access_path, private_directory, write_json
from sanvic.synthetic_alerts import synthetic_events


def test_age_recovery_rotation_migration_and_rejection(tmp_path):
    executable = os.environ.get("SANVIC_TEST_AGE")
    digest = os.environ.get("SANVIC_TEST_AGE_SHA256")
    if not executable or not digest:
        pytest.skip("explicit verified age v1.4.0 binary required")
    binary = Path(executable)
    keygen = binary.with_name("age-keygen")

    def generate(label):
        identity = tmp_path / label
        subprocess.run([keygen, "-pq=false", "-o", identity], check=True, capture_output=True)
        recipient = subprocess.check_output([keygen, "-y", identity], stderr=subprocess.DEVNULL, text=True).strip()
        return identity, recipient

    state = private_directory(tmp_path / "synthetic")
    config = Config()
    write_json(state / "config.json", asdict(config))
    access = private_directory(state / "access-0123456789abcdef")
    write_json(access / "credentials.json", [])
    write_json(state / "access.json", access.name)
    repository = Repository(Settings(state / config.database, access_path(state) / "credentials.json"))
    repository.initialize()
    repository.submit(decode_event(next(synthetic_events(1))))
    expired = Repository(Settings(state / config.database, access_path(state) / "credentials.json"),
                         clock_ns=lambda: 1)
    expired.submit(decode_event(next(synthetic_events(1, session_id="synthetic-expired"))))

    def call(*args, expected=0):
        result = subprocess.run(
            [sys.executable, "-m", "sanvic.local_ops.encrypted_backup", "--state-dir", str(state),
             "--age", executable, "--age-sha256", digest, *map(str, args)],
            text=True, capture_output=True, timeout=20,
        )
        assert result.returncode == expected, result.stderr
        assert "AGE-SECRET-KEY" not in result.stdout + result.stderr
        return json.loads(result.stdout) if expected == 0 else None

    operational, public_operational = generate("operational")
    recovery, public_recovery = generate("recovery")
    new_operational, new_public_operational = generate("new-operational")
    new_recovery, new_public_recovery = generate("new-recovery")
    recipients = ("--recipient", public_operational, public_recovery)
    name = call("create", *recipients)["name"]
    call("verify", name, "--identity", operational)
    operational.unlink()
    call("verify", name, "--identity", new_operational, expected=1)
    target = tmp_path / "restored.sqlite3"
    result = call("restore", name, "--identity", recovery, "--to", target)
    assert (result["restored_events"], result["purged_events"]) == (1, 1)
    before = target.read_bytes()
    call("restore", name, "--identity", recovery, "--to", target, expected=1)
    assert target.read_bytes() == before and target.stat().st_mode & 0o777 == 0o600
    call("restore", name, "--identity", recovery, "--to", state / "other.sqlite3", expected=1)

    rotated = call("create", "--recipient", new_public_operational, new_public_recovery)["name"]
    call("verify", rotated, "--identity", new_recovery)
    call("verify", rotated, "--identity", recovery, expected=1)
    call("verify", name, "--identity", recovery)
    clear = backup.create(state, config)["name"]
    migrated = call("migrate", clear, "--recipient", new_public_operational, new_public_recovery)["name"]
    call("verify", migrated, "--identity", new_recovery)
    assert backup.verify(state, clear)["events"] == 2
    store = state / "encrypted-backups"
    ciphertext = store / name
    data = ciphertext.read_bytes()
    renamed = store / ("backup-20200101T000000Z-" + name.split("-", 2)[2])
    ciphertext.rename(renamed)
    assert any(row.get("retention_due") for row in call("list")["encrypted"])
    call("verify", renamed.name, "--identity", recovery, expected=1)
    renamed.rename(ciphertext)
    for modified in (data[:-1], data[:-1] + bytes([data[-1] ^ 1])):
        ciphertext.write_bytes(modified)
        call("restore", name, "--identity", recovery, "--to", tmp_path / "failed.sqlite3", expected=1)
        assert not (tmp_path / "failed.sqlite3").exists()
        assert not list(store.glob("stage-*"))
    ciphertext.write_bytes(data)
    orphan = private_directory(store / "stage-orphaned")
    (orphan / "sanvic-age-v1.stage").touch()
    (orphan / "snapshot.tar").write_bytes(b"synthetic abandoned staging")
    call("list")
    assert not orphan.exists()
    quota = store / "unrecognised"
    with quota.open("wb") as stream:
        stream.truncate(config.backup_max_mib * 1024**2)
    call("create", *recipients, expected=1)
    assert quota.exists()
    quota.unlink()
    write_json(state / "config.json", asdict(replace(config, backup_keep=1)))
    call("create", *recipients, expected=1)
    assert call("list")["plaintext"] == 1
    assert len(list(store.glob("*.age"))) == 3
