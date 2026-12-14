"""Local r1 fixture: synthetic scores, no video or neural inference."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import chain
import json
from typing import Callable, Iterable

from .action_events import ActionEvent
from .action_producer import ActionCandidate, ActionProducer, Interruption
from .offline_action_time import ActionTimeSettings
from .temporal import Interval, ObservationRef

BASE = 2**53 + 1
STEP = 100_000_000
DURATION = BASE + 8 * STEP
PROFILE = ActionTimeSettings(2, .60, .20, STEP, 2, 150_000_000)
SCORES = ((.9, .1), (.1, .9))


def digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


CLIP = digest(["synthetic-grid-r1", BASE, STEP, DURATION])[:32]
CONTEXT = digest(["synthetic-context-r1", CLIP])[:32]
SOURCE_HASH = digest(["synthetic-scores-r1", SCORES])
PROFILE_HASH = digest(["action-r1", ["lift", "place"], asdict(PROFILE)])


@dataclass(frozen=True)
class Sample:
    ref: ObservationRef
    scores: tuple[float, float] | None  # None only for observed background
    cell: Interval | None


def fixture() -> tuple[Sample | Interruption, ...]:
    # Only the fixture declares this grid. The last confirmed run loses support.
    def frame(index: int, scores: tuple[float, float] | None) -> Sample:
        pts = BASE + index * STEP
        return Sample(ObservationRef(CLIP, pts, index), scores,
                      Interval(pts - STEP, pts) if index not in (0, 5) else None)

    return (frame(0, SCORES[0]), frame(1, SCORES[0]), frame(2, None),
            frame(3, SCORES[1]), frame(4, SCORES[1]), "cut", frame(5, None))


@dataclass(frozen=True)
class DemoFixture:
    clip: str
    context: str
    duration: int
    profile: ActionTimeSettings
    model_hash: str
    profile_hash: str


SYNTHETIC = DemoFixture(CLIP, CONTEXT, DURATION, PROFILE, SOURCE_HASH, PROFILE_HASH)


def deliver(stream: Iterable[Sample | Interruption], post: Callable[[ActionEvent], int],
            *, demo: DemoFixture = SYNTHETIC) -> list[dict]:
    """Keep local evidence, including non-deliveries, separate from API events."""
    producer = ActionProducer(demo.profile, demo.duration)
    evidence = []
    for item in chain(stream, (None,)):
        if item is None:
            result = producer.finish()
        elif isinstance(item, Sample):
            if item.ref.session_id != demo.clip:
                raise ValueError("Unexpected demo clip")
            result = producer.update(item.ref, item.scores, previous_cell=item.cell)
        else:
            result = producer.interrupt(item)
        if result is None:
            continue
        run = result.run
        row = dict(block_index=str(result.block_index),
                   start_ns=str(run.action.first.timestamp_ns),
                   confirmation_ns=str(run.action.confirmation.timestamp_ns),
                   last_admitted_ns=str(run.last.timestamp_ns))
        frames = [run.action.first.frame_index, run.action.confirmation.frame_index, run.last.frame_index]
        if not isinstance(result, ActionCandidate):
            evidence.append(dict(row, frames=frames, abstention=result.reason, end_ns=None))
            continue
        event = ActionEvent(
            schema_version=1, kind="observable_action", action="lift" if run.action.label == 0 else "place",
            clip_id=demo.clip, context_id=demo.context, duration_ns=str(demo.duration), **row,
            end_ns=str(result.interval.end_ns), model_sha256=demo.model_hash, profile_sha256=demo.profile_hash,
            close_reason={"change": "class_change", "uncertain": "observed_background"}[run.reason],
        )
        evidence.append(dict(event.model_dump(), frames=frames, http=post(event)))
    return evidence
