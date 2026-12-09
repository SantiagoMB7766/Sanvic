"""Reproducible, streaming fixtures for the synthetic review queue."""

import json
from collections.abc import Iterator
from uuid import NAMESPACE_URL, uuid5

from .alerts import MAX_NS, SyntheticEvent, _is_id, _is_synthetic_id, _is_uint63


def synthetic_events(
    count: int,
    *,
    source_id: str = "synthetic-generator",
    session_id: str = "synthetic-session",
    scenario_id: str = "generic",
    step_ns: int = 1_000_000,
    uncertain_every: int = 0,
) -> Iterator[bytes]:
    """Yield v1 inputs without buffering. Zero uncertainty cadence disables it.

    Reuse a source/session/scenario and sequence only for the same logical event.
    Use a different session or scenario for independent runs in the same queue.
    """
    if (
        not _is_uint63(count)
        or not _is_uint63(step_ns)
        or step_ns == 0
        or count > MAX_NS // step_ns
        or not _is_uint63(uncertain_every)
        or not _is_synthetic_id(source_id)
        or not _is_synthetic_id(session_id)
        or not _is_id(scenario_id)
    ):
        raise ValueError("Invalid synthetic scenario configuration")

    # IDs omit timing and uncertainty: changing the event without changing its
    # identity is a conflict, rather than a second alert for the same event.
    scope = f"sanvic/synthetic/v1/{source_id}/{session_id}/{scenario_id}"
    for sequence in range(count):
        uncertainty = "none_known"
        if uncertain_every and (sequence + 1) % uncertain_every == 0:
            uncertainty = "synthetic_uncertainty"
        message = {
            "schema_version": SyntheticEvent.schema_version,
            "kind": SyntheticEvent.kind,
            "event_id": uuid5(NAMESPACE_URL, f"{scope}/{sequence}").hex,
            "source_id": source_id,
            "session_id": session_id,
            "taxonomy": SyntheticEvent.taxonomy,
            "event_type": SyntheticEvent.event_type,
            "start_ns": sequence * step_ns,
            "end_ns": (sequence + 1) * step_ns,
            "evidence_frame_indexes": [],
            "confidence": {"kind": "unknown", "value": None},
            "uncertainty": [uncertainty],
            "extensions": {"sanvic.synthetic": {"scenario_id": scenario_id, "sequence": sequence}},
        }
        yield json.dumps(message, separators=(",", ":"), sort_keys=True).encode("utf-8")
