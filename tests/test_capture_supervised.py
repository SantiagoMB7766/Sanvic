from contextlib import contextmanager
import json
import multiprocessing
import os
from pathlib import Path
import socket
import threading
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from sanvic._capture_process import CaptureFault, CaptureProcess, send_header
from sanvic._capture_supervised import open_supervised
from sanvic.cli import main
from sanvic.sources import CaptureOptions, VideoSource, open_source
from sanvic.synthetic import frames


@contextmanager
def scripted_source(source, seconds):
    """Runs inside the spawned child; the case file is entirely synthetic."""
    plan = Path(source)
    starts = plan.with_suffix(".starts")
    attempt = len(starts.read_text().splitlines()) if starts.exists() else 0
    with starts.open("a") as log:
        log.write(f"{os.getpid()}\n")
    script = json.loads(plan.read_text())[attempt]
    if script.get("open") == "block":
        threading.Event().wait()
    if script.get("open") == "fail":
        raise RuntimeError("private native diagnostics must not be forwarded")

    def samples():
        timestamps = script.get("timestamps")
        for index, action in enumerate(script["frames"]):
            if action == "block":
                threading.Event().wait()
            elif action == "disconnect":
                os._exit(7)
            elif action == "fail":
                raise RuntimeError("unexpected backend interruption")
            elif action == "invalid":
                yield 0.0, np.zeros((2, 2), dtype=np.uint8)
            else:
                timestamp = timestamps[index] if timestamps is not None else index / 25
                yield timestamp, np.full((2, 3, 3), action, dtype=np.uint8)

    try:
        yield VideoSource("synthetic_scripted", samples())
    finally:
        if script.get("close") == "block":
            plan.with_suffix(".closing").touch()
            threading.Event().wait()
        if script.get("close") == "fail":
            raise RuntimeError("simulated failure closing native capture")
        with plan.with_suffix(".released").open("a") as log:
            log.write(f"{os.getpid()}\n")


@pytest.fixture
def case(tmp_path):
    path = tmp_path / "source.json"

    def create(*attempts):
        path.write_text(json.dumps(attempts), encoding="utf-8")
        return str(path)

    yield create
    if path.with_suffix(".starts").exists():
        pids = {int(line) for line in path.with_suffix(".starts").read_text().splitlines()}
        assert not pids & {process.pid for process in multiprocessing.active_children()}


def test_synthetic_source_and_retained_frame_are_compatible():
    with open_source("synthetic", .12) as reference:
        expected = list(reference.frames)
    with open_source("synthetic", .12, supervision=CaptureOptions()) as source:
        actual = list(source.frames)
        assert source.diagnostics.termination == "duration_limit"
    assert source.kind == "synthetic"
    assert source.diagnostics.decoded_frames == 3
    assert [t for t, _ in actual] == [t for t, _ in expected]
    assert all(np.array_equal(a[1], b[1]) for a, b in zip(actual, expected))


def test_offline_supervision_preserves_nonuniform_video_timestamps(case):
    timestamps = [0.0, 0.04, 0.21, 0.24]
    with open_supervised(
        case({"frames": [1, 2, 3, 4], "timestamps": timestamps}),
        1, CaptureOptions(), factory=scripted_source,
    ) as stream:
        assert [timestamp for timestamp, _ in stream.frames] == timestamps


@pytest.mark.parametrize(
    "script,options,error",
    [
        ({"open": "block", "frames": []}, CaptureOptions(open_timeout=1.5), "open_timeout"),
        ({"open": "fail", "frames": []}, CaptureOptions(), "open_failed"),
        ({"frames": ["block"]}, CaptureOptions(read_timeout=.15), "read_timeout"),
        ({"frames": [1], "close": "block"}, CaptureOptions(close_timeout=.2), "close_timeout"),
        ({"frames": [1], "close": "fail"}, CaptureOptions(), "close_failed"),
        ({"frames": ["disconnect"]}, CaptureOptions(), "worker_disconnected"),
        ({"frames": [1]}, CaptureOptions(max_frame_bytes=17), "frame_limit"),
        ({"frames": ["invalid"]}, CaptureOptions(), "invalid_frame"),
    ],
)
def test_failure_codes_and_reaping(case, script, options, error):
    with pytest.raises(CaptureFault, match=f"^Supervised capture: {error}$"):
        with open_supervised(case(script), 5, options, factory=scripted_source) as stream:
            next(stream.frames)


def test_early_exit_releases_source(case):
    path = Path(case({"frames": [1, "block"]}))
    with open_supervised(str(path), 5, CaptureOptions(), factory=scripted_source) as stream:
        next(stream.frames)
    assert path.with_suffix(".starts").read_text() == path.with_suffix(".released").read_text()
    assert list(stream.frames) == []
    assert stream.diagnostics.termination == "consumer_stopped"


def test_consumer_error_survives_close_timeout(case):
    path = case({"frames": [1], "close": "block"})
    with pytest.raises(ValueError, match="consumer failure"):
        with open_supervised(path, 5, CaptureOptions(close_timeout=.15), factory=scripted_source) as stream:
            next(stream.frames)
            raise ValueError("consumer failure")
    assert stream.diagnostics.close_failures == 1


def test_recovery_keeps_live_clock_and_distinguishes_loss(case):
    path = Path(case(
        {"frames": [1, "invalid"]},
        {"frames": [2, "fail"]},
        {"frames": [3]},
    ))
    options = CaptureOptions(simulated_live=True, max_retries=2, backoff_initial=.1)
    with open_supervised(str(path), 15, options, factory=scripted_source) as stream:
        delivered = list(stream.frames)
    assert [int(frame[0, 0, 0]) for _, frame in delivered] == [1, 2, 3]
    assert delivered[0][0] < delivered[1][0] < delivered[2][0]
    d = stream.diagnostics
    assert d.retries == d.failed_reads == len(d.gaps) == 2
    assert d.known_lost_frames == 1 and d.unknown_loss
    assert [gap.known_lost_frames for gap in d.gaps] == [1, 0]
    assert all(gap.unknown_loss for gap in d.gaps)
    assert [(g.start_seconds, g.end_seconds) for g in d.gaps] == [
        (delivered[i][0], delivered[i + 1][0]) for i in range(2)
    ]
    assert path.with_suffix(".starts").read_text() == path.with_suffix(".released").read_text()


def test_open_failure_recovers_only_in_live_mode(case):
    path = case({"open": "fail", "frames": []}, {"frames": [1]})
    options = CaptureOptions(simulated_live=True)
    with open_supervised(path, 10, options, factory=scripted_source) as stream:
        assert len(list(stream.frames)) == 1
    assert stream.diagnostics.open_failures == stream.diagnostics.retries == 1
    assert stream.diagnostics.gaps[0].unknown_loss


@pytest.mark.parametrize("live,retries", [(False, 0), (True, 1)])
def test_retry_limit_and_no_file_reopen(case, live, retries):
    path = Path(case({"frames": ["fail"]}, {"frames": ["fail"]}))
    options = CaptureOptions(simulated_live=live, max_retries=1)
    with pytest.raises(CaptureFault, match="read_failed"):
        with open_supervised(str(path), 10, options, factory=scripted_source) as stream:
            next(stream.frames)
    assert stream.diagnostics.retries == retries
    assert len(path.with_suffix(".starts").read_text().splitlines()) == 1 + retries
    assert stream.diagnostics.state == "offline"
    if live:
        assert stream.diagnostics.gaps[-1].end_seconds is None


@pytest.mark.parametrize("action,read_failures", [("block", 0), ("fail", 1)])
def test_cancellation_of_read_or_backoff(case, action, read_failures):
    path = case({"frames": [action]})
    cancel = threading.Event()
    options = CaptureOptions(simulated_live=True, backoff_initial=3, backoff_max=3)
    with open_supervised(path, 10, options, cancel, factory=scripted_source) as stream:
        timer = threading.Timer(.5, cancel.set)
        timer.start()
        try:
            assert list(stream.frames) == []
        finally:
            timer.cancel()
            timer.join()
    assert stream.diagnostics.termination == "cancelled"
    assert stream.diagnostics.failed_reads == read_failures
    assert stream.diagnostics.retries == 0


def test_pre_cancel_does_not_open_worker(case):
    cancel = threading.Event()
    cancel.set()
    path = Path(case({"frames": [1]}))
    with pytest.raises(CaptureFault, match="cancelled"):
        with open_supervised(str(path), 10, CaptureOptions(), cancel, factory=scripted_source):
            pytest.fail("cancelled source opened")
    assert not path.with_suffix(".starts").exists()


def _cancel_after_marker(cancel, marker):
    for _ in range(500):
        if marker.exists():
            break
        cancel.wait(.01)
    cancel.set()


def test_cancel_open(case):
    cancel = threading.Event()
    path = Path(case({"open": "block", "frames": []}))
    thread = threading.Thread(target=_cancel_after_marker, args=(cancel, path.with_suffix(".starts")))
    thread.start()
    try:
        with pytest.raises(CaptureFault, match="cancelled"):
            with open_supervised(str(path), 10, CaptureOptions(), cancel, factory=scripted_source):
                pytest.fail("blocked opening completed")
    finally:
        thread.join()
    assert path.with_suffix(".starts").exists()


def test_cancel_close(case):
    cancel = threading.Event()
    path = Path(case({"frames": [1], "close": "block"}))
    thread = threading.Thread(target=_cancel_after_marker, args=(cancel, path.with_suffix(".closing")))
    with open_supervised(str(path), 10, CaptureOptions(), cancel, factory=scripted_source) as stream:
        next(stream.frames)
        thread.start()
    thread.join()
    assert path.with_suffix(".closing").exists()
    assert stream.diagnostics.termination == "cancelled"
    assert stream.diagnostics.close_failures == 0


def test_recovery_budget_stops_during_backoff(case):
    path = Path(case({"frames": ["fail"]}))
    options = CaptureOptions(
        simulated_live=True, backoff_initial=.5, recovery_timeout=.1,
    )
    with pytest.raises(CaptureFault, match="recovery_timeout"):
        with open_supervised(str(path), 10, options, factory=scripted_source) as stream:
            next(stream.frames)
    assert stream.diagnostics.retries == 0
    assert stream.diagnostics.error_counts == {"read_failed": 1, "recovery_timeout": 1}
    assert stream.diagnostics.gaps[-1].end_seconds is None


def test_cli_consumer_keeps_jsonl_indexes_and_accepts_diagnostics(monkeypatch, tmp_path, capsys):
    class TestDetector:
        def __init__(self, path, settings):
            pass

        def detect(self, frame):
            return ()

        def metadata(self):
            return {}

    monkeypatch.setattr("sanvic.cli.YoloXDetector", TestDetector)
    exports = []
    for mode in ("direct", "supervised"):
        output = tmp_path / f"{mode}.jsonl"
        monkeypatch.setattr("sys.argv", [
            "sanvic", "--seconds", ".12", "--model", "fake", "--idle-fps", "25",
            "--active-fps", "25", "--detection-fps", "25", "--objects-jsonl",
            str(output), "--session-id", "synthetic",
        ])
        if mode == "supervised":
            def opt_in(source, seconds):
                return open_source(source, seconds, supervision=CaptureOptions())

            monkeypatch.setattr("sanvic.cli.open_source", opt_in)
        main()
        report = json.loads(capsys.readouterr().out)
        assert report["input_frames"] == report["object_export"]["records"] == 3
        if mode == "supervised":
            assert report["capture"]["state"] == "stopped"
        exports.append(output.read_bytes())
    assert exports[0] == exports[1]
    assert [
        row["frame_index"]
        for line in exports[1].splitlines()
        if (row := json.loads(line))["kind"] == "frame"
    ] == [0, 1, 2]


def send_bad_message(channel, payload, block):
    assert channel.recv(1) == b"N"
    channel.sendall(payload)
    if block:
        threading.Event().wait()


def test_ready_bytes_bypass_selector_but_still_need_to_meet_deadline(monkeypatch):
    client, peer = socket.socketpair()
    with client, peer:
        worker = CaptureProcess.__new__(CaptureProcess)
        worker.channel = client
        worker.channel.setblocking(False)
        worker.selector = Mock()
        peer.sendall(b"ok")
        # The complete message arrives before checking its completion time.
        monkeypatch.setattr("sanvic._capture_process.time.monotonic", iter([0, 0, 2]).__next__)
        with pytest.raises(CaptureFault, match="timeout"):
            worker.receive(2, 1, None)
        worker.selector.select.assert_not_called()


def send_partial_frame(channel, factory, source, seconds, limit):
    send_header(channel, kind="opened", source_kind="synthetic", backend=None, fps=None, declared=None)
    assert channel.recv(1) == b"N"
    send_header(channel, kind="frame", timestamp=0, width=3, height=2, timestamp_quality="synthetic")
    channel.sendall(b"\x00")
    if source == "synthetic_stop_sign":
        threading.Event().wait()


@pytest.mark.parametrize(
    "source,error", [("synthetic", "incomplete_message"), ("synthetic_stop_sign", "read_timeout")]
)
def test_incomplete_frame_is_not_delivered(monkeypatch, source, error):
    monkeypatch.setattr("sanvic._capture_supervised._worker", send_partial_frame)
    with pytest.raises(CaptureFault, match=error):
        with open_source(source, 1, supervision=CaptureOptions(read_timeout=.25)) as stream:
            next(stream.frames)
    assert stream.diagnostics.decoded_frames == 0
    assert stream.diagnostics.failed_reads == 1
    assert stream.diagnostics.unknown_loss


@pytest.mark.parametrize(
    "payload,block,error",
    [
        (b"\x00\x00", True, "timeout"),
        ((5000).to_bytes(4, "big"), False, "invalid_message"),
        ((2).to_bytes(4, "big") + b"[]", False, "invalid_message"),
        ((8).to_bytes(4, "big") + b"{", False, "incomplete_message"),
    ],
)
def test_partial_headers_and_invalid_metadata(payload, block, error):
    import time
    worker = CaptureProcess(send_bad_message, (payload, block))
    try:
        deadline = time.monotonic() + 2
        worker.request(b"N", deadline, None)
        with pytest.raises(CaptureFault, match=error):
            worker.header(deadline, None)
    finally:
        worker.abort()


def test_truncated_avi_retains_partial_diagnostics(tmp_path):
    path = tmp_path / "synthetic.avi"
    source_frames = list(frames(1))
    image = source_frames[0][1]
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 25, image.shape[1::-1])
    assert writer.isOpened()
    try:
        for _, frame in source_frames:
            writer.write(frame)
    finally:
        writer.release()
    data = path.read_bytes()
    path.write_bytes(data[:len(data) // 2])
    with open_source(str(path), 1) as baseline:
        original = list(baseline.frames)
        expected = baseline.diagnostics.termination
    with open_source(str(path), 1, supervision=CaptureOptions()) as supervised:
        replay = list(supervised.frames)
    assert 0 < len(replay) == len(original) < 25
    assert [t for t, _ in replay] == [t for t, _ in original]
    assert supervised.diagnostics.termination == expected
    assert supervised.diagnostics.retries == 0
    if expected in ("possible_truncation", "eof_or_decode_failure"):
        assert supervised.diagnostics.unknown_loss
