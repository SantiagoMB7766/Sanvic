from hashlib import sha256
from io import BytesIO
import json
import subprocess
from types import SimpleNamespace

import pytest

from tools import detector_soak_pair as pair
from test_detector_soak_summary import profile


def test_preparation_is_opt_in_and_never_replaces_files(tmp_path, monkeypatch):
    payload = b"local fixture"
    adapter = SimpleNamespace(
        MODEL_SIZE_BYTES=len(payload), MODEL_SHA256=sha256(payload).hexdigest()
    )
    path = tmp_path / "model.onnx"
    calls = []

    def download(url, timeout):
        calls.append(url)
        return BytesIO(payload)

    monkeypatch.setattr(pair, "urlopen", download)
    with pytest.raises(ValueError):
        pair._prepare(path, "yolox", adapter, False)
    assert not calls and not path.exists()
    pair._prepare(path, "yolox", adapter, True)
    pair._prepare(path, "yolox", adapter, True)
    assert path.read_bytes() == payload and len(calls) == 1
    assert calls[0].endswith(
        "/object_detection_yolox/object_detection_yolox_2022nov.onnx"
    )
    path.write_bytes(b"other")
    with pytest.raises(ValueError):
        pair._prepare(path, "yolox", adapter, True)
    assert path.read_bytes() == b"other" and len(calls) == 1


@pytest.mark.parametrize("data", [b"x", b"bad", b"good"])
def test_bad_download_never_published(tmp_path, monkeypatch, data):
    adapter = SimpleNamespace(
        MODEL_SIZE_BYTES=3, MODEL_SHA256=sha256(b"goo").hexdigest()
    )
    monkeypatch.setattr(pair, "urlopen", lambda *a, **k: BytesIO(data))
    with pytest.raises(ValueError):
        pair._prepare(tmp_path / "local.onnx", "nanodet", adapter, True)
    assert not list(tmp_path.iterdir())


@pytest.fixture
def lab(tmp_path, monkeypatch):
    revision = dict(sha="1" * 40, tracked_changes=False, untracked_files=False)
    monkeypatch.setattr(pair, "_ROOT", tmp_path)
    monkeypatch.setattr(pair, "checkout_revision", lambda: revision.copy())
    monkeypatch.setattr(pair, "_prepare", lambda *a: None)
    return revision


def report_for(name, blocks, cycles):
    adapter = pair.detection if name == "yolox-s" else pair.nanodet
    data = profile(adapter, retention=16)
    n = 3 * cycles
    data.update(cycles_per_block=cycles, forwards=n * blocks, rate_limited=n * blocks)
    row = data["blocks"][0]
    data["blocks"] = [
        dict(
            row,
            block=i,
            forwards=n,
            rate_limited=n,
            retained=min((i + 1) * n, 16),
            evicted=max((i + 1) * n - 16, 0),
        )
        for i in range(blocks)
    ]
    return data


@pytest.mark.parametrize("extended", [True, False])
def test_order_budgets_and_private_summary(lab, tmp_path, monkeypatch, extended):
    calls = []

    def run(name, model, report, blocks, cycles):
        calls.append((name, blocks, cycles))
        return report_for(name, blocks, cycles)

    monkeypatch.setattr(pair, "_run", run)
    folder = pair.run_pair(fetch=False, extended=extended)
    expected = [("yolox-s", 3, 2), ("nanodet", 3, 2)]
    if extended:
        expected.extend([("yolox-s", 60, 20), ("nanodet", 60, 20)])
    assert calls == expected
    summary = (
        folder / ("summary-60.json" if extended else "summary-3.json")
    ).read_text()
    assert str(tmp_path) not in summary
    assert json.loads(summary)["results"][0]["forwards"] == (3600 if extended else 18)
    assert folder != pair.run_pair(fetch=False, extended=False)


def test_dirty_checkout_denied_before_preparation(lab, monkeypatch):
    lab["tracked_changes"] = True
    monkeypatch.setattr(pair, "_prepare", lambda *a: pytest.fail("unexpected download"))
    with pytest.raises(ValueError):
        pair.run_pair(fetch=True, extended=True)


@pytest.mark.parametrize("case", ["timeout", "failure", "revision", "drift", "memory"])
def test_no_extended_run_after_failed_smoke(lab, tmp_path, monkeypatch, case):
    calls = []

    def run(name, model, report, blocks, cycles):
        calls.append(blocks)
        if case == "timeout":
            raise subprocess.TimeoutExpired("test", 180)
        if case == "failure":
            raise subprocess.CalledProcessError(2, "test")
        data = report_for(name, blocks, cycles)
        if case == "revision":
            data["revision"]["sha"] = "2" * 40
        elif case == "drift":
            data["blocks"][1].update(matches_first=False, output_sha256="b" * 64)
            data["deterministic_outputs"] = False
        else:
            data["memory_before_load"]["status"] = "unavailable"
            data["memory_available"] = False
        return data

    monkeypatch.setattr(pair, "_run", run)
    with pytest.raises((ValueError, subprocess.SubprocessError)):
        pair.run_pair(fetch=False, extended=True)
    assert calls and set(calls) == {3}
    assert not list(tmp_path.rglob("summary*.json"))


def test_publish_race_preserves_other_file(tmp_path, monkeypatch):
    payload = b"approved"
    adapter = SimpleNamespace(
        MODEL_SIZE_BYTES=len(payload), MODEL_SHA256=sha256(payload).hexdigest()
    )
    target = tmp_path / "model.onnx"

    def download(*args, **kwargs):
        target.write_bytes(b"other")
        return BytesIO(payload)

    monkeypatch.setattr(pair, "urlopen", download)
    with pytest.raises(FileExistsError):
        pair._prepare(target, "nanodet", adapter, True)
    assert target.read_bytes() == b"other"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("blocks,cycles,seconds", [(3, 2, 180), (60, 20, 2700)])
def test_child_limits_and_paths_with_spaces(
    tmp_path, monkeypatch, blocks, cycles, seconds
):
    model = tmp_path / "a b.onnx"
    report = tmp_path / "a b.json"

    def child(cmd, **kwargs):
        assert cmd[:3] == [pair.sys.executable, "-m", "tools.detector_soak"]
        assert cmd[cmd.index("--model") + 1] == str(model)
        assert cmd[cmd.index("--report") + 1] == str(report)
        assert kwargs["timeout"] == seconds and kwargs["check"]
        assert kwargs["env"]["OMP_NUM_THREADS"] == "1"
        assert not kwargs.get("shell")
        raise subprocess.TimeoutExpired(cmd, seconds)

    monkeypatch.setattr(pair.subprocess, "run", child)
    with pytest.raises(subprocess.TimeoutExpired):
        pair._run("nanodet", model, report, blocks, cycles)
