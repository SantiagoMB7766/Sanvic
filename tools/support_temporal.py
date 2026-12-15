"""Adapters for already authorized, sealed trials. No tolerance defaults or file access."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Iterable, Mapping

from sanvic.action_events import ActionEvent, decode_action_event
from sanvic.offline_action_comparison import compare_action_trials
from sanvic.offline_action_evaluation import ActionTrial, PredictedAction, ReferenceAction
from sanvic.offline_action_segments import OriginalTimeline, SegmentMap, audit_action_segments
from sanvic.offline_crossing_evaluation import Trial, evaluate_windows
from sanvic.offline_crossing_uncertainty import group_sensitivity
from sanvic.temporal import Interval
from tools.mvp16 import canonical, fingerprint
from tools.support_provenance import Run, digest


def reference_seal(trials: Iterable[ActionTrial]) -> str:
    """Canonical identity of complete original references, independent of predictions."""
    return fingerprint([
        [t.session, t.group, t.duration_ns, [asdict(x) for x in t.reviewed], [asdict(x) for x in t.reference]]
        for t in sorted(trials, key=lambda x: x.session)
    ])


def check_dev_clock(
    run: Run, original: OriginalTimeline, segments: tuple[SegmentMap, ...], trial: ActionTrial,
    *, approved_seal: str, expected_clips: Mapping[str, str],
) -> dict:
    """Single-original DEV only. Check *after* independent seals and delivery audit.

    Coverage and predicted events must each be supported within one segment;
    no clock continuity is asserted across a seam, omission or terminal tail.
    """
    if (run.partition != "dev" or original.split != "dev" or run.seal != approved_seal
            or run.source != original.sha256 or run.reference != reference_seal((trial,))
            or (trial.session, trial.group, trial.duration_ns, trial.reviewed)
            != (original.session, original.group, original.duration_ns, original.reviewed)):
        raise ValueError("Unbound original or independent reference")
    exposure, = audit_action_segments((original,), segments)
    if not expected_clips or {s.clip: fingerprint(asdict(s)) for s in segments} != expected_clips:
        raise ValueError("Missing or changed segment map")
    ordered = sorted(segments, key=lambda s: s.first_index)
    clock = set(original.pts_ns)
    for spans in (trial.observed, (p.span for p in trial.predicted)):
        index = 0
        for span in spans:
            if span.start_ns not in clock or span.end_ns not in clock:
                raise ValueError("Support endpoint is not an original PTS")
            while index < len(ordered) and ordered[index].original_pts_ns[-1] <= span.start_ns:
                index += 1
            if (index == len(ordered) or span.start_ns < ordered[index].original_pts_ns[0]
                    or span.end_ns > ordered[index].original_pts_ns[-1]):
                raise ValueError("Unsupported seam, gap or tail")
    for action in trial.predicted:
        if action.confirmation_ns not in clock:
            raise ValueError("Confirmation is not an original PTS")
        if action.confirmation_ns >= action.span.end_ns:
            raise ValueError("Confirmation must precede the exclusive end")
    return dict(selected_frames=exposure.selected_frames, original_frames=exposure.original_frames,
                scheduled_ns=original.duration_ns, reviewed_ns=exposure.reviewed_ns,
                unknown_ns=original.duration_ns-exposure.reviewed_ns,
                boundary_reviewed_ns=exposure.boundary_ns, unrepresented_reviewed_ns=exposure.unrepresented_ns,
                within_segment_reviewed_ns=exposure.within_segment_ns)


def action_trial(
    run: Run, events: tuple[ActionEvent, ...], *, approved_seal: str, clip: str, context: str,
    session: str, group: str, duration_ns: int, reviewed: tuple[Interval, ...],
    observed: tuple[Interval, ...], reference: tuple[ReferenceAction, ...],
) -> ActionTrial:
    """Project verified #285 closures only. Empty predictions retain the original.

    One original in absolute PTS. The caller reconciles producer and omissions
    with audit_delivery, and authenticates the independent coverage and references.
    """
    if run.partition != "dev" or run.seal != approved_seal:
        raise ValueError("Unbound DEV trial")
    if any(r.label not in (0, 1) for r in reference):
        raise ValueError("Only lift/place references")
    predicted = []
    for event in events:
        e = decode_action_event(canonical(event.model_dump()).encode())
        if (e.clip_id, e.context_id, int(e.duration_ns), e.model_sha256, e.profile_sha256) != (
                clip, context, duration_ns, run.candidate, run.profile):
            raise ValueError("Event does not belong to this clip and profile")
        predicted.append(PredictedAction(("lift", "place").index(e.action),
                                         Interval(int(e.start_ns), int(e.end_ns)), int(e.confirmation_ns)))
    return ActionTrial(session, group, duration_ns, reviewed, observed, reference, tuple(predicted))


@dataclass(frozen=True)
class ProfileFrame:
    """One already verified observation before display rounding."""

    session: str
    index: int
    pts_ns: int
    pixels: str
    admitted: bool
    decision: str
    scores: tuple[float, ...] | None
    abstention: str | None


def compare_profiles(
    runs: tuple[Run, Run], traces: tuple[Iterable[ProfileFrame], Iterable[ProfileFrame]],
    trials: tuple[tuple[ActionTrial, ...], tuple[ActionTrial, ...]], *,
    approved: tuple[str, str], cuts_by_session: dict[str, tuple[int, ...]],
    iou_numerator: int, iou_denominator: int, max_transition_gap_ns: int,
) -> dict:
    """Descriptive #304 comparison. No event pairing between models by list position."""
    left, right = runs
    if (left.differences(right) != ("profile",) or approved != (left.seal, right.seal)
            or left.partition != "dev" or len(traces) != 2 or len(trials) != 2):
        raise ValueError("Expected two approved profiles of one DEV candidate")
    if left.protocol != fingerprint([cuts_by_session, iou_numerator, iou_denominator, max_transition_gap_ns]):
        raise ValueError("Changed temporal protocol")
    baseline, candidate = trials
    originals = {t.session: t for t in baseline}
    if left.reference != reference_seal(baseline):
        raise ValueError("Reference or exposure changed")
    native = sha256()
    frames = changed = abstentions = common = one_sided = 0
    previous = None
    maximum = None
    present = set()
    for a, b in zip(*traces, strict=True):
        for x in (a, b):
            if (x.session not in originals or type(x.index) is not int or x.index < 0
                    or type(x.pts_ns) is not int or not 0 <= x.pts_ns < originals[x.session].duration_ns
                    or type(x.admitted) is not bool or not digest(x.pixels)
                    or type(x.decision) is not str or not x.decision
                    or (x.abstention is not None and (type(x.abstention) is not str or not x.abstention))
                    or (x.scores is not None and (not x.admitted or len(x.scores) != 3 or
                        any(type(v) not in (float, int) or not 0 <= v <= 1 for v in x.scores)))):
                raise ValueError("Invalid trace")
        key = (a.session, a.index, a.pts_ns, a.pixels, a.admitted)
        if key != (b.session, b.index, b.pts_ns, b.pixels, b.admitted):
            raise ValueError("Different native inputs or admissions")
        if previous and (a.session < previous.session or (a.session == previous.session and
                         (a.index <= previous.index or a.pts_ns <= previous.pts_ns))):
            raise ValueError("Unordered trace")
        previous = a
        present.add(a.session)
        native.update((canonical(key)+"\n").encode())
        frames += 1
        changed += a.decision != b.decision
        abstentions += a.abstention != b.abstention
        if a.scores is not None and b.scores is not None:
            common += 1
            maximum = max(maximum or 0, *(abs(x-y) for x, y in zip(a.scores, b.scores, strict=True)))
        elif a.scores != b.scores:
            one_sided += 1
    if present != originals.keys() or native.hexdigest() != left.admissions:
        raise ValueError("Missing or changed native ledger")
    report = compare_action_trials(baseline, candidate, cuts_by_session=cuts_by_session,
                                   iou_numerator=iou_numerator, iou_denominator=iou_denominator,
                                   max_transition_gap_ns=max_transition_gap_ns)
    return dict(frames=frames, decision_changes=changed, abstention_changes=abstentions,
                both_scored=common, one_sided_scores=one_sided, max_absolute_score_delta=maximum,
                sessions_with_event_changes=sum(t.predicted != originals[t.session].predicted for t in candidate),
                temporal=report)


def crossing_support(
    trials: tuple[Trial, ...], *, scheduled: Mapping[str, int],
    tolerance_ns: int, seed: int, replicates: int,
) -> dict:
    """Private T01 diagnostic. Do not silently drop unsupplied session time."""
    if not trials or any(type(n) is not int or not 0 < n < 2**63 for n in scheduled.values()):
        raise ValueError("Missing scheduled exposure")
    if any(t.session not in scheduled or t.window.end_ns > scheduled[t.session] for t in trials):
        raise ValueError("Window outside original schedule")
    total, groups = evaluate_windows(trials, tolerance_ns=tolerance_ns)
    durations = {label: sum(t.window.duration_ns for t in trials if t.label == label)
                 for label in ("positive", "negative", "ambiguous")}
    return dict(metrics=total, groups=groups, scheduled_ns=sum(scheduled.values()),
                unassigned_ns=sum(scheduled.values())-total.scheduled_ns, window_ns=durations,
                delay_p95_including_misses_ns=total.delay_quantile_ns(95, include_missed=True),
                delay_p99_including_misses_ns=total.delay_quantile_ns(99, include_missed=True),
                sensitivity=group_sensitivity(groups, replicates=replicates, seed=seed))


def aggregate_crossings(
    trials: tuple[Trial, ...], *, scheduled: Mapping[str, int], tolerance_ns: int,
    export_authorized: bool, minimum_groups: int,
) -> dict:
    """Allowlisted whole-cohort export; threshold is supplied by the release authority."""
    if export_authorized is not True:
        raise PermissionError("Export not authorized")
    if type(minimum_groups) is not int or minimum_groups < 1:
        raise ValueError("Missing group policy")
    total, groups = evaluate_windows(trials, tolerance_ns=tolerance_ns)
    if len(groups) < minimum_groups:
        raise PermissionError("Insufficient groups for aggregate release")
    if (any(type(n) is not int or n <= 0 for n in scheduled.values())
            or any(t.session not in scheduled or t.window.end_ns > scheduled[t.session] for t in trials)
            or sum(scheduled.values()) != total.scheduled_ns):
        raise ValueError("Cannot export partial schedule")
    return {k: getattr(total, k) for k in (
        "windows", "positive_windows", "negative_windows", "ambiguous_windows", "tp", "fp_known",
        "fn", "duplicates", "mandatory_violations", "negative_fp", "scheduled_ns", "evaluable_ns",
        "negative_evaluable_ns", "ambiguous_emissions")}
