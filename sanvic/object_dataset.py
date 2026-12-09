"""Bounded JSONL object datasets with explicit ordering and completion checks."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile
from typing import BinaryIO, TextIO

from .object_evaluation import Box, ObjectBox, ObjectPrediction


MAX_LINE_BYTES = 262144
_SESSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", re.ASCII)


def validate_session(session: str) -> None:
    if not isinstance(session, str) or not _SESSION.fullmatch(session):
        raise ValueError("Expected a pseudonymous session ID of 1-64 ASCII characters")


def _index(value: object) -> None:
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError("Expected a nonnegative integer frame index below 2**63")


def _number(value: object) -> float:
    if type(value) is not int and type(value) is not float:
        raise ValueError("Expected a finite JSON number")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("JSON number out of range") from exc
    if not math.isfinite(result):
        raise ValueError("Expected a finite JSON number")
    return result


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("Nonfinite JSON constant")


@dataclass(frozen=True, slots=True)
class FrameRecord:
    session_id: str
    frame_index: int
    reference: tuple[ObjectBox, ...] = ()
    predicted: tuple[ObjectPrediction, ...] = ()

    @property
    def key(self) -> tuple[str, int]:
        return self.session_id, self.frame_index


class _JSONLReader:
    """Shared bounded parser; schema/completion validation belongs to callers."""

    def __init__(self, stream: BinaryIO, max_line_bytes: int = MAX_LINE_BYTES) -> None:
        if (
            type(max_line_bytes) is not int
            or not 128 <= max_line_bytes <= MAX_LINE_BYTES
        ):
            raise ValueError("Invalid JSONL line capacity")
        self.stream, self.max_line_bytes = stream, max_line_bytes
        self._line = 0
        self._hash = hashlib.sha256()

    def _read_json(self) -> dict:
        raw = self.stream.readline(self.max_line_bytes + 1)
        self._line += 1
        if not raw:
            raise ValueError("Dataset is incomplete: missing manifest or end record")
        if len(raw) > self.max_line_bytes:
            raise ValueError("Dataset line exceeds byte limit")
        self._hash.update(raw)
        try:
            value = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_unique_object,
                parse_constant=_reject_constant,
                parse_float=lambda value: _number(float(value)),
            )
        except (ValueError, UnicodeError, RecursionError) as exc:
            # Never include raw annotations or a private path in error messages.
            raise ValueError(f"Invalid JSONL at line {self._line}") from exc
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object per dataset line")
        return value


class FrameReader(_JSONLReader, Iterator[FrameRecord]):
    """Consume one row at a time; hash is available only after valid completion."""

    def __init__(
        self,
        stream: BinaryIO,
        role: str,
        *,
        num_classes: int = 80,
        max_boxes: int = 500,
        max_line_bytes: int = MAX_LINE_BYTES,
    ) -> None:
        if (
            role not in ("reference", "predictions")
            or type(num_classes) is not int
            or not 1 <= num_classes <= 1000
            or type(max_boxes) is not int
            or not 1 <= max_boxes <= 1000
        ):
            raise ValueError("Invalid dataset reader configuration")
        super().__init__(stream, max_line_bytes)
        self.role = role
        self.num_classes, self.max_boxes = num_classes, max_boxes
        self.records = 0
        self._last_key: tuple[str, int] | None = None
        self._complete = False
        self._failed = False
        manifest = self._read_json()
        required = {"kind", "schema_version", "role"} | (
            {"score_floor"} if role == "predictions" else set()
        )
        if (
            not required <= manifest.keys()
            or set(manifest) - required - {"metadata"}
            or manifest.get("kind") != "manifest"
            or type(manifest.get("schema_version")) is not int
            or manifest["schema_version"] != 1
            or manifest.get("role") != role
            or not isinstance(manifest.get("metadata", {}), dict)
        ):
            raise ValueError("Invalid dataset manifest or role")
        self.score_floor = (
            _number(manifest["score_floor"]) if role == "predictions" else None
        )
        if self.score_floor is not None and not 0 <= self.score_floor <= 1:
            raise ValueError("Invalid prediction export score floor")

    def __iter__(self) -> "FrameReader":
        return self

    def __next__(self) -> FrameRecord:
        if self._failed:
            raise ValueError("Dataset reader cannot resume after a validation failure")
        try:
            return self._next_frame()
        except (ValueError, OSError, TypeError):
            self._failed = True
            raise

    def _next_frame(self) -> FrameRecord:
        if self._complete:
            raise StopIteration
        value = self._read_json()
        if value.get("kind") == "end":
            if (
                set(value) != {"kind", "records"}
                or type(value["records"]) is not int
                or value["records"] != self.records
                or self.stream.read(1)
            ):
                raise ValueError(
                    "Invalid completion record, record count or trailing data"
                )
            self._complete = True
            raise StopIteration
        if (
            set(value) != {"kind", "session_id", "frame_index", "objects"}
            or value["kind"] != "frame"
            or not isinstance(value["objects"], list)
            or len(value["objects"]) > self.max_boxes
        ):
            raise ValueError("Invalid frame schema or box capacity exceeded")
        validate_session(value["session_id"])
        _index(value["frame_index"])
        key = value["session_id"], value["frame_index"]
        if self._last_key is not None and key <= self._last_key:
            raise ValueError(
                "Dataset keys must be strictly sorted by session and frame"
            )
        references, predictions = [], []
        for item in value["objects"]:
            fields = {"class_id", "box"} | (
                {"score"} if self.role == "predictions" else set()
            )
            if (
                not isinstance(item, dict)
                or set(item) != fields
                or type(item["class_id"]) is not int
                or not 0 <= item["class_id"] < self.num_classes
                or not isinstance(item["box"], list)
                or len(item["box"]) != 4
            ):
                raise ValueError("Invalid object schema, class or box")
            object_box = ObjectBox(
                item["class_id"], Box(*(_number(v) for v in item["box"]))
            )
            if self.role == "predictions":
                prediction = ObjectPrediction(object_box, _number(item["score"]))
                if self.score_floor is None or prediction.score < self.score_floor:
                    raise ValueError("Prediction score is below declared export floor")
                predictions.append(prediction)
            else:
                references.append(object_box)
        self._last_key = key
        self.records += 1
        return FrameRecord(*key, tuple(references), tuple(predictions))

    @property
    def sha256(self) -> str:
        if not self._complete:
            raise RuntimeError("Dataset has not been fully validated")
        return self._hash.hexdigest()


@contextmanager
def new_output(path: Path) -> Iterator[TextIO]:
    """Publish a complete file exclusively; never replace an existing target.

    Hard-link publication in the same directory is atomic and refuses races.
    Filesystems without hard-link support fail without publishing partial data.
    """
    if path.exists() or path.is_symlink():
        raise FileExistsError("Output already exists; choose a new output file")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=".sanvic-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            yield handle
            handle.flush()
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _write_json(handle: TextIO, record: dict) -> None:
    text = json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n"
    if len(text.encode("utf-8")) > MAX_LINE_BYTES:
        raise ValueError("Export line exceeds byte limit")
    handle.write(text)


class PredictionWriter:
    """Validated complete inference stream; independent of the in-memory tail."""

    def __init__(
        self, handle: TextIO, session_id: str, metadata: dict, score_floor: float = 0
    ) -> None:
        validate_session(session_id)
        if not isinstance(metadata, dict):
            raise ValueError("Expected a JSON object for export metadata")
        try:
            # Only once per stream, never per frame. Reject key coercions that
            # would emit duplicates our strict reader cannot consume, even nested.
            text = json.dumps(metadata, allow_nan=False, separators=(",", ":"))
            if len(text.encode("utf-8")) > MAX_LINE_BYTES:
                raise ValueError("Export metadata exceeds byte limit")
            json.loads(text, object_pairs_hook=_unique_object)
        except (TypeError, ValueError, RecursionError, UnicodeError) as exc:
            raise ValueError("Invalid export metadata") from exc
        self.score_floor = _number(score_floor)
        if not 0 <= self.score_floor <= 1:
            raise ValueError("Invalid export score floor")
        self.handle, self.session_id = handle, session_id
        self.records, self._last_frame = 0, -1
        self._finished = False
        _write_json(
            handle,
            {
                "kind": "manifest",
                "schema_version": 1,
                "role": "predictions",
                "score_floor": self.score_floor,
                "metadata": metadata,
            },
        )

    def write(self, frame_index: int, objects: tuple[ObjectPrediction, ...]) -> None:
        _index(frame_index)
        if self._finished or frame_index <= self._last_frame or len(objects) > 500:
            raise ValueError("Invalid export order, state or object count")
        items = []
        for prediction in objects:
            if (
                not isinstance(prediction, ObjectPrediction)
                or prediction.object.class_id >= 80
                or prediction.score < self.score_floor
            ):
                raise ValueError("Expected validated COCO object predictions")
            box = prediction.object.box
            items.append(
                {
                    "class_id": prediction.object.class_id,
                    "box": [box.x1, box.y1, box.x2, box.y2],
                    "score": prediction.score,
                }
            )
        _write_json(
            self.handle,
            {
                "kind": "frame",
                "session_id": self.session_id,
                "frame_index": frame_index,
                "objects": items,
            },
        )
        self.records += 1
        self._last_frame = frame_index

    def finish(self) -> None:
        if self._finished:
            raise RuntimeError("Prediction export already finished")
        _write_json(self.handle, {"kind": "end", "records": self.records})
        self._finished = True
