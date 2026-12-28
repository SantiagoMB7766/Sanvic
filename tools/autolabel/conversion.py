"""Private, in-memory bridge from a sealed assisted review to TRAIN Bottle 39.

The host must already have authorized access, validated the assisted export
and verified its source positions, pixels and exposure history. Keep the exact
review and the external records with both sidecars; hashes cannot recover them.
No media, rulings, grants, training or publication are provided here.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
import json

from sanvic.detection import COCO_LABELS
from sanvic.object_dataset import FrameReader, _number, _reject_constant, _unique_object
from tools.bottle_pixels import _rect
from tools.bottle_reference import BottleDecision, ReferenceScope, build_reference
from tools.mvp16 import canonical, fingerprint
from tools.support_provenance import digest
from .campaign import MAX_EXPORT
from .review import check_delivery


@dataclass(frozen=True, slots=True)
class ReferenceExport:
    """Unmodified Sanvic reference JSONL and its private assisted-review index."""

    reference: bytes
    sidecar: bytes


@dataclass(frozen=True, slots=True)
class ConversionScope:
    """External permission for *both* focal formats for the reference recipient.

    Pin the original ReferenceScope.commitment() and SHA-256 of both buffers
    of the previously verified ReferenceExport. Both UTC windows must be live.
    """

    reference_scope: str
    reference_sha256: str
    sidecar_sha256: str
    valid_from: int
    valid_until: int

    def __post_init__(self) -> None:
        if (not all(map(digest, (self.reference_scope, self.reference_sha256, self.sidecar_sha256)))
                or type(self.valid_from) is not int or type(self.valid_until) is not int
                or not 0 <= self.valid_from < self.valid_until < 2**63):
            raise ValueError("Invalid assisted conversion scope")

    def commitment(self) -> str:
        return fingerprint(["sanvic-autolabel-coco-yolo-v1", asdict(self)])


@dataclass(frozen=True, slots=True)
class Conversion:
    """COCO detection JSON, (relative label name, YOLO TXT) pairs and private index.

    Use only the images enumerated in COCO for either format. Never scan the
    full image directory: a YOLO loader could treat missing labels as negatives.
    """

    coco: bytes
    yolo: tuple[tuple[str, bytes], ...]
    sidecar: bytes


def _sha(data: bytes) -> str:
    return sha256(data).hexdigest()


def _row_pin(seal: str, position: int) -> str:
    return fingerprint(["sanvic-autolabel-review-row-v1", seal, position])


def _read(review: bytes, decisions: tuple[BottleDecision, ...] = ()) -> tuple[dict, str]:
    if type(review) is not bytes or not 0 < len(review) <= MAX_EXPORT:
        raise ValueError("Expected bounded assisted review bytes")
    seal = _sha(review)
    if any(d.review_sha256 != _row_pin(seal, i) for i, d in enumerate(decisions)):
        raise ValueError("Unbound assisted review or position")
    try:
        doc = json.loads(review.decode("utf-8"), object_pairs_hook=_unique_object,
                         parse_constant=_reject_constant, parse_float=lambda s: _number(float(s)))
    except (ValueError, RecursionError):
        raise ValueError("Invalid assisted review JSON") from None
    if (type(doc) is not dict or doc.get("schema") != "sanvic-autolabel-review-v1"
            or type(doc.get("batch")) is not str or not doc["batch"].strip()
            or doc.get("assisted") is not True or doc.get("partition") != "train"
            or doc.get("adjudication", False) is not None
            or type(doc.get("items")) is not list or not 1 <= len(doc["items"]) <= 1000):
        raise ValueError("Expected a complete unadjudicated assisted TRAIN review")
    return doc, seal


def review_commitments(review: bytes) -> tuple[str, ...]:
    """Return BottleDecision.review_sha256 values in zero-based manifest order.

    Supply the exact host-validated UTF-8 export (up to 16 MiB). Each position
    binds the entire byte stream, including proposals, notes and extra fields.
    These identifiers confer no authority. The custodian must independently
    authenticate every ruling, including holds, before resolving a ReferenceScope.
    """
    doc, seal = _read(review)
    return tuple(_row_pin(seal, i) for i in range(len(doc["items"])))


class _Guard:
    """Share one monotone clock across the bridge, canonical reader and derivatives."""

    def __init__(self, scope: ReferenceScope, recipient: str, current: Callable[[str], bool],
                 clock: Callable[[], int], conversion: ConversionScope | None = None):
        if (type(scope) is not ReferenceScope or type(recipient) is not str
                or recipient != scope.recipient):
            raise PermissionError("Expected the authorized TRAIN recipient")
        self.scope = scope
        self.pin = scope.commitment()
        self.last, self.end = scope.valid_from, scope.valid_until
        self.current, self.clock = current, clock
        self.conversion_pin = None
        if conversion is not None:
            if conversion.reference_scope != self.pin:
                raise PermissionError("Wrong TRAIN reference scope")
            self.conversion_pin = conversion.commitment()
            self.last = max(self.last, conversion.valid_from)
            self.end = min(self.end, conversion.valid_until)
        self.check()

    def active(self, key: str) -> bool:
        return (key == self.pin and self.current(key) is True
                and (self.conversion_pin is None or self.current(self.conversion_pin) is True))

    def sample(self) -> int:
        now = self.clock()
        if type(now) is not int or not self.last <= now < self.end:
            raise PermissionError("Invalid assisted export time")
        self.last = now
        return now

    def check(self) -> None:
        if not self.active(self.pin):
            raise PermissionError("Inactive assisted export permission")
        self.sample()


def _check_row(row: dict, decision: BottleDecision) -> None:
    if (type(row) is not dict or row.get("done") is not True or type(row.get("swept")) is not bool
            or row.get("decision") not in ("Exhaustiva", "Sin botellas", "Parcial", "Rechazada")
            or type(row.get("objects")) is not list
            or not {"lighting", "occlusion", "truncated", "note"} <= row.keys()):
        raise ValueError("Incomplete assisted row")
    boxes = []
    unresolved = False
    for obj in row["objects"]:
        if (type(obj) is not dict or obj.get("category") not in ("bottle", "other")
                or obj.get("status") not in ("accepted", "corrected", "manual", "pending",
                                             "rejected", "doubt", "ignored")
                or type(obj.get("box")) is not list or len(obj["box"]) != 4
                or any(type(n) is not int for n in obj["box"])
                or not {"id", "reason", "note"} <= obj.keys()):
            raise ValueError("Invalid reviewed object")
        l, t, r, b = obj["box"]
        if not (0 <= l < r <= decision.copy.width and 0 <= t < b <= decision.copy.height):
            raise ValueError("Reviewed box outside native grid")
        if obj["status"] in ("pending", "doubt", "ignored"):
            unresolved = True
        elif obj["status"] != "rejected" and obj["category"] == "bottle":
            boxes.append((l, t, r, b))
    # An external hold can always narrow coverage. A disagreement requires
    # a new review; never infer a negative from a missing or filtered box list.
    if decision.status != "gap":
        required = "Exhaustiva" if decision.status == "positive" else "Sin botellas"
        if (not row["swept"] or unresolved or row["decision"] != required
                or tuple(boxes) != decision.boxes):
            raise ValueError("Coverage or native boxes disagree with external ruling")


def _replay(review: bytes, manifest: bytes, media_index: bytes, provenance: bytes,
            schedule: bytes, guard: _Guard) -> ReferenceExport:
    scope = guard.scope
    doc, seal = _read(review, scope.decisions)
    if "plan" in doc or "campaign" in doc or any(
        type(item) is dict and ("prediction" in item or "machine" in item) for item in doc["items"]
    ):
        if "plan" not in doc or "campaign" not in doc:
            raise ValueError("Missing editor plan")
        check_delivery(doc, guard.check)
    origins = {o.key: o for o in scope.origins if o.selected}
    timebases = {}
    positions = set()
    items = []
    for i, (item, decision) in enumerate(zip(doc["items"], scope.decisions, strict=True)):
        guard.check()
        copy = decision.copy
        origin = origins.get(copy.session_id)
        image = item.get("image") if type(item) is dict else None
        if (type(image) is not dict or origin is None or origin.exposed is not True
                or image.get("partition") != "train" or image.get("session_id") != copy.session_id
                or not image.get("code") or image.get("group") != origin.group
                or image.get("copy") != copy.original_sha256
                or image.get("source") not in (origin.sha256, *origin.related_sha256)
                or image.get("raw") not in (origin.sha256, *origin.related_sha256)
                or image.get("bgr") != copy.pixels_sha256
                or type(image.get("w")) is not int or type(image.get("h")) is not int
                or (image["w"], image["h"]) != (copy.width, copy.height)
                or not {"pts", "timebase"} <= image.keys()):
            raise ValueError("Unbound assisted review, position or exposure")
        source, pts = image["source"], image["pts"]
        timebase = canonical(image["timebase"])
        position = (source, pts)
        if (type(pts) not in (int, type(None)) or position in positions
                or timebases.setdefault(source, timebase) != timebase):
            raise ValueError("Invalid or repeated source position")
        positions.add(position)
        row = item.get("row")
        _check_row(row, decision)
        items.append(dict(
            position=i, session_id=copy.session_id, status=decision.status,
            review_sha256=decision.review_sha256, ruling_sha256=decision.ruling_sha256,
            exposure_sha256=copy.exposure_sha256, exposed=origin.exposed,
            lighting=row["lighting"], occlusion=row["occlusion"], truncated=row["truncated"],
            prepared_sha256=origin.sha256,
            image={k: image[k] for k in ("code", "source", "pts", "timebase", "raw", "copy", "bgr", "group")},
        ))
    reference = build_reference(
        manifest, media_index, provenance, schedule, recipient=scope.recipient,
        resolve=lambda: scope, current=guard.active, clock=guard.sample,
    )
    index = dict(
        schema="sanvic-autolabel-reference-v1", assisted=True, partition="train",
        batch=doc["batch"], review_sha256=seal, reference_scope=guard.pin,
        manifest_sha256=scope.manifest_sha256, media_index_sha256=scope.media_index_sha256,
        provenance_sha256=scope.provenance_sha256, schedule_sha256=scope.schedule_sha256,
        reference_sha256=_sha(reference), items=items,
    )
    result = ReferenceExport(reference, canonical(index).encode())
    guard.check()
    return result


def export_reference(
    review: bytes, manifest: bytes, media_index: bytes, provenance: bytes, schedule: bytes, *,
    recipient: str, resolve: Callable[[], ReferenceScope], current: Callable[[str], bool],
    clock: Callable[[], int],
) -> ReferenceExport:
    """Replay host rulings via build_reference; never adjudicate the review.

    Use its trusted host callbacks and four sealed inventories. In manifest
    order, image.session_id identifies the still, code its recording, copy
    the PNG input to prepare_images, bgr its oriented pixels, raw the native
    decoded frame and source its declared ancestor (or the same still).
    Declare both raw and source in lineage. Use one host-validated timebase per source
    and distinct integer PTS (null for a still). Selected origins must record exposure.
    Non-gaps require swept, resolved rows and identical ordered focal boxes.
    The private sidecar preserves gaps and points back to the full record.
    """
    guard = _Guard(resolve(), recipient, current, clock)
    return _replay(review, manifest, media_index, provenance, schedule, guard)


def _formats(reference: bytes, guard: _Guard) -> tuple[bytes, tuple[tuple[str, bytes], ...]]:
    if COCO_LABELS[39] != "bottle":
        raise ValueError("Unexpected internal Bottle taxonomy")
    # COCO instances uses sparse category IDs, skipping 12, 26, 29 and 30
    # before bottle. YOLO is a one-class dataset, independent of both indices.
    images, annotations, labels = [], [], []
    rows = FrameReader(BytesIO(reference), "reference")
    selected = ((i, d) for i, d in enumerate(guard.scope.decisions) if d.status != "gap")
    for (i, decision), row in zip(selected, rows, strict=True):
        guard.check()
        copy = decision.copy
        w, h = copy.width, copy.height
        boxes = tuple(_rect(o.box, h, w) for o in row.reference)
        if (row.key != (copy.session_id, 0) or any(o.class_id != 39 for o in row.reference)
                or boxes != decision.boxes):
            raise ValueError("Reference failed native Bottle replay")
        images.append(dict(id=i + 1, file_name=f"images/frame_{i:012d}.png", width=w, height=h))
        lines = []
        for l, t, r, b in boxes:
            dx, dy = r - l, b - t
            annotations.append(dict(id=len(annotations) + 1, image_id=i + 1, category_id=44,
                                    bbox=[l, t, dx, dy], area=dx * dy, iscrowd=0))
            lines.append(f"0 {(l+r)/(2*w)} {(t+b)/(2*h)} {dx/w} {dy/h}\n")
        labels.append((f"labels/frame_{i:012d}.txt", "".join(lines).encode("ascii")))
    coco = canonical(dict(images=images, annotations=annotations,
                          categories=[dict(id=44, name="bottle")])).encode()
    return coco, tuple(labels)


def _roundtrip(coco: bytes, yolo: tuple[tuple[str, bytes], ...], guard: _Guard) -> None:
    """Read back both serialized formats against the external native grid."""
    doc = json.loads(coco)
    if doc["categories"] != [{"name": "bottle", "id": 44}]:
        raise ValueError("Unexpected COCO category map")
    annotations = iter(doc["annotations"])
    selected = ((i, d) for i, d in enumerate(guard.scope.decisions) if d.status != "gap")
    for (i, decision), image, (name, data) in zip(selected, doc["images"], yolo, strict=True):
        guard.check()
        w, h = decision.copy.width, decision.copy.height
        if (image["id"] != i + 1 or (image["width"], image["height"]) != (w, h)
                or image["file_name"] != f"images/frame_{i:012d}.png"
                or name != f"labels/frame_{i:012d}.txt"):
            raise ValueError("Converted image position mismatch")
        for box, line in zip(decision.boxes, data.splitlines(), strict=True):
            ann = next(annotations, None)
            if ann is None or ann["image_id"] != image["id"] or ann["category_id"] != 44:
                raise ValueError("Missing or misclassified COCO annotation")
            x, y, dx, dy = ann["bbox"]
            label, *values = line.split()
            cx, cy, sx, sy = map(float, values)
            restored = (round((cx - sx / 2) * w), round((cy - sy / 2) * h),
                        round((cx + sx / 2) * w), round((cy + sy / 2) * h))
            if label != b"0" or restored != box or (x, y, x + dx, y + dy) != box:
                raise ValueError("Converted labels failed native Bottle roundtrip")
    if next(annotations, None) is not None:
        raise ValueError("Unexpected extra COCO annotation")


def convert(
    review: bytes, manifest: bytes, media_index: bytes, provenance: bytes, schedule: bytes, *,
    export: ReferenceExport, recipient: str, resolve: Callable[[], ReferenceScope],
    resolve_conversion: Callable[[], ConversionScope], current: Callable[[str], bool],
    clock: Callable[[], int],
) -> Conversion:
    """Require independent conversion authority and byte-exact canonical replay.

    current must authenticate *both* externally registered commitments,
    recipient, purposes and withdrawals. Use the same trusted UTC clock as
    export_reference. Never issue permissions from candidate sidecars.
    Only explicit negatives have empty TXT files; gaps have no image or TXT.
    """
    scope = resolve_conversion()
    if type(scope) is not ConversionScope:
        raise PermissionError("Expected separate TRAIN conversion permission")
    guard = _Guard(resolve(), recipient, current, clock, scope)
    if (type(export) is not ReferenceExport or type(export.reference) is not bytes
            or type(export.sidecar) is not bytes
            or export != _replay(review, manifest, media_index, provenance, schedule, guard)
            or _sha(export.reference) != scope.reference_sha256
            or _sha(export.sidecar) != scope.sidecar_sha256):
        raise ValueError("Unbound reference or assisted sidecar")
    guard.check()
    coco, yolo = _formats(export.reference, guard)
    guard.check()
    _roundtrip(coco, yolo, guard)
    index = json.loads(export.sidecar)
    index.update(
        schema="sanvic-autolabel-conversion-v1", conversion_scope=guard.conversion_pin,
        reference_sidecar_sha256=scope.sidecar_sha256, coco_sha256=_sha(coco),
        yolo_sha256={name: _sha(data) for name, data in yolo},
        bottle=dict(sanvic=39, coco=44, yolo=0),
    )
    result = Conversion(coco, yolo, canonical(index).encode())
    guard.check()
    return result
