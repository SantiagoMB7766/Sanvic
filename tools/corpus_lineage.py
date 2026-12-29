"""Check a v1 selection against a private index, including unselected relatives.

No media access. Keep the returned families in custody. A clean structural check
is neither a permission nor proof of independence or of an unseen reserve.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
import re
from typing import BinaryIO

from sanvic.corpus_audit import MAX_SESSIONS, CorpusManifest, _audit_corpus
from sanvic.corpus_group_support import GroupSupport
from sanvic.object_dataset import validate_session


_HALF_DELTAS = (0, *(1 << bit for bit in range(32)))
_DENSE_BUCKET = 128


class _DHashIndex:
    """Exact radius-three search; allocate the wider index only on collision."""

    def __init__(self) -> None:
        self.words: dict[tuple[int, int], list[int]] = defaultdict(list)
        self.halves: dict[tuple[int, int], list[int]] | None = None

    def _add_halves(self, value: int) -> None:
        assert self.halves is not None
        for shift in (0, 32):
            self.halves[shift, (value >> shift) & 0xffffffff].append(value)

    def candidates(self, value: int, previous: dict[int, str]) -> set[int]:
        candidates: set[int] = set()
        dense = False
        for shift in (0, 16, 32, 48):
            bucket = self.words[shift, (value >> shift) & 0xffff]
            if len(bucket) > _DENSE_BUCKET:
                dense = True
            else:
                candidates.update(bucket)
            bucket.append(value)
        if dense:
            if self.halves is None:
                self.halves = defaultdict(list)
                for prior in previous:
                    self._add_halves(prior)
            # With <=3 changed bits, at least one 32-bit half differs by <=1.
            # Query exact and single-bit variants; the caller checks all 64 bits.
            for shift in (0, 32):
                half = (value >> shift) & 0xffffffff
                for delta in _HALF_DELTAS:
                    candidates.update(self.halves.get((shift, half ^ delta), ()))
        if self.halves is not None:
            self._add_halves(value)
        return candidates


@dataclass(frozen=True, slots=True)
class Origin:
    key: str
    group: str
    sha256: str
    exposed: bool | None
    selected: bool = False
    related_sha256: tuple[str, ...] = ()
    scene: str | None = None
    possible_groups: tuple[str, ...] = ()
    dhash: str | None = None

    def __post_init__(self) -> None:
        if (type(self.selected) is not bool or type(self.exposed) not in (bool, type(None))
                or type(self.related_sha256) is not tuple or type(self.possible_groups) is not tuple
                or len(self.related_sha256) > 64 or len(self.possible_groups) > 64):
            raise ValueError("Invalid origin metadata")
        for key in (self.key, self.group, *self.possible_groups):
            validate_session(key)
        if self.scene is not None:
            validate_session(self.scene)
        for digest in (self.sha256, *self.related_sha256):
            if type(digest) is not str or not re.fullmatch("[a-f0-9]{64}", digest):
                raise ValueError("Invalid origin digest")
        if self.dhash is not None and (
            type(self.dhash) is not str or not re.fullmatch("[a-f0-9]{16}", self.dhash)
        ):
            raise ValueError("Invalid 64-bit dHash")


@dataclass(frozen=True, slots=True)
class Family:
    members: tuple[str, ...]
    partitions: tuple[str, ...]
    exposed: bool | None
    holds: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Lineage:
    manifest_sha256: str
    families: tuple[Family, ...]

    def require_isolated(self) -> None:
        if any(f.partitions and f.holds for f in self.families):
            raise ValueError("Selection has unresolved material links or exposure")


def audit_lineage(manifest: BinaryIO, origins: tuple[Origin, ...]) -> Lineage:
    """Bind the entire selection, then join through historical records too.

    `exposed=False` requires external evidence for that record. `None` means
    unknown. Possible links hold a family for review, never prove identity.
    """
    if not 1 <= len(origins) <= MAX_SESSIONS:
        raise ValueError("Invalid lineage size")
    index = {row.key: row for row in origins}
    if len(index) != len(origins):
        raise ValueError("Duplicate origin key")
    reader = CorpusManifest(manifest)
    selected = {s.session_id: s for s in reader.sessions()}
    if selected.keys() != {r.key for r in origins if r.selected}:
        raise ValueError("Incomplete or unexpected selection")
    for key, session in selected.items():
        if (session.group_id, session.video_sha256) != (index[key].group, index[key].sha256):
            raise ValueError("Manifest and origin disagree")

    parents = {key: key for key in index}
    owners: dict[tuple[str, str], str] = {}
    signals: dict[str, set[str]] = defaultdict(set)

    def root(key: str) -> str:
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    def join(key: str, kind: str, value: str) -> None:
        other = owners.setdefault((kind, value), key)
        parents[root(key)] = root(other)

    # At most three changed bits leave at least one of four words intact.
    perceptual = _DHashIndex()
    representatives: dict[int, str] = {}
    for row in origins:
        join(row.key, "group", row.group)
        for sha in (row.sha256, *row.related_sha256):
            join(row.key, "bytes", sha)
        if row.scene is not None:
            join(row.key, "scene", row.scene)
        for group in row.possible_groups:
            join(row.key, "group", group)
            signals[row.key].add("possible_group")
        if row.dhash is not None:
            value = int(row.dhash, 16)
            if value in representatives:
                parents[root(row.key)] = root(representatives[value])
                signals[row.key].add("perceptual_match")
                continue
            for prior in perceptual.candidates(value, representatives):
                if (prior ^ value).bit_count() <= 3:
                    parents[root(row.key)] = root(representatives[prior])
                    signals[row.key].add("perceptual_match")
            representatives[value] = row.key

    components: dict[str, list[str]] = defaultdict(list)
    for key in sorted(index):
        components[root(key)].append(key)
    families = []
    for keys in components.values():
        sessions = [selected[k] for k in keys if k in selected]
        parts = {s.partition for s in sessions}
        flags = {reason for k in keys for reason in signals[k]}
        exposure = {index[k].exposed for k in keys}
        exposed = True if True in exposure else None if None in exposure else False
        if len(parts) > 1:
            flags.add("partition_overlap")
        if len({s.group_id for s in sessions}) > 1:
            flags.add("split_group")
        if len({s.video_sha256 for s in sessions}) != len(sessions):
            flags.add("duplicate_media")
        if "test" in parts and exposed is not False:
            flags.add("exposed" if exposed else "unknown_exposure")
        families.append(Family(tuple(keys), tuple(sorted(parts)), exposed, tuple(sorted(flags))))
    assert reader.sha256 is not None  # CorpusManifest consumed the strict footer.
    return Lineage(reader.sha256, tuple(families))


def audit_development(
    manifest: bytes, annotations: BinaryIO, origins: tuple[Origin, ...], *,
    annotation_sha256: str, targets: tuple[int, ...],
    authorize: Callable[[Origin, str, str], bool],
    withheld: frozenset[str] = frozenset(), prospective: bool = False,
) -> dict:
    """Check an immutable DEV manifest and externally sealed references in custody.

    The trusted resolver must check current authority for this copy, purpose
    and pair of seals. Never supply it from the candidate inventory itself.
    Prospective mode restricts the selection to validation families declared
    unexposed throughout the supplied lineage. It is not proof of completeness
    of the history, independence, or rights.
    """
    if type(prospective) is not bool:
        raise ValueError("Explicit prospective DEV mode required")
    if type(annotation_sha256) is not str or not re.fullmatch("[a-f0-9]{64}", annotation_sha256):
        raise ValueError("Invalid reference seal")
    support = GroupSupport(targets)
    lineage = audit_lineage(BytesIO(manifest), origins)
    lineage.require_isolated()
    if any("test" in family.partitions for family in lineage.families):
        raise ValueError("Development only")

    if type(withheld) is not frozenset or not withheld.issubset({row.key for row in origins}):
        raise ValueError("Unbound exclusion")
    if any(f.partitions and not withheld.isdisjoint(f.members) for f in lineage.families):
        raise PermissionError("Selected family includes a withheld origin")

    selected_families = tuple(f for f in lineage.families if f.partitions) if prospective else ()
    if prospective:
        if not selected_families or any(f.partitions != ("validation",) for f in selected_families):
            raise ValueError("Prospective DEV requires a nonempty validation-only selection")
        if any(f.exposed is not False for f in selected_families):
            raise PermissionError("Prospective DEV requires declared unexposed families")

    def require_access() -> None:
        for row in origins:
            if row.selected and authorize(row, lineage.manifest_sha256, annotation_sha256) is not True:
                raise PermissionError("Effective permission required for every selected copy")

    require_access()
    audit = _audit_corpus(BytesIO(manifest), annotations, on_session=support.observe)
    if (audit["manifest_sha256"] != lineage.manifest_sha256
            or audit["annotation_sha256"] != annotation_sha256):
        raise ValueError("Corpus seals disagree")
    if any(part["missing_annotation_frames"] for part in audit["partitions"].values()):
        raise ValueError("Incomplete references")
    groups, coverage = support.development_summary()
    require_access()
    report = {"audit": audit, "targets": support.targets, "groups": groups, "coverage": coverage}
    if prospective:
        report["prospective_lineage"] = {
            "declared_unexposed_families": len(selected_families),
            "group_independence_verified": False,
        }
    return report
