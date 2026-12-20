"""Check a v1 selection against a private index, including unselected relatives.

No media access. Keep the returned families in custody. A clean structural check
is neither a permission nor proof of independence or of an unseen reserve.
"""

from collections import defaultdict
from dataclasses import dataclass
import re
from typing import BinaryIO

from sanvic.corpus_audit import MAX_SESSIONS, CorpusManifest
from sanvic.object_dataset import validate_session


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

    hashes: list[tuple[str, int]] = []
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
            for other, prior in hashes:
                if (prior ^ value).bit_count() <= 3:
                    parents[root(row.key)] = root(other)
                    signals[row.key].add("perceptual_match")
            hashes.append((row.key, value))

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
