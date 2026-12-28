"""Immutable TRAIN schedule, one-write prediction cache and bounded local queue."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time

import cv2
import numpy as np

from .proposals import Engine, MAX_PIXELS, recipe


Gate = Callable[[], None]
MAX_DOCUMENT = 8 * 2**20


def encode(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def digest(value: object) -> str:
    return sha256(encode(value)).hexdigest()


def load_json(data: bytes) -> dict:
    def unique(pairs: list) -> dict:
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate key")
        return result

    doc = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    if type(doc) is not dict:
        raise ValueError("Expected a JSON object")
    encode(doc)  # Reject non-finite numbers and unpaired surrogates.
    return doc


def private_directory(path: Path) -> None:
    s = path.lstat()
    if (path.resolve() != path or not stat.S_ISDIR(s.st_mode)
            or s.st_mode & 0o077 or s.st_uid != os.getuid()):
        raise PermissionError("Expected a private local directory")


def read_file(path: Path, limit: int = MAX_DOCUMENT) -> bytes:
    private_directory(path.parent)
    s = path.lstat()
    if (not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_nlink != 1
            or s.st_mode & 0o077 or not 0 < s.st_size <= limit):
        raise ValueError("Invalid local record")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        if not os.path.samestat(s, os.fstat(f.fileno())):
            raise ValueError("Record changed")
        data = f.read(limit+1)
    if len(data) != s.st_size:
        raise ValueError("Incomplete record")
    return data


def publish(path: Path, payload: bytes, gate: Gate, limit: int = MAX_DOCUMENT) -> None:
    """Local POSIX filesystem. No replacement even if another writer races."""
    gate()
    private_directory(path.parent)
    if not 0 < len(payload) <= limit:
        raise ValueError("Document too large")
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".partial-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        gate()
        os.link(temp, path)
    finally:
        os.unlink(temp)
    directory = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    gate()
    if read_file(path, limit) != payload:
        raise ValueError("Read-back mismatch")


def record(path: Path, value: dict, gate: Gate) -> None:
    publish(path, encode({"data": value, "sha256": digest(value)}), gate)


def read_record(path: Path) -> dict:
    raw = read_file(path)
    envelope = load_json(raw)
    if (set(envelope) != {"sha256", "data"} or type(envelope["data"]) is not dict
            or digest(envelope["data"]) != envelope["sha256"] or encode(envelope) != raw):
        raise ValueError("Damaged record")
    return envelope["data"]


@contextmanager
def exclusive(path: Path) -> Iterator[None]:
    """Advisory process lock. Local Mac/Linux host only."""
    import fcntl
    private_directory(path.parent)
    with os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "r+b") as f:
        s = os.fstat(f.fileno())
        if (not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_nlink != 1
                or s.st_mode & 0o077 or s.st_size != 0):
            raise ValueError("Invalid session lock")
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _check_items(items: list[dict]) -> None:
    if type(items) is not list or not 1 <= len(items) <= 1000:
        raise ValueError("Invalid campaign size")
    pixels, positions, families = set(), set(), {}
    for item in items:
        w, h = item["w"], item["h"]
        if (type(w) is not int or type(h) is not int or not 1 <= min(w, h) <= max(w, h) <= 8192
                or w*h > MAX_PIXELS or type(item["pts"]) is not int
                or not re.fullmatch(r"[1-9]\d*/[1-9]\d*", item["timebase"])
                or not item["code"] or not item["group"] or item["partition"] != "train"
                or any(not re.fullmatch("[0-9a-f]{64}", item[k])
                       for k in ("source", "raw", "bgr", "copy"))):
            raise ValueError("Invalid TRAIN item")
        position = item["source"], item["pts"], item["timebase"]
        if (item["bgr"] in pixels or position in positions
                or families.setdefault(item["source"], item["group"]) != item["group"]):
            raise ValueError("Repeated image or split family")
        positions.add(position)
        pixels.add(item["bgr"])


class Campaign:
    """Trusted host supplies independent rights check, image identities and bytes.

    The private host must also verify ancestry, permission per operation/model,
    operator, expiry, withdrawals and exposure. A digest alone grants no rights.
    """

    def __init__(self, path: Path, batch: str, items: list[dict], scope: str,
                 gate: Gate, photo: Callable[[int], bytes]) -> None:
        gate()
        private_directory(path)
        if (not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", batch)
                or not re.fullmatch("[a-f0-9]{64}", scope)):
            raise ValueError("Invalid campaign or authority commitment")
        _check_items(items)
        self.path, self.gate, self.batch = path, gate, batch
        self._photo = photo
        plan = {"batch": batch, "scope": scope, "items": items, "recipe": recipe(),
                "assisted": True, "partition": "train", "version": 1}
        self.pin = digest(plan)
        self.items = load_json(encode(plan))["items"]
        self._status: dict[int, str] = {}
        self.cancel = threading.Event()
        with exclusive(path / ".setup.lock"):
            manifest = path / "campaign.json"
            if not os.path.lexists(manifest):
                if any(p.name != ".setup.lock" for p in path.iterdir()):
                    raise ValueError("Missing campaign; preserve existing files")
                record(manifest, plan, gate)
            self.check()

    def check(self) -> None:
        self.gate()
        if digest(read_record(self.path / "campaign.json")) != self.pin:
            raise ValueError("Campaign mismatch")
        if os.path.lexists(self.path / "retencion.json"):
            raise PermissionError("Campaign held")

    def item(self, i: int) -> dict:
        if type(i) is not int or not 0 <= i < len(self.items):
            raise ValueError("Invalid position")
        return self.items[i]

    def photo(self, i: int) -> bytes:
        self.check()
        item = self.item(i)
        data = self._photo(i)
        self.check()
        if (type(data) is not bytes or len(data) > 16 * 2**20
                or sha256(data).hexdigest() != item["copy"]
                or not data.startswith(b"\x89PNG\r\n\x1a\n")
                or int.from_bytes(data[16:20], "big") != item["w"]
                or int.from_bytes(data[20:24], "big") != item["h"]):
            raise ValueError("Wrong image version")
        return data

    def frame(self, i: int) -> np.ndarray:
        item = self.item(i)
        data = self.photo(i)
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
        if (frame is None or frame.shape != (item["h"], item["w"], 3)
                or sha256(frame).hexdigest() != item["bgr"]):
            raise ValueError("Pixel mismatch")
        self.check()
        return frame

    def prediction(self, i: int) -> dict | None:
        item = self.item(i)
        path = self.path / f"machine-{i:04}.json"
        if not os.path.lexists(path):
            return None
        value = read_record(path)
        if value["campaign"] != self.pin or value["index"] != i or value["pixels"] != item["bgr"]:
            raise ValueError("Wrong prediction binding")
        return value

    def status(self, i: int) -> str:
        return "ready" if self.prediction(i) is not None else self._status.get(i, "waiting")

    def run(self, factory: Callable[[Gate], Engine], report: Callable[[int, dict], None],
            *, first_only: bool = False) -> None:
        """Resume missing positions. Cancellation is checked between detector calls."""
        def active() -> None:
            self.gate()
            if self.cancel.is_set():
                raise InterruptedError("Queue paused")

        with exclusive(self.path / ".queue.lock"):
            self.check()
            engine = None
            for i, item in enumerate(self.items):
                if self.cancel.is_set() or (i and first_only):
                    return
                self.check()
                if self.prediction(i) is not None:
                    continue
                if any(self.path.glob(f"review-{i:04}-*.json")):
                    raise ValueError("Missing predictions for an existing review")
                self._status[i] = "running"
                try:
                    if engine is None:
                        engine = factory(active)
                    result = engine.predict(self.frame(i), item["bgr"])
                    active()
                except InterruptedError:
                    self._status[i] = "waiting"
                    return
                except (cv2.error, RuntimeError) as error:
                    self.check()
                    self._status[i] = "error"
                    report(i, {"error": type(error).__name__})
                    engine = None
                    continue
                self.check()
                value = {**result, "index": i, "campaign": self.pin, "utc": time.time()}
                record(self.path / f"machine-{i:04}.json", value, active)
                self._status[i] = "ready"
                report(i, value)
