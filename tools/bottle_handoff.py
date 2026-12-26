"""Prepare or verify a private DEV Bottle 39 handoff without inference or scoring."""

import argparse
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
from typing import BinaryIO, Iterator

from sanvic import detection, nanodet
from sanvic.corpus_audit import CorpusSession
from sanvic.corpus_media import _MediaIndex, _same_open_file, _signature
from sanvic.cvat_collection import _prepared_sizes
from sanvic.object_dataset import FrameReader, _JSONLReader, new_output
from sanvic.predict_image_corpus import _MAX_PIXELS
from sanvic.prepare_image_corpus import image_sessions
from tools.mvp16 import canonical, fingerprint
from tools.support_objects import Receipt
from tools.support_provenance import digest


_STUDY = "prepared_image_partition_v1"
_SETTINGS = detection.DetectionSettings()
_MODELS = {"baseline": detection, "candidate": nanodet}
_Image = tuple[CorpusSession, tuple[int, int]]


@dataclass(frozen=True)
class Corpus:
    partition: str
    manifest: Path
    media_index: Path
    provenance: Path
    annotations: Path

    def __post_init__(self) -> None:
        if self.partition not in ("train", "validation"):
            raise ValueError("Expected an isolated DEV partition")


@dataclass(frozen=True)
class Delivery:
    predictions: Path
    receipts: Path
    # From the independent production record, never computed from this delivery.
    seal: str


@contextmanager
def _regular(path: Path) -> Iterator[BinaryIO]:
    """Local, stable private directory; reject special files and changes during a read."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("Expected a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags | getattr(os, "O_BINARY", 0)), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not _same_open_file(before, opened):
            raise ValueError("Input changed before reading")
        yield stream
        if (_signature(os.fstat(stream.fileno())) != _signature(opened)
                or _signature(path.lstat()) != _signature(before)):
            raise ValueError("Input changed while reading")


def _document(path: Path, expected: str | None = None) -> dict:
    with _regular(path) as stream:
        reader = _JSONLReader(stream)
        document = reader._read_json()
        if stream.read(1) or (expected is not None and reader._hash.hexdigest() != expected):
            raise ValueError("Changed or incomplete private document")
        return document


class _Frames(FrameReader):
    """Retain the very header consumed and hashed by the v1 reader."""

    def _read_json(self) -> dict:
        row = super()._read_json()
        if self._line == 1:
            self.metadata = row.get("metadata", {})
        return row


def _inventory(corpus: Corpus) -> tuple[dict, list[_Image]]:
    with _regular(corpus.manifest) as stream:
        sessions, manifest_sha = image_sessions(stream)
    if any(s.partition != corpus.partition for s in sessions):
        raise ValueError("Mixed or incorrect partition")
    with _regular(corpus.provenance) as stream:
        sizes, provenance_sha = _prepared_sizes(stream, sessions)
    images = list(zip(sessions, sizes, strict=True))
    with _regular(corpus.media_index) as stream:
        index = _MediaIndex(stream)
        for i, (session, entry) in enumerate(zip(sessions, index.entries(), strict=True)):
            if entry != (session.session_id, f"images/frame_{i:012d}.png"):
                raise ValueError("Image index differs from the prepared agenda")
    identity = dict(partition=corpus.partition, manifest_sha256=manifest_sha,
                    media_index_sha256=index.sha256, image_provenance_sha256=provenance_sha)
    with _regular(corpus.annotations) as stream:
        refs = _Frames(stream, "reference")
        # A plain v1 reference may have no metadata. Check bindings when supplied,
        # including those from cvat_collection; the entire file is pinned either way.
        bindings = dict(identity, image_manifest_sha256=manifest_sha, class_id=39,
                        temporal_sequence=False, prepared_dimensions_checked=True,
                        review_confirmed_by_operator=True)
        for key, value in refs.metadata.items():
            if key in bindings and canonical(value) != canonical(bindings[key]):
                raise ValueError("Reference metadata conflicts with the agenda")
        for session, ref in zip(sessions, refs, strict=True):
            if (ref.key != (session.session_id, 0)
                    or any(obj.class_id != 39 for obj in ref.reference)):
                raise ValueError("Expected complete Bottle-only references")
        identity["reference_sha256"] = refs.sha256
    return identity, images


def _ledger(stream: BinaryIO, images: list[_Image]) -> dict:
    """Read the predeclaration or one native ledger, without synthesizing absent rows."""
    reader = _JSONLReader(stream)
    admissions, geometry = sha256(), sha256()
    conditions_seen: set[str] = set()
    native_groups: dict[tuple[int, int, str], str] = {}
    for session, (width, height) in images:
        row = reader._read_json()
        labels = row.get("conditions")
        if (width * height > _MAX_PIXELS or not digest(row.get("pixels"))
                or type(labels) is not list or len(labels) > 32
                or any(type(c) is not str or not c.strip() or len(c) > 64 for c in labels)
                or len(set(labels)) != len(labels)):
            raise ValueError("Invalid native pixels, geometry or conditions")
        conditions_seen.update(labels)
        native_key = (width, height, row["pixels"])
        if native_groups.setdefault(native_key, session.group_id) != session.group_id:
            raise ValueError("Identical native image assigned to multiple groups")
        receipt = Receipt((session.session_id, 0), row["pixels"], width, height,
                          None, None, tuple(labels))
        # Canonical JSON distinguishes false/0 and 1.0/1, unlike Python equality.
        native = canonical(vars(receipt))
        if len(conditions_seen) > 32 or canonical(row) != native:
            raise ValueError("Native key, geometry or admission mismatch")
        admissions.update((native + "\n").encode())
        linked = [session.group_id, session.video_sha256, vars(receipt)]
        geometry.update((canonical(linked) + "\n").encode())
    if stream.read(1) or reader._hash.digest() != admissions.digest():
        raise ValueError("Expected exactly the canonical receipt lines with LF")
    return dict(admissions_sha256=admissions.hexdigest(), geometry_sha256=geometry.hexdigest())


def _profile(role: str, environment: dict) -> dict:
    model = _MODELS[role]
    detector = dict(model_id=model.MODEL_ID, model_sha256=model.MODEL_SHA256,
                    model_size_bytes=model.MODEL_SIZE_BYTES,
                    input_size=[model.INPUT_SIZE, model.INPUT_SIZE], backend="opencv_cpu",
                    settings=asdict(_SETTINGS), score_calibrated=False)
    if model is nanodet:
        detector.update(output_names=list(nanodet.OUTPUT_NAMES),
                        preprocessing=dict(color="RGB", mean=list(nanodet.MEAN),
                                           std=list(nanodet.STD), letterbox="center_black_inter_area"),
                        postprocessing="global_top_k_class_aware_nms")
    # Candidate.recipe's CPU preimage, with the frozen producer's versions.
    # Recomputing with the verifier's installed OpenCV/NumPy would bind another host.
    config = dict(model_id=model.MODEL_ID, settings=asdict(_SETTINGS), max_forward_ns=None)
    recipe = fingerprint(["offline-opencv-cpu/v1", config, model.MODEL_SHA256,
                          environment["opencv"], environment["numpy"]])
    return dict(detector=detector, recipe=recipe)


def _plan(identity: dict, images: list[_Image], ledger: dict, revision: str,
          environment: dict, max_forwards: int) -> dict:
    strings = {"python", "numpy", "opencv", "os", "architecture"}
    if (type(revision) is not str or not re.fullmatch("[0-9a-f]{40}", revision)
            or type(max_forwards) is not int or not len(images) <= max_forwards <= 1000
            or type(environment) is not dict
            or environment.keys() != strings | {"opencv_threads_reported", "opencl"}
            or any(type(environment[k]) is not str or not 1 <= len(environment[k]) <= 128
                   or environment[k] != environment[k].strip() or not environment[k].isprintable()
                   for k in strings)
            or type(environment["opencv_threads_reported"]) is not int
            or environment["opencv_threads_reported"] != 1 or environment["opencl"] is not False):
        raise ValueError("Invalid revision, forward budget or CPU environment")
    for package in ("python", "numpy", "opencv"):
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+[a-zA-Z0-9.+_-]*", environment[package]):
            raise ValueError("Invalid producer version")
    if tuple(map(int, environment["opencv"].split(".")[:2])) < (4, 10):
        raise ValueError("Incompatible NanoDet OpenCV version")
    metadata = dict(identity, study=_STUDY, environment=environment, max_forwards=max_forwards,
                    warmup_forwards=0, temporal_sequence=False)
    return dict(scope="dev_bottle_handoff_v1", class_id=39, revision=revision,
                frames=len(images), groups=len({s.group_id for s, _ in images}),
                metadata=metadata, **ledger,
                models={role: _profile(role, environment) for role in _MODELS})


def prepare(corpus: Corpus, *, schedule: Path, revision: str,
            environment: dict, max_forwards: int = 1000) -> dict:
    """Draft the private plan from independent inputs only, before receiving exports."""
    identity, images = _inventory(corpus)
    with _regular(schedule) as stream:
        ledger = _ledger(stream, images)
    return _plan(identity, images, ledger, revision, environment, max_forwards)


def _export(path: Path, images: list[_Image], metadata: dict, detector: dict) -> str:
    with _regular(path) as stream:
        reader = _Frames(stream, "predictions", max_boxes=_SETTINGS.max_detections)
        observed = reader.metadata.get("detector")
        elapsed = observed.get("load_wall_seconds") if type(observed) is dict else None
        # Load time is run-specific. The external export seal covers it, too.
        expected = dict(metadata, detector=dict(detector, load_wall_seconds=elapsed))
        if (type(elapsed) is not float or elapsed < 0
                or reader.score_floor != _SETTINGS.score_threshold
                or canonical(reader.metadata) != canonical(expected)):
            raise ValueError("Prediction metadata or detector differs from the plan")
        for (session, _), row in zip(images, reader, strict=True):
            if row.key != (session.session_id, 0):
                raise ValueError("Prediction key differs from the agenda")
        return reader.sha256


def verify(corpus: Corpus, *, plan: Path, plan_sha256: str,
           baseline: Delivery, candidate: Delivery) -> dict:
    """Check all four original streams and both native ledgers against external pins."""
    pins = (plan_sha256, baseline.seal, candidate.seal)
    if not all(digest(pin) for pin in pins) or len(set(pins)) != 3:
        raise ValueError("Expected three independent commitments")
    frozen = _document(plan, plan_sha256)
    metadata = frozen.get("metadata")
    if type(metadata) is not dict or metadata.get("partition") != corpus.partition:
        raise ValueError("Incompatible DEV plan")
    identity, images = _inventory(corpus)
    if any(metadata.get(k) != v for k, v in identity.items()):
        raise ValueError("Corpus differs from the frozen plan")
    records = {}
    with _regular(baseline.receipts) as left, _regular(candidate.receipts) as right:
        if os.path.sameopenfile(left.fileno(), right.fileno()):
            raise ValueError("Expected two separately recorded native ledgers")
        for role, delivery, stream in (("baseline", baseline, left), ("candidate", candidate, right)):
            ledger = _ledger(stream, images)
            expected = _plan(identity, images, ledger, frozen.get("revision"),
                             metadata.get("environment"), metadata.get("max_forwards"))
            if canonical(expected) != canonical(frozen):
                raise ValueError("Native ledger or model profile differs from the plan")
            export = _export(delivery.predictions, images, metadata,
                             expected["models"][role]["detector"])
            if fingerprint([plan_sha256, role, export, ledger["admissions_sha256"]]) != delivery.seal:
                raise ValueError("Export and native ledger differ from production commitment")
            records[role + "_prediction_sha256"] = export
            records[role + "_seal"] = delivery.seal
    return dict(scope="dev_bottle_handoff_verified", class_id=39, plan_sha256=plan_sha256,
                **identity, **records, admissions_sha256=frozen["admissions_sha256"],
                groups=frozen["groups"], both_present=len(images), evaluation_performed=False,
                rights_verified=False, human_review_verified=False, native_inference_verified=False,
                pixel_identity_verified=False, group_independence_verified=False)


def _pin(path: Path) -> str:
    with _regular(path) as stream:
        value = stream.read(66).decode("ascii").removesuffix("\n")
        if not digest(value):
            raise ValueError("Invalid external SHA-256")
        return value


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest="action", required=True)
    draft = actions.add_parser("prepare", allow_abbrev=False, help="Draft a plan without exports")
    check = actions.add_parser("verify", allow_abbrev=False, help="Check against external commitments")
    for command in (draft, check):
        command.add_argument("--partition", required=True, choices=("train", "validation"))
        for name in ("manifest", "media-index", "provenance", "annotations", "report"):
            command.add_argument("--" + name, type=Path, required=True)
    draft.add_argument("--schedule", type=Path, required=True)
    draft.add_argument("--environment", type=Path, required=True)
    draft.add_argument("--revision", required=True)
    draft.add_argument("--max-forwards", type=int, default=1000)
    for name in ("plan", "baseline", "candidate"):
        check.add_argument("--" + name, type=Path, required=True)
        check.add_argument("--" + name + "-pin", type=Path, required=True,
                           help="Trusted external file containing one SHA-256")
        if name != "plan":
            check.add_argument("--" + name + "-receipts", type=Path, required=True)
    args = parser.parse_args(argv)
    corpus = Corpus(args.partition, args.manifest, args.media_index, args.provenance, args.annotations)
    try:
        if args.action == "prepare":
            result = prepare(corpus, schedule=args.schedule, revision=args.revision,
                             environment=_document(args.environment), max_forwards=args.max_forwards)
        else:
            result = verify(
                corpus, plan=args.plan, plan_sha256=_pin(args.plan_pin),
                baseline=Delivery(args.baseline, args.baseline_receipts, _pin(args.baseline_pin)),
                candidate=Delivery(args.candidate, args.candidate_receipts, _pin(args.candidate_pin)))
        with new_output(args.report) as sink:
            sink.write(canonical(result) + "\n")
    except (OSError, ValueError, RecursionError, OverflowError):
        parser.exit(1, "Bottle DEV: invalid handoff or I/O failure; no report published\n")


if __name__ == "__main__":
    main()
