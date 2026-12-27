"""Prepare a private Bottle proposal batch on a complete native TRAIN agenda.

All buffers and the proposal record need prior authorization. No media,
features or weights are accessed here. Fitting requires a separate grant.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO

from sanvic.object_dataset import FrameReader
from sanvic.object_evaluation import Box
from tools.bottle_pixels import supervise_pixels
from tools.bottle_reference import ReferenceScope, build_reference
from tools.bottle_supervision import TrainingFrame
from tools.corpus_binding import CopyEvidence
from tools.mvp16 import fingerprint
from tools.support_provenance import digest


@dataclass(frozen=True, slots=True)
class ProposalView:
    """Exact reviewed preparation and ordered native xyxy proposals, including repeats."""

    copy: CopyEvidence
    boxes: tuple[tuple[int, int, int, int], ...]

    def __post_init__(self) -> None:
        if (type(self.copy) is not CopyEvidence or type(self.boxes) is not tuple
                or len(self.boxes) > 8400):
            raise ValueError("Invalid proposal view")
        for box in self.boxes:
            if (type(box) is not tuple or len(box) != 4 or any(type(n) is not int for n in box)
                    or not 0 <= box[0] < box[2] <= self.copy.width
                    or not 0 <= box[1] < box[3] <= self.copy.height):
                raise ValueError("Expected integer proposals on the native grid")


@dataclass(frozen=True, slots=True)
class BatchPlan:
    """The recipe identifies the frozen generator, settings and proposal history."""

    reference_scope: str
    reference_sha256: str
    recipe_sha256: str
    views: tuple[ProposalView, ...]

    def __post_init__(self) -> None:
        if (not all(map(digest, (self.reference_scope, self.reference_sha256, self.recipe_sha256)))
                or type(self.views) is not tuple or not 1 <= len(self.views) <= 1000
                or any(type(v) is not ProposalView for v in self.views)
                or sum(len(v.boxes) for v in self.views) > 65_536
                or len({v.copy.session_id for v in self.views}) != len(self.views)):
            raise ValueError("Invalid TRAIN proposal plan")

    def commitment(self) -> str:
        return fingerprint([
            "bottle-batch-train-v1", self.reference_scope, self.reference_sha256,
            self.recipe_sha256, [fingerprint(asdict(v)) for v in self.views],
        ])


@dataclass(frozen=True, slots=True)
class ViewSupport:
    positives: tuple[int, ...]  # one multiplicity per reference, including zeros
    negatives: int
    ambiguous: int
    ties: tuple[int, ...]  # zero-based proposal indices at exact pixel IoU 1/2


@dataclass(frozen=True, slots=True)
class ProposalBatch:
    """All tuples follow manifest order. A batch can lack either or both signs."""

    plan_sha256: str
    frames: tuple[TrainingFrame, ...]
    sizes: tuple[tuple[int, int], ...]  # height, width
    support: tuple[ViewSupport, ...]


def _assemble(
    scope: ReferenceScope, plan: BatchPlan, pin: str, reference: bytes,
    check: Callable[[], None],
) -> ProposalBatch:
    if sha256(reference).hexdigest() != plan.reference_sha256:
        raise ValueError("Wrong frozen TRAIN reference")
    if any(d.status == "gap" for d in scope.decisions):
        raise ValueError("Incomplete TRAIN agenda")
    groups = {o.key: o.group for o in scope.origins if o.selected}
    families: dict[str, int] = {}
    frames = []
    sizes = []
    rows = FrameReader(BytesIO(reference), "reference")
    for i, (decision, view, row) in enumerate(zip(scope.decisions, plan.views, rows, strict=True)):
        check()
        copy = view.copy
        if copy != decision.copy or row.key != (copy.session_id, 0):
            raise ValueError("Proposal order or preparation differs from the reference")
        family = families.setdefault(groups[copy.session_id], len(families))
        w, h = copy.width, copy.height
        proposals = tuple(Box(l / w, t / h, r / w, b / h) for l, t, r, b in view.boxes)
        sizes.append((h, w))
        frames.append(TrainingFrame(
            i, family, "train", "exhaustive" if decision.status == "positive" else "absent",
            row.reference, (), proposals,
        ))
    check()
    result = supervise_pixels(tuple(frames), tuple(sizes))
    check()
    if result.targets is None:
        raise ValueError("Pixel supervision conflict in the TRAIN batch")
    support = []
    for frame, targets, ties in zip(frames, result.targets, result.ties, strict=True):
        counts = [0] * len(frame.bottles)
        negatives = ambiguous = 0
        for target in targets:
            if target.kind == "positive" and target.index is not None:
                counts[target.index] += 1
            elif target.kind == "negative":
                negatives += 1
            elif target.kind == "ambiguous":
                ambiguous += 1
            else:
                raise ValueError("Unexpected target on a complete view")
        support.append(ViewSupport(tuple(counts), negatives, ambiguous, ties))
    return ProposalBatch(pin, tuple(frames), tuple(sizes), tuple(support))


def prepare_batch(
    manifest: bytes, media_index: bytes, provenance: bytes, schedule: bytes, *,
    plan: BatchPlan, recipient: str, resolve: Callable[[], ReferenceScope],
    current: Callable[[str], bool], clock: Callable[[], int],
) -> ProposalBatch:
    """Require independent, current host records for reference and batch preparation."""
    scope = resolve()
    if (type(scope) is not ReferenceScope or type(plan) is not BatchPlan
            or type(recipient) is not str or scope.recipient != recipient
            or scope.commitment() != plan.reference_scope):
        raise PermissionError("Expected the bound TRAIN reference and recipient")
    pin = plan.commitment()
    last = scope.valid_from

    def active(key: str) -> bool:
        return key == plan.reference_scope and current(key) is True and current(pin) is True

    def sample() -> int:
        nonlocal last
        now = clock()
        if type(now) is not int or not last <= now < scope.valid_until:
            raise PermissionError("Invalid TRAIN batch time")
        last = now
        return now

    def check() -> None:
        if not active(plan.reference_scope):
            raise PermissionError("Inactive TRAIN batch or reference")
        sample()

    reference = build_reference(
        manifest, media_index, provenance, schedule, recipient=recipient, resolve=lambda: scope,
        current=active, clock=sample,
    )
    check()
    result = _assemble(scope, plan, pin, reference, check)
    check()
    return result
