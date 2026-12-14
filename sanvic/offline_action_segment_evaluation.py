"""Evaluate sealed DINO replays against the complete original reference clock.

No media, predictions or references are read here. The custodian authenticates
the input maps, replay manifests and independent reference seal before calling.
File boundaries neither cut references nor establish physical continuity.
"""

from dataclasses import dataclass

from .offline_action_dino_evaluation import DinoReplay
from .offline_action_evaluation import ActionTrial, ReferenceAction
from .offline_action_segments import (
    MAX_SEGMENTS, OriginalTimeline, SegmentExposure, SegmentMap,
    audit_action_segments,
)


@dataclass(frozen=True, slots=True)
class OriginalDinoTrial:
    trial: ActionTrial
    exposure: SegmentExposure
    abstentions: int


def assemble_dino_original_trial(
    original: OriginalTimeline,
    segments: tuple[SegmentMap, ...],
    replays: tuple[DinoReplay, ...],
    reference: tuple[ReferenceAction, ...],
) -> OriginalDinoTrial:
    """Keep every original reference, including omitted and seam-crossing acts.

    Replays use absolute original PTS as validated by replay_dino_clip. This
    only reunites their existing observation intervals and closed predictions;
    it never joins predictions or fills gaps, warmup, seams or the final tail.
    Missing selections remain omissions. Every supplied selection must have
    exactly one replay. Empty selections/replays are valid and retain all FN.

    The caller also audits the whole corpus for cross-original split leakage
    and applies independently adjudicated physical cuts, if any, using the
    existing partition_action_trial. This function covers one original only.
    """
    if (type(original) is not OriginalTimeline or original.split != "test"
            or type(segments) is not tuple or type(replays) is not tuple
            or len(segments) > MAX_SEGMENTS or len(replays) != len(segments)
            or type(reference) is not tuple
            or any(type(r) is not ReferenceAction or r.label not in (0, 1)
                   for r in reference)):
        raise ValueError("Expected one blind original and its sealed segment replays")
    exposure, = audit_action_segments((original,), segments)
    by_clip = {}
    for replay in replays:
        if (type(replay) is not DinoReplay or type(replay.clip) is not str
                or replay.clip in by_clip
                or replay.group != original.group
                or type(replay.abstentions) is not int or replay.abstentions < 0):
            raise ValueError("Duplicate or incompatible replay")
        # Reuse the common validation without admitting any reference labels
        # to a segment or clipping the original reference to its duration.
        replay.trial((), ())
        by_clip[replay.clip] = replay
    if set(by_clip) != {segment.clip for segment in segments}:
        raise ValueError("Missing or unrelated segment replay")
    observed, predicted = [], []
    for segment in sorted(segments, key=lambda value: value.first_index):
        replay = by_clip[segment.clip]
        first, last = segment.original_pts_ns[0], segment.original_pts_ns[-1]
        end = segment.first_index + len(segment.original_pts_ns)
        upper = original.pts_ns[end] if end < len(original.pts_ns) else original.duration_ns
        if (len(replay.observed) >= len(segment.original_pts_ns)
                or len(replay.predicted) > len(segment.original_pts_ns)
                or replay.abstentions > len(segment.original_pts_ns)+1
                or not last < replay.duration_ns <= upper
                or any(span.start_ns < first or span.end_ns > last
                       for span in replay.observed)
                or any(item.label not in (0, 1) or item.span.start_ns < first
                       or item.span.end_ns > last for item in replay.predicted)):
            raise ValueError("Replay escapes its original segment")
        observed.extend(replay.observed)
        predicted.extend(replay.predicted)
    trial = ActionTrial(original.session, original.group, original.duration_ns,
                        original.reviewed, tuple(observed), reference, tuple(predicted))
    return OriginalDinoTrial(trial, exposure, sum(r.abstentions for r in replays))
