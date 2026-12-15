"""EOF regressions with real generated PyAV children and SQLite, no neural model."""

from contextlib import contextmanager
from hashlib import sha256
import io
from itertools import islice
import os
import subprocess
import sys
from time import time

import pytest

from tools import mvp16 as lab
from tools import mvp16_media as media

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX generated lab")

CHILD = r'''
import sys
from tools import mvp16_media as m
mode = sys.argv[1]
if mode in ('decode_error', 'extra_before_ack'):
    original = m.decode
    def decode(path, mapping):
        yield from original(path, mapping)
        if mapping['first'] == 512:
            if mode == 'decode_error':
                raise SystemExit(17)
            sys.stdout.buffer.write(b'bad')
    m.decode = decode
if mode in ('wrong_count', 'wrong_map', 'wrong_digest'):
    original_ack = m.ACK
    class Ack:
        @staticmethod
        def pack(marker, count, binding, digest):
            if count == 88:
                if mode == 'wrong_count': count -= 1
                if mode == 'wrong_map': binding = b'x' * 32
                if mode == 'wrong_digest': digest = b'x' * 32
            return original_ack.pack(marker, count, binding, digest)
    m.ACK = Ack
m.child(600)
if mode == 'exit17': raise SystemExit(17)
if mode == 'trailer':
    sys.stdout.buffer.write(b'!')
    sys.stdout.buffer.flush()
'''


@contextmanager
def child(mode):
    with subprocess.Popen([sys.executable, "-c", CHILD, mode], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            yield proc, media.segments(proc, 600)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)


class Worker:
    recipe = "generated-eof-test-no-model"

    def __init__(self):
        self.calls = []

    def segment(self, mapping, frames, authorize):
        self.calls.append(mapping["first"])
        clocks = []
        for clock, _ in frames:
            authorize()
            clocks.append(list(clock))
        return dict(map=mapping, clocks=clocks, events=[], lost=0)


@pytest.fixture(scope="module")
def video():
    pytest.importorskip("av")
    with media.isolated(600) as (_, stream):
        return next(stream)[0]["original"]


@pytest.mark.parametrize("mode", ["exit17", "trailer", "decode_error", "extra_before_ack",
                                  "wrong_count", "wrong_map", "wrong_digest"])
def test_invalid_last_segment_never_commits_or_pauses_as_complete(tmp_path, monkeypatch, video, mode):
    tmp_path.chmod(0o700)
    monkeypatch.setattr(lab, "isolated", lambda n: child(mode))
    with lab.journal(tmp_path) as db:
        worker = Worker()
        key = lab.grant(db, "owner", video, worker.recipe, 600, time()+60)
        progress = []
        pause = lambda: db.execute("SELECT count(*) FROM parts WHERE job=?", (key,)).fetchone()[0] == 3
        with pytest.raises(ValueError):
            lab.run(db, key, "owner", worker, pause=pause,
                    progress=lambda *args: progress.append(args[-1]))
        parts, _ = lab.history(db, key, "owner")
        assert [p is not None for p in parts] == [True, True, False]
        assert all(media.valid_receipt(p["transport"], p["map"]) for p in parts[:2])
        view = lab.snapshot(db, key, "owner")
        assert view["state"] == "paused" and view["processed"] == 512
        assert progress == [256, 512]
        monkeypatch.setattr(lab, "isolated", media.isolated)
        retry = Worker()
        lab.run(db, key, "owner", retry, resume_revision=0)
        assert retry.calls == [512]
        assert lab.snapshot(db, key, "owner")["state"] == "complete"


def test_final_pause_and_skip_resume_require_clean_terminal(tmp_path, monkeypatch, video):
    tmp_path.chmod(0o700)
    processes = []

    @contextmanager
    def source(n):
        with media.isolated(n) as result:
            processes.append(result[0])
            yield result

    monkeypatch.setattr(lab, "isolated", source)
    with lab.journal(tmp_path) as db:
        worker = Worker()
        key = lab.grant(db, "owner", video, worker.recipe, 600, time()+60)
        pause = lambda: db.execute("SELECT count(*) FROM parts WHERE job=?", (key,)).fetchone()[0] == 3
        lab.run(db, key, "owner", worker, pause=pause)
        assert processes[-1].returncode == 0
        assert lab.snapshot(db, key, "owner")["state"] == "complete"
        retry = Worker()
        lab.run(db, key, "owner", retry, resume_revision=0)
        assert retry.calls == [] and processes[-1].returncode == 0


@pytest.mark.parametrize("consumed", [0, 255])
def test_partial_worker_cannot_supply_a_complete_segment(tmp_path, video, consumed):
    tmp_path.chmod(0o700)

    class Partial(Worker):
        def segment(self, mapping, frames, authorize):
            list(islice(frames, consumed))
            return dict(map=mapping, clocks=[], events=[], lost=0)

    with lab.journal(tmp_path) as db:
        worker = Partial()
        key = lab.grant(db, "owner", video, worker.recipe, 600, time()+60)
        with pytest.raises(ValueError, match="Incomplete worker"):
            lab.run(db, key, "owner", worker)
        assert not db.execute("SELECT * FROM parts").fetchall()


def test_old_checkpoints_without_decoder_receipt_are_not_exposed(tmp_path, video):
    tmp_path.chmod(0o700)
    with lab.journal(tmp_path) as db:
        worker = Worker()
        key = lab.grant(db, "owner", video, worker.recipe, 600, time()+60)
        with media.isolated(600) as (_, stream):
            mapping = next(stream)[0]
        old = dict(map=mapping, clocks=[[i, 1, 25] for i in range(256)], events=[], lost=0)
        db.execute("INSERT INTO parts VALUES(?,?,?,?)",
                   (key, 0, lab.canonical(old), lab.fingerprint([key, 0, old])))
        with pytest.raises(ValueError, match="Unverified old checkpoint"):
            lab.snapshot(db, key, "owner")
        with pytest.raises(ValueError, match="Unverified old checkpoint"):
            lab.run(db, key, "owner", worker)
        assert worker.calls == []


@pytest.mark.parametrize("chunk", [1, 3, 7])
def test_short_pipe_reads_are_completed_without_eating_next_packet(chunk):
    class Short(io.BytesIO):
        def readinto(self, view):
            return super().readinto(view[:chunk])

    stream = Short(b"a" * 76 + b"next")
    assert media._read_exact(stream, 76) == b"a" * 76
    assert stream.read() == b"next"
    with pytest.raises(ValueError, match="Truncated"):
        media._read_exact(Short(b"a" * 75), 76)


def test_receipt_binds_exact_map_count_and_ordered_packet_digest():
    mapping = dict(first=0, pts=["0", "40000000"], original="generated")
    receipt = dict(protocol=media.PROTOCOL, frames=2,
                   map_sha256=media.map_digest(mapping).hex(), packet_sha256=sha256(b"headers").hexdigest())
    assert media.valid_receipt(receipt, mapping)
    for changed in (dict(receipt, frames=True), dict(receipt, frames=1),
                    dict(receipt, packet_sha256="unknown"), dict(receipt, protocol="legacy")):
        assert not media.valid_receipt(changed, mapping)
    assert not media.valid_receipt(receipt, dict(mapping, first=256))
