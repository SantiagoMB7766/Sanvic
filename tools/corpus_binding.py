"""Offline pre-freeze check of authorized DEV stills against independent row seals."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BufferedIOBase, BytesIO
from pathlib import Path
from typing import BinaryIO

from sanvic.corpus_audit import CorpusSession
from sanvic.corpus_media import _MediaIndex, verify_media
from sanvic.images import bgr_frame_size
from sanvic.object_dataset import validate_session
from sanvic.predict_image_corpus import (
    _MAX_FILE_BYTES, _MAX_PIXELS, _MAX_TOTAL_BYTES, _check_png_header,
)
from sanvic.prepare_image_corpus import _payload, image_sessions
from tools.corpus_authority import DevAuthority, _GuardedReferences, audit_authorized_dev
from tools.corpus_lineage import Origin
from tools.mvp16 import fingerprint
from tools.recognition_lab import _decode_image
from tools.support_provenance import digest


@dataclass(frozen=True, slots=True)
class CopyEvidence:
    """Private projection of the candidate records. None of these fields grants access."""

    session_id: str
    version: str
    original_sha256: str
    width: int
    height: int
    pixels_sha256: str
    geometry_sha256: str
    permission_sha256: str
    recipe_sha256: str
    exposure_sha256: str

    def __post_init__(self) -> None:
        validate_session(self.session_id)
        validate_session(self.version)
        if (any(type(n) is not int or n <= 0 for n in (self.width, self.height))
                or self.width * self.height > _MAX_PIXELS):
            raise ValueError("Invalid copy dimensions")
        if not all(map(digest, (
            self.original_sha256, self.pixels_sha256, self.geometry_sha256,
            self.permission_sha256, self.recipe_sha256, self.exposure_sha256,
        ))):
            raise ValueError("Missing or invalid copy evidence")


@dataclass(frozen=True, slots=True)
class BindingCommitment:
    """Resolved in custody, outside the candidate, including the complete history."""

    authority: DevAuthority
    media_index_sha256: str
    rows: tuple[str, ...]  # ordered by v1 session_id, one seal per still

    def __post_init__(self) -> None:
        if (type(self.authority) is not DevAuthority or not digest(self.media_index_sha256)
                or type(self.rows) is not tuple or not self.rows
                or len(self.rows) != sum(o.selected for o in self.authority.origins)
                or not all(map(digest, self.rows))):
            raise ValueError("Invalid independent corpus commitment")


def row_commitment(
    session: CorpusSession, origin: Origin, evidence: CopyEvidence, reference_sha256: str,
) -> str:
    """Hash a reviewed v1 row, including the exact reference line with its terminator."""
    if (type(evidence) is not CopyEvidence or session.session_id != evidence.session_id
            or not digest(reference_sha256)):
        raise ValueError("Misaligned copy evidence or reference")
    if evidence.original_sha256 not in (origin.sha256, *origin.related_sha256):
        raise ValueError("Original missing from copy lineage")
    return fingerprint([
        "corpus-binding-v1", asdict(session), asdict(origin), asdict(evidence), reference_sha256,
    ])


class _ReferenceLines(BufferedIOBase):
    """Observe the guarded reader's exact bytes, without seeking or parsing again."""

    def __init__(self, source: BinaryIO) -> None:
        self.source = source
        self.digests: list[str] = []

    def readline(self, size: int = -1, /) -> bytes:
        raw = self.source.readline(size)
        self.digests.append(sha256(raw).hexdigest())
        return raw

    def read(self, size: int = -1, /) -> bytes:
        return self.source.read(size)


def _check_pixels(
    root: Path, index: bytes, sessions: list[CorpusSession],
    evidence: tuple[CopyEvidence, ...], check: Callable[[], None],
) -> None:
    # verify_media already checked the complete, immutable index. Re-hash exactly
    # what the decoder will consume: a verified path alone cannot pin a later read.
    entries = _MediaIndex(BytesIO(index)).entries()
    remaining = _MAX_TOTAL_BYTES
    seen = set()
    for session, (_, relative), row in zip(sessions, entries, evidence, strict=True):
        check()
        payload = _payload(root, relative, session.video_sha256, min(remaining, _MAX_FILE_BYTES))
        remaining -= len(payload)
        check()
        if payload.startswith(b"\x89PNG"):
            _check_png_header(payload, (row.width, row.height))
        frame = _decode_image(payload)
        height, width = bgr_frame_size(frame)
        if (width, height) != (row.width, row.height):
            raise ValueError("Decoded copy dimensions disagree")
        pixels = sha256(memoryview(frame)).hexdigest()
        if pixels != row.pixels_sha256:
            raise ValueError("Decoded pixels disagree")
        if (width, height, pixels) in seen:
            raise ValueError("Duplicate decoded image")
        seen.add((width, height, pixels))
        del frame, payload


def audit_binding(
    manifest: bytes, annotations: BinaryIO, media_index: bytes, media_root: Path,
    evidence: tuple[CopyEvidence, ...], *, recipient: str,
    resolve: Callable[[], BindingCommitment], current: Callable[[str], bool],
    clock: Callable[[], int], media_authorized: Callable[[BindingCommitment, str, Path], bool],
    prospective: bool = False,
) -> dict:
    """Check one externally pinned DEV image selection. Return private aggregates only.

    The trusted host authenticates the commitment and separately checks permission
    to hash and decode every copy at the supplied root. No original is requested.
    Prospective mode adds the lineage gate before references or media are read;
    it does not grant access or prove independence.
    """
    committed = resolve()
    if (type(committed) is not BindingCommitment or type(manifest) is not bytes
            or type(media_index) is not bytes
            or sha256(media_index).hexdigest() != committed.media_index_sha256):
        raise ValueError("Unbound corpus inputs")
    sessions, manifest_sha = image_sessions(BytesIO(manifest))
    if type(evidence) is not tuple or len(evidence) != len(sessions):
        raise ValueError("Expected one evidence record per session")

    grant = committed.authority
    last = grant.valid_from

    def sample() -> int:
        nonlocal last
        last = clock()
        return last

    lines = _ReferenceLines(annotations)
    report = audit_authorized_dev(
        manifest, lines, recipient=recipient, resolve=lambda: grant, current=current, clock=sample,
        prospective=prospective,
    )
    # After both strict footers and complete coverage, the single frame of each
    # session is exactly the corresponding line between the header and footer.
    origins = {o.key: o for o in grant.origins if o.selected}
    for session, row, reference, expected in zip(
        sessions, evidence, lines.digests[1:-1], committed.rows, strict=True,
    ):
        if row_commitment(session, origins[session.session_id], row, reference) != expected:
            raise ValueError("Independent row commitment mismatch")

    def check() -> None:
        if (media_authorized(committed, recipient, media_root) is not True
                or current(grant.record_sha256) is not True):
            raise PermissionError("Active media and reference permissions required")
        previous = last
        now = sample()
        if type(now) is not int or not previous <= now < grant.valid_until:
            raise PermissionError("Invalid authority time during media verification")

    check()
    root = media_root.resolve(strict=True)
    # The media reader requests the next index line before opening each file.
    # Keep the same bounded-read guard across that pass as for references.
    media = verify_media(
        BytesIO(manifest), _GuardedReferences(BytesIO(media_index), check), root,
        max_file_bytes=_MAX_FILE_BYTES, max_total_bytes=_MAX_TOTAL_BYTES,
    )
    if (media["manifest_sha256"] != manifest_sha
            or media["media_index_sha256"] != committed.media_index_sha256):
        raise ValueError("Media inventory mismatch")
    _check_pixels(root, media_index, sessions, evidence, check)
    check()
    return {
        **report, "media": media, "rows_bound": len(sessions),
        "scope": "dev_image_binding_v1", "rights_verified": False,
        "human_review_verified": False, "group_independence_verified": False,
    }
