"""Reconcile a sealed DEV score ledger, without running a model or reading media."""

from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from math import isclose
import re

from sanvic.action_demo import Sample
from sanvic.action_producer import ActionCandidate, ActionProducer, Interruption
from sanvic.offline_action_evaluation import (
    ActionTrial, PredictedAction, ReferenceAction, evaluate_action_trials, partition_action_trial,
)
from sanvic.offline_action_negative import evaluate_negative_exposure
from sanvic.offline_action_segments import OriginalTimeline, SegmentMap, audit_action_segments
from sanvic.temporal import Interval, ObservationRef
from tools.accel_reference import Frozen
from tools.action_dino_lab import PROFILE, WINDOW, _boundary, _record
from tools.mvp16 import canonical, fingerprint


@dataclass(frozen=True)
class Segment:
    mapping: SegmentMap
    session: str
    # Reader decisions from the independent technical agenda, not human labels.
    edges: tuple[str, ...]
    status: tuple[str, ...]
    # One row per frame and a separate EOF row, in the producer’s original clock.
    rows: tuple[dict, ...]
    # Absolute exclusive endpoint from the authenticated historical manifest.
    historical_end_ns: int | None = None


@dataclass(frozen=True)
class Projection:
    trial: ActionTrial
    streams: tuple[tuple[Sample | Interruption, ...], ...]
    decisions: dict[str, int]
    abstentions: dict[str, int]
    seal: str


def ledger_seal(source: OriginalTimeline, segments: tuple[Segment, ...], *,
                run: str, attempt: str, reference: tuple[ReferenceAction, ...]) -> str:
    """Custodian pins run/attempt and both inputs outside the replay process."""
    absolute = any(s.historical_end_ns is not None for s in segments)
    records = [asdict(s) for s in segments]
    if not absolute:
        for record in records:
            record.pop("historical_end_ns")
    domain = "DEV-V4-absolute-r1" if absolute else "DEV-V4-r1"
    return fingerprint([domain, run, attempt, asdict(PROFILE), WINDOW, asdict(source),
                        [asdict(r) for r in reference], [fingerprint(r) for r in records]])


def project(source: OriginalTimeline, segments: tuple[Segment, ...], *,
            run: str, attempt: str, reference: tuple[ReferenceAction, ...],
            expected: str, permitted: Callable[[str, str], bool]) -> Projection:
    """Validate local or historical absolute records in their recorded clock.

    One stream per segment: the caller must finish each producer separately.
    This checks the post-score boundary, not the extractor, fit or native ticks.
    """
    if source.split != "dev" or permitted(run, attempt) is not True:
        raise PermissionError("Current DEV permission required")
    if (not re.fullmatch("[0-9a-f]{64}", run) or not attempt.strip()
            or type(segments) is not tuple or not segments):
        raise ValueError("Missing DEV run or attempt")
    if any(r.label not in (0, 1) for r in reference):
        raise ValueError("Only lift/place references")
    exposure, = audit_action_segments((source,), (s.mapping for s in segments))
    if exposure.selected_frames != exposure.original_frames or exposure.standalone_unobserved_ns:
        raise ValueError("Incomplete agenda or reviewed seam")
    absolute = segments[0].historical_end_ns is not None
    # The exposure audit accepts unordered maps. Check the original sequence
    # and every exclusive boundary before replaying even the first score.
    cursor = 0
    for s in segments:
        if s.mapping.first_index != cursor:
            raise ValueError("Unexpected segment order")
        n = len(s.mapping.local_pts_ns)
        cursor += n
        end = s.historical_end_ns
        if (end is not None) != absolute:
            raise ValueError("Mixed historical and local ledger clocks")
        if absolute:
            limit = source.pts_ns[cursor] if cursor < len(source.pts_ns) else source.duration_ns
            if type(end) is not int or end != limit:
                raise ValueError("Invalid historical exclusive endpoint")
        if (not s.session.strip() or len(s.rows) != n+1 or len(s.edges) != n or len(s.status) != n):
            raise ValueError("Incomplete segment or EOF")
    seal = ledger_seal(source, segments, run=run, attempt=attempt, reference=reference)
    if expected != seal:
        raise ValueError("Changed ledger, run, attempt or reference")

    predicted: list[PredictedAction] = []
    observed: list[Interval] = []
    decisions: Counter[str] = Counter()
    abstentions: Counter[str] = Counter()
    streams = []

    def collect(result, offset: int) -> dict | None:
        if isinstance(result, ActionCandidate):
            action = result.run.action
            span = Interval(offset + result.interval.start_ns, offset + result.interval.end_ns)
            predicted.append(PredictedAction(action.label, span, offset + action.confirmation.timestamp_ns))
        elif result is not None:
            abstentions[result.reason] += 1
        return _record(result)

    for s in segments:
        m = s.mapping
        pts = m.original_pts_ns if absolute else m.local_pts_ns
        first_index = m.first_index if absolute else 0
        offset = 0 if absolute else m.original_pts_ns[0] - m.local_pts_ns[0]
        end = s.historical_end_ns if absolute else source.duration_ns - offset
        gate = ActionProducer(PROFILE, end)
        stream: list[Sample | Interruption] = []
        block = history = 0
        previous = last = None
        for i, t in enumerate(pts):
            index = first_index + i
            row, edge, status = s.rows[i], s.edges[i], s.status[i]
            if (edge not in (("covered", "cut", "reset", "uncovered") if i else ("start",))
                    or status not in ("ok", "absent", "ambiguous", "error", "occlusion")):
                raise ValueError("Invalid reader state")
            frame = dict(index=index, pts=str(t), edge=edge)
            boundary = _boundary(previous, frame)
            wanted = dict(index=index, pts=str(t), boundary=boundary)
            if boundary and previous is not None:
                reason = boundary if boundary in ("cut", "reset") else "absent"
                stream.append(reason)
                wanted["interrupted"] = collect(gate.interrupt(reason), offset)
                block += 1
                history, last = 0, None
            previous = frame
            wanted["block"] = block
            decision = status
            if status == "ok":
                history += 1
                decision = "warmup"
                if history >= WINDOW:
                    p = row.get("scores")
                    if (type(p) is not list or len(p) != 3
                            or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in p)
                            or not isclose(sum(p), 1., rel_tol=0., abs_tol=1e-12)):
                        raise ValueError("Missing or invalid native scores")
                    wanted["scores"] = p
                    second, best = sorted(p)[-2:]
                    decision = "ambiguous"
                    if best >= PROFILE.min_score and best-second >= PROFILE.min_margin:
                        decision = ("lift", "place", "background")[p.index(best)]
                        ref = ObservationRef(s.session, t, index)
                        scores = None if decision == "background" else tuple(p[:2])
                        cell = None if last is None else Interval(last, t)
                        if cell is not None:
                            observed.append(Interval(offset+last, offset+t))
                        stream.append(Sample(ref, scores, cell))
                        wanted["result"] = collect(gate.update(ref, scores, previous_cell=cell), offset)
                        last = t
            if decision in ("absent", "ambiguous", "error", "occlusion"):
                stream.append(decision)
                wanted["result"] = collect(gate.interrupt(decision), offset)
                block += 1
                history, last = 0, None
            decisions[decision] += 1
            wanted["decision"] = decision
            if canonical(row) != canonical(wanted):
                raise ValueError("Unwitnessed native row")
        if canonical(s.rows[-1]) != canonical({"eof": collect(gate.finish(), offset)}):
            raise ValueError("Unwitnessed terminal result")
        streams.append(tuple(stream))
    trial = ActionTrial(source.session, source.group, source.duration_ns, source.reviewed,
                        tuple(observed), reference, tuple(predicted))
    if permitted(run, attempt) is not True:
        raise PermissionError("Expired DEV attempt")
    return Projection(trial, tuple(streams), dict(decisions), dict(abstentions), seal)


@dataclass(frozen=True)
class Comparison:
    """The custodian must pin this scope before evaluating the single candidate."""
    run: str
    attempt: str
    ledger: str
    reference_seal: str
    cuts_ns: tuple[int, ...]
    iou_numerator: int
    iou_denominator: int
    max_transition_gap_ns: int

    @property
    def seal(self) -> str:
        return fingerprint(asdict(self))


@dataclass(frozen=True)
class AttemptManifest:
    """Custodian's absolute-clock projection, never inferred from score rows.

    The resolver verifies the original attempt and its binding to this ledger
    independently of the Comparison grant. No local-clock fallback.
    """
    original_sha256: str
    run: str
    attempt: str
    ledger: str
    ends_ns: tuple[int, ...]


def evaluate_dev(frozen: Frozen, segments: tuple[Segment, ...], plan: Comparison, *,
                 authorized: Callable[[str], bool],
                 resolve: Callable[[str], AttemptManifest | None]) -> dict:
    """Historical dev-unica-r1 only. Resolve the authenticated attempt by plan."""
    if authorized(plan.seal) is not True:
        raise PermissionError("Separate DEV evaluation authorization required")
    if not segments or any(s.historical_end_ns is None for s in segments):
        raise ValueError("Historical Comparison requires absolute segments")
    # load_frozen enforces adjacent exclusive boundaries and the final duration.
    # Neither a re-sealed ledger nor that adjacency proves custody of the attempt.
    ends = tuple(m.original_pts_ns[0] for m in frozen.maps[1:]) + (frozen.source.duration_ns,)
    record = resolve(plan.seal)
    if (type(record) is not AttemptManifest or type(record.ends_ns) is not tuple
            or any(type(t) is not int for t in record.ends_ns)
            or record != AttemptManifest(frozen.source.sha256, plan.run, plan.attempt, plan.ledger, ends)
            or tuple(s.historical_end_ns for s in segments) != ends):
        raise ValueError("Historical attempt or endpoint mismatch")
    return _evaluate(frozen, segments, plan, authorized=authorized, scope="dev-single-review")


def evaluate_lab(frozen: Frozen, segments: tuple[Segment, ...], plan: Comparison, *,
                 authorized: Callable[[str], bool]) -> dict:
    """Local-clock lab only; its output is not historical evidence."""
    if any(s.historical_end_ns is not None for s in segments):
        raise ValueError("Local segments required")
    return _evaluate(frozen, segments, plan, authorized=authorized, scope="local-lab")


def _evaluate(frozen: Frozen, segments: tuple[Segment, ...], plan: Comparison, *,
              authorized: Callable[[str], bool], scope: str) -> dict:
    """One result, with a separate current evaluation grant.

    Physical cuts are supplied independently; a file seam is not a cut.
    Never call on a partial reference, or infer permission from custody.
    """
    def permitted(run, attempt):
        return (run, attempt) == (plan.run, plan.attempt) and authorized(plan.seal) is True

    if not permitted(plan.run, plan.attempt):
        raise PermissionError("Separate DEV evaluation authorization required")
    if (frozen.seal != plan.reference_seal or tuple(s.mapping for s in segments) != frozen.maps
            or not set(plan.cuts_ns).issubset(frozen.source.pts_ns)):
        raise ValueError("Wrong reference, cut or segment ledger")
    result = project(frozen.source, segments, run=plan.run, attempt=plan.attempt,
                     reference=frozen.reference, expected=plan.ledger, permitted=permitted)
    trials = tuple(b.trial for b in partition_action_trial(result.trial, plan.cuts_ns))
    report, groups = evaluate_action_trials(
        trials, iou_numerator=plan.iou_numerator, iou_denominator=plan.iou_denominator,
        max_transition_gap_ns=plan.max_transition_gap_ns)
    negative = evaluate_negative_exposure(trials)
    if not permitted(plan.run, plan.attempt):
        raise PermissionError("Evaluation permission withdrawn")
    return dict(scope=scope, seal=plan.seal, groups=len(groups),
                report=report, negative=negative, decisions=result.decisions,
                abstentions=result.abstentions)
