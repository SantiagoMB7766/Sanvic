"""Capture one authorized DEV Bottle arm in a dedicated local CPU process.

The trusted host authenticates the plan *before* opening the data. There is
deliberately no command-line grant or default authorization.
"""
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import math
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns

import cv2
import numpy as np

from sanvic import detection, nanodet
from sanvic.images import bgr_frame_size
from sanvic.object_dataset import _JSONLReader
from sanvic.predict_image_corpus import predict_image_partition
from tools import bottle_handoff as handoff
from tools.mvp16 import canonical, fingerprint
from tools.physical_host_preflight import checkout_revision
from tools.support_objects import Receipt
from tools.support_provenance import digest


@dataclass(frozen=True, slots=True)
class Request:
    """All paths belong to a stable, private, single-writer workspace."""

    corpus: handoff.Corpus
    plan: Path
    plan_sha256: str
    schedule: Path
    media_root: Path
    role: str
    weights: Path
    destination: Path

    def __post_init__(self) -> None:
        if (type(self.corpus) is not handoff.Corpus or not digest(self.plan_sha256)
                or type(self.role) is not str or self.role not in ("baseline", "candidate")):
            raise ValueError("Invalid production request")
        for path in (self.plan, self.schedule, self.media_root, self.weights, self.destination,
                     self.corpus.manifest, self.corpus.media_index, self.corpus.provenance,
                     self.corpus.annotations):
            if (not isinstance(path, Path) or not path.is_absolute()
                    or path.anchor.startswith(("\\\\", "//")) or ".." in path.parts):
                raise ValueError("Expected explicit local paths")


@dataclass(frozen=True, slots=True)
class Production:
    """Keep delivery.seal in authenticated custody separate from the files."""

    delivery: handoff.Delivery
    report: dict
    detect_wall_ns: tuple[int, ...]
    detect_cpu_ns: tuple[int, ...]


def environment() -> dict:
    """Read the actual producer settings; never replace the thread count with a request."""
    return dict(python=platform.python_version(), numpy=np.__version__, opencv=cv2.__version__,
                os=platform.system(), architecture=platform.machine(),
                opencv_threads_reported=cv2.getNumThreads(), opencl=cv2.ocl.useOpenCL())


def _check_host(plan: dict) -> None:
    local = checkout_revision()
    if (local["sha"] is None or local["sha"] != plan.get("revision")
            or local["tracked_changes"] is not False or local["untracked_files"] is not False
            or plan.get("metadata", {}).get("environment") != environment()):
        raise ValueError("Unverified checkout or unexpected CPU environment")


def _load(role: str, weights: Path) -> detection.ObjectDetector:
    if weights.is_symlink() or not weights.is_file():
        raise ValueError("Expected a regular local model")
    # Both constructors verify the full ONNX payload before parsing it.
    if role == "baseline":
        return detection.YoloXDetector(weights)
    return nanodet.NanoDetDetector(weights)


def _schedule(request: Request, plan: dict, images: list[handoff._Image]) -> list[dict]:
    # Only small canonical receipt rows are useful. Never retain arbitrary
    # unverified JSONL in memory or copy a received ledger into the output.
    with handoff._regular(request.schedule) as stream:
        ledger = handoff._ledger(stream, images)
        if any(plan.get(k) != v for k, v in ledger.items()):
            raise ValueError("Native schedule differs from the external plan")
        stream.seek(0)
        reader = _JSONLReader(stream, max_line_bytes=32 * 1024)
        expected = [reader._read_json() for _ in images]
        if stream.read(1) or reader._hash.hexdigest() != ledger["admissions_sha256"]:
            raise ValueError("Native schedule changed during preparation")
        return expected


def _capture(
    request: Request, plan: dict, images: list[handoff._Image], expected: list[dict],
    stage: Path, check: Callable[[], None],
) -> Production:
    wall: list[int] = []
    cpu: list[int] = []
    profile = plan["models"][request.role]["detector"]
    metadata = plan["metadata"]
    predictions, receipts = stage/"predictions.jsonl", stage/"receipts.jsonl"

    class Witness:
        def __init__(self) -> None:
            check()
            self.detector = _load(request.role, request.weights)
            check()
            self.info = self.detector.metadata()
            elapsed = self.info.get("load_wall_seconds")
            if (type(elapsed) is not float or not math.isfinite(elapsed) or elapsed < 0
                    or canonical(self.info) != canonical(dict(profile, load_wall_seconds=elapsed))):
                raise ValueError("Unexpected adapter, settings or weights")

        def metadata(self) -> dict:
            check()
            return self.info

        def detect(self, frame: np.ndarray) -> tuple[detection.Detection, ...]:
            check()
            i = len(wall)
            if i >= len(images) or not frame.flags.c_contiguous:
                raise ValueError("Unexpected forward or non-contiguous image")
            height, width = bgr_frame_size(frame)
            pixels = sha256(memoryview(frame)).hexdigest()
            observed = Receipt((images[i][0].session_id, 0), pixels, width, height,
                               None, None, tuple(expected[i]["conditions"]))
            line = canonical(vars(observed))
            if line != canonical(expected[i]):
                raise ValueError("Unexpected native image before inference")
            check()
            start, started_cpu = perf_counter_ns(), process_time_ns()
            result = self.detector.detect(frame)
            cpu.append(process_time_ns()-started_cpu)
            wall.append(perf_counter_ns()-start)
            check()
            if sha256(memoryview(frame)).hexdigest() != pixels:
                raise ValueError("Adapter mutated native input")
            sink.write((line + "\n").encode())
            check()
            return result

    with ExitStack() as stack:
        corpus = request.corpus
        streams = []
        for source, key in ((corpus.manifest, "manifest_sha256"),
                            (corpus.media_index, "media_index_sha256"),
                            (corpus.provenance, "image_provenance_sha256"),
                            (corpus.annotations, "reference_sha256")):
            check()
            source_file = stack.enter_context(handoff._regular(source))
            # Use these exact pinned inputs for the predictor, including
            # implicit assignment of each detector call to the next session.
            raw = source_file.read(32 * 1024**2 + 1)
            if len(raw) > 32 * 1024**2 or sha256(raw).hexdigest() != metadata[key]:
                raise ValueError("Unbound predictor input")
            streams.append(BytesIO(raw))
        check()
        sink = stack.enter_context(receipts.open("xb"))
        report = predict_image_partition(
            *streams, request.media_root, predictions, Witness, partition=corpus.partition,
            max_forwards=metadata["max_forwards"],
        )
    check()
    if len(wall) != len(images) or report["frames_exported"] != len(images):
        raise ValueError("Incomplete production")
    with handoff._regular(receipts) as stream:
        ledger = handoff._ledger(stream, images)
    if any(plan[k] != v for k, v in ledger.items()):
        raise ValueError("Produced receipts differ from the schedule")
    export = handoff._export(predictions, images, metadata, profile)
    seal = fingerprint([request.plan_sha256, request.role, export, ledger["admissions_sha256"]])
    delivery = handoff.Delivery(request.destination/predictions.name,
                                request.destination/receipts.name, seal)
    return Production(delivery, report, tuple(wall), tuple(cpu))


def produce(request: Request, *, current: Callable[[Request], bool]) -> Production:
    """Produce a single sealed pair of files; failure publishes neither.

    current must authenticate the operator, paths, plan, exact copies, role,
    reference, media, inference, output and retention scope at each call.
    A check cannot interrupt native work or IO already in progress.
    """
    if type(request) is not Request:
        raise ValueError("Expected a production request")

    def check() -> None:
        if current(request) is not True:
            raise PermissionError("No current grant for this exact production")

    check()
    dest = request.destination
    if (dest.is_symlink() or dest.exists() or dest.parent.resolve(strict=True) != dest.parent
            or any((p/".git").exists() for p in dest.parents)
            or request.media_root.resolve(strict=True) != request.media_root
            or dest.is_relative_to(request.media_root)):
        raise ValueError("Expected a new private destination outside the checkout and media")
    plan = handoff._document(request.plan, request.plan_sha256)
    if (type(plan.get("metadata")) is not dict
            or plan["metadata"].get("partition") != request.corpus.partition):
        raise ValueError("Mismatched DEV partition")
    _check_host(plan)
    check()
    identity, images = handoff._inventory(request.corpus)
    check()
    expected = _schedule(request, plan, images)
    ledger = {k: plan[k] for k in ("admissions_sha256", "geometry_sha256")}
    rebuilt = handoff._plan(identity, images, ledger, plan["revision"], environment(),
                            plan["metadata"].get("max_forwards"))
    if canonical(rebuilt) != canonical(plan):
        raise ValueError("Plan does not match the authorized corpus or model profiles")
    check()
    with TemporaryDirectory(prefix=".bottle-", dir=dest.parent) as temp:
        stage = Path(temp)
        result = _capture(request, plan, images, expected, stage, check)
        _check_host(plan)
        check()
        if dest.exists() or dest.is_symlink():
            raise FileExistsError("Destination appeared during production")
        stage.rename(dest)
        return result
