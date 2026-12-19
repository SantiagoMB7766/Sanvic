"""DEC-M-C04-POS r1: offline custody only. No issuer, exporter or authority."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import re
from zipfile import ZipFile, ZipInfo

from tools.c04_quality import Image, Sheet, compare, read_sheets, verify_selection


@dataclass(frozen=True)
class Closure:
    """Original bytes, never supplied to a reviewer."""

    config: bytes
    commitment: bytes
    stamp: bytes
    progress: bytes


@dataclass(frozen=True)
class Edition:
    """Authenticated externally, including the mapping of person to subject."""

    subject: str
    person: str
    issued: int
    config_sha256: str
    commitment_sha256: str
    stamp_sha256: str
    copies: tuple[str, ...]  # ordered digests, not row keys
    permitted: frozenset[str]


@dataclass(frozen=True)
class Authority:
    """One current, independently verified record for this exact pair."""

    record_sha256: str
    valid_from: int
    valid_until: int
    primary: Edition
    review: Edition
    inventory: tuple[Image, ...]
    classes: tuple[str, ...]
    intersection: tuple[str, ...]
    distinct_humans: bool
    blind: bool


def _check(ok: object) -> None:
    if not ok:
        raise ValueError("Invalid or unbound Y16 closure")


def _sha(data: bytes) -> str:
    return sha256(data).hexdigest()


def _encode(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode()


def _object(data: bytes, fields: str) -> dict:
    def unique(pairs: list) -> dict:
        result = dict(pairs)
        _check(len(result) == len(pairs))
        return result

    value = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    _check(type(value) is dict and set(value) == set(fields.split()))
    return value


def _hex(value: object, size: int = 64) -> bool:
    return type(value) is str and bool(re.fullmatch("[0-9a-f]{%d}" % size, value))


def _scope(
    raw: Closure, edition: Edition, role: str, classes: tuple[str, ...], now: int
) -> tuple[dict, dict, list]:
    # Bind each version to external records before parsing any private answers.
    for data, limit, pin in (
        (raw.config, 65536, edition.config_sha256),
        (raw.commitment, 4096, edition.commitment_sha256),
        (raw.stamp, 8192, edition.stamp_sha256),
    ):
        _check(type(data) is bytes and len(data) <= limit and _sha(data) == pin)
    cfg = _object(raw.config, "version role kind batch expires classes items")
    mine = _object(raw.commitment, "lote rol cerrado seleccion sha256_cierre")
    _check(
        cfg["kind"] == "Y16"
        and type(cfg["version"]) is int
        and cfg["version"] == 1
        and cfg["role"] == role == mine["rol"]
        and cfg["classes"] == list(classes)
        and _hex(cfg["batch"], 20)
        and cfg["batch"] == mine["lote"]
        and _hex(mine["sha256_cierre"])
        and type(cfg["items"]) is list
        and 0 < len(cfg["items"]) <= 38
        and all(type(i) is dict and type(i.get("id")) is str for i in cfg["items"])
        and tuple(i.get("digest") for i in cfg["items"]) == edition.copies
    )
    closed, expires = mine["cerrado"], cfg["expires"]
    if not (
        all(type(t) is int for t in (edition.issued, closed, expires))
        and 0 < edition.issued <= closed < expires
        and closed <= now
        and expires - edition.issued <= (3600 if role == "A" else 48 * 3600)
    ):
        raise PermissionError("Invalid issuance or closing time")
    # Historical selection is sorted. The original order is bound separately above.
    material = ["Y16", cfg["classes"], sorted(cfg["items"], key=lambda i: i["id"])]
    _check(_sha(_encode(material)) == mine["seleccion"])
    return cfg, mine, material


def _verify_archive(data: bytes, receipt: dict, salt: str, expected: str) -> None:
    """Reproduce the v1 ZIP in memory and discard it, even on failure."""
    _check(_hex(salt))
    with BytesIO() as buffer:
        with ZipFile(buffer, "w") as archive:
            archive.comment = salt.encode("ascii")
            for name, blob in (
                ("revision.jsonl", data),
                ("recibo.json", _encode(receipt)),
            ):
                info = ZipInfo(name)
                info.create_system = 3
                info.external_attr = 0o100600 << 16
                archive.writestr(info, blob)
        _check(_sha(buffer.getvalue()) == expected)


def _bind_stamp(raw: Closure, commitment: dict) -> str:
    """Bind the pinned private stamp to its commitment and unparsed progress."""
    stamp = _object(raw.stamp, "parcial compromiso salt")
    _check(
        _encode(stamp["compromiso"]) == _encode(commitment)
        and _hex(stamp["salt"])
        and type(raw.progress) is bytes
        and len(raw.progress) <= 8 * 1024**2
        and stamp["parcial"] == _sha(raw.progress)
    )
    return stamp["salt"]


def _recover(
    raw: Closure,
    edition: Edition,
    images: dict[str, Image],
    classes: tuple[str, ...],
    scope: tuple[dict, dict, list],
    salt: str,
) -> dict[str, Sheet]:
    cfg, mine, material = scope
    saved = _object(raw.progress, "identity config person revision rows")
    keys = [i["id"] for i in cfg["items"]]
    _check(
        saved["config"] == _sha(_encode(cfg))
        and saved["identity"] == _sha(_encode([cfg["role"], *material]))
        and saved["person"] == edition.person
        and type(saved["revision"]) is int
        and saved["revision"] >= 0
        and type(saved["rows"]) is dict
        and set(saved["rows"]) == set(keys)
    )
    rows = [saved["rows"][k] for k in keys]
    sheets = read_sheets([images[d] for d in edition.copies], classes, cfg, rows)
    data = b"".join(_encode(row) + b"\n" for row in rows)
    # These are literal fields of the historical serializer, never proof of QA.
    receipt = dict(
        schema="sanvic-ciego/1",
        role=cfg["role"],
        batch=cfg["batch"],
        config=saved["config"],
        reviewer=edition.person,
        human_declaration=True,
        independent=True,
        closed=mine["cerrado"],
        sha256=_sha(data),
        summary={
            row["task"]: dict(closed=True, doubt=sheets[row["digest"]].unresolved)
            for row in rows
        },
    )
    _verify_archive(data, receipt, salt, mine["sha256_cierre"])
    return sheets


def _authorize(grant: Authority, now: int) -> None:
    if not (
        _hex(grant.record_sha256)
        and all(type(t) is int for t in (now, grant.valid_from, grant.valid_until))
        and 0 < grant.valid_from <= now < grant.valid_until
        and grant.distinct_humans is True
        and grant.blind is True
        and grant.primary.subject != grant.review.subject
        and grant.primary.person != grant.review.person
    ):
        raise PermissionError("No current independent review authority")
    for edition in (grant.primary, grant.review):
        if not (
            _hex(edition.subject)
            and type(edition.person) is str
            and re.fullmatch("[a-z0-9-]{3,48}", edition.person)
            and type(edition.permitted) is frozenset
            and edition.permitted == frozenset(edition.copies)
        ):
            raise PermissionError("Invalid identity or per-copy grant")


def _intersection(primary: tuple[str, ...], review: tuple[str, ...]) -> tuple[str, ...]:
    for digests in (primary, review):
        _check(0 < len(digests) <= 38 and len(set(digests)) == len(digests))
    allowed = set(primary)
    return tuple(d for d in review if d in allowed)


def compare_qa11(
    primary: Closure,
    review: Closure,
    *,
    resolve: Callable[[], Authority],
    clock: Callable[[], int],
) -> tuple[dict, ...]:
    """Return differences in frozen QA order. Trust only a custody-side resolver.

    The resolver must authenticate the same pair and verify permissions (including
    withdrawal), attribution and blinding on each call. There is no default.
    """
    grant = resolve()
    now = clock()
    _authorize(grant, now)
    b, a = grant.primary, grant.review
    verify_selection(grant.inventory, a.copies)
    images = {i.digest: i for i in grant.inventory}
    common = _intersection(b.copies, a.copies)
    _check(set(b.copies) == set(images) and common == grant.intersection == a.copies)
    left = _scope(primary, b, "B", grant.classes, now)
    right = _scope(review, a, "A", grant.classes, now)
    _check(
        left[0]["batch"] != right[0]["batch"]
        and left[1]["sha256_cierre"] != right[1]["sha256_cierre"]
    )
    aliases = {i["digest"]: i["id"] for i in left[0]["items"]}
    _check(all(aliases[i["digest"]] == i["id"] for i in right[0]["items"]))
    # Neither set of answers may be decoded before both seals are bound.
    salt_b = _bind_stamp(primary, left[1])
    salt_a = _bind_stamp(review, right[1])
    sheets_b = _recover(primary, b, images, grant.classes, left, salt_b)
    sheets_a = _recover(review, a, images, grant.classes, right, salt_a)
    result = tuple(compare(sheets_b[d], sheets_a[d], min_iou=0.5) for d in common)
    current = resolve()
    end = clock()
    _authorize(current, end)
    if end < now or current != grant:
        raise PermissionError("Authority changed during comparison")
    return result
