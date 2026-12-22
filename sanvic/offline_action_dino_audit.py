"""Diagnostic counts from a causally verified historical DINO replay."""

from collections import Counter
from dataclasses import dataclass

from .offline_action_dino_evaluation import DinoReplay, replay_dino_clip


@dataclass(frozen=True, slots=True)
class DinoDecisionAudit:
    replay: DinoReplay
    frame_decisions: dict[str, int]
    boundaries: dict[str, int]
    censored_by_reason: dict[str, int]
    censored_by_trigger: dict[str, int]

    @property
    def frame_rows(self) -> int:
        return sum(self.frame_decisions.values())

    @property
    def admitted_frames(self) -> int:
        return sum(self.frame_decisions[k] for k in ('lift', 'place', 'background'))

    @property
    def scored_frames(self) -> int:
        return self.admitted_frames + self.frame_decisions['score_ambiguous']

    @property
    def observed_ns(self) -> int:
        return sum(span.duration_ns for span in self.replay.observed)


def audit_dino_clip(clip: dict, rows: list[dict]) -> DinoDecisionAudit:
    """Count only explicit rows after exact causal replay and admission checks.

    This is not authorization, inference, calibration, or evidence of physical
    identity. The caller verifies the historical manifest, permissions and seal
    as for replay_dino_clip. Do not infer frame counts inside gaps or use these
    counts as an action-level false-negative denominator.
    """
    replay = replay_dino_clip(clip, rows)
    frames = dict.fromkeys(('lift', 'place', 'background', 'warmup', 'score_ambiguous',
                            'reader_absent', 'reader_ambiguous', 'reader_occlusion', 'reader_error'), 0)
    boundaries: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    triggers: Counter[str] = Counter()
    delivered = 0

    def count_result(result, trigger):
        nonlocal delivered
        if result is None:
            return
        if result['end_ns'] is not None:
            delivered += 1
        else:
            reasons[result['reason']] += 1
            triggers[trigger] += 1

    for frame, row in zip(clip['frames'], rows[:-1]):
        decision = row['decision']
        if frame['status'] != 'ok':
            decision = 'reader_' + decision
        elif decision == 'ambiguous':
            decision = 'score_ambiguous'
        frames[decision] += 1
        boundary = row['boundary']
        if boundary not in (None, 'start'):
            boundaries[boundary] += 1
            count_result(row['interrupted'], 'boundary_' + boundary)
        count_result(row.get('result'), decision)
    count_result(rows[-1]['eof'], 'eof')
    if delivered != len(replay.predicted) or sum(reasons.values()) != replay.abstentions:
        raise ValueError('Decision audit differs from replay episode counts')
    return DinoDecisionAudit(replay, frames, dict(sorted(boundaries.items())),
                             dict(sorted(reasons.items())), dict(sorted(triggers.items())))
