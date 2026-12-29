"""Private DEV reference audit. Authority comes from custody, never the corpus."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from io import BufferedIOBase
from itertools import chain
import re
from typing import BinaryIO

from sanvic.corpus_audit import MAX_SESSIONS
from sanvic.object_dataset import MAX_LINE_BYTES
from tools.corpus_lineage import Origin, audit_development


@dataclass(frozen=True, slots=True)
class DevAuthority:
    """Authenticated snapshot. UTC seconds, exclusive expiry, no implicit grants."""

    record_sha256: str
    recipient: str
    purpose: str
    valid_from: int
    valid_until: int
    manifest_sha256: str
    annotation_sha256: str
    targets: tuple[int, ...]
    origins: tuple[Origin, ...]
    permitted_copies: frozenset[str]
    withheld_copies: frozenset[str]

    def __post_init__(self) -> None:
        if (type(self.valid_from) is not int or type(self.valid_until) is not int
                or not 0 <= self.valid_from < self.valid_until
                or type(self.recipient) is not str or not self.recipient.strip()
                or type(self.purpose) is not str or self.purpose != "dev_reference_audit"
                or type(self.origins) is not tuple or not 1 <= len(self.origins) <= MAX_SESSIONS
                or any(type(row) is not Origin for row in self.origins)):
            raise ValueError("Invalid DEV authority")
        for copies in (self.permitted_copies, self.withheld_copies):
            if type(copies) is not frozenset or len(copies) > MAX_SESSIONS * 65:
                raise ValueError("Invalid copy set")
        seals = (self.record_sha256, self.manifest_sha256, self.annotation_sha256)
        for digest in chain(seals, self.permitted_copies, self.withheld_copies):
            if type(digest) is not str or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError("Invalid authority seal")


class _GuardedReferences(BufferedIOBase):
    """Expose only the two bounded reads used by the strict JSONL reader."""

    def __init__(self, source: BinaryIO, check: Callable[[], None]) -> None:
        self.source = source
        self.check = check

    def readline(self, size: int = -1, /) -> bytes:
        if not 0 < size <= MAX_LINE_BYTES + 1:
            raise ValueError("Invalid line bound")
        self.check()
        data = self.source.readline(size)
        self.check()
        return data

    def read(self, size: int = -1, /) -> bytes:
        if size != 1:
            raise ValueError("Expected trailing byte check")
        self.check()
        data = self.source.read(size)
        self.check()
        return data


def audit_authorized_dev(
    manifest: bytes, annotations: BinaryIO, *,
    recipient: str, resolve: Callable[[], DevAuthority],
    current: Callable[[str], bool], clock: Callable[[], int], prospective: bool = False,
) -> dict:
    """Resolve the approved index once; revalidate per read. Prospective only narrows DEV."""
    grant = resolve()
    if (type(grant) is not DevAuthority or type(recipient) is not str
            or recipient != grant.recipient or type(manifest) is not bytes
            or sha256(manifest).hexdigest() != grant.manifest_sha256):
        raise PermissionError("Unbound DEV request")

    last = grant.valid_from

    def check() -> None:
        nonlocal last
        if current(grant.record_sha256) is not True:
            raise PermissionError("Inactive DEV authority")
        now = clock()
        if type(now) is not int or not last <= now < grant.valid_until:
            raise PermissionError("Invalid DEV authority time")
        last = now

    check()
    if grant.permitted_copies != frozenset(r.sha256 for r in grant.origins if r.selected):
        raise PermissionError("Copy grants must match the exact selection")
    withheld = set()
    seen = set()
    for row in grant.origins:
        for digest in (row.sha256, *row.related_sha256):
            if digest in grant.withheld_copies:
                withheld.add(row.key)
                seen.add(digest)
    if seen != grant.withheld_copies:
        raise PermissionError("Unresolved withheld copy")

    def permit(row: Origin, inventory: str, reference: str) -> bool:
        return (inventory == grant.manifest_sha256 and reference == grant.annotation_sha256
                and row.sha256 in grant.permitted_copies)

    report = audit_development(
        manifest, _GuardedReferences(annotations, check), grant.origins,
        annotation_sha256=grant.annotation_sha256, targets=grant.targets,
        authorize=permit, withheld=frozenset(withheld), prospective=prospective,
    )
    check()
    return report
