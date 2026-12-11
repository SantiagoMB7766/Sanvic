"""Acquire bounded Commons candidates for an offline recognition review."""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
from collections import Counter, deque
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import cv2
import numpy as np

from tools.recognition_lab import _decode_image, _read_batch, _read_local

_API = "https://commons.wikimedia.org/w/api.php"
_UA = "SanvicVisualResearch/1.0 (https://github.com/SantiagoMB7766/Sanvic)"
_LIMIT = 1024**2
_MIN_EDGE = 96
_MAX_PIXELS = 12_000_000
_LICENSES = {
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0",
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0",
}
_CATEGORIES = {
    "botella": ("Drinking bottles", "Glass bottles", "Plastic bottles", "Water bottles"),
    "lata": ("Beverage cans", "Tin cans", "Beer cans", "Aluminum cans"),
    "taza": ("Mugs", "Cups"),
    "vaso": ("Drinking glasses", "Tumblers (drinkware)", "Drinking glasses of glass"),
    "cuenco": ("Bowls", "Ceramic bowls"),
    "plato": ("Plates (dishware)", "Ceramic plates"),
    "cuchara": ("Spoons", "Tablespoons"),
    "tenedor": ("Forks (cutlery)", "Table forks", "Forks (utensils)"),
    "telefono": ("Mobile phones", "Smartphones"),
    "calculadora": ("Calculators", "Pocket calculators"),
    "teclado": ("Computer keyboards", "Mechanical keyboards"),
    "raton": ("Computer mice", "Wireless computer mice"),
    "auriculares": ("Headphones", "Earphones"),
    "tijeras": ("Scissors", "Household scissors"),
    "mochila": ("Backpacks", "School backpacks"),
    "libro": ("Books", "Closed books"),
    "cuaderno": ("Notebooks (stationery)", "Spiral notebooks"),
    "reloj": ("Wristwatches", "Analog clocks"),
    "mando": ("Remote controls", "Television remote controls"),
    "llaves": ("Keys", "Keyrings"),
    "portatil": ("Laptop computers", "Laptops in use"),
    "cargador": ("Laptop power supplies", "USB chargers", "Mobile phone chargers"),
    "gafas": ("Eyeglasses", "Spectacles", "Sunglasses"),
    "caja": ("Cardboard boxes", "Corrugated fiberboard boxes"),
    "cable": ("USB cables", "Electrical cables", "USB-C cables"),
    "jarra": ("Pitchers (containers)", "Water pitchers"),
}
_LABELS = (*_CATEGORIES, "cartera", "paraguas", "zapato", "pelota", "bolso", "rotulador",
           "herramienta", "distractor")
_MAX_PAGES = 3
_IMAGE_TYPES = {"image/jpeg": ".jpg", "image/png": ".png"}
_REVIEW_FIELDS = ["id", "label", "instance", "partition", "crop"]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _plain(value: str) -> str:
    parser = _Text()
    parser.feed(value)
    return " ".join(" ".join(parser.parts).split())


def _fetch(url: str, limit: int) -> bytes:
    # Commons asks scripted clients to pace requests and respect throttling.
    time.sleep(1.2)
    with build_opener(_NoRedirect()).open(Request(url, headers={"User-Agent": _UA}),
                                           timeout=15) as response:
        payload = response.read(limit + 1)
    if not 0 < len(payload) <= limit:
        raise ValueError(f"response outside byte budget ({limit})")
    return payload


def _eligible(page: dict, label: str, category: str) -> dict | None:
    if page.get("imagerepository") != "local" or not page.get("imageinfo"):
        return None
    info = page["imageinfo"][0]
    meta = {key: value["value"] for key, value in info.get("extmetadata", {}).items()}
    name = meta.get("LicenseShortName", "")
    license_url = meta.get("LicenseUrl", "").rstrip("/")
    if name not in _LICENSES or _LICENSES[name] != license_url:
        return None
    artist = _plain(meta.get("Artist", ""))
    if (not artist or meta.get("Restrictions") != ""
            or 'class="int-own-work"' not in meta.get("Credit", "")):
        return None
    url = urlsplit(info["url"])
    if (url.scheme != "https" or url.netloc != "upload.wikimedia.org"
            or not url.path.startswith("/wikipedia/commons/")):
        return None
    if (info["mime"] not in _IMAGE_TYPES or not 0 < info["size"] <= _LIMIT
            or min(info["width"], info["height"]) < _MIN_EDGE
            or info["width"] * info["height"] > _MAX_PIXELS
            or not re.fullmatch(r"[a-f0-9]{40}", info["sha1"])
            or not info.get("user")):
        return None
    return {
        "id": f"c{page['pageid']}", "label": label, "source_category": category,
        "title": page["title"], "source": info["descriptionurl"],
        "revision": f"https://commons.wikimedia.org/w/index.php?oldid={page['lastrevid']}",
        "revision_timestamp": info["timestamp"], "url": url._replace(query="").geturl(),
        "license": license_url, "license_name": name, "artist": artist, "credit": "Own work",
        "uploader": info["user"], "sha1": info["sha1"], "bytes": info["size"],
        "width": info["width"], "height": info["height"], "mime": info["mime"],
    }


def _discover(root: Path, label: str, category: str, pages: int) -> list[dict]:
    params = {
        "action": "query", "generator": "categorymembers", "gcmtitle": f"Category:{category}",
        "gcmtype": "file", "gcmlimit": 100, "prop": "info|imageinfo",
        "iiprop": "timestamp|url|size|sha1|mime|user|extmetadata",
        "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|Credit|Restrictions",
        "iiextmetadatalanguage": "en", "formatversion": 2, "format": "json", "maxlag": 5,
    }
    rows = []
    stem = f"{label}-{_CATEGORIES[label].index(category)}"
    for index in range(pages):
        data = _fetch(f"{_API}?{urlencode(params)}", _LIMIT)
        result = json.loads(data)
        if "error" in result:
            raise ValueError(result["error"].get("code", "Commons API error"))
        name = f"{stem}-{index + 1}" if index else stem
        (root / "metadata" / f"{name}.json").write_bytes(data)
        rows.extend(row for page in result.get("query", {}).get("pages", [])
                    if (row := _eligible(page, label, category)) is not None)
        continuation = result.get("continue")
        if continuation is None or index + 1 == pages:
            break
        if (type(continuation) is not dict or set(continuation) != {"continue", "gcmcontinue"}
                or any(type(value) is not str or not 1 <= len(value) <= 1024
                       for value in continuation.values())):
            raise ValueError("invalid Commons category continuation")
        params.update(continuation)
    return rows


def _identity(text: str) -> str:
    return " ".join(text.replace("_", " ").casefold().split())


def _verified_image(row: dict, payload: bytes) -> np.ndarray:
    if len(payload) != row["bytes"] or hashlib.sha1(payload, usedforsecurity=False).hexdigest() != row["sha1"]:
        raise ValueError("original differs from recorded size or SHA-1")
    is_png = payload.startswith(b"\x89PNG\r\n\x1a\n")
    if is_png != (row["mime"] == "image/png"):
        raise ValueError("original format differs from recorded MIME")
    image = _decode_image(payload)
    if image.shape[:2] != (row["height"], row["width"]):
        raise ValueError("decoded dimensions differ from metadata")
    return image


def _store_candidate(root: Path, row: dict, payload: bytes, image: np.ndarray) -> dict:
    small = cv2.resize(image, (9, 8), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    signature = np.packbits(gray[:, 1:] > gray[:, :-1]).tobytes().hex()
    filename = f"originals/{row['id']}{_IMAGE_TYPES[row['mime']]}"
    (root / filename).write_bytes(payload)
    return {**row, "path": filename, "sha256": hashlib.sha256(payload).hexdigest(),
            "dhash": signature}


def _download(root: Path, row: dict) -> dict:
    payload = _fetch(row["url"], row["bytes"])
    return _store_candidate(root, row, payload, _verified_image(row, payload))


def acquire(root: Path, labels: list[str], per_label: int, earlier: list[dict], *,
            pages_per_category: int = 1) -> int:
    """Create a new quarantine with originals and complete per-file evidence."""
    if type(pages_per_category) is not int or not 1 <= pages_per_category <= _MAX_PAGES:
        raise ValueError(f"expected 1–{_MAX_PAGES} Commons pages per category")
    root.mkdir(mode=0o700)
    (root / "metadata").mkdir()
    (root / "originals").mkdir()
    seen = {row["sha1"] for row in earlier}
    seen_ids = {row["id"] for row in earlier}
    count: Counter[str] = Counter()
    failures: list[dict] = []
    pending = deque()
    throttled = None
    try:
        for label in labels:
            options = []
            for category in _CATEGORIES[label]:
                try:
                    options.extend(_discover(root, label, category, pages_per_category))
                except (OSError, ValueError) as error:
                    if isinstance(error, HTTPError) and error.code in {429, 503}:
                        raise
                    failures.append({"category": category, "error": str(error)})
            options.sort(key=lambda row: hashlib.sha256(row["id"].encode()).digest())
            author_count = Counter(_identity(row["artist"]) for row in earlier if row["label"] == label)
            selected = deque()
            for row in options:
                artist = _identity(row["artist"])
                if row["id"] in seen_ids or row["sha1"] in seen or author_count[artist] >= 3:
                    continue
                seen.add(row["sha1"])
                seen_ids.add(row["id"])
                author_count[artist] += 1
                selected.append(row)
                if len(selected) == per_label:
                    break
            if selected:
                pending.append(selected)

        with (root / "candidates.jsonl").open("x", encoding="utf-8") as manifest:
            while pending:
                selection = pending.popleft()
                row = selection.popleft()
                if selection:
                    pending.append(selection)
                try:
                    result = _download(root, row)
                except (OSError, ValueError, cv2.error) as error:
                    if isinstance(error, HTTPError) and error.code in {429, 503}:
                        raise
                    failures.append({"id": row["id"], "error": str(error)})
                else:
                    manifest.write(json.dumps(result, ensure_ascii=False) + "\n")
                    manifest.flush()
                    count[row["label"]] += 1
    except HTTPError as error:
        throttled = {"status": error.code, "retry_after": error.headers.get("Retry-After")}
        print(f"Commons signalled overload: {throttled}; acquisition stopped.", file=sys.stderr)
    report = {"acquired": dict(count), "failures": failures, "throttled": throttled}
    (root / "acquisition.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return sum(count.values())


def _read_candidates(root: Path) -> list[dict]:
    raw = _read_local(root / "candidates.jsonl", 2 * _LIMIT).decode("utf-8")
    rows = [json.loads(line) for line in raw.splitlines()]
    if len(rows) > 1024 or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("candidate manifest has duplicate IDs or exceeds 1024 rows")
    return rows


def _image(root: Path, row: dict) -> np.ndarray:
    # Construct the path from the source ID; no arbitrary manifest paths.
    if not re.fullmatch(r"(?:c[0-9]+|a[a-f0-9]{8})", row["id"]):
        raise ValueError("invalid candidate ID")
    path = root / "originals" / (row["id"] + _IMAGE_TYPES[row["mime"]])
    payload = _read_local(path, _LIMIT)
    if hashlib.sha256(payload).hexdigest() != row["sha256"]:
        raise ValueError(f"{row['id']}: SHA-256 differs from candidate manifest")
    return _verified_image(row, payload)


def review_sheets(root: Path) -> None:
    """Create local pages and a blank review file; nothing is admitted here."""
    output = root / "review"
    output.mkdir()
    rows = _read_candidates(root)
    with (root / "review-template.csv").open("x", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(_REVIEW_FIELDS)
        for row in rows:
            writer.writerow([row["id"], row["label"], "", "", ""])
    for label in dict.fromkeys(row["label"] for row in rows):
        items = [row for row in rows if row["label"] == label]
        for start in range(0, len(items), 24):
            page = np.full((6 * 134, 4 * 180, 3), 236, dtype=np.uint8)
            for index, row in enumerate(items[start:start + 24]):
                image = _image(root, row)
                height, width = image.shape[:2]
                scale = min(174 / width, 107 / height)
                preview = cv2.resize(image, (max(1, round(width * scale)),
                                             max(1, round(height * scale))),
                                     interpolation=cv2.INTER_AREA)
                y, x = index // 4 * 134, index % 4 * 180
                ph, pw = preview.shape[:2]
                page[y:y + ph, x:x + pw] = preview
                cv2.putText(page, row["id"], (x + 2, y + 124),
                            cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 0, 0), 1, cv2.LINE_AA)
            if not cv2.imwrite(str(output / f"{label}-{start:02}.jpg"), page):
                raise OSError("could not write review sheet")


def _reviewed(root: Path, review: Path) -> list[dict]:
    candidates = {row["id"]: row for row in _read_candidates(root)}
    data = io.StringIO(_read_local(review, 128 * 1024).decode("utf-8"), newline="")
    reader = csv.DictReader(data, strict=True)
    if reader.fieldnames != _REVIEW_FIELDS:
        raise ValueError(f"expected review header {','.join(_REVIEW_FIELDS)}")
    rows = []
    seen = set()
    hashes = set()
    for decision in reader:
        ident = decision["id"]
        if ident not in candidates or ident in seen:
            raise ValueError(f"unknown or duplicate reviewed image: {ident}")
        seen.add(ident)
        partition = decision["partition"]
        if partition in ("", "exclude"):
            continue
        if (partition not in {"learn", "development"} or decision["label"] not in _LABELS
                or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,63}", decision["instance"] or "")
                or not decision["crop"]):
            raise ValueError(f"{ident}: invalid label, instance, partition or crop")
        digest = candidates[ident]["sha256"]
        if digest in hashes:
            raise ValueError(f"{ident}: duplicate reviewed image bytes")
        hashes.add(digest)
        rows.append({**candidates[ident], **decision})
    return rows


def _group_rows(rows: list[dict]) -> None:
    """Keep transitive links through instance, author, uploader and near duplicates."""
    roots = list(range(len(rows)))

    def find(index: int) -> int:
        while roots[index] != index:
            roots[index] = roots[roots[index]]
            index = roots[index]
        return index

    owners: dict[tuple[str, str], int] = {}
    hashes = [int(row["dhash"], 16) for row in rows]
    for index, row in enumerate(rows):
        keys = [("instance", row["instance"]), ("sha256", row["sha256"])]
        if "group_hint" in row:
            keys.append(("source", row["group_hint"]))
        else:
            keys.extend(("person", _identity(row[field])) for field in ("uploader", "artist"))
        for key in keys:
            roots[find(index)] = find(owners.setdefault(key, index))
        for previous in range(index):
            if (hashes[index] ^ hashes[previous]).bit_count() <= 3:
                roots[find(index)] = find(previous)
    partitions: dict[int, str] = {}
    for index, row in enumerate(rows):
        owner = find(index)
        if partitions.setdefault(owner, row["partition"]) != row["partition"]:
            raise ValueError(f"{row['id']}: linked review group crosses partitions")
        row["group"] = rows[owner]["id"]


def _crop(image: np.ndarray, spec: str) -> np.ndarray:
    if spec == "full":
        return image
    if not re.fullmatch(r"[0-9]{1,6} [0-9]{1,6} [0-9]{1,6} [0-9]{1,6}", spec):
        raise ValueError("use full or pixel bounds 'x0 y0 x1 y1'")
    x0, y0, x1, y1 = map(int, spec.split())
    height, width = image.shape[:2]
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height
            and min(x1 - x0, y1 - y0) >= 16):
        raise ValueError("crop outside original or smaller than 16 pixels")
    return image[y0:y1, x0:x1]


def prepare(root: Path, review: Path) -> Path:
    """Validate reviewed decisions, verify bytes and materialize only explicit crops."""
    rows = _reviewed(root, review)
    if not rows:
        raise ValueError("no reviewed images")
    _group_rows(rows)
    output = root / "prepared"
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    with TemporaryDirectory(prefix=".preparing-", dir=root) as temporary:
        stage = Path(temporary) / "prepared"
        stage.mkdir()
        for row in rows:
            image = _image(root, row)
            crop = _crop(image, row["crop"])
            if crop is image:
                row["crop_path"] = row["path"]
                row["crop_sha256"] = row["sha256"]
                continue
            height, width = crop.shape[:2]
            scale = min(1.0, 768 / max(width, height))
            if scale < 1:
                crop = cv2.resize(crop, (max(16, round(width * scale)),
                                         max(16, round(height * scale))),
                                  interpolation=cv2.INTER_AREA)
            filename = f"{row['id']}.jpg"
            ok, encoded = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
            if not ok or encoded.nbytes > _LIMIT:
                raise ValueError(f"could not encode an in-budget crop for {row['id']}")
            (stage / filename).write_bytes(encoded.tobytes())
            row["crop_path"] = str((output / filename).relative_to(root))
            row["crop_sha256"] = hashlib.sha256(encoded).hexdigest()
        with (stage / "reviewed.jsonl").open("x", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        stage.rename(output)
    return output / "reviewed.jsonl"


def batch(root: Path, labels: list[str], unknown: list[str], support: int, name: str) -> Path:
    """Project reviewed data onto the existing recognition lab batch format."""
    if set(labels) & set(unknown):
        raise ValueError("known and unknown labels must be disjoint")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,62}", name):
        raise ValueError("batch name must be a local slug")
    raw = _read_local(root / "prepared" / "reviewed.jsonl", 2 * _LIMIT).decode("utf-8")
    rows = [json.loads(line) for line in raw.splitlines()]
    examples = []
    for label in labels:
        available = [row for row in rows if row["label"] == label and row["partition"] == "learn"]
        # Choose one example per group in review order; rotate available sources.
        distinct = {}
        for row in available:
            distinct.setdefault(row["group"], row)
        if len(distinct) < support:
            raise ValueError(f"{label}: need {support} distinct reviewed support groups")
        sources = {}
        for row in distinct.values():
            origin = urlsplit(row.get("url", "")).netloc
            sources.setdefault(origin, deque()).append(row)
        rotation = deque(sources.values())
        for _ in range(support):
            source = rotation.popleft()
            examples.append(source.popleft())
            if source:
                rotation.append(source)
    queries = [row for row in rows if row["partition"] == "development"
               and row["label"] in labels + unknown]
    path = root / f"{name}.csv"
    with path.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "split", "group", "label", "path"])
        for split, selection in (("example", examples), ("query", queries)):
            for row in selection:
                label = "unknown" if row["label"] in unknown else row["label"]
                writer.writerow([row["id"], split, row["group"], label, row["crop_path"]])
    try:
        example_rows, query_rows = _read_batch(path)
        hashes = {row["id"]: row["crop_sha256"] for row in examples + queries}
        for row in example_rows + query_rows:
            if hashlib.sha256(_read_local(row.path, _LIMIT)).hexdigest() != hashes[row.id]:
                raise ValueError(f"{row.id}: SHA-256 differs from reviewed crop")
    except (OSError, ValueError, csv.Error):
        path.unlink()
        raise
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("acquire")
    collect.add_argument("root", type=Path)
    collect.add_argument("--labels", nargs="+", choices=tuple(_CATEGORIES), required=True)
    collect.add_argument("--per-label", type=int, default=24)
    collect.add_argument("--pages-per-category", type=int, choices=range(1, _MAX_PAGES + 1),
                         default=1, help="disciplined discovery depth; default is one page")
    collect.add_argument("--skip-from", action="append", type=Path, default=[],
                         help="skip originals in earlier quarantines; repeatable")
    sheets = commands.add_parser("sheets")
    sheets.add_argument("root", type=Path)
    prep = commands.add_parser("prepare")
    prep.add_argument("root", type=Path)
    prep.add_argument("review", type=Path)
    project = commands.add_parser("batch")
    project.add_argument("root", type=Path)
    project.add_argument("name")
    project.add_argument("--labels", nargs="+", choices=_LABELS, required=True)
    project.add_argument("--unknown", nargs="*", choices=_LABELS, default=[])
    project.add_argument("--support", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "acquire":
            labels = list(dict.fromkeys(args.labels))
            if not 1 <= args.per_label <= 36:
                parser.error("--per-label must be between 1 and 36")
            earlier = [row for folder in args.skip_from for row in _read_candidates(folder)]
            count = acquire(args.root, labels, args.per_label, earlier,
                            pages_per_category=args.pages_per_category)
            return 0 if count else 2
        if args.command == "sheets":
            review_sheets(args.root)
        elif args.command == "prepare":
            prepare(args.root, args.review)
        else:
            labels = list(dict.fromkeys(args.labels))
            if not 1 <= args.support <= 64 // len(labels):
                parser.error("--support must fit the recognition lab's 64 examples")
            batch(args.root, labels, args.unknown, args.support, args.name)
    except (OSError, ValueError, csv.Error, cv2.error) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
