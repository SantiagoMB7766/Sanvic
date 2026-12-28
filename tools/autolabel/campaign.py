"""Immutable TRAIN schedule, one-write prediction cache and bounded local queue."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import threading
import time

import cv2
import numpy as np

from sanvic.detection import Detection
from .proposals import Engine, MAX_PIXELS, MODEL_SPECS, _map, _transform, crops, group_proposals, recipe


Gate = Callable[[], None]
MAX_DOCUMENT = 8 * 2**20
MAX_EXPORT = 16 * 2**20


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


def read_file(path: Path, limit: int = MAX_DOCUMENT, *, repair: bool = True) -> bytes:
    private_directory(path.parent)
    s = path.lstat()
    if (not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid()
            or not (s.st_nlink == 1 or (repair and s.st_nlink == 2))
            or s.st_mode & 0o077 or not 0 < s.st_size <= limit):
        raise ValueError("Invalid local record")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        if not os.path.samestat(s, os.fstat(f.fileno())):
            raise ValueError("Record changed")
        if s.st_nlink == 2:
            # A cooperating publisher holds the temporary inode locked until
            # unlink. After a crash remove only its *matching* temporary name.
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            if os.fstat(f.fileno()).st_nlink == 2:
                matches = [p for p in path.parent.glob(f".partial-{path.name}-*")
                           if os.path.samestat(s, p.lstat())]
                if len(matches) != 1:
                    raise ValueError("Unexpected hard link")
                matches[0].unlink()
            if os.fstat(f.fileno()).st_nlink != 1:
                raise ValueError("Linked record")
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
    import fcntl
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".partial-{path.name}-")
    with os.fdopen(fd, "wb") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            # Serialize withdrawal markers and the final pre-publication check.
            with exclusive(path.parent / ".write.lock", blocking=True):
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


def read_record(path: Path, *, repair: bool = True) -> dict:
    raw = read_file(path, repair=repair)
    envelope = load_json(raw)
    if (set(envelope) != {"sha256", "data"} or type(envelope["data"]) is not dict
            or digest(envelope["data"]) != envelope["sha256"] or encode(envelope) != raw):
        raise ValueError("Damaged record")
    return envelope["data"]


@contextmanager
def exclusive(path: Path, *, blocking: bool = False) -> Iterator[None]:
    """Advisory process lock. Local Mac/Linux host only."""
    import fcntl
    private_directory(path.parent)
    with os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "r+b") as f:
        s = os.fstat(f.fileno())
        if (not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or s.st_nlink != 1
                or s.st_mode & 0o077 or s.st_size != 0):
            raise ValueError("Invalid session lock")
        fcntl.flock(f, fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def check_items(items: list[dict]) -> None:
    if type(items) is not list or not 1 <= len(items) <= 1000:
        raise ValueError("Invalid campaign size")
    pixels, positions, families = set(), set(), {}
    for item in items:
        w, h = item["w"], item["h"]
        if (type(w) is not int or type(h) is not int or not 1 <= min(w, h) <= max(w, h) <= 8192
                or w*h > MAX_PIXELS or type(item["pts"]) is not int
                or not -(2**63) <= item["pts"] < 2**63
                or not re.fullmatch(r"[1-9][0-9]{0,17}/[1-9][0-9]{0,17}", item["timebase"])
                or any(type(item[k]) is not str or not item[k].strip() or not item[k].isprintable()
                       or len(item[k]) > 80 for k in ("code", "group"))
                or item["partition"] != "train"
                or any(not re.fullmatch("[0-9a-f]{64}", item[k])
                       for k in ("source", "raw", "bgr", "copy"))):
            raise ValueError("Invalid TRAIN item")
        position = item["source"], item["pts"]
        family = item["group"], item["timebase"]
        if (item["bgr"] in pixels or position in positions
                or families.setdefault(item["source"], family) != family):
            raise ValueError("Repeated image or split family")
        positions.add(position)
        pixels.add(item["bgr"])


def check_prediction(pin: str, i: int, value: dict, item: dict) -> None:
    """Reconstruct the native boxes, pass boundaries and all reversible groups."""
    w, h = item["w"], item["h"]
    plan = [(model, n, rect) for model in MODEL_SPECS for n, rect in enumerate(crops(h, w))]
    if (value.get("campaign") != pin or type(value.get("index")) is not int
            or value["index"] != i or value.get("pixels") != item["bgr"]
            or type(value.get("predictions")) is not list or type(value.get("passes")) is not list
            or len(value["passes"]) != len(plan) or len(value["predictions"]) > 900
            or any(type(value.get(k)) not in (float, int)
                   or not math.isfinite(value[k]) or value[k] < 0
                   for k in ("ms", "cpu_ms", "utc"))):
        raise ValueError("Wrong prediction binding")
    originals = {}
    for group in value["predictions"]:
        if type(group) is not dict or type(group.get("duplicates")) is not list:
            raise ValueError("Invalid candidate group")
        for p in (group, *group["duplicates"]):
            if (type(p) is not dict or type(p.get("id")) is not str
                    or p["id"] in originals or len(originals) >= 900):
                raise ValueError("Invalid proposal identity")
            originals[p["id"]] = p
    raw = []
    for j, ((model, n, rect), call) in enumerate(zip(plan, value["passes"], strict=True)):
        method = f"Recorte {n}" if n else "Global"
        count, ms = call["count"], call["ms"]
        expected = dict(_transform(model, rect), model=model, method=method, count=count, ms=ms)
        if (type(count) is not int or not 0 <= count <= 50 or type(ms) not in (int, float)
                or not math.isfinite(ms) or ms < 0 or encode(call) != encode(expected)):
            raise ValueError("Wrong pass geometry or budget")
        for _ in range(count):
            name = f"p-{item['bgr'][:16]}-{len(raw)+1:03}"
            p = originals.get(name)
            if (not p or type(p.get("local")) is not list or len(p["local"]) != 4
                    or any(type(x) not in (int, float) for x in p["local"])
                    or type(p.get("score")) not in (float, int)
                    or not float(np.float32(MODEL_SPECS[model][2])) <= p["score"] <= 1):
                raise ValueError("Missing or incompatible original")
            detection = Detection(39, "bottle", p["score"], tuple(p["local"]))
            raw.append({**_map(detection, rect, w, h), "model": model, "method": method,
                        "pass": j, "id": name})
    if len(raw) != len(originals) or encode(group_proposals(raw)) != encode(value["predictions"]):
        raise ValueError("Changed prediction geometry or grouping")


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
        check_items(items)
        self.path, self.gate, self.batch = path, gate, batch
        self._photo = photo
        plan = {"batch": batch, "scope": scope, "items": items, "recipe": recipe(),
                "assisted": True, "partition": "train", "version": 1}
        self.pin = digest(plan)
        self._items = tuple(encode(i) for i in items)
        self._expiry: tuple[float, int, float] | None = None
        self._status: dict[int, str] = {}
        self._verified: dict[int, str] = {}
        self.cancel = threading.Event()
        with exclusive(path / ".setup.lock"):
            manifest = path / "campaign.json"
            if not os.path.lexists(manifest):
                if any(p.name not in (".setup.lock", ".write.lock") for p in path.iterdir()):
                    raise ValueError("Missing campaign; preserve existing files")
                record(manifest, plan, gate)
            self.check()

    def restrict_until(self, expires: int) -> None:
        """Bind the host session deadline before reading or repairing any history."""
        now = time.time()
        if type(expires) is not int or expires <= now or (self._expiry and self._expiry[1] < expires):
            raise PermissionError("Invalid session deadline")
        self._expiry = now, expires, time.monotonic() + (expires - now)

    def access(self) -> None:
        self.gate()
        if self._expiry:
            start, end, stop = self._expiry
            if not start <= time.time() < end or time.monotonic() >= stop:
                raise PermissionError("Session expired")
        if os.path.lexists(self.path / "retencion.json"):
            raise PermissionError("Campaign held")

    def check(self) -> None:
        self.access()
        if digest(read_record(self.path / "campaign.json")) != self.pin:
            raise ValueError("Campaign mismatch")

    @property
    def size(self) -> int:
        return len(self._items)

    @property
    def items(self) -> tuple[dict, ...]:
        return tuple(load_json(item) for item in self._items)

    def item(self, i: int) -> dict:
        if type(i) is not int or not 0 <= i < self.size:
            raise ValueError("Invalid position")
        return load_json(self._items[i])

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
        self.access()
        item = self.item(i)
        path = self.path / f"machine-{i:04}.json"
        if not os.path.lexists(path):
            return None
        value = read_record(path)
        binding = digest(value)
        if i not in self._verified:
            check_prediction(self.pin, i, value, item)
            self._verified[i] = binding
        elif self._verified[i] != binding:
            raise ValueError("Prediction changed")
        self.access()
        return value

    def status(self, i: int) -> str:
        return "ready" if self.prediction(i) is not None else self._status.get(i, "waiting")

    def run(self, factory: Callable[[Gate], Engine], report: Callable[[int, dict], None],
            *, first_only: bool = False, retry: int | None = None) -> None:
        """Resume missing positions. Cancellation is checked between detector calls."""
        if retry is not None and (first_only or self.status(retry) != "error"):
            raise ValueError("Only failed photos may be retried")
        def active() -> None:
            self.access()
            if self.cancel.is_set():
                raise InterruptedError("Queue paused")

        with exclusive(self.path / ".queue.lock"):
            self.check()
            engine = None
            for i, item in enumerate(self.items):
                if retry is not None and i != retry:
                    continue
                if self.cancel.is_set() or (i and first_only):
                    return
                self.check()
                if self.prediction(i) is not None:
                    continue
                if (i in self._verified or any(self.path.glob(f"review-{i:04}-*.json"))
                        or any(self.path.glob(f"ack-{i:04}-*.sha256"))):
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
                check_prediction(self.pin, i, value, item)
                record(self.path / f"machine-{i:04}.json", value, active)
                self._verified[i] = digest(value)
                active()
                self._status[i] = "ready"
                report(i, value)
