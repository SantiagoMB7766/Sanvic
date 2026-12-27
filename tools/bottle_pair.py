"""Metadata-only preparation check for two TRAIN Bottle production requests."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from unicodedata import normalize

from tools.bottle_scope import InferenceScope, _check_selection, _request_key
from tools.mvp16 import fingerprint


@dataclass(frozen=True, slots=True)
class PairReview:
    """Host record for inspecting metadata, distinct from either execution."""

    baseline: InferenceScope
    candidate: InferenceScope
    reserve_seconds: int  # minimum remaining common time, including both arms

    def __post_init__(self) -> None:
        if (type(self.baseline) is not InferenceScope or type(self.candidate) is not InferenceScope
                or self.baseline.request.role != "baseline"
                or self.candidate.request.role != "candidate"
                or type(self.reserve_seconds) is not int or not 1 <= self.reserve_seconds < 2**63):
            raise ValueError("Expected two ordered Bottle scopes and a positive time budget")

    def _keys(self) -> tuple[str, str, str]:
        left, right = self.baseline.commitment(), self.candidate.commitment()
        pin = fingerprint(["bottle-pair-metadata-train-v1", left, right, self.reserve_seconds])
        return pin, left, right

    def commitment(self) -> str:
        return self._keys()[0]


@dataclass(frozen=True, slots=True)
class PairSummary:
    """A private observation. Do not use it as an inference or evaluation grant."""

    review_sha256: str
    plan_sha256: str
    images_per_arm: int
    checked_at: int
    common_until: int


def _parts(path: Path) -> tuple[str, ...]:
    # Be conservative about spelling aliases even on a case-sensitive host.
    # Resolving links, mounts and other aliases is a separate host prerequisite.
    return tuple(normalize("NFC", part.casefold()) for part in path.parts)


def _check_paths(review: PairReview) -> None:
    a, b = review.baseline.request, review.candidate.request
    shared = replace(a, role=b.role, weights=b.weights, destination=b.destination)
    if _request_key(shared) != _request_key(b):
        raise ValueError("Expected the same plan, files and media root")
    files = (
        a.plan, a.corpus.manifest, a.corpus.provenance, a.corpus.media_index, a.schedule,
        a.corpus.annotations, a.weights, b.weights,
    )
    paths = list(map(_parts, files))
    images = _parts(a.media_root / "images")
    if (any(p[:len(images)] == images or images[:len(p)] == p for p in paths)
            or len(set(paths)) != len(paths)
            or any(p[:len(q)] == q for p in paths for q in paths if len(q) < len(p))):
        raise ValueError("Overlapping input names")
    left, right = _parts(a.destination), _parts(b.destination)
    root = _parts(a.media_root)
    for dest, other in ((left, right), (right, left)):
        if (dest[:len(root)] == root or root[:len(dest)] == dest
                or other[:len(dest)] == dest
                or any(p[:len(dest)] == dest or dest[:len(p)] == p for p in paths)):
            raise ValueError("Expected separate destinations outside the inputs")


def check_pair(
    *, recipient: str, resolve: Callable[[], PairReview],
    current: Callable[[str], bool], clock: Callable[[], int],
) -> PairSummary:
    """Check one frozen TRAIN agenda before committing resources to either arm.

    The host must authorize the *review* and confirm both underlying records
    without spending a production attempt. Only the five shared metadata files
    are read. The producer still has to recheck each actual request separately.
    """
    review = resolve()
    if type(review) is not PairReview:
        raise PermissionError("Expected an external metadata review")
    a, b = review.baseline, review.candidate
    if (type(recipient) is not str or a.recipient != recipient or b.recipient != recipient
            or a.request.corpus.partition != "train" or b.request.corpus.partition != "train"):
        raise PermissionError("Expected the same TRAIN operator")
    start = max(a.valid_from, b.valid_from)
    end = min(a.valid_until, b.valid_until)
    latest = end - review.reserve_seconds
    if latest < start:
        raise PermissionError("Insufficient common window")
    keys = review._keys()
    last = start

    def check() -> None:
        nonlocal last
        if not all(current(key) is True for key in keys):
            raise PermissionError("Inactive pair review or underlying record")
        now = clock()
        if type(now) is not int or not last <= now <= latest:
            raise PermissionError("Invalid clock or insufficient time for both arms")
        last = now

    check()
    _check_paths(review)
    if (a.origins != b.origins or a.withheld_sha256 != b.withheld_sha256
            or len(a.copies) != len(b.copies)):
        raise ValueError("Different histories, holds or selection sizes")
    if (len({c.original_sha256 for c in a.copies}) != len(a.copies)
            or len({(c.width, c.height, c.pixels_sha256) for c in a.copies}) != len(a.copies)):
        raise ValueError("Repeated source or native pixels in the TRAIN agenda")
    for left, right in zip(a.copies, b.copies, strict=True):
        # Permissions apply to a specific use. The preparation, including
        # version, geometry and exposure, must agree across both uses.
        if replace(left, permission_sha256=right.permission_sha256) != right:
            raise ValueError("Different prepared copies")
    # The complete inputs to the selection check are now equal. Read the
    # shared agenda once, with all three host decisions checked throughout.
    _check_selection(a, check)
    check()
    return PairSummary(keys[0], a.request.plan_sha256, len(a.copies), last, end)
