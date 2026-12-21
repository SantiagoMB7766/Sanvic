"""Reconcile an engineering card with an already admitted local DEV delivery.

No file or model access. The caller verifies the journal/anchor and supplies
the release inventory and the witness independently of the payload.
"""
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import re

from sanvic import coreml_detector, detection, nanodet
from tools.mvp16 import canonical, fingerprint
from tools.support_provenance import digest
from tools.visual_crossing_execute import ArchiveProfile
from tools.visual_delivery import _MAX_BYTES, Witness, frame_plan_digest, verify


@dataclass(frozen=True, slots=True)
class DevLink:
    """Private, one per committed file. Never pass a staging or inference receipt."""

    upstream: str
    license_sha256: str
    model_sha256: str
    adapter_sha256: str
    revision: str
    recipe: str
    payload_sha256: str
    domain: str
    converted_sha256: str | None = None

    def __post_init__(self) -> None:
        for revision in (self.upstream, self.revision):
            if type(revision) is not str or not re.fullmatch("[a-f0-9]{40}", revision):
                raise ValueError("Missing full revision")
        if type(self.domain) is not str or not re.fullmatch("[a-f0-9]{32}", self.domain):
            raise ValueError("Invalid custody domain")
        if (not all(digest(v) for v in (self.license_sha256, self.model_sha256,
                                       self.adapter_sha256, self.recipe, self.payload_sha256))
                or self.converted_sha256 is not None and not digest(self.converted_sha256)):
            raise ValueError("Invalid DEV release link")

    @property
    def seal(self) -> str:
        return fingerprint(asdict(self))


def archive_trace(
    link: DevLink, *, approved_seal: str, payload: bytes, profile: ArchiveProfile,
    witness: Witness, receipt: tuple[str, int, str], permitted: Callable[[str], bool],
) -> dict:
    """Keep calls, empty detections and omitted frames separate from accuracy."""
    if not digest(approved_seal) or link.seal != approved_seal:
        raise ValueError("Unbound release inventory")
    if permitted(approved_seal) is not True:
        raise PermissionError("DEV review unavailable")
    if (type(receipt) is not tuple or len(receipt) != 3 or type(receipt[1]) is not int
            or receipt[1] < 1 or receipt[0] != "delivery:" + witness.attempt
            or receipt[2] != link.payload_sha256 or type(payload) is not bytes or len(payload) > _MAX_BYTES
            or sha256(payload).hexdigest() != link.payload_sha256):
        raise ValueError("Missing or changed archive receipt")
    closure = verify(payload, profile, witness)
    doc = json.loads(payload)
    header, frames = doc["header"], doc["frames"]
    model = header.get("model")
    converted = link.converted_sha256 is not None
    exports = (detection,) if converted else (detection, nanodet)
    if (type(model) is not dict or header.get("revision") != link.revision
            or model.get("domain") != link.domain
            or type(model.get("generation")) is not int or model["generation"] != receipt[1]
            or model.get("recipe") != link.recipe or model.get("model_sha256") != link.model_sha256
            or model.get("backend") != (coreml_detector.BACKEND if converted else "opencv_cpu")
            or model.get("converted_sha256") != link.converted_sha256
            or not any(model.get("model_id") == export.MODEL_ID and link.model_sha256 == export.MODEL_SHA256
                       for export in exports)):
        raise ValueError("Release and witnessed model disagree")
    calls = closure["detector_calls"]
    if converted and calls != len(frames):
        raise ValueError("Incomplete Core ML delivery")
    # Each pass over the same archive has its own receipt but the same input.
    agenda = fingerprint([header["media"], header["archives"], header["grid"],
                          [[r["pts"], r["ns"], r["pixels"]] for r in frames]])
    result = dict(kind="archive-dev-trace/v1", link=approved_seal, agenda=agenda,
                  witness=fingerprint(asdict(witness)), frames=len(frames), calls=calls,
                  omitted=len(frames) - calls, empty=sum(r["detections"] == [] for r in frames),
                  physical=closure["physical"], final_evaluation=None)
    if permitted(approved_seal) is not True:
        raise PermissionError("DEV review withdrawn")
    return result


def frame_receipt_trace(
    link: DevLink, *, approved_seal: str, approved_plan: str, anchored_chain: str,
    payload: bytes, profile: ArchiveProfile, witness: Witness, receipt: tuple[str, int, str],
    journal: Iterable[tuple[str, int, str, bytes | None]], permitted: Callable[[str], bool],
) -> dict:
    """Audit a whole, single-archive DEV journal, including every individual commit.

    The custodian verifies the anchor, domain and inventory separately. Supply
    receipts in insertion order, each joined to its stored payload (None for
    inference). Never filter, sort by frame, or rebuild missing entries first.
    """
    if link.converted_sha256 is None or not digest(approved_plan) or not digest(anchored_chain):
        raise ValueError("Expected an anchored Core ML frame plan")
    trace = archive_trace(link, approved_seal=approved_seal, payload=payload, profile=profile,
                          witness=witness, receipt=receipt, permitted=permitted)
    doc = json.loads(payload)
    header, frames = doc["header"], doc["frames"]
    plan = frame_plan_digest(profile, tuple(row["pixels"] for row in frames),
                             attempt=witness.attempt, revision=link.revision,
                             decoder_version=header["pyav"])
    if plan != approved_plan:
        raise ValueError("Frame plan differs from custody")

    def authorize() -> None:
        if permitted(approved_seal) is not True:
            raise PermissionError("Individual DEV review withdrawn")

    authorize()
    stream = iter(journal)
    generation = receipt[1]
    chain = ""

    def expect(key: str, result: str, stored: bytes | None) -> None:
        nonlocal chain
        authorize()
        row = next(stream, None)
        if (type(row) is not tuple or len(row) != 4 or type(row[0]) is not str
                or type(row[1]) is not int or type(row[2]) is not str
                or type(row[3]) is not type(stored) or row != (key, generation, result, stored)):
            raise ValueError("Unbound or out-of-order frame receipt")
        chain = fingerprint([chain, key, generation, result])

    for frame in frames:
        index, pts, pixels = frame["index"], frame["pts"], frame["pixels"]
        token = fingerprint([header["kind"], link.domain, generation, witness.attempt,
                             profile.sha256, index, pts, pixels])
        detections = frame["detections"]
        expect(token, fingerprint([link.domain, link.recipe, detections]), None)
        record = dict(kind="local-detections/v1", plan=plan, domain=link.domain,
                      generation=generation, recipe=link.recipe, model=link.model_sha256,
                      media=profile.sha256, index=index, pts=pts, ns=frame["ns"], pixels=pixels,
                      detections=detections, grid=profile.projection.grid_size, inference=token)
        expected = canonical(record).encode()
        expect("delivery:" + fingerprint([plan, token]), sha256(expected).hexdigest(), expected)

    expect(receipt[0], receipt[2], payload)
    authorize()
    sentinel = object()
    if next(stream, sentinel) is not sentinel or chain != anchored_chain:
        raise ValueError("Unexpected journal suffix or anchor mismatch")
    authorize()
    return dict(kind="frame-receipt-trace/v1", archive=trace, plan=plan, chain=chain,
                individual=len(frames), receipts=2 * len(frames) + 1, final_evaluation=None)
