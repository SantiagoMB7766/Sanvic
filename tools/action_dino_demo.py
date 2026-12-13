"""Replay only the pinned generated c3 fixture from #288. No real clip resolver."""

from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from sanvic.action_demo import DemoFixture, Sample, digest
from sanvic.action_producer import Interruption
from sanvic.offline_action_time import ActionTimeSettings
from sanvic.temporal import Interval, ObservationRef

_BLIND = "0fb5c6d8767ce1417ad8b44e5eb3414e24a4c31e72f729210d9ee42fafeca8c1"
_MANIFEST = "040ab3100b76f54dccd3946d4f6b78eeaed84cf2b8dea9417c67229c77a3a48c"
_PROFILE = ActionTimeSettings(2, .70, .20, 200_000_000, 2, 250_000_000)


def _checked(path: Path, expected: str) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected generated fixture file")
    with path.open("rb") as stream:
        raw = stream.read(256_001)
    if len(raw) > 256_000 or sha256(raw).hexdigest() != expected:
        raise ValueError("Not the pinned generated fixture")
    return json.loads(raw)


def generated(output: Path) -> tuple[DemoFixture, list[Sample | Interruption]]:
    """The pinned blind bytes bind the model, which in turn binds the reader map."""
    blind = _checked(output / "blind.json", _BLIND)
    head = _checked(output / "head.json", blind["model"])
    if head["manifest"] != _MANIFEST:
        raise ValueError("Wrong generated timeline")
    clip = digest(["generated-c3", _MANIFEST])[:32]
    context = digest(["generated-context", clip])[:32]
    profile_hash = digest(["dino-temporal-1", ["lift", "place", "background"],
                           asdict(_PROFILE), 5])
    demo = DemoFixture(clip, context, 2**53 + 1 + 40 * 200_000_000, _PROFILE,
                       blind["model"], profile_hash)
    stream: list[Sample | Interruption] = []
    previous = None
    for row in blind["predictions"]["c3"][:-1]:
        boundary = row["boundary"]
        if boundary and boundary != "start":
            stream.append("absent" if boundary == "uncovered" else boundary)
            previous = None
        if row["decision"] == "warmup":
            continue
        if row["decision"] not in ("lift", "place", "background"):
            raise ValueError("Unexpected generated decision")
        ref = ObservationRef(clip, int(row["pts"]), row["index"])
        cell = Interval(previous, ref.timestamp_ns) if previous is not None else None
        scores = None if row["decision"] == "background" else tuple(row["scores"][:2])
        stream.append(Sample(ref, scores, cell))
        previous = ref.timestamp_ns
    return demo, stream
