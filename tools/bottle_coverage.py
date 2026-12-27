"""Private TRAIN collection diagnostics on a bound, possibly incomplete reference."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
from math import gcd

from sanvic.object_dataset import _JSONLReader
from tools.bottle_reference import BottleDecision, ReferenceScope, build_reference
from tools.group_budget import GroupBudget, group_budget
from tools.mvp16 import fingerprint
from tools.support_provenance import digest


@dataclass(frozen=True, slots=True)
class Need:
    """One sign and all its labels on one still, with an optional relative height cap."""

    sign: str
    quota: int
    labels: tuple[str, ...] = ()
    max_height: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        if (type(self.sign) is not str or self.sign not in ("positive", "negative", "negative_only")
                or type(self.quota) is not int or not 1 <= self.quota <= 10_000
                or type(self.labels) is not tuple or len(self.labels) > 32
                or any(type(label) is not str or not 1 <= len(label) <= 64
                       or not label.isprintable() or label != label.strip() for label in self.labels)
                or self.labels != tuple(sorted(set(self.labels)))):
            raise ValueError("Invalid Bottle coverage requirement")
        limit = self.max_height
        if limit is not None and (
            self.sign != "positive" or type(limit) is not tuple or len(limit) != 2
            or any(type(x) is not int for x in limit) or not 1 <= limit[0] <= limit[1] <= 10**6
            or gcd(*limit) != 1
        ):
            raise ValueError("Expected a reduced relative height for positive examples")


@dataclass(frozen=True, slots=True)
class CoveragePlan:
    """Bind the full reference scope, ordered questions and withdrawal scenario."""

    reference_scope: str
    needs: tuple[Need, ...]
    withdrawals: int = 0

    def __post_init__(self) -> None:
        if (not digest(self.reference_scope) or type(self.needs) is not tuple
                or not 1 <= len(self.needs) <= 16 or any(type(n) is not Need for n in self.needs)
                or len({(n.sign, n.labels, n.max_height) for n in self.needs}) != len(self.needs)
                or type(self.withdrawals) is not int or not 0 <= self.withdrawals <= 1000):
            raise ValueError("Invalid or repeated TRAIN coverage question")

    def commitment(self) -> str:
        return fingerprint(["bottle-coverage-train-v1", asdict(self)])


@dataclass(frozen=True, slots=True)
class Support:
    matching_labels: int
    gaps_with_labels: int
    usable_stills: int
    usable_groups: int


@dataclass(frozen=True, slots=True)
class Coverage:
    """Aggregates in plan order. Never return the family masks or a chosen assignment."""

    plan_sha256: str
    reference_sha256: str
    stills: int
    gaps: int
    groups: int
    incomplete_groups: int
    mixed_groups: int  # complete groups with both signs
    competing_groups: int  # at least two options, one slot at most
    support: tuple[Support, ...]
    budget: GroupBudget


def _qualifies(row: BottleDecision, need: Need, mixed: bool) -> bool:
    if need.sign == "negative_only":
        return row.status == "negative" and not mixed
    if row.status != need.sign:
        return False
    if need.max_height is None:
        return True
    numerator, denominator = need.max_height
    return any((b - t) * denominator <= row.copy.height * numerator for _, t, _, b in row.boxes)


def _summarize(
    scope: ReferenceScope, plan: CoveragePlan, schedule: bytes, reference: bytes,
    check: Callable[[], None],
) -> Coverage:
    # build_reference has validated the full native ledger and isolated every
    # selected family, including links through relatives outside the selection.
    groups = {o.key: o.group for o in scope.origins if o.selected}
    signs: dict[str, set[str]] = {}
    for row in scope.decisions:
        signs.setdefault(groups[row.copy.session_id], set()).add(row.status)
    mixed = {g for g, statuses in signs.items() if statuses == {"positive", "negative"}}
    incomplete = {g for g, statuses in signs.items() if "gap" in statuses}
    masks = {g: 0 for g in signs}
    reader = _JSONLReader(BytesIO(schedule))
    labeled = [0] * len(plan.needs)
    missing = [0] * len(plan.needs)
    usable = [0] * len(plan.needs)
    for row in scope.decisions:
        check()
        group = groups[row.copy.session_id]
        labels = set(reader._read_json()["conditions"])
        for i, need in enumerate(plan.needs):
            if not labels.issuperset(need.labels):
                continue
            labeled[i] += 1
            missing[i] += row.status == "gap"
            if group not in incomplete and _qualifies(row, need, group in mixed):
                usable[i] += 1
                masks[group] |= 1 << i
    support = tuple(
        Support(labeled[i], missing[i], usable[i], sum(bool(m & (1 << i)) for m in masks.values()))
        for i in range(len(plan.needs))
    )
    check()
    budget = group_budget(tuple(n.quota for n in plan.needs), tuple(masks.values()),
                          withdrawals=plan.withdrawals)
    return Coverage(
        plan.commitment(), sha256(reference).hexdigest(), len(scope.decisions),
        sum(d.status == "gap" for d in scope.decisions), len(signs), len(incomplete), len(mixed),
        sum(m.bit_count() > 1 for m in masks.values()), support, budget,
    )


def audit_coverage(
    manifest: bytes, media_index: bytes, provenance: bytes, schedule: bytes, *,
    plan: CoveragePlan, recipient: str, resolve: Callable[[], ReferenceScope],
    current: Callable[[str], bool], clock: Callable[[], int],
) -> Coverage:
    """Ask the host about both permissions through the last aggregate check.

    The host must already have authorized access to all four buffers. It must
    check both commitments independently and enforce any shorter validity of
    the coverage operation. This function never reads media or predictions.
    """
    scope = resolve()
    if (type(scope) is not ReferenceScope or type(plan) is not CoveragePlan
            or type(recipient) is not str or scope.recipient != recipient
            or scope.commitment() != plan.reference_scope):
        raise PermissionError("Expected the bound TRAIN coverage scope and recipient")
    key = plan.commitment()
    last = scope.valid_from

    def active(pin: str) -> bool:
        return pin == plan.reference_scope and current(pin) is True and current(key) is True

    def sample() -> int:
        nonlocal last
        now = clock()
        if type(now) is not int or not last <= now < scope.valid_until:
            raise PermissionError("Invalid TRAIN coverage time")
        last = now
        return now

    def check() -> None:
        if not active(plan.reference_scope):
            raise PermissionError("Current TRAIN coverage permissions required")
        sample()

    reference = build_reference(
        manifest, media_index, provenance, schedule, recipient=recipient, resolve=lambda: scope,
        current=active, clock=sample,
    )
    check()
    result = _summarize(scope, plan, schedule, reference, check)
    check()
    return result
