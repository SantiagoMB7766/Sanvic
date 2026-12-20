"""Native input receipts for isolated, pre-authorized object validation."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from time import perf_counter_ns, process_time_ns

import numpy as np

from sanvic.detection import Detection, DetectionSettings, ObjectDetector
from sanvic.images import bgr_frame_size
from sanvic.predict_image_corpus import predict_image_partition
from sanvic.prepare_image_corpus import image_sessions
from tools.mvp16 import canonical, fingerprint


@dataclass(frozen=True)
class Input:
    key: str
    width: int
    height: int
    pixels: str
    conditions: tuple[str, ...]


@dataclass(frozen=True)
class Validation:
    run: str
    candidate: str
    manifest: str
    source: str
    reference: str
    settings: DetectionSettings
    # Ordered by prepared session. Labels describe conditions, not predictions.
    schedule: tuple[Input, ...]
    admissions: str

    @property
    def seal(self) -> str:
        return fingerprint(asdict(self))


def _timing(values: list[int]) -> dict:
    ordered = sorted(values)
    return {"sum": sum(values), **{f"p{p}": ordered[(p*len(values)-1)//100] for p in (50, 95, 99)}}


def capture_validation(plan: Validation, *, manifest: bytes, index: bytes, provenance: bytes,
                       annotations: bytes, media_root: Path, factory: Callable[[], ObjectDetector],
                       permitted: Callable[[str], bool]) -> dict:
    """Run the established image path, only with an externally authorized plan.

    Caller guarantees isolated validation-only inputs and #325 preflight before
    entry. Every row must be admitted; this profile does not model subsampling.
    Partial predictions never leave the private temporary directory.
    """
    seal = plan.seal

    def check() -> None:
        if permitted(seal) is not True:
            raise PermissionError("Missing validation authorization")

    check()
    if (any(not re.fullmatch("[a-f0-9]{64}", v) for v in (
            plan.run, plan.candidate, plan.manifest, plan.source, plan.reference, plan.admissions))
            or sha256(manifest).hexdigest() != plan.manifest
            or sha256(annotations).hexdigest() != plan.reference
            or fingerprint([sha256(index).hexdigest(), sha256(provenance).hexdigest()]) != plan.source):
        raise ValueError("Unbound validation input")
    sessions, _ = image_sessions(BytesIO(manifest))
    if not sessions or len(sessions) != len(plan.schedule) or type(plan.schedule) is not tuple:
        raise ValueError("Incomplete admission schedule")
    for session, row in zip(sessions, plan.schedule, strict=True):
        conditions = row.conditions
        if (session.partition != "validation" or session.session_id != row.key
                or not re.fullmatch("[a-f0-9]{64}", row.pixels)
                or not all(type(v) is int and v > 0 for v in (row.width, row.height))
                or type(conditions) is not tuple or len(set(conditions)) != len(conditions)
                or not all(type(c) is str and 0 < len(c) <= 64 for c in conditions)):
            raise ValueError("Incompatible validation session")

    receipts: list[dict] = []
    stamp_ns: list[int] = []
    detect_ns: list[int] = []
    cpu_ns: list[int] = []
    ledger = sha256()

    class Witness:
        def __init__(self):
            check()
            self.detector = factory()
            self.info = self.detector.metadata()
            if (self.info.get("model_sha256") != plan.candidate
                    or canonical(self.info.get("settings")) != canonical(asdict(plan.settings))):
                raise ValueError("Changed detector or operating point")

        def metadata(self) -> dict:
            return self.info

        def detect(self, frame: np.ndarray) -> tuple[Detection, ...]:
            check()
            expected = plan.schedule[len(receipts)]
            height, width = bgr_frame_size(frame)
            if not frame.flags.c_contiguous:
                raise ValueError("Expected contiguous decoded BGR")
            start = perf_counter_ns()
            pixels = sha256(memoryview(frame)).hexdigest()
            if (pixels, width, height) != (expected.pixels, expected.width, expected.height):
                raise ValueError("Unexpected native BGR or dimensions")
            receipt = dict(key=(expected.key, 0), pixels=pixels, width=width, height=height,
                           pts_ns=None, rejected=None, conditions=expected.conditions)
            ledger.update((canonical(receipt)+"\n").encode())
            stamp_ns.append(perf_counter_ns()-start)
            start, cpu = perf_counter_ns(), process_time_ns()
            objects = self.detector.detect(frame)
            cpu_ns.append(process_time_ns()-cpu)
            detect_ns.append(perf_counter_ns()-start)
            check()
            receipts.append(receipt)
            return objects

    with TemporaryDirectory() as temp:
        output = Path(temp)/"rows.jsonl"
        report = predict_image_partition(
            BytesIO(manifest), BytesIO(index), BytesIO(provenance), BytesIO(annotations),
            media_root, output, Witness, partition="validation", settings=plan.settings,
            max_forwards=len(sessions))
        if len(receipts) != len(sessions) or ledger.hexdigest() != plan.admissions:
            raise ValueError("Native validation admissions changed")
        payload = output.read_bytes()
    check()
    return dict(plan=seal, run=plan.run, predictions=payload, receipts=tuple(receipts),
                export_seal=fingerprint([plan.run, sha256(payload).hexdigest()]), report=report,
                receipt_wall_ns=_timing(stamp_ns), detect_wall_ns=_timing(detect_ns),
                detect_cpu_ns=_timing(cpu_ns))
