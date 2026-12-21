"""Experimental, local YOLOX-S. No native Apple dependency at import time."""

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
import platform
import tempfile
import time

import numpy as np

from . import detection
from .detection import Detection, DetectionSettings


BACKEND = "ort_coreml_mlprogram"
_ORT = "1.32.0"
_ML = "CoreMLExecutionProvider"
_CPU = "CPUExecutionProvider"
_OPTIONS = dict(ModelFormat="MLProgram", MLComputeUnits="ALL", RequireStaticInputShapes="1")
_MAX_FILES = 32
_MAX_BYTES = 96 * 1024**2
_Files = tuple[tuple[str, bytes], ...]


def _runtime():
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("Core ML requires native Apple silicon")
    import onnxruntime as rt

    if rt.__version__ != _ORT or _ML not in rt.get_available_providers():
        raise RuntimeError("Required Core ML provider unavailable")
    return rt


def _session(payload: bytes, root: Path):
    rt = _runtime()
    options = rt.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.add_session_config_entry("session.record_ep_graph_assignment_info", "1")
    session = rt.InferenceSession(
        payload, sess_options=options, enable_fallback=False,
        providers=[(_ML, dict(_OPTIONS, ModelCacheDirectory=str(root))), _CPU],
    )
    session.disable_fallback()
    # Provider availability alone does not imply a single node was assigned.
    assignments = session.get_provider_graph_assignment_info()
    nodes = {a.ep_name: a.get_nodes() for a in assignments}
    if (session.get_providers() != [_ML, _CPU] or len(assignments) != 2
            or len(nodes.get(_ML, ())) != 271
            or [n.op_type for n in nodes.get(_CPU, ())] != ["SpaceToDepth"]):
        raise RuntimeError("Unexpected Core ML partition")
    for args, name, shape in ((session.get_inputs(), "images", [1, 3, 640, 640]),
                              (session.get_outputs(), "output", [1, 8400, 85])):
        arg, = args
        if (arg.name, arg.type, arg.shape) != (name, "tensor(float)", shape):
            raise ValueError("Unexpected YOLOX-S tensor contract")
    return session


def _snapshot(root: Path) -> _Files:
    files = []
    total = 0
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Unexpected cache link")
        if path.is_dir():
            continue
        total += path.stat().st_size
        if not path.is_file() or total > _MAX_BYTES or len(files) >= _MAX_FILES:
            raise ValueError("Invalid Core ML package")
        files.append((path.relative_to(root).as_posix(), path.read_bytes()))
    return tuple(files)


def _digest(files: _Files) -> str:
    # Check bounds and canonical relative paths before restoring even one member.
    if type(files) is not tuple or not 0 < len(files) <= _MAX_FILES:
        raise ValueError("Invalid converted package")
    total = 0
    names = set()
    for name, data in files:
        if (type(name) is not str or not name or Path(name).is_absolute()
                or ".." in Path(name).parts or Path(name).as_posix() != name
                or name in names or type(data) is not bytes):
            raise ValueError("Invalid converted package member")
        names.add(name)
        total += len(data)
    if total > _MAX_BYTES or not any(
        name.endswith("/compiled_model.mlmodelc/model.mil") and data for name, data in files
    ):
        raise ValueError("Invalid converted MLProgram")
    entries = [(name, len(data), hashlib.sha256(data).hexdigest()) for name, data in files]
    return hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Program:
    """Custodian-produced immutable bytes. Never deserialize from an external cache."""

    sha256: str
    macos: str
    files: _Files = field(repr=False, compare=False)

    def identity(self) -> dict:
        return dict(backend=BACKEND, converted_sha256=self.sha256, ort=_ORT,
                    macos=self.macos, machine="arm64", options=dict(_OPTIONS),
                    coreml_nodes=271, cpu_nodes=["SpaceToDepth"], threads=1,
                    precision="float32-io/native-internal", conversion="ort-mlprogram/v1",
                    recheck="full-byte-equality/v1")


def convert(path: Path) -> Program:
    """Provision before granting. Convert only verified bytes, in a fresh private directory."""
    payload = detection._verified_model_bytes(path, detection.MODEL_SIZE_BYTES, detection.MODEL_SHA256)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        session = _session(payload, root)
        del session
        files = _snapshot(root)
    return Program(_digest(files), platform.mac_ver()[0], files)


class CoreMLDetector:
    """One session per guarded host; no shared or mutable on-disk cache."""

    def __init__(self, path: Path, settings: DetectionSettings, program: Program):
        start = time.perf_counter()
        payload = detection._verified_model_bytes(path, detection.MODEL_SIZE_BYTES, detection.MODEL_SHA256)
        if (program.macos != platform.mac_ver()[0] or _digest(program.files) != program.sha256):
            raise ValueError("Invalid converted model or platform")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, data in program.files:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(data)
            self._session = _session(payload, root)
            if _snapshot(root) != program.files:
                raise ValueError("Core ML package changed during load")
        self.settings = settings
        self._program = program
        self._source = payload
        self.load_wall_seconds = time.perf_counter() - start

    def recheck(self, path: Path) -> None:
        """Read every byte again after each forward against the SHA-verified immutable input."""
        path = Path(path)
        if not path.is_file():
            raise ValueError("Missing local model")
        offset = 0
        # Local to this check: short reads cannot bring in a stale suffix.
        block = memoryview(bytearray(1024 * 1024))
        with path.open("rb", buffering=0) as stream:
            while True:
                n = stream.readinto(block)
                if n == 0:
                    break
                if n is None or not self._source.startswith(block[:n], offset):
                    raise ValueError("Model changed after load")
                offset += n
        if offset != len(self._source):
            raise ValueError("Truncated local model")

    def _forward(self, blob: np.ndarray) -> np.ndarray:
        output, = self._session.run(["output"], {"images": blob})
        return output

    def detect(self, frame: np.ndarray) -> tuple[Detection, ...]:
        size = detection.bgr_frame_size(frame)
        blob, scales = detection.prepare_input(frame)
        return detection.decode_output(self._forward(blob), size, scales, self.settings)

    def metadata(self) -> dict:
        return dict(model_id=detection.MODEL_ID, model_sha256=detection.MODEL_SHA256,
                    model_size_bytes=detection.MODEL_SIZE_BYTES, input_size=[640, 640],
                    settings=asdict(self.settings), load_wall_seconds=self.load_wall_seconds,
                    score_calibrated=False, **self._program.identity())
