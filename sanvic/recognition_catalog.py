"""Private local persistence for the experimental recognition lab."""

import json
import os
import secrets
import stat
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .object_prototypes import ObjectPrototypes
from .offline_object_recognition import (
    MODEL_ID,
    MODEL_SHA256,
    NORMALIZATION_VERSION,
    PREPROCESSING_VERSION,
    MobileNetEmbedding,
)

try:
    import fcntl
except ImportError:
    fcntl = None


MAX_BYTES = 2 * 1024**2
MAX_CLASSES = MAX_EXAMPLES = 64
_MAX_REVISION = 2**63 - 1
_DIMENSION = MobileNetEmbedding.dimension
_EXTRACTOR = {
    "id": MODEL_ID,
    "sha256": MODEL_SHA256,
    "dimension": _DIMENSION,
    "preprocessing_version": PREPROCESSING_VERSION,
    "normalization": NORMALIZATION_VERSION,
}
DINOV2_ID = "facebook/dinov2-small"
DINOV2_REVISION = "ed25f3a31f01632728cabb09d1542f84ab7b0056"
DINOV2_SHA256 = "ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1"
DINOV2_DIMENSION = 384


@dataclass(frozen=True)
class _CatalogFormat:
    schema: int
    dimension: int
    identity: dict[str, str | int]


_FORMATS = {
    "mobilenet": _CatalogFormat(1, _DIMENSION, _EXTRACTOR),
    "dinov2-small": _CatalogFormat(2, DINOV2_DIMENSION, {
        "id": DINOV2_ID,
        "model_revision": DINOV2_REVISION,
        "sha256": DINOV2_SHA256,
        "dimension": DINOV2_DIMENSION,
        "preprocessing_version": PREPROCESSING_VERSION,
        "output": "last_hidden_state.cls.fp32-v1",
        "normalization": NORMALIZATION_VERSION,
    }),
}


@dataclass(frozen=True)
class CatalogSnapshot:
    revision: int
    prototypes: ObjectPrototypes


def _new_prototypes(dimension: int) -> ObjectPrototypes:
    return ObjectPrototypes(dimension, max_classes=MAX_CLASSES, max_examples=MAX_EXAMPLES)


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate catalog JSON key")
        result[key] = value
    return result


def _reject_constant(_token: str) -> None:
    raise ValueError("nonfinite catalog JSON number")


def _bounded_int(token: str) -> int:
    if len(token) > 20:  # Optional sign and at most 19 decimal digits.
        raise ValueError("catalog integer exceeds digit limit")
    return int(token)


def _decode(payload: bytes, profile: _CatalogFormat) -> CatalogSnapshot:
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_pairs,
                          parse_constant=_reject_constant, parse_int=_bounded_int)
    except RecursionError as error:
        raise ValueError("catalog JSON is too deeply nested") from error
    if type(data) is not dict or data.keys() != {
        "schema_version", "revision", "extractor", "categories",
    }:
        raise ValueError("invalid catalog schema")
    if type(data["schema_version"]) is not int or data["schema_version"] != profile.schema:
        raise ValueError("unsupported catalog schema version")
    revision = data["revision"]
    if type(revision) is not int or not 0 <= revision <= _MAX_REVISION:
        raise ValueError("invalid catalog revision")
    extractor = data["extractor"]
    identity = profile.identity
    if (type(extractor) is not dict or extractor.keys() != identity.keys()
            or any(type(extractor[key]) is not type(value) or extractor[key] != value
                   for key, value in identity.items())):
        raise ValueError("incompatible catalog extractor")
    categories = data["categories"]
    if type(categories) is not dict or len(categories) > MAX_CLASSES:
        raise ValueError("invalid catalog categories")
    prototypes = _new_prototypes(profile.dimension)
    for label, entry in categories.items():
        if type(entry) is not dict or entry.keys() != {"count", "sum"}:
            raise ValueError("invalid category record")
        total = entry["sum"]
        if (type(total) is not list or len(total) != profile.dimension
                or any(type(value) not in (int, float) or not -65 <= value <= 65
                       for value in total)):
            raise ValueError("invalid catalog sum")
        prototypes.restore_sum(label, entry["count"], np.asarray(total, dtype=np.float64))
    return CatalogSnapshot(revision, prototypes)


def _encode(snapshot: CatalogSnapshot, profile: _CatalogFormat) -> bytes:
    counts = snapshot.prototypes.counts()
    payload = json.dumps({
        "schema_version": profile.schema,
        "revision": snapshot.revision,
        "extractor": profile.identity,
        "categories": {
            label: {"count": counts[label], "sum": total}
            for label, total in snapshot.prototypes.sums().items()
        },
    }, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(payload) > MAX_BYTES:
        raise ValueError("catalog exceeds byte limit")
    return payload


def _check_private(fd: int, *, directory: bool = False) -> os.stat_result:
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("catalog directory and files must be owned and private")
    if directory:
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("expected a private catalog directory")
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("expected a regular catalog file without hard links")
    return info


@contextmanager
def _locked_directory(parent: Path) -> Iterator[int]:
    if fcntl is None:
        raise ValueError("persistent catalogs require a local POSIX filesystem")
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        _check_private(fd, directory=True)
        # This inode is never replaced or removed, including during recovery.
        lock = os.open(".recognition.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW
                       | os.O_NONBLOCK, 0o600, dir_fd=fd)
        try:
            _check_private(lock)
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ValueError("catalog directory is busy; retry after the other operation") from error
            yield fd
        finally:
            os.close(lock)
    finally:
        os.close(fd)


def _read(fd: int, name: str) -> bytes:
    source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(source, "rb") as handle:
        info = _check_private(handle.fileno())
        if not 0 < info.st_size <= MAX_BYTES:
            raise ValueError("catalog exceeds byte limit or is empty")
        payload = handle.read(MAX_BYTES + 1)
        if len(payload) != info.st_size:
            raise ValueError("catalog file size changed during read")
    return payload


def _require_absent(fd: int, name: str) -> None:
    try:
        os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise FileExistsError(f"catalog destination already exists: {name}")


def _publish(fd: int, name: str, payload: bytes, *, replace: bool) -> None:
    if not replace:
        _require_absent(fd, name)
    temporary = f".recognition-{secrets.token_hex(16)}.tmp"
    output = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
    published = False
    try:
        with os.fdopen(output, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, name, src_dir_fd=fd, dst_dir_fd=fd)
        published = True
        os.fsync(fd)
    except OSError as error:
        if published:
            raise OSError(f"{name} was published but finalization failed; verify before retrying") from error
        raise
    finally:
        if not published:
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=fd)


class RecognitionCatalog:
    """A revisioned catalog in a private local directory; no implicit recovery."""

    def __init__(self, path: Path, *, extractor: str = "mobilenet") -> None:
        if not path.name.endswith(".json") or path.name == ".json":
            raise ValueError("catalog file name must end in .json")
        self.path = path
        self._backup = path.name + ".previous"
        if extractor not in _FORMATS:
            raise ValueError("unsupported catalog extractor")
        self._extractor = extractor
        self._format = _FORMATS[extractor]

    def create(self) -> CatalogSnapshot:
        """Publish an empty catalog at revision zero, exclusively."""
        snapshot = CatalogSnapshot(0, _new_prototypes(self._format.dimension))
        with _locked_directory(self.path.parent) as fd:
            _require_absent(fd, self._backup)
            _publish(fd, self.path.name, _encode(snapshot, self._format), replace=False)
        return snapshot

    def load(self) -> CatalogSnapshot:
        with _locked_directory(self.path.parent) as fd:
            return _decode(_read(fd, self.path.name), self._format)

    def add(self, expected: int, examples: Iterable[tuple[str, np.ndarray]]) -> CatalogSnapshot:
        """Learn a bounded batch atomically, starting at the expected revision."""
        def learn(prototypes: ObjectPrototypes) -> None:
            count = 0
            for label, embedding in examples:
                count += 1
                if count > MAX_EXAMPLES:
                    raise ValueError("too many examples in one update")
                prototypes.add(label, embedding)
            if count == 0:
                raise ValueError("provide at least one example")

        return self._update(expected, learn)

    def delete(self, expected: int, label: str) -> CatalogSnapshot:
        return self._update(expected, lambda prototypes: prototypes.delete(label))

    def _update(
        self, expected: int, change: Callable[[ObjectPrototypes], None],
    ) -> CatalogSnapshot:
        with _locked_directory(self.path.parent) as fd:
            previous = _read(fd, self.path.name)
            snapshot = _decode(previous, self._format)
            if type(expected) is not int or expected != snapshot.revision:
                raise ValueError(f"stale catalog revision; current revision is {snapshot.revision}")
            if snapshot.revision == _MAX_REVISION:
                raise ValueError("catalog revision exhausted")
            try:
                _decode(_read(fd, self._backup), self._format)
            except FileNotFoundError:
                pass
            change(snapshot.prototypes)
            updated = CatalogSnapshot(snapshot.revision + 1, snapshot.prototypes)
            payload = _encode(updated, self._format)
            _publish(fd, self._backup, previous, replace=True)
            _publish(fd, self.path.name, payload, replace=True)
            return updated

    def recover(self, destination: Path) -> CatalogSnapshot:
        """Copy the validated previous revision to a new name in the same directory."""
        target = RecognitionCatalog(destination, extractor=self._extractor)
        if target.path.parent != self.path.parent or target.path.name == self.path.name:
            raise ValueError("recovery requires a different catalog name in the same directory")
        with _locked_directory(self.path.parent) as fd:
            payload = _read(fd, self._backup)
            snapshot = _decode(payload, self._format)
            _require_absent(fd, target._backup)
            _publish(fd, target.path.name, payload, replace=False)
            return snapshot
