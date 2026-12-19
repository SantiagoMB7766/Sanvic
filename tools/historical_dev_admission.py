"""Isolated archived-score diagnostic; no authority provider or real-data CLI."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import datetime
import re
from typing import Protocol

from tools.accel_reference import Frozen
from tools.accel_trace import AttemptManifest, Comparison, Segment, evaluate_dev
from tools.mvp16 import canonical, fingerprint


KIND = "historical-score-admission/v1"
PURPOSE = "dev-archived-score-diagnostic"
PROVENANCE = "reconstructed-from-frozen-descriptors"
ROLES = frozenset(("archive", "derived", "candidate", "trace", "original", "maps",
                   "geometry", "partition", "recipe", "code", "environment"))


def _hash(value: str) -> bool:
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


@dataclass(frozen=True)
class Admission:
    """New custody act, never an assertion of a native historical Run.

    Inventory hashes cover custody-verified bytes/declarations, including any
    unknown environment. They do not authenticate the issuer or grant access.
    """
    kind: str
    issued_at_utc: str
    issuer: str
    purpose: str
    provenance: str
    inventory: tuple[tuple[str, str], ...]
    binding: AttemptManifest

    @property
    def seal(self) -> str:
        if (self.kind != KIND or self.purpose != PURPOSE or self.provenance != PROVENANCE
                or type(self.issuer) is not str or not self.issuer.strip()
                or type(self.issued_at_utc) is not str
                or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", self.issued_at_utc)):
            raise ValueError("Invalid historical admission type, purpose or issuer")
        datetime.strptime(self.issued_at_utc, "%Y-%m-%dT%H:%M:%SZ")
        if (type(self.inventory) is not tuple
                or any(type(p) is not tuple or len(p) != 2 or not _hash(p[1])
                       or type(p[0]) is not str for p in self.inventory)
                or tuple(p[0] for p in self.inventory) != tuple(sorted(ROLES))):
            raise ValueError("Incomplete or noncanonical custody inventory")
        b = self.binding
        if (type(b) is not AttemptManifest or not all(_hash(x) for x in
                                                    (b.original_sha256, b.run, b.ledger))
                or type(b.attempt) is not str or not b.attempt.strip()
                or type(b.ends_ns) is not tuple or not b.ends_ns
                or any(type(t) is not int or t < 0 for t in b.ends_ns)
                or dict(self.inventory)["original"] != b.original_sha256):
            raise ValueError("Invalid historical binding")
        return fingerprint(asdict(self))


@dataclass(frozen=True)
class Scope:
    """All three fields belong to the separate, live evaluation grant."""
    kind: str
    admission_seal: str
    comparison_seal: str

    @property
    def seal(self) -> str:
        if (self.kind != KIND or not _hash(self.admission_seal)
                or not _hash(self.comparison_seal)):
            raise ValueError("Invalid historical grant scope")
        return fingerprint(asdict(self))


class Custodian(Protocol):
    """Trusted external boundary; deliberately no permissive implementation.

    resolve authenticates issuer, inventory, declared date, purpose and binding.
    authorized reads the current authority, not a cached grant copied from disk.
    publication stages privately and commits only on a clean context exit with
    a still-current grant, serialized with revocation. Any exception/withdrawal
    rolls back the stage. Its callable must never publish before context exit.
    Retries must deduplicate identical scope/payload publications.
    """
    def authorized(self, scope: Scope) -> bool: ...

    def resolve(self, scope: Scope) -> Admission | None: ...

    def publication(self, scope: Scope) -> AbstractContextManager[Callable[[bytes], None]]: ...


def evaluate_archived(frozen: Frozen, segments: tuple[Segment, ...], plan: Comparison,
                      scope: Scope, *, custodian: Custodian) -> str:
    """Publish one provenance-wrapped result through a custodian transaction.

    Return its confirmed-publication digest after a successful atomic commit.
    Native reader seals and the original reference declarations stay unchanged.
    """
    if type(scope) is not Scope:
        raise ValueError("Historical scope required")
    scope.seal  # Validate the exterior before consulting any inputs or resolver.

    def guard() -> None:
        if custodian.authorized(scope) is not True:
            raise PermissionError("Current historical admission/Comparison grant required")

    guard()
    # Score rows contain mutable dictionaries/lists. Snapshot once after the
    # first gate so custody callbacks cannot change the evaluated input in place.
    frozen, segments, plan = deepcopy((frozen, segments, plan))
    if (type(frozen) is not Frozen or type(plan) is not Comparison
            or type(segments) is not tuple or not segments
            or any(type(s) is not Segment for s in segments)
            or plan.seal != scope.comparison_seal
            or type(plan.cuts_ns) is not tuple or any(type(t) is not int for t in plan.cuts_ns)
            or any(type(t) is not int for t in
                   (plan.iou_numerator, plan.iou_denominator, plan.max_transition_gap_ns))
            or not 0 < plan.iou_numerator <= plan.iou_denominator
            or plan.max_transition_gap_ns < 0):
        raise ValueError("Invalid predeclared historical plan")
    admission = custodian.resolve(scope)
    guard()
    if type(admission) is not Admission or admission.seal != scope.admission_seal:
        raise ValueError("Wrong authenticated admission")

    def authorized(comparison: str) -> bool:
        guard()  # The exterior type and admission are checked at EVERY guard.
        return comparison == scope.comparison_seal

    # This is an explicitly new projection from the authenticated admission,
    # not a claim that the original attempt emitted a native Run/manifest.
    result = evaluate_dev(frozen, segments, plan, authorized=authorized,
                          resolve=lambda key: admission.binding if key == plan.seal else None)
    guard()
    payload = canonical(dict(
        schema="historical-score-result/v1", scope=asdict(scope), scope_seal=scope.seal,
        admission=asdict(admission), native_run_attested=False, independent_review_verified=False,
        result={**result, "scope": PURPOSE, "report": asdict(result["report"]),
                "negative": asdict(result["negative"])})).encode("utf-8")
    digest = fingerprint(["historical-score-publication/v1", payload.decode("utf-8")])
    guard()
    with custodian.publication(scope) as stage:
        guard()
        stage(payload)
        guard()
    # Successful exit is the linearization point: publication is committed.
    # Revocation serialized afterwards governs retention/future access; raising
    # here would falsely report a rolled-back operation with a durable result.
    return digest
