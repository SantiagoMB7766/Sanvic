"""Isolated DEV prototype: conservative lift/deposit candidates from measured gaps.

Not a detector, not a calibration procedure, not SANVIC's event contract.
Requires independent valid geometry and explicit continuity/support evidence.
All time values are native-clock nanoseconds; gaps are integer micrometres.
"""
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Iterable, Iterator, Literal

State = Literal['contact', 'airborne']


@dataclass(frozen=True)
class Profile:
    contact_max_um: int
    airborne_min_um: int
    max_width_um: int
    max_gap_ns: int
    dwell_ns: int
    dwell_samples: int
    max_transition_ns: int

    def __post_init__(self):
        if any(type(x) is not int for x in vars(self).values()):
            raise ValueError('Profile requires integer physical units')
        if not (0 <= self.contact_max_um < self.airborne_min_um
                and self.max_width_um >= 0 and self.max_gap_ns > 0
                and self.dwell_ns > 0 and self.dwell_samples >= 2
                and self.max_transition_ns >= self.dwell_ns):
            raise ValueError('Invalid predeclared profile')


@dataclass(frozen=True)
class Sample:
    frame_index: int
    pts_ns: int
    segment: int
    # None means geometry absent or invalid; never substitute a detector box.
    gap_um: tuple[int, int] | None
    # True/False: independently corroborated support/no support; None: unknown.
    supported: bool | None
    geometry_verified: bool
    continuous_from_previous: bool


@dataclass(frozen=True)
class Candidate:
    action: Literal['lift', 'deposit']
    segment: int
    # Change occurred somewhere between the last old-state sample and the
    # first sample in the confirmed new-state run, not at an exact instant.
    bracket_start_ns: int
    bracket_end_ns: int
    confirmed_ns: int
    old_frame: int
    first_new_frame: int
    confirmation_frame: int


def _validate(sample: Sample):
    if type(sample) is not Sample:
        raise ValueError('Unexpected sample')
    if any(type(x) is not int or x < 0 for x in
           (sample.frame_index, sample.pts_ns, sample.segment)):
        raise ValueError('Invalid native index, time or segment')
    if type(sample.geometry_verified) is not bool or type(sample.continuous_from_previous) is not bool:
        raise ValueError('Explicit boolean evidence flags required')
    if sample.supported is not None and type(sample.supported) is not bool:
        raise ValueError('Support must be corroborated, absent or unknown')
    gap = sample.gap_um
    if gap is not None and (type(gap) is not tuple or len(gap) != 2 or
                            any(type(x) is not int for x in gap) or gap[0] > gap[1]):
        raise ValueError('Invalid physical interval')


def _classify(sample: Sample, profile: Profile) -> tuple[str, str]:
    gap = sample.gap_um
    if not sample.geometry_verified:
        return 'unknown', 'unverified_geometry'
    if gap is None:
        return 'unknown', 'missing_bounds'
    low, high = gap
    if high < 0:
        return 'unknown', 'negative_gap'
    if high - low > profile.max_width_um:
        return 'unknown', 'wide_bounds'
    if sample.supported is True:
        if low > 0 or high > profile.contact_max_um:
            # Actual support implies zero separation; retain no contradictory
            # evidence or imprecise claimed contact as a bridge.
            return 'unknown', 'conflicting_support'
        return 'contact', 'supported'
    if sample.supported is False and low >= profile.airborne_min_um:
        return 'airborne', 'separated'
    # Valid, bounded geometry, but neither endpoint is established. This may
    # occur while rising/falling. Not a positive claim or a missing frame.
    return 'intermediate', 'unknown_support' if sample.supported is None else 'below_separation'


def transitions(samples: Iterable[Sample], profile: Profile) -> Iterator[Candidate]:
    """One stream, constant retained state. Never joins gaps or track resets.

    Candidate means endpoint transition corroborated under the supplied
    evidence; it does not prove what caused it. No output for incomplete
    transitions, ambiguous endpoints or invalid continuity. A valid bounded
    intermediate can bridge a transition, but missing geometry cannot.
    Materialize output privately only after successful full source closure;
    streamed candidates alone do not authenticate EOF or establish permission.
    """
    if type(profile) is not Profile:
        raise ValueError('Explicit frozen profile required')
    def classified():
        for sample in samples:
            _validate(sample)
            yield sample, _classify(sample, profile)[0]

    yield from _transitions(classified(), profile)


def _transitions(rows: Iterable[tuple[Sample, str]], profile: Profile) -> Iterator[Candidate]:
    prev = None
    anchor = None
    anchor_state = None
    run_state = None
    run_first = None
    run_count = 0
    for s, state in rows:
        if prev is not None and (s.frame_index <= prev.frame_index or s.pts_ns <= prev.pts_ns):
            raise ValueError('Non-monotonic source clock or index')
        disconnected = (prev is None or s.segment != prev.segment
                        or s.frame_index != prev.frame_index + 1
                        or s.pts_ns - prev.pts_ns > profile.max_gap_ns
                        or not s.continuous_from_previous)
        prev = s
        if disconnected or state == 'unknown':
            anchor = anchor_state = run_state = run_first = None
            run_count = 0
        if state == 'unknown':
            continue
        if anchor is not None and s.pts_ns - anchor.pts_ns > profile.max_transition_ns:
            anchor = anchor_state = run_state = run_first = None
            run_count = 0
        if state == 'intermediate':
            run_state = run_first = None
            run_count = 0
            continue
        if state == anchor_state:
            # Already confirmed origin; latest supported origin observation
            # tightens the left bracket and cancels an unconfirmed excursion.
            anchor = s
            run_state = run_first = None
            run_count = 0
            continue
        if state != run_state:
            run_state, run_first, run_count = state, s, 1
        else:
            run_count += 1
        if (run_count < profile.dwell_samples or
                s.pts_ns - run_first.pts_ns < profile.dwell_ns):
            continue
        if anchor is not None:
            yield Candidate('lift' if state == 'airborne' else 'deposit', s.segment,
                            anchor.pts_ns, run_first.pts_ns, s.pts_ns,
                            anchor.frame_index, run_first.frame_index, s.frame_index)
        anchor, anchor_state = s, state
        run_state = run_first = None
        run_count = 0


if TYPE_CHECKING:
    import numpy as np
    from sanvic.offline_bottle_tracking import PartialSupport, TrackingProfile, VisualTrack
    from sanvic.temporal import ObservationRef, SessionClock


@dataclass(frozen=True)
class GapWitness:
    """Independent physical evidence, bound to one observation and segment."""

    ref: 'ObservationRef'
    segment: int
    gap_um: tuple[int, int] | None
    supported: bool | None
    geometry_verified: bool
    continuity_verified: bool


@dataclass(frozen=True)
class ContactReport:
    session_id: str
    observations: int
    contact: int
    airborne: int
    intermediate: int
    unknown: int
    candidates: tuple[Candidate, ...]


@dataclass(frozen=True, slots=True)
class EvidenceRun:
    """Inclusive sample bounds only. No duration inferred after the last row."""
    first: int
    last: int
    first_ns: int
    last_ns: int
    segment: int | None
    state: str
    reason: str
    cut_before: str | None


@dataclass(frozen=True)
class DiagnosticReport(ContactReport):
    runs: tuple[EvidenceRun, ...]


@dataclass(frozen=True)
class PartialReport(DiagnosticReport):
    partials: tuple['PartialSupport', ...]


_LOSS_REASONS = frozenset({
    'ambiguous', 'missing_frame', 'no_recovery', 'detector_disagreement',
    'unseeded', 'no_bottle', 'multiple_bottles',
    'border_or_size', 'weak_features', 'forward_unavailable', 'backward_unavailable',
    'insufficient_flow', 'inconsistent_flow', 'scale_jump', 'flow_border', 'appearance_changed',
})


def evaluate_contact_tracks_lab(
    clock: 'SessionClock', tracks: Iterable['VisualTrack'], *,
    expected_ns: tuple[int, ...], profile: Profile,
    provider: Callable[['VisualTrack'], GapWitness | None],
    permitted: Callable[[], bool], source_closed: Callable[[], bool],
    diagnostics: bool = False,
) -> ContactReport:
    """Join a native-clock track stream to externally verified gap measurements.

    The trusted caller admits the copy and profile, authenticates the native
    schedule and supplies live permission and independent EOF checks. Neither
    visual geometry nor callback success establishes a physical fact by itself.
    Return no report on a malformed, incomplete, revoked or unsealed stream.
    Unknown evidence breaks transitions without turning into negative coverage.
    No image retention, wire event, storage, inference or default activation.
    """
    from sanvic.offline_bottle_tracking import VisualTrack
    from sanvic.temporal import MAX_NS, ObservationRef, SessionClock

    if (type(diagnostics) is not bool
            or type(clock) is not SessionClock or clock.time_basis != 'video_position'
            or clock.time_quality != 'reported' or type(profile) is not Profile
            or type(expected_ns) is not tuple or not 1 <= len(expected_ns) <= 32768
            or any(type(t) is not int or not 0 <= t <= MAX_NS for t in expected_ns)
            or any(a >= b for a, b in zip(expected_ns, expected_ns[1:]))
            or not all(callable(f) for f in (provider, permitted, source_closed))):
        raise ValueError('Invalid admitted contact schedule or profile')

    def require_permission() -> None:
        if permitted() is not True:
            raise PermissionError('Contact evaluation permission unavailable')

    require_permission()
    source = iter(tracks)
    counts = dict(contact=0, airborne=0, intermediate=0, unknown=0)

    runs: list[EvidenceRun] = []

    def samples() -> Iterator[tuple[Sample, str]]:
        previous_segment = None
        for index, timestamp in enumerate(expected_ns):
            require_permission()
            try:
                track = next(source)
            except StopIteration as exc:
                raise ValueError('Incomplete contact source') from exc
            require_permission()
            if (type(track) is not VisualTrack or type(track.ref) is not ObservationRef
                    or track.ref.session_id != clock.session_id
                    or track.ref.frame_index != index or track.ref.timestamp_ns != timestamp):
                raise ValueError('Contact track does not match native schedule')
            valid = (track.center is not None and track.corners is not None
                     and type(track.segment) is int and track.segment > 0
                     and track.reason in ('seed', 'flow', 'reacquired'))
            adjacent = (valid and previous_segment == track.segment
                        and track.reason == 'flow' and track.break_reason is None and index > 0
                        and timestamp - expected_ns[index-1] <= profile.max_gap_ns)
            witness = provider(track) if valid else None
            require_permission()
            if witness is None:
                sample = Sample(index, timestamp, track.segment if valid else 0,
                                None, None, False, False)
            else:
                if (type(witness) is not GapWitness or type(witness.ref) is not ObservationRef
                        or witness.ref != track.ref or type(witness.segment) is not int
                        or witness.segment != track.segment
                        or type(witness.continuity_verified) is not bool):
                    raise ValueError('Unbound physical gap witness')
                sample = Sample(index, timestamp, witness.segment, witness.gap_um,
                                witness.supported, witness.geometry_verified,
                                adjacent and witness.continuity_verified)
            _validate(sample)
            state, reason = _classify(sample, profile)
            counts[state] += 1
            if diagnostics:
                if not valid:
                    reason = (track.reason if type(track.reason) is str
                              and track.reason in _LOSS_REASONS
                              else 'tracking_lost')
                elif witness is None:
                    reason = 'missing_witness'
                cut = None
                if index and timestamp - expected_ns[index-1] > profile.max_gap_ns:
                    cut = 'clock_gap'
                elif index and valid:
                    if track.reason == 'reacquired':
                        cut = 'reacquired'
                    elif previous_segment != track.segment:
                        cut = 'segment_start'
                    elif not adjacent:
                        cut = 'tracking_break'
                    elif witness is not None and not witness.continuity_verified:
                        cut = 'unverified_continuity'
                segment = track.segment if valid else None
                first, first_ns = index, timestamp
                if (runs and cut is None and runs[-1].segment == segment
                        and runs[-1].state == state and runs[-1].reason == reason):
                    prior = runs.pop()
                    first, first_ns, cut = prior.first, prior.first_ns, prior.cut_before
                runs.append(EvidenceRun(first, index, first_ns, timestamp, segment,
                                        state, reason, cut))
            previous_segment = track.segment if valid else None
            yield sample, state
        require_permission()
        try:
            next(source)
        except StopIteration:
            return
        raise ValueError('Unexpected trailing contact observation')

    try:
        candidates = tuple(_transitions(samples(), profile))
    finally:
        close = getattr(source, 'close', None)
        if close is not None:
            close()
    require_permission()
    if source_closed() is not True:
        raise ValueError('Contact source closure not verified')
    require_permission()
    fields = (clock.session_id, len(expected_ns), counts['contact'], counts['airborne'],
              counts['intermediate'], counts['unknown'], candidates)
    if diagnostics:
        report = DiagnosticReport(*fields, tuple(runs))
        require_permission()
        return report
    return ContactReport(*fields)


def stream_contact_transitions_lab(
    clock: 'SessionClock', frames: Iterable[tuple['ObservationRef', 'np.ndarray | None']], *,
    seed_box: tuple[int, int, int, int], tracking_profile: 'TrackingProfile',
    expected_ns: tuple[int, ...], profile: Profile,
    provider: Callable[['VisualTrack'], GapWitness | None],
    permitted: Callable[[], bool], source_closed: Callable[[], bool],
    diagnostics: bool = False, seed_guard: bool = False, partial_support: bool = False,
) -> ContactReport:
    """Stream one zero-origin video agenda; acquire and close only under the gate."""
    from sanvic.offline_bottle_tracking import BottleTracker, TrackingProfile
    from sanvic.temporal import ObservationRef

    if type(partial_support) is not bool or (partial_support and (diagnostics is not True or seed_guard is not True)):
        raise ValueError('Partial support requires diagnostics and seed guard')
    if type(seed_guard) is not bool:
        raise ValueError('Explicit seed guard flag required')
    if type(tracking_profile) is not TrackingProfile:
        raise ValueError('Explicit visual tracking profile required')
    if type(expected_ns) is tuple and expected_ns and expected_ns[0] != 0:
        raise ValueError('Tracker contact schedule must start at zero')

    def require_permission() -> None:
        if permitted() is not True:
            raise PermissionError('Contact evaluation permission unavailable')

    partials = []

    def tracks() -> Iterator['VisualTrack']:
        # The outer evaluator validates agenda and permission before advancing
        # this generator. Opening a reader can itself access private material.
        require_permission()
        tracker = BottleTracker(clock.session_id, seed_box, profile=tracking_profile,
                                seed_guard=seed_guard, partial_support=partial_support)
        try:
            require_permission()
            source = iter(frames)
            try:
                index = 0
                while True:
                    require_permission()
                    try:
                        ref, gray = next(source)
                    except StopIteration:
                        require_permission()
                        break
                    require_permission()
                    if (index >= len(expected_ns) or type(ref) is not ObservationRef
                            or ref.session_id != clock.session_id or ref.frame_index != index
                            or ref.timestamp_ns != expected_ns[index]):
                        raise ValueError('Contact frame does not match native schedule')
                    track = tracker.update(ref, gray)
                    if partial_support and tracker.partial is not None:
                        partials.append(tracker.partial)
                    yield track
                    index += 1
            finally:
                close = getattr(source, 'close', None)
                if close is not None:
                    close()
        finally:
            tracker.close()

    # The generator has closed both resources before the evaluator consults
    # the independent closure witness. Failure during either close suppresses
    # the entire report, even if a candidate was already formed.
    report = evaluate_contact_tracks_lab(
        clock, tracks(), expected_ns=expected_ns, profile=profile, provider=provider,
        permitted=permitted, source_closed=source_closed, diagnostics=diagnostics,
    )
    if not partial_support:
        return report
    result = PartialReport(**vars(report), partials=tuple(partials))
    require_permission()
    return result
