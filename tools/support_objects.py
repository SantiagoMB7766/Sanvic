"""Pair already authorized validation exports with native frame receipts (#280)."""

from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import BinaryIO, Iterable, Mapping

from sanvic import detection, nanodet
from sanvic.compare_grouped_objects import compare_grouped_objects
from sanvic.corpus_audit import CorpusManifest
from sanvic.corpus_preflight import CorpusRequirements, check_corpus
from sanvic.group_comparison_math import compare_group_counts
from sanvic.object_dataset import FrameReader, _JSONLReader
from sanvic.object_evaluation import Counts, ObjectEvaluator
from tools.mvp16 import canonical, fingerprint
from tools.support_provenance import Run, digest


def verified_detectors(yolox: Path, nano: Path) -> dict[str, tuple[int, str]]:
    """Explicit local verification without parsing ONNX or instantiating the DNN."""
    verified = {}
    for path, model in ((yolox, detection), (nano, nanodet)):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{model.MODEL_ID} unavailable")
        payload = detection._verified_model_bytes(path, model.MODEL_SIZE_BYTES, model.MODEL_SHA256)
        verified[model.MODEL_SHA256] = (len(payload), model.MODEL_SHA256)
        del payload
    return verified


def _check_header(stream: BinaryIO, run: Run) -> None:
    # Legacy FrameReader validates metadata's type but intentionally discards it.
    metadata = _JSONLReader(stream)._read_json().get("metadata", {})
    if metadata:
        if type(metadata) is not dict or metadata.get("study") != "prepared_image_partition_v1":
            raise ValueError("Unsupported prediction metadata")
        model = metadata.get("detector")
        if (type(model) is not dict or model.get("model_sha256") != run.candidate
                or metadata.get("partition") != run.partition
                or metadata.get("manifest_sha256") != run.groups
                or metadata.get("reference_sha256") != run.reference
                or fingerprint([metadata.get("media_index_sha256"), metadata.get("image_provenance_sha256")])
                != run.source or fingerprint(metadata.get("environment")) != run.environment):
            raise ValueError("Export metadata conflicts with plan")
    stream.seek(0)


def object_preflight(
    left: Run, right: Run, manifest: BinaryIO, annotations: BinaryIO,
    requirements: CorpusRequirements, *, approved: tuple[str, str],
    attestations: Mapping[str, bool], available: Mapping[str, tuple[int, str]],
) -> tuple[str, ...]:
    """Custodian supplies fresh byte-verification results, not model filenames."""
    errors = [k for k in left.differences(right) if k not in ("candidate", "resources", "recipe", "profile")]
    if approved != (left.seal, right.seal):
        errors.append("unapproved_pair")
    if requirements.partitions != ("validation",) or left.partition != "validation":
        errors.append("validation_only")
    for key in ("isolated", "rights", "adjudicated_exhaustive", "independent_groups",
                "media_aligned", "protocol_frozen", "evaluation_authorized"):
        if attestations.get(key) is not True:
            errors.append(key)
    for run, module in ((left, detection), (right, nanodet)):
        if (run.candidate != module.MODEL_SHA256 or
                available.get(module.MODEL_SHA256) != (module.MODEL_SIZE_BYTES, module.MODEL_SHA256)):
            errors.append(f"{module.__name__}_unavailable")
    if errors:
        return tuple(errors)  # No reads before permission and identities match.
    manifest.seek(0)
    inventory = CorpusManifest(manifest)
    if any(s.partition != "validation" for s in inventory.sessions()):
        return ("mixed_inventory",)
    if inventory.sha256 != left.groups:
        return ("manifest_changed",)
    manifest.seek(0)
    annotations.seek(0)
    report = check_corpus(manifest, annotations, requirements)
    if report["audit"]["annotation_sha256"] != left.reference:
        return ("reference_changed",)
    return tuple(f["code"] + (f":{f['class_id']}" if "class_id" in f else "")
                 for f in report["failures"])


@dataclass(frozen=True)
class Receipt:
    """Native input before model-specific preprocessing, including every skipped row."""

    key: tuple[str, int]
    pixels: str
    width: int
    height: int
    pts_ns: int | None  # No native PTS for an independent still.
    rejected: str | None
    conditions: tuple[str, ...]


def _micro(evaluator: ObjectEvaluator) -> Counts:
    row = evaluator.summary()["micro"]
    return Counts(row["true_positives"], row["false_positives"], row["false_negatives"])


def compare_validation(
    left: Run, right: Run, manifest: BinaryIO, annotations: BinaryIO,
    baseline: BinaryIO, candidate: BinaryIO, receipts: tuple[Iterable[Receipt], Iterable[Receipt]],
    *, requirements: CorpusRequirements, approved: tuple[str, str], attestations: Mapping[str, bool],
    available: Mapping[str, tuple[int, str]], export_seals: tuple[str, str],
    seed: int, resamples: int, min_iou: float, score_threshold: float,
) -> dict:
    """Require native pairing as well as export-key equality; preserve both omitted rows."""
    if left.protocol != fingerprint([asdict(requirements), seed, resamples, min_iou, score_threshold]):
        raise ValueError("Evaluation settings differ from predeclared protocol")
    errors = object_preflight(left, right, manifest, annotations, requirements,
                              approved=approved, attestations=attestations, available=available)
    if errors:
        raise ValueError(", ".join(errors))
    for stream in (manifest, annotations, baseline, candidate):
        stream.seek(0)
    inventory = CorpusManifest(manifest)
    sessions = {s.session_id: s for s in inventory.sessions()}
    if inventory.sha256 != left.groups:
        raise ValueError("Manifest drift")
    refs = FrameReader(annotations, "reference")
    _check_header(baseline, left)
    _check_header(candidate, right)
    readers = [FrameReader(s, "predictions") for s in (baseline, candidate)]
    if readers[0].score_floor != readers[1].score_floor or readers[0].score_floor > score_threshold:
        raise ValueError("Incompatible score floors")
    current = [next(reader, None) for reader in readers]
    ledger = sha256()
    skipped: Counter[str] = Counter()
    strata: dict[str, dict[str, tuple[ObjectEvaluator, ObjectEvaluator]]] = {}
    support: dict[str, Counter] = {}
    if len(receipts) != 2:
        raise ValueError("Require two native ledgers")
    previous = None
    for ref, a, b in zip(refs, *receipts, strict=True):
        if (type(a) is not Receipt or type(b) is not Receipt or a.key != ref.key
                or type(a.key[1]) is not int or not digest(a.pixels)
                or any(type(v) is not int or v <= 0 for v in (a.width, a.height))
                or ref.session_id not in sessions
                or (a.pts_ns is None and sessions[ref.session_id].frame_count != 1)
                or (a.pts_ns is not None and (type(a.pts_ns) is not int or not 0 <= a.pts_ns < 2**63))
                or (previous and previous.key[0] == ref.session_id and
                    (a.pts_ns is None or previous.pts_ns is None or a.pts_ns <= previous.pts_ns))
                or a.rejected not in (None, "policy", "unavailable", "error", "abstention")
                or type(a.conditions) is not tuple or len(set(a.conditions)) != len(a.conditions)
                or any(type(k) is not str or not k or len(k) > 64 for k in a.conditions)
                or canonical(vars(a)) != canonical(vars(b))):
            raise ValueError("Native key, geometry, conditions or admission mismatch")
        previous = a
        ledger.update((canonical(vars(a)) + "\n").encode())
        if a.rejected:
            skipped[a.rejected] += 1
        predictions = []
        for i, row in enumerate(current):
            present = row is not None and row.key == ref.key
            if (row and row.key < ref.key) or present != (a.rejected is None):
                raise ValueError("Export does not reflect native admission")
            predictions.append(row.predicted if present else ())
            if present:
                current[i] = next(readers[i], None)
        for condition in a.conditions:
            by_group = strata.setdefault(condition, {})
            if len(strata) > 32:
                raise ValueError("Condition budget exceeded")
            group = sessions[ref.session_id].group_id
            if group not in by_group:
                by_group[group] = (ObjectEvaluator(min_iou, score_threshold),
                                   ObjectEvaluator(min_iou, score_threshold))
            counts = support.setdefault(condition, Counter(frames=0, omitted=0, empty_reference=0))
            counts.update(frames=1, omitted=int(a.rejected is not None), empty_reference=int(not ref.reference))
            for evaluator, items in zip(by_group[group], predictions, strict=True):
                evaluator.update(ref.reference, items)
    if any(current) or not refs.records or refs.records == sum(skipped.values()):
        raise ValueError("Extra export or no common admissions")
    if refs.sha256 != left.reference or ledger.hexdigest() != left.admissions:
        raise ValueError("Changed reference or native ledger")
    if tuple(fingerprint([run.seal, r.sha256]) for run, r in zip((left, right), readers)) != export_seals:
        raise ValueError("Export not bound to approved run")
    report = compare_grouped_objects(manifest, annotations, baseline, candidate, partition="validation",
                                     seed=seed, resamples=resamples, min_iou=min_iou,
                                     score_threshold=score_threshold)
    adm = report["admissions"]
    if (report["manifest_sha256"], adm["reference_sha256"], adm["baseline_prediction_sha256"],
            adm["candidate_prediction_sha256"]) != (left.groups, refs.sha256, *(r.sha256 for r in readers)):
        raise ValueError("Changed comparison input")
    report["omitted_by_reason"] = dict(skipped)
    report["conditions"] = {
        key: dict(support=dict(support[key]), statistics=compare_group_counts(
            {group: (_micro(a), _micro(b)) for group, (a, b) in values.items()},
            seed=seed, resamples=resamples))
        for key, values in strata.items()
    }
    return report
