"""In-process DEV only. The visual seal covers the archive, never physical claims."""

from bisect import bisect_left
from collections.abc import Callable
from dataclasses import dataclass

from sanvic.temporal import SessionClock
from tools.contact_transition_lab import DiagnosticReport, Profile, evaluate_contact_tracks_lab
from tools.visual_delivery import ArchiveProfile, Witness


@dataclass(frozen=True, slots=True)
class ContactReview:
    """Trusted custody object. Never deserialize or accept one from a client."""

    witness: Witness
    reviewer: str
    report: DiagnosticReport
    permitted: Callable[[], bool]

    def allows(self, witness: Witness, reviewer: str) -> bool:
        try:
            return (self.witness == witness and self.reviewer == reviewer
                    and self.permitted() is True)
        except Exception:
            return False

    def annotate(self, page: dict) -> None:
        """Only disclose rows in this page. Never extrapolate a terminal duration."""
        if self.report.observations != page["total_frames"]:
            raise ValueError("Contact schedule mismatch")
        runs = self.report.runs
        events = self.report.candidates
        pos = bisect_left(runs, page["start"], key=lambda run: run.last)
        event = bisect_left(events, page["start"], key=lambda c: c.confirmation_frame)
        for frame in page["frames"]:
            index = frame["index"]
            if pos >= len(runs) or not runs[pos].first <= index <= runs[pos].last:
                raise ValueError("Contact coverage mismatch")
            run = runs[pos]
            if ((index == run.first and str(run.first_ns) != frame["ns"])
                    or (index == run.last and str(run.last_ns) != frame["ns"])):
                raise ValueError("Contact clock mismatch")
            detail = dict(state=run.state, reason=run.reason, first=run.first, last=run.last,
                          cut=run.cut_before if index == run.first else None)
            if event < len(events) and events[event].confirmation_frame == index:
                item = events[event]
                if str(item.confirmed_ns) != frame["ns"] or item.segment != run.segment:
                    raise ValueError("Contact confirmation mismatch")
                detail["candidate"] = dict(action=item.action, old=item.old_frame,
                                           new=item.first_new_frame, confirmed=index)
                event += 1
            frame["contact_lab"] = detail
            if index == run.last:
                pos += 1


def contact_observer(archive: ArchiveProfile, clock: SessionClock, profile: Profile, *,
                     attempt: str,
                     provider: Callable, evaluate_allowed: Callable[[], bool],
                     reviewer: str, review_allowed: Callable[[], bool],
                     retain: Callable[[ContactReview], None]) -> Callable:
    """Pass only as run_local_archive(committed_tracks=...). One capture per observer.

    The host binds both gates and external evidence to this exact operation.
    Retain in private memory until a separately authorized review or withdrawal.
    """
    if (type(clock) is not SessionClock or clock.session_id != archive.clip
            or type(profile) is not Profile or type(reviewer) is not str or not reviewer
            or not all(callable(f) for f in (provider, evaluate_allowed, review_allowed, retain))):
        raise ValueError("Invalid contact binding")
    used = False

    def committed(actual: ArchiveProfile, witness: Witness, tracks: tuple,
                  closed: bool, permitted: Callable[[], bool]) -> None:
        nonlocal used
        if (used or actual is not archive or type(witness) is not Witness
                or witness.attempt != attempt or closed is not True):
            raise ValueError("Invalid contact attempt")
        used = True
        def live():
            return permitted() is True and evaluate_allowed() is True and permitted() is True

        report = evaluate_contact_tracks_lab(
            clock, tracks, expected_ns=archive.expected_ns, profile=profile,
            provider=provider, permitted=live, source_closed=lambda: closed,
            diagnostics=True)
        if type(report) is not DiagnosticReport or not live():
            raise PermissionError("Contact evaluation withdrawn")
        retain(ContactReview(witness, reviewer, report, review_allowed))

    return committed
