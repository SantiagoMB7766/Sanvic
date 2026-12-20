from dataclasses import asdict
import json
import re
from types import SimpleNamespace

import os

import pytest

pytest.importorskip("fastapi")

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX supervisor: uid, permissions and locks")

from sanvic.local_ops import diagnostic
from sanvic.local_ops.config import Config, private_directory, write_json


def test_export_uses_only_permitted_fields(tmp_path, monkeypatch):
    state = private_directory(tmp_path / "private-instance")
    write_json(state / "config.json", asdict(Config()))
    secret = "bearer-password-person-private-path-123"
    write_json(state / "update-history.json", {
        "format": 1, "entries": [{"outcome": "rolled_back", "from_version": "1.2.0",
                                  "to_version": secret, "output": secret}],
    })
    monkeypatch.setattr(diagnostic.services, "diagnose", lambda *args, **kwargs: {
        "phase": "running", "services": {
            "backend": {"http_healthy": True, "managed_pid": 1234, "resources": {"rss_kib": 100}},
            "frontend": {"http_healthy": False, "body": secret},
        },
        "recent_events": [
            {"level": "warning", "code": "watchdog_unhealthy", "detail": secret},
            {"level": "warning", "code": secret}, {"level": "info", "code": "ready"},
        ],
        "versions": {"sanvic-edge": "0.1.0a1", "python": secret, "path": str(state)},
        "database": {"status": "ok", "bytes": 32768, "event": secret},
        "sqlite_diagnostic_version": "3.53.1",
    })
    monkeypatch.setattr(diagnostic.backup, "list_backups", lambda _: [
        {"valid": True, "name": secret, "label": secret, "sha256": secret}, {"valid": False},
    ])
    free_bytes = 92_612_341_760  # The legitimate disk metric contains the PID's digits.
    monkeypatch.setattr(diagnostic.shutil, "disk_usage", lambda _: SimpleNamespace(
        total=154_993_672_192, free=free_bytes,
    ))
    target = tmp_path / "report.json"
    assert diagnostic.main(["--state-dir", str(state), "--output", str(target)]) == 0
    text = target.read_text()
    report = json.loads(text)
    assert secret not in text and str(state) not in text and '"managed_pid"' not in text
    assert not re.search(r"\b1234\b", text)
    assert report["system"]["filesystem_free_bytes"] == free_bytes
    assert "sha256" not in text and "body" not in text and "event" not in report["sqlite"]
    assert report["recent_technical_errors"] == {"watchdog_unhealthy": 1}
    assert report["updates"]["entries"] == [
        {"outcome": "rolled_back", "from_version": "1.2.0", "to_version": None},
    ]
    assert report["backups"] == {"status": "metadata_only", "metadata_ok": 1, "invalid": 1}
    assert report["services"]["backend"]["resources"]["rss_kib"] == 100
    assert report["installed_runtime"]["sanvic-edge"] == "0.1.0a1"
    assert target.stat().st_mode & 0o777 == 0o600


def test_export_stopped_refuses_to_replace_file(tmp_path):
    state = private_directory(tmp_path / "instance")
    write_json(state / "config.json", asdict(Config()))
    target = tmp_path / "report.json"
    args = ["--state-dir", str(state), "--output", str(target)]
    assert diagnostic.main(args) == 0
    before = target.read_bytes()
    report = json.loads(before)
    assert report["phase"] == "stopped"
    assert report["sqlite"]["quick_check_status"] == "missing"
    assert report["updates"]["status"] == "not_available"
    assert diagnostic.main(args) == 1
    assert target.read_bytes() == before
