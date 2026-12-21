"""Paired false detections on reviewed target-negative DEV frames."""

from collections import Counter
from typing import BinaryIO

from .compare_admissions import _present
from .corpus_audit import CorpusManifest
from .object_dataset import FrameReader
from .object_evaluation import _unit_number


MAX_FRAMES = 100_000
_STATES = ("omitted", "clear", "alarm")


def _rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _summarize(counts: Counter) -> dict:
    table = {a: {b: counts[a, b] for b in _STATES} for a in _STATES}
    total = sum(sum(row.values()) for row in table.values())
    result = {
        "negative_frames": total,
        "reference_no_boxes": counts["no_boxes"],
        "reference_other_boxes": counts["other_boxes"],
        "paired_states": table,
    }
    for i, arm in enumerate(("baseline", "candidate")):
        marginal = {state: sum(counts[pair] for pair in (
            (state, other) if i == 0 else (other, state) for other in _STATES
        )) for state in _STATES}
        omitted, clear, alarm = (marginal[state] for state in _STATES)
        observed = clear + alarm
        result[arm] = {
            "omitted": omitted, "clear": clear, "alarm_frames": alarm,
            "alarm_boxes": counts[arm],
            "coverage": _rate(observed, total),
            "alarm_rate_observed": _rate(alarm, observed),
            "alarm_rate_bounds": [_rate(alarm, total), _rate(alarm + omitted, total)]
            if total else None,
        }
    common = sum(counts[a, b] for a in _STATES[1:] for b in _STATES[1:])
    result["common_observed"] = {
        "frames": common,
        "baseline_alarm_frames": counts["alarm", "clear"] + counts["alarm", "alarm"],
        "candidate_alarm_frames": counts["clear", "alarm"] + counts["alarm", "alarm"],
        "alarm_rate_delta": _rate(counts["clear", "alarm"] - counts["alarm", "clear"], common),
    }
    return result


def compare_negative_groups(
    manifest: BinaryIO, annotations: BinaryIO, baseline: BinaryIO, candidate: BinaryIO,
    *, partition: str, class_id: int, score_threshold: float,
) -> dict:
    """Require one complete DEV partition and target-exhaustive references.

    Completeness for the target class is an external review obligation.
    Missing prediction rows are never clear observations. No media or
    models are loaded; the caller owns permissions and input stability.
    """
    if (partition not in ("train", "validation") or type(class_id) is not int
            or not 0 <= class_id < 80 or not _unit_number(score_threshold)):
        raise ValueError("Invalid DEV negative diagnostic profile")
    inventory = CorpusManifest(manifest)
    sessions = tuple(inventory.sessions())
    if (any(s.partition != partition for s in sessions)
            or len({s.video_sha256 for s in sessions}) != len(sessions)
            or sum(s.frame_count for s in sessions) > MAX_FRAMES):
        raise ValueError("Require one bounded DEV partition with unique media")
    refs = FrameReader(annotations, "reference")
    readers = (FrameReader(baseline, "predictions"), FrameReader(candidate, "predictions"))
    if any(r.score_floor is None or r.score_floor > score_threshold for r in readers):
        raise ValueError("Threshold below prediction export floor")
    current = [next(r, None) for r in readers]
    groups: dict[str, Counter] = {}
    positive_frames = 0
    for session in sessions:
        counts = groups.setdefault(session.group_id, Counter())
        for index in range(session.frame_count):
            ref = next(refs, None)
            if ref is None or ref.key != (session.session_id, index):
                raise ValueError("Reference does not cover the declared DEV agenda")
            negative = not any(o.class_id == class_id for o in ref.reference)
            if negative:
                counts["other_boxes" if ref.reference else "no_boxes"] += 1
            else:
                positive_frames += 1
            states = []
            for i, arm in enumerate(("baseline", "candidate")):
                row = current[i]
                if not _present(row, ref.key):
                    states.append("omitted")
                    continue
                assert row is not None
                if negative:
                    n = sum(p.object.class_id == class_id and p.score >= score_threshold
                            for p in row.predicted)
                    counts[arm] += n
                    states.append("alarm" if n else "clear")
                current[i] = next(readers[i], None)
            if negative:
                counts[tuple(states)] += 1
    if next(refs, None) is not None or any(row is not None for row in current):
        raise ValueError("Extra reference or prediction outside DEV agenda")
    total = Counter()
    for counts in groups.values():
        total.update(counts)
    report = _summarize(total)
    by_group = {key: _summarize(counts) for key, counts in sorted(groups.items())}
    return {
        "schema_version": 1,
        "scope": "dev_target_negative_export_diagnostic",
        "partition": partition, "class_id": class_id, "score_threshold": score_threshold,
        "manifest_sha256": inventory.sha256, "reference_sha256": refs.sha256,
        "baseline_prediction_sha256": readers[0].sha256,
        "candidate_prediction_sha256": readers[1].sha256,
        "baseline_score_floor": readers[0].score_floor,
        "candidate_score_floor": readers[1].score_floor,
        "reference_frames": refs.records, "positive_frames": positive_frames,
        "negative_groups": sum(g["negative_frames"] > 0 for g in by_group.values()),
        "common_observed_groups": sum(g["common_observed"]["frames"] > 0 for g in by_group.values()),
        "overall": report, "groups": by_group,
        "group_independence_verified": False, "target_review_verified": False,
        "native_inference_verified": False,
    }
