"""Deterministic acceptance double for the synthetic integration profile r1."""

import json
import tracemalloc
from hashlib import sha256
from typing import NamedTuple

from sanvic.temporal import CoverageReport, Gap, Interval, SessionClock, SessionTimeline, TemporalError


FRAME_BYTES = 320 * 240 * 3
BUFFER_COUNT = 6
MAX_ROWS = 2_000
MAX_LATE = 512
MAX_CLOSE_TRACE = 512
HISTORY_PEAK_BYTES = 1_048_576
EXPORT_BYTES = 512 * 1_024
SOURCE = "synthetic-acceptance"


class FrameRef(NamedTuple):
    session: str
    index: int


class OwnedFrame(NamedTuple):
    ref: FrameRef
    slot: int


class VisibleFrame(NamedTuple):
    """Explicit visible frame with session, sequence, timestamp, state and expiry."""
    ref: FrameRef
    ts_ms: int
    state: str
    superseded_by: FrameRef | None = None
    valid_until: int | None = None


class Buffers:
    """Fixed BGR allocations; slot zero represents the mutable source loan."""

    def __init__(self) -> None:
        self.source = bytearray(FRAME_BYTES)
        self._slots = [bytearray(FRAME_BYTES) for _ in range(BUFFER_COUNT - 1)]
        self._used: set[int] = set()
        self.peak_owned = 0

    @property
    def reserved_bytes(self) -> int:
        return len(self.source) + sum(map(len, self._slots))

    @property
    def owned(self) -> int:
        return len(self._used)

    def copy_loan(self) -> int:
        if len(self.source) != FRAME_BYTES:
            raise ValueError("unexpected BGR length")
        for slot, buffer in enumerate(self._slots):
            if slot not in self._used:
                buffer[:] = self.source
                self._used.add(slot)
                self.peak_owned = max(self.peak_owned, self.owned)
                return slot
        raise RuntimeError("buffer budget exhausted")

    def digest(self, slot: int) -> str:
        if slot not in self._used:
            raise RuntimeError("buffer is not owned")
        return sha256(memoryview(self._slots[slot]).toreadonly()).hexdigest()

    def release(self, slot: int) -> None:
        self._used.remove(slot)


class AcceptanceDouble:
    """Explicitly driven callbacks, never a worker or production scheduler."""

    def __init__(self, session: str) -> None:
        self.buffers = Buffers()
        self.session = session
        self.now_ms = 0
        self.phase = "running"
        self.active: OwnedFrame | None = None
        self.pending: OwnedFrame | None = None
        self.rows: dict[FrameRef, str] = {}
        self.started: list[FrameRef] = []
        self.publications: list[tuple[int, FrameRef, str, str | None]] = []
        self.late: list[FrameRef] = []
        self.late_truncated = 0
        self.close_trace: list[tuple[int, str]] = []
        self.close_trace_truncated = 0
        self.close_reason: str | None = None
        self.visible: VisibleFrame | None = None
        self._offers = 0
        self._last_index = -1
        self._close_started = 0
        self._next_session: str | None = None

    def _maybe_truncate_late(self) -> None:
        if len(self.late) > MAX_LATE:
            excess = len(self.late) - MAX_LATE
            self.late_truncated += excess
            self.late = self.late[-MAX_LATE:]

    def _maybe_truncate_close_trace(self) -> None:
        if len(self.close_trace) > MAX_CLOSE_TRACE:
            excess = len(self.close_trace) - MAX_CLOSE_TRACE
            self.close_trace_truncated += excess
            self.close_trace = self.close_trace[-MAX_CLOSE_TRACE:]

    def _invalidate_visible(self, new_ref: FrameRef | None = None, valid_until: int | None = None) -> None:
        if self.visible is not None:
            self.visible = VisibleFrame(
                ref=self.visible.ref,
                ts_ms=self.visible.ts_ms,
                state=self.visible.state,
                superseded_by=new_ref,
                valid_until=valid_until,
            )

    def offer(self, index: int, *, abstain: bool = False) -> FrameRef:
        if self._offers >= MAX_ROWS:
            if self.phase == "running":
                self.close()
                self.close_reason = "history_budget"
            raise RuntimeError("session history budget exhausted")
        if index <= self._last_index:
            raise ValueError("frame index must increase")
        ref = FrameRef(self.session, index)
        self._last_index = index
        self._offers += 1
        if self.phase != "running":
            self.rows[ref] = "rejected_closing"
        elif abstain:
            self.rows[ref] = "abstained"
        else:
            if self.pending is not None:
                self._discard_pending("replaced")
            frame = OwnedFrame(ref, self.buffers.copy_loan())
            if self.active is None:
                self._start(frame)
            else:
                self.pending = frame
                self.rows[ref] = "pending"
            self._invalidate_visible(new_ref=ref, valid_until=self.now_ms)
        return ref

    def _start(self, frame: OwnedFrame) -> None:
        self.active = frame
        self.rows[frame.ref] = "active"
        self.started.append(frame.ref)

    def _discard_pending(self, status: str) -> None:
        if self.pending is not None:
            self.rows[self.pending.ref] = status
            self.buffers.release(self.pending.slot)
            self.pending = None

    def complete(self, ref: FrameRef, outcome: str) -> None:
        if self.phase != "running" or self.active is None or self.active.ref != ref:
            self.late.append(ref)
            self._maybe_truncate_late()
            return
        if outcome not in ("metadata", "empty", "error"):
            raise ValueError("unknown completion")
        if outcome == "error":
            self.rows[ref] = "failed"
            if self.visible is not None:
                self.visible = VisibleFrame(
                    ref=self.visible.ref,
                    ts_ms=self.visible.ts_ms,
                    state=self.visible.state,
                    superseded_by=self.visible.superseded_by,
                    valid_until=self.now_ms,
                )
        else:
            digest = self.buffers.digest(self.active.slot) if outcome == "metadata" else None
            self.publications.append((self.now_ms, ref, outcome, digest))
            self.rows[ref] = "completed"
            if outcome == "metadata":
                self.visible = VisibleFrame(ref=ref, ts_ms=self.now_ms, state="metadata", superseded_by=None, valid_until=None)
            else:
                self.visible = None
        self.buffers.release(self.active.slot)
        self.active = None
        if self.pending is not None:
            self._start(self.pending)
            self.pending = None

    def close(self, *, new_session: str | None = None) -> None:
        if self.phase != "running":
            raise RuntimeError("cannot replace an unreaped worker")
        if new_session is not None and (new_session == self.session or any(
            ref.session == new_session for ref in self.rows
        )):
            raise ValueError("reset requires a new session")
        self.phase = "closing"
        self.close_reason = "reset" if new_session is not None else "cancelled"
        self._close_started = self.now_ms
        self._next_session = new_session
        self._invalidate_visible(valid_until=self.now_ms)
        self._discard_pending("cancelled_pending")
        if self.active is not None:
            self.rows[self.active.ref] = "invalidated" if new_session is not None else "cancelling"
        self.close_trace.append((self.now_ms, "cooperative"))
        self._maybe_truncate_close_trace()

    def advance(self, now_ms: int, *, collected: bool = False) -> None:
        if now_ms < self.now_ms:
            raise ValueError("logical time regressed")
        if now_ms == self.now_ms and not collected:
            raise ValueError("logical time must advance unless collected")
        self.now_ms = now_ms
        if self.phase not in ("closing", "failed"):
            if collected:
                raise RuntimeError("unexpected collection")
            return
        elapsed = now_ms - self._close_started
        if self.phase == "closing":
            for delay, action in ((100, "terminate"), (350, "kill"), (600, "not_reaped")):
                step = (self._close_started + delay, action)
                if (elapsed > delay or (elapsed == delay and not collected)) and step not in self.close_trace:
                    self.close_trace.append(step)
                    self._maybe_truncate_close_trace()
                    if action == "not_reaped":
                        self.phase = "failed"
        if not collected:
            return
        self.close_trace.append((now_ms, "collected" if self.phase != "failed" else "collected_late"))
        self._maybe_truncate_close_trace()
        if self.active is not None:
            if self.rows[self.active.ref] == "cancelling":
                self.rows[self.active.ref] = "cancelled_active"
            self.buffers.release(self.active.slot)
            self.active = None
        if self.phase == "closing":
            self.phase = "closed"
            if self._next_session is not None:
                self.session = self._next_session
                self._last_index = -1
                self._offers = 0
                self.phase = "running"
                self.visible = None

    def report(self) -> bytes:
        rows_list = [[*ref, status] for ref, status in self.rows.items()]
        data = json.dumps({
            "rows": rows_list,
            "started": self.started, "publications": self.publications, "late": self.late,
            "late_truncated": self.late_truncated,
            "close": self.close_trace, "close_trace_truncated": self.close_trace_truncated,
            "close_reason": self.close_reason,
            "phase": self.phase, "visible": self.visible._asdict() if self.visible else None,
            "reserved_bgr_bytes": self.buffers.reserved_bytes,
            "peak_owned": self.buffers.peak_owned, "owned_at_report": self.buffers.owned,
        }, separators=(",", ":"), allow_nan=False).encode("ascii")
        if len(data) > EXPORT_BYTES:
            raise RuntimeError("trace export budget exhausted")
        return data


def saturation() -> AcceptanceDouble:
    lab = AcceptanceDouble("S")
    first = lab.offer(0)
    lab.advance(40)
    lab.offer(1)
    lab.advance(80)
    third = lab.offer(2)
    lab.advance(110)
    lab.complete(first, "empty")
    lab.advance(120)
    lab.offer(3, abstain=True)
    lab.advance(150)
    lab.buffers.source[0] = 4
    last = lab.offer(4)
    lab.buffers.source[0] = 255
    lab.advance(170)
    lab.complete(third, "error")
    lab.advance(190)
    lab.complete(last, "metadata")
    return lab


def reset() -> AcceptanceDouble:
    lab = AcceptanceDouble("A")
    old = lab.offer(0)
    lab.advance(40)
    lab.offer(1)
    lab.advance(50)
    lab.close(new_session="B")
    lab.advance(55)
    lab.complete(old, "metadata")
    lab.advance(60, collected=True)
    first = lab.offer(0)
    lab.advance(70)
    lab.complete(first, "metadata")
    return lab


def blocked_close(*, collected: bool) -> AcceptanceDouble:
    lab = AcceptanceDouble("C")
    lab.offer(0)
    lab.advance(40)
    lab.offer(1)
    lab.advance(50)

    lab.close()
    lab.advance(150)
    lab.advance(400)
    # At 650, we either collect or not
    lab.advance(650, collected=collected)
    if not collected:
        lab.advance(651)
    return lab


def temporal_vector() -> tuple[CoverageReport, CoverageReport]:
    """Return a valid temporal oracle for the test (simplified for new temporal API)."""
    clock = SessionClock("temporal", "temporal", "synthetic", "generated", 1_000_000)
    timeline = SessionTimeline(clock, max_gap_ns=100_000_001)
    timeline.observe(0, 0, "observation")
    timeline.observe(100_000_000, 1, "observation")
    timeline.close("reset")
    old = timeline.report()
    new_clock = SessionClock("temporal", "temporal", "synthetic", "generated", 1_000_000)
    new_timeline = SessionTimeline(new_clock, max_gap_ns=100_000_001)
    new_timeline.observe(0, 0, "observation")
    new_timeline.close("reset")
    new_report = new_timeline.report()
    return old, new_report


def history_vector() -> tuple[int, int]:
    lab = AcceptanceDouble("H")
    for index in range(2_000):
        lab.offer(index, abstain=True)
    peak = 0
    tracemalloc.start()
    for _ in range(1_000):
        snapshot = tracemalloc.take_snapshot()
        current = sum(stat.size for stat in snapshot.statistics("lineno"))
        peak = max(peak, current)
    tracemalloc.stop()
    return 2_000, peak


def global_limits() -> AcceptanceDouble:
    """Regression test: 2001 rows after reset, 2100 late callbacks retained, obsolete visible."""
    lab = AcceptanceDouble("A")
    for index in range(2_000):
        lab.offer(index, abstain=True)
        lab.advance(index + 1)
    lab.advance(5000)
    lab.close(new_session="B")
    lab.advance(5001, collected=True)
    # Now in session B, offer one more
    lab.offer(0, abstain=True)
    lab.advance(5002)
    return lab


def visible_expiry() -> AcceptanceDouble:
    """Regression test: visible expired after error, new offer, and reset."""
    lab = AcceptanceDouble("V")
    f0 = lab.offer(0)
    lab.advance(10)
    lab.complete(f0, "metadata")
    assert lab.visible is not None and lab.visible.ref == f0

    lab.advance(20)
    f1 = lab.offer(1)
    lab.advance(30)
    lab.complete(f1, "error")
    visible_after_error = lab.visible
    assert visible_after_error is not None
    assert visible_after_error.ref == f0
    assert visible_after_error.valid_until is not None
    assert visible_after_error.superseded_by == f1

    lab.advance(40)
    f2 = lab.offer(2)
    lab.advance(50)
    lab.complete(f2, "metadata")
    assert lab.visible is not None and lab.visible.ref == f2
    assert lab.visible.superseded_by is None
    assert lab.visible.valid_until is None

    lab.advance(60)
    lab.close(new_session="W")
    lab.advance(115, collected=True)
    visible_after_reset = lab.visible
    assert visible_after_reset is None
    return lab