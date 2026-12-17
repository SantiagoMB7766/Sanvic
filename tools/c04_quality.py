"""Custodian diagnostics for already authenticated Y16/v1 sheets, never a gate."""

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations
import re

from sanvic.evaluation import _maximum_matching

EMPTY = "Sin objetos de las 14 clases"
UNRESOLVED = ("Parcial", "Rechazada")
PixelBox = tuple[str, int, int, int, int]


@dataclass(frozen=True)
class Image:
    """Source identity from the admitted inventory, before session aliasing."""

    task: str
    digest: str
    group: str
    split: str
    width: int
    height: int

    def __post_init__(self) -> None:
        if (
            type(self.task) is not str
            or not self.task.strip()
            or type(self.group) is not str
            or not self.group.strip()
            or type(self.digest) is not str
            or not re.fullmatch("[0-9a-f]{64}", self.digest)
            or self.split not in ("train15", "validation15")
            or any(
                type(n) is not int or not 0 < n <= 2**31 - 1
                for n in (self.width, self.height)
            )
        ):
            raise ValueError("Invalid Y16 image")


def verify_selection(images: Sequence[Image], frozen: Sequence[str]) -> None:
    """Check the ordered copy digests against r2, without issuing a new plan."""
    for field in ("task", "digest", "group"):
        if len({getattr(i, field) for i in images}) != len(images):
            raise ValueError(f"Repeated {field} in directed lot")
    if Counter(i.split for i in images) != {"train15": 34, "validation15": 4}:
        raise ValueError("Expected the admitted Y16 r2 cohort")
    validation = sorted(
        (i for i in images if i.split == "validation15"), key=lambda i: i.task
    )
    train = sorted(
        (i for i in images if i.split == "train15"),
        key=lambda i: sha256(("Y16-QA-r1:" + i.digest).encode("ascii")).digest(),
    )
    expected = validation + train[: (len(train) + 4) // 5]
    if tuple(frozen) != tuple(i.digest for i in expected):
        raise ValueError("Frozen selection or order mismatch")


@dataclass(frozen=True)
class Sheet:
    image: Image
    classes: tuple[str, ...]
    decision: str
    note: str
    boxes: tuple[PixelBox, ...]

    @property
    def unresolved(self) -> bool:
        return bool(self.note) or self.decision in UNRESOLVED


def _sheet(image: Image, classes: tuple[str, ...], row: dict) -> Sheet:
    state, boxes, note = row["decision"], row["boxes"], row["note"]
    if (
        state not in ("Exhaustiva", EMPTY, *UNRESOLVED)
        or type(note) is not str
        or not note.isprintable()
        or len(note) > 250
        or type(boxes) is not list
        or len(boxes) > 2000
        or (state == "Exhaustiva" and not boxes)
        or (state == EMPTY and boxes)
    ):
        raise ValueError("Invalid decision, note or box list")
    checked: list[PixelBox] = []
    for box in boxes:
        if type(box) is not list or len(box) != 5:
            raise ValueError("Invalid pixel box")
        label, x, y, right, bottom = box
        if (
            not (label in classes or (label == "Ignorar" and state in UNRESOLVED))
            or any(type(n) is not int for n in box[1:])
            or not (0 <= x < right <= image.width and 0 <= y < bottom <= image.height)
        ):
            raise ValueError("Invalid label or pixel coordinates")
        checked.append((label, x, y, right, bottom))
    if len(set(checked)) != len(checked):
        raise ValueError("Duplicate labeled box")
    return Sheet(image, classes, state, note, tuple(checked))


def read_sheets(
    images: Sequence[Image],
    classes: tuple[str, ...],
    config: dict,
    rows: Sequence[dict],
) -> dict[str, Sheet]:
    """Join a verified receipt in its original order, keyed by frozen copy digest.

    Supply the exact expected subset for this session, not a subset inferred
    from the submitted rows. The caller verifies seals, timing and attribution.
    """
    inventory = {i.digest: i for i in images}
    if (
        not inventory
        or len(inventory) != len(images)
        or len({i.task for i in images}) != len(images)
        or len(classes) != 14
        or not all(type(c) is str and c.strip() and c != "Ignorar" for c in classes)
        or len(set(classes)) != 14
        or config.get("kind") != "Y16"
        or type(config.get("version")) is not int
        or config["version"] != 1
        or config.get("classes") != list(classes)
        or config.get("role") not in ("A", "B")
        or type(config.get("items")) is not list
        or len(config["items"]) != len(images)
        or len(rows) != len(images)
    ):
        raise ValueError("Mismatched Y16 session")
    sheets = {}
    aliases: set[str] = set()
    for item, row in zip(config["items"], rows, strict=True):
        if (
            type(item) is not dict
            or set(item) != {"id", "digest", "w", "h"}
            or type(item["id"]) is not str
            or type(item["digest"]) is not str
            or type(row) is not dict
            or set(row)
            != {"task", "digest", "classes", "reviewer", "decision", "note", "boxes"}
        ):
            raise ValueError("Unexpected item or sheet fields")
        image = inventory.get(item["digest"])
        if (
            image is None
            or image.digest in sheets
            or item["id"] in aliases
            or not re.fullmatch("Y16-[0-9]{3}", item["id"])
            or any(type(item[k]) is not int for k in ("w", "h"))
            or (item["w"], item["h"]) != (image.width, image.height)
            or (row["task"], row["digest"]) != (item["id"], image.digest)
            or (row["reviewer"], row["classes"]) != (config["role"], list(classes))
        ):
            raise ValueError("Identity, dimensions, order or taxonomy mismatch")
        aliases.add(item["id"])
        sheets[image.digest] = _sheet(image, classes, row)
    return sheets


def _iou(a: PixelBox, b: PixelBox) -> float:
    # Keep areas integral until the final division. Normalizing first can
    # move an exact boundary match to the wrong side of a diagnostic cutoff.
    _, x, y, r, t = a
    _, x2, y2, r2, t2 = b
    width = max(0, min(r, r2) - max(x, x2))
    height = max(0, min(t, t2) - max(y, y2))
    union = (r - x) * (t - y) + (r2 - x2) * (t2 - y2) - width * height
    return width * height / union


def _check_limits(min_iou: float, *sheets: Sheet) -> None:
    if type(min_iou) not in (int, float) or not 0 < min_iou <= 1:
        raise ValueError("Invalid IoU threshold")
    if any(len(sheet.boxes) > 500 for sheet in sheets):
        raise ValueError("Pairwise diagnostics limited to 500 boxes per sheet")


def overlaps(sheet: Sheet, *, min_iou: float) -> list[tuple[int, int, float]]:
    """Within-sheet candidates across all labels; no suppression or correction."""
    _check_limits(min_iou, sheet)
    return [
        (i, j, score)
        for i, j in combinations(range(len(sheet.boxes)), 2)
        if (score := _iou(sheet.boxes[i], sheet.boxes[j])) >= min_iou
    ]


def compare(primary: Sheet, review: Sheet, *, min_iou: float) -> dict:
    """Return exact and diagnostic differences; neither side is ground truth."""
    if primary.image != review.image or primary.classes != review.classes:
        raise ValueError("Unpaired sheets")
    _check_limits(min_iou, primary, review)
    a, b = primary.boxes, review.boxes
    adjacency: list[list[int]] = [[] for _ in a]
    cross = []
    for i, left in enumerate(a):
        if left[0] == "Ignorar":
            continue
        for j, right in enumerate(b):
            score = _iou(left, right)
            if right[0] == "Ignorar" or score < min_iou:
                continue
            if left[0] == right[0]:
                adjacency[i].append(j)
            else:
                cross.append((i, j, score))
        adjacency[i].sort(key=lambda j: -_iou(left, b[j]))
    match = _maximum_matching(adjacency)
    owners = Counter(j for neighbors in adjacency for j in neighbors)
    pairs = []
    for i, j in sorted(match.items()):
        _, x, y, r, t = primary.boxes[i]
        _, x2, y2, r2, t2 = review.boxes[j]
        pairs.append(
            {
                "pair": (i, j),
                "iou": _iou(a[i], b[j]),
                "delta_xywh": (
                    x2 - x,
                    y2 - y,
                    (r2 - x2) - (r - x),
                    (t2 - y2) - (t - y),
                ),
                "competing": len(adjacency[i]) > 1 or owners[j] > 1,
            }
        )
    used = set(match.values())
    return {
        "decision_changed": primary.decision != review.decision,
        "note_changed": primary.note != review.note,
        "unresolved": primary.unresolved or review.unresolved,
        "literal_boxes_changed": primary.boxes != review.boxes,
        "same_multiset": Counter(primary.boxes) == Counter(review.boxes),
        "pairs": pairs,
        "primary_only": [
            i
            for i, box in enumerate(primary.boxes)
            if i not in match and box[0] != "Ignorar"
        ],
        "review_only": [
            j
            for j, box in enumerate(review.boxes)
            if j not in used and box[0] != "Ignorar"
        ],
        "other_label_candidates": cross,
    }


def support(sheets: Sequence[Sheet]) -> dict[str, dict[str, int]]:
    """Count observed instances and distinct declared images/groups per class."""
    if not sheets:
        raise ValueError("Missing inventory")
    classes = sheets[0].classes
    counts: Counter[str] = Counter()
    images: dict[str, set[str]] = defaultdict(set)
    groups: dict[str, set[str]] = defaultdict(set)
    splits: dict[str, str] = {}
    seen: set[str] = set()
    tasks: set[str] = set()
    for sheet in sheets:
        image = sheet.image
        if (
            sheet.classes != classes
            or image.digest in seen
            or image.task in tasks
            or splits.setdefault(image.group, image.split) != image.split
        ):
            raise ValueError("Incompatible or duplicated evidence")
        seen.add(image.digest)
        tasks.add(image.task)
        for label, *_ in sheet.boxes:
            if label != "Ignorar":
                counts[label] += 1
                images[label].add(image.digest)
                groups[label].add(image.group)
    return {
        c: {"instances": counts[c], "images": len(images[c]), "groups": len(groups[c])}
        for c in classes
    }
