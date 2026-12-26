"""Reconcile the approved ShelfWise SKU document with a trusted ZIP inventory.

Local metadata only. The caller authenticates the complete inventory, digest,
operator and scope. No file names, individual labels or boxes leave the reader.
"""

import codecs
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation
import hashlib
import json
import re
from typing import BinaryIO, NoReturn
import zlib

from tools.shelfwise_bzip2 import Member


_DOCUMENT = "annotations.json"
_BLOCK = 65536
_MAX_OBJECT = 65536
_ANNOTATIONS = 3_000_000
_LIMITS = {"licenses": 1, "categories": 100_000, "images": 99_999,
           "annotations": _ANNOTATIONS}
_SPACE = re.compile(r"[ \t\r\n]*")
_AUXILIARY = {"unknown_product", "unreadable"}
_GROUPS = {"food", "beverages", "drugs", "cosmetics and detergents", "N/A"}


@dataclass(frozen=True, slots=True)
class SkuReport:
    """Documentary counts. Geometry alerts can overlap on one row or image."""

    document_sha256: str
    images: int
    images_without_rows: int
    images_with_alerts: int
    categories: int
    categories_without_rows: int
    annotations: int
    unknown_product: int
    unreadable: int
    invalid_boxes: int
    nonempty_segmentations: int
    invalid_segmentations: int


def _invalid(*_: object) -> NoReturn:
    raise ValueError("Invalid ShelfWise annotation document")


def _unique(pairs: list[tuple]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        _invalid()
    return result


def _integer(token: str) -> int:
    if len(token) > 24:
        _invalid()
    return int(token)


def _decimal(token: str) -> Decimal:
    if len(token) > 32:
        _invalid()
    value = Decimal(token)
    if not value.is_finite() or abs(value.as_tuple().exponent) > 24:
        _invalid()
    return value


def _info(value: object, depth: int = 0) -> None:
    # This optional table has no field schema. Give it its own explicit
    # nesting bound instead of relying on the interpreter's recursion limit.
    if depth > 8:
        _invalid()
    if isinstance(value, dict):
        for key, child in value.items():
            key.encode("utf-8")
            _info(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _info(child, depth + 1)
    elif isinstance(value, str):
        value.encode("utf-8")


_DECODER = json.JSONDecoder(object_pairs_hook=_unique, parse_constant=_invalid,
                            parse_int=_integer, parse_float=_decimal)


def _chunks(
    stream: BinaryIO, item: Member, expected: str, check: Callable[[], None],
) -> Iterator[str]:
    decoder = codecs.getincrementaldecoder("utf-8")()
    digest = hashlib.sha256()
    crc = 0
    remaining = item.size
    while remaining:
        check()
        count = min(_BLOCK, remaining)
        data = stream.read(count)
        check()
        if type(data) is not bytes or len(data) != count:
            _invalid()
        remaining -= count
        crc = zlib.crc32(data, crc)
        digest.update(data)
        yield decoder.decode(data, final=not remaining)
    check()
    end = stream.read(1)
    check()
    if type(end) is not bytes or end or crc != item.crc32 or digest.hexdigest() != expected:
        _invalid()


class _Tables:
    """Stream only the outer object and arrays; let json parse each complete row."""

    def __init__(self, chunks: Iterator[str]):
        self.chunks = chunks
        self.buffer = ""
        self.pos = 0

    def _more(self) -> bool:
        chunk = next(self.chunks, None)
        if chunk is None:
            return False
        self.buffer = self.buffer[self.pos:] + chunk
        self.pos = 0
        return True

    def _peek(self) -> str:
        while True:
            self.pos = _SPACE.match(self.buffer, self.pos).end()
            if self.pos < len(self.buffer):
                return self.buffer[self.pos]
            if not self._more():
                return ""

    def _take(self, token: str) -> None:
        if self._peek() != token:
            _invalid()
        self.pos += 1

    def _value(self, start: str):
        # Unlike a number, a string or object cannot end successfully in the
        # middle of a token. Never expose a row until its closing delimiter.
        if self._peek() != start:
            _invalid()
        while True:
            try:
                value, end = _DECODER.raw_decode(self.buffer, self.pos)
            except (ValueError, InvalidOperation):
                # Numeric hooks can reject an incomplete prefix: a long
                # integer may still be followed by a valid decimal exponent.
                if len(self.buffer) - self.pos >= _MAX_OBJECT or not self._more():
                    _invalid()
                continue
            if end - self.pos > _MAX_OBJECT:
                _invalid()
            self.pos = end
            return value

    def rows(self) -> Iterator[tuple[str, dict]]:
        self._take("{")
        seen = set()
        while True:
            name = self._value('"')
            if name in seen or (name != "info" and name not in _LIMITS):
                _invalid()
            if name == "annotations" and not {"images", "categories"} <= seen:
                _invalid()
            seen.add(name)
            self._take(":")
            if name == "info":
                _info(self._value("{"))
            else:
                self._take("[")
                if self._peek() != "]":
                    for _ in range(_LIMITS[name]):
                        yield name, self._value("{")
                        if self._peek() != ",":
                            break
                        self._take(",")
                    else:
                        _invalid()
                self._take("]")
            if self._peek() != ",":
                break
            self._take(",")
        self._take("}")
        if self._peek() or not seen.issuperset(_LIMITS):
            _invalid()


def _id(value: object) -> int:
    if type(value) is not int or not 0 <= value < 2**63:
        _invalid()
    return value


def _category(row: dict) -> str:
    if row.keys() != {"id", "name", "supercategory"}:
        _invalid()
    name = row["name"]
    group = row["supercategory"]
    if (type(name) is not str or not name.strip() or len(name.encode("utf-8")) > 4096
            or type(group) is not str or group not in _GROUPS):
        _invalid()
    token = name.lower()
    if (group == "N/A") != (token in _AUXILIARY):
        _invalid()
    return token if group == "N/A" else group


def _box(box: list, w: int, h: int, arithmetic: Context) -> bool:
    if (type(box) is not list or len(box) != 4
            or not all(type(v) in (int, Decimal) for v in box)):
        _invalid()
    x, y, width, height = box
    return (x >= 0 and y >= 0 and width > 0 and height > 0
            and arithmetic.add(x, width) <= w and arithmetic.add(y, height) <= h)


def _polygons(polygons: list, w: int, h: int) -> bool:
    if type(polygons) is not list or any(type(p) is not list for p in polygons):
        _invalid()
    return all(
        len(p) >= 6 and len(p) % 2 == 0 and all(
            type(v) in (int, Decimal) and 0 <= v <= (h if i % 2 else w)
            for i, v in enumerate(p)
        ) for p in polygons
    )


def _summarize(rows: Iterator[tuple[str, dict]], names: set[str], sha: str) -> SkuReport:
    images: dict[int, tuple[int, int]] = {}
    categories: dict[int, str] = {}
    used_images, used_categories, alerts = set(), set(), set()
    seen = bytearray(_ANNOTATIONS)
    licensed = False
    count = unknown = unreadable = boxes = segmented = bad_segments = 0
    # Exact sums for the restricted decimal profile, independent of global precision.
    arithmetic = Context(prec=96, Emin=-128, Emax=128)
    for table, row in rows:
        key = _id(row.get("id"))
        if table == "licenses":
            if row != {"id": 0, "name": "CC BY 4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}:
                _invalid()
            licensed = True
        elif table == "categories":
            if key in categories:
                _invalid()
            categories[key] = _category(row)
        elif table == "images":
            if row.keys() != {"id", "license", "file_name", "width", "height"}:
                _invalid()
            name = row["file_name"]
            w, h = row["width"], row["height"]
            if (key in images or _id(row["license"]) != 0
                    or type(name) is not str or name not in names
                    or not all(type(v) is int and 0 < v < 65536 for v in (w, h))):
                _invalid()
            names.remove(name)
            images[key] = w, h
        else:
            if (key >= len(seen) or seen[key]
                    or row.keys() != {"id", "image_id", "category_id", "bbox", "segmentation"}):
                _invalid()
            image, cat = _id(row["image_id"]), _id(row["category_id"])
            if image not in images or cat not in categories:
                _invalid()
            seen[key] = 1
            used_images.add(image)
            used_categories.add(cat)
            count += 1
            unknown += categories[cat] == "unknown_product"
            unreadable += categories[cat] == "unreadable"
            w, h = images[image]
            if not _box(row["bbox"], w, h, arithmetic):
                boxes += 1
                alerts.add(image)
            if not _polygons(row["segmentation"], w, h):
                bad_segments += 1
                alerts.add(image)
            segmented += bool(row["segmentation"])
    if (names or not licensed or not images
            or sorted(c for c in categories.values() if c in _AUXILIARY) != sorted(_AUXILIARY)):
        _invalid()
    return SkuReport(sha, len(images), len(images) - len(used_images), len(alerts),
                     len(categories), len(categories) - len(used_categories), count,
                     unknown, unreadable, boxes, segmented, bad_segments)


def audit_skus(
    stream: BinaryIO, inventory: dict[str, Member], sha256: str, *,
    current: Callable[[Member], bool],
) -> SkuReport:
    """Consume one approved blocking stream from byte zero, leaving it open.

    Pass the complete, externally authenticated inventory in ZIP order.
    The host must also bind the current grant to that inventory and purpose.
    """
    if (type(inventory) is not dict or not 2 <= len(inventory) <= 100_000
            or type(sha256) is not str or not re.fullmatch("[0-9a-f]{64}", sha256)
            or type(item := inventory.get(_DOCUMENT)) is not Member):
        raise ValueError("Missing or invalid ShelfWise inventory or digest")

    def check() -> None:
        if current(item) is not True:
            raise PermissionError("SKU inspection unavailable or withdrawn")

    check()
    offset = 0
    for name, entry in inventory.items():
        if (type(entry) is not Member or entry.archive != item.archive
                or name != entry.name or entry.offset != offset):
            raise ValueError("Inconsistent ShelfWise inventory")
        offset += entry.transfer_bytes
    rows = _Tables(_chunks(stream, item, sha256, check)).rows()
    try:
        result = _summarize(rows, inventory.keys() - {_DOCUMENT}, sha256)
    except (UnicodeError, RecursionError, InvalidOperation, json.JSONDecodeError):
        raise ValueError("Invalid ShelfWise annotation document") from None
    check()
    return result
