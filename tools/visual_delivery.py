"""Private, offline delivery of #431 observations. Never emits a physical event."""

from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import platform
import re
import sqlite3
from typing import TYPE_CHECKING, Callable, Iterator, Sequence

if TYPE_CHECKING:
    from tools.contact_rim import RimPlan

import cv2
import numpy as np

from sanvic.detection import Detection, ObjectDetector
from sanvic import coreml_detector
from sanvic.detector_lifecycle import Authority, Candidate, State
from sanvic.offline_bottle_tracking import TrackingProfile
from sanvic.offline_visual_crossing_trial import VisualSample, visual_crossing_trial
from tools.visual_crossing_execute import ArchiveProfile, run_archive
from tools.visual_crossing_lab import _bottle_box, _partial_gate


_FORMAT = "visual-observations/v1"
_MOBILE = "visual-observations/mobile-v2"
_MAX_BYTES = 16 * 1024 * 1024
_ARMS = ("baseline", "hybrid")


def _encode(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _digest(data: object) -> str:
    return hashlib.sha256(_encode(data)).hexdigest()


def _require(ok: bool) -> None:
    if not ok:
        raise ValueError("Invalid visual delivery")


def _sha(value: str) -> bool:
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


@dataclass(frozen=True, slots=True)
class Witness:
    """Keep separately under custody; never derive from the received export."""
    attempt: str
    header: str
    native: str
    closure: str


def _native(index, tick, ns, pixels, detections, baseline, hybrid):
    # Ordered native values, not the serialized delivery object. Preserve both
    # empty detector results and omissions, including after a missed seed.
    return [index, tick, ns, pixels,
            None if detections is None else [
                [d.class_id, d.label, d.score, *d.box_xyxy] for d in detections],
            [baseline.segment, baseline.coordinate_mm], [hybrid.segment, hybrid.coordinate_mm]]


def _support(samples: Sequence[VisualSample]) -> list[dict]:
    """Close maximal supported spans, never infer through loss or beyond EOF."""
    spans = []
    start = None
    for i in range(len(samples) + 1):
        current = samples[i] if i < len(samples) else None
        if start is not None:
            last = samples[i - 1]
            if current is None:
                reason = "eof"
            elif current.segment is None:
                reason = "lost"
            elif current.timestamp_ns - last.timestamp_ns > TrackingProfile().max_gap_ns:
                reason = "gap"
            elif current.segment != last.segment:
                reason = "new_segment"
            else:
                continue
            # A singleton stays in frames, but is not an interval.
            if last.index > start.index:
                spans.append(dict(segment=start.segment, first=start.index, last=last.index,
                                  first_ns=start.timestamp_ns, last_ns=last.timestamp_ns,
                                  closed_at=None if current is None else i, reason=reason))
            start = None
        if current is not None and current.segment is not None:
            start = current
    return spans


def capture(directory: Path, profile: ArchiveProfile, detector: ObjectDetector,
            open_video: Callable, *, attempt: str, revision: str, decoder_version: str,
            witness_sink: Callable[[Witness], None],
            native_sink: Callable | None = None,
            overlap_permitted: Callable[[], bool] | None = None,
            wait_grid: Callable[[int], None] | None = None,
            track_sink: Callable | None = None,
            parallel_recovery: bool = False,
            partial_sink: Callable | None = None,
            partial_permitted: Callable[[], bool] | None = None) -> tuple[bytes, dict]:
    """One decode. The trusted caller supplies the code identity and a separate sink."""
    _partial_gate(partial_sink, partial_permitted)
    _require(_sha(attempt) and type(revision) is str and re.fullmatch("[a-f0-9]{40}", revision)
             and type(decoder_version) is str and 0 < len(decoder_version) <= 64)
    hz = profile.clock_hz()
    model = detector.metadata()
    _require(_sha(model["model_sha256"]) and model["backend"] in ("opencv_cpu", coreml_detector.BACKEND))
    header = dict(kind=_MOBILE if profile.mobile else _FORMAT, attempt=attempt, clip=profile.clip, revision=revision,
                  media=profile.sha256, archives=profile.archive_hashes, ticks_per_second=hz,
                  coded=profile.coded_size, working=profile.working_size, rotation=profile.rotation,
                  decoder=profile.decoder,
                  grid=profile.projection.grid_size, seed=profile.seed_box, model=model,
                  tracking=asdict(TrackingProfile()), boundary_mm=302.5, max_span_ns=2_000_000_000,
                  uncertainty_mm=0, python=platform.python_version(), system=platform.system(),
                  machine=platform.machine(), numpy=np.__version__, opencv=cv2.__version__,
                  threads=cv2.getNumThreads(), opencl=cv2.ocl.useOpenCL(), pyav=decoder_version)
    header_seal = _digest(header)
    native = hashlib.sha256()
    frames = []
    supported = []
    size = 0

    def observe(ref, frame, detections, baseline, hybrid):
        nonlocal size
        i = ref.frame_index
        _require(frame is not None and i == len(frames))
        if native_sink is not None:
            native_sink(ref, frame, detections, baseline, hybrid)
        supported.append(hybrid)
        pixels = hashlib.sha256(memoryview(frame)).hexdigest()
        tick = profile.native_pts[i]
        native.update(_encode(_native(i, tick, ref.timestamp_ns, pixels, detections, baseline, hybrid)))
        row = dict(index=i, pts=tick, ns=ref.timestamp_ns, pixels=pixels,
                   detections=None if detections is None else [asdict(d) for d in detections],
                   baseline=asdict(baseline), hybrid=asdict(hybrid))
        size += len(_encode(row))
        _require(size <= _MAX_BYTES)
        frames.append(row)

    schedule = {} if overlap_permitted is None else {"overlap_permitted": overlap_permitted}
    if wait_grid is not None:
        schedule["wait_grid"] = wait_grid
    if track_sink is not None:
        schedule["track_sink"] = track_sink
    if parallel_recovery:
        schedule["parallel_recovery"] = True
    if partial_sink is not None:
        schedule.update(partial_sink=partial_sink, partial_permitted=partial_permitted)
    report = run_archive(directory, profile, detector, open_video, observe=observe, **schedule)
    _partial_gate(partial_sink, partial_permitted)
    _require(report["source_closed"] is True and report["native_pts_verified"] is True
             and len(frames) == len(profile.native_pts) and report["physical_event_emitted"] is False)
    detector_key = "detector_wait" if overlap_permitted is not None else "detector"
    closure = dict(eof=True, physical="abstain", physical_reason="missing_external_evidence",
                   hybrid_support=_support(supported),
                   detector_calls=report["timing"][detector_key]["calls"],
                   **{name: report[name] for name in _ARMS})
    witness = Witness(attempt, header_seal, native.hexdigest(), _digest(closure))
    payload = _encode(dict(header=header, frames=frames, closure=closure))
    verify(payload, profile, witness)
    witness_sink(witness)
    return payload, report


def _sample(item: dict, index: int, ns: int) -> VisualSample:
    _require(item.keys() == {"index", "timestamp_ns", "segment", "coordinate_mm"})
    _require(type(item["index"]) is int and type(item["timestamp_ns"]) is int
             and item["index"] == index and item["timestamp_ns"] == ns)
    coord = item["coordinate_mm"]
    _require(coord is None or type(coord) is list)
    return VisualSample(index, ns, item["segment"], None if coord is None else tuple(coord))


def verify(payload: bytes, profile: ArchiveProfile, witness: Witness) -> dict:
    """Strict canonical replay of both temporal decisions, without running a detector."""
    _require(type(payload) is bytes and 0 < len(payload) <= _MAX_BYTES)
    try:
        data = json.loads(payload)
        _require(_encode(data) == payload and data.keys() == {"header", "frames", "closure"})
        header, frames, closure = data["header"], data["frames"], data["closure"]
        _require(_sha(witness.attempt) and header["kind"] == (_MOBILE if profile.mobile else _FORMAT)
                 and type(header["ticks_per_second"]) is int and header["ticks_per_second"] == profile.clock_hz()
                 and header["decoder"] == profile.decoder and type(header["rotation"]) is int
                 and header["attempt"] == witness.attempt and _digest(header) == witness.header
                 and header["media"] == profile.sha256 and header["clip"] == profile.clip
                 and header["archives"] == list(profile.archive_hashes)
                 and header["coded"] == list(profile.coded_size)
                 and header["working"] == list(profile.working_size)
                 and header["rotation"] == profile.rotation
                 and header["grid"] == list(profile.projection.grid_size)
                 and header["seed"] == list(profile.seed_box)
                 and len(frames) == len(profile.native_pts) == len(profile.expected_ns)
                 and 2 <= len(frames) <= 4096 and type(frames) is list)
        native = hashlib.sha256()
        arms = {name: [] for name in _ARMS}
        calls = 0
        for i, row in enumerate(frames):
            _require(row.keys() == {"index", "pts", "ns", "pixels", "detections", *_ARMS})
            pts, ns = row["pts"], row["ns"]
            _require(type(row["index"]) is int and row["index"] == i and _sha(row["pixels"])
                     and type(pts) is int and pts == profile.native_pts[i]
                     and type(ns) is int and ns == profile.expected_ns[i]
                     and ns == round((pts - profile.native_pts[0]) * profile.time_base * 10**9))
            for name in _ARMS:
                arms[name].append(_sample(row[name], i, ns))
            found = row["detections"]
            detections = None
            if found is not None:
                _require(type(found) is list and len(found) <= 1000)
                _require(all(type(d) is dict and type(d["box_xyxy"]) is list for d in found))
                detections = tuple(Detection(**{**d, "box_xyxy": tuple(d["box_xyxy"])}) for d in found)
                box = _bottle_box(detections, profile.projection.grid_size[::-1])
                _require(calls == i and (box is not None or arms["hybrid"][-1].segment is None))
                calls += 1
            else:
                _require(i > 0 and arms["hybrid"][0].segment is None
                         and arms["hybrid"][-1].segment is None)
            native.update(_encode(_native(i, pts, ns, row["pixels"], detections,
                                          arms["baseline"][-1], arms["hybrid"][-1])))
        _require(native.hexdigest() == witness.native and _digest(closure) == witness.closure)
        rebuilt = dict(eof=True, physical="abstain", physical_reason="missing_external_evidence",
                       hybrid_support=_support(arms["hybrid"]),
                       detector_calls=calls)
        for name, samples in arms.items():
            rebuilt[name] = asdict(visual_crossing_trial(
                samples, boundary_mm=302.5, uncertainty_mm=0, max_span_ns=2_000_000_000,
                max_gap_ns=TrackingProfile().max_gap_ns, expected_samples=len(frames),
                source_closed=True))
        _require(_encode(rebuilt) == _encode(closure))
        return rebuilt
    except (AttributeError, KeyError, TypeError, RecursionError, OverflowError) as error:
        raise ValueError("Malformed visual delivery") from error


@contextmanager
def _transaction(db: sqlite3.Connection) -> Iterator[None]:
    if db.in_transaction or getattr(db, "autocommit", None) is True:
        raise ValueError("Use a dedicated local connection")
    db.execute("BEGIN IMMEDIATE")
    with db:
        yield


def deliver(db: sqlite3.Connection, payload: bytes, profile: ArchiveProfile, witness: Witness,
            *, permitted: Callable[[], bool]) -> bool:
    """Dedicated private SQLite only. Caller serializes revocation with commit.

    Returns True for a new delivery and False for an identical retry. Never
    replace a conflicting attempt. No Studio schema or remote transmission.
    """
    if permitted() is not True:
        raise PermissionError("Visual delivery unavailable")
    verify(payload, profile, witness)
    with _transaction(db):
        db.execute("CREATE TABLE IF NOT EXISTS visual_v1 "
                   "(attempt TEXT PRIMARY KEY NOT NULL, payload BLOB NOT NULL)")
        added = db.execute("INSERT INTO visual_v1 VALUES(?,?) ON CONFLICT(attempt) DO NOTHING",
                           (witness.attempt, payload)).rowcount
        row = db.execute("SELECT payload FROM visual_v1 WHERE attempt=?", (witness.attempt,)).fetchone()
        if row != (payload,):
            raise ValueError("Conflicting visual attempt")
        if permitted() is not True:
            raise PermissionError("Visual delivery withdrawn")
    return added == 1


def _token(grant: State, attempt: str, profile: ArchiveProfile, index: int, pixels: str) -> str:
    kind = [_MOBILE, profile.time_base.denominator, profile.archive_hashes] if profile.mobile else _FORMAT
    return _digest([kind, grant.domain, grant.generation, attempt, profile.sha256,
                    index, profile.native_pts[index], pixels])


def frame_plan_digest(profile: ArchiveProfile, pixels: tuple[str, ...], *,
                      attempt: str, revision: str, decoder_version: str) -> str:
    """Bind independent, already witnessed input pixels before granting frame delivery."""
    profile.clock_hz()
    _require(type(pixels) is tuple and len(pixels) == len(profile.native_pts)
             and 2 <= len(pixels) < 2048 and all(_sha(x) for x in pixels)
             and len(profile.expected_ns) == len(pixels)
             and all(type(tick) is int and type(ns) is int
                     and ns == round((tick - profile.native_pts[0]) * profile.time_base * 10**9)
                     for tick, ns in zip(profile.native_pts, profile.expected_ns)))
    kind = ["local-detections/mobile-v2", profile.clock_hz()] if profile.mobile else "local-detections/v1"
    return _digest([kind, profile.clip, profile.sha256, profile.archive_hashes,
                    profile.native_pts, profile.expected_ns, profile.projection.grid_size,
                    pixels, attempt, revision, decoder_version])


def capture_guarded(directory: Path, profile: ArchiveProfile, owner: Authority, grant: State,
                    candidate: Candidate, model_path: Path, open_video: Callable, *,
                    attempt: str, revision: str, decoder_version: str,
                    permitted: Callable[[], bool], witness_sink: Callable[[Witness], None],
                    native_sink: Callable | None = None,
                    _track_sink: Callable | None = None,
                    _partial_sink: Callable | None = None,
                    _partial_permitted: Callable[[], bool] | None = None,
                    frame_pixels: tuple[str, ...] | None = None,
                    wait_grid: Callable[[int], None] | None = None) -> tuple[bytes, dict]:
    """Bind the scheduled prefix of real calls to this domain, attempt and input."""
    _partial_gate(_partial_sink, _partial_permitted)
    partial_options = (dict(partial_sink=_partial_sink, partial_permitted=_partial_permitted)
                       if _partial_sink is not None else {})
    if permitted() is not True:
        raise PermissionError("Visual capture unavailable")
    plan = None if frame_pixels is None else frame_plan_digest(
        profile, frame_pixels, attempt=attempt, revision=revision, decoder_version=decoder_version)
    if candidate.frame_plan != plan:
        raise PermissionError("Unbound frame publication plan")
    capacity = len(profile.native_pts) * (2 if plan else 1) + 1
    publisher = (ThreadPoolExecutor(1, "archive-commit") if candidate.overlap_delivery
                 else nullcontext())
    with (owner.load(grant, candidate, model_path, resources=permitted,
                     required_receipts=capacity) as host, publisher as pool):
        class Bound:
            index = 0
            pending: Future[bool] | None = None

            def acknowledge(self) -> None:
                if self.pending is not None:
                    pending, self.pending = self.pending, None
                    pending.result()

            def metadata(self):
                return {**host.metadata(), "domain": grant.domain}

            def detect(self, frame):
                if self.pending is not None:
                    raise RuntimeError("Missing frame acknowledgement")
                if permitted() is not True:
                    raise PermissionError("Visual capture withdrawn")
                pixels = hashlib.sha256(memoryview(frame)).hexdigest()
                i = self.index
                if frame_pixels is not None and pixels != frame_pixels[i]:
                    raise PermissionError("Unwitnessed frame")
                token = _token(grant, attempt, profile, i, pixels)
                output = host.infer(frame, token)
                if frame_pixels is not None:
                    _bottle_box(output, profile.projection.grid_size[::-1])  # Validate every box now.
                    # This record is complete *only* for the authenticated detector input.
                    # It contains no provisional tracker, episode or source-closure claim.
                    rows = [asdict(x) for x in output]
                    record = dict(kind="local-detections/mobile-v2" if profile.mobile else "local-detections/v1",
                                  plan=plan, domain=grant.domain,
                                  generation=grant.generation, recipe=grant.recipe, model=grant.model,
                                  media=profile.sha256, index=i, pts=profile.native_pts[i],
                                  ns=profile.expected_ns[i], pixels=pixels, detections=rows,
                                  grid=profile.projection.grid_size, inference=token)
                    if profile.mobile:
                        record["ticks_per_second"] = profile.time_base.denominator
                    result = _digest([grant.domain, grant.recipe, rows])
                    # Hand off only immutable, validated bytes after the inference
                    # receipt has committed. No provisional tracking data here.
                    key, payload = _digest([plan, token]), _encode(record)

                    def publish() -> bool:
                        return owner.publish(grant, candidate, attempt=key, payload=payload,
                                             inputs=((token, result),), permitted=permitted)

                    if pool is None:
                        publish()
                    else:
                        self.pending = pool.submit(publish)
                self.index += 1
                return output

        bound = Bound()

        def release(index: int) -> None:
            assert wait_grid is not None
            wait_grid(index)
            if permitted() is not True:
                raise PermissionError("Grid release withdrawn")

        def observe(ref, frame, detections, baseline, hybrid):
            # Only the private hybrid calculation may overlap publication.
            # Neither the observer nor the next forward may cross this barrier.
            bound.acknowledge()
            if permitted() is not True:
                raise PermissionError("Visual capture withdrawn")
            if candidate.overlap and ref.frame_index == 0 and hybrid.segment is None:
                # The hybrid arm may skip all subsequent calls after a lost seed.
                # Do not speculate on the next inference or its publication.
                raise ValueError("Overlap requires initial visual support")
            if detections is None:
                if candidate.coreml is not None:
                    raise ValueError("Core ML requires a complete inference schedule")
                host.metadata()  # Check the durable generation even without a forward.
            if native_sink is not None:
                native_sink(ref, frame, detections, baseline, hybrid)

        def retain(witness):
            host.metadata()
            if permitted() is not True:
                raise PermissionError("Visual capture withdrawn")
            witness_sink(witness)

        try:
            return capture(directory, profile, bound, open_video, attempt=attempt, revision=revision,
                           decoder_version=decoder_version, witness_sink=retain, native_sink=observe,
                           overlap_permitted=permitted if candidate.overlap else None,
                           wait_grid=release if wait_grid is not None else None,
                           parallel_recovery=candidate.parallel_recovery, track_sink=_track_sink,
                           **partial_options)
        finally:
            # The decoder and inference workers are already joined, even if
            # tracking failed before observe. Surface any pending commit failure.
            bound.acknowledge()


def deliver_guarded(owner: Authority, grant: State, candidate: Candidate, payload: bytes,
                    profile: ArchiveProfile, witness: Witness, *, permitted: Callable[[], bool]) -> bool:
    """Verify provisional bytes and commit them in the authority's custody journal."""
    if permitted() is not True:
        raise PermissionError("Visual delivery unavailable")
    verify(payload, profile, witness)
    data = json.loads(payload)
    model = data["header"]["model"]
    expected = candidate.coreml.identity() if candidate.coreml else {"backend": "opencv_cpu"}
    if candidate.coreml is not None and any(r["detections"] is None for r in data["frames"]):
        raise PermissionError("Incomplete Core ML schedule")
    if candidate.frame_plan is not None:
        plan = frame_plan_digest(profile, tuple(row["pixels"] for row in data["frames"]),
                                 attempt=witness.attempt, revision=data["header"]["revision"],
                                 decoder_version=data["header"]["pyav"])
        if plan != candidate.frame_plan:
            raise PermissionError("Archive differs from the granted frame plan")
    if (model.get("domain") != grant.domain or model.get("generation") != grant.generation
            or model.get("recipe") != grant.recipe or model["model_sha256"] != grant.model
            or any(_encode(model.get(k)) != _encode(v) for k, v in expected.items())
            or (candidate.parallel_threads != 1
                and data["header"]["threads"] != candidate.parallel_threads)
            or model.get("model_id") != candidate.model_id
            or _encode(model["settings"]) != _encode(asdict(candidate.settings))):
        raise PermissionError("Visual profile not granted")
    receipts = tuple(
        (_token(grant, witness.attempt, profile, row["index"], row["pixels"]),
         _digest([grant.domain, grant.recipe, row["detections"]]))
        for row in data["frames"] if row["detections"] is not None
    )
    return owner.publish(grant, candidate, attempt=witness.attempt, payload=payload,
                         inputs=receipts, permitted=permitted)


def run_local_archive(directory: Path, profile: ArchiveProfile, owner: Authority, grant: State,
                      candidate: Candidate, model_path: Path, open_video: Callable, *,
                      attempt: str, revision: str, decoder_version: str,
                      permitted: Callable[[], bool], witness_sink: Callable[[Witness], None],
                      stage_private: Callable[[bytes], None] | None = None,
                      committed_tracks: Callable | None = None,
                      rim_plan: "RimPlan | None" = None,
                      committed_partials: Callable | None = None,
                      partial_permitted: Callable[[], bool] | None = None,
                      frame_pixels: tuple[str, ...] | None = None,
                      wait_grid: Callable[[int], None] | None = None) -> bool:
    """Local MVP custodian, in a dedicated process (OpenCV settings are global).

    A mobile rim plan replaces committed_tracks and retains only provisional
    measurement intervals until delivery. It requires separate live permission.
    Both sinks are private custody, never consumers. Staging permits retries
    with deliver_guarded after restart, without decoding the source again.
    Only the journal commit publishes. An optional private committed_tracks
    observer runs afterwards, even on an idempotent retry. The capture gate
    must also authorize temporary retention of hybrid tracks in that case.
    Failure there cannot undo a completed visual commit. The separate
    committed_partials observer needs explicit permission for its sparse
    provisional geometry; it receives no pixels or physical witnesses.
    For a paced file, start the clock at decode start. The optional wait_grid
    blocks the reader after resize and before handing off that frame.
    """
    if candidate != Candidate(candidate.model_id, coreml=candidate.coreml,
                              frame_plan=candidate.frame_plan, parallel_threads=candidate.parallel_threads,
                              overlap=candidate.overlap, overlap_delivery=candidate.overlap_delivery,
                              parallel_recovery=candidate.parallel_recovery):
        raise PermissionError("Unsupported local detector settings")
    _partial_gate(committed_partials, partial_permitted)

    def partial_live():
        return (permitted() is True and partial_permitted() is True
                and permitted() is True)

    partials = []
    capture_options = {}
    if rim_plan is not None:
        from tools.contact_rim import bind_rim

        if committed_tracks is not None:
            raise ValueError("Choose one contact observer")
        observe, committed_tracks = bind_rim(rim_plan, profile, attempt, permitted)
        capture_options["native_sink"] = observe
    if committed_partials is not None:
        _partial_gate(committed_partials, partial_live)
        capture_options.update(_partial_sink=partials.append, _partial_permitted=partial_live)
    cv2.setNumThreads(0 if candidate.parallel_threads == 1 else candidate.parallel_threads)
    cv2.ocl.setUseOpenCL(False)
    if cv2.getNumThreads() != candidate.parallel_threads or cv2.ocl.useOpenCL():
        raise RuntimeError("Local CPU profile unavailable")

    seals = []

    def retain(seal: Witness) -> None:
        witness_sink(seal)
        seals.append(seal)

    tracks = []
    payload, report = capture_guarded(
        directory, profile, owner, grant, candidate, model_path, open_video,
        attempt=attempt, revision=revision, decoder_version=decoder_version,
        permitted=permitted, witness_sink=retain, frame_pixels=frame_pixels, wait_grid=wait_grid,
        _track_sink=tracks.append if committed_tracks is not None else None, **capture_options)
    seal, = seals
    _partial_gate(committed_partials, partial_live if committed_partials is not None else None)
    if stage_private is not None:
        if permitted() is not True:
            raise PermissionError("Private staging unavailable")
        stage_private(payload)
    added = deliver_guarded(owner, grant, candidate, payload, profile, seal, permitted=permitted)
    if committed_tracks is not None:
        if permitted() is not True:
            raise PermissionError("Contact evaluation withdrawn")
        committed_tracks(profile, seal, tuple(tracks),
                         report["source_closed"] is True and report["native_pts_verified"] is True,
                         permitted)
    if committed_partials is not None:
        _partial_gate(committed_partials, partial_live)
        committed_partials(profile, seal, tuple(partials),
                           report["source_closed"] is True and report["native_pts_verified"] is True,
                           partial_live)
    return added


def mobile_coverage(payload: bytes, profile: ArchiveProfile, witness: Witness, *,
                    permitted: Callable[[], bool]) -> dict:
    """Compare support on one verified mobile timeline, without rerunning inference."""
    def gate():
        if permitted() is not True:
            raise PermissionError("Mobile review unavailable")

    gate()
    _require(profile.mobile is True)
    closure = verify(payload, profile, witness)
    gate()
    frames = json.loads(payload)["frames"]
    hz = profile.clock_hz()
    limit = TrackingProfile().max_gap_ns
    ticks = dict(both=0, baseline_only=0, hybrid_only=0, neither=0, clock_gap=0)
    intervals = []

    def linked(a, b, name):
        segment = a[name]["segment"]
        return segment is not None and segment == b[name]["segment"]

    for a, b in zip(frames, frames[1:]):
        gate()
        dt = b["pts"] - a["pts"]
        if dt * 10**9 > limit * hz:
            kind = "clock_gap"
        else:
            base = linked(a, b, "baseline")
            hybrid = linked(a, b, "hybrid")
            if base:
                kind = "both" if hybrid else "baseline_only"
            else:
                kind = "hybrid_only" if hybrid else "neither"
        ticks[kind] += dt
        intervals.append((a["pts"], b["pts"], kind))
    empty = tuple(row["pts"] for row in frames if row["detections"] == [])
    skipped = tuple(row["pts"] for row in frames if row["detections"] is None)
    gate()
    return dict(attempt=witness.attempt, frames=len(frames), calls=closure["detector_calls"],
                empty_pts=empty, skipped_pts=skipped, ticks_per_second=hz, max_gap_ns=limit,
                span_ticks=frames[-1]["pts"] - frames[0]["pts"], ticks=ticks,
                intervals=tuple(intervals), physical=closure["physical"])
