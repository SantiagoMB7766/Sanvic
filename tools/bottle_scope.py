"""Verify an externally authorized, one-model DEV request before production.

The host resolves an immutable snapshot outside the candidate directory and
checks its *whole* commitment against the current authenticated operation.
This module cannot issue a grant or authenticate an operator.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from sanvic.corpus_audit import MAX_SESSIONS
from sanvic.cvat_collection import _prepared_sizes
from sanvic.object_dataset import _JSONLReader
from sanvic.prepare_image_corpus import image_sessions
from tools import bottle_handoff as hand
from tools.bottle_production import Production, Request, produce
from tools.corpus_binding import CopyEvidence
from tools.corpus_lineage import Origin, audit_lineage
from tools.mvp16 import canonical, fingerprint
from tools.support_provenance import digest


_METADATA_LIMIT = 4 * 1024 * 1024


def _request_key(request: Request) -> dict:
    # Path equality can ignore case on Windows. Pin the path spelling as well.
    fields = asdict(request)
    for group in (fields, fields["corpus"]):
        for key, value in group.items():
            if isinstance(value, Path):
                group[key] = str(value)
    return fields


@dataclass(frozen=True, slots=True)
class InferenceScope:
    """One external decision, including every prepared copy in session order.

    The interval is the intersection of all permissions, in UTC seconds.
    ``copies`` identifies versioned evidence, including the permission for
    this particular model. ``origins`` also includes unselected relatives.
    """

    request: Request
    recipient: str
    purpose: str
    model_sha256: str
    valid_from: int
    valid_until: int
    copies: tuple[CopyEvidence, ...]
    origins: tuple[Origin, ...]
    withheld_sha256: frozenset[str]

    def __post_init__(self) -> None:
        if (type(self.request) is not Request
                or type(self.recipient) is not str or not 1 <= len(self.recipient) <= 128
                or self.recipient != self.recipient.strip() or not self.recipient.isprintable()
                or type(self.purpose) is not str or self.purpose != "dev_bottle_inference"
                or not digest(self.model_sha256)
                or self.model_sha256 != hand._MODELS[self.request.role].MODEL_SHA256
                or type(self.valid_from) is not int or type(self.valid_until) is not int
                or not 0 <= self.valid_from < self.valid_until < 2**63):
            raise ValueError("Invalid DEV inference scope")
        if (type(self.copies) is not tuple or not 1 <= len(self.copies) <= 1000
                or any(type(c) is not CopyEvidence for c in self.copies)
                or type(self.origins) is not tuple or not 1 <= len(self.origins) <= MAX_SESSIONS
                or any(type(o) is not Origin for o in self.origins)
                or type(self.withheld_sha256) is not frozenset
                or len(self.withheld_sha256) > MAX_SESSIONS * 65
                or not all(map(digest, self.withheld_sha256))):
            raise ValueError("Invalid DEV evidence or history")

    def commitment(self) -> str:
        """Bind even omitted relatives and the entire set of effective holds."""
        return fingerprint([
            "dev-bottle-inference-v1", _request_key(self.request), self.recipient,
            self.purpose, self.model_sha256, self.valid_from, self.valid_until,
            [fingerprint(asdict(row)) for row in self.copies],
            [fingerprint(asdict(row)) for row in self.origins],
            sorted(self.withheld_sha256),
        ])


def _metadata(path: Path, check: Callable[[], None]) -> bytes:
    check()
    with hand._regular(path) as stream:
        data = stream.read(_METADATA_LIMIT + 1)
    check()
    if len(data) > _METADATA_LIMIT:
        raise ValueError("Oversized inference metadata")
    return data


def _check_selection(scope: InferenceScope, check: Callable[[], None]) -> None:
    """Only read plan, inventory, media index, source metadata and expected receipts."""
    request = scope.request
    check()
    plan = hand._document(request.plan, request.plan_sha256)
    check()
    metadata = plan.get("metadata")
    if (type(metadata) is not dict or metadata.get("partition") != request.corpus.partition
            or not digest(metadata.get("reference_sha256"))):
        raise ValueError("Unexpected inference plan")
    manifest = _metadata(request.corpus.manifest, check)
    sessions, sealed = image_sessions(BytesIO(manifest))
    if (sealed != metadata.get("manifest_sha256") or len(sessions) != len(scope.copies)
            or any(s.partition != request.corpus.partition for s in sessions)):
        raise PermissionError("Unbound inventory or partition")
    lineage = audit_lineage(BytesIO(manifest), scope.origins)
    lineage.require_isolated()
    held, found = set(), set()
    origins = {o.key: o for o in scope.origins if o.selected}
    for row in scope.origins:
        for value in (row.sha256, *row.related_sha256):
            if value in scope.withheld_sha256:
                held.add(row.key)
                found.add(value)
    if found != scope.withheld_sha256 or any(
        family.partitions and not held.isdisjoint(family.members) for family in lineage.families
    ):
        raise PermissionError("Unresolved hold or withheld family")

    provenance = _metadata(request.corpus.provenance, check)
    sizes, source_digest = _prepared_sizes(BytesIO(provenance), sessions)
    if source_digest != metadata.get("image_provenance_sha256"):
        raise ValueError("Unbound preparation metadata")
    media_digest = sha256(_metadata(request.corpus.media_index, check)).hexdigest()
    schedule = _metadata(request.schedule, check)
    images = list(zip(sessions, sizes, strict=True))
    ledger = hand._ledger(BytesIO(schedule), images)
    # Reject an inconsistent grant (even with a matching file seal) before
    # the producer opens the reference. It will verify its contents itself.
    identity = dict(partition=request.corpus.partition, manifest_sha256=sealed,
                    image_provenance_sha256=source_digest, media_index_sha256=media_digest,
                    reference_sha256=metadata["reference_sha256"])
    expected = hand._plan(identity, images, ledger, plan.get("revision"),
                          metadata.get("environment"), metadata.get("max_forwards"))
    if canonical(plan) != canonical(expected):
        raise ValueError("Unbound plan, media index or native schedule")
    # Both immutable buffers have passed the strict readers above. Link the
    # *source* JPEG or PNG and the native pixels to the same approved copy.
    source = _JSONLReader(BytesIO(provenance))
    source._read_json()
    native = _JSONLReader(BytesIO(schedule))
    for (session, size), evidence in zip(images, scope.copies, strict=True):
        origin = origins[session.session_id]
        if (session.session_id != evidence.session_id
                or size != (evidence.width, evidence.height)
                or evidence.original_sha256 != source._read_json()["source_sha256"]
                or evidence.original_sha256 not in (origin.sha256, *origin.related_sha256)
                or evidence.pixels_sha256 != native._read_json()["pixels"]):
            raise PermissionError("Unbound source, copy or pixels")
    check()


def produce_authorized(
    request: Request, *, recipient: str, resolve: Callable[[], InferenceScope],
    current: Callable[[str], bool], clock: Callable[[], int],
) -> Production:
    """Require the host's live, exact approval before reading candidate data.

    ``current`` must use an external commitment and check withdrawal, the
    operator and the active attempt. It must not learn a pin from this call.
    """
    scope = resolve()
    if (type(scope) is not InferenceScope or type(request) is not Request
            or type(recipient) is not str or recipient != scope.recipient
            or _request_key(scope.request) != _request_key(request)):
        raise PermissionError("Unbound operator or production request")
    pin = scope.commitment()
    last = scope.valid_from

    def check() -> None:
        nonlocal last
        if current(pin) is not True:
            raise PermissionError("Inactive inference decision")
        now = clock()
        if type(now) is not int or not last <= now < scope.valid_until:
            raise PermissionError("Invalid inference decision time")
        last = now

    def active(candidate: Request) -> bool:
        check()
        return candidate is request

    _check_selection(scope, check)
    return produce(request, current=active)
