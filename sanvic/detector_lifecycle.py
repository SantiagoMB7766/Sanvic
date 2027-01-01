"""Opt-in local detector with a revocation barrier at receipt commit.

The custodian owns both locations and a reliable clock. Keep the witness outside
the replaceable host/backup. Never roll it back with the journal. This is a
local commit boundary, not a grant for subsequent HTTP or file publication.
"""

from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from typing import Callable, Iterator

import cv2
import numpy as np

from . import coreml_detector, detection, nanodet
from .corpus_media import _hash_stream
from .detection import Detection, DetectionSettings, ObjectDetector


_EXPORTS = {detection.MODEL_ID: detection, nanodet.MODEL_ID: nanodet}
_LIMIT = 4096
_BUNDLE_LIMIT = 64 * 1024 * 1024
_VERIFY_CHUNK = 256 * 1024


def _recheck_model(path: Path, size: int, expected: str) -> None:
    """Re-read every byte after inference. Only the native loader needs a full copy."""
    path = Path(path)
    if not path.is_file():
        raise ValueError("Expected an existing local ONNX model file")
    with path.open("rb", buffering=0) as handle:
        actual = _hash_stream(handle, size, bytearray(_VERIFY_CHUNK))
    if actual != (size, expected):
        raise ValueError("Model size/SHA-256 mismatch; use the documented export")


def _stored_digest(db: sqlite3.Connection, rowid: int, size: int) -> str:
    """Read an existing delivery inside the transaction that checked its size and type."""
    if not hasattr(db, "blobopen"):  # Python 3.10: retain the original one-BLOB read.
        raw, = db.execute("SELECT payload FROM local_delivery WHERE rowid=?", (rowid,)).fetchone()
        return hashlib.sha256(raw).hexdigest()
    digest = hashlib.sha256()
    with db.blobopen("local_delivery", "payload", rowid, readonly=True) as blob:
        if len(blob) != size:
            raise PermissionError("Invalid local delivery size")
        for _ in range(0, size, _VERIFY_CHUNK):
            digest.update(blob.read(_VERIFY_CHUNK))
    return digest.hexdigest()


def _encode(value: object) -> str:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _seal(value: object) -> str:
    return hashlib.sha256(_encode(value).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Candidate:
    model_id: str
    settings: DetectionSettings = DetectionSettings()
    max_forward_ns: int | None = None
    coreml: coreml_detector.Program | None = None
    frame_plan: str | None = None
    parallel_threads: int = 1
    overlap: bool = False
    overlap_delivery: bool = False
    parallel_recovery: bool = False

    def __post_init__(self) -> None:
        if self.model_id not in _EXPORTS or type(self.settings) is not DetectionSettings:
            raise ValueError("Unsupported detector profile")
        if self.coreml is not None and (
            type(self.coreml) is not coreml_detector.Program or self.model_id != detection.MODEL_ID
        ):
            raise ValueError("Unsupported Core ML export")
        if self.frame_plan is not None and (
            self.coreml is None or type(self.frame_plan) is not str
            or not re.fullmatch("[a-f0-9]{64}", self.frame_plan)
        ):
            raise ValueError("Invalid frame publication plan")
        if type(self.overlap) is not bool or (self.overlap and self.coreml is None):
            raise ValueError("Overlap requires experimental Core ML")
        if type(self.overlap_delivery) is not bool or (
            self.overlap_delivery and (not self.overlap or self.frame_plan is None)
        ):
            raise ValueError("Concurrent delivery requires an overlapping frame plan")
        if type(self.parallel_recovery) is not bool or (self.parallel_recovery and not self.overlap_delivery):
            raise ValueError("Parallel recovery requires concurrent delivery")
        if (type(self.parallel_threads) is not int or not 1 <= self.parallel_threads <= 8
                or (self.parallel_threads != 1 and (self.coreml is not None
                                                   or self.model_id != detection.MODEL_ID))):
            raise ValueError("Unsupported parallel benchmark")
        if self.max_forward_ns is not None and (
            type(self.max_forward_ns) is not int or not 0 < self.max_forward_ns < 2**63
        ):
            raise ValueError("Invalid forward budget")

    @property
    def model(self) -> str:
        return _EXPORTS[self.model_id].MODEL_SHA256

    @property
    def recipe(self) -> str:
        # Preserve the exact historical CPU preimage. Never serialize package bytes.
        config = dict(model_id=self.model_id, settings=asdict(self.settings),
                      max_forward_ns=self.max_forward_ns)
        backend = "offline-opencv-cpu/v1"
        if self.coreml is not None:
            backend = "offline-ort-coreml/v1"
            config["program"] = self.coreml.identity()
            config["frame_plan"] = self.frame_plan
            if self.overlap:
                config["schedule"] = "bounded-archive/v1"
            if self.overlap_delivery:
                config["schedule"] = "bounded-delivery/v1"
            if self.parallel_recovery:
                config["schedule"] = "bounded-recovery/v1"
        elif self.parallel_threads != 1:
            backend = "offline-opencv-parallel/v1"
            config["threads"] = self.parallel_threads
        return _seal([backend, config, self.model, cv2.__version__, np.__version__])


@dataclass(frozen=True, slots=True)
class State:
    domain: str
    generation: int = 0
    phase: str = "idle"
    model: str = ""
    recipe: str = ""
    expires_ns: int = 0
    retired: tuple[str, ...] = ()
    reason: str = ""


@dataclass(frozen=True, slots=True)
class _Record:
    state: State
    clock: int
    count: int
    chain: str


def _connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=rw", uri=True,
                           isolation_level=None, timeout=1)


class Authority:
    """One custody domain, stable local paths, private directories, no auto-create."""

    def __init__(self, journal: Path, witness: Path, *, now: Callable[[], int] = time.time_ns):
        self.journal = journal.absolute()
        self.witness = witness.absolute()
        self._lock = self.witness.with_name(self.witness.name + ".host")
        self._now = now

    def provision(self) -> State:
        """One-time, exclusive. A partially provisioned domain is unusable."""
        for path in (self.journal, self.witness, self._lock):
            with path.open("xb"):
                pass
        initial = State(secrets.token_hex(16))
        with self._transaction() as db:
            db.execute("CREATE TABLE authority (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)")
            db.execute("CREATE TABLE witness.anchor (id INTEGER PRIMARY KEY CHECK(id=1), seal TEXT NOT NULL)")
            db.execute("CREATE TABLE receipts (attempt TEXT PRIMARY KEY NOT NULL, "
                       "generation INTEGER NOT NULL, result TEXT NOT NULL)")
            body = _encode(asdict(_Record(initial, self._clock(0), 0, "")))
            db.execute("INSERT INTO authority VALUES(1,?)", (body,))
            db.execute("INSERT INTO witness.anchor VALUES(1,?)", (_seal(body),))
        return initial

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        # A file-backed main and rollback journals are required for atomic
        # commits across attached databases. Never enable WAL in this domain.
        with closing(_connect(self.journal)) as db:
            db.execute("ATTACH DATABASE ? AS witness",
                       (self.witness.resolve(strict=True).as_uri() + "?mode=rw",))
            for name in ("main", "witness"):
                if db.execute(f"PRAGMA {name}.journal_mode").fetchone() != ("delete",):
                    raise PermissionError("Incompatible custody journal")
                db.execute(f"PRAGMA {name}.synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()

    @contextmanager
    def _exclusive_host(self) -> Iterator[None]:
        # Different database: a long forward must never delay the stop barrier.
        with closing(_connect(self._lock)) as db:
            db.execute("PRAGMA busy_timeout=0")
            db.execute("BEGIN IMMEDIATE")
            yield

    def _clock(self, minimum: int) -> int:
        value = self._now()
        if type(value) is not int or not minimum <= value < 2**63:
            raise PermissionError("Untrusted custody clock")
        return value

    @staticmethod
    def _read(db: sqlite3.Connection) -> _Record:
        row = db.execute("SELECT body, seal FROM authority JOIN witness.anchor USING(id) "
                         "WHERE id=1").fetchone()
        if not row or type(row[0]) is not str or _seal(row[0]) != row[1]:
            raise PermissionError("Missing or stale authority")
        data = json.loads(row[0])
        state = data.pop("state")
        state["retired"] = tuple(state["retired"])
        return _Record(State(**state), **data)

    @staticmethod
    def _write(db: sqlite3.Connection, record: _Record) -> None:
        body = _encode(asdict(record))
        if (db.execute("UPDATE authority SET body=? WHERE id=1", (body,)).rowcount != 1
                or db.execute("UPDATE witness.anchor SET seal=? WHERE id=1", (_seal(body),)).rowcount != 1):
            raise PermissionError("Lost custody record")

    @staticmethod
    def _verify(db: sqlite3.Connection, record: _Record) -> None:
        chain = ""
        count = 0
        bundles = {}
        for row in db.execute("SELECT attempt,generation,result FROM receipts ORDER BY rowid"):
            count += 1
            if count > _LIMIT or type(row[0]) is not str:
                raise PermissionError("Invalid receipt journal")
            chain = _seal([chain, *row])
            if row[0].startswith("delivery:"):
                bundles[row[0]] = row[2]
        if (count, chain) != (record.count, record.chain):
            raise PermissionError("Receipt history mismatch")
        # A v1 inference-only journal has no bundle table. Never reconstruct
        # missing deliveries from a receipt, or receipts from the payloads.
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='local_delivery'").fetchone():
            used = 0
            for rowid, key, kind, size in db.execute(
                "SELECT rowid, attempt, typeof(payload), length(payload) FROM local_delivery"
            ):
                if (key not in bundles or kind != "blob" or type(size) is not int
                        or not 0 < size <= _BUNDLE_LIMIT - used):
                    raise PermissionError("Invalid local delivery")
                used += size
                if _stored_digest(db, rowid, size) != bundles.pop(key):
                    raise PermissionError("Local delivery mismatch")
        if bundles:
            raise PermissionError("Missing local delivery")

    @contextmanager
    def _review_snapshot(self, grant: State) -> Iterator[tuple[sqlite3.Connection, _Record]]:
        """Read both anchored stores in one short, fail-closed snapshot."""
        if type(grant) is not State or grant.phase != "active":
            raise PermissionError("Inactive visual grant")
        with closing(sqlite3.connect(self.journal.as_uri() + "?mode=ro", uri=True,
                                     timeout=0, isolation_level=None)) as db:
            db.execute("ATTACH DATABASE ? AS witness", (self.witness.as_uri() + "?mode=ro",))
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            for name in ("main", "witness"):
                if db.execute(f"PRAGMA {name}.journal_mode").fetchone() != ("delete",):
                    raise PermissionError("Incompatible custody journal")
            record = self._read(db)
            if (record.state != grant or type(grant.generation) is not int
                    or type(grant.expires_ns) is not int
                    or self._clock(record.clock) >= grant.expires_ns):
                raise PermissionError("Visual grant expired or withdrawn")
            yield db, record

    def review_active(self, grant: State) -> bool:
        """Check the detector barrier only. A separate review grant is required."""
        try:
            with self._review_snapshot(grant):
                return True
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
            return False

    def review_delivery(self, grant: State, attempt: str, *, permitted: Callable[[], bool]) -> bytes:
        """Trusted local projection only. Never return the bundle to a client."""
        if type(attempt) is not str or not re.fullmatch("[a-f0-9]{64}", attempt):
            raise ValueError("Invalid visual attempt")
        if permitted() is not True:
            raise PermissionError("Visual review unavailable")
        with self._review_snapshot(grant) as (db, record):
            self._verify(db, record)
            row = db.execute(
                "SELECT d.payload FROM local_delivery d JOIN receipts r USING(attempt) "
                "WHERE d.attempt=? AND r.generation=? AND length(d.payload) BETWEEN 1 AND ?",
                ("delivery:" + attempt, grant.generation, 16 * 1024 * 1024),
            ).fetchone()
            if row is None:
                raise PermissionError("No current visual delivery")
        if permitted() is not True or not self.review_active(grant):
            raise PermissionError("Visual review withdrawn")
        return row[0]

    def inspect(self) -> State:
        """Validate all receipts against the independently retained high-water mark."""
        with self._transaction() as db:
            record = self._read(db)
            self._verify(db, record)
            return record.state

    def _transition(self, expected: State, updated: State) -> State:
        with self._transaction() as db:
            record = self._read(db)
            if record.state != expected:
                raise PermissionError("Stale authority transition")
            now = record.clock
            if updated.phase == "active":
                self._verify(db, record)
                now = self._clock(record.clock)
                if now >= updated.expires_ns or record.count >= _LIMIT:
                    raise PermissionError("Expired grant or exhausted journal")
            self._write(db, replace(record, state=updated, clock=now))
        return updated

    def grant(self, expected: State, candidate: Candidate, *, expires_ns: int) -> State:
        """Custodian only. Even rollback to a non-retired export needs a new grant."""
        if (expected.phase != "idle" or candidate.model in expected.retired
                or type(expires_ns) is not int or not 0 < expires_ns < 2**63):
            raise PermissionError("Ineligible detector")
        return self._transition(expected, State(
            expected.domain, expected.generation + 1, "active", candidate.model,
            candidate.recipe, expires_ns, expected.retired))

    def stop(self, expected: State, reason: str) -> State:
        """Deny new work and late results before waiting for a worker."""
        if expected.phase != "active" or reason not in ("retired", "replaced", "degraded"):
            raise ValueError("Invalid detector stop")
        retired = expected.retired + ((expected.model,) if reason == "retired" else ())
        return self._transition(expected, replace(expected, generation=expected.generation + 1,
                                                  phase="draining", reason=reason, retired=retired))

    def drained(self, expected: State) -> State:
        if expected.phase != "draining":
            raise ValueError("Missing stop barrier")
        with self._exclusive_host():
            return self._transition(expected, State(expected.domain, expected.generation + 1,
                                                     retired=expected.retired))

    def _check(self, db: sqlite3.Connection, grant: State, candidate: Candidate, *,
               retry: bool = False) -> _Record:
        record = self._read(db)
        now = self._clock(record.clock)
        if (grant != record.state or grant.phase != "active" or now >= grant.expires_ns
                or grant.model != candidate.model or grant.recipe != candidate.recipe
                or (record.count >= _LIMIT and not retry)):
            raise PermissionError("Unavailable or obsolete detector")
        return replace(record, clock=now)

    def _append(self, db: sqlite3.Connection, record: _Record, attempt: str, result: str) -> None:
        receipt = (attempt, record.state.generation, result)
        db.execute("INSERT INTO receipts VALUES(?,?,?)", receipt)
        self._write(db, replace(record, count=record.count + 1,
                                chain=_seal([record.chain, *receipt])))

    def publish(self, grant: State, candidate: Candidate, *, attempt: str, payload: bytes,
                inputs: tuple[tuple[str, str], ...], permitted: Callable[[], bool]) -> bool:
        """Commit a verified local bundle and receipt under the same withdrawal lock.

        For trusted consumers only. Inputs are ordered (inference attempt,
        result digest) pairs reconstructed from the verified bundle. The
        synchronous external scope check must not re-enter this authority.
        """
        if (type(attempt) is not str or not re.fullmatch("[a-f0-9]{64}", attempt)
                or type(payload) is not bytes or not 0 < len(payload) <= 16 * 1024 * 1024
                or type(inputs) is not tuple or not 0 < len(inputs) < _LIMIT):
            raise ValueError("Invalid local bundle")
        key = "delivery:" + attempt
        digest = hashlib.sha256(payload).hexdigest()
        with self._transaction() as db:
            record = self._check(db, grant, candidate, retry=True)
            if permitted() is not True:
                raise PermissionError("Local delivery unavailable")
            self._verify(db, record)
            last = 0
            for token, result in inputs:
                row = db.execute("SELECT rowid, result FROM receipts WHERE attempt=? AND generation=?",
                                 (token, grant.generation)).fetchone()
                if (type(token) is not str or not re.fullmatch("[a-f0-9]{64}", token)
                        or row is None or row[0] <= last or row[1] != result):
                    raise PermissionError("Unbound inference receipt")
                last = row[0]
            db.execute("CREATE TABLE IF NOT EXISTS local_delivery "
                       "(attempt TEXT PRIMARY KEY NOT NULL, payload BLOB NOT NULL)")
            prior = db.execute("SELECT generation,result FROM receipts WHERE attempt=?", (key,)).fetchone()
            if prior is None:
                used, = db.execute("SELECT coalesce(sum(length(payload)),0) FROM local_delivery").fetchone()
                if len(payload) > _BUNDLE_LIMIT - used:
                    raise PermissionError("Delivery budget exhausted")
                db.execute("INSERT INTO local_delivery VALUES(?,?)", (key, payload))
            elif prior != (grant.generation, digest):
                raise ValueError("Conflicting local delivery")
            if db.execute("SELECT payload FROM local_delivery WHERE attempt=?", (key,)).fetchone() != (payload,):
                raise PermissionError("Local delivery readback failed")
            if permitted() is not True:
                raise PermissionError("Local delivery withdrawn")
            current = self._check(db, grant, candidate, retry=prior is not None)
            if current.clock < record.clock:
                raise PermissionError("Untrusted custody clock")
            if prior is None:
                self._append(db, current, key, digest)
            else:
                self._write(db, current)
        return prior is None

    @contextmanager
    def load(self, grant: State, candidate: Candidate, path: Path, *,
             resources: Callable[[], bool] = lambda: True,
             required_receipts: int = 1) -> Iterator["_GuardedDetector"]:
        """One synchronous worker. No camera, auto-selection or implicit recovery."""
        if type(required_receipts) is not int or required_receipts < 1:
            raise ValueError("Invalid receipt requirement")
        with self._exclusive_host():
            if self.inspect() != grant:
                raise PermissionError("Stale grant")
            with self._transaction() as db:
                record = self._check(db, grant, candidate)
                # Admission preflight only. Other publications can still consume
                # space, so each actual commit also checks the limit.
                if required_receipts > _LIMIT - record.count:
                    raise PermissionError("Insufficient receipt capacity")
                self._write(db, record)
            try:
                if candidate.parallel_threads != 1 and cv2.getNumThreads() != candidate.parallel_threads:
                    raise RuntimeError("Parallel benchmark unavailable")
                if candidate.coreml is not None:
                    if resources() is not True:
                        raise PermissionError("Insufficient detector resources")
                    detector = coreml_detector.CoreMLDetector(path, candidate.settings, candidate.coreml)
                else:
                    adapter = (detection.YoloXDetector if candidate.model_id == detection.MODEL_ID
                               else nanodet.NanoDetDetector)
                    detector = adapter(path, candidate.settings)
            except Exception:
                self.stop(grant, "degraded")
                raise
            worker = _GuardedDetector(self, grant, candidate, path, detector, resources)
            del detector  # The worker must be able to release it before the context exits.
            try:
                worker._admit()
                yield worker
            finally:
                with worker._lock:
                    worker._detector = None


class _GuardedDetector:
    """Single-threaded ObjectDetector. Call only inside Authority.load()."""

    def __init__(self, owner: Authority, grant: State, candidate: Candidate, path: Path,
                 detector: ObjectDetector, resources: Callable[[], bool]):
        self._owner = owner
        self._grant = grant
        self._candidate = candidate
        self._path = path
        self._resources = resources
        self._lock = threading.Lock()
        self._detector: ObjectDetector | None = detector

    def _admit(self) -> ObjectDetector:
        if self._detector is None:
            raise PermissionError("Closed detector")
        with self._owner._transaction() as db:
            record = self._owner._check(db, self._grant, self._candidate)
            self._owner._write(db, record)
        return self._detector

    def metadata(self) -> dict:
        with self._lock:
            return {**self._admit().metadata(), "recipe": self._grant.recipe,
                    "generation": self._grant.generation}

    def detect(self, frame: np.ndarray) -> tuple[Detection, ...]:
        return self.infer(frame, secrets.token_hex(32))

    def infer(self, frame: np.ndarray, attempt: str) -> tuple[Detection, ...]:
        """Return only committed results. Supply a stable attempt digest for retries."""
        if type(attempt) is not str or not re.fullmatch("[a-f0-9]{64}", attempt):
            raise ValueError("Invalid detector attempt")
        with self._lock:
            detector = self._admit()
            started = time.monotonic_ns()
            try:
                output = detector.detect(frame)
                elapsed = time.monotonic_ns() - started
                limit = self._candidate.max_forward_ns
                if elapsed < 0 or (limit is not None and elapsed > limit):
                    raise TimeoutError("Detector exceeded forward budget")
                if isinstance(detector, coreml_detector.CoreMLDetector):
                    detector.recheck(self._path)
                else:
                    export = _EXPORTS[self._candidate.model_id]
                    _recheck_model(self._path, export.MODEL_SIZE_BYTES, export.MODEL_SHA256)
                if self._resources() is not True:
                    raise PermissionError("Insufficient detector resources")
            except Exception:
                self._detector = None
                self._owner.stop(self._grant, "degraded")
                raise
            result = _seal([self._grant.domain, self._grant.recipe, [asdict(x) for x in output]])
            with self._owner._transaction() as db:
                record = self._owner._read(db)
                self._owner._verify(db, record)
                record = self._owner._check(db, self._grant, self._candidate)
                self._owner._append(db, record, attempt, result)
            return output
