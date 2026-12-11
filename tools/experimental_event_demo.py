"""Replay experimental: geometría generada → adaptador v1 → API local."""

import argparse
import json
import os
from dataclasses import asdict
from typing import Literal

from sanvic.experimental_video_producer import DemoObservation, DemoResult, evaluate_synthetic_demo
from sanvic.synthetic_adapter import FixtureError, deliver_fixture
from sanvic.temporal import Interval, ObservationRef, SessionClock

Case = Literal["A", "B", "C"]
STEP_NS = 40_000_000
CLOCK = SessionClock("synthetic-experimental", "synthetic-experimental-demo",
                     "synthetic", "generated", STEP_NS)
SCENARIO = "experimental-replay"


def _evaluate_case(case: Case) -> DemoResult:
    left, contact, right = (-.5, -.2), (-.1, .1), (.2, .5)
    geometry = {
        "A": (left, contact, right),
        "B": (left, (-.4, -.15), (-.3, -.12)),
        # Occlusion after the candidate: a trace entry must never bypass the session gate.
        "C": (left, contact, right, None),
    }[case]
    samples = (
        DemoObservation(
            ObservationRef(CLOCK.session_id, index * STEP_NS, index),
            bounds, bounds is not None, bounds == contact,
            "abstain" if bounds is None else "observation",
        )
        for index, bounds in enumerate(geometry)
    )
    return evaluate_synthetic_demo(
        CLOCK, samples, expected_observations=len(geometry), margin=.08,
        max_gap_ns=80_000_000, max_crossing_ns=2_000_000_000, close_reason="source_closed",
    )


def _replay_fixture(interval: Interval) -> bytes:
    # One fully observed synthetic bracket, with no records for unobserved time.
    return json.dumps({
        "schema_version": 1,
        "kind": "synthetic_adapter_fixture",
        "time_basis": "synthetic",
        "source_id": CLOCK.source_id,
        "session_id": CLOCK.session_id,
        "scenario_id": SCENARIO,
        "end_ns": interval.end_ns,
        "records": [{
            "sequence": 0, "start_ns": interval.start_ns, "end_ns": interval.end_ns, "status": "event",
        }],
    }).encode()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("A", "B", "C"),
                        help="A: cruce; B: movimiento lateral; C: oclusión; D: repetir A")
    parser.add_argument("--port", required=True, type=int, help="Puerto de la API en 127.0.0.1")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port debe estar entre 1 y 65535")

    outcome = _evaluate_case(args.case)
    report = {
        "scenario": SCENARIO,
        "case": args.case,
        "producer_reason": outcome.reason,
        "geometry_coverage": [asdict(interval) for interval in outcome.geometry_coverage],
    }
    if outcome.event is None:
        print(json.dumps({**report, "results": []}))
        return 0

    interval = outcome.event.interval
    if interval is None or interval.start_ns != 0 or outcome.geometry_coverage != (interval,):
        print(json.dumps({**report, "code": "unrepresentable_fixture"}))
        return 2
    try:
        results = deliver_fixture(
            _replay_fixture(interval), port=args.port, ingest_token=os.environ.get("SANVIC_INGEST_TOKEN", ""),
        )
    except FixtureError as exc:
        print(json.dumps({**report, "code": exc.code}))
        return 2
    except ValueError:
        print(json.dumps({**report, "code": "invalid_configuration"}))
        return 2
    print(json.dumps({**report, "results": results}))
    return int(any(result["result"] == "delivery_failed" for result in results))


if __name__ == "__main__":
    raise SystemExit(main())
