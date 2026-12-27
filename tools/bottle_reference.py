"""Build private TRAIN reference bytes from separately adjudicated native stills.

The host authenticates the complete decision, including each explicit absence
and every hold. This module has no file reader, model or grant provider.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO

from sanvic.corpus_audit import MAX_SESSIONS, audit_corpus
from sanvic.corpus_media import _MediaIndex
from sanvic.cvat_collection import _prepared_sizes
from sanvic.object_dataset import _JSONLReader
from sanvic.prepare_image_corpus import image_sessions
from tools.bottle_handoff import _ledger
from tools.corpus_binding import CopyEvidence
from tools.corpus_lineage import Origin, audit_lineage
from tools.mvp16 import canonical, fingerprint
from tools.support_provenance import digest


@dataclass(frozen=True, slots=True)
class BottleDecision:
    """One external ruling on the full image; xyxy edges in native pixels."""

    copy: CopyEvidence
    review_sha256: str
    ruling_sha256: str
    status: str
    boxes: tuple[tuple[int, int, int, int], ...]

    def __post_init__(self) -> None:
        if (type(self.copy) is not CopyEvidence or not digest(self.review_sha256)
                or not digest(self.ruling_sha256) or type(self.status) is not str
                or self.status not in ("positive", "negative", "gap")
                or type(self.boxes) is not tuple or len(self.boxes) > 500
                or bool(self.boxes) != (self.status == "positive")):
            raise ValueError("Invalid Bottle decision or coverage")
        for box in self.boxes:
            if (type(box) is not tuple or len(box) != 4 or any(type(v) is not int for v in box)
                    or not 0 <= box[0] < box[2] <= self.copy.width
                    or not 0 <= box[1] < box[3] <= self.copy.height):
                raise ValueError("Invalid native Bottle rectangle")
        if len(set(self.boxes)) != len(self.boxes):
            raise ValueError("Duplicate Bottle rectangle")


@dataclass(frozen=True, slots=True)
class ReferenceScope:
    """Immutable host record for this preparation only, in whole UTC seconds."""

    recipient: str
    valid_from: int
    valid_until: int
    manifest_sha256: str
    media_index_sha256: str
    provenance_sha256: str
    schedule_sha256: str
    decisions: tuple[BottleDecision, ...]
    origins: tuple[Origin, ...]
    withheld_keys: frozenset[str]

    def __post_init__(self) -> None:
        if (type(self.recipient) is not str or not 1 <= len(self.recipient) <= 128
                or not self.recipient.isprintable() or self.recipient.strip() != self.recipient
                or type(self.valid_from) is not int or type(self.valid_until) is not int
                or not 0 <= self.valid_from < self.valid_until < 2**63
                or not all(map(digest, (self.manifest_sha256, self.media_index_sha256,
                                        self.provenance_sha256, self.schedule_sha256)))):
            raise ValueError("Invalid TRAIN reference scope")
        if (type(self.decisions) is not tuple or not 1 <= len(self.decisions) <= 1000
                or any(type(d) is not BottleDecision for d in self.decisions)
                or sum(len(d.boxes) for d in self.decisions) > 20_000
                or len({d.review_sha256 for d in self.decisions}) != len(self.decisions)
                or len({d.ruling_sha256 for d in self.decisions}) != len(self.decisions)
                or type(self.origins) is not tuple or not 1 <= len(self.origins) <= MAX_SESSIONS
                or any(type(o) is not Origin for o in self.origins)
                or type(self.withheld_keys) is not frozenset
                or not self.withheld_keys.issubset({o.key for o in self.origins})):
            raise ValueError("Invalid TRAIN decisions, history or holds")

    def commitment(self) -> str:
        """A fingerprint for comparison with the host's independent record."""
        return fingerprint([
            "train-bottle-reference-v1", self.recipient, self.valid_from, self.valid_until,
            self.manifest_sha256, self.media_index_sha256, self.provenance_sha256,
            self.schedule_sha256, [fingerprint(asdict(row)) for row in self.decisions],
            [fingerprint(asdict(row)) for row in self.origins], sorted(self.withheld_keys),
        ])


def _frame(decision: BottleDecision) -> dict:
    copy = decision.copy
    return {
        "kind": "frame", "session_id": copy.session_id, "frame_index": 0,
        "objects": [
            {"class_id": 39, "box": [l / copy.width, t / copy.height,
                                      r / copy.width, b / copy.height]}
            for l, t, r, b in decision.boxes
        ],
    }


def build_reference(
    manifest: bytes, media_index: bytes, provenance: bytes, schedule: bytes, *,
    recipient: str, resolve: Callable[[], ReferenceScope],
    current: Callable[[str], bool], clock: Callable[[], int],
) -> bytes:
    """Return one v1 reference, preserving missing frames. No automatic freeze.

    All input buffers require prior access. The trusted resolver and current
    callback must be independent of the candidate. A gap allows processing
    metadata for that position; a withdrawn copy blocks its entire family.
    """
    scope = resolve()
    if (type(scope) is not ReferenceScope or type(recipient) is not str
            or recipient != scope.recipient):
        raise PermissionError("Expected the authorized TRAIN recipient")
    pin = scope.commitment()
    last = scope.valid_from

    def check() -> None:
        nonlocal last
        if current(pin) is not True:
            raise PermissionError("TRAIN reference permission required")
        now = clock()
        if type(now) is not int or not last <= now < scope.valid_until:
            raise PermissionError("Invalid TRAIN reference time")
        last = now

    check()
    for data, expected in ((manifest, scope.manifest_sha256), (media_index, scope.media_index_sha256),
                           (provenance, scope.provenance_sha256), (schedule, scope.schedule_sha256)):
        if (type(data) is not bytes or not 0 < len(data) <= 4 * 1024**2
                or sha256(data).hexdigest() != expected):
            raise ValueError("Unbound TRAIN inventory")
    sessions, _ = image_sessions(BytesIO(manifest))
    if len(sessions) != len(scope.decisions) or any(s.partition != "train" for s in sessions):
        raise ValueError("Expected one decision for every TRAIN still")
    lineage = audit_lineage(BytesIO(manifest), scope.origins)
    lineage.require_isolated()
    if any(f.partitions and not scope.withheld_keys.isdisjoint(f.members) for f in lineage.families):
        raise PermissionError("Withheld TRAIN family")
    origins = {o.key: o for o in scope.origins if o.selected}
    sizes, _ = _prepared_sizes(BytesIO(provenance), sessions)
    check()
    _ledger(BytesIO(schedule), list(zip(sessions, sizes, strict=True)))
    entries = _MediaIndex(BytesIO(media_index)).entries()
    # These buffers are immutable and have passed their complete strict readers.
    source = _JSONLReader(BytesIO(provenance))
    source._read_json()
    native = _JSONLReader(BytesIO(schedule))
    metadata = dict(
        partition="train", class_id=39, temporal_sequence=False, adjudication_scope=pin,
        image_manifest_sha256=scope.manifest_sha256, media_index_sha256=scope.media_index_sha256,
        image_provenance_sha256=scope.provenance_sha256, prepared_dimensions_checked=True,
    )
    rows = [canonical(dict(kind="manifest", schema_version=1, role="reference", metadata=metadata))]
    sources: set[str] = set()
    pixels: set[tuple[int, int, str]] = set()
    for i, (session, entry, size, decision) in enumerate(
        zip(sessions, entries, sizes, scope.decisions, strict=True)
    ):
        check()
        copy = decision.copy
        origin = origins[session.session_id]
        info = source._read_json()
        geometry = (*size, copy.pixels_sha256)
        if (entry != (session.session_id, f"images/frame_{i:012d}.png")
                or copy.session_id != session.session_id or size != (copy.width, copy.height)
                or info["source_size"] != info["png_size"]
                or info["source_sha256"] != copy.original_sha256
                or copy.original_sha256 not in (origin.sha256, *origin.related_sha256)
                or native._read_json()["pixels"] != copy.pixels_sha256
                or copy.original_sha256 in sources or geometry in pixels):
            raise ValueError("Unbound or repeated reviewed still")
        sources.add(copy.original_sha256)
        pixels.add(geometry)
        if decision.status != "gap":
            rows.append(canonical(_frame(decision)))
    rows.append(canonical(dict(kind="end", records=len(rows) - 1)))
    data = ("\n".join(rows) + "\n").encode()
    check()
    totals = audit_corpus(BytesIO(manifest), BytesIO(data))["partitions"]["train"]
    if (totals["missing_annotation_frames"] != sum(d.status == "gap" for d in scope.decisions)
            or totals["negative_sessions"] != sum(d.status == "negative" for d in scope.decisions)):
        raise ValueError("Inconsistent TRAIN reference coverage")
    check()
    return data
