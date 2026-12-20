from hashlib import sha256
import json
import sqlite3
from types import SimpleNamespace

import os

import pytest

pytest.importorskip("fastapi")

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX supervisor: uid, permissions and locks")

from sanvic.local_ops import update
from sanvic.local_ops.config import Config, OperationError, private_directory, write_json
from sanvic.local_ops.frontend_release import selection


@pytest.fixture
def release(tmp_path, monkeypatch):
    state = private_directory(tmp_path / "state")
    config = Config()
    (state / config.database).touch(mode=0o600)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_bytes(b"Sanvic")
    monkeypatch.setattr(update, "_compatibility", lambda *_: {"sqlite_schema": 1})
    monkeypatch.setattr(update.install, "_step", lambda *args, **kwargs: "")
    artifact = tmp_path / "artifact"
    pin = update.prepare(state, config, dist, artifact, "1.2.3")
    return state, config, artifact, pin


@pytest.mark.parametrize(("defect", "message"), [
    ("version", "compatible"), ("space", "Espacio"), ("dependencies", "pip check"),
    ("asset", "presupuesto"), ("pin", "huella"),
])
def test_invalid_candidate_does_not_change_selection(release, monkeypatch, defect, message):
    state, config, artifact, pin = release
    if defect == "version":
        monkeypatch.setattr(update, "_compatibility", lambda *_: {"sqlite_schema": 2})
    elif defect == "space":
        monkeypatch.setattr(update.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    elif defect == "dependencies":
        def dependency_error(*args, **kwargs):
            raise OperationError("pip check failed")

        monkeypatch.setattr(update.install, "_step", dependency_error)
    elif defect == "asset":
        (artifact / "dist/index.html").write_bytes(b"changed")
    else:
        pin = "f" * 64
    with pytest.raises(OperationError, match=message):
        update._stage(state, config, artifact, pin)
    assert selection(state)["active"] is None


def test_prepare_refuses_output_inside_input_build(release):
    state, config, artifact, _ = release
    dist = artifact / "dist"
    nested = dist / "nested"
    with pytest.raises(OperationError, match="fuera del build"):
        update.prepare(state, config, dist, nested, "1.2.4")
    assert not nested.exists()


def test_activation_failure_and_recovery_keep_new_database_writes(release, monkeypatch):
    state, config, artifact, pin = release
    target = update._stage(state, config, artifact, pin)
    with sqlite3.connect(state / config.database) as db:
        db.execute("CREATE TABLE persisted (value)")
        db.execute("INSERT INTO persisted VALUES (1)")
    monkeypatch.setattr(update.services, "installed_runtime", lambda _: {"versions": {"sanvic-edge": "0.1.0a1"}})
    monkeypatch.setattr(update.services, "running", lambda _: True)
    starts = []
    stops = []
    monkeypatch.setattr(update.services, "stop", lambda _: stops.append(True))
    monkeypatch.setattr(update.backup, "create", lambda *args, **kwargs: {"name": "snapshot"})
    monkeypatch.setattr(update.backup, "verify", lambda *args: {"valid": True})

    def start(_):
        starts.append(selection(state)["active"])
        if len(starts) == 1:
            with sqlite3.connect(state / config.database) as db:
                db.execute("INSERT INTO persisted VALUES (2)")
            raise OperationError("candidate failed")

    monkeypatch.setattr(update.services, "start", start)
    with pytest.raises(OperationError, match="candidate failed"):
        update._activate(state, config, selection(state), target, "activated")
    assert starts == [target, None] and len(stops) == 2
    assert selection(state)["entries"][-1]["outcome"] == "rolled_back"
    with sqlite3.connect(state / config.database) as db:
        assert db.execute("SELECT value FROM persisted").fetchall() == [(1,), (2,)]


def test_restart_after_interruption_restores_selection_not_data(release, monkeypatch):
    state, config, artifact, pin = release
    target = update._stage(state, config, artifact, pin)
    current = selection(state)
    current["active"] = target
    current["pending"] = {"original": None, "previous": None, "was_running": False,
                          "from_version": "0.1.0a1", "to_version": "1.2.3"}
    write_json(state / update.FILE, current)
    monkeypatch.setattr(update.services, "stop", lambda _: None)
    assert update.recover(state, selection(state))["outcome"] == "interrupted"
    assert selection(state)["active"] is None and selection(state)["pending"] is None


def test_full_selection_can_activate_and_roll_back(release, monkeypatch):
    state, config, artifact, pin = release
    target = update._stage(state, config, artifact, pin)
    dist = state / "frontend/dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_bytes(b"Original")
    assert target["index_sha256"] == sha256(b"Sanvic").hexdigest()
    monkeypatch.setattr(update.services, "installed_runtime", lambda _: {"versions": {"sanvic-edge": "0.1.0a1"}})
    for action in ("start", "stop", "running", "healthy"):
        monkeypatch.setattr(update.services, action, lambda *args, **kwargs: True)
    monkeypatch.setattr(update.services, "request", lambda *args, **kwargs: (
        200, ((update.active_dist(state) or dist) / "index.html").read_bytes(),
    ))
    monkeypatch.setattr(update.backup, "create", lambda *args, **kwargs: {"name": "snapshot"})
    monkeypatch.setattr(update.backup, "verify", lambda *args: {"valid": True})
    assert update._activate(state, config, selection(state), target, "activated")["outcome"] == "activated"
    current = selection(state)
    assert current["active"] == target
    assert update._activate(state, config, current, current["previous"], "rolled_back")["outcome"] == "rolled_back"
    assert selection(state)["active"] is None
    assert json.loads((state / update.FILE).read_text())["entries"][0]["to_version"] == "1.2.3"
